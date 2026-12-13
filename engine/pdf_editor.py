"""Motore deterministico locale per Edit PDF.

Supporta upload multiplo di `.pdf`, `.pdf.p7m` e `.p7m` (con sbustamento
centralizzato tramite `engine/core/p7m.py`), rendering miniature/anteprime,
riordino/unione/combinazione pagine da file diversi, split per ogni pagina o
per intervalli personalizzati, annotazioni testuali dirette su pagina ed
esportazione opzionale in formato PDF/A-2b.
Non modifica mai i file sorgente originali e non effettua chiamate di rete.
"""
from __future__ import annotations

import csv
import html
import io
import re
import tempfile
import threading
import uuid
import zipfile
from pathlib import Path
from typing import Any

import pymupdf as fitz

try:
    from core.ai_adapter import Sha256DiskCache
    from core.p7m import unwrap_document_bytes
    from core.schemas import AcroFormField
except ImportError:  # pragma: no cover - fallback import da root repository
    from engine.core.ai_adapter import Sha256DiskCache
    from engine.core.p7m import unwrap_document_bytes
    from engine.core.schemas import AcroFormField

try:
    from document_tools import (
        convert_docx_to_pdf_bytes,
        convert_pdfa,
        is_docx_bytes,
        is_docx_filename,
    )
except ImportError:  # pragma: no cover - fallback import da root repository
    from engine.document_tools import (
        convert_docx_to_pdf_bytes,
        convert_pdfa,
        is_docx_bytes,
        is_docx_filename,
    )

try:
    import pdf_acroform
    import pdf_pagopa
except ImportError:  # pragma: no cover - fallback import da root repository
    from engine import pdf_acroform, pdf_pagopa

MAX_EDIT_DOCS = 40
MAX_EXPORT_PAGES = 1000
MAX_ANNOTATIONS_PER_PAGE = 100
MAX_ANNOTATION_TEXT_LEN = 4000

_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_DOC_ID_RE = re.compile(r"^[A-Za-z0-9_-]{4,64}$")


def sanitize_output_stem(name: str, fallback: str = "Documento") -> str:
    """Normalizza il nome base di un PDF esportato rimuovendo estensioni e caratteri non validi."""
    raw = str(name or "").strip()
    raw = re.sub(r"(\.p7m)+$", "", raw, flags=re.IGNORECASE)
    raw = re.sub(r"\.(pdf|docx)$", "", raw, flags=re.IGNORECASE)
    cleaned = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", raw).strip(" .")
    return cleaned[:100] or fallback


def parse_page_range_spec(spec: str, total_pages: int) -> list[int]:
    """Analizza una specifica di pagine (es. '1-3, 5, 7-8') restituendo gli indici 1-based."""
    if total_pages < 1:
        raise ValueError("Il workspace non contiene pagine da esportare.")
    raw = str(spec or "").strip()
    if not raw:
        raise ValueError("Inserisci un intervallo di pagine (es. 1-3 oppure 1, 4).")

    tokens = [tok.strip() for tok in re.split(r"[,;]+", raw) if tok.strip()]
    if not tokens:
        raise ValueError("Intervallo di pagine vuoto o non valido.")

    pages: list[int] = []
    for tok in tokens:
        normalized = tok.replace("\u2013", "-").replace("\u2014", "-")
        if "-" in normalized:
            parts = [p.strip() for p in normalized.split("-")]
            if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
                raise ValueError(f"Intervallo non valido: «{tok}». Usa il formato A-B (es. 1-3).")
            start, end = int(parts[0]), int(parts[1])
            if start < 1 or end > total_pages or start > end:
                raise ValueError(
                    f"Intervallo «{tok}» fuori dai limiti (pagine disponibili: 1–{total_pages})."
                )
            pages.extend(range(start, end + 1))
        else:
            if not normalized.isdigit():
                raise ValueError(f"Numero di pagina non valido: «{tok}».")
            page_no = int(normalized)
            if page_no < 1 or page_no > total_pages:
                raise ValueError(
                    f"Pagina {page_no} fuori dai limiti (pagine disponibili: 1–{total_pages})."
                )
            pages.append(page_no)

    if not pages:
        raise ValueError("Nessuna pagina selezionata nell'intervallo.")
    return pages


