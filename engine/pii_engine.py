# -*- coding: utf-8 -*-
"""Motore unificato di suggerimento automatico anonimizzazione Rizzo PII per PDF Suite Desktop.

Combina:
  1. Rete REGEX + CHECKSUM di Rizzo PII (sempre attiva, istantanea, 100% locale)
  2. Modello neurale ONNX `rizzo-pii-0.3B` (opzionale, caricato su CPU senza PyTorch,
     scaricabile con un clic da Hugging Face nella cartella dati locale)
  3. OCR locale PaddleOCR ONNX (opzionale, scaricabile con un clic, per scansioni)
  4. Mappatura char-precisa delle entità rilevate in riquadri normalizzati [0, 1]
     sulla pagina visibile, pronti per revisione visiva cliccabile in React e per
     l'oscuramento definitivo di `document_tools.redact_pdf`.
"""
from __future__ import annotations

import bisect
import os
import re
import shutil
import sys
import threading
import urllib.request
from pathlib import Path

import pymupdf as fitz

import config_store
import pii_ocr
from pii_detectors import SOFT_REGEX_LABELS, complete_time, detect_regex
from pii_onnx import OnnxTokenClassifier, find_onnx

MODEL_REPO = "rizzoaiacademy/rizzo-pii-0.3B"
MODEL_REV = "v1.5.0"
MODEL_FOLDER_NAME = "rizzo-pii-0.3B-v1.5.0"

NER_FILES = [
    ("config.json", "config.json"),
    ("tokenizer.json", "tokenizer.json"),
    ("tokenizer_config.json", "tokenizer_config.json"),
    ("special_tokens_map.json", "special_tokens_map.json"),
    ("onnx/model.onnx", "onnx/model.onnx"),
    ("onnx/model.onnx_data", "onnx/model.onnx_data"),
]

OCR_DOWNLOAD_SPECS = [
    ("PP-OCRv6_small_det", "PaddlePaddle/PP-OCRv6_small_det_onnx", None),
    ("PP-OCRv6_small_rec", "PaddlePaddle/PP-OCRv6_small_rec_onnx", None),
    ("PP-DocLayout-M", "rizzoaiacademy/rizzo-ocr", "PP-DocLayout-M"),
    ("SLANet_plus", "PaddlePaddle/SLANet_plus_onnx", None),
]

MAX_WORDS = 120
OVERLAP = 20

# Tassonomia completa Rizzo PII (22 tag modello + 2 solo regex + TIMBRO OCR)
TAGS: list[dict] = [
    {"id": "CF", "label": "Codice Fiscale", "group": "sensibili", "desc": "Codice fiscale persona fisica (checksum verificato)"},
    {"id": "FULLNAME", "label": "Nome e cognome", "group": "sensibili", "desc": "Nomi di persone fisiche"},
    {"id": "IBAN", "label": "IBAN / Conto", "group": "sensibili", "desc": "Coordinate bancarie (checksum mod-97)"},
    {"id": "EMAIL", "label": "Email / PEC", "group": "sensibili", "desc": "Indirizzi email e PEC"},
    {"id": "TELEPHONENUM", "label": "Telefono", "group": "sensibili", "desc": "Numeri di telefono fissi e cellulari"},
    {"id": "STREET", "label": "Indirizzo / Via", "group": "sensibili", "desc": "Via, piazza, corso di residenza o domicilio"},
    {"id": "BUILDINGNUM", "label": "Civico", "group": "sensibili", "desc": "Numero civico"},
    {"id": "ZIPCODE", "label": "CAP", "group": "sensibili", "desc": "Codice di avviamento postale"},
    {"id": "CITY", "label": "Città / Comune", "group": "sensibili", "desc": "Città o comune di nascita/residenza"},
    {"id": "PROVINCE", "label": "Provincia", "group": "sensibili", "desc": "Sigla provincia"},
    {"id": "ID_DOC", "label": "Documento identità", "group": "sensibili", "desc": "Carta d'identità, passaporto, patente"},
    {"id": "CREDITCARDNUMBER", "label": "Carta di credito", "group": "sensibili", "desc": "Numero carta di credito (Luhn verificato)"},
    {"id": "TARGA", "label": "Targa veicolo", "group": "sensibili", "desc": "Targa autoveicolo"},
    {"id": "CATASTO", "label": "Dati catastali", "group": "sensibili", "desc": "Foglio, particella, subalterno"},
    {"id": "AGE", "label": "Età", "group": "sensibili", "desc": "Età anagrafica"},
    {"id": "GENDER", "label": "Sesso / Genere", "group": "sensibili", "desc": "Genere o sesso"},
    {"id": "PIVA", "label": "Partita IVA", "group": "amministrativi", "desc": "Partita IVA impresa (checksum verificato)"},
    {"id": "ORG", "label": "Società / Ente privato", "group": "amministrativi", "desc": "Ragione sociale privata"},
    {"id": "AMOUNT", "label": "Importo", "group": "amministrativi", "desc": "Importi economici in Euro"},
    {"id": "DATE", "label": "Data", "group": "amministrativi", "desc": "Date di calendario"},
    {"id": "TIME", "label": "Orario", "group": "amministrativi", "desc": "Orari"},
    {"id": "DOCID", "label": "Protocollo / Atto", "group": "amministrativi", "desc": "Numero protocollo, repertorio, R.G."},
    {"id": "URL", "label": "URL / Sito web", "group": "tecnici", "desc": "Indirizzi web"},
    {"id": "IPADDR", "label": "Indirizzo IP", "group": "tecnici", "desc": "Indirizzi IPv4 / subnet"},
    {"id": "TIMBRO", "label": "Timbro / Firma (OCR)", "group": "sensibili", "desc": "Timbri o sigilli rilevati su scansione"},
]
TAG_MAP = {t["id"]: t for t in TAGS}
HIGH_RISK_TAGS = {
    "CF", "FULLNAME", "IBAN", "EMAIL", "TELEPHONENUM", "STREET",
    "BUILDINGNUM", "ID_DOC", "CREDITCARDNUMBER", "TARGA", "CATASTO", "TIMBRO",
}

