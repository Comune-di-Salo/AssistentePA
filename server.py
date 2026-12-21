"""Assistente PA - server HTTP SOLO LOCALE.

Nessuna rete esterna. Ogni operazione documentale viene eseguita su 127.0.0.1.
"""
from __future__ import annotations

import atexit
import csv
import io
import hmac
import json
import os
import re
import signal
import sys
import tempfile
import traceback
import uuid
import webbrowser
import zipfile
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread, Timer
from urllib.parse import urlparse, parse_qs, unquote

import pymupdf as fitz

BASE = Path(__file__).resolve().parent
WEB = Path(os.getenv("PDF_SUITE_FRONTEND_DIR", str(BASE / "web"))).resolve()
ENGINE = BASE / "engine"
sys.path.insert(0, str(ENGINE))
import calendar_tools
import config_store
import motore_moduli
import motore_pdf
import ocr_tools
import pdf_editor
import pii_engine
import pii_ocr
import qr_tools
import startup_safety
import trasparenza_assistant
from core.ai_adapter import get_default_cache
from core.p7m import unwrap_document_bytes
from document_tools import (
    convert_docx_to_pdf_bytes,
    convert_pdfa,
    inspect_pdfa,
    is_docx_bytes,
    is_docx_filename,
    redact_pdf,
)

MAX_SIZE = 80 * 1024 * 1024
CATEGORIES = ["Altro documento", "Esenzione DURC", "Dichiarazione requisiti", "Conto corrente dedicato", "Comunicazione CCNL"]


def _detect_app_version():
    env_ver = (os.getenv("ASSISTENTE_PA_APP_VERSION") or os.getenv("PDF_SUITE_APP_VERSION") or "").strip()
    if env_ver:
        return env_ver
    pkg_file = BASE / "desktop" / "package.json"
    if pkg_file.is_file():
        try:
            return str(json.loads(pkg_file.read_text(encoding="utf-8")).get("version") or "").strip() or "0.0.0"
        except Exception:
            pass
    return "0.0.0"


APP_VERSION = _detect_app_version()
APP_CHANNEL = "beta" if re.search(r"-(alpha|beta|rc)", APP_VERSION, re.IGNORECASE) else "stable"


def as_json(payload):
    return json.dumps(payload, ensure_ascii=False).encode("utf-8")


def code_check(first, last, cf):
    """Confronta soltanto le prime sei lettere del CF; NON verifica identità."""
    cf = re.sub(r"\s", "", (cf or "")).upper()
    if not first or not last or not cf:
        return "missing"
    if not re.fullmatch(r"[A-Z0-9]{16}", cf):
        return "format"
    return "match" if cf[:6] == motore_pdf._sigla_cf(last) + motore_pdf._sigla_cf(first, nome=True) else "mismatch"


def clean_stem(name):
    name = str(name or "").strip()
    if name.lower().endswith(".pdf"):
        name = name[:-4]
    name = motore_pdf.nome_file_sicuro(name)
    return name or "Documento"


def inspect_groups(groups, n):
    if not isinstance(groups, list) or not groups:
        raise ValueError("Non ci sono documenti da esportare")
    count = [0] * n
    seen = set()
    for group in groups:
        a, b = group.get("start"), group.get("end")
        if type(a) is not int or type(b) is not int or a < 1 or b > n or a > b:
            raise ValueError("Uno o più intervalli di pagine non sono validi")
        name = clean_stem(group.get("name", ""))
        if name.lower() in seen:
            raise ValueError(f"Nome PDF duplicato: {name}")
        seen.add(name.lower())
        for p in range(a - 1, b):
            count[p] += 1
    missing = [i + 1 for i, x in enumerate(count) if x == 0]
    overlap = [i + 1 for i, x in enumerate(count) if x > 1]
    if missing or overlap:
        raise ValueError(f"Pagine non assegnate: {missing[:20]}. Sovrapposte: {overlap[:20]}")