def _validate_annotations(raw_annotations: Any) -> list[dict[str, Any]]:
    """Valida e normalizza la lista di annotazioni testuali per una singola pagina."""
    if raw_annotations is None:
        return []
    if not isinstance(raw_annotations, list):
        raise ValueError("Le annotazioni della pagina devono essere una lista.")
    if len(raw_annotations) > MAX_ANNOTATIONS_PER_PAGE:
        raise ValueError(f"Limite massimo di {MAX_ANNOTATIONS_PER_PAGE} annotazioni per pagina superato.")

    validated: list[dict[str, Any]] = []
    for item in raw_annotations:
        if not isinstance(item, dict):
            raise ValueError("Formato annotazione non valido.")
        text = str(item.get("text") or "")
        if not text.strip():
            continue
        if len(text) > MAX_ANNOTATION_TEXT_LEN:
            raise ValueError("Testo dell'annotazione troppo lungo (max 4000 caratteri).")

        try:
            x = float(item.get("x", 0.1))
            y = float(item.get("y", 0.1))
        except (TypeError, ValueError) as exc:
            raise ValueError("Coordinate annotazione non valide.") from exc
        if not (0.0 <= x <= 0.99 and 0.0 <= y <= 0.99):
            raise ValueError("Le coordinate dell'annotazione devono essere comprese tra 0 e 1.")

        raw_w = item.get("width")
        raw_h = item.get("height")
        default_w = min(0.45, max(0.12, 1.0 - x))
        default_h = max(0.08, 1.0 - y)
        try:
            width = float(default_w if raw_w is None else raw_w)
            height = float(default_h if raw_h is None else raw_h)
        except (TypeError, ValueError) as exc:
            raise ValueError("Dimensioni annotazione non valide.") from exc
        width = max(0.04, min(1.0 - x, width))
        height = max(0.02, min(1.0 - y, height))

        try:
            font_size = float(item.get("fontSize", 12.0))
        except (TypeError, ValueError) as exc:
            raise ValueError("Dimensione font annotazione non valida.") from exc
        font_size = max(6.0, min(72.0, font_size))

        color = str(item.get("color") or "#111827").strip()
        if not _HEX_COLOR_RE.fullmatch(color):
            color = "#111827"

        bg = str(item.get("background") or "none").strip()
        if bg.lower() in ("none", "transparent", ""):
            bg_norm = "none"
        elif _HEX_COLOR_RE.fullmatch(bg):
            bg_norm = bg
        else:
            bg_norm = "none"

        validated.append({
            "text": text,
            "x": x,
            "y": y,
            "width": width,
            "height": height,
            "fontSize": font_size,
            "color": color,
            "background": bg_norm,
            "bold": bool(item.get("bold", False)),
        })
    return validated


def _apply_text_annotations(page: fitz.Page, annotations: list[dict[str, Any]]) -> None:
    """Scrive annotazioni testuali sul rettangolo visibile della pagina con `insert_htmlbox`."""
    if not annotations:
        return
    w = float(page.rect.width)
    h = float(page.rect.height)
    for ann in annotations:
        x0 = ann["x"] * w
        y0 = ann["y"] * h
        x1 = min(w - 2.0, max(x0 + 24.0, x0 + ann["width"] * w))
        y1 = min(h - 2.0, max(y0 + ann["fontSize"] * 1.5, y0 + ann["height"] * h))
        if x1 <= x0 + 4.0:
            x0 = max(0.0, w - 28.0)
            x1 = max(x0 + 24.0, w - 2.0)
        if y1 <= y0 + 4.0:
            y0 = max(0.0, h - ann["fontSize"] * 1.6)
            y1 = max(y0 + ann["fontSize"] * 1.5, h - 2.0)

        rect = fitz.Rect(x0, y0, x1, y1)
        escaped = html.escape(ann["text"]).replace("\n", "<br/>")
        css_parts = [
            "font-family: sans-serif;",
            f"font-size: {ann['fontSize']:.2f}pt;",
            "line-height: 1.25;",
            f"color: {ann['color']};",
            "word-break: break-word;",
        ]
        if ann["bold"]:
            css_parts.append("font-weight: 700;")
        if ann["background"] != "none":
            css_parts.append(f"background: {ann['background']}; padding: 2pt 4pt;")
        css = "div { " + " ".join(css_parts) + " }"
        page.insert_htmlbox(rect, f"<div>{escaped}</div>", css=css, scale_low=0.4)