_MODEL_LOCK = threading.Lock()
_NER_MODEL: OnnxTokenClassifier | None = None
_NER_MODEL_DIR: str | None = None

_DL_LOCK = threading.Lock()
_DL_STATE: dict[str, dict] = {
    "ner": {"status": "idle", "progress": 0, "message": "", "error": ""},
    "ocr": {"status": "idle", "progress": 0, "message": "", "error": ""},
}


def _candidate_ner_dirs() -> list[Path]:
    cands: list[Path] = []
    for env_key in ("PDF_SUITE_PII_MODEL_DIR", "PII_MODEL_DIR"):
        val = os.environ.get(env_key, "").strip()
        if val:
            cands.append(Path(val))
    cands.append(config_store.get_models_dir() / MODEL_FOLDER_NAME)
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        cands.append(Path(meipass) / "pii_model")
    repo_root = Path(__file__).resolve().parents[1]
    cands.append(repo_root / "models" / MODEL_FOLDER_NAME)
    cands.append(repo_root.parent / "rizzo-pii" / "models" / MODEL_FOLDER_NAME)
    return cands


def resolve_ner_model_dir() -> Path | None:
    for cand in _candidate_ner_dirs():
        if cand.is_dir() and find_onnx(cand) and (cand / "tokenizer.json").is_file() and (cand / "config.json").is_file():
            return cand
    return None


def _ner_runtime_ok() -> bool:
    try:
        import onnxruntime  # noqa: F401
        import tokenizers  # noqa: F401
        return True
    except Exception:
        return False


def get_ner_model() -> OnnxTokenClassifier | None:
    global _NER_MODEL, _NER_MODEL_DIR
    if not _ner_runtime_ok():
        return None
    model_dir = resolve_ner_model_dir()
    if not model_dir:
        return None
    with _MODEL_LOCK:
        if _NER_MODEL is not None and _NER_MODEL_DIR == str(model_dir):
            return _NER_MODEL
        _NER_MODEL = OnnxTokenClassifier(model_dir)
        _NER_MODEL_DIR = str(model_dir)
        return _NER_MODEL