class Server(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True
    def __init__(self, addr, handler):
        super().__init__(addr, handler)
        self.tmp = tempfile.TemporaryDirectory(prefix="pdf_suite_local_")
        self.source = None
        self.filename = ""
        self.original_filename = ""
        self.extracted_from_p7m = False
        self.num_pages = 0
        self.sig_flag = -1
        self.doc_slots: dict[str, dict] = {}
        self.edit_pdf_store = pdf_editor.EditPdfSessionStore(Path(self.tmp.name) / "edit_pdf")
        from threading import Lock
        self.lock = Lock()


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(WEB), **kwargs)
    def log_message(self, format, *args):
        # No printing of names or contents of private documents
        if os.getenv("PDF_SUITE_DEBUG") == "1":
            super().log_message(format, *args)
    def respond(self, status, body, mime="application/json", filename=None, extra_headers=None):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self' 'unsafe-inline' data: blob:; img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; script-src 'self' 'unsafe-inline'")
        if filename:
            self.send_header("Content-Disposition", 'attachment; filename="' + filename + '"')
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(str(k), str(v))
        self.end_headers()
        self.wfile.write(body)
    def end_headers(self):
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        super().end_headers()
    def fail(self, exc, code=400):
        self.respond(code, as_json({"error": str(exc)}))
    def request_body(self):
        length = int(self.headers.get("Content-Length", 0))
        if length <= 0 or length > MAX_SIZE:
            raise ValueError("File vuoto o dimensione superiore a 80 MB")
        return self.rfile.read(length)
    def request_json(self):
        length = int(self.headers.get("Content-Length", 0))
        if length == 0:
            return {}
        if length < 0 or length > MAX_SIZE:
            raise ValueError("Dimensione richiesta non valida")
        raw = self.rfile.read(length)
        return json.loads(raw) if raw.strip() else {}
    def _normalize_doc_slot(self, raw: object = None) -> str:
        """Normalizza lo slot documento (default retrocompatibile per gli strumenti standalone)."""
        cleaned = re.sub(r"[^a-z0-9_-]", "", str(raw or "").strip().lower())[:32]
        return cleaned or "default"

    def get_doc_slot_meta(self, slot: str = "default") -> dict:
        """Restituisce i metadati del documento attivo per lo slot richiesto."""
        norm = self._normalize_doc_slot(slot)
        meta = self.server.doc_slots.get(norm)
        if meta and meta.get("source"):
            return meta
        if norm == "default" and self.server.source:
            return {
                "source": self.server.source,
                "filename": self.server.filename,
                "original_filename": self.server.original_filename,
                "extracted_from_p7m": bool(self.server.extracted_from_p7m),
                "num_pages": self.server.num_pages,
                "sig_flag": self.server.sig_flag,
            }
        raise ValueError("Carica prima un PDF")

    def get_doc(self, slot: str = "default"):
        return Path(self.get_doc_slot_meta(slot)["source"])

    def set_doc_slot(self, slot: str, meta: dict) -> None:
        """Aggiorna uno slot documento isolato senza toccare gli altri slot attivi."""
        norm = self._normalize_doc_slot(slot)
        prev = self.server.doc_slots.get(norm)
        old_path = prev.get("source") if prev else (self.server.source if norm == "default" else None)
        self.server.doc_slots[norm] = dict(meta)
        if norm == "default":
            self.server.source = meta.get("source")
            self.server.filename = meta.get("filename", "")
            self.server.original_filename = meta.get("original_filename", "")
            self.server.extracted_from_p7m = bool(meta.get("extracted_from_p7m"))
            self.server.num_pages = int(meta.get("num_pages", 0) or 0)
            self.server.sig_flag = int(meta.get("sig_flag", -1))
        if old_path and old_path != meta.get("source"):
            Path(old_path).unlink(missing_ok=True)
    def authenticated(self):
        # In Electron il token casuale non è accessibile al codice React.
        expected = os.getenv("PDF_SUITE_AUTH_TOKEN", "")
        if not expected:
            return True  # compatibilità con lo sviluppo locale
        actual = self.headers.get("X-PDF-Suite-Token", "")
        return hmac.compare_digest(actual, expected)

    def check_local_host(self):
        host = self.headers.get("Host", "")
        port = self.server.server_address[1]
        return host in (f"127.0.0.1:{port}", f"localhost:{port}")

    def do_GET(self):
        if not self.check_local_host() or not self.authenticated():
            self.fail("Accesso locale non autorizzato", 403)
            return
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/api/health":
            self.respond(200, as_json({
                "ready": True,
                "file": bool(self.server.source),
                "version": APP_VERSION,
                "channel": APP_CHANNEL,
            }))
            return
        if path == "/api/current-file":
            qs = parse_qs(parsed.query)
            slot = self._normalize_doc_slot(qs.get("slot", [""])[0])
            with self.server.lock:
                meta = self.server.doc_slots.get(slot)
                if meta is None and slot == "default" and self.server.source:
                    meta = {
                        "source": self.server.source,
                        "filename": self.server.filename,
                        "pages": self.server.num_pages,
                        "num_pages": self.server.num_pages,
                        "sig_flag": self.server.sig_flag,
                    }
                self.respond(200, as_json({
                    "loaded": bool(meta and meta.get("source")),
                    "filename": (meta or {}).get("filename", ""),
                    "pages": (meta or {}).get("num_pages", 0),
                    "signatureFlag": (meta or {}).get("sig_flag", -1),
                }))
            return
        if path == "/api/config/ai":
            self.respond(200, as_json(config_store.get_public_config()))
            return
        if path == "/api/config/dashboard":
            self.respond(200, as_json(config_store.get_dashboard_prefs()))
            return
        if path == "/api/config/operator":
            self.respond(200, as_json(config_store.get_operator_profile()))
            return
        if path == "/api/ai/activity":
            self.respond(200, as_json(trasparenza_assistant.get_ai_activity()))
            return
        if path == "/api/network/status":
            force = parse_qs(parsed.query).get("force", [""])[0] == "1"
            self.respond(200, as_json(trasparenza_assistant.check_internet_connection(force=force)))
            return
        if path == "/api/trasparenza/instructions":
            try:
                self.respond(200, as_json(trasparenza_assistant.load_normativa_md()))
            except Exception as exc:
                self.fail(exc)
            return
        if path == "/api/pii/status":
            try:
                self.respond(200, as_json(pii_engine.get_status()))
            except Exception as exc:
                self.fail(exc)
            return
        if path == "/api/ocr/status":
            try:
                st = pii_ocr.status()
                st["aiConfigured"] = bool(config_store.get_effective_api_keys())
                st["cacheStats"] = get_default_cache().stats("ocr")
                self.respond(200, as_json(st))
            except Exception as exc:
                self.fail(exc)
            return
        if path == "/api/qr/status":
            try:
                self.respond(200, as_json(qr_tools.get_qr_status()))
            except Exception as exc:
                self.fail(exc)
            return
        if path == "/api/qr/preloaded-logo":
            try:
                logo_bytes = qr_tools.read_preloaded_logo_bytes()
                if not logo_bytes:
                    self.fail("Logo precaricato non disponibile", 404)
                    return
                self.respond(200, logo_bytes, "image/png")
            except Exception as exc:
                self.fail(exc)
            return
        if path == "/api/startup/safety":
            try:
                self.respond(200, as_json(startup_safety.run_startup_safety_checks(run_migration=False)))
            except Exception as exc:
                self.fail(exc)
            return
        if path == "/api/calendar/state":
            try:
                self.respond(200, as_json(calendar_tools.get_calendar_state()))
            except Exception as exc:
                self.fail(exc)
            return
        if path == "/api/calendar/locks":
            try:
                cfg = calendar_tools.get_calendar_config()
                root_str = str(cfg.get("rootDir") or "").strip()
                locks = calendar_tools.list_event_locks(Path(root_str)) if (root_str and Path(root_str).is_dir()) else {}
                self.respond(200, as_json({"eventLocks": locks}))
            except Exception as exc:
                self.fail(exc)
            return
        if path == "/api/calendar/stats/data":
            try:
                import calendar_stats_report
                self.respond(200, as_json(calendar_stats_report.read_calendar_stats_snapshot()))
            except Exception as exc:
                self.fail(exc)
            return
        if path == "/api/calendar/trash/preview":
            try:
                qs = parse_qs(parsed.query)
                snap_id = (qs.get("id", [""])[0] or "").strip()
                cfg = calendar_tools.get_calendar_config()
                if not cfg["rootDir"]:
                    raise ValueError("Configura prima la cartella SharePoint del calendario.")
                self.respond(200, as_json(calendar_tools.get_trash_snapshot_details(Path(cfg["rootDir"]), snap_id)))
            except Exception as exc:
                self.fail(exc)
            return
        if path == "/api/calendar/exports/list":
            try:
                self.respond(200, as_json(calendar_tools.list_downloadable_export_files()))
            except Exception as exc:
                self.fail(exc)
            return
        if path == "/api/calendar/exports/file":
            try:
                qs = parse_qs(parsed.query)
                file_id = (qs.get("id", [""])[0] or "").strip()
                meta, file_path = calendar_tools._resolve_downloadable_export_file(file_id)
                self.respond(200, file_path.read_bytes(), meta["mime"], meta["filename"])
            except Exception as exc:
                self.fail(exc)
            return
        if path == "/api/calendar/download":
            try:
                qs = parse_qs(parsed.query)
                fmt = (qs.get("format", ["pdf"])[0] or "pdf").strip().lower()
                mode = (qs.get("mode", ["internal"])[0] or "internal").strip().lower()
                public_mode = mode == "public"
                anc_mode = mode == "anc"
                state = calendar_tools.get_calendar_state()
                if not state.get("configured") or not state.get("exists"):
                    raise ValueError("Configura prima una cartella SharePoint valida per il calendario.")
                prefix = state["config"]["filePrefix"]
                export_events = calendar_tools._strip_audit_from_events(state["events"])
                suffix = "_ANC" if anc_mode else ("_pubblico" if public_mode else "")
                if fmt == "docx":
                    data_bytes = (
                        calendar_tools.build_anc_docx_bytes(export_events, state["meta"])
                        if anc_mode
                        else calendar_tools.build_docx_bytes(export_events, state["spaces"], state["meta"], public_mode=public_mode)
                    )
                    self.respond(
                        200,
                        data_bytes,
                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        f"{prefix}{suffix}.docx",
                    )
                elif fmt == "xlsx":
                    data_bytes = (
                        calendar_tools.build_anc_xlsx_bytes(export_events, state["meta"])
                        if anc_mode
                        else calendar_tools.build_xlsx_bytes(export_events, state["spaces"], state["meta"])
                    )
                    self.respond(
                        200,
                        data_bytes,
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        f"{prefix}{suffix}.xlsx",
                    )
                elif fmt == "pdf":
                    data_bytes = (
                        calendar_tools.build_anc_pdf_bytes(export_events, state["meta"])
                        if anc_mode
                        else calendar_tools.build_pdf_bytes(export_events, state["spaces"], state["meta"], public_mode=public_mode)
                    )
                    pdf_suffix = "_ANC" if anc_mode else ("_pubblico" if public_mode else "_uso_interno")
                    self.respond(200, data_bytes, "application/pdf", f"{prefix}{pdf_suffix}.pdf")
                else:
                    raise ValueError("Formato non valido (usa docx, xlsx oppure pdf).")
            except Exception as exc:
                self.fail(exc)
            return
        m_edit = re.fullmatch(r"/api/edit-pdf/doc/([A-Za-z0-9_-]+)/page/(\d+)", path)
        if m_edit:
            try:
                qs = parse_qs(parsed.query)
                thumbnail = qs.get("thumb", [""])[0] == "1"
                high_resolution = qs.get("hd", [""])[0] == "1"
                result = self.server.edit_pdf_store.render_page(
                    m_edit.group(1),
                    int(m_edit.group(2)),
                    thumbnail=thumbnail,
                    high_resolution=high_resolution,
                )
                self.respond(200, result, "image/png")
            except Exception as exc:
                self.fail(exc)
            return
        m = re.fullmatch(r"/api/page/(\d+)", path)
        if m:
            try:
                qs = parse_qs(parsed.query)
                slot = self._normalize_doc_slot(qs.get("slot", [""])[0])
                with self.server.lock:
                    source = self.get_doc(slot)
                    page_no = int(m.group(1))
                    with fitz.open(source) as doc:
                        if page_no < 1 or page_no > doc.page_count:
                            raise ValueError("Pagina inesistente")
                        page = doc[page_no - 1]
                        # Le miniature nella barra laterale usano immagini leggere:
                        # non serve rasterizzare ogni pagina a larghezza piena.
                        thumbnail = qs.get("thumb", [""])[0] == "1"
                        high_resolution = qs.get("hd", [""])[0] == "1"
                        maxw = 180 if thumbnail else (1800 if high_resolution else 1000)
                        scale = min(3.1 if high_resolution and not thumbnail else 2.1, maxw / page.rect.width)
                        pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
                        result = pix.tobytes("png")
                self.respond(200, result, "image/png")
            except Exception as exc:
                self.fail(exc)
            return
        super().do_GET()
    def do_POST(self):
        try:
            if not self.check_local_host() or not self.authenticated():
                self.fail("Accesso locale non autorizzato", 403)
                return
            origin = self.headers.get("Origin", "")
            allowed = {f"http://127.0.0.1:{self.server.server_address[1]}", "http://127.0.0.1:5173"}
            if origin and origin not in allowed:
                self.fail("Richiesta da un sito non autorizzato", 403)
                return
            path = urlparse(self.path).path
            if path == "/api/upload":
                content = self.request_body()
                qs = parse_qs(urlparse(self.path).query)
                slot = self._normalize_doc_slot(self.headers.get("X-Doc-Slot") or qs.get("slot", [""])[0])
                raw_name = self.headers.get("X-Pdf-Name", "documento.pdf")
                raw_name = Path(unquote(raw_name.replace("\\", "/"))).name
                unwrapped = unwrap_document_bytes(content, raw_name, require_pdf=False)
                if is_docx_filename(unwrapped.filename) or is_docx_bytes(unwrapped.payload):
                    pdf_bytes, docx_engine = convert_docx_to_pdf_bytes(unwrapped.payload, unwrapped.filename)
                    name = (Path(unwrapped.filename).stem or "documento") + ".pdf"
                    converted_from_docx = True
                else:
                    unwrapped = unwrap_document_bytes(content, raw_name, require_pdf=True)
                    name = unwrapped.filename
                    pdf_bytes = unwrapped.payload
                    converted_from_docx = False
                    docx_engine = ""
                with self.server.lock:
                    fd, tmpname = tempfile.mkstemp(suffix=".pdf", dir=self.server.tmp.name)
                    with os.fdopen(fd, "wb") as f:
                        f.write(pdf_bytes)
                    try:
                        with fitz.open(tmpname) as doc:
                            if doc.needs_pass or doc.page_count == 0:
                                raise ValueError("PDF protetto da password o vuoto")
                            count = doc.page_count
                            sigs = doc.get_sigflags() if hasattr(doc, "get_sigflags") else -1
                    except Exception:
                        Path(tmpname).unlink(missing_ok=True)
                        raise
                    if unwrapped.extracted_from_p7m and sigs <= 0:
                        sigs = 1
                    self.set_doc_slot(slot, {
                        "source": tmpname,
                        "filename": name,
                        "original_filename": unwrapped.original_filename,
                        "extracted_from_p7m": unwrapped.extracted_from_p7m,
                        "num_pages": count,
                        "sig_flag": sigs,
                    })
                    if slot == "trasparenza" or (slot == "default" and "trasparenza" not in self.server.doc_slots):
                        trasparenza_assistant.clear_document_cache()
                self.respond(200, as_json({
                    "filename": name,
                    "originalFilename": unwrapped.original_filename,
                    "pages": count,
                    "signatureFlag": sigs,
                    "hasSignatures": bool(sigs > 0 or unwrapped.extracted_from_p7m),
                    "extractedFromP7m": unwrapped.extracted_from_p7m,
                    "convertedFromDocx": converted_from_docx,
                    "docxEngine": docx_engine,
                }))
                return
            if path == "/api/analyze":
                body = json.loads(self.request_body())
                mode = body.get("mode", "moduli")
                with self.server.lock:
                    source = self.get_doc()
                    if mode == "moduli":
                        engine = motore_moduli.Riconoscitore(ENGINE / "references")
                        detected = engine.analizza(source)
                        segments = []
                        for idx, g in enumerate(detected, 1):
                            known = g.categoria != "Documento non riconosciuto"
                            name = clean_stem(g.categoria.replace(" ", "_")) if known else f"Documento_extra_{idx:02}"
                            segments.append({"id": f"g{idx}", "label": g.categoria if known else "Altro documento",
                                "name": name, "start": g.da, "end": g.a,
                                "review": g.verificare or not known, "note": " | ".join(g.note),
                                "first": "", "last": "", "cf": "", "recognized": known})
                    elif mode == "pagopa":
                        results = motore_pdf.analizza_pdf(source)
                        segments = [{"id": f"p{i+1}", "label": "Avviso pagoPA", "name": clean_stem((r.file or f"Avviso_{i+1:03}")),
                           "start": r.pagina, "end": r.pagina, "review": bool(r.errore), "note": r.errore,
                           "first": r.nome, "last": r.cognome, "cf": r.codice_fiscale, "recognized": not bool(r.errore)}
                           for i, r in enumerate(results)]
                    else:
                        segments = [{"id": "m1", "label": "Divisione manuale", "name": "Documento_01",
                            "start": 1, "end": self.server.num_pages, "review": False, "note": "",
                            "first": "", "last": "", "cf": "", "recognized": False}]
                self.respond(200, as_json({"segments": segments, "pages": self.server.num_pages}))
                return
            if path == "/api/export":
                data = json.loads(self.request_body())
                groups = data.get("groups")
                with self.server.lock:
                    source = self.get_doc()
                    with fitz.open(source) as doc:
                        inspect_groups(groups, doc.page_count)
                        b = io.BytesIO()
                        with zipfile.ZipFile(b, mode="w", compression=zipfile.ZIP_DEFLATED) as archive:
                            rows = [["pagina_iniziale", "pagina_finale", "categoria", "nome_file", "stato_verifica"]]
                            for g in sorted(groups, key=lambda x: x["start"]):
                                name = clean_stem(g.get("name")) + ".pdf"
                                with fitz.open() as out:
                                    out.insert_pdf(doc, from_page=g["start"]-1, to_page=g["end"]-1, links=True, annots=True)
                                    archive.writestr(name, out.tobytes(garbage=3, deflate=True))
                                rows.append([g["start"], g["end"], g.get("label", ""), name, "da verificare" if g.get("review") else "controllato"])
                            if data.get("csv", True):
                                stream = io.StringIO()
                                writer = csv.writer(stream, delimiter=";")
                                writer.writerows(rows)
                                archive.writestr("indice_documenti.csv", "\ufeff" + stream.getvalue())
                self.respond(200, b.getvalue(), "application/zip", "Assistente_PA_Documenti.zip")
                return
            if path == "/api/redact":
                data = json.loads(self.request_body())
                slot = self._normalize_doc_slot(data.get("slot"))
                with self.server.lock:
                    source = self.get_doc(slot)
                    tmp_copy = Path(self.server.tmp.name) / f"redact_{uuid.uuid4().hex}_{Path(source).name}"
                    tmp_copy.write_bytes(Path(source).read_bytes())
                try:
                    result = redact_pdf(tmp_copy, data.get("boxes"))
                    if data.get("pdfa") is True:
                        with tempfile.TemporaryDirectory(prefix="redact_pdfa_", dir=self.server.tmp.name) as temp:
                            intermediate = Path(temp) / "documento_oscurato.pdf"
                            intermediate.write_bytes(result)
                            result, report = convert_pdfa(intermediate)
                            if not report["preflight"]:
                                raise RuntimeError("Il controllo preliminare PDF/A non è stato superato")
                finally:
                    tmp_copy.unlink(missing_ok=True)
                name = "Documento_Oscurato_PDF-A-2b.pdf" if data.get("pdfa") is True else "Documento_Oscurato.pdf"
                self.respond(200, result, "application/pdf", name)
                return
            if path == "/api/edit-pdf/upload":
                content = self.request_body()
                raw_name = self.headers.get("X-Pdf-Name", "documento.pdf")
                raw_name = Path(unquote(raw_name.replace("\\", "/"))).name
                meta = self.server.edit_pdf_store.add_document(content, raw_name)
                self.respond(200, as_json(meta))
                return
            if path == "/api/edit-pdf/remove":
                data = self.request_json()
                if data.get("clearAll") is True:
                    self.server.edit_pdf_store.clear()
                    self.respond(200, as_json({"ok": True}))
                else:
                    removed = self.server.edit_pdf_store.remove_document(str(data.get("docId") or ""))
                    self.respond(200, as_json({"ok": True, "removed": removed}))
                return
            if path == "/api/edit-pdf/export":
                data = self.request_json()
                out_bytes, mime, out_name, meta = self.server.edit_pdf_store.export_workspace(
                    data.get("pages") or [],
                    mode=str(data.get("mode") or "single"),
                    ranges=data.get("ranges"),
                    output_name=str(data.get("outputName") or "Documento_Modificato"),
                    pdfa=data.get("pdfa") is True,
                )
                self.respond(
                    200,
                    out_bytes,
                    mime,
                    out_name,
                    extra_headers={
                        "X-Edit-Pdf-Count": str(int(meta.get("count") or 1)),
                        "X-Pdfa-Validated": "true" if meta.get("validated") else "false",
                        "X-Pdfa-Validator": str(meta.get("validator") or "none"),
                    },
                )
                return
            if path == "/api/edit-pdf/acroform/detect":
                data = self.request_json()
                cfg = config_store.load_config()
                result = self.server.edit_pdf_store.detect_acroform_fields(
                    data.get("pages") or [],
                    ai_fallback=bool(data.get("aiFallback", True)),
                    force_ai=bool(data.get("forceAi", False)),
                    use_ocr=bool(data.get("useOcr", True)),
                    ocr_preset=str(data.get("ocrPreset") or cfg.get("ocr_preset", "balanced")),
                )
                self.respond(200, as_json(result))
                return
            if path == "/api/edit-pdf/acroform/export":
                data = self.request_json()
                out_bytes, out_name, meta = self.server.edit_pdf_store.export_acroform_pdf(
                    data.get("pages") or [],
                    output_name=str(data.get("outputName") or "Modulo_Editabile"),
                    fields=data.get("fields"),
                )
                self.respond(
                    200,
                    out_bytes,
                    "application/pdf",
                    out_name,
                    extra_headers={
                        "X-Acroform-Fields-Count": str(int(meta.get("totalFields") or 0)),
                        "X-Acroform-Ai-Fields": str(int(meta.get("aiFields") or 0)),
                    },
                )
                return
            if path == "/api/edit-pdf/pagopa/detect":
                data = self.request_json()
                cfg = config_store.load_config()
                result = self.server.edit_pdf_store.detect_pagopa_notices(
                    data.get("pages") or [],
                    ai_fallback=bool(data.get("aiFallback", True)),
                    use_ocr=bool(data.get("useOcr", True)),
                    ocr_preset=str(data.get("ocrPreset") or cfg.get("ocr_preset", "balanced")),
                )
                self.respond(200, as_json(result))
                return
            if path == "/api/edit-pdf/pagopa/export":
                data = self.request_json()
                out_bytes, mime, out_name, meta = self.server.edit_pdf_store.export_pagopa_notices(
                    data.get("pages") or [],
                    data.get("notices"),
                    output_name=str(data.get("outputName") or "Avvisi_PagoPA"),
                    pdfa=data.get("pdfa") is True,
                    include_csv=bool(data.get("includeCsv", True)),
                )
                self.respond(
                    200,
                    out_bytes,
                    mime,
                    out_name,
                    extra_headers={
                        "X-Pagopa-Count": str(int(meta.get("count") or 0)),
                        "X-Pdfa-Validated": "true" if meta.get("validated") else "false",
                        "X-Pdfa-Validator": str(meta.get("validator") or "none"),
                    },
                )
                return
            if path == "/api/pdfa":
                # Il contenuto della richiesta è JSON e non contiene dati personali.
                data = self.request_json()
                slot = self._normalize_doc_slot(data.get("slot"))
                with self.server.lock:
                    source = self.get_doc(slot)
                    tmp_copy = Path(self.server.tmp.name) / f"pdfa_{uuid.uuid4().hex}_{Path(source).name}"
                    tmp_copy.write_bytes(Path(source).read_bytes())
                try:
                    result, report = convert_pdfa(tmp_copy)
                finally:
                    tmp_copy.unlink(missing_ok=True)
                if not report["preflight"]:
                    raise RuntimeError("Il controllo preliminare PDF/A non è stato superato")
                self.respond(
                    200,
                    result,
                    "application/pdf",
                    "Documento_PDF-A-2b.pdf",
                    extra_headers={
                        "X-Pdfa-Validated": "true" if report.get("validated") else "false",
                        "X-Pdfa-Validator": str(report.get("validator") or "preflight"),
                        "X-Pdfa-Format": str(report.get("format") or "PDF/A-2b"),
                    },
                )
                return
            if path == "/api/config/ai":
                data = json.loads(self.request_body())
                patch = {}
                if "addApiKey" in data:
                    patch["add_api_key"] = data.get("addApiKey")
                if "removeApiKeyId" in data:
                    patch["remove_api_key_id"] = data.get("removeApiKeyId")
                if "moveApiKey" in data:
                    patch["move_api_key"] = data.get("moveApiKey")
                if "aiModels" in data:
                    patch["ai_models"] = data.get("aiModels")
                if "resetAiModels" in data:
                    patch["reset_ai_models"] = bool(data.get("resetAiModels"))
                if "geminiApiKey" in data:
                    patch["gemini_api_key"] = data.get("geminiApiKey")
                if "geminiModels" in data:
                    patch["gemini_models"] = data.get("geminiModels")
                if "ocrMode" in data:
                    patch["ocr_mode"] = data.get("ocrMode")
                if "ocrPreset" in data:
                    patch["ocr_preset"] = data.get("ocrPreset")
                if "ocrRedactSeals" in data:
                    patch["ocr_redact_seals"] = data.get("ocrRedactSeals")
                if "piiExcludedTags" in data:
                    patch["pii_excluded_tags"] = data.get("piiExcludedTags")
                config_store.save_config(patch)
                self.respond(200, as_json(config_store.get_public_config()))
                return
            if path == "/api/config/dashboard":
                data = self.request_json()
                saved = config_store.save_dashboard_prefs(None if data.get("reset") is True else data)
                self.respond(200, as_json(saved))
                return
            if path == "/api/config/operator":
                data = self.request_json()
                saved = config_store.save_operator_profile(data, validate=True)
                self.respond(200, as_json(saved))
                return
            if path == "/api/trasparenza/instructions":
                data = json.loads(self.request_body())
                if data.get("reset") is True:
                    res = trasparenza_assistant.reset_normativa_md()
                else:
                    res = trasparenza_assistant.save_normativa_md(data.get("content", ""))
                self.respond(200, as_json(res))
                return
            if path == "/api/pii/suggest":
                data = self.request_json()
                slot = self._normalize_doc_slot(data.get("slot"))
                cfg = config_store.load_config()
                ocr_mode = data.get("ocrMode", cfg.get("ocr_mode", "auto"))
                ocr_preset = data.get("ocrPreset", cfg.get("ocr_preset", "balanced"))
                redact_seals = data.get("redactSeals", cfg.get("ocr_redact_seals", False))
                excluded_tags = data.get("excludedTags", cfg.get("pii_excluded_tags", []))
                use_model = bool(data.get("useModel", True))
                with self.server.lock:
                    source = self.get_doc(slot)
                    tmp_copy = Path(self.server.tmp.name) / f"pii_{uuid.uuid4().hex}_{Path(source).name}"
                    tmp_copy.write_bytes(Path(source).read_bytes())
                try:
                    result = pii_engine.suggest_pdf_redactions(
                        tmp_copy,
                        ocr_mode=ocr_mode,
                        ocr_preset=ocr_preset,
                        redact_seals=bool(redact_seals),
                        excluded_tags=excluded_tags,
                        use_model=use_model,
                    )
                finally:
                    tmp_copy.unlink(missing_ok=True)
                self.respond(200, as_json(result))
                return
            if path == "/api/pii/download-model":
                self.request_json()
                state = pii_engine.start_ner_download()
                self.respond(200, as_json(state))
                return
            if path == "/api/pii/download-ocr":
                self.request_json()
                state = pii_engine.start_ocr_download()
                self.respond(200, as_json(state))
                return
            if path == "/api/pii/uninstall-model":
                self.request_json()
                res = pii_engine.uninstall_ner_model()
                self.respond(200, as_json(res))
                return
            if path == "/api/pii/uninstall-ocr":
                self.request_json()
                res = pii_engine.uninstall_ocr_model()
                self.respond(200, as_json(res))
                return
            if path == "/api/ocr/run":
                data = self.request_json()
                slot = self._normalize_doc_slot(data.get("slot"))
                cfg = config_store.load_config()
                with self.server.lock:
                    meta = self.get_doc_slot_meta(slot)
                    source = Path(meta["source"])
                    filename = meta["filename"]
                    original_filename = meta["original_filename"] or filename
                    extracted_from_p7m = bool(meta["extracted_from_p7m"])
                    sig_flag = int(meta["sig_flag"])
                    tmp_copy = Path(self.server.tmp.name) / f"ocr_{uuid.uuid4().hex}_{Path(source).name}"
                    tmp_copy.write_bytes(Path(source).read_bytes())
                try:
                    result = ocr_tools.run_hybrid_ocr(
                        tmp_copy,
                        filename=filename,
                        mode=data.get("mode", "auto"),
                        preset=data.get("preset", cfg.get("ocr_preset", "balanced")),
                        ai_fallback=bool(data.get("aiFallback", True)),
                    )
                    result.pop("_pdfBytes", None)
                    result.pop("_rawPages", None)
                    result["filename"] = filename
                    result["originalFilename"] = original_filename
                    result["extractedFromP7m"] = extracted_from_p7m
                    if extracted_from_p7m or sig_flag > 0:
                        result["hasSignatures"] = True
                finally:
                    tmp_copy.unlink(missing_ok=True)
                self.respond(200, as_json(result))
                return
            if path == "/api/ocr/export":
                data = self.request_json()
                slot = self._normalize_doc_slot(data.get("slot"))
                cfg = config_store.load_config()
                fmt = str(data.get("format") or "pdf").strip().lower().lstrip(".")
                if fmt == "markdown":
                    fmt = "md"
                with self.server.lock:
                    meta = self.get_doc_slot_meta(slot)
                    source = Path(meta["source"])
                    filename = meta["filename"]
                    extracted_from_p7m = bool(meta["extracted_from_p7m"])
                    tmp_copy = Path(self.server.tmp.name) / f"ocrexport_{uuid.uuid4().hex}_{Path(source).name}"
                    tmp_copy.write_bytes(Path(source).read_bytes())
                try:
                    out_bytes, report = ocr_tools.export_ocr_document(
                        tmp_copy,
                        output_format=fmt,
                        filename=filename,
                        mode=data.get("mode", "auto"),
                        preset=data.get("preset", cfg.get("ocr_preset", "balanced")),
                        ai_fallback=bool(data.get("aiFallback", True)),
                    )
                finally:
                    tmp_copy.unlink(missing_ok=True)
                stem = clean_stem(Path(filename or "Documento").stem)
                if fmt == "docx":
                    mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                    out_name = f"{stem}_OCR.docx"
                elif fmt == "txt":
                    mime = "text/plain; charset=utf-8"
                    out_name = f"{stem}_OCR.txt"
                elif fmt == "md":
                    mime = "text/markdown; charset=utf-8"
                    out_name = f"{stem}_OCR.md"
                else:
                    mime = "application/pdf"
                    out_name = f"{stem}_OCR.pdf"
                self.respond(
                    200,
                    out_bytes,
                    mime,
                    out_name,
                    extra_headers={
                        "X-Ocr-Avg-Confidence": f"{float(report.get('avgConfidence', 0.0)):.4f}",
                        "X-Ocr-Ai-Fallback-Pages": str(len(report.get("aiFallbackPages") or [])),
                        "X-Ocr-Cache-Hits": str(int(report.get("cacheHits") or 0)),
                        "X-Ocr-Extracted-From-P7m": "true" if extracted_from_p7m else "false",
                    },
                )
                return
            if path == "/api/trasparenza/inspect":
                data = self.request_json()
                slot = self._normalize_doc_slot(data.get("slot"))
                cfg = config_store.load_config()
                with self.server.lock:
                    meta = self.get_doc_slot_meta(slot)
                    source = Path(meta["source"])
                    filename = meta["filename"]
                    pages = int(meta["num_pages"])
                    sig_flag = int(meta["sig_flag"])
                    extracted_from_p7m = bool(meta["extracted_from_p7m"])
                    tmp_copy = Path(self.server.tmp.name) / f"insp_{uuid.uuid4().hex}_{Path(source).name}"
                    tmp_copy.write_bytes(Path(source).read_bytes())
                try:
                    pdfa_info = inspect_pdfa(tmp_copy)
                    if extracted_from_p7m:
                        pdfa_info["extractedFromP7m"] = True
                        pdfa_info["hasSignatures"] = True
                    pii_result = pii_engine.suggest_pdf_redactions(
                        tmp_copy,
                        ocr_mode=data.get("ocrMode", cfg.get("ocr_mode", "auto")),
                        ocr_preset=data.get("ocrPreset", cfg.get("ocr_preset", "balanced")),
                        redact_seals=bool(data.get("redactSeals", cfg.get("ocr_redact_seals", False))),
                        excluded_tags=data.get("excludedTags", []),
                        use_model=bool(data.get("useModel", True)),
                    )
                finally:
                    tmp_copy.unlink(missing_ok=True)
                self.respond(200, as_json({
                    "filename": filename,
                    "pages": pages,
                    "signatureFlag": sig_flag,
                    "pdfa": pdfa_info,
                    "pii": pii_result,
                }))
                return
            if path == "/api/trasparenza/analyze":
                data = self.request_json()
                slot = self._normalize_doc_slot(data.get("slot"))
                with self.server.lock:
                    meta = self.get_doc_slot_meta(slot)
                    source = Path(meta["source"])
                    filename = meta["filename"]
                    tmp_copy = Path(self.server.tmp.name) / f"trasp_{uuid.uuid4().hex}_{clean_stem(filename)}.pdf"
                    tmp_copy.write_bytes(Path(source).read_bytes())
                try:
                    pdfa_info = data.get("pdfa") or inspect_pdfa(tmp_copy)
                    pii_summary = data.get("piiSummary")
                    if pii_summary is None:
                        pii_summary = pii_engine.suggest_pdf_redactions(tmp_copy, use_model=True)["summary"]
                    result = trasparenza_assistant.analyze_document_trasparenza(
                        [tmp_copy],
                        pdfa_info=pdfa_info,
                        pii_summary=pii_summary,
                    )
                finally:
                    tmp_copy.unlink(missing_ok=True)
                self.respond(200, as_json(result))
                return
            if path == "/api/trasparenza/chat":
                data = json.loads(self.request_body())
                slot = self._normalize_doc_slot(data.get("slot"))
                with self.server.lock:
                    meta = self.get_doc_slot_meta(slot)
                    source = Path(meta["source"])
                    filename = meta["filename"]
                    tmp_copy = Path(self.server.tmp.name) / f"chat_{uuid.uuid4().hex}_{clean_stem(filename)}.pdf"
                    tmp_copy.write_bytes(Path(source).read_bytes())
                try:
                    result = trasparenza_assistant.chat_trasparenza(
                        [tmp_copy],
                        history=data.get("history") or [],
                        initial_analysis=str(data.get("analysis") or ""),
                        pdfa_info=data.get("pdfa"),
                        pii_summary=data.get("piiSummary"),
                    )
                finally:
                    tmp_copy.unlink(missing_ok=True)
                self.respond(200, as_json(result))
                return
            if path == "/api/qr/generate":
                data = self.request_json()
                logo_source = str(data.get("logoSource") or "none").strip().lower()
                custom_bytes = None
                if logo_source == "upload":
                    custom_bytes = qr_tools.decode_base64_image(data.get("customLogoBase64", ""))
                qr_size = data.get("qrSize", qr_tools.DEFAULT_QR_SIZE)
                logo_size = data.get("logoSize", qr_tools.DEFAULT_LOGO_SIZE)
                png_bytes, _normalized_url = qr_tools.generate_qr_png(
                    data.get("url", ""),
                    qr_size=qr_size,
                    logo_source=logo_source,
                    logo_size=logo_size,
                    custom_logo_bytes=custom_bytes,
                )
                self.respond(200, png_bytes, "image/png", f"QR_{int(qr_size)}px.png")
                return
            if path == "/api/calendar/config":
                data = self.request_json()
                calendar_tools.save_calendar_config(data)
                self.respond(200, as_json(calendar_tools.get_calendar_state()))
                return
            if path == "/api/calendar/events":
                data = self.request_json()
                cfg = calendar_tools.get_calendar_config()
                if not cfg["rootDir"]:
                    raise ValueError("Configura prima la cartella SharePoint del calendario.")
                root = Path(cfg["rootDir"])
                repeat_weeks = int(data.get("repeatWeeks") or 1)
                event_payload = dict(data.get("event") if isinstance(data.get("event"), dict) else data)
                custom_sp = data.get("newSpace")
                if isinstance(custom_sp, dict) and str(custom_sp.get("name") or "").strip():
                    # "Altro": il valore resta solo sull'evento e NON entra nell'elenco predefinito degli spazi.
                    # Se coincide con uno spazio ufficiale (anche con refusi/abbreviazioni) viene ricondotto alla voce ufficiale.
                    resolved = calendar_tools.resolve_space_name(str(custom_sp.get("name") or ""), calendar_tools.load_spaces(root))
                    custom_name = resolved["name"] if resolved["status"] in ("exact", "auto") else str(custom_sp.get("name") or "").strip()
                    if custom_sp.get("target") == "backupSpace":
                        event_payload["backupSpace"] = custom_name
                    else:
                        event_payload["space"] = custom_name
                        if resolved["status"] not in ("exact", "auto"):
                            event_payload["spaceColor"] = str(custom_sp.get("color") or "#94a3b8")
                validate_required = bool(data.get("validateRequired", False))
                existing_id = str(event_payload.get("id") or "").strip()
                old_years = calendar_tools.event_years_by_ids(root, [existing_id]) if existing_id else set()
                saved = calendar_tools.save_event(
                    root,
                    event_payload,
                    repeat_weeks=repeat_weeks,
                    validate_required=validate_required,
                    expected_updated_at=data.get("expectedUpdatedAt"),
                    session_id=str(data.get("sessionId") or ""),
                )
                export_res = None
                if cfg.get("autoExport"):
                    export_res = calendar_tools.publish_exports(root, cfg, extra_years=old_years)
                state = calendar_tools.get_calendar_state()
                self.respond(200, as_json({"saved": saved, "exportResult": export_res, "state": state}))
                return
            if path == "/api/calendar/events/cleanup-duplicates":
                self.request_json()
                cfg = calendar_tools.get_calendar_config()
                if not cfg["rootDir"]:
                    raise ValueError("Configura prima la cartella SharePoint del calendario.")
                root = Path(cfg["rootDir"])
                old_years: set[int] = set()
                for ev in calendar_tools.load_events(root):
                    old_years |= calendar_tools._event_years(ev)
                cleanup_res = calendar_tools.cleanup_duplicates(root)
                export_res = None
                if cleanup_res.get("removedCount", 0) > 0 and cfg.get("autoExport"):
                    export_res = calendar_tools.publish_exports(root, cfg, extra_years=old_years)
                state = calendar_tools.get_calendar_state()
                self.respond(200, as_json({"cleanupResult": cleanup_res, "exportResult": export_res, "state": state}))
                return
            if path == "/api/calendar/events/clear":
                self.request_json()
                cfg = calendar_tools.get_calendar_config()
                if not cfg["rootDir"]:
                    raise ValueError("Configura prima la cartella SharePoint del calendario.")
                root = Path(cfg["rootDir"])
                clear_res = calendar_tools.clear_all_events_with_backup(root, cfg)
                state = calendar_tools.get_calendar_state()
                self.respond(200, as_json({"removedCount": clear_res.get("removedCount", 0), "clearResult": clear_res, "state": state}))
                return
            if path == "/api/calendar/events/normalize-texts":
                self.request_json()
                cfg = calendar_tools.get_calendar_config()
                if not cfg["rootDir"]:
                    raise ValueError("Configura prima la cartella SharePoint del calendario.")
                root = Path(cfg["rootDir"])
                updated_count = calendar_tools.normalize_all_event_texts(root)
                export_res = None
                if updated_count > 0 and cfg.get("autoExport"):
                    export_res = calendar_tools.publish_exports(root, cfg)
                state = calendar_tools.get_calendar_state()
                self.respond(200, as_json({"updatedCount": updated_count, "exportResult": export_res, "state": state}))
                return
            if path == "/api/calendar/events/anc-notified":
                data = self.request_json()
                cfg = calendar_tools.get_calendar_config()
                if not cfg["rootDir"]:
                    raise ValueError("Configura prima la cartella SharePoint del calendario.")
                root = Path(cfg["rootDir"])
                updated = calendar_tools.mark_anc_notified(
                    root,
                    str(data.get("id") or ""),
                    notified=bool(data.get("notified", True)),
                    session_id=str(data.get("sessionId") or ""),
                )
                state = calendar_tools.get_calendar_state()
                self.respond(200, as_json({"event": updated, "state": state}))
                return
            if path == "/api/calendar/events/move":
                data = self.request_json()
                cfg = calendar_tools.get_calendar_config()
                if not cfg["rootDir"]:
                    raise ValueError("Configura prima la cartella SharePoint del calendario.")
                root = Path(cfg["rootDir"])
                ev_id = str(data.get("id") or "")
                old_years = calendar_tools.event_years_by_ids(root, [ev_id])
                moved = calendar_tools.move_event(
                    root,
                    ev_id,
                    str(data.get("startDate") or ""),
                    expected_updated_at=data.get("expectedUpdatedAt"),
                    session_id=str(data.get("sessionId") or ""),
                )
                export_res = None
                if cfg.get("autoExport"):
                    export_res = calendar_tools.publish_exports(root, cfg, extra_years=old_years)
                state = calendar_tools.get_calendar_state()
                self.respond(200, as_json({"event": moved, "exportResult": export_res, "state": state}))
                return
            if path == "/api/calendar/events/delete":
                data = self.request_json()
                cfg = calendar_tools.get_calendar_config()
                if not cfg["rootDir"]:
                    raise ValueError("Configura prima la cartella SharePoint del calendario.")
                root = Path(cfg["rootDir"])
                years = calendar_tools.event_years_by_ids(root, [str(data.get("id") or "")])
                deleted = calendar_tools.delete_event(
                    root,
                    str(data.get("id") or ""),
                    expected_updated_at=data.get("expectedUpdatedAt"),
                    session_id=str(data.get("sessionId") or ""),
                )
                export_res = None
                if deleted and cfg.get("autoExport"):
                    export_res = calendar_tools.publish_exports(root, cfg, extra_years=years)
                state = calendar_tools.get_calendar_state()
                self.respond(200, as_json({"deleted": deleted, "exportResult": export_res, "state": state}))
                return
            if path == "/api/calendar/events/delete-many":
                data = self.request_json()
                cfg = calendar_tools.get_calendar_config()
                if not cfg["rootDir"]:
                    raise ValueError("Configura prima la cartella SharePoint del calendario.")
                root = Path(cfg["rootDir"])
                res = calendar_tools.delete_events(
                    root,
                    [str(x) for x in (data.get("ids") or [])],
                    session_id=str(data.get("sessionId") or ""),
                )
                export_res = None
                if res.get("deletedCount", 0) and cfg.get("autoExport"):
                    export_res = calendar_tools.publish_exports(root, cfg, extra_years=set(res.get("years") or []))
                del_locked = list(res.get("locked") or [])
                if del_locked:
                    if export_res is None:
                        export_res = {"written": [], "yearWritten": [], "removedFiles": [], "locked": del_locked}
                    else:
                        export_res["locked"] = list(export_res.get("locked") or []) + del_locked
                state = calendar_tools.get_calendar_state()
                self.respond(200, as_json({"deletedCount": res.get("deletedCount", 0), "locked": del_locked, "exportResult": export_res, "state": state}))
                return
            if path == "/api/calendar/events/export-selected":
                data = self.request_json()
                cfg = calendar_tools.get_calendar_config()
                if not cfg["rootDir"]:
                    raise ValueError("Configura prima la cartella SharePoint del calendario.")
                import calendar_exporters
                content, name, mime = calendar_exporters.export_events(
                    Path(cfg["rootDir"]),
                    [str(x) for x in (data.get("ids") or [])],
                    str(data.get("format") or ""),
                    filter_name=str(data.get("filterName") or "").strip(),
                )
                self.respond(200, content, mime, name)
                return
            if path == "/api/calendar/stats/report":
                data = self.request_json()
                cfg = calendar_tools.get_calendar_config()
                if not cfg["rootDir"]:
                    raise ValueError("Configura prima la cartella SharePoint del calendario.")
                import calendar_stats_report
                raw_ids = data.get("eventIds")
                event_ids = [str(x) for x in raw_ids] if isinstance(raw_ids, list) else None
                content, name, mime = calendar_stats_report.build_custom_stats_report(
                    Path(cfg["rootDir"]),
                    title=str(data.get("title") or "").strip(),
                    fmt=str(data.get("format") or "pdf"),
                    sections=data.get("sections") if isinstance(data.get("sections"), dict) else {},
                    event_ids=event_ids,
                    filter_summary=data.get("filterSummary") if isinstance(data.get("filterSummary"), dict) else {},
                )
                self.respond(200, content, mime, name)
                return
            if path in ("/api/calendar/trash/restore", "/api/calendar/trash/delete", "/api/calendar/trash/delete-all"):
                data = self.request_json()
                cfg = calendar_tools.get_calendar_config()
                if not cfg["rootDir"]:
                    raise ValueError("Configura prima la cartella SharePoint del calendario.")
                root = Path(cfg["rootDir"])
                result: dict = {}
                export_res = None
                if path.endswith("/restore"):
                    result = calendar_tools.restore_trash_snapshot(root, str(data.get("id") or ""))
                    if result.get("restoredCount", 0):
                        export_res = calendar_tools.publish_exports(root, cfg)
                elif path.endswith("/delete-all"):
                    result = {"deletedCount": calendar_tools.delete_all_trash(root)}
                else:
                    result = {"deleted": calendar_tools.delete_trash_snapshot(root, str(data.get("id") or ""))}
                state = calendar_tools.get_calendar_state()
                self.respond(200, as_json({"result": result, "exportResult": export_res, "state": state}))
                return
            if path == "/api/calendar/spaces":
                data = self.request_json()
                cfg = calendar_tools.get_calendar_config()
                if not cfg["rootDir"]:
                    raise ValueError("Configura prima la cartella SharePoint del calendario.")
                root = Path(cfg["rootDir"])
                calendar_tools.save_spaces(root, data.get("spaces") or [])
                export_res = None
                if cfg.get("autoExport"):
                    export_res = calendar_tools.publish_exports(root, cfg)
                state = calendar_tools.get_calendar_state()
                self.respond(200, as_json({"exportResult": export_res, "state": state}))
                return
            if path == "/api/calendar/export":
                self.request_json()
                cfg = calendar_tools.get_calendar_config()
                if not cfg["rootDir"]:
                    raise ValueError("Configura prima la cartella SharePoint del calendario.")
                root = Path(cfg["rootDir"])
                export_res = calendar_tools.publish_exports(root, cfg)
                state = calendar_tools.get_calendar_state()
                self.respond(200, as_json({"exportResult": export_res, "state": state}))
                return
            if path == "/api/calendar/refresh":
                self.request_json()
                self.respond(200, as_json(calendar_tools.refresh_calendar_from_sharepoint()))
                return
            if path == "/api/calendar/locks/acquire":
                data = self.request_json()
                cfg = calendar_tools.get_calendar_config()
                if not cfg["rootDir"]:
                    raise ValueError("Configura prima la cartella SharePoint del calendario.")
                root = Path(cfg["rootDir"])
                res = calendar_tools.acquire_event_lock(
                    root,
                    str(data.get("eventId") or ""),
                    session_id=str(data.get("sessionId") or ""),
                )
                self.respond(200, as_json({**res, "eventLocks": calendar_tools.list_event_locks(root)}))
                return
            if path == "/api/calendar/locks/release":
                data = self.request_json()
                cfg = calendar_tools.get_calendar_config()
                if not cfg["rootDir"]:
                    self.respond(200, as_json({"released": False, "eventLocks": {}}))
                    return
                root = Path(cfg["rootDir"])
                ev_id = str(data.get("eventId") or "").strip()
                sid = str(data.get("sessionId") or "")
                released = calendar_tools.release_event_lock(root, ev_id, session_id=sid) if ev_id else False
                self.respond(200, as_json({"released": released, "eventLocks": calendar_tools.list_event_locks(root)}))
                return
            if path == "/api/calendar/backup/shutdown":
                self.request_json()
                self.respond(200, as_json(calendar_tools.backup_calendar_on_shutdown()))
                return
            if path == "/api/calendar/exports/save-to-folder":
                data = self.request_json()
                file_ids = [str(x) for x in (data.get("fileIds") or [])] if isinstance(data, dict) else []
                dest_dir = str(data.get("destinationDir") or "") if isinstance(data, dict) else ""
                self.respond(200, as_json(calendar_tools.save_export_files_to_folder(file_ids, dest_dir)))
                return
            if path == "/api/calendar/exports/download-zip":
                data = self.request_json()
                file_ids = [str(x) for x in (data.get("fileIds") or [])] if isinstance(data, dict) else []
                zip_bytes = calendar_tools.build_export_files_zip(file_ids)
                self.respond(200, zip_bytes, "application/zip", "Calendari_SharePoint.zip")
                return
            if path == "/api/calendar/import":
                qs = parse_qs(urlparse(self.path).query)
                commit = (qs.get("commit", ["0"])[0] or "0") == "1"
                mode = (qs.get("mode", ["auto"])[0] or "auto").strip().lower()
                raw_name = self.headers.get("X-Calendar-Filename", "calendario.pdf")
                filename = Path(unquote(raw_name.replace("\\", "/"))).name
                content = self.request_body()
                cfg = calendar_tools.get_calendar_config()
                root = Path(cfg["rootDir"]) if cfg["rootDir"] else None
                res = calendar_tools.import_events_from_bytes(filename, content, root, commit=commit, mode=mode)
                export_res = None
                if commit and root and res.get("importedCount", 0) > 0 and cfg.get("autoExport"):
                    export_res = calendar_tools.publish_exports(root, cfg)
                state = calendar_tools.get_calendar_state()
                self.respond(200, as_json({"importResult": res, "exportResult": export_res, "state": state}))
                return
            if path == "/api/calendar/import/commit":
                data = self.request_json()
                cfg = calendar_tools.get_calendar_config()
                if not cfg["rootDir"]:
                    raise ValueError("Configura prima la cartella SharePoint del calendario.")
                root = Path(cfg["rootDir"])
                events_payload = data.get("events") if isinstance(data, dict) else []
                res = calendar_tools.commit_imported_events(root, events_payload if isinstance(events_payload, list) else [])
                export_res = None
                if res.get("importedCount", 0) > 0 and cfg.get("autoExport"):
                    export_res = calendar_tools.publish_exports(root, cfg)
                state = calendar_tools.get_calendar_state()
                self.respond(200, as_json({"importResult": res, "exportResult": export_res, "state": state}))
                return
            if path == "/api/startup/remote-version-policy":
                data = self.request_json()
                startup_safety.set_remote_version_policy(data if isinstance(data, dict) else None)
                self.respond(200, as_json(startup_safety.run_startup_safety_checks(run_migration=False)))
                return
            if path == "/api/startup/paths/repair":
                data = self.request_json()
                patch = {}
                for key in ("rootDir", "centroSocialeSecondaryDir", "bibliotecaSecondaryDir", "salaProvveditoriSecondaryDir"):
                    if key in data:
                        patch[key] = data.get(key) or ""
                if patch:
                    calendar_tools.save_calendar_config(patch)
                safety = startup_safety.run_startup_safety_checks(run_migration=True)
                if not safety["versionPolicy"]["blocked"] and "root" not in safety["paths"]["suspendedSyncTargets"] and "database" not in safety["paths"]["suspendedSyncTargets"]:
                    calendar_tools.sync_calendar_on_startup()
                state = calendar_tools.get_calendar_state()
                self.respond(200, as_json({"safety": safety, "calendarState": state}))
                return
            if path == "/api/startup/legacy-residues/archive":
                data = self.request_json()
                raw_paths = data.get("paths") if isinstance(data, dict) else None
                paths = [str(p) for p in raw_paths] if isinstance(raw_paths, list) else None
                res = startup_safety.archive_legacy_residues(paths)
                self.respond(200, as_json(res))
                return
            if path == "/api/startup/legacy-residues/ignore":
                data = self.request_json()
                raw_paths = data.get("paths") if isinstance(data, dict) else None
                paths = [str(p) for p in raw_paths] if isinstance(raw_paths, list) else None
                res = startup_safety.ignore_legacy_residues(paths)
                self.respond(200, as_json(res))
                return
            self.fail("Funzione non disponibile", 404)
        except calendar_tools.CalendarConflictError as exc:
            self.respond(409, as_json({
                "error": str(exc),
                "code": exc.code,
                "holderName": exc.holder_name,
                "at": exc.at,
            }))
        except startup_safety.VersionBlockedError as exc:
            self.respond(426, as_json({
                "error": str(exc),
                "code": "VERSION_BLOCKED",
                "versionPolicy": exc.policy,
            }))
        except Exception as exc:
            if os.getenv("PDF_SUITE_DEBUG") == "1":
                traceback.print_exc()
            self.fail(exc)


def main():
    port = int(os.getenv("PDF_SUITE_PORT", "8765"))
    try:
        server = Server(("127.0.0.1", port), Handler)
    except OSError:
        print(f"La porta locale {port} è già occupata. Chiudi altre istanze o imposta PDF_SUITE_PORT.")
        return 1
    url = f"http://127.0.0.1:{port}/"
    print("Assistente PA - Server locale")
    print("Interfaccia: " + url)
    print("Per terminare: CTRL+C")
    atexit.register(calendar_tools.backup_calendar_on_shutdown)

    def _handle_sigterm(_signum, _frame):
        raise KeyboardInterrupt()

    if hasattr(signal, "SIGTERM"):
        try:
            signal.signal(signal.SIGTERM, _handle_sigterm)
        except Exception:
            pass

    if os.getenv("PDF_SUITE_NO_BROWSER") != "1":
        Timer(1.0, lambda: webbrowser.open(url)).start()
    Thread(target=calendar_tools.sync_calendar_on_startup, daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nChiusura in corso...")
    finally:
        try:
            calendar_tools.backup_calendar_on_shutdown()
        except Exception:
            pass
        server.server_close()
        server.tmp.cleanup()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