class EditPdfSessionStore:
    """Archivio temporaneo thread-safe dei documenti caricati in Edit PDF."""

    def __init__(self, base_dir: Path):
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._docs: dict[str, dict[str, Any]] = {}

    def _get_doc_path(self, doc_id: str) -> Path:
        clean_id = str(doc_id or "").strip()
        if not _DOC_ID_RE.fullmatch(clean_id):
            raise ValueError("Identificativo documento non valido.")
        entry = self._docs.get(clean_id)
        if not entry:
            raise ValueError("Documento non trovato o rimosso dalla sessione.")
        path = Path(entry["path"])
        if not path.is_file():
            raise ValueError("File temporaneo del documento non disponibile.")
        return path

    def add_document(self, raw_bytes: bytes, filename: str = "documento.pdf") -> dict[str, Any]:
        """Valida e registra un `.pdf`, `.p7m`/`.pdf.p7m` o `.docx` (convertito via Word COM)."""
        unwrapped = unwrap_document_bytes(raw_bytes, filename, require_pdf=False)
        if is_docx_filename(unwrapped.filename) or is_docx_bytes(unwrapped.payload):
            pdf_bytes, docx_engine = convert_docx_to_pdf_bytes(unwrapped.payload, unwrapped.filename)
            converted_from_docx = True
            final_filename = f"{sanitize_output_stem(unwrapped.filename, fallback='Documento')}.pdf"
        else:
            if not unwrapped.is_pdf:
                unwrapped = unwrap_document_bytes(raw_bytes, filename, require_pdf=True)
            pdf_bytes = unwrapped.payload
            converted_from_docx = False
            docx_engine = ""
            final_filename = unwrapped.filename

        with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
            if doc.needs_pass or not doc.is_pdf or doc.page_count < 1:
                raise ValueError("Il documento PDF è vuoto, cifrato o protetto da password.")
            page_count = doc.page_count
            sig_flag = doc.get_sigflags() if hasattr(doc, "get_sigflags") else -1
            page_sizes = [
                {
                    "page": idx + 1,
                    "width": round(float(p.rect.width), 2),
                    "height": round(float(p.rect.height), 2),
                    "rotation": int(p.rotation),
                }
                for idx, p in enumerate(doc)
            ]
            scanned_pages = [
                idx + 1
                for idx, p in enumerate(doc)
                if sum(ch.isalnum() for ch in (p.get_text() or "")) < 20
            ]
            pagopa_hint = pdf_pagopa.quick_detect_pagopa_document(doc)

        if unwrapped.extracted_from_p7m and (sig_flag is None or sig_flag <= 0):
            sig_flag = 1
        has_signatures = bool((sig_flag is not None and sig_flag > 0) or unwrapped.extracted_from_p7m)

        with self._lock:
            if len(self._docs) >= MAX_EDIT_DOCS:
                raise ValueError(f"Limite massimo di {MAX_EDIT_DOCS} documenti caricati contemporaneamente.")
            doc_id = uuid.uuid4().hex[:12]
            target = self.base_dir / f"{doc_id}.pdf"
            target.write_bytes(pdf_bytes)
            meta = {
                "docId": doc_id,
                "filename": final_filename,
                "originalFilename": unwrapped.original_filename,
                "pages": page_count,
                "signatureFlag": int(sig_flag if sig_flag is not None else -1),
                "hasSignatures": has_signatures,
                "extractedFromP7m": bool(unwrapped.extracted_from_p7m),
                "p7mLayers": int(unwrapped.p7m_layers),
                "convertedFromDocx": converted_from_docx,
                "docxEngine": docx_engine,
                "scannedPages": scanned_pages,
                "isScanned": len(scanned_pages) > 0,
                "pagopaHint": pagopa_hint,
                "pageSizes": page_sizes,
            }
            self._docs[doc_id] = {**meta, "path": str(target)}
            return meta

    def remove_document(self, doc_id: str) -> bool:
        """Rimuove un documento dalla sessione e cancella il file temporaneo."""
        clean_id = str(doc_id or "").strip()
        with self._lock:
            entry = self._docs.pop(clean_id, None)
        if not entry:
            return False
        Path(entry["path"]).unlink(missing_ok=True)
        return True

    def clear(self) -> None:
        """Svuota tutti i documenti temporanei della sessione Edit PDF."""
        with self._lock:
            entries = list(self._docs.values())
            self._docs.clear()
        for entry in entries:
            Path(entry["path"]).unlink(missing_ok=True)

    def render_page(
        self,
        doc_id: str,
        page_no: int,
        *,
        thumbnail: bool = False,
        high_resolution: bool = False,
    ) -> bytes:
        """Rasterizza una pagina (miniatura o anteprima) in PNG."""
        with self._lock:
            path = self._get_doc_path(doc_id)
            with fitz.open(path) as doc:
                if page_no < 1 or page_no > doc.page_count:
                    raise ValueError("Pagina inesistente.")
                page = doc[page_no - 1]
                maxw = 180 if thumbnail else (1800 if high_resolution else 1000)
                scale = min(3.1 if high_resolution and not thumbnail else 2.1, maxw / max(float(page.rect.width), 1.0))
                pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
                return pix.tobytes("png")

    def _normalize_page_specs(self, page_specs: Any) -> list[dict[str, Any]]:
        if not isinstance(page_specs, list) or not page_specs:
            raise ValueError("Nessuna pagina presente nel documento da esportare.")
        if len(page_specs) > MAX_EXPORT_PAGES:
            raise ValueError(f"Limite massimo di {MAX_EXPORT_PAGES} pagine per esportazione superato.")

        normalized: list[dict[str, Any]] = []
        for idx, spec in enumerate(page_specs, start=1):
            if not isinstance(spec, dict):
                raise ValueError(f"Specifica pagina #{idx} non valida.")
            doc_id = str(spec.get("docId") or "").strip()
            src_page = spec.get("sourcePage")
            if type(src_page) is not int or src_page < 1:
                raise ValueError(f"Numero pagina sorgente non valido alla posizione {idx}.")
            annotations = _validate_annotations(spec.get("annotations"))
            raw_fields = spec.get("formFields")
            form_fields: list[dict[str, Any]] | None = None
            if raw_fields is not None:
                if not isinstance(raw_fields, list):
                    raise ValueError(f"I campi AcroForm della pagina #{idx} devono essere una lista.")
                form_fields = []
                for field_item in raw_fields:
                    if not isinstance(field_item, dict):
                        raise ValueError(f"Campo AcroForm non valido alla pagina #{idx}.")
                    validated_field = AcroFormField.from_dict({**field_item, "page": idx})
                    form_fields.append(validated_field.to_dict())
            normalized.append({
                "docId": doc_id,
                "sourcePage": src_page,
                "annotations": annotations,
                "formFields": form_fields,
            })
        return normalized

    def _resolve_page_entries_locked(self, normalized_pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        entries: list[dict[str, Any]] = []
        page_counts: dict[str, int] = {}
        path_cache: dict[str, Path] = {}
        for item in normalized_pages:
            doc_id = item["docId"]
            if doc_id not in path_cache:
                path = self._get_doc_path(doc_id)
                path_cache[doc_id] = path
                with fitz.open(path) as d:
                    page_counts[doc_id] = d.page_count
            if item["sourcePage"] > page_counts[doc_id]:
                raise ValueError(
                    f"Pagina {item['sourcePage']} fuori intervallo per il documento selezionato."
                )
            entries.append({
                "docId": doc_id,
                "sourcePage": item["sourcePage"],
                "path": str(path_cache[doc_id]),
            })
        return entries

    def _build_pdf_locked(
        self,
        normalized_pages: list[dict[str, Any]],
        *,
        pdfa: bool = False,
        include_form_fields: bool = True,
    ) -> tuple[bytes, dict[str, Any]]:
        opened: dict[str, fitz.Document] = {}
        has_widgets = False
        used_widget_names: set[str] = set()
        try:
            for item in normalized_pages:
                doc_id = item["docId"]
                if doc_id not in opened:
                    path = self._get_doc_path(doc_id)
                    opened[doc_id] = fitz.open(path)
                src_doc = opened[doc_id]
                if item["sourcePage"] > src_doc.page_count:
                    raise ValueError(
                        f"Pagina {item['sourcePage']} fuori intervallo per il documento selezionato."
                    )

            with fitz.open() as out:
                for page_idx_1b, item in enumerate(normalized_pages, start=1):
                    src_doc = opened[item["docId"]]
                    p_idx = item["sourcePage"] - 1
                    out.insert_pdf(src_doc, from_page=p_idx, to_page=p_idx, links=True, annots=True)
                    out_page = out[-1]
                    if item["annotations"]:
                        _apply_text_annotations(out_page, item["annotations"])
                    if include_form_fields and not pdfa and item.get("formFields") is not None:
                        applied = pdf_acroform.apply_acroform_fields_to_page(
                            out_page,
                            item["formFields"],
                            used_names=used_widget_names,
                            page_number=page_idx_1b,
                        )
                        if applied > 0:
                            has_widgets = True
                if has_widgets and hasattr(out, "need_appearances"):
                    out.need_appearances(True)
                raw_out = out.tobytes(garbage=4, deflate=True, clean=True)
        finally:
            for src_doc in opened.values():
                src_doc.close()

        if not pdfa:
            return raw_out, {"pdfa": False, "validated": False, "validator": "none"}

        with tempfile.TemporaryDirectory(prefix="edit_pdfa_", dir=self.base_dir) as tmpdir:
            intermediate = Path(tmpdir) / "edited.pdf"
            intermediate.write_bytes(raw_out)
            pdfa_bytes, report = convert_pdfa(intermediate)
            if not report.get("preflight"):
                raise RuntimeError("Il controllo preliminare PDF/A non è stato superato.")
            return pdfa_bytes, {
                "pdfa": True,
                "validated": bool(report.get("validated")),
                "validator": str(report.get("validator") or "preflight"),
                "format": str(report.get("format") or "PDF/A-2b"),
            }

    def build_pdf_bytes(self, page_specs: list[dict[str, Any]], *, pdfa: bool = False) -> tuple[bytes, dict[str, Any]]:
        """Compone un singolo PDF dalle pagine ordinate e annotate (con conversione PDF/A opzionale)."""
        normalized = self._normalize_page_specs(page_specs)
        with self._lock:
            return self._build_pdf_locked(normalized, pdfa=pdfa)

    def export_workspace(
        self,
        pages: list[dict[str, Any]],
        *,
        mode: str = "single",
        ranges: list[dict[str, Any]] | None = None,
        output_name: str = "Documento_Modificato",
        pdfa: bool = False,
    ) -> tuple[bytes, str, str, dict[str, Any]]:
        """Esporta il workspace Edit PDF in modalità `single`, `split_pages` o `split_ranges`."""
        normalized_pages = self._normalize_page_specs(pages)
        clean_mode = str(mode or "single").strip().lower()
        stem = sanitize_output_stem(output_name, fallback="Documento_Modificato")
        pdfa_suffix = "_PDF-A-2b" if pdfa else ""

        with self._lock:
            if clean_mode == "single":
                pdf_bytes, report = self._build_pdf_locked(normalized_pages, pdfa=pdfa)
                out_name = f"{stem}{pdfa_suffix}.pdf"
                return pdf_bytes, "application/pdf", out_name, {**report, "count": 1}

            if clean_mode == "split_pages":
                buf = io.BytesIO()
                all_validated = bool(pdfa)
                validators: set[str] = set()
                with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as archive:
                    for idx, page_spec in enumerate(normalized_pages, start=1):
                        pdf_bytes, rep = self._build_pdf_locked([page_spec], pdfa=pdfa)
                        if pdfa:
                            all_validated = all_validated and bool(rep.get("validated"))
                            validators.add(str(rep.get("validator") or "preflight"))
                        entry_name = f"{stem}_pag_{idx:03d}{pdfa_suffix}.pdf"
                        archive.writestr(entry_name, pdf_bytes)
                meta = {
                    "pdfa": bool(pdfa),
                    "validated": all_validated if pdfa else False,
                    "validator": next(iter(validators)) if len(validators) == 1 else ("mixed" if validators else "none"),
                    "count": len(normalized_pages),
                }
                return buf.getvalue(), "application/zip", f"{stem}_pagine{pdfa_suffix}.zip", meta

            if clean_mode == "split_ranges":
                if not isinstance(ranges, list) or not ranges:
                    raise ValueError("Aggiungi almeno un intervallo di pagine da estrarre o dividere.")
                total = len(normalized_pages)
                prepared_ranges: list[tuple[str, list[dict[str, Any]]]] = []
                used_stems: set[str] = set()
                for idx, item in enumerate(ranges, start=1):
                    if not isinstance(item, dict):
                        raise ValueError(f"Intervallo #{idx} non valido.")
                    selected_indices = parse_page_range_spec(str(item.get("spec") or ""), total)
                    base_stem = sanitize_output_stem(str(item.get("name") or ""), fallback=f"Parte_{idx:02d}")
                    candidate_stem = base_stem
                    suffix_num = 2
                    while candidate_stem.lower() in used_stems:
                        candidate_stem = f"{base_stem}_{suffix_num}"
                        suffix_num += 1
                    used_stems.add(candidate_stem.lower())
                    subset = [normalized_pages[p - 1] for p in selected_indices]
                    prepared_ranges.append((candidate_stem, subset))

                if len(prepared_ranges) == 1:
                    only_stem, subset = prepared_ranges[0]
                    pdf_bytes, rep = self._build_pdf_locked(subset, pdfa=pdfa)
                    return pdf_bytes, "application/pdf", f"{only_stem}{pdfa_suffix}.pdf", {**rep, "count": 1}

                buf = io.BytesIO()
                all_validated = bool(pdfa)
                validators = set()
                with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as archive:
                    for range_stem, subset in prepared_ranges:
                        pdf_bytes, rep = self._build_pdf_locked(subset, pdfa=pdfa)
                        if pdfa:
                            all_validated = all_validated and bool(rep.get("validated"))
                            validators.add(str(rep.get("validator") or "preflight"))
                        archive.writestr(f"{range_stem}{pdfa_suffix}.pdf", pdf_bytes)
                meta = {
                    "pdfa": bool(pdfa),
                    "validated": all_validated if pdfa else False,
                    "validator": next(iter(validators)) if len(validators) == 1 else ("mixed" if validators else "none"),
                    "count": len(prepared_ranges),
                }
                return buf.getvalue(), "application/zip", f"{stem}_intervalli{pdfa_suffix}.zip", meta

            raise ValueError("Modalità di esportazione non supportata.")

    def detect_acroform_fields(
        self,
        page_specs: list[dict[str, Any]],
        *,
        ai_fallback: bool = True,
        force_ai: bool = False,
        use_ocr: bool = True,
        ocr_preset: str = "balanced",
        cache: Sha256DiskCache | None = None,
    ) -> dict[str, Any]:
        """Rileva campi compilabili AcroForm (Livello 1 geometrico/OCR -> Livello 2 AI)."""
        normalized = self._normalize_page_specs(page_specs)
        with self._lock:
            entries = self._resolve_page_entries_locked(normalized)
        return pdf_acroform.analyze_document_acroform(
            entries,
            ai_fallback=ai_fallback,
            force_ai=force_ai,
            use_ocr=use_ocr,
            ocr_preset=ocr_preset,
            cache=cache,
        )

    def export_acroform_pdf(
        self,
        page_specs: list[dict[str, Any]],
        *,
        output_name: str = "Modulo_Editabile",
        fields: list[dict[str, Any]] | None = None,
    ) -> tuple[bytes, str, dict[str, Any]]:
        """Esporta un PDF editabile scrivendo widget AcroForm reali sulle pagine."""
        normalized = self._normalize_page_specs(page_specs)
        if fields is not None:
            if not isinstance(fields, list):
                raise ValueError("La lista dei campi AcroForm non è valida.")
            by_page: dict[int, list[dict[str, Any]]] = {idx: [] for idx in range(1, len(normalized) + 1)}
            for raw in fields:
                if not isinstance(raw, dict):
                    raise ValueError("Formato campo AcroForm non valido.")
                validated = AcroFormField.from_dict(raw)
                if 1 <= validated.page <= len(normalized):
                    by_page[validated.page].append(validated.to_dict())
            for idx, page_spec in enumerate(normalized, start=1):
                if page_spec.get("formFields") is None:
                    page_spec["formFields"] = by_page[idx]
        else:
            for page_spec in normalized:
                if page_spec.get("formFields") is None:
                    page_spec["formFields"] = []

        total_fields = sum(len(p.get("formFields") or []) for p in normalized)
        ai_fields = sum(
            1
            for p in normalized
            for f in (p.get("formFields") or [])
            if str(f.get("source") or "") == "ai"
        )
        stem = sanitize_output_stem(output_name, fallback="Modulo_Editabile")
        with self._lock:
            pdf_bytes, _rep = self._build_pdf_locked(normalized, pdfa=False, include_form_fields=True)
        return pdf_bytes, f"{stem}.pdf", {
            "totalFields": total_fields,
            "aiFields": ai_fields,
            "pages": len(normalized),
        }

    def detect_pagopa_notices(
        self,
        page_specs: list[dict[str, Any]],
        *,
        ai_fallback: bool = True,
        use_ocr: bool = True,
        ocr_preset: str = "balanced",
        cache: Sha256DiskCache | None = None,
    ) -> dict[str, Any]:
        """Riconosce avvisi PagoPA sulle pagine del workspace (Regex `motore_pdf` -> AI fallback)."""
        normalized = self._normalize_page_specs(page_specs)
        with self._lock:
            entries = self._resolve_page_entries_locked(normalized)
        return pdf_pagopa.analyze_pagopa_pages(
            entries,
            ai_fallback=ai_fallback,
            use_ocr=use_ocr,
            ocr_preset=ocr_preset,
            cache=cache,
        )

    def export_pagopa_notices(
        self,
        page_specs: list[dict[str, Any]],
        notices: list[dict[str, Any]] | None = None,
        *,
        output_name: str = "Avvisi_PagoPA",
        pdfa: bool = False,
        include_csv: bool = True,
    ) -> tuple[bytes, str, str, dict[str, Any]]:
        """Esporta singoli avvisi PagoPA in un archivio ZIP con `indice_avvisi.csv`."""
        normalized_pages = self._normalize_page_specs(page_specs)
        notice_by_page: dict[int, dict[str, Any]] = {}
        if isinstance(notices, list):
            for item in notices:
                if isinstance(item, dict):
                    try:
                        p_no = int(item.get("page") or 0)
                    except (TypeError, ValueError):
                        continue
                    if 1 <= p_no <= len(normalized_pages):
                        notice_by_page[p_no] = item

        stem_out = sanitize_output_stem(output_name, fallback="Avvisi_PagoPA")
        pdfa_suffix = "_PDF-A-2b" if pdfa else ""

        used_stems: set[str] = set()
        prepared: list[tuple[str, dict[str, Any], dict[str, Any]]] = []
        for idx, page_spec in enumerate(normalized_pages, start=1):
            info = dict(notice_by_page.get(idx) or {})
            raw_name = (
                str(info.get("filename") or "").strip()
                or str(info.get("stem") or "").strip()
                or str(info.get("cognome") or "").strip()
                or f"Avviso_{idx:03d}"
            )
            base_stem = sanitize_output_stem(raw_name, fallback=f"Avviso_{idx:03d}")
            cand = base_stem
            n_dup = 2
            while cand.lower() in used_stems:
                cand = f"{base_stem}_{n_dup}"
                n_dup += 1
            used_stems.add(cand.lower())
            prepared.append((cand, page_spec, info))

        buf = io.BytesIO()
        all_validated = bool(pdfa)
        validators: set[str] = set()
        rows: list[list[Any]] = [["pagina", "destinatario", "cognome", "codice_fiscale", "file"]]

        with self._lock:
            with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as archive:
                for idx, (notice_stem, page_spec, info) in enumerate(prepared, start=1):
                    pdf_bytes, rep = self._build_pdf_locked([page_spec], pdfa=pdfa, include_form_fields=False)
                    if pdfa:
                        all_validated = all_validated and bool(rep.get("validated"))
                        validators.add(str(rep.get("validator") or "preflight"))
                    entry_name = f"{notice_stem}{pdfa_suffix}.pdf"
                    archive.writestr(entry_name, pdf_bytes)
                    rows.append([
                        idx,
                        str(info.get("destinatario") or ""),
                        str(info.get("cognome") or ""),
                        str(info.get("codiceFiscale") or ""),
                        entry_name,
                    ])
                if include_csv:
                    csv_stream = io.StringIO()
                    writer = csv.writer(csv_stream)
                    writer.writerows(rows)
                    archive.writestr("indice_avvisi.csv", "\ufeff" + csv_stream.getvalue())

        meta = {
            "pdfa": bool(pdfa),
            "validated": all_validated if pdfa else False,
            "validator": next(iter(validators)) if len(validators) == 1 else ("mixed" if validators else "none"),
            "count": len(prepared),
        }
        return buf.getvalue(), "application/zip", f"{stem_out}{pdfa_suffix}.zip", meta
