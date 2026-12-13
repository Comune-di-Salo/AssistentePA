"""Motore AcroForm ibrido per Edit PDF (Deterministico/Geometrico + OCR ONNX -> Fallback AI).

Livello 1 (Deterministico/Geometrico):
- Legge eventuali widget AcroForm nativi rispettando `page.rotation_matrix`
- Estrae testo nativo o via OCR ONNX locale (`pii_ocr` + cache SHA-256) sulle scansioni
- Rileva checkbox testuali (`[ ]`, `☐`, `□`), sottolineature (`___`, `....`),
  caselle e linee vettoriali (`page.get_drawings()`), contorni su scansioni (`cv2`)
  e spazi vuoti dopo etichette con due punti (`Nome:`, `Codice Fiscale:`, `Firma:`, `Data:`)

Livello 2 (Fallback AI centralizzato):
- Attiva `core.ai_adapter.detect_implicit_form_fields` solo quando il layout non è
  standard o le euristiche locali rilevano copertura insufficiente/bassa confidenza.

Scrittura PDF:
- Applica i widget su coordinate raw tramite `visible * page.derotation_matrix` e
  imposta `need_appearances(True)` sul documento finale.
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path
from typing import Any, Mapping, Sequence

import pymupdf as fitz

try:
    import cv2  # type: ignore
    import numpy as np  # type: ignore
except ImportError:  # pragma: no cover - ambienti minimi senza opencv
    cv2 = None  # type: ignore[assignment]
    np = None  # type: ignore[assignment]

try:
    import pii_ocr
    from core.ai_adapter import (
        Sha256DiskCache,
        detect_implicit_form_fields,
        get_default_cache,
    )
    from core.schemas import AcroFormField
except ImportError:  # pragma: no cover - fallback import da root repository
    from engine import pii_ocr  # type: ignore
    from engine.core.ai_adapter import (  # type: ignore
        Sha256DiskCache,
        detect_implicit_form_fields,
        get_default_cache,
    )
    from engine.core.schemas import AcroFormField  # type: ignore


_CHECKBOX_RE = re.compile(r"(?:\[\s?\]|☐|□|▢|❏|❑|❍|\(\s\))")
_UNDERLINE_RE = re.compile(r"(?:_{3,}|\.{5,}|…{2,}|-{5,})")
_SIGNATURE_RE = re.compile(
    r"\b(firma|sottoscrizione|il\s+dichiarante|il\s+richiedente|firma\s+leggibile|timbro\s+e\s+firma)\b",
    re.IGNORECASE,
)
_DATE_RE = re.compile(
    r"\b(data|nato\s+il|nata\s+il|scadenza|luogo\s+e\s+data|gg\s*/\s*mm\s*/\s*aaaa|dd\s*/\s*mm\s*/\s*yyyy)\b",
    re.IGNORECASE,
)
_MULTILINE_RE = re.compile(
    r"\b(note|annotazioni|descrizione|motivazione|oggetto|osservazioni|dichiarazioni|ulteriori\s+informazioni)\b",
    re.IGNORECASE,
)
_COLON_LABEL_RE = re.compile(r"^\s*([A-Za-zÀ-ÖØ-öø-ÿ0-9'°/().,\-\s]{2,48}):\s*$")
_FORM_PAGE_KEYWORDS_RE = re.compile(
    r"\b(dichiar|modulo|istanza|sottoscritt|cognome|codice\s+fiscale|firma|barrare|richied|recapito|residente|nato\s+a|data\s+di\s+nascita|domanda)\b",
    re.IGNORECASE,
)

_WIDGET_TYPE_TO_SCHEMA = {
    "text": "text",
    "checkbox": "checkbox",
    "radiobutton": "radio",
    "signature": "signature",
    "combobox": "dropdown",
    "listbox": "dropdown",
    "button": "button",
}


def _slugify_field_name(label: str, fallback: str = "campo") -> str:
    norm = unicodedata.normalize("NFKD", str(label or ""))
    ascii_only = "".join(ch for ch in norm if not unicodedata.combining(ch)).lower()
    cleaned = re.sub(r"[^a-z0-9]+", "_", ascii_only).strip("_")
    return (cleaned[:36] or fallback)


def _clamp_norm_bbox(
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    page_w: float,
    page_h: float,
) -> tuple[float, float, float, float]:
    pw = max(float(page_w), 1.0)
    ph = max(float(page_h), 1.0)
    nx0 = max(0.0, min(0.995, float(x0) / pw))
    ny0 = max(0.0, min(0.995, float(y0) / ph))
    nx1 = max(nx0 + 0.005, min(1.0, float(x1) / pw))
    ny1 = max(ny0 + 0.005, min(1.0, float(y1) / ph))
    return (round(nx0, 5), round(ny0, 5), round(nx1, 5), round(ny1, 5))


def _bbox_iou(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    ix0 = max(a[0], b[0])
    iy0 = max(a[1], b[1])
    ix1 = min(a[2], b[2])
    iy1 = min(a[3], b[3])
    iw = max(0.0, ix1 - ix0)
    ih = max(0.0, iy1 - iy0)
    inter = iw * ih
    if inter <= 0.0:
        return 0.0
    area_a = max(1e-8, (a[2] - a[0]) * (a[3] - a[1]))
    area_b = max(1e-8, (b[2] - b[0]) * (b[3] - b[1]))
    return inter / (area_a + area_b - inter)


def _center_inside(inner: tuple[float, float, float, float], outer: tuple[float, float, float, float]) -> bool:
    cx = (inner[0] + inner[2]) * 0.5
    cy = (inner[1] + inner[3]) * 0.5
    return outer[0] <= cx <= outer[2] and outer[1] <= cy <= outer[3]


def _classify_field_type_from_label(
    label: str,
    *,
    default_type: str = "text",
    height_pt: float = 18.0,
) -> str:
    clean = str(label or "").strip()
    if _SIGNATURE_RE.search(clean):
        return "signature"
    if _DATE_RE.search(clean):
        return "date"
    if _MULTILINE_RE.search(clean) and height_pt >= 28.0:
        return "multiline"
    if default_type == "text" and height_pt >= 38.0:
        return "multiline"
    return default_type


def _extract_native_lines(page: fitz.Page) -> list[dict[str, Any]]:
    lines: list[dict[str, Any]] = []
    text_dict = page.get_text("dict") or {}
    for block in text_dict.get("blocks") or []:
        if block.get("type", 0) != 0:
            continue
        for line in block.get("lines") or []:
            spans: list[dict[str, Any]] = []
            parts: list[str] = []
            for sp in line.get("spans") or []:
                txt = str(sp.get("text") or "")
                if not txt:
                    continue
                bbox = sp.get("bbox")
                if not bbox or len(bbox) != 4:
                    continue
                spans.append({"text": txt, "bbox": tuple(float(v) for v in bbox)})
                parts.append(txt)
            line_bbox = line.get("bbox")
            full = "".join(parts)
            if full.strip() and line_bbox and len(line_bbox) == 4:
                lines.append({
                    "text": full,
                    "bbox": tuple(float(v) for v in line_bbox),
                    "spans": spans,
                })
    return lines


def _ocr_lines_to_page_lines(
    raw_ocr: Mapping[str, Any],
    page_w: float,
    page_h: float,
) -> tuple[str, list[dict[str, Any]]]:
    ocr_text = str(raw_ocr.get("text") or "")
    size = raw_ocr.get("size")
    if isinstance(size, (list, tuple)) and len(size) == 2 and size[0] and size[1]:
        sx = page_w / float(size[0])
        sy = page_h / float(size[1])
    else:
        dpi = float(raw_ocr.get("dpi") or 200.0)
        scale = 72.0 / max(dpi, 72.0)
        sx = scale
        sy = scale

    lines: list[dict[str, Any]] = []
    for item in raw_ocr.get("lines") or []:
        if not isinstance(item, Mapping):
            continue
        txt = str(item.get("text") or "")
        if not txt.strip():
            continue
        bbox = item.get("bbox") or item.get("box")
        if isinstance(bbox, (list, tuple)) and len(bbox) == 4:
            if isinstance(bbox[0], (list, tuple)):
                xs = [float(pt[0]) * sx for pt in bbox]
                ys = [float(pt[1]) * sy for pt in bbox]
                x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
            else:
                x0, y0, x1, y1 = (
                    float(bbox[0]) * sx,
                    float(bbox[1]) * sy,
                    float(bbox[2]) * sx,
                    float(bbox[3]) * sy,
                )
            lines.append({
                "text": txt,
                "bbox": (x0, y0, x1, y1),
                "spans": [{"text": txt, "bbox": (x0, y0, x1, y1)}],
            })
    return ocr_text, lines


def _extract_page_text_and_lines(
    page: fitz.Page,
    page_idx: int,
    *,
    pdf_bytes: bytes | None = None,
    use_ocr: bool = True,
    ocr_preset: str = "balanced",
    cache: Sha256DiskCache | None = None,
) -> tuple[str, list[dict[str, Any]], list[dict[str, Any]], bool]:
    """Estrae testo/righe native oppure attiva OCR ONNX locale con cache su scansioni."""
    pw = float(page.rect.width)
    ph = float(page.rect.height)
    native_text = page.get_text("text") or ""
    native_lines = _extract_native_lines(page)
    alnum = sum(ch.isalnum() for ch in native_text)

    used_ocr = False
    text = native_text
    lines = native_lines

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
            if isinstance(raw_ocr, Mapping):
                ocr_text, ocr_lines = _ocr_lines_to_page_lines(raw_ocr, pw, ph)
                if ocr_text.strip() or ocr_lines:
                    text = ocr_text
                    lines = ocr_lines
                    used_ocr = True

    layout_blocks = [
        {
            "text": ln["text"].strip()[:120],
            "bbox": list(_clamp_norm_bbox(*ln["bbox"], pw, ph)),
        }
        for ln in lines[:60]
        if ln["text"].strip()
    ]
    return text, lines, layout_blocks, used_ocr


def _find_label_near(
    rect: tuple[float, float, float, float],
    lines: Sequence[Mapping[str, Any]],
    fallback: str,
) -> str:
    rx0, ry0, rx1, ry1 = rect
    rcy = (ry0 + ry1) * 0.5
    best_left: tuple[float, str] | None = None
    best_above: tuple[float, str] | None = None
    best_below: tuple[float, str] | None = None

    for ln in lines:
        txt = re.sub(r"[_.\-…☐□\[\]]+", " ", str(ln["text"] or "")).strip(" :;-")
        if not txt or len(txt) < 2:
            continue
        lx0, ly0, lx1, ly1 = ln["bbox"]
        lcy = (ly0 + ly1) * 0.5

        # Etichetta a sinistra sulla stessa fascia orizzontale
        if abs(lcy - rcy) <= max(14.0, (ry1 - ry0) * 0.9) and lx1 <= rx0 + 8.0:
            dist = max(0.0, rx0 - lx1)
            if dist <= 160.0 and (best_left is None or dist < best_left[0]):
                best_left = (dist, txt)

        # Etichetta subito sopra
        overlap_x = min(rx1, lx1) - max(rx0, lx0)
        if ly1 <= ry0 + 4.0 and (ry0 - ly1) <= 28.0 and (overlap_x > -30.0):
            dist = max(0.0, ry0 - ly1) + max(0.0, abs(lx0 - rx0) * 0.15)
            if best_above is None or dist < best_above[0]:
                best_above = (dist, txt)

        # Etichetta subito sotto (es. "Firma del richiedente" sotto linea)
        if ly0 >= ry1 - 4.0 and (ly0 - ry1) <= 24.0 and (overlap_x > -20.0):
            dist = max(0.0, ly0 - ry1) + max(0.0, abs(lx0 - rx0) * 0.15)
            if best_below is None or dist < best_below[0]:
                best_below = (dist, txt)

    if best_left:
        return best_left[1][:64]
    if best_above:
        return best_above[1][:64]
    if best_below:
        return best_below[1][:64]
    return fallback


def _detect_native_widgets(page: fitz.Page, page_no: int) -> list[AcroFormField]:
    pw = float(page.rect.width)
    ph = float(page.rect.height)
    rot_m = page.rotation_matrix
    out: list[AcroFormField] = []
    for idx, widget in enumerate(page.widgets() or (), start=1):
        vis = (widget.rect * rot_m).normalize()
        bbox = _clamp_norm_bbox(vis.x0, vis.y0, vis.x1, vis.y1, pw, ph)
        wtype_raw = str(getattr(widget, "field_type_string", "") or "Text").strip().lower()
        ftype = _WIDGET_TYPE_TO_SCHEMA.get(wtype_raw, "text")
        flags = int(getattr(widget, "field_flags", 0) or 0)
        if ftype == "text" and (flags & getattr(fitz, "PDF_TX_FIELD_IS_MULTILINE", 4096)):
            ftype = "multiline"
        label = str(getattr(widget, "field_label", "") or getattr(widget, "field_name", "") or f"Campo {idx}").strip()
        if ftype == "text":
            ftype = _classify_field_type_from_label(label, default_type="text", height_pt=vis.height)
        out.append(
            AcroFormField(
                field_type=ftype,  # type: ignore[arg-type]
                page=page_no,
                bbox=bbox,
                label=label,
                confidence=1.0,
                name=str(getattr(widget, "field_name", "") or ""),
                value=str(getattr(widget, "field_value", "") or ""),
                required=bool(flags & getattr(fitz, "PDF_FIELD_IS_REQUIRED", 2)),
                normalized=True,
                source="native",
            )
        )
    return out


def _detect_text_patterns(
    lines: Sequence[Mapping[str, Any]],
    page_no: int,
    pw: float,
    ph: float,
) -> list[AcroFormField]:
    fields: list[AcroFormField] = []
    for ln in lines:
        line_text = str(ln["text"] or "")
        for sp in ln.get("spans") or []:
            txt = str(sp["text"] or "")
            if not txt.strip():
                continue
            sx0, sy0, sx1, sy1 = sp["bbox"]
            span_w = max(sx1 - sx0, 1.0)
            span_h = max(sy1 - sy0, 10.0)
            n_chars = max(len(txt), 1)

            # 1. Checkbox testuali
            for m in _CHECKBOX_RE.finditer(txt):
                cx0 = sx0 + (m.start() / n_chars) * span_w
                cx1 = max(cx0 + 11.0, sx0 + (m.end() / n_chars) * span_w)
                side = max(11.0, min(16.0, span_h * 0.95))
                cy0 = sy0 + max(0.0, (span_h - side) * 0.5)
                box = (cx0, cy0, min(pw, cx0 + side), min(ph, cy0 + side))
                after = re.sub(r"[_.\-…☐□\[\]]+", " ", txt[m.end():]).strip(" :;-")
                before = re.sub(r"[_.\-…☐□\[\]]+", " ", txt[:m.start()]).strip(" :;-")
                label = after[:60] if len(after) >= 2 else (before[:60] if len(before) >= 2 else _find_label_near(box, lines, "Opzione"))
                fields.append(
                    AcroFormField(
                        field_type="checkbox",
                        page=page_no,
                        bbox=_clamp_norm_bbox(*box, pw, ph),
                        label=label or "Opzione",
                        confidence=0.92,
                        normalized=True,
                        source="heuristic",
                    )
                )

            # 2. Spazi sottolineati / punteggiati (___, ....., -----)
            for m in _UNDERLINE_RE.finditer(txt):
                ux0 = sx0 + (m.start() / n_chars) * span_w
                ux1 = sx0 + (m.end() / n_chars) * span_w
                if ux1 - ux0 < 24.0:
                    continue
                prefix = re.sub(r"[_.\-…☐□\[\]]+", " ", txt[:m.start()]).strip(" :;-")
                box_h = max(16.0, min(24.0, span_h * 1.35))
                uy1 = min(ph, sy1 + 2.0)
                uy0 = max(0.0, uy1 - box_h)
                label = prefix[:64] if len(prefix) >= 2 else _find_label_near((ux0, uy0, ux1, uy1), lines, "Campo testo")
                ftype = _classify_field_type_from_label(label, default_type="text", height_pt=box_h)
                if ftype == "signature":
                    uy0 = max(0.0, uy1 - max(28.0, box_h))
                fields.append(
                    AcroFormField(
                        field_type=ftype,  # type: ignore[arg-type]
                        page=page_no,
                        bbox=_clamp_norm_bbox(ux0, uy0, ux1, uy1, pw, ph),
                        label=label or "Campo testo",
                        confidence=0.90,
                        normalized=True,
                        source="heuristic",
                    )
                )

        # 3. Etichette terminate da ":" con spazio libero a destra (tipico DOCX/moduli PA)
        colon_m = _COLON_LABEL_RE.match(line_text)
        if colon_m and not _UNDERLINE_RE.search(line_text) and not _CHECKBOX_RE.search(line_text):
            lx0, ly0, lx1, ly1 = ln["bbox"]
            # Verifica se esiste altro testo sulla stessa fascia orizzontale a destra
            right_limit = pw - 36.0
            for other in lines:
                if other is ln:
                    continue
                ox0, oy0, ox1, oy1 = other["bbox"]
                if abs(((oy0 + oy1) * 0.5) - ((ly0 + ly1) * 0.5)) <= 10.0 and ox0 > lx1 + 4.0:
                    right_limit = min(right_limit, ox0 - 8.0)
            if right_limit - lx1 >= 55.0:
                label = colon_m.group(1).strip()
                fx0 = lx1 + 6.0
                fx1 = min(pw - 36.0, max(fx0 + 55.0, min(right_limit, fx0 + 240.0)))
                fh = max(16.0, min(22.0, (ly1 - ly0) * 1.25))
                fy0 = max(0.0, ly0 - 2.0)
                fy1 = min(ph, fy0 + fh)
                ftype = _classify_field_type_from_label(label, default_type="text", height_pt=fh)
                if ftype == "signature":
                    fy1 = min(ph, fy0 + max(28.0, fh))
                fields.append(
                    AcroFormField(
                        field_type=ftype,  # type: ignore[arg-type]
                        page=page_no,
                        bbox=_clamp_norm_bbox(fx0, fy0, fx1, fy1, pw, ph),
                        label=label,
                        confidence=0.80,
                        normalized=True,
                        source="heuristic",
                    )
                )

    return fields


def _has_text_inside(rect: tuple[float, float, float, float], lines: Sequence[Mapping[str, Any]]) -> bool:
    rx0, ry0, rx1, ry1 = rect
    chars = 0
    for ln in lines:
        lx0, ly0, lx1, ly1 = ln["bbox"]
        cx = (lx0 + lx1) * 0.5
        cy = (ly0 + ly1) * 0.5
        if rx0 <= cx <= rx1 and ry0 <= cy <= ry1:
            chars += sum(ch.isalnum() for ch in str(ln["text"] or ""))
            if chars >= 2:
                return True
    return False


def _merge_small_box_rows(
    small_boxes: list[tuple[float, float, float, float]],
    lines: Sequence[Mapping[str, Any]],
    page_no: int,
    pw: float,
    ph: float,
) -> tuple[list[AcroFormField], set[int]]:
    """Unisce sequenze di >=4 caselle piccole allineate (es. CF/CAP/Data) in un unico campo."""
    if len(small_boxes) < 4:
        return [], set()

    indexed = sorted(enumerate(small_boxes), key=lambda item: ((item[1][1] + item[1][3]) * 0.5, item[1][0]))
    used: set[int] = set()
    merged: list[AcroFormField] = []

    i = 0
    while i < len(indexed):
        idx_start, b0 = indexed[i]
        if idx_start in used:
            i += 1
            continue
        cy0 = (b0[1] + b0[3]) * 0.5
        h0 = b0[3] - b0[1]
        row = [(idx_start, b0)]
        j = i + 1
        while j < len(indexed):
            idx_j, bj = indexed[j]
            cyj = (bj[1] + bj[3]) * 0.5
            hj = bj[3] - bj[1]
            if abs(cyj - cy0) <= max(5.0, h0 * 0.4) and abs(hj - h0) <= 6.0:
                prev_b = row[-1][1]
                if bj[0] - prev_b[2] <= 12.0:
                    row.append((idx_j, bj))
            j += 1
        if len(row) >= 4:
            x0 = min(b[0] for _, b in row)
            y0 = min(b[1] for _, b in row)
            x1 = max(b[2] for _, b in row)
            y1 = max(b[3] for _, b in row)
            label = _find_label_near((x0, y0, x1, y1), lines, "Codice / Valore")
            ftype = _classify_field_type_from_label(label, default_type="text", height_pt=y1 - y0)
            merged.append(
                AcroFormField(
                    field_type=ftype,  # type: ignore[arg-type]
                    page=page_no,
                    bbox=_clamp_norm_bbox(x0, y0, x1, y1, pw, ph),
                    label=label,
                    confidence=0.89,
                    normalized=True,
                    source="heuristic",
                )
            )
            for idx_k, _ in row:
                used.add(idx_k)
        i += 1
    return merged, used


def _detect_vector_geometry(
    page: fitz.Page,
    lines: Sequence[Mapping[str, Any]],
    page_no: int,
    pw: float,
    ph: float,
) -> tuple[list[AcroFormField], int]:
    drawings = page.get_drawings() or []
    if not drawings:
        return [], 0

    horiz_lines: list[tuple[float, float, float, float]] = []
    small_boxes: list[tuple[float, float, float, float]] = []
    wide_boxes: list[tuple[float, float, float, float]] = []

    for dr in drawings:
        r = dr.get("rect")
        if r is None:
            continue
        x0, y0, x1, y1 = float(r.x0), float(r.y0), float(r.x1), float(r.y1)
        w = x1 - x0
        h = y1 - y0
        if w <= 0 or h < 0:
            continue
        if w >= 35.0 and w < pw * 0.92 and h <= 3.0:
            horiz_lines.append((x0, y0, x1, y1))
            continue
        for item in dr.get("items") or ():
            if item and item[0] == "l":
                p1, p2 = item[1], item[2]
                if abs(float(p1.y) - float(p2.y)) <= 1.8:
                    lx0, lx1 = sorted((float(p1.x), float(p2.x)))
                    if 35.0 <= (lx1 - lx0) < pw * 0.92:
                        ly = (float(p1.y) + float(p2.y)) * 0.5
                        horiz_lines.append((lx0, ly, lx1, ly + 1.0))

        if 7.0 <= w <= pw * 0.92 and 7.0 <= h <= 165.0:
            if _has_text_inside((x0 + 1.0, y0 + 1.0, x1 - 1.0, y1 - 1.0), lines):
                continue
            if 7.0 <= w <= 22.0 and 7.0 <= h <= 22.0 and 0.65 <= (w / h) <= 1.5:
                small_boxes.append((x0, y0, x1, y1))
            elif w >= 45.0 and h >= 12.0:
                wide_boxes.append((x0, y0, x1, y1))

    out: list[AcroFormField] = []
    merged_rows, used_small = _merge_small_box_rows(small_boxes, lines, page_no, pw, ph)
    out.extend(merged_rows)

    for idx, sb in enumerate(small_boxes):
        if idx in used_small:
            continue
        label = _find_label_near(sb, lines, "Casella")
        out.append(
            AcroFormField(
                field_type="checkbox",
                page=page_no,
                bbox=_clamp_norm_bbox(*sb, pw, ph),
                label=label,
                confidence=0.90,
                normalized=True,
                source="heuristic",
            )
        )

    for wb in wide_boxes:
        wh = wb[3] - wb[1]
        label = _find_label_near(wb, lines, "Campo")
        ftype = _classify_field_type_from_label(label, default_type="text", height_pt=wh)
        out.append(
            AcroFormField(
                field_type=ftype,  # type: ignore[arg-type]
                page=page_no,
                bbox=_clamp_norm_bbox(*wb, pw, ph),
                label=label,
                confidence=0.88,
                normalized=True,
                source="heuristic",
            )
        )

    for hl in horiz_lines:
        box = (hl[0], max(0.0, hl[1] - 18.0), hl[2], min(ph, hl[1] + 1.0))
        label = _find_label_near(box, lines, "Campo riga")
        ftype = _classify_field_type_from_label(label, default_type="text", height_pt=18.0)
        if ftype == "signature":
            box = (hl[0], max(0.0, hl[1] - 28.0), hl[2], min(ph, hl[1] + 1.0))
        out.append(
            AcroFormField(
                field_type=ftype,  # type: ignore[arg-type]
                page=page_no,
                bbox=_clamp_norm_bbox(*box, pw, ph),
                label=label,
                confidence=0.84,
                normalized=True,
                source="heuristic",
            )
        )

    return out, len(drawings)


def _detect_scan_geometry(
    page: fitz.Page,
    lines: Sequence[Mapping[str, Any]],
    page_no: int,
    pw: float,
    ph: float,
) -> list[AcroFormField]:
    """Rileva caselle e checkbox su scansioni pure tramite OpenCV (se disponibile)."""
    if cv2 is None or np is None:
        return []
    dpi = 150.0
    scale = dpi / 72.0
    pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), colorspace=fitz.csGRAY, alpha=False)
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape((pix.height, pix.width))
    _, binary = cv2.threshold(img, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)

    contours, _ = cv2.findContours(binary, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    small_boxes: list[tuple[float, float, float, float]] = []
    wide_boxes: list[tuple[float, float, float, float]] = []
    for cnt in contours:
        x, y, w_px, h_px = cv2.boundingRect(cnt)
        w_pt = w_px / scale
        h_pt = h_px / scale
        if not (7.0 <= w_pt <= pw * 0.90 and 7.0 <= h_pt <= 150.0):
            continue
        peri = cv2.arcLength(cnt, True)
        approx = cv2.approxPolyDP(cnt, 0.04 * peri, True)
        if len(approx) < 4 or len(approx) > 6:
            continue
        rect_pt = (x / scale, y / scale, (x + w_px) / scale, (y + h_px) / scale)
        if _has_text_inside((rect_pt[0] + 2.0, rect_pt[1] + 2.0, rect_pt[2] - 2.0, rect_pt[3] - 2.0), lines):
            continue
        if 8.0 <= w_pt <= 20.0 and 8.0 <= h_pt <= 20.0 and 0.7 <= (w_pt / h_pt) <= 1.4:
            small_boxes.append(rect_pt)
        elif w_pt >= 50.0 and h_pt >= 12.0:
            wide_boxes.append(rect_pt)

    out: list[AcroFormField] = []
    merged_rows, used_small = _merge_small_box_rows(small_boxes, lines, page_no, pw, ph)
    out.extend(merged_rows)
    for idx, sb in enumerate(small_boxes):
        if idx not in used_small:
            label = _find_label_near(sb, lines, "Casella")
            out.append(
                AcroFormField(
                    field_type="checkbox",
                    page=page_no,
                    bbox=_clamp_norm_bbox(*sb, pw, ph),
                    label=label,
                    confidence=0.83,
                    normalized=True,
                    source="heuristic",
                )
            )
    for wb in wide_boxes[:40]:
        label = _find_label_near(wb, lines, "Campo")
        ftype = _classify_field_type_from_label(label, default_type="text", height_pt=wb[3] - wb[1])
        out.append(
            AcroFormField(
                field_type=ftype,  # type: ignore[arg-type]
                page=page_no,
                bbox=_clamp_norm_bbox(*wb, pw, ph),
                label=label,
                confidence=0.81,
                normalized=True,
                source="heuristic",
            )
        )
    return out


def _deduplicate_fields(fields: Sequence[AcroFormField]) -> list[AcroFormField]:
    prio = {"native": 3, "heuristic": 2, "ai": 1}
    ordered = sorted(
        fields,
        key=lambda f: (prio.get(f.source, 0), f.confidence, (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1])),
        reverse=True,
    )
    kept: list[AcroFormField] = []
    for cand in ordered:
        dup = False
        for prev in kept:
            if _bbox_iou(cand.bbox, prev.bbox) > 0.45:
                dup = True
                break
            if cand.field_type == prev.field_type and (
                _center_inside(cand.bbox, prev.bbox) or _center_inside(prev.bbox, cand.bbox)
            ):
                dup = True
                break
        if not dup:
            kept.append(cand)
    kept.sort(key=lambda f: (round(f.bbox[1], 3), round(f.bbox[0], 3)))
    return kept


def _assign_unique_names(fields: Sequence[AcroFormField], page_no: int) -> list[AcroFormField]:
    used: set[str] = set()
    named: list[AcroFormField] = []
    for f in fields:
        base = f.name.strip() if f.name.strip() else f"p{page_no}_{_slugify_field_name(f.label)}"
        candidate = base
        idx = 2
        while candidate.lower() in used:
            candidate = f"{base}_{idx}"
            idx += 1
        used.add(candidate.lower())
        named.append(
            AcroFormField(
                field_type=f.field_type,
                page=page_no,
                bbox=f.bbox,
                label=f.label,
                confidence=f.confidence,
                name=candidate,
                value=f.value,
                required=f.required,
                normalized=True,
                source=f.source,
            )
        )
    return named


def detect_page_acroform_deterministic(
    page: fitz.Page,
    workspace_page_no: int,
    *,
    lines: Sequence[Mapping[str, Any]] | None = None,
    is_scanned: bool = False,
) -> tuple[list[AcroFormField], int]:
    """Livello 1: rileva widget nativi, pattern testuali, geometria vettoriale e scansioni."""
    pw = float(page.rect.width)
    ph = float(page.rect.height)
    resolved_lines = list(lines) if lines is not None else _extract_native_lines(page)

    candidates: list[AcroFormField] = []
    candidates.extend(_detect_native_widgets(page, workspace_page_no))
    candidates.extend(_detect_text_patterns(resolved_lines, workspace_page_no, pw, ph))
    vec_fields, drawing_count = _detect_vector_geometry(page, resolved_lines, workspace_page_no, pw, ph)
    candidates.extend(vec_fields)
    if drawing_count == 0 and is_scanned:
        candidates.extend(_detect_scan_geometry(page, resolved_lines, workspace_page_no, pw, ph))

    deduped = _deduplicate_fields(candidates)
    return _assign_unique_names(deduped, workspace_page_no), drawing_count


def _should_trigger_ai_fallback(
    page_text: str,
    det_fields: Sequence[AcroFormField],
    *,
    ai_fallback: bool,
    force_ai: bool,
) -> bool:
    if not ai_fallback:
        return False
    if force_ai:
        return True
    alnum = sum(ch.isalnum() for ch in str(page_text or ""))
    if alnum < 40:
        return False
    if len(det_fields) == 0:
        return True
    if len(det_fields) < 2 and _FORM_PAGE_KEYWORDS_RE.search(page_text):
        return True
    heuristic_confs = [f.confidence for f in det_fields if f.source == "heuristic"]
    if heuristic_confs and (sum(heuristic_confs) / len(heuristic_confs)) < 0.72:
        return True
    return False


def analyze_document_acroform(
    page_entries: Sequence[Mapping[str, Any]],
    *,
    ai_fallback: bool = True,
    force_ai: bool = False,
    use_ocr: bool = True,
    ocr_preset: str = "balanced",
    cache: Sha256DiskCache | None = None,
) -> dict[str, Any]:
    """Esegue l'analisi AcroForm a 2 livelli (Deterministico + Fallback AI) su un set di pagine."""
    disk_cache = cache or get_default_cache()
    opened: dict[str, tuple[fitz.Document, bytes]] = {}
    all_fields: list[dict[str, Any]] = []
    page_summaries: list[dict[str, Any]] = []
    ai_pages: list[int] = []
    ocr_pages: list[int] = []
    counts = {"native": 0, "heuristic": 0, "ai": 0}
    warnings: list[str] = []

    try:
        for workspace_idx, entry in enumerate(page_entries, start=1):
            doc_id = str(entry.get("docId") or "")
            src_page = int(entry.get("sourcePage") or 1)
            path = Path(str(entry["path"]))
            if doc_id not in opened:
                raw_bytes = path.read_bytes()
                opened[doc_id] = (fitz.open(stream=raw_bytes, filetype="pdf"), raw_bytes)
            doc, raw_bytes = opened[doc_id]
            page = doc[src_page - 1]
            pw = float(page.rect.width)
            ph = float(page.rect.height)

            page_text, lines, layout_blocks, used_ocr = _extract_page_text_and_lines(
                page,
                src_page - 1,
                pdf_bytes=raw_bytes,
                use_ocr=use_ocr,
                ocr_preset=ocr_preset,
                cache=disk_cache,
            )
            if used_ocr:
                ocr_pages.append(workspace_idx)

            det_fields, _ = detect_page_acroform_deterministic(
                page,
                workspace_idx,
                lines=lines,
                is_scanned=used_ocr or (sum(ch.isalnum() for ch in (page.get_text("text") or "")) < 20),
            )

            merged = list(det_fields)
            ai_used_on_page = False
            if _should_trigger_ai_fallback(
                page_text,
                det_fields,
                ai_fallback=ai_fallback,
                force_ai=force_ai,
            ):
                ai_fields = detect_implicit_form_fields(
                    page_text,
                    page=workspace_idx,
                    layout_blocks=layout_blocks,
                    page_size=(pw, ph),
                    use_cache=True,
                    silent_fallback=True,
                    cache=disk_cache,
                )
                if ai_fields:
                    ai_used_on_page = True
                    ai_pages.append(workspace_idx)
                    merged = _assign_unique_names(_deduplicate_fields([*det_fields, *ai_fields]), workspace_idx)

            for f in merged:
                counts[f.source] = counts.get(f.source, 0) + 1
                all_fields.append(f.to_dict())

            page_summaries.append({
                "page": workspace_idx,
                "docId": doc_id,
                "sourcePage": src_page,
                "ocrUsed": used_ocr,
                "aiFallbackUsed": ai_used_on_page,
                "fieldCount": len(merged),
            })
    finally:
        for doc, _raw in opened.values():
            doc.close()

    return {
        "fields": all_fields,
        "pages": page_summaries,
        "totalFields": len(all_fields),
        "countsBySource": counts,
        "aiFallbackUsed": len(ai_pages) > 0,
        "aiPages": ai_pages,
        "ocrPages": ocr_pages,
        "warnings": warnings,
    }


