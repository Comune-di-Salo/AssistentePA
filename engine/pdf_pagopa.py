"""Motore ibrido di riconoscimento avvisi PagoPA per Edit PDF.

Livello 1 (Deterministico / Regex esistenti):
- Riusa direttamente `engine/motore_pdf.py` (`_leggi_destinatario`, `_nome_cognome`,
  `_sigla_cf`, `assegna_nomi_file`, `nome_file_sicuro`) su `.pdf` e `.pdf.p7m` sbustati.
- Supporta OCR ONNX locale cached su eventuali avvisi scansionati.

Livello 2 (Fallback AI centralizzato):
- Attiva `core.ai_adapter.resolve_pagopa_layout` esclusivamente sulle pagine PagoPA
  incerte o non riconosciute con certezza dalle regole Regex/coordinate fisse.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Mapping, Sequence

import pymupdf as fitz

try:
    import motore_pdf
    import pii_ocr
    from core.ai_adapter import Sha256DiskCache, get_default_cache, resolve_pagopa_layout
except ImportError:  # pragma: no cover - fallback import da root repository
    from engine import motore_pdf, pii_ocr  # type: ignore
    from engine.core.ai_adapter import Sha256DiskCache, get_default_cache, resolve_pagopa_layout  # type: ignore


_STRONG_PAGOPA_RE = re.compile(
    r"(?:\bpagopa\b|avviso\s+di\s+pagamento|bollettino\s+postale\s+pa|codice\s+avviso|\bcbill\b|ente\s+creditore|codice\s+fiscale\s+ente)",
    re.IGNORECASE,
)
_WEAK_PAGOPA_RE = (
    re.compile(r"\bdestinatario\b", re.IGNORECASE),
    re.compile(r"cod\.?\s*fiscale", re.IGNORECASE),
    re.compile(r"\bimporto\b", re.IGNORECASE),
    re.compile(r"\bentro\s+il\b|\bscadenza\b", re.IGNORECASE),
    re.compile(r"\biuv\b", re.IGNORECASE),
    re.compile(r"poste\s+italiane", re.IGNORECASE),
)
_RELAXED_DEST_RE = re.compile(r"(?m)^Destinatario\s+(.+?)\s*$")
_RELAXED_CF_RE = re.compile(r"Cod\.\s*Fiscale\s+([A-Z0-9]{16})")


def page_has_pagopa_markers(text: str) -> bool:
    """Restituisce True se il testo contiene indicatori tipici di un avviso PagoPA."""
    clean = str(text or "").strip()
    if not clean:
        return False
    if _STRONG_PAGOPA_RE.search(clean):
        return True
    weak_hits = sum(1 for rx in _WEAK_PAGOPA_RE if rx.search(clean))
    return weak_hits >= 2


def quick_detect_pagopa_document(doc: fitz.Document) -> dict[str, Any]:
    """Scansione veloce Livello 1 (zero AI) all'upload per proporre subito la divisione PagoPA."""
    exact_matches = 0
    marker_matches = 0
    for page in doc:
        try:
            motore_pdf._leggi_destinatario(page)
            exact_matches += 1
            marker_matches += 1
            continue
        except (ValueError, RuntimeError):
            pass
        if page_has_pagopa_markers(page.get_text("text") or ""):
            marker_matches += 1
    return {
        "detected": exact_matches > 0,
        "suspected": exact_matches > 0 or marker_matches > 0,
        "exactMatches": exact_matches,
        "markerMatches": marker_matches,
        "totalPages": int(doc.page_count),
    }


def _cf_check(nome: str, cognome: str, cf: str) -> str:
    clean_cf = re.sub(r"\s+", "", str(cf or "")).upper()
    if not nome or not cognome or not clean_cf:
        return "missing"
    if not re.fullmatch(r"[A-Z0-9]{16}", clean_cf):
        return "format"
    expected = motore_pdf._sigla_cf(cognome) + motore_pdf._sigla_cf(nome, nome=True)
    return "match" if clean_cf[:6] == expected else "mismatch"


def _extract_page_text_and_blocks(
    page: fitz.Page,
    page_idx: int,
    *,
    pdf_bytes: bytes | None = None,
    use_ocr: bool = True,
    ocr_preset: str = "balanced",
    cache: Sha256DiskCache | None = None,
) -> tuple[str, list[dict[str, Any]], bool]:
    native_text = page.get_text("text") or ""
    alnum = sum(ch.isalnum() for ch in native_text)
    used_ocr = False
    text = native_text

    min_alnum = getattr(pii_ocr, "MIN_NATIVE_ALNUM", 20)
    if alnum < min_alnum and use_ocr:
        avail = pii_ocr.available_presets() if hasattr(pii_ocr, "available_presets") else []
        if avail:
            norm_preset = pii_ocr.normalize_preset(ocr_preset)
            disk_cache = cache or get_default_cache()
            try:
                raw_ocr = disk_cache.get_cached_ocr(pdf_bytes, norm_preset, page=page_idx) if pdf_bytes else None
            except OSError:
                raw_ocr = None
            if raw_ocr is None:
                raw_ocr = pii_ocr.ocr_page(page, norm_preset, page_idx)
                if pdf_bytes and isinstance(raw_ocr, Mapping):
                    try:
                        disk_cache.set_cached_ocr(pdf_bytes, norm_preset, raw_ocr, page=page_idx)
                    except OSError:
                        pass
            if isinstance(raw_ocr, Mapping) and str(raw_ocr.get("text") or "").strip():
                text = str(raw_ocr.get("text") or "")
                used_ocr = True

    blocks: list[dict[str, Any]] = []
    if not used_ocr:
        for b in (page.get_text("blocks") or [])[:40]:
            if len(b) >= 5 and str(b[4] or "").strip():
                blocks.append({
                    "bbox": [round(float(b[0]), 1), round(float(b[1]), 1), round(float(b[2]), 1), round(float(b[3]), 1)],
                    "text": str(b[4]).strip()[:160],
                })
    return text, blocks, used_ocr