def get_status() -> dict:
    ner_dir = resolve_ner_model_dir()
    ner_rt = _ner_runtime_ok()
    ocr_st = pii_ocr.status()
    with _DL_LOCK:
        dl = {k: dict(v) for k, v in _DL_STATE.items()}
    return {
        "regexAvailable": True,
        "nerRuntimeOk": ner_rt,
        "nerAvailable": bool(ner_dir and ner_rt),
        "nerLoaded": _NER_MODEL is not None,
        "nerModelDir": str(ner_dir) if ner_dir else str(config_store.get_models_dir() / MODEL_FOLDER_NAME),
        "nerModelName": MODEL_FOLDER_NAME,
        "ocrAvailable": ocr_st["available"],
        "ocrRuntimeOk": ocr_st["runtimeOk"],
        "ocrPresets": ocr_st["presets"],
        "ocrModelsDir": ocr_st["modelsDir"],
        "downloads": dl,
        "tags": TAGS,
    }


def _download_file(url: str, dest: Path, on_bytes=None):
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": "PDF-Suite-Desktop/0.12"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        total = int(resp.headers.get("Content-Length") or 0)
        done = 0
        with open(tmp, "wb") as out:
            while True:
                chunk = resp.read(256 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                done += len(chunk)
                if on_bytes:
                    on_bytes(done, total)
    shutil.move(str(tmp), str(dest))


def _set_dl(kind: str, **patch):
    with _DL_LOCK:
        _DL_STATE[kind].update(patch)


def start_ner_download() -> dict:
    with _DL_LOCK:
        if _DL_STATE["ner"]["status"] == "downloading":
            return dict(_DL_STATE["ner"])
        _DL_STATE["ner"] = {
            "status": "downloading",
            "progress": 1,
            "message": "Avvio download modello Rizzo PII ONNX (~1,2 GB)…",
            "error": "",
        }

    def worker():
        dest_root = config_store.get_models_dir() / MODEL_FOLDER_NAME
        try:
            n_files = len(NER_FILES)
            for idx, (remote_rel, local_rel) in enumerate(NER_FILES):
                target = dest_root / local_rel
                if target.is_file() and target.stat().st_size > 0:
                    continue
                url = f"https://huggingface.co/{MODEL_REPO}/resolve/{MODEL_REV}/{remote_rel}"

                def report(done, total, _idx=idx, _name=remote_rel):
                    if _name.endswith("model.onnx_data") and total > 0:
                        pct = min(98, 10 + int((done / total) * 88))
                        mb_done = done / (1024 * 1024)
                        mb_tot = total / (1024 * 1024)
                        _set_dl(
                            "ner",
                            progress=pct,
                            message=f"Download pesi Rizzo PII: {mb_done:.0f} / {mb_tot:.0f} MB ({pct}%)",
                        )
                    else:
                        pct = min(95, int(((_idx + 1) / n_files) * 15))
                        _set_dl("ner", progress=max(2, pct), message=f"Download {_name}…")

                _download_file(url, target, on_bytes=report)
            _set_dl("ner", status="completed", progress=100, message="Modello AI Rizzo PII pronto in locale.", error="")
        except Exception as exc:
            _set_dl("ner", status="error", progress=0, message="Download non riuscito.", error=str(exc))

    threading.Thread(target=worker, daemon=True).start()
    return dict(_DL_STATE["ner"])


def start_ocr_download() -> dict:
    with _DL_LOCK:
        if _DL_STATE["ocr"]["status"] == "downloading":
            return dict(_DL_STATE["ocr"])
        _DL_STATE["ocr"] = {
            "status": "downloading",
            "progress": 2,
            "message": "Avvio download modelli OCR locali (~65 MB)…",
            "error": "",
        }

    def worker():
        dest_root = config_store.get_models_dir() / "ocr"
        try:
            total_steps = len(OCR_DOWNLOAD_SPECS) * 2
            step = 0
            for model_name, repo, subfolder in OCR_DOWNLOAD_SPECS:
                for fname in ("inference.onnx", "inference.yml"):
                    target = dest_root / model_name / fname
                    step += 1
                    if target.is_file() and target.stat().st_size > 0:
                        continue
                    rel = f"{subfolder}/{fname}" if subfolder else fname
                    url = f"https://huggingface.co/{repo}/resolve/main/{rel}"
                    pct = min(96, int((step / total_steps) * 95))
                    _set_dl("ocr", progress=max(5, pct), message=f"Download OCR {model_name} ({fname})…")
                    _download_file(url, target)
            _set_dl("ocr", status="completed", progress=100, message="Modelli OCR pronti in locale.", error="")
        except Exception as exc:
            _set_dl("ocr", status="error", progress=0, message="Download OCR non riuscito.", error=str(exc))

    threading.Thread(target=worker, daemon=True).start()
    return dict(_DL_STATE["ocr"])


# --------------------------------------------------------------------------- #
# Chunking, fusione Rizzo PII e mappatura coordinate PDF
# --------------------------------------------------------------------------- #
def chunk_text(text: str, max_words: int = MAX_WORDS, overlap: int = OVERLAP) -> list[tuple[str, int]]:
    words = list(re.finditer(r"\S+", text))
    if not words:
        return []
    chunks, i = [], 0
    step = max(1, max_words - overlap)
    while i < len(words):
        block = words[i : i + max_words]
        start, end = block[0].start(), block[-1].end()
        chunks.append((text[start:end], start))
        if i + max_words >= len(words):
            break
        i += step
    return chunks


def _is_word(ch: str) -> bool:
    return ch.isalnum() or ch == "_"


def _merge(cands: list[dict], text: str) -> list[dict]:
    order = sorted(
        cands,
        key=lambda e: (
            1 if e.get("validated") else 0,
            1 if (e.get("source") == "regex" and e["label"] not in SOFT_REGEX_LABELS) else 0,
            float(e.get("score", 0.0)),
            e["end"] - e["start"],
        ),
        reverse=True,
    )
    kept: list[dict] = []
    for e in order:
        i = bisect.bisect_right(kept, e["start"], key=lambda k: k["start"])
        if (i and kept[i - 1]["end"] > e["start"]) or (i < len(kept) and kept[i]["start"] < e["end"]):
            continue
        kept.insert(i, dict(e))

    for e in kept:
        while e["start"] < e["end"] and text[e["start"]].isspace():
            e["start"] += 1
        while e["end"] > e["start"] and text[e["end"] - 1].isspace():
            e["end"] -= 1
    kept = [e for e in kept if e["end"] > e["start"]]

    for e in kept:
        while e["start"] > 0 and _is_word(text[e["start"] - 1]) and _is_word(text[e["start"]]):
            e["start"] -= 1
        while e["end"] < len(text) and _is_word(text[e["end"]]) and _is_word(text[e["end"] - 1]):
            e["end"] += 1

    kept.sort(key=lambda e: (e["start"], -(e["end"] - e["start"])))
    merged: list[dict] = []
    for e in kept:
        if merged and e["start"] < merged[-1]["end"]:
            merged[-1]["end"] = max(merged[-1]["end"], e["end"])
            continue
        if merged and e["start"] == merged[-1]["end"] and e["label"] == merged[-1]["label"]:
            merged[-1]["end"] = e["end"]
            continue
        merged.append(e)
    return merged


def detect_entities(text: str, use_model: bool = True) -> tuple[list[dict], bool]:
    """Rileva entità PII su `text` combinando modello Rizzo PII ONNX (se disponibile) + rete regex."""
    model_ents: list[dict] = []
    used_model = False
    if use_model:
        nlp = get_ner_model()
        if nlp is not None:
            chunks = chunk_text(text)
            if chunks:
                results = nlp([c for c, _ in chunks])
                if isinstance(results, dict):
                    results = [results]
                for (_, off), res in zip(chunks, results):
                    for e in res:
                        model_ents.append({
                            "label": e["entity_group"],
                            "start": int(e["start"]) + off,
                            "end": int(e["end"]) + off,
                            "score": float(e["score"]),
                            "validated": False,
                            "source": "modello",
                        })
                used_model = True
    complete_time(model_ents, text)
    cands = model_ents + detect_regex(text)
    return _merge(cands, text), used_model


def _page_char_index(page) -> tuple[str, list[fitz.Rect | None]]:
    """(testo, [bbox non ruotato per carattere]) dal content stream della pagina."""
    raw = page.get_text("rawdict")
    chars: list[str] = []
    boxes: list[fitz.Rect | None] = []
    for block in raw.get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                for ch in span.get("chars", []):
                    c = ch.get("c") or ""
                    rect = fitz.Rect(ch["bbox"])
                    for cc in c:
                        chars.append(cc)
                        boxes.append(rect)
            chars.append("\n")
            boxes.append(None)
    return "".join(chars), boxes


def _ocr_char_index(ocr_page_res: dict) -> tuple[str, list[fitz.Rect | None]]:
    """(testo, [Rect visibile per carattere]) dalle righe OCR della pagina."""
    chars: list[str] = []
    boxes: list[fitz.Rect | None] = []
    for ln in ocr_page_res.get("lines") or ():
        text = ln.get("text") or ""
        if not text:
            continue
        lb = fitz.Rect(ln["box"])
        cb = ln.get("chars")
        if not cb or len(cb) != len(text):
            cb = [ln["box"]] * len(text)
        for k, (c, b) in enumerate(zip(text, cb)):
            r = fitz.Rect(b)
            if k == 0:
                r.x0 = min(r.x0, lb.x0)
            if k == len(text) - 1:
                r.x1 = max(r.x1, lb.x1)
            chars.append(c)
            boxes.append(r)
        chars.append("\n")
        boxes.append(None)
    return "".join(chars), boxes


def _span_rects(boxes: list[fitz.Rect | None], start: int, end: int) -> list[fitz.Rect]:
    rects: list[fitz.Rect] = []
    cur: fitz.Rect | None = None
    for i in range(max(0, start), min(len(boxes), end)):
        b = boxes[i]
        if b is None or b.is_empty:
            continue
        if cur is None:
            cur = fitz.Rect(b)
        elif b.y0 < cur.y1 and b.y1 > cur.y0:
            cur |= b
        else:
            rects.append(cur)
            cur = fitz.Rect(b)
    if cur is not None and not cur.is_empty:
        rects.append(cur)
    return rects


def _normalize_rect(rect: fitz.Rect, page_rect: fitz.Rect, pad_x: float = 1.8, pad_y: float = 1.2) -> dict | None:
    w = max(float(page_rect.width), 1.0)
    h = max(float(page_rect.height), 1.0)
    padded = fitz.Rect(
        max(page_rect.x0, rect.x0 - pad_x),
        max(page_rect.y0, rect.y0 - pad_y),
        min(page_rect.x1, rect.x1 + pad_x),
        min(page_rect.y1, rect.y1 + pad_y),
    )
    x0 = max(0.0, min(1.0, (padded.x0 - page_rect.x0) / w))
    y0 = max(0.0, min(1.0, (padded.y0 - page_rect.y0) / h))
    x1 = max(0.0, min(1.0, (padded.x1 - page_rect.x0) / w))
    y1 = max(0.0, min(1.0, (padded.y1 - page_rect.y0) / h))
    if x1 - x0 < 0.0025 or y1 - y0 < 0.0025:
        return None
    return {
        "x0": round(x0, 5),
        "y0": round(y0, 5),
        "x1": round(x1, 5),
        "y1": round(y1, 5),
    }


def _too_short(value: str) -> bool:
    alnum = re.sub(r"[\W_]+", "", (value or "").strip())
    return len(alnum) < 2


def suggest_pdf_redactions(
    source: Path,
    ocr_mode: str = "auto",
    ocr_preset: str = "balanced",
    redact_seals: bool = False,
    excluded_tags: list[str] | None = None,
    use_model: bool = True,
) -> dict:
    """Analizza un PDF in locale con Rizzo PII (+ eventuale OCR) e genera i suggerimenti di oscuramento."""
    source = Path(source)
    pdf_bytes = source.read_bytes()
    ocr_mode = pii_ocr.normalize_mode(ocr_mode)
    excluded = {str(t).strip().upper() for t in (excluded_tags or ())}

    ocr_result = pii_ocr.ocr_pdf(pdf_bytes, mode=ocr_mode, preset=ocr_preset)
    ocr_pages_map = ocr_result.get("pages") or {}
    scanned_zero_based = ocr_result.get("ocr_pages") or []
    ocr_missing_for_scanned = bool(scanned_zero_based and not ocr_result.get("available"))

    suggestions: list[dict] = []
    by_tag: dict[str, int] = {}
    used_model_any = False
    sug_counter = 0

    with fitz.open(source) as doc:
        if doc.needs_pass or not doc.is_pdf:
            raise ValueError("Occorre un PDF non protetto")
        page_count = doc.page_count

        for page_idx in range(page_count):
            page = doc[page_idx]
            page_no = page_idx + 1
            page_rect = page.rect

            if page_idx in ocr_pages_map:
                text, char_boxes = _ocr_char_index(ocr_pages_map[page_idx])
                is_ocr_page = True
            else:
                text, char_boxes = _page_char_index(page)
                is_ocr_page = False

            if text.strip():
                ents, used_model = detect_entities(text, use_model=use_model)
                used_model_any = used_model_any or used_model
                for ent in ents:
                    val = re.sub(r"\s+", " ", text[ent["start"] : ent["end"]]).strip()
                    if _too_short(val):
                        continue
                    rects = _span_rects(char_boxes, ent["start"], ent["end"])
                    if not is_ocr_page:
                        rot = page.rotation_matrix
                        rects = [r * rot for r in rects]
                    label = ent["label"]
                    meta = TAG_MAP.get(label, {"label": label, "group": "sensibili"})
                    for r in rects:
                        norm = _normalize_rect(r, page_rect, pad_x=2.2 if is_ocr_page else 1.8, pad_y=1.5 if is_ocr_page else 1.2)
                        if not norm:
                            continue
                        sug_counter += 1
                        enabled = label not in excluded
                        suggestions.append({
                            "id": f"pii-{sug_counter}",
                            "page": page_no,
                            **norm,
                            "label": label,
                            "labelIt": meta["label"],
                            "group": meta.get("group", "sensibili"),
                            "text": val[:80],
                            "score": round(float(ent.get("score", 0.9)), 3),
                            "validated": bool(ent.get("validated", False)),
                            "source": "ocr+" + ent.get("source", "regex") if is_ocr_page else ent.get("source", "regex"),
                            "enabled": enabled,
                        })
                        by_tag[label] = by_tag.get(label, 0) + 1

            # Eventuali timbri/sigilli rilevati dall'OCR su scansione
            if is_ocr_page and redact_seals:
                for sb in ocr_pages_map[page_idx].get("seals") or ():
                    norm = _normalize_rect(fitz.Rect(sb), page_rect, pad_x=2.0, pad_y=2.0)
                    if not norm:
                        continue
                    sug_counter += 1
                    enabled = "TIMBRO" not in excluded
                    suggestions.append({
                        "id": f"pii-{sug_counter}",
                        "page": page_no,
                        **norm,
                        "label": "TIMBRO",
                        "labelIt": "Timbro / Firma (OCR)",
                        "group": "sensibili",
                        "text": "[TIMBRO]",
                        "score": 0.9,
                        "validated": False,
                        "source": "ocr+layout",
                        "enabled": enabled,
                    })
                    by_tag["TIMBRO"] = by_tag.get("TIMBRO", 0) + 1

    # Limita a max 450 suggerimenti per stare comodamente dentro MAX_BOXES=500
    truncated_suggestions = len(suggestions) > 450
    if truncated_suggestions:
        suggestions = suggestions[:450]

    high_risk_count = sum(1 for s in suggestions if s["label"] in HIGH_RISK_TAGS)
    enabled_count = sum(1 for s in suggestions if s["enabled"])
    ner_avail = bool(resolve_ner_model_dir() and _ner_runtime_ok())
    engine_label = (
        "Rizzo PII ONNX + Rete Regex/Checksum"
        if used_model_any
        else ("Rizzo PII Rete Regex/Checksum" + (" (modello AI pronto)" if ner_avail else " (modello AI opzionale)"))
    )

    summary = {
        "total": len(suggestions),
        "enabled": enabled_count,
        "highRiskCount": high_risk_count,
        "needsAnonymization": high_risk_count > 0 or len(suggestions) > 0,
        "byTag": by_tag,
        "pages": page_count,
        "scannedPages": [p + 1 for p in scanned_zero_based],
        "ocrUsedPages": [p + 1 for p in sorted(ocr_pages_map.keys())],
        "ocrAvailable": bool(ocr_result.get("available")),
        "ocrMissingForScanned": ocr_missing_for_scanned,
        "modelUsed": used_model_any,
        "modelAvailable": ner_avail,
        "engineLabel": engine_label,
        "truncated": truncated_suggestions,
    }
    return {
        "suggestions": suggestions,
        "summary": summary,
        "tags": TAGS,
    }