def apply_acroform_fields_to_page(
    page: fitz.Page,
    fields: Sequence[AcroFormField | Mapping[str, Any]],
    *,
    used_names: set[str] | None = None,
    page_number: int = 1,
) -> int:
    """Scrive widget AcroForm compilabili reali su `page` rispettando `derotation_matrix`."""
    parsed: list[AcroFormField] = [
        f if isinstance(f, AcroFormField) else AcroFormField.from_dict({**dict(f), "page": page_number})
        for f in fields
    ]

    keep_native_names = {f.name for f in parsed if f.source == "native" and f.name}
    existing_widgets = list(page.widgets() or ())
    existing_native_kept: set[str] = set()
    for w in existing_widgets:
        w_name = str(getattr(w, "field_name", "") or "")
        if w_name and w_name in keep_native_names:
            existing_native_kept.add(w_name)
        else:
            page.delete_widget(w)

    pw = float(page.rect.width)
    ph = float(page.rect.height)
    derot = page.derotation_matrix
    names_registry = used_names if used_names is not None else set()
    names_registry.update(n.lower() for n in existing_native_kept)

    added_count = len(existing_native_kept)
    for idx, f in enumerate(parsed, start=1):
        if f.source == "native" and f.name in existing_native_kept:
            continue

        x0, y0, x1, y1 = f.bbox
        vis = fitz.Rect(x0 * pw, y0 * ph, x1 * pw, y1 * ph).normalize()
        if vis.width < 6.0:
            vis.x1 = min(pw, vis.x0 + 12.0)
        if vis.height < 6.0:
            vis.y1 = min(ph, vis.y0 + 14.0)
        raw = (vis * derot).normalize()

        base_name = f.name.strip() or f"p{page_number}_{_slugify_field_name(f.label, f'campo_{idx}')}"
        candidate = base_name
        suffix = 2
        while candidate.lower() in names_registry:
            candidate = f"{base_name}_{suffix}"
            suffix += 1
        names_registry.add(candidate.lower())

        widget = fitz.Widget()
        widget.rect = raw
        widget.field_name = candidate
        widget.field_label = f.label
        widget.border_width = 0.8
        widget.border_color = (0.14, 0.48, 0.44)
        widget.fill_color = (0.95, 0.99, 0.97)
        widget.text_color = (0.07, 0.1, 0.15)

        if f.field_type == "checkbox":
            widget.field_type = fitz.PDF_WIDGET_TYPE_CHECKBOX
            if f.value.strip().lower() in ("1", "true", "yes", "si", "sì", "on", "x"):
                widget.field_value = True
        elif f.field_type == "radio":
            widget.field_type = fitz.PDF_WIDGET_TYPE_CHECKBOX
        elif f.field_type == "signature":
            widget.field_type = fitz.PDF_WIDGET_TYPE_SIGNATURE
        elif f.field_type == "dropdown":
            widget.field_type = fitz.PDF_WIDGET_TYPE_COMBOBOX
            widget.choice_values = ["Seleziona..."]
            widget.text_fontsize = 10.0
        elif f.field_type == "button":
            widget.field_type = fitz.PDF_WIDGET_TYPE_BUTTON
            widget.button_caption = f.label[:24]
        elif f.field_type == "multiline":
            widget.field_type = fitz.PDF_WIDGET_TYPE_TEXT
            widget.field_flags |= getattr(fitz, "PDF_TX_FIELD_IS_MULTILINE", 4096)
            widget.text_fontsize = 10.0
            if f.value:
                widget.field_value = f.value
        else:
            widget.field_type = fitz.PDF_WIDGET_TYPE_TEXT
            widget.text_fontsize = 0.0 if vis.height < 15.0 else 10.0
            if f.value:
                widget.field_value = f.value

        if f.required:
            widget.field_flags |= getattr(fitz, "PDF_FIELD_IS_REQUIRED", 2)

        added = page.add_widget(widget)
        if added is not None:
            added.update()
        added_count += 1

    return added_count


__all__ = [
    "analyze_document_acroform",
    "apply_acroform_fields_to_page",
    "detect_page_acroform_deterministic",
]