def analyze_pagopa_pages(
    page_entries: Sequence[Mapping[str, Any]],
    *,
    ai_fallback: bool = True,
    use_ocr: bool = True,
    ocr_preset: str = "balanced",
    cache: Sha256DiskCache | None = None,
) -> dict[str, Any]:
    """Analizza le pagine del workspace Edit PDF per riconoscere singoli avvisi PagoPA."""
    disk_cache = cache or get_default_cache()
    opened: dict[str, tuple[fitz.Document, bytes]] = {}
    records: list[dict[str, Any]] = []

    try:
        # Passata 1: deterministica con regole Regex di motore_pdf
        for workspace_idx, entry in enumerate(page_entries, start=1):
            doc_id = str(entry.get("docId") or "")
            src_page = int(entry.get("sourcePage") or 1)
            path = Path(str(entry["path"]))
            if doc_id not in opened:
                raw_bytes = path.read_bytes()
                opened[doc_id] = (fitz.open(stream=raw_bytes, filetype="pdf"), raw_bytes)
            doc, raw_bytes = opened[doc_id]
            page = doc[src_page - 1]

            item: dict[str, Any] = {
                "page": workspace_idx,
                "docId": doc_id,
                "sourcePage": src_page,
                "destinatario": "",
                "nome": "",
                "cognome": "",
                "codiceFiscale": "",
                "cfCheck": "missing",
                "recognized": False,
                "needsReview": False,
                "source": "none",
                "confidence": 0.0,
                "aiFallbackUsed": False,
                "ocrUsed": False,
                "hasMarkers": False,
                "uncertain": False,
                "error": "",
                "_pageText": "",
                "_blocks": [],
            }

            try:
                recipient, cf = motore_pdf._leggi_destinatario(page)
                item["destinatario"] = recipient
                item["codiceFiscale"] = cf
                item["hasMarkers"] = True
                try:
                    nome, cognome = motore_pdf._nome_cognome(recipient, cf)
                    item["nome"] = nome
                    item["cognome"] = cognome
                    item["cfCheck"] = _cf_check(nome, cognome, cf)
                    item["recognized"] = True
                    item["source"] = "regex"
                    item["confidence"] = 1.0
                    item["needsReview"] = item["cfCheck"] != "match"
                except ValueError as exc:
                    item["uncertain"] = True
                    item["needsReview"] = True
                    item["source"] = "regex"
                    item["confidence"] = 0.72
                    item["error"] = str(exc)
            except (ValueError, RuntimeError) as exc:
                item["error"] = str(exc)

            if not item["recognized"]:
                page_text, blocks, used_ocr = _extract_page_text_and_blocks(
                    page,
                    src_page - 1,
                    pdf_bytes=raw_bytes,
                    use_ocr=use_ocr,
                    ocr_preset=ocr_preset,
                    cache=disk_cache,
                )
                item["ocrUsed"] = used_ocr
                item["_pageText"] = page_text
                item["_blocks"] = blocks
                has_markers = item["hasMarkers"] or page_has_pagopa_markers(page_text)
                item["hasMarkers"] = has_markers

                if has_markers and not item["destinatario"]:
                    dest_m = _RELAXED_DEST_RE.search(page_text)
                    cf_m = _RELAXED_CF_RE.search(page_text)
                    if dest_m and cf_m:
                        dest = dest_m.group(1).strip()
                        cf = cf_m.group(1).strip().upper()
                        item["destinatario"] = dest
                        item["codiceFiscale"] = cf
                        try:
                            nome, cognome = motore_pdf._nome_cognome(dest, cf)
                            cf_status = _cf_check(nome, cognome, cf)
                            if cf_status == "match":
                                item["nome"] = nome
                                item["cognome"] = cognome
                                item["cfCheck"] = cf_status
                                item["recognized"] = True
                                item["needsReview"] = True
                                item["source"] = "regex_relaxed"
                                item["confidence"] = 0.85
                                item["error"] = ""
                            else:
                                item["uncertain"] = True
                        except ValueError as split_exc:
                            item["uncertain"] = True
                            item["error"] = str(split_exc)
                    else:
                        item["uncertain"] = True

            records.append(item)
    finally:
        for doc, _raw in opened.values():
            doc.close()

    # Passata 2: Fallback AI mirato solo sulle pagine incerte in documenti PagoPA
    any_pagopa = any(
        r["hasMarkers"] or r["source"] in ("regex", "regex_relaxed")
        for r in records
    )
    if any_pagopa and ai_fallback:
        for item in records:
            if item["recognized"]:
                continue
            page_text = str(item.get("_pageText") or "").strip()
            alnum_count = sum(ch.isalnum() for ch in page_text)
            if not (item["uncertain"] or (item["hasMarkers"] and alnum_count >= 20) or alnum_count >= 40):
                continue
            if not page_text:
                continue

            ai_res = resolve_pagopa_layout(
                page_text,
                page=item["page"],
                text_blocks=item.get("_blocks") or [],
                use_cache=True,
                silent_fallback=True,
                cache=disk_cache,
            )
            ai_dest = str(ai_res.get("destinatario") or "").strip()
            ai_nome = str(ai_res.get("nome") or "").strip()
            ai_cognome = str(ai_res.get("cognome") or "").strip()
            ai_cf = str(ai_res.get("codiceFiscale") or "").strip().upper()
            ai_conf = float(ai_res.get("confidence") or 0.0)
            model_used = str(ai_res.get("modelUsed") or "").strip()

            if not (ai_dest or ai_cognome or ai_nome):
                continue

            dest = item["destinatario"] or ai_dest or f"{ai_nome} {ai_cognome}".strip()
            cf = item["codiceFiscale"] or ai_cf
            nome = ai_nome
            cognome = ai_cognome
            if (not nome or not cognome) and dest:
                if cf:
                    try:
                        nome, cognome = motore_pdf._nome_cognome(dest, cf)
                    except ValueError:
                        tokens = dest.split()
                        if len(tokens) >= 2:
                            nome, cognome = " ".join(tokens[:-1]), tokens[-1]
                else:
                    tokens = dest.split()
                    if len(tokens) >= 2:
                        nome, cognome = " ".join(tokens[:-1]), tokens[-1]

            cf_status = _cf_check(nome, cognome, cf)
            item["destinatario"] = dest
            item["nome"] = nome
            item["cognome"] = cognome
            item["codiceFiscale"] = cf
            item["cfCheck"] = cf_status
            item["source"] = "ai"
            item["confidence"] = round(ai_conf if ai_conf > 0 else 0.78, 4)
            item["aiFallbackUsed"] = bool(model_used or ai_res.get("cached") or cognome or dest)
            item["recognized"] = bool(cognome or dest)
            item["needsReview"] = item["confidence"] < 0.85 or cf_status != "match" or not cognome
            if item["recognized"]:
                item["error"] = ""

    # Assegnazione nomi file tramite logica anti-collisione di motore_pdf
    avvisi = [
        motore_pdf.Avviso(
            pagina=item["page"],
            destinatario=item["destinatario"],
            nome=item["nome"],
            cognome=item["cognome"],
            codice_fiscale=item["codiceFiscale"],
            errore=item["error"],
        )
        for item in records
    ]
    motore_pdf.assegna_nomi_file(avvisi)

    notices: list[dict[str, Any]] = []
    suggested_ranges: list[dict[str, str]] = []
    regex_count = 0
    ai_count = 0
    recognized_count = 0
    review_count = 0

    for item, avviso in zip(records, avvisi):
        fname = avviso.file or f"Avviso_{item['page']:03d}.pdf"
        stem = fname[:-4] if fname.lower().endswith(".pdf") else fname
        if item["recognized"]:
            recognized_count += 1
        if item["needsReview"] or not item["recognized"]:
            review_count += 1
        if item["source"] in ("regex", "regex_relaxed"):
            regex_count += 1
        if item["aiFallbackUsed"] or item["source"] == "ai":
            ai_count += 1

        notices.append({
            "page": item["page"],
            "docId": item["docId"],
            "sourcePage": item["sourcePage"],
            "destinatario": item["destinatario"],
            "nome": item["nome"],
            "cognome": item["cognome"],
            "codiceFiscale": item["codiceFiscale"],
            "cfCheck": item["cfCheck"],
            "filename": fname,
            "stem": stem,
            "recognized": item["recognized"],
            "needsReview": bool(item["needsReview"] or not item["recognized"]),
            "source": item["source"],
            "confidence": item["confidence"],
            "aiFallbackUsed": item["aiFallbackUsed"],
            "ocrUsed": item["ocrUsed"],
            "error": item["error"],
        })
        suggested_ranges.append({"name": stem, "spec": str(item["page"])})

    return {
        "isPagopaDocument": bool(any_pagopa),
        "totalPages": len(notices),
        "recognizedCount": recognized_count,
        "reviewCount": review_count,
        "regexCount": regex_count,
        "aiFallbackCount": ai_count,
        "notices": notices,
        "suggestedRanges": suggested_ranges,
    }


__all__ = [
    "analyze_pagopa_pages",
    "page_has_pagopa_markers",
    "quick_detect_pagopa_document",
]
