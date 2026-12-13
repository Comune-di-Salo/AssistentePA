"""Motore OCR trasversale ibrido (Deterministico ONNX -> Fallback AI + cache SHA-256).

Fornisce:
- Sbustamento trasparente `.p7m` / `.pdf.p7m` tramite `core.p7m` (senza alterare gli originali)
- Livello 1 (Deterministico): OCR locale ONNX (`pii_ocr`) con cache SHA-256 su disco
- Livello 2 (Fallback automatico AI): `core.ai_adapter.refine_ocr_content` attivato solo su
  bassa confidenza media, pagine degradate o tabelle complesse da ricostruire
- Esportazione in PDF ricercabile (text-layer invisibile `render_mode=3`), DOCX OOXML fedele al layout, TXT pulito o Markdown strutturato
"""
from __future__ import annotations

import html
import io
import re
import statistics
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Mapping, Sequence
from xml.sax.saxutils import escape as xml_escape

import pymupdf as fitz

try:
    import pii_ocr
    from core.ai_adapter import Sha256DiskCache, get_default_cache, refine_ocr_content
    from core.p7m import UnwrappedDocument, unwrap_document_bytes, unwrap_document_path
    from core.schemas import OcrPageResult
except ImportError:  # pragma: no cover - fallback import da root repository
    from engine import pii_ocr  # type: ignore
    from engine.core.ai_adapter import Sha256DiskCache, get_default_cache, refine_ocr_content  # type: ignore
    from engine.core.p7m import UnwrappedDocument, unwrap_document_bytes, unwrap_document_path  # type: ignore
    from engine.core.schemas import OcrPageResult  # type: ignore

DEFAULT_LOW_CONFIDENCE_THRESHOLD = 0.75
DEGRADED_LINE_SCORE_THRESHOLD = 0.65
DEGRADED_LINE_RATIO_THRESHOLD = 0.30

_INVALID_XML_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_HEADING_RE = re.compile(r"^(#{1,3})\s+(.+?)\s*$")
_BULLET_RE = re.compile(r"^\s*[-*•●▪■◦·∙○‣⁃]\s+(.+?)\s*$")
_NUMBERED_RE = re.compile(r"^\s*(\(?\d{1,3}[\.\)]|\(?[a-zA-Z]\))\s+(.+?)\s*$")
_TABLE_SEP_RE = re.compile(r"^\s*\|?(?:\s*:?-{2,}:?\s*\|)+\s*:?-{2,}:?\s*\|?\s*$")
_INLINE_MD_RE = re.compile(r"(\*\*[^*]+\*\*|\*[^*\n]+\*)")
_ANOMALOUS_SYMBOL_RE = re.compile(r"[^\w\s.,;:!?\'\"()\[\]/\\\-–—€%°§@#+=*<>«»]", re.UNICODE)
_NUMERIC_CELL_RE = re.compile(r"^[€$£]?\s*[+-]?\d[\d.,\s]*\s*[€$£%]?$")
_HTML_TABLE_RE = re.compile(r"<table\b[^>]*>.*?</table>", re.IGNORECASE | re.DOTALL)
_DEFAULT_PAGE_PT = (595.28, 841.89)
_DEFAULT_MARGIN_PT = 56.7


def _clean_xml_text(value: str) -> str:
    return _INVALID_XML_CHARS_RE.sub("", str(value or ""))


def _load_pdf_bytes(source: Path | str | bytes | bytearray, filename: str = "") -> UnwrappedDocument:
    """Carica e sbusta un file `.pdf` o `.pdf.p7m`/`.p7m` in sola lettura."""
    if isinstance(source, (bytes, bytearray)):
        return unwrap_document_bytes(bytes(source), filename or "documento.pdf", require_pdf=True)
    return unwrap_document_path(Path(source), require_pdf=True)


def _has_complex_markdown_table(text: str) -> bool:
    """Rileva tabelle Markdown con almeno 3 colonne o struttura a barre irregolare."""
    pipe_rows: list[int] = []
    for raw_line in str(text or "").splitlines():
        line = raw_line.strip()
        if "|" not in line:
            if len(pipe_rows) >= 2:
                break
            pipe_rows.clear()
            continue
        if _TABLE_SEP_RE.fullmatch(line):
            continue
        cols = [c for c in line.strip("|").split("|")]
        if len(cols) >= 2:
            pipe_rows.append(len(cols))
    if len(pipe_rows) < 2:
        return False
    if max(pipe_rows) >= 3:
        return True
    return len(set(pipe_rows)) > 1


def evaluate_ai_fallback_triggers(
    page_ocr: Mapping[str, Any],
    *,
    low_conf_threshold: float = DEFAULT_LOW_CONFIDENCE_THRESHOLD,
) -> tuple[bool, list[str], str]:
    """Valuta in modo deterministico se una pagina OCR richiede il fallback AI."""
    lines = [ln for ln in (page_ocr.get("lines") or []) if isinstance(ln, Mapping)]
    scores = [float(ln["score"]) for ln in lines if ln.get("score") is not None]
    avg_conf = (sum(scores) / len(scores)) if scores else 0.0
    avg_conf = max(0.0, min(1.0, avg_conf))
    text = str(page_ocr.get("text") or "")
    stripped = text.strip()
    angle = abs(float(page_ocr.get("angle") or 0.0))
    table_count = int(page_ocr.get("table_count") or 0)

    reasons: list[str] = []

    # 1. Confidenza media bassa o testo assente su scansione
    if avg_conf < low_conf_threshold or not stripped:
        reasons.append("low_confidence")

    # 2. Pagina degradata / inclinata / molto rumorosa
    low_line_ratio = (sum(1 for s in scores if s < DEGRADED_LINE_SCORE_THRESHOLD) / len(scores)) if scores else 0.0
    non_ws = re.sub(r"\s+", "", stripped)
    anomalous_ratio = (len(_ANOMALOUS_SYMBOL_RE.findall(non_ws)) / len(non_ws)) if non_ws else 0.0
    tokens = stripped.split()
    single_char_ratio = (sum(1 for t in tokens if len(t) == 1 and not t.isdigit()) / len(tokens)) if tokens else 0.0

    is_degraded = (
        (len(scores) >= 3 and low_line_ratio >= DEGRADED_LINE_RATIO_THRESHOLD)
        or (angle >= 2.5 and avg_conf < 0.85)
        or ("\ufffd" in stripped)
        or (len(non_ws) >= 20 and anomalous_ratio > 0.12)
        or (len(tokens) >= 8 and single_char_ratio >= 0.35)
    )
    if is_degraded:
        reasons.append("degraded")

    # 3. Tabelle complesse rilevate da layout o testo Markdown
    if table_count > 0 or _has_complex_markdown_table(stripped):
        reasons.append("complex_tables")

    if not reasons:
        return False, [], ""

    hints: list[str] = []
    if "complex_tables" in reasons:
        hints.append(
            "Ricostruisci e allinea eventuali tabelle in Markdown pulito (| col1 | col2 |) senza perdere celle."
        )
    if "degraded" in reasons:
        hints.append(
            "Documento scansionato degradato o inclinato: correggi refusi OCR evidenti e parole spezzate."
        )
    if "low_confidence" in reasons and "degraded" not in reasons:
        hints.append(
            "Confidenza OCR bassa: normalizza i caratteri ambigui mantenendo fedeltà al testo amministrativo."
        )
    return True, reasons, " ".join(hints)


def _extract_native_page_layout(page: fitz.Page) -> dict[str, Any]:
    """Estrae blocchi, righe con font/stile/bounding-box e tabelle da una pagina PDF nativa."""
    size = [round(float(page.rect.width), 2), round(float(page.rect.height), 2)]
    lines: list[dict[str, Any]] = []
    try:
        text_dict = page.get_text("dict", flags=fitz.TEXTFLAGS_TEXT)
    except Exception:
        text_dict = {}

    for blk_idx, block in enumerate(text_dict.get("blocks") or []):
        if int(block.get("type", -1)) != 0:
            continue
        for ln in block.get("lines") or []:
            spans_out: list[dict[str, Any]] = []
            total_chars = 0
            weighted_size = 0.0
            bold_chars = 0
            italic_chars = 0
            for sp in ln.get("spans") or []:
                sp_text = str(sp.get("text") or "")
                if not sp_text:
                    continue
                flags = int(sp.get("flags") or 0)
                font_name = str(sp.get("font") or "").lower()
                is_bold = bool(
                    (flags & 16)
                    or "bold" in font_name
                    or "black" in font_name
                    or "heavy" in font_name
                    or "semibold" in font_name
                )
                is_italic = bool((flags & 2) or "italic" in font_name or "oblique" in font_name)
                sp_size = max(6.0, min(48.0, float(sp.get("size") or 10.5)))
                raw_color = int(sp.get("color") or 0) & 0xFFFFFF
                sp_color = f"{raw_color:06X}"
                if sp_color == "FFFFFF":
                    sp_color = "0F172A"
                n_ch = len(sp_text.strip())
                total_chars += n_ch
                weighted_size += sp_size * n_ch
                if is_bold:
                    bold_chars += n_ch
                if is_italic:
                    italic_chars += n_ch
                spans_out.append({
                    "text": sp_text,
                    "size": round(sp_size, 2),
                    "bold": is_bold,
                    "italic": is_italic,
                    "color": sp_color,
                })
            line_text = "".join(sp["text"] for sp in spans_out).strip()
            if not line_text:
                continue
            bbox = ln.get("bbox") or [0.0, 0.0, 0.0, 0.0]
            if len(bbox) < 4:
                continue
            avg_size = round(weighted_size / total_chars, 2) if total_chars > 0 else 10.5
            lines.append({
                "text": line_text,
                "box": [round(float(v), 2) for v in bbox[:4]],
                "block_id": int(block.get("number", blk_idx)),
                "spans": spans_out,
                "font_size": avg_size,
                "bold": (bold_chars / total_chars) >= 0.6 if total_chars > 0 else False,
                "italic": (italic_chars / total_chars) >= 0.6 if total_chars > 0 else False,
            })

    tables: list[dict[str, Any]] = []
    try:
        finder = page.find_tables()
        for tbl in getattr(finder, "tables", None) or []:
            raw_rows = tbl.extract() or []
            clean_rows = [
                [re.sub(r"\s+", " ", str(cell or "")).strip() for cell in row]
                for row in raw_rows
            ]
            clean_rows = [r for r in clean_rows if any(c for c in r)]
            col_count = max((len(r) for r in clean_rows), default=0)
            if col_count < 2 or not clean_rows:
                continue
            padded_rows = [r + [""] * (col_count - len(r)) for r in clean_rows]
            non_empty = sum(1 for r in padded_rows for c in r if c)
            if non_empty < 2:
                continue
            if len(padded_rows) < 2 and non_empty < 2:
                continue
            tb = [round(float(v), 2) for v in tbl.bbox[:4]]
            if tb[2] <= tb[0] or tb[3] <= tb[1]:
                continue
            col_spans = [0.0] * col_count
            for row_obj in getattr(tbl, "rows", None) or []:
                for ci, cbox in enumerate(getattr(row_obj, "cells", None) or []):
                    if ci < col_count and cbox is not None and len(cbox) >= 4:
                        col_spans[ci] = max(col_spans[ci], max(1.0, float(cbox[2]) - float(cbox[0])))
            if all(w > 0 for w in col_spans):
                tot = sum(col_spans)
                col_ratios = [round(w / tot, 4) for w in col_spans]
            else:
                lens = [
                    max([len(r[ci]) for r in padded_rows] + [4])
                    for ci in range(col_count)
                ]
                tot_l = sum(lens) or 1
                col_ratios = [round(l / tot_l, 4) for l in lens]
            tables.append({
                "bbox": tb,
                "rows": padded_rows,
                "col_widths": col_ratios,
            })
    except Exception:
        tables = []

    return {"size": size, "lines": lines, "tables": tables}


def run_hybrid_ocr(
    source: Path | str | bytes | bytearray,
    *,
    filename: str = "",
    mode: str = pii_ocr.DEFAULT_MODE,
    preset: str = pii_ocr.DEFAULT_PRESET,
    ai_fallback: bool = True,
    low_conf_threshold: float = DEFAULT_LOW_CONFIDENCE_THRESHOLD,
    cache: Sha256DiskCache | None = None,
) -> dict[str, Any]:
    """Esegue la pipeline OCR ibrida a cascata (ONNX + cache SHA-256 -> fallback AI)."""
    unwrapped = _load_pdf_bytes(source, filename=filename)
    doc_sha = unwrapped.sha256_payload
    disk_cache = cache or get_default_cache()
    norm_mode = pii_ocr.normalize_mode(mode)
    norm_preset = pii_ocr.normalize_preset(preset)

    with fitz.open(stream=unwrapped.payload, filetype="pdf") as doc:
        if doc.needs_pass:
            raise ValueError("PDF protetto da password")
        if doc.page_count == 0:
            raise ValueError("Il PDF non contiene pagine")

        sigs = doc.get_sigflags() if hasattr(doc, "get_sigflags") else -1
        has_signatures = bool(unwrapped.has_signatures or sigs > 0)
        ocr_indices = set(pii_ocr.pages_to_ocr(doc, norm_mode))

        page_results: list[dict[str, Any]] = []
        raw_pages: list[dict[str, Any]] = []
        ocr_pages_1b: list[int] = []
        ai_fallback_pages_1b: list[int] = []
        ai_triggered_pages_1b: list[int] = []
        cache_hits = 0

        for idx in range(doc.page_count):
            page = doc[idx]
            page_num = idx + 1

            if idx not in ocr_indices:
                native_text = (page.get_text("text") or "").strip()
                native_layout = _extract_native_page_layout(page)
                native_res = OcrPageResult(
                    page=page_num,
                    text=native_text,
                    avg_confidence=1.0,
                    ai_fallback_used=False,
                    needs_ai_fallback=False,
                    engine="native",
                    dpi=0,
                    angle=0.0,
                    line_count=len([ln for ln in native_text.splitlines() if ln.strip()]),
                    source_sha256=doc_sha,
                )
                page_dict = native_res.to_dict()
                page_dict["triggers"] = []
                page_results.append(page_dict)
                raw_pages.append({
                    "page": idx,
                    "native": True,
                    "text": native_text,
                    "lines": native_layout["lines"],
                    "tables": native_layout["tables"],
                    "size": native_layout["size"],
                    "ai_fallback_used": False,
                })
                continue

            ocr_pages_1b.append(page_num)
            raw_ocr = disk_cache.get_cached_ocr(unwrapped.payload, norm_preset, page=idx)
            if raw_ocr is not None:
                cache_hits += 1
            else:
                if not pii_ocr.available_presets():
                    raise RuntimeError(
                        "Modelli OCR ONNX locali non installati. Scarica i modelli OCR prima di avviare l'elaborazione."
                    )
                raw_ocr = pii_ocr.ocr_page(page, norm_preset, idx)
                disk_cache.set_cached_ocr(unwrapped.payload, norm_preset, raw_ocr, page=idx)

            needs_ai, reasons, context_hint = evaluate_ai_fallback_triggers(
                raw_ocr,
                low_conf_threshold=low_conf_threshold,
            )
            page_res = OcrPageResult.from_pii_ocr_dict(
                raw_ocr,
                page_base=1,
                low_conf_threshold=low_conf_threshold,
                source_sha256=doc_sha,
            )
            page_res.needs_ai_fallback = bool(needs_ai)
            if reasons:
                ai_triggered_pages_1b.append(page_num)

            if ai_fallback and needs_ai and page_res.text.strip():
                page_res = refine_ocr_content(
                    page_res,
                    context_hint=context_hint,
                    use_cache=True,
                    silent_fallback=True,
                    cache=disk_cache,
                )
                if page_res.ai_fallback_used:
                    ai_fallback_pages_1b.append(page_num)

            page_dict = page_res.to_dict()
            page_dict["triggers"] = reasons
            page_results.append(page_dict)
            raw_pages.append({
                "page": idx,
                "native": False,
                "text": page_res.text,
                "lines": list(raw_ocr.get("lines") or []),
                "tables": list(raw_ocr.get("tables") or []),
                "ai_fallback_used": page_res.ai_fallback_used,
                "size": raw_ocr.get("size") or [round(float(page.rect.width), 2), round(float(page.rect.height), 2)],
            })

    avg_conf = (
        round(sum(p["avgConfidence"] for p in page_results) / len(page_results), 4)
        if page_results
        else 0.0
    )
    full_text = "\n\n---\n\n".join(
        p["text"].strip() for p in page_results if str(p.get("text") or "").strip()
    )

    return {
        "filename": unwrapped.filename,
        "originalFilename": unwrapped.original_filename,
        "extractedFromP7m": unwrapped.extracted_from_p7m,
        "hasSignatures": has_signatures,
        "sha256": doc_sha,
        "pages": len(page_results),
        "mode": norm_mode,
        "preset": norm_preset,
        "ocrPages": ocr_pages_1b,
        "aiFallbackPages": ai_fallback_pages_1b,
        "aiFallbackTriggeredPages": ai_triggered_pages_1b,
        "cacheHits": cache_hits,
        "avgConfidence": avg_conf,
        "pageResults": page_results,
        "fullText": full_text,
        "_pdfBytes": unwrapped.payload,
        "_rawPages": raw_pages,
    }


def build_searchable_pdf_bytes(pdf_bytes: bytes, raw_pages: Sequence[Mapping[str, Any]]) -> bytes:
    """Genera un PDF con text-layer invisibile (`render_mode=3`) sopra le pagine OCR."""
    font = fitz.Font("helv")
    by_page = {int(entry.get("page", -1)): entry for entry in raw_pages}

    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        for page_idx in range(doc.page_count):
            entry = by_page.get(page_idx)
            if not entry or entry.get("native"):
                continue
            page = doc[page_idx]
            lines = [ln for ln in (entry.get("lines") or []) if isinstance(ln, Mapping)]
            refined_text = str(entry.get("text") or "").strip()
            ai_used = bool(entry.get("ai_fallback_used"))

            line_texts: list[str] = []
            if ai_used and refined_text and lines:
                non_empty_refined = [r.strip() for r in refined_text.splitlines() if r.strip()]
                if len(non_empty_refined) == len(lines):
                    line_texts = non_empty_refined

            tw = fitz.TextWriter(page.rect)
            wrote_any = False

            for li, ln in enumerate(lines):
                text = (line_texts[li] if line_texts else str(ln.get("text") or "")).strip()
                box = ln.get("box") or []
                if not text or len(box) != 4:
                    continue
                x0, y0, x1, y1 = (float(v) for v in box)
                box_w = max(4.0, x1 - x0)
                box_h = max(4.0, y1 - y0)
                fs = max(4.0, min(72.0, box_h * 0.85))
                measured = font.text_length(text, fontsize=fs)
                if measured > 0:
                    fs = max(3.5, min(fs, fs * (box_w / measured)))
                baseline_y = min(page.rect.height - 1.0, max(fs, y1 - max(1.0, box_h * 0.15)))
                x_pos = max(0.0, min(page.rect.width - 2.0, x0))
                try:
                    tw.append(fitz.Point(x_pos, baseline_y), text, font=font, fontsize=fs)
                    wrote_any = True
                except Exception:
                    continue

            if not wrote_any and refined_text:
                y_cursor = 36.0
                for para_line in refined_text.splitlines():
                    clean_line = para_line.strip()
                    if not clean_line:
                        y_cursor += 8.0
                        continue
                    if y_cursor > page.rect.height - 24.0:
                        break
                    try:
                        tw.append(fitz.Point(24.0, y_cursor), clean_line, font=font, fontsize=9.0)
                        wrote_any = True
                    except Exception:
                        pass
                    y_cursor += 11.0

            if wrote_any:
                tw.write_text(page, render_mode=3)

        return doc.tobytes(garbage=4, deflate=True, clean=True)


def _docx_run(
    text: str,
    *,
    font_name: str = "Calibri",
    bold: bool = False,
    italic: bool = False,
    color: str = "0F172A",
    size_pt: float = 10.5,
) -> str:
    sz = max(12, min(96, int(round(size_pt * 2))))
    safe_font = xml_escape(font_name or "Calibri")
    rpr = [
        f'<w:rFonts w:ascii="{safe_font}" w:hAnsi="{safe_font}" w:cs="{safe_font}"/>',
    ]
    if bold:
        rpr.append("<w:b/>")
    if italic:
        rpr.append("<w:i/>")
    rpr.append(f'<w:color w:val="{color.lstrip("#")}"/>')
    rpr.append(f'<w:sz w:val="{sz}"/><w:szCs w:val="{sz}"/>')
    safe = xml_escape(_clean_xml_text(text))
    return f'<w:r><w:rPr>{"".join(rpr)}</w:rPr><w:t xml:space="preserve">{safe}</w:t></w:r>'


def _docx_tab_run() -> str:
    return "<w:r><w:tab/></w:r>"


def _docx_inline_runs(
    text: str,
    *,
    base_bold: bool = False,
    base_italic: bool = False,
    color: str = "0F172A",
    size_pt: float = 10.5,
) -> list[str]:
    runs: list[str] = []
    pos = 0
    for m in _INLINE_MD_RE.finditer(text):
        if m.start() > pos:
            runs.append(
                _docx_run(text[pos : m.start()], bold=base_bold, italic=base_italic, color=color, size_pt=size_pt)
            )
        token = m.group(0)
        if token.startswith("**") and token.endswith("**"):
            runs.append(_docx_run(token[2:-2], bold=True, italic=base_italic, color=color, size_pt=size_pt))
        elif token.startswith("*") and token.endswith("*"):
            runs.append(_docx_run(token[1:-1], bold=base_bold, italic=True, color=color, size_pt=size_pt))
        pos = m.end()
    if pos < len(text):
        runs.append(_docx_run(text[pos:], bold=base_bold, italic=base_italic, color=color, size_pt=size_pt))
    return runs or [_docx_run("", bold=base_bold, italic=base_italic, color=color, size_pt=size_pt)]


def _docx_para(
    runs: list[str],
    *,
    style: str | None = None,
    align: str | None = None,
    space_before: int = 0,
    space_after: int = 80,
    line_spacing: int = 264,
    indent_left: int = 0,
    indent_right: int = 0,
    first_line: int = 0,
    hanging: int = 0,
    tabs: Sequence[tuple[int, str]] | None = None,
    keep_next: bool = False,
    page_break_before: bool = False,
    border_bottom: bool = False,
    border_left: bool = False,
    shading: str | None = None,
) -> str:
    ppr: list[str] = []
    if style:
        ppr.append(f'<w:pStyle w:val="{style}"/>')
    if keep_next:
        ppr.append("<w:keepNext/>")
    if page_break_before:
        ppr.append("<w:pageBreakBefore/>")
    if border_bottom or border_left:
        bdr_parts = []
        if border_left:
            bdr_parts.append('<w:left w:val="single" w:sz="18" w:space="8" w:color="94A3B8"/>')
        if border_bottom:
            bdr_parts.append('<w:bottom w:val="single" w:sz="6" w:space="4" w:color="CBD5E1"/>')
        ppr.append(f'<w:pBdr>{"".join(bdr_parts)}</w:pBdr>')
    if shading:
        ppr.append(f'<w:shd w:val="clear" w:color="auto" w:fill="{shading.lstrip("#")}"/>')
    if tabs:
        tab_xml = "".join(
            f'<w:tab w:val="{t_align}" w:pos="{max(0, int(pos))}"/>'
            for pos, t_align in tabs
        )
        ppr.append(f"<w:tabs>{tab_xml}</w:tabs>")
    ppr.append(
        f'<w:spacing w:before="{max(0, int(space_before))}" w:after="{max(0, int(space_after))}" '
        f'w:line="{max(220, int(line_spacing))}" w:lineRule="auto"/>'
    )
    ind_attrs: list[str] = []
    if indent_left > 0:
        ind_attrs.append(f'w:left="{int(indent_left)}"')
    if indent_right > 0:
        ind_attrs.append(f'w:right="{int(indent_right)}"')
    if hanging > 0:
        ind_attrs.append(f'w:hanging="{int(hanging)}"')
    elif first_line > 0:
        ind_attrs.append(f'w:firstLine="{int(first_line)}"')
    if ind_attrs:
        ppr.append(f'<w:ind {" ".join(ind_attrs)}/>')
    if align in ("left", "center", "right", "both"):
        ppr.append(f'<w:jc w:val="{align}"/>')
    return f'<w:p><w:pPr>{"".join(ppr)}</w:pPr>{"".join(runs)}</w:p>'


def _docx_cell(
    paragraphs: list[str],
    width_twips: int,
    *,
    fill: str | None = None,
    v_align: str = "top",
    colspan: int = 1,
    v_merge: str | None = None,
    borderless: bool = False,
) -> str:
    tcpr = [f'<w:tcW w:w="{max(120, int(width_twips))}" w:type="dxa"/>']
    if colspan > 1:
        tcpr.append(f'<w:gridSpan w:val="{int(colspan)}"/>')
    if v_merge == "restart":
        tcpr.append('<w:vMerge w:val="restart"/>')
    elif v_merge == "continue":
        tcpr.append("<w:vMerge/>")
    if fill:
        tcpr.append(f'<w:shd w:val="clear" w:color="auto" w:fill="{fill.lstrip("#")}"/>')
    if borderless:
        tcpr.append(
            '<w:tcMar><w:top w:w="20" w:type="dxa"/><w:bottom w:w="20" w:type="dxa"/>'
            '<w:left w:w="40" w:type="dxa"/><w:right w:w="40" w:type="dxa"/></w:tcMar>'
        )
    else:
        tcpr.append(
            '<w:tcMar><w:top w:w="80" w:type="dxa"/><w:bottom w:w="80" w:type="dxa"/>'
            '<w:left w:w="100" w:type="dxa"/><w:right w:w="100" w:type="dxa"/></w:tcMar>'
        )
    tcpr.append(f'<w:vAlign w:val="{v_align}"/>')
    body = "".join(paragraphs) if paragraphs else _docx_para([], space_after=0)
    return f'<w:tc><w:tcPr>{"".join(tcpr)}</w:tcPr>{body}</w:tc>'


def _parse_pipe_row(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|") and not stripped.endswith("\\|"):
        stripped = stripped[:-1]
    cells = re.split(r"(?<!\\)\|", stripped)
    return [c.replace("\\|", "|").strip() for c in cells]


def _parse_markdown_table_block(
    lines: Sequence[str],
    start_idx: int,
) -> tuple[list[list[str]], list[str | None], int]:
    """Analizza una tabella pipe Markdown con eventuale riga separatore e allineamenti."""
    rows: list[list[str]] = []
    aligns: list[str | None] = []
    i = start_idx
    while i < len(lines) and "|" in lines[i].strip():
        cand = lines[i].strip()
        if _TABLE_SEP_RE.fullmatch(cand):
            if not aligns:
                sep_cells = _parse_pipe_row(cand)
                for sc in sep_cells:
                    sc_s = sc.strip()
                    if sc_s.startswith(":") and sc_s.endswith(":"):
                        aligns.append("center")
                    elif sc_s.endswith(":"):
                        aligns.append("right")
                    elif sc_s.startswith(":"):
                        aligns.append("left")
                    else:
                        aligns.append(None)
            i += 1
            continue
        rows.append(_parse_pipe_row(cand))
        i += 1
    return rows, aligns, i


class _HtmlTableParser(HTMLParser):
    """Parser tollerante di tabelle HTML (`colspan`, `rowspan`, `th`/`td`, `align`)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.raw_rows: list[list[dict[str, Any]]] = []
        self._in_tr = False
        self._in_cell = False
        self._cell_chunks: list[str] = []
        self._cell_meta: dict[str, Any] = {}
        self._current_row: list[dict[str, Any]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t == "tr":
            self._in_tr = True
            self._current_row = []
        elif t in ("td", "th") and self._in_tr:
            self._in_cell = True
            self._cell_chunks = []
            attr_map = {k.lower(): (v or "") for k, v in attrs}
            try:
                colspan = max(1, int(attr_map.get("colspan") or 1))
            except ValueError:
                colspan = 1
            try:
                rowspan = max(1, int(attr_map.get("rowspan") or 1))
            except ValueError:
                rowspan = 1
            align = attr_map.get("align", "").strip().lower()
            if not align and "style" in attr_map:
                m = re.search(r"text-align\s*:\s*(left|center|right|justify)", attr_map["style"], re.I)
                if m:
                    align = m.group(1).lower()
            if align == "justify":
                align = "both"
            if align not in ("left", "center", "right", "both"):
                align = ""
            self._cell_meta = {
                "colspan": colspan,
                "rowspan": rowspan,
                "header": t == "th",
                "align": align or None,
            }
        elif t == "br" and self._in_cell:
            self._cell_chunks.append("\n")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("td", "th") and self._in_cell:
            raw_text = "".join(self._cell_chunks)
            clean_text = "\n".join(
                re.sub(r"[ \t]+", " ", ln).strip()
                for ln in raw_text.splitlines()
                if ln.strip()
            )
            self._current_row.append({
                "text": clean_text,
                **self._cell_meta,
            })
            self._in_cell = False
            self._cell_chunks = []
        elif t == "tr" and self._in_tr:
            if self._current_row:
                self.raw_rows.append(self._current_row)
            self._in_tr = False
            self._current_row = []

    def handle_data(self, data: str) -> None:
        if self._in_cell:
            self._cell_chunks.append(data)

    def normalized_grid(self) -> tuple[list[list[dict[str, Any]]], int]:
        """Espande `colspan`/`rowspan` in una griglia rettangolare pronta per OOXML."""
        if not self.raw_rows:
            return [], 0
        grid: list[dict[int, dict[str, Any]]] = []
        occupied: dict[tuple[int, int], dict[str, Any]] = {}
        max_cols = 0

        for r_idx, raw_row in enumerate(self.raw_rows):
            while len(grid) <= r_idx:
                grid.append({})
            c_idx = 0
            for cell in raw_row:
                while (r_idx, c_idx) in occupied:
                    c_idx += 1
                cs = max(1, int(cell["colspan"]))
                rs = max(1, int(cell["rowspan"]))
                grid[r_idx][c_idx] = {
                    "text": cell["text"],
                    "colspan": cs,
                    "header": bool(cell["header"]),
                    "align": cell["align"],
                    "v_merge": "restart" if rs > 1 else None,
                }
                for dr in range(rs):
                    for dc in range(cs):
                        if dr == 0 and dc == 0:
                            continue
                        occupied[(r_idx + dr, c_idx + dc)] = {
                            "text": "",
                            "colspan": cs if dc == 0 else 0,
                            "header": bool(cell["header"]),
                            "align": cell["align"],
                            "v_merge": "continue" if (dr > 0 and dc == 0) else None,
                            "skip": dc > 0,
                        }
                c_idx += cs
                max_cols = max(max_cols, c_idx)

        max_rows = max([len(grid)] + [r + 1 for (r, _) in occupied.keys()])
        out_rows: list[list[dict[str, Any]]] = []
        for r_idx in range(max_rows):
            row_map = grid[r_idx] if r_idx < len(grid) else {}
            row_cells: list[dict[str, Any]] = []
            c_idx = 0
            while c_idx < max_cols:
                if c_idx in row_map:
                    cell = row_map[c_idx]
                    row_cells.append(cell)
                    c_idx += max(1, int(cell["colspan"]))
                elif (r_idx, c_idx) in occupied:
                    occ = occupied[(r_idx, c_idx)]
                    if not occ.get("skip"):
                        row_cells.append(occ)
                        c_idx += max(1, int(occ["colspan"]))
                    else:
                        c_idx += 1
                else:
                    row_cells.append({
                        "text": "",
                        "colspan": 1,
                        "header": False,
                        "align": None,
                        "v_merge": None,
                    })
                    c_idx += 1
            if row_cells:
                out_rows.append(row_cells)
        return out_rows, max_cols

    def to_plain_rows(self) -> list[list[str]]:
        grid, max_cols = self.normalized_grid()
        if not grid or max_cols <= 0:
            return []
        plain: list[list[str]] = []
        for row in grid:
            vals: list[str] = []
            for cell in row:
                cs = max(1, int(cell.get("colspan") or 1))
                vals.append(str(cell.get("text") or "").replace("\n", " ").strip())
                vals.extend([""] * (cs - 1))
            plain.append(vals[:max_cols] + [""] * max(0, max_cols - len(vals)))
        return plain


def _parse_html_table_plain(table_html: str) -> list[list[str]]:
    parser = _HtmlTableParser()
    parser.feed(table_html)
    parser.close()
    return parser.to_plain_rows()


def _compute_col_widths_twips(
    rows_data: Sequence[Sequence[str]],
    usable_twips: int,
    col_ratios: Sequence[float] | None = None,
) -> list[int]:
    col_count = max((len(r) for r in rows_data), default=1)
    if col_count <= 0:
        return [usable_twips]
    if col_ratios and len(col_ratios) == col_count and sum(max(0.0, float(x)) for x in col_ratios) > 0:
        weights = [max(0.05, float(x)) for x in col_ratios]
    else:
        weights = []
        for ci in range(col_count):
            lens = sorted(len(str(r[ci])) for r in rows_data if ci < len(r))
            p85 = lens[int(0.85 * (len(lens) - 1))] if lens else 4
            weights.append(float(max(4, min(60, p85))))

    total_w = sum(weights) or float(col_count)
    min_col = min(720, max(240, usable_twips // max(1, col_count)))
    widths = [max(min_col, int(round(usable_twips * (w / total_w)))) for w in weights]

    diff = usable_twips - sum(widths)
    if diff != 0:
        # Assorbi lo scarto sulla colonna più larga mantenendo il minimo
        idx_order = sorted(range(col_count), key=lambda k: widths[k], reverse=(diff < 0))
        for idx in idx_order:
            cand = widths[idx] + diff
            if cand >= min_col:
                widths[idx] = cand
                diff = 0
                break
        if diff != 0:
            widths[-1] = max(240, widths[-1] + diff)
    return widths


def _is_numeric_cell(value: str) -> bool:
    s = str(value or "").strip()
    return bool(s and _NUMERIC_CELL_RE.fullmatch(s))


def _docx_table_borders_xml(borderless: bool) -> str:
    if borderless:
        return (
            '<w:tblBorders><w:top w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
            '<w:left w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
            '<w:bottom w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
            '<w:right w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
            '<w:insideH w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
            '<w:insideV w:val="none" w:sz="0" w:space="0" w:color="auto"/></w:tblBorders>'
        )
    return (
        '<w:tblBorders><w:top w:val="single" w:sz="6" w:space="0" w:color="CBD5E1"/>'
        '<w:left w:val="single" w:sz="6" w:space="0" w:color="CBD5E1"/>'
        '<w:bottom w:val="single" w:sz="6" w:space="0" w:color="CBD5E1"/>'
        '<w:right w:val="single" w:sz="6" w:space="0" w:color="CBD5E1"/>'
        '<w:insideH w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
        '<w:insideV w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/></w:tblBorders>'
    )


def _docx_table(
    rows_data: Sequence[Sequence[str]],
    *,
    usable_width: int = 9638,
    col_ratios: Sequence[float] | None = None,
    col_aligns: Sequence[str | None] | None = None,
    indent_left: int = 0,
    borderless: bool = False,
    has_header: bool = True,
    page_break_before: bool = False,
) -> str:
    eff_width = max(2400, int(usable_width) - max(0, int(indent_left)))
    col_count = max((len(r) for r in rows_data), default=1)
    widths = _compute_col_widths_twips(rows_data, eff_width, col_ratios=col_ratios)

    xml_rows: list[str] = []
    for r_idx, row in enumerate(rows_data):
        padded = list(row) + [""] * (col_count - len(row))
        is_header = has_header and not borderless and r_idx == 0
        fill = "1E3A8A" if is_header else ("F8FAFC" if (not borderless and r_idx % 2 == 1) else None)
        color = "FFFFFF" if is_header else "0F172A"
        cells: list[str] = []
        for c_idx, val in enumerate(padded[:col_count]):
            c_align = col_aligns[c_idx] if (col_aligns and c_idx < len(col_aligns)) else None
            if not c_align and not is_header and not borderless and _is_numeric_cell(val):
                c_align = "right"
            font_pt = 10.0 if borderless else 9.5
            para = _docx_para(
                _docx_inline_runs(val, base_bold=is_header, color=color, size_pt=font_pt),
                align=c_align,
                space_after=0,
                line_spacing=240,
            )
            cells.append(_docx_cell([para], widths[c_idx], fill=fill, borderless=borderless))
        trpr = "<w:trPr><w:tblHeader/><w:cantSplit/></w:trPr>" if is_header else "<w:trPr><w:cantSplit/></w:trPr>"
        xml_rows.append(f"<w:tr>{trpr}{''.join(cells)}</w:tr>")

    grid = "".join(f'<w:gridCol w:w="{w}"/>' for w in widths)
    prefix = _docx_para([], space_after=0, page_break_before=True) if page_break_before else ""
    tbl_ind = f'<w:tblInd w:w="{int(indent_left)}" w:type="dxa"/>' if indent_left > 0 else ""
    return (
        prefix
        + "<w:tbl><w:tblPr>"
        + f'<w:tblW w:w="{eff_width}" w:type="dxa"/>'
        + tbl_ind
        + _docx_table_borders_xml(borderless)
        + '<w:tblLayout w:type="fixed"/></w:tblPr>'
        + f"<w:tblGrid>{grid}</w:tblGrid>"
        + "".join(xml_rows)
        + "</w:tbl>"
        + _docx_para([], space_after=60 if borderless else 80)
    )


def _docx_html_table(
    table_html: str,
    *,
    usable_width: int = 9638,
    page_break_before: bool = False,
) -> str:
    parser = _HtmlTableParser()
    parser.feed(table_html)
    parser.close()
    grid_rows, col_count = parser.normalized_grid()
    if not grid_rows or col_count <= 0:
        return ""
    plain_rows = parser.to_plain_rows()
    widths = _compute_col_widths_twips(plain_rows, usable_width)

    xml_rows: list[str] = []
    for r_idx, row in enumerate(grid_rows):
        row_is_header = r_idx == 0 and (any(c.get("header") for c in row) or len(grid_rows) > 1)
        c_cursor = 0
        cells_xml: list[str] = []
        for cell in row:
            cs = max(1, int(cell.get("colspan") or 1))
            cell_w = sum(widths[c_cursor : min(col_count, c_cursor + cs)]) or widths[-1]
            c_cursor += cs
            is_header = row_is_header or bool(cell.get("header"))
            fill = "1E3A8A" if is_header else ("F8FAFC" if r_idx % 2 == 1 else None)
            color = "FFFFFF" if is_header else "0F172A"
            val = str(cell.get("text") or "")
            c_align = cell.get("align")
            if not c_align and not is_header and _is_numeric_cell(val):
                c_align = "right"
            cell_paras = [
                _docx_para(
                    _docx_inline_runs(line, base_bold=is_header, color=color, size_pt=9.5),
                    align=c_align,
                    space_after=0,
                    line_spacing=240,
                )
                for line in (val.splitlines() or [""])
            ]
            cells_xml.append(
                _docx_cell(
                    cell_paras,
                    cell_w,
                    fill=fill,
                    colspan=cs,
                    v_merge=cell.get("v_merge"),
                )
            )
        trpr = "<w:trPr><w:tblHeader/><w:cantSplit/></w:trPr>" if row_is_header else "<w:trPr><w:cantSplit/></w:trPr>"
        xml_rows.append(f"<w:tr>{trpr}{''.join(cells_xml)}</w:tr>")

    grid = "".join(f'<w:gridCol w:w="{w}"/>' for w in widths)
    prefix = _docx_para([], space_after=0, page_break_before=True) if page_break_before else ""
    return (
        prefix
        + "<w:tbl><w:tblPr>"
        + f'<w:tblW w:w="{usable_width}" w:type="dxa"/>'
        + _docx_table_borders_xml(False)
        + '<w:tblLayout w:type="fixed"/></w:tblPr>'
        + f"<w:tblGrid>{grid}</w:tblGrid>"
        + "".join(xml_rows)
        + "</w:tbl>"
        + _docx_para([], space_after=80)
    )


def _markdown_to_docx_blocks(
    text: str,
    *,
    first_on_page: bool = False,
    usable_width: int = 9638,
) -> list[str]:
    lines = str(text or "").splitlines()
    blocks: list[str] = []
    i = 0
    used_break = False

    def next_break() -> bool:
        nonlocal used_break
        if first_on_page and not used_break:
            used_break = True
            return True
        return False

    while i < len(lines):
        raw = lines[i]
        stripped = raw.strip()
        if not stripped:
            i += 1
            continue

        # Ignora commenti HTML isolati (es. <!-- timbro: ... -->)
        if stripped.startswith("<!--") and stripped.endswith("-->"):
            i += 1
            continue

        # Blocco tabella HTML
        if "<table" in stripped.lower():
            html_buf = [raw]
            if "</table>" not in stripped.lower():
                i += 1
                while i < len(lines):
                    html_buf.append(lines[i])
                    if "</table>" in lines[i].lower():
                        break
                    i += 1
            tbl_xml = _docx_html_table(
                "\n".join(html_buf),
                usable_width=usable_width,
                page_break_before=next_break(),
            )
            if tbl_xml:
                blocks.append(tbl_xml)
            i += 1
            continue

        # Blocco tabella Markdown
        if "|" in stripped and i + 1 < len(lines) and (
            _TABLE_SEP_RE.fullmatch(lines[i + 1].strip()) or "|" in lines[i + 1]
        ):
            table_rows, col_aligns, i = _parse_markdown_table_block(lines, i)
            if table_rows:
                blocks.append(
                    _docx_table(
                        table_rows,
                        usable_width=usable_width,
                        col_aligns=col_aligns or None,
                        page_break_before=next_break(),
                    )
                )
            continue

        # Linea orizzontale Markdown
        if re.fullmatch(r"[-*_]{3,}", stripped):
            blocks.append(
                _docx_para(
                    [],
                    space_before=40,
                    space_after=80,
                    border_bottom=True,
                    page_break_before=next_break(),
                )
            )
            i += 1
            continue

        heading_m = _HEADING_RE.match(stripped)
        if heading_m:
            level = len(heading_m.group(1))
            htext = heading_m.group(2)
            size_pt = 16.0 if level == 1 else (13.0 if level == 2 else 11.5)
            color = "1E3A8A" if level == 1 else "0F172A"
            blocks.append(
                _docx_para(
                    _docx_inline_runs(htext, base_bold=True, color=color, size_pt=size_pt),
                    style=f"Heading{level}",
                    space_before=140,
                    space_after=80,
                    keep_next=True,
                    page_break_before=next_break(),
                )
            )
            i += 1
            continue

        if stripped.startswith(">"):
            quote_lines = [stripped.lstrip(">").strip()]
            i += 1
            while i < len(lines) and lines[i].strip().startswith(">"):
                quote_lines.append(lines[i].strip().lstrip(">").strip())
                i += 1
            blocks.append(
                _docx_para(
                    _docx_inline_runs(" ".join(quote_lines), base_italic=True, color="334155", size_pt=10.0),
                    space_before=40,
                    space_after=80,
                    indent_left=360,
                    border_left=True,
                    shading="F8FAFC",
                    page_break_before=next_break(),
                )
            )
            continue

        bullet_m = _BULLET_RE.match(raw)
        if bullet_m:
            blocks.append(
                _docx_para(
                    [_docx_run("• ", bold=True, color="1E3A8A", size_pt=10.5)]
                    + _docx_inline_runs(bullet_m.group(1), size_pt=10.5),
                    space_after=40,
                    indent_left=420,
                    hanging=220,
                    page_break_before=next_break(),
                )
            )
            i += 1
            continue

        num_m = _NUMBERED_RE.match(raw)
        if num_m:
            blocks.append(
                _docx_para(
                    [_docx_run(f"{num_m.group(1)} ", bold=True, color="0F172A", size_pt=10.5)]
                    + _docx_inline_runs(num_m.group(2), size_pt=10.5),
                    space_after=40,
                    indent_left=440,
                    hanging=260,
                    page_break_before=next_break(),
                )
            )
            i += 1
            continue

        para_lines = [stripped]
        i += 1
        while i < len(lines):
            nxt = lines[i].strip()
            if (
                not nxt
                or _HEADING_RE.match(nxt)
                or _BULLET_RE.match(lines[i])
                or _NUMBERED_RE.match(lines[i])
                or "|" in nxt
                or nxt.startswith(">")
                or "<table" in nxt.lower()
                or re.fullmatch(r"[-*_]{3,}", nxt)
            ):
                break
            para_lines.append(nxt)
            i += 1
        joined = " ".join(para_lines)
        blocks.append(
            _docx_para(
                _docx_inline_runs(joined, size_pt=10.5),
                space_after=100,
                page_break_before=next_break(),
            )
        )
    return blocks


def _norm_token_set(text: str) -> set[str]:
    return {tok for tok in re.findall(r"[a-zA-Z0-9À-ÿ€%]+", str(text or "").lower()) if len(tok) >= 2}


def _line_font_pt(ln: Mapping[str, Any]) -> float:
    if ln.get("font_size") is not None:
        return max(6.0, min(48.0, float(ln["font_size"])))
    box = ln.get("box") or [0, 0, 0, 12]
    h = max(4.0, float(box[3]) - float(box[1]))
    return max(7.5, min(28.0, h * 0.78))


def _group_visual_rows(lines: Sequence[Mapping[str, Any]]) -> list[list[Mapping[str, Any]]]:
    """Raggruppa righe con box `[x0, y0, x1, y1]` in righe visive ordinate dall'alto."""
    sorted_lines = sorted(lines, key=lambda l: ((l["box"][1] + l["box"][3]) / 2.0, l["box"][0]))
    rows: list[list[Mapping[str, Any]]] = []
    for ln in sorted_lines:
        x0, y0, x1, y1 = (float(v) for v in ln["box"][:4])
        cy = (y0 + y1) / 2.0
        lh = max(4.0, y1 - y0)
        if rows:
            ref = rows[-1]
            ref_top = min(float(r["box"][1]) for r in ref)
            ref_bot = max(float(r["box"][3]) for r in ref)
            ref_cy = (ref_top + ref_bot) / 2.0
            ref_h = max(4.0, ref_bot - ref_top)
            if (ref_top <= cy <= ref_bot) or abs(cy - ref_cy) <= 0.45 * min(lh, ref_h):
                ref.append(ln)
                continue
        rows.append([ln])
    return [sorted(r, key=lambda l: float(l["box"][0])) for r in rows]


def _row_segments(row: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Suddivide una riga visiva in segmenti separati da spazi orizzontali ampi."""
    row_h = max(6.0, statistics.median(max(4.0, float(l["box"][3]) - float(l["box"][1])) for l in row))
    gap_thresh = max(18.0, 1.75 * row_h)
    segs: list[list[Mapping[str, Any]]] = []
    for ln in row:
        if not segs:
            segs.append([ln])
            continue
        prev_x1 = max(float(p["box"][2]) for p in segs[-1])
        cur_x0 = float(ln["box"][0])
        if cur_x0 - prev_x1 > gap_thresh:
            segs.append([ln])
        else:
            segs[-1].append(ln)

    out: list[dict[str, Any]] = []
    for seg in segs:
        box = [
            min(float(l["box"][0]) for l in seg),
            min(float(l["box"][1]) for l in seg),
            max(float(l["box"][2]) for l in seg),
            max(float(l["box"][3]) for l in seg),
        ]
        text = " ".join(str(l.get("text") or "").strip() for l in seg if str(l.get("text") or "").strip())
        spans: list[dict[str, Any]] = []
        for idx_l, l in enumerate(seg):
            if l.get("spans"):
                if idx_l > 0 and spans:
                    spans.append({**spans[-1], "text": " "})
                spans.extend(l["spans"])
        total_ch = sum(len(str(l.get("text") or "").strip()) for l in seg) or 1
        avg_pt = sum(_line_font_pt(l) * len(str(l.get("text") or "").strip()) for l in seg) / total_ch
        bold_ch = sum(len(str(l.get("text") or "").strip()) for l in seg if l.get("bold"))
        italic_ch = sum(len(str(l.get("text") or "").strip()) for l in seg if l.get("italic"))
        block_ids = {l.get("block_id") for l in seg if l.get("block_id") is not None}
        out.append({
            "box": box,
            "text": text,
            "spans": spans,
            "font_size": round(avg_pt, 2),
            "bold": bold_ch >= 0.6 * total_ch,
            "italic": italic_ch >= 0.6 * total_ch,
            "block_id": next(iter(block_ids)) if len(block_ids) == 1 else None,
            "lines": list(seg),
        })
    return out


def _detect_geometric_tables(
    visual_rows: Sequence[Sequence[Mapping[str, Any]]],
    *,
    usable_pt: float,
) -> list[tuple[float, list[list[str]], list[float], set[int]]]:
    """Rileva tabelle senza bordi dalle righe visive tramite allineamento colonnare."""
    row_segs = [_row_segments(r) for r in visual_rows]
    n = len(visual_rows)
    if n < 3:
        return []

    def is_tabular_row(segs: list[dict[str, Any]]) -> bool:
        if len(segs) < 2 or len(segs) > 8:
            return False
        if any((s["box"][2] - s["box"][0]) > 0.62 * usable_pt for s in segs):
            return False
        return True

    def col_aligned(s1: list[dict[str, Any]], s2: list[dict[str, Any]], row_h: float) -> int:
        matches = 0
        for b in s2:
            bx0, bx1 = b["box"][0], b["box"][2]
            if any(min(a["box"][2], bx1) - max(a["box"][0], bx0) > -max(12.0, row_h) for a in s1):
                matches += 1
        return matches

    runs: list[tuple[int, int]] = []
    start = -1
    for i in range(n):
        segs = row_segs[i]
        row_h = max(6.0, max(float(s["box"][3]) - float(s["box"][1]) for s in segs))
        if is_tabular_row(segs):
            if start < 0:
                start = i
            else:
                prev_segs = row_segs[i - 1]
                prev_y1 = max(float(s["box"][3]) for s in prev_segs)
                cur_y0 = min(float(s["box"][1]) for s in segs)
                if cur_y0 - prev_y1 <= 2.8 * row_h and col_aligned(prev_segs, segs, row_h) >= 2:
                    continue
                if i - start >= 3:
                    runs.append((start, i))
                start = i
        else:
            if start >= 0 and i - start >= 3:
                runs.append((start, i))
            start = -1
    if start >= 0 and n - start >= 3:
        runs.append((start, n))

    tables_out: list[tuple[float, list[list[str]], list[float], set[int]]] = []
    for r_start, r_end in runs:
        run_segs = [s for idx in range(r_start, r_end) for s in row_segs[idx]]
        intervals: list[list[float]] = []
        for s in sorted(run_segs, key=lambda x: x["box"][0]):
            x0, x1 = float(s["box"][0]), float(s["box"][2])
            if intervals and x0 <= intervals[-1][1] + 8.0:
                intervals[-1][1] = max(intervals[-1][1], x1)
            else:
                intervals.append([x0, x1])
        if len(intervals) < 2 or len(intervals) > 8:
            continue
        tbl_rows: list[list[str]] = []
        consumed_ids: set[int] = set()
        for idx in range(r_start, r_end):
            row_vals = [""] * len(intervals)
            for s in row_segs[idx]:
                cx = (s["box"][0] + s["box"][2]) / 2.0
                ci = min(
                    range(len(intervals)),
                    key=lambda k: 0.0 if intervals[k][0] <= cx <= intervals[k][1] else min(
                        abs(cx - intervals[k][0]), abs(cx - intervals[k][1])
                    ),
                )
                row_vals[ci] = (row_vals[ci] + " " + s["text"]).strip() if row_vals[ci] else s["text"]
            tbl_rows.append(row_vals)
            for ln in visual_rows[idx]:
                consumed_ids.add(id(ln))
        col_w = [max(20.0, iv[1] - iv[0]) for iv in intervals]
        tot_w = sum(col_w) or 1.0
        col_ratios = [round(w / tot_w, 4) for w in col_w]
        y0 = min(float(s["box"][1]) for s in row_segs[r_start])
        tables_out.append((y0, tbl_rows, col_ratios, consumed_ids))
    return tables_out


def _extract_heading_hints(page_text: str) -> dict[str, int]:
    hints: dict[str, int] = {}
    for line in str(page_text or "").splitlines():
        m = _HEADING_RE.match(line.strip())
        if m:
            norm = re.sub(r"\s+", " ", m.group(2)).strip().lower()
            if norm:
                hints[norm] = len(m.group(1))
    return hints


def _page_geometry(raw_page: Mapping[str, Any] | None) -> tuple[float, float, float, float, float, float]:
    """Restituisce `(page_w, page_h, m_top, m_right, m_bottom, m_left)` in punti PDF."""
    page_w, page_h = _DEFAULT_PAGE_PT
    m_top = m_right = m_bottom = m_left = _DEFAULT_MARGIN_PT
    if not raw_page:
        return page_w, page_h, m_top, m_right, m_bottom, m_left
    size = raw_page.get("size")
    if isinstance(size, (list, tuple)) and len(size) >= 2:
        w, h = float(size[0] or 0), float(size[1] or 0)
        if w > 100.0 and h > 100.0:
            page_w, page_h = w, h
    lines = [
        ln for ln in (raw_page.get("lines") or [])
        if isinstance(ln, Mapping) and len(ln.get("box") or []) == 4 and str(ln.get("text") or "").strip()
    ]
    if lines:
        min_x0 = min(float(ln["box"][0]) for ln in lines)
        max_x1 = max(float(ln["box"][2]) for ln in lines)
        min_y0 = min(float(ln["box"][1]) for ln in lines)
        max_y1 = max(float(ln["box"][3]) for ln in lines)
        m_left = max(24.0, min(72.0, min_x0 - 4.0))
        m_right = max(24.0, min(72.0, page_w - max_x1 - 4.0))
        m_top = max(24.0, min(72.0, min_y0 - 4.0))
        m_bottom = max(24.0, min(72.0, page_h - max_y1 - 4.0))
    return page_w, page_h, m_top, m_right, m_bottom, m_left


def _sect_pr_xml(
    page_w: float,
    page_h: float,
    m_top: float,
    m_right: float,
    m_bottom: float,
    m_left: float,
) -> str:
    w_tw = max(2000, int(round(page_w * 20)))
    h_tw = max(2000, int(round(page_h * 20)))
    orient = ' w:orient="landscape"' if page_w > page_h else ""
    return (
        f'<w:sectPr><w:pgSz w:w="{w_tw}" w:h="{h_tw}"{orient}/>'
        f'<w:pgMar w:top="{int(round(m_top * 20))}" w:right="{int(round(m_right * 20))}" '
        f'w:bottom="{int(round(m_bottom * 20))}" w:left="{int(round(m_left * 20))}" '
        'w:header="708" w:footer="708" w:gutter="0"/></w:sectPr>'
    )


def _join_segment_lines_text(lines_texts: Sequence[str]) -> str:
    joined = ""
    for txt in lines_texts:
        part = txt.strip()
        if not part:
            continue
        if not joined:
            joined = part
        elif re.search(r"\w-$", joined) and part[:1].islower():
            joined = joined[:-1] + part
        else:
            joined += " " + part
    return joined


def _build_runs_from_segments(
    segs: Sequence[Mapping[str, Any]],
    *,
    force_bold: bool = False,
    force_color: str | None = None,
    force_size_pt: float | None = None,
) -> list[str]:
    has_spans = all(bool(s.get("spans")) for s in segs)
    if has_spans:
        runs: list[str] = []
        prev_tail = ""
        for idx, s in enumerate(segs):
            seg_text = str(s.get("text") or "").strip()
            if idx > 0 and seg_text:
                if re.search(r"\w-$", prev_tail) and seg_text[:1].islower():
                    # Rimuove il trattino di a capo dall'ultimo run non vuoto
                    last_r = runs[-1]
                    runs[-1] = re.sub(r"-</w:t></w:r>$", "</w:t></w:r>", last_r)
                else:
                    runs.append(
                        _docx_run(
                            " ",
                            bold=force_bold,
                            color=force_color or "0F172A",
                            size_pt=force_size_pt or float(s.get("font_size") or 10.5),
                        )
                    )
            for sp in s["spans"]:
                sp_txt = str(sp.get("text") or "")
                if not sp_txt:
                    continue
                runs.append(
                    _docx_run(
                        sp_txt,
                        bold=force_bold or bool(sp.get("bold")),
                        italic=bool(sp.get("italic")),
                        color=force_color or str(sp.get("color") or "0F172A"),
                        size_pt=force_size_pt or float(sp.get("size") or 10.5),
                    )
                )
            prev_tail = seg_text
        return runs or [_docx_run("", bold=force_bold, color=force_color or "0F172A", size_pt=force_size_pt or 10.5)]

    joined = _join_segment_lines_text([str(s.get("text") or "") for s in segs])
    return _docx_inline_runs(
        joined,
        base_bold=force_bold,
        color=force_color or "0F172A",
        size_pt=force_size_pt or 10.5,
    )


def _match_ocr_tables_to_lines(
    raw_tables: Sequence[Any],
    lines: Sequence[Mapping[str, Any]],
) -> tuple[list[tuple[float, dict[str, Any]]], set[int]]:
    """Colloca le tabelle OCR alle relative coordinate `y0` tramite copertura testuale sulle righe."""
    placed: list[tuple[float, dict[str, Any]]] = []
    consumed_ids: set[int] = set()
    sorted_lines = sorted(lines, key=lambda l: (float(l["box"][1]), float(l["box"][0])))

    for tbl_entry in raw_tables:
        if not isinstance(tbl_entry, str) or not tbl_entry.strip():
            continue
        tbl_str = tbl_entry.strip()
        is_html = "<table" in tbl_str.lower()
        if is_html:
            plain_rows = _parse_html_table_plain(tbl_str)
            tbl_tokens = _norm_token_set(" ".join(c for r in plain_rows for c in r))
        else:
            parsed_rows, col_aligns, _ = _parse_markdown_table_block(tbl_str.splitlines(), 0)
            plain_rows = parsed_rows
            tbl_tokens = _norm_token_set(" ".join(c for r in parsed_rows for c in r))
        if len(tbl_tokens) < 2 or not sorted_lines:
            continue

        # Finestra scorrevole sulle righe non ancora consumate per individuare la porzione di pagina
        avail = [ln for ln in sorted_lines if id(ln) not in consumed_ids]
        best_score = 0.0
        best_span: list[Mapping[str, Any]] = []
        for start in range(len(avail)):
            acc_tokens: set[str] = set()
            for end in range(start, min(len(avail), start + max(4, len(plain_rows) * 4 + 4))):
                acc_tokens |= _norm_token_set(avail[end].get("text") or "")
                overlap = len(tbl_tokens & acc_tokens) / len(tbl_tokens)
                if overlap > best_score:
                    best_score = overlap
                    best_span = avail[start : end + 1]
                if overlap >= 0.95:
                    break
        if best_score >= 0.60 and best_span:
            y0 = min(float(l["box"][1]) for l in best_span)
            for l in best_span:
                consumed_ids.add(id(l))
            if is_html:
                placed.append((y0, {"html": tbl_str}))
            else:
                placed.append((y0, {"rows": plain_rows, "col_aligns": col_aligns or None}))
    return placed, consumed_ids


def _layout_page_to_docx_blocks(
    raw_page: Mapping[str, Any],
    page_text: str,
    *,
    page_w: float,
    page_h: float,
    margin_top: float,
    margin_left: float,
    margin_right: float,
    first_on_page: bool = False,
) -> list[str] | None:
    """Ricostruisce blocchi OOXML fedeli al layout geometrico PDF usando bounding-box e tabelle."""
    if raw_page.get("ai_fallback_used"):
        return None
    lines = [
        ln for ln in (raw_page.get("lines") or [])
        if isinstance(ln, Mapping) and len(ln.get("box") or []) == 4 and str(ln.get("text") or "").strip()
    ]
    if not lines:
        return None

    lines_chars = sum(len(re.sub(r"\s+", "", str(ln.get("text") or ""))) for ln in lines)
    text_chars = len(re.sub(r"\s+", "", page_text))
    if text_chars > 0 and lines_chars < 0.60 * text_chars:
        return None

    usable_pt = max(200.0, page_w - margin_left - margin_right)
    usable_twips = max(2400, int(round(usable_pt * 20)))
    content_left = margin_left
    content_right = page_w - margin_right
    content_center = (content_left + content_right) / 2.0

    # Dimensione corpo caratterizzata dalla mediana pesata per numero di caratteri
    weighted_sizes: list[float] = []
    for ln in lines:
        pt = _line_font_pt(ln)
        rep = max(1, min(20, len(str(ln.get("text") or "").strip()) // 4))
        weighted_sizes.extend([pt] * rep)
    body_pt = statistics.median(weighted_sizes) if weighted_sizes else 10.5
    heading_hints = _extract_heading_hints(page_text)

    elements: list[tuple[float, float, str, dict[str, Any]]] = []
    consumed_ids: set[int] = set()

    # 1. Tabelle native PyMuPDF o tabelle OCR
    if raw_page.get("native"):
        for tbl in raw_page.get("tables") or []:
            if not isinstance(tbl, Mapping):
                continue
            tb = tbl.get("bbox") or []
            rows = tbl.get("rows") or []
            if len(tb) != 4 or not rows:
                continue
            tx0, ty0, tx1, ty1 = (float(v) for v in tb)
            for ln in lines:
                bx0, by0, bx1, by1 = (float(v) for v in ln["box"])
                cx, cy = (bx0 + bx1) / 2.0, (by0 + by1) / 2.0
                if (tx0 - 2.0) <= cx <= (tx1 + 2.0) and (ty0 - 2.0) <= cy <= (ty1 + 2.0):
                    consumed_ids.add(id(ln))
            elements.append((
                ty0,
                tx0,
                "table",
                {
                    "rows": rows,
                    "col_ratios": tbl.get("col_widths"),
                    "borderless": False,
                    "has_header": True,
                },
            ))
    else:
        raw_tables = raw_page.get("tables") or []
        if raw_tables:
            matched, tbl_consumed = _match_ocr_tables_to_lines(raw_tables, lines)
            consumed_ids |= tbl_consumed
            for ty0, tdata in matched:
                elements.append((ty0, content_left, "table", {**tdata, "borderless": False, "has_header": True}))

    rem_lines = [ln for ln in lines if id(ln) not in consumed_ids]
    visual_rows = _group_visual_rows(rem_lines)

    # Se non sono state trovate tabelle esplicite, prova il rilevamento geometrico
    if not any(el[2] == "table" for el in elements) and visual_rows:
        geo_tables = _detect_geometric_tables(visual_rows, usable_pt=usable_pt)
        geo_consumed: set[int] = set()
        for ty0, t_rows, col_ratios, t_ids in geo_tables:
            geo_consumed |= t_ids
            elements.append((
                ty0,
                content_left,
                "table",
                {"rows": t_rows, "col_ratios": col_ratios, "borderless": False, "has_header": True},
            ))
        if geo_consumed:
            rem_lines = [ln for ln in rem_lines if id(ln) not in geo_consumed]
            visual_rows = _group_visual_rows(rem_lines)

    # 2. Analisi righe visive: colonne affiancate, tab-stop e paragrafi
    row_segs_list = [_row_segments(r) for r in visual_rows]
    idx = 0

    def _classify_row_align(seg: Mapping[str, Any]) -> str:
        x0, _, x1, _ = seg["box"]
        w = x1 - x0
        left_gap = x0 - content_left
        right_gap = content_right - x1
        center = (x0 + x1) / 2.0
        if w < 0.85 * usable_pt and left_gap > 14.0 and right_gap > 14.0 and abs(center - content_center) <= max(14.0, 0.05 * usable_pt):
            return "center"
        if right_gap <= max(20.0, 0.06 * usable_pt) and left_gap >= max(60.0, 0.22 * usable_pt):
            return "right"
        return "left"

    while idx < len(row_segs_list):
        segs = row_segs_list[idx]
        if len(segs) == 2:
            # Verifica se ci sono >= 2 righe consecutive a 2 colonne affiancate (es. intestazioni/firme PA)
            split_x = (segs[0]["box"][2] + segs[1]["box"][0]) / 2.0
            end_idx = idx + 1
            while end_idx < len(row_segs_list):
                nxt = row_segs_list[end_idx]
                prev_y1 = max(s["box"][3] for s in row_segs_list[end_idx - 1])
                cur_y0 = min(s["box"][1] for s in nxt)
                row_h = max(8.0, max(s["box"][3] - s["box"][1] for s in nxt))
                if len(nxt) == 2 and (cur_y0 - prev_y1) <= 2.5 * row_h and nxt[0]["box"][2] < split_x + 18.0 and nxt[1]["box"][0] > split_x - 18.0:
                    end_idx += 1
                else:
                    break
            if end_idx - idx >= 2:
                two_col_rows = [[row_segs_list[k][0]["text"], row_segs_list[k][1]["text"]] for k in range(idx, end_idx)]
                left_frac = max(0.25, min(0.75, (split_x - content_left) / usable_pt))
                elements.append((
                    min(s["box"][1] for s in segs),
                    segs[0]["box"][0],
                    "table",
                    {
                        "rows": two_col_rows,
                        "col_ratios": [round(left_frac, 4), round(1.0 - left_frac, 4)],
                        "col_aligns": ["left", "right" if all(content_right - row_segs_list[k][1]["box"][2] <= 24.0 for k in range(idx, end_idx)) else "left"],
                        "borderless": True,
                        "has_header": False,
                    },
                ))
                idx = end_idx
                continue

        if len(segs) >= 2:
            # Singola riga con segmenti distanti: paragrafo con tab stop OOXML esatti
            tabs: list[tuple[int, str]] = []
            for s in segs[1:]:
                right_gap = content_right - s["box"][2]
                if s is segs[-1] and right_gap <= max(20.0, 0.06 * usable_pt):
                    tabs.append((max(240, min(usable_twips, int(round((s["box"][2] - content_left) * 20)))), "right"))
                else:
                    tabs.append((max(240, min(usable_twips, int(round((s["box"][0] - content_left) * 20)))), "left"))
            indent_left = max(0, min(int(0.5 * usable_twips), int(round((segs[0]["box"][0] - content_left) * 20))))
            elements.append((
                min(s["box"][1] for s in segs),
                segs[0]["box"][0],
                "tab_row",
                {"segs": segs, "tabs": tabs, "indent_left": indent_left},
            ))
            idx += 1
            continue

        # Riga singola: raggruppa righe consecutive in paragrafo
        cur_para_segs = [segs[0]]
        idx += 1
        while idx < len(row_segs_list):
            nxt_segs = row_segs_list[idx]
            if len(nxt_segs) != 1:
                break
            prev_s = cur_para_segs[-1]
            cur_s = nxt_segs[0]
            prev_x0, prev_y0, prev_x1, prev_y1 = prev_s["box"]
            cur_x0, cur_y0, cur_x1, cur_y1 = cur_s["box"]
            prev_h = max(6.0, prev_y1 - prev_y0)
            v_gap = cur_y0 - prev_y1

            if v_gap > max(0.55 * prev_h, 4.5):
                break
            if prev_s.get("block_id") is not None and cur_s.get("block_id") is not None and prev_s["block_id"] != cur_s["block_id"]:
                break
            prev_align = _classify_row_align(prev_s)
            cur_align = _classify_row_align(cur_s)
            if prev_align != cur_align and not (prev_align == "left" and cur_align == "left"):
                break
            if prev_align != "center" and prev_x1 < content_right - max(40.0, 0.14 * usable_pt):
                break
            if abs(cur_s["font_size"] - prev_s["font_size"]) > max(1.5, 0.15 * prev_s["font_size"]):
                break
            if prev_s["bold"] != cur_s["bold"] and len(prev_s["text"]) <= 90:
                break
            if _BULLET_RE.match(cur_s["text"]) or _NUMBERED_RE.match(cur_s["text"]):
                break
            if cur_x0 - prev_x0 > max(12.0, 0.9 * prev_h):
                break
            cur_para_segs.append(cur_s)
            idx += 1

        elements.append((
            min(s["box"][1] for s in cur_para_segs),
            min(s["box"][0] for s in cur_para_segs),
            "para",
            {"segs": cur_para_segs},
        ))

    elements.sort(key=lambda item: (item[0], item[1]))
    if not elements:
        return None

    blocks: list[str] = []
    used_break = False
    prev_y1 = margin_top

    def next_break() -> bool:
        nonlocal used_break
        if first_on_page and not used_break:
            used_break = True
            return True
        return False

    for el_idx, (el_y0, _el_x0, kind, payload) in enumerate(elements):
        space_before = 0 if el_idx == 0 else int(round(min(100.0, max(0.0, el_y0 - prev_y1)) * 20))

        if kind == "table":
            if "html" in payload:
                tbl_xml = _docx_html_table(
                    payload["html"],
                    usable_width=usable_twips,
                    page_break_before=next_break(),
                )
            else:
                tbl_xml = _docx_table(
                    payload["rows"],
                    usable_width=usable_twips,
                    col_ratios=payload.get("col_ratios"),
                    col_aligns=payload.get("col_aligns"),
                    borderless=bool(payload.get("borderless", False)),
                    has_header=bool(payload.get("has_header", True)),
                    page_break_before=next_break(),
                )
            if tbl_xml:
                blocks.append(tbl_xml)
            prev_y1 = el_y0 + 24.0
            continue

        if kind == "tab_row":
            t_segs = payload["segs"]
            runs: list[str] = []
            for s_idx, seg in enumerate(t_segs):
                if s_idx > 0:
                    runs.append(_docx_tab_run())
                runs.extend(_build_runs_from_segments([seg]))
            blocks.append(
                _docx_para(
                    runs,
                    space_before=space_before,
                    space_after=40,
                    indent_left=payload["indent_left"],
                    tabs=payload["tabs"],
                    page_break_before=next_break(),
                )
            )
            prev_y1 = max(float(s["box"][3]) for s in t_segs)
            continue

        p_segs = payload["segs"]
        para_min_x0 = min(float(s["box"][0]) for s in p_segs)
        para_max_x1 = max(float(s["box"][2]) for s in p_segs)
        para_y1 = max(float(s["box"][3]) for s in p_segs)
        para_w = para_max_x1 - para_min_x0
        left_gap = para_min_x0 - content_left
        right_gap = content_right - para_max_x1
        para_center = (para_min_x0 + para_max_x1) / 2.0

        if (
            para_w < 0.85 * usable_pt
            and left_gap > 14.0
            and right_gap > 14.0
            and abs(para_center - content_center) <= max(14.0, 0.05 * usable_pt)
        ):
            align = "center"
        elif right_gap <= max(20.0, 0.06 * usable_pt) and left_gap >= max(60.0, 0.22 * usable_pt):
            align = "right"
        elif (
            len(p_segs) >= 2
            and all(abs(float(s["box"][0]) - para_min_x0) <= 12.0 for s in p_segs[1:])
            and all((content_right - float(s["box"][2])) <= 14.0 for s in p_segs[:-1])
        ):
            align = "both"
        else:
            align = "left"

        total_ch = sum(len(str(s.get("text") or "").strip()) for s in p_segs) or 1
        para_pt = sum(float(s["font_size"]) * len(str(s.get("text") or "").strip()) for s in p_segs) / total_ch
        para_bold = sum(len(str(s.get("text") or "").strip()) for s in p_segs if s.get("bold")) >= 0.7 * total_ch
        joined_text = _join_segment_lines_text([str(s.get("text") or "") for s in p_segs])
        norm_text = re.sub(r"\s+", " ", joined_text).strip().lower()

        # Gerarchia visiva (titoli vs corpo)
        style: str | None = None
        keep_next = False
        heading_lvl = heading_hints.get(norm_text, 0)
        if heading_lvl == 1 or (heading_lvl == 0 and para_pt >= body_pt * 1.42 and len(joined_text) <= 180):
            style = "Heading1"
            keep_next = True
            heading_lvl = 1
        elif heading_lvl == 2 or (heading_lvl == 0 and para_pt >= body_pt * 1.20 and len(joined_text) <= 200):
            style = "Heading2"
            keep_next = True
            heading_lvl = 2
        elif heading_lvl == 3 or (heading_lvl == 0 and para_bold and para_pt >= body_pt * 1.10 and len(joined_text) <= 180):
            style = "Heading3"
            keep_next = True
            heading_lvl = 3

        indent_left = 0
        first_line = 0
        hanging = 0
        if align in ("left", "both"):
            indent_left = max(0, min(int(0.6 * usable_twips), int(round(left_gap * 20))))
            if len(p_segs) >= 2:
                rest_left = min(float(s["box"][0]) for s in p_segs[1:])
                if float(p_segs[0]["box"][0]) - rest_left >= 10.0:
                    indent_left = max(0, min(int(0.6 * usable_twips), int(round((rest_left - content_left) * 20))))
                    first_line = int(round((float(p_segs[0]["box"][0]) - rest_left) * 20))

        # Interlinea stimata dal passo verticale
        line_spacing = 264
        if len(p_segs) >= 2:
            pitches = [
                ((p_segs[k + 1]["box"][1] + p_segs[k + 1]["box"][3]) - (p_segs[k]["box"][1] + p_segs[k]["box"][3])) / 2.0
                for k in range(len(p_segs) - 1)
            ]
            med_pitch = statistics.median(pitches)
            ratio = max(1.05, min(1.55, med_pitch / max(para_pt, 8.0)))
            line_spacing = int(round(ratio * 240))

        # Gestione punti elenco / numerati
        first_txt = str(p_segs[0].get("text") or "")
        bullet_m = _BULLET_RE.match(first_txt)
        num_m = _NUMBERED_RE.match(first_txt) if not bullet_m else None
        if heading_lvl > 0:
            clean_heading = re.sub(r"^#{1,3}\s+", "", joined_text).strip()
            size_pt = max(para_pt, 16.0 if heading_lvl == 1 else (13.0 if heading_lvl == 2 else 11.5))
            color = "1E3A8A" if heading_lvl == 1 else "0F172A"
            runs = _docx_inline_runs(clean_heading, base_bold=True, color=color, size_pt=size_pt)
        elif bullet_m:
            indent_left = max(indent_left, 360) + 220
            hanging = 220
            rest_text = _join_segment_lines_text([bullet_m.group(1)] + [str(s.get("text") or "") for s in p_segs[1:]])
            runs = [_docx_run("• ", bold=True, color="1E3A8A", size_pt=para_pt)] + _docx_inline_runs(
                rest_text, size_pt=para_pt
            )
        elif num_m:
            indent_left = max(indent_left, 360) + 260
            hanging = 260
            rest_text = _join_segment_lines_text([num_m.group(2)] + [str(s.get("text") or "") for s in p_segs[1:]])
            runs = [_docx_run(f"{num_m.group(1)} ", bold=True, color="0F172A", size_pt=para_pt)] + _docx_inline_runs(
                rest_text, size_pt=para_pt
            )
        else:
            runs = _build_runs_from_segments(p_segs)

        blocks.append(
            _docx_para(
                runs,
                style=style,
                align=align,
                space_before=space_before,
                space_after=60,
                line_spacing=line_spacing,
                indent_left=indent_left,
                first_line=first_line,
                hanging=hanging,
                keep_next=keep_next,
                page_break_before=next_break(),
            )
        )
        prev_y1 = para_y1

    return blocks


def build_ocr_docx_bytes(
    page_results: Sequence[Mapping[str, Any]],
    *,
    title: str = "",
    source_filename: str = "",
    raw_pages: Sequence[Mapping[str, Any]] | None = None,
) -> bytes:
    """Genera un documento `.docx` OOXML fedele al layout del documento originale."""
    _ = title, source_filename  # mantenuti per compatibilità firma chiamanti esistenti
    raw_by_page = {int(rp.get("page", idx)): rp for idx, rp in enumerate(raw_pages or [])}
    body: list[str] = []
    prev_geom: tuple[float, float, float, float, float, float] | None = None

    for idx, page_item in enumerate(page_results):
        page_num = int(page_item.get("page") or (idx + 1))
        page_text = str(page_item.get("text") or "").strip()
        raw_page = raw_by_page.get(page_num - 1) or raw_by_page.get(idx)
        geom = _page_geometry(raw_page)
        page_w, page_h, m_top, m_right, m_bottom, m_left = geom

        need_break = False
        if idx > 0 and prev_geom is not None:
            if (round(prev_geom[0]), round(prev_geom[1])) != (round(page_w), round(page_h)):
                body.append(f"<w:p><w:pPr>{_sect_pr_xml(*prev_geom)}</w:pPr></w:p>")
                need_break = False
            else:
                need_break = True

        usable_twips = max(2400, int(round((page_w - m_left - m_right) * 20)))
        blocks: list[str] | None = None
        if raw_page is not None:
            blocks = _layout_page_to_docx_blocks(
                raw_page,
                page_text,
                page_w=page_w,
                page_h=page_h,
                margin_top=m_top,
                margin_left=m_left,
                margin_right=m_right,
                first_on_page=need_break,
            )

        if blocks is None:
            if not page_text:
                blocks = [
                    _docx_para(
                        [_docx_run(f"[Pagina {page_num}: nessun testo rilevato]", italic=True, size_pt=10.0, color="64748B")],
                        space_after=100,
                        page_break_before=need_break,
                    )
                ]
            else:
                blocks = _markdown_to_docx_blocks(page_text, first_on_page=need_break, usable_width=usable_twips)

        body.extend(blocks)
        prev_geom = geom

    final_geom = prev_geom or _page_geometry(None)
    document_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
        + "".join(body)
        + _sect_pr_xml(*final_geom)
        + "</w:body></w:document>"
    )
    styles_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:style w:type="paragraph" w:default="1" w:styleId="Normal">'
        '<w:name w:val="Normal"/><w:qFormat/>'
        '<w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/><w:sz w:val="21"/><w:szCs w:val="21"/></w:rPr>'
        "</w:style>"
        '<w:style w:type="paragraph" w:styleId="Heading1">'
        '<w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:qFormat/>'
        '<w:rPr><w:b/><w:color w:val="1E3A8A"/><w:sz w:val="32"/><w:szCs w:val="32"/></w:rPr>'
        "</w:style>"
        '<w:style w:type="paragraph" w:styleId="Heading2">'
        '<w:name w:val="heading 2"/><w:basedOn w:val="Normal"/><w:qFormat/>'
        '<w:rPr><w:b/><w:color w:val="0F172A"/><w:sz w:val="26"/><w:szCs w:val="26"/></w:rPr>'
        "</w:style>"
        '<w:style w:type="paragraph" w:styleId="Heading3">'
        '<w:name w:val="heading 3"/><w:basedOn w:val="Normal"/><w:qFormat/>'
        '<w:rPr><w:b/><w:color w:val="0F172A"/><w:sz w:val="23"/><w:szCs w:val="23"/></w:rPr>'
        "</w:style>"
        "</w:styles>"
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
        "</Types>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        "</Relationships>"
    )
    doc_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rIdStyles" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        "</Relationships>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("word/_rels/document.xml.rels", doc_rels)
        zf.writestr("word/styles.xml", styles_xml.encode("utf-8"))
        zf.writestr("word/document.xml", document_xml.encode("utf-8"))
    return buf.getvalue()


def _format_plain_table(rows: Sequence[Sequence[str]]) -> list[str]:
    if not rows:
        return []
    col_count = max((len(r) for r in rows), default=0)
    if col_count <= 0:
        return []
    padded = [list(r) + [""] * (col_count - len(r)) for r in rows]
    widths = [max([len(str(r[ci])) for r in padded] + [1]) for ci in range(col_count)]
    out: list[str] = []
    for row in padded:
        parts = [str(row[ci]).ljust(widths[ci]) if ci < col_count - 1 else str(row[ci]) for ci in range(col_count)]
        line = "  ".join(parts).rstrip()
        if line:
            out.append(line)
    return out


def _clean_plain_text_from_page(page_text: str) -> str:
    """Converte testo/Markdown/HTML OCR di una pagina in testo semplice pulito."""
    src = str(page_text or "").strip()
    if not src:
        return ""
    # Rimuove commenti HTML
    src = re.sub(r"<!--.*?-->", "", src, flags=re.DOTALL)

    # Sostituisce tabelle HTML con colonne allineate a spazi
    def _replace_html_table(match: re.Match[str]) -> str:
        plain_rows = _parse_html_table_plain(match.group(0))
        return "\n".join(_format_plain_table(plain_rows))

    src = _HTML_TABLE_RE.sub(_replace_html_table, src)
    # Rimuove eventuali tag HTML residui
    src = re.sub(r"<br\s*/?>", "\n", src, flags=re.I)
    src = re.sub(r"<[^>]+>", "", src)
    src = html.unescape(src)

    lines = src.splitlines()
    out_lines: list[str] = []
    i = 0
    while i < len(lines):
        stripped = lines[i].strip()
        if not stripped:
            if out_lines and out_lines[-1] != "":
                out_lines.append("")
            i += 1
            continue

        # Tabella pipe Markdown -> colonne allineate senza pipe
        if "|" in stripped and i + 1 < len(lines) and (
            _TABLE_SEP_RE.fullmatch(lines[i + 1].strip()) or "|" in lines[i + 1]
        ):
            table_rows, _aligns, i = _parse_markdown_table_block(lines, i)
            cleaned_rows = [
                [re.sub(r"\*\*(.+?)\*\*|\*(.+?)\*", lambda m: m.group(1) or m.group(2) or "", c) for c in row]
                for row in table_rows
            ]
            out_lines.extend(_format_plain_table(cleaned_rows))
            continue

        # Righe separatore Markdown isolate
        if re.fullmatch(r"[-*_]{3,}", stripped):
            i += 1
            continue

        # Titoli, citazioni, link e enfasi Markdown
        line = re.sub(r"^#{1,6}\s+", "", stripped)
        line = re.sub(r"^>\s*", "", line)
        line = re.sub(r"!\[([^\]]*)\]\([^)]+\)", r"\1", line)
        line = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", line)
        line = re.sub(r"\*\*([^*]+)\*\*", r"\1", line)
        line = re.sub(r"__([^_]+)__", r"\1", line)
        line = re.sub(r"\*([^*\n]+)\*", r"\1", line)
        out_lines.append(line.rstrip())
        i += 1

    text = "\n".join(out_lines).strip()
    return re.sub(r"\n{3,}", "\n\n", text)


def _rows_to_markdown_table(rows: Sequence[Sequence[str]]) -> str:
    if not rows:
        return ""
    col_count = max((len(r) for r in rows), default=0)
    if col_count <= 0:
        return ""
    padded = [
        [str(c).replace("|", "\\|").replace("\n", " ").strip() for c in (list(r) + [""] * (col_count - len(r)))]
        for r in rows
    ]
    md = [
        "| " + " | ".join(padded[0]) + " |",
        "| " + " | ".join(["---"] * col_count) + " |",
    ]
    for row in padded[1:]:
        md.append("| " + " | ".join(row) + " |")
    return "\n".join(md)


def _layout_page_to_markdown(raw_page: Mapping[str, Any], page_text: str) -> str:
    """Genera Markdown strutturato da layout nativo o OCR con coordinate e tabelle."""
    lines = [
        ln for ln in (raw_page.get("lines") or [])
        if isinstance(ln, Mapping) and len(ln.get("box") or []) == 4 and str(ln.get("text") or "").strip()
    ]
    if not lines:
        return str(page_text or "").strip()

    page_w, _page_h, _mt, _mr, _mb, m_left = _page_geometry(raw_page)
    content_right = page_w - m_left
    usable_pt = max(200.0, content_right - m_left)

    weighted_sizes: list[float] = []
    for ln in lines:
        pt = _line_font_pt(ln)
        rep = max(1, min(20, len(str(ln.get("text") or "").strip()) // 4))
        weighted_sizes.extend([pt] * rep)
    body_pt = statistics.median(weighted_sizes) if weighted_sizes else 10.5

    elements: list[tuple[float, str]] = []
    consumed_ids: set[int] = set()

    if raw_page.get("native"):
        for tbl in raw_page.get("tables") or []:
            if not isinstance(tbl, Mapping):
                continue
            tb = tbl.get("bbox") or []
            rows = tbl.get("rows") or []
            if len(tb) != 4 or not rows:
                continue
            tx0, ty0, tx1, ty1 = (float(v) for v in tb)
            for ln in lines:
                bx0, by0, bx1, by1 = (float(v) for v in ln["box"])
                cx, cy = (bx0 + bx1) / 2.0, (by0 + by1) / 2.0
                if (tx0 - 2.0) <= cx <= (tx1 + 2.0) and (ty0 - 2.0) <= cy <= (ty1 + 2.0):
                    consumed_ids.add(id(ln))
            md_tbl = _rows_to_markdown_table(rows)
            if md_tbl:
                elements.append((ty0, md_tbl))

    rem_lines = [ln for ln in lines if id(ln) not in consumed_ids]
    visual_rows = _group_visual_rows(rem_lines)
    if not elements and visual_rows:
        geo_tables = _detect_geometric_tables(visual_rows, usable_pt=usable_pt)
        geo_consumed: set[int] = set()
        for ty0, t_rows, _ratios, t_ids in geo_tables:
            geo_consumed |= t_ids
            md_tbl = _rows_to_markdown_table(t_rows)
            if md_tbl:
                elements.append((ty0, md_tbl))
        if geo_consumed:
            rem_lines = [ln for ln in rem_lines if id(ln) not in geo_consumed]
            visual_rows = _group_visual_rows(rem_lines)

    row_segs_list = [_row_segments(r) for r in visual_rows]
    idx = 0
    while idx < len(row_segs_list):
        segs = row_segs_list[idx]
        if len(segs) >= 2:
            elements.append((min(s["box"][1] for s in segs), "  \n".join(s["text"] for s in segs)))
            idx += 1
            continue
        cur_para = [segs[0]]
        idx += 1
        while idx < len(row_segs_list):
            nxt = row_segs_list[idx]
            if len(nxt) != 1:
                break
            prev_s, cur_s = cur_para[-1], nxt[0]
            prev_h = max(6.0, prev_s["box"][3] - prev_s["box"][1])
            if cur_s["box"][1] - prev_s["box"][3] > max(0.55 * prev_h, 4.5):
                break
            if prev_s.get("block_id") is not None and cur_s.get("block_id") is not None and prev_s["block_id"] != cur_s["block_id"]:
                break
            if prev_s["box"][2] < content_right - max(40.0, 0.14 * usable_pt):
                break
            if abs(cur_s["font_size"] - prev_s["font_size"]) > max(1.5, 0.15 * prev_s["font_size"]):
                break
            if _BULLET_RE.match(cur_s["text"]) or _NUMBERED_RE.match(cur_s["text"]):
                break
            cur_para.append(cur_s)
            idx += 1

        total_ch = sum(len(str(s.get("text") or "").strip()) for s in cur_para) or 1
        para_pt = sum(float(s["font_size"]) * len(str(s.get("text") or "").strip()) for s in cur_para) / total_ch
        para_bold = sum(len(str(s.get("text") or "").strip()) for s in cur_para if s.get("bold")) >= 0.7 * total_ch
        joined = _join_segment_lines_text([str(s.get("text") or "") for s in cur_para])
        y0 = min(float(s["box"][1]) for s in cur_para)

        if para_pt >= body_pt * 1.42 and len(joined) <= 180:
            elements.append((y0, f"# {joined}"))
        elif para_pt >= body_pt * 1.20 and len(joined) <= 200:
            elements.append((y0, f"## {joined}"))
        elif para_bold and para_pt >= body_pt * 1.10 and len(joined) <= 180:
            elements.append((y0, f"### {joined}"))
        elif _BULLET_RE.match(joined):
            elements.append((y0, _BULLET_RE.sub(r"- \1", joined, count=1)))
        else:
            elements.append((y0, joined))

    elements.sort(key=lambda item: item[0])
    return "\n\n".join(txt for _, txt in elements if txt.strip())


def build_ocr_txt_bytes(
    page_results: Sequence[Mapping[str, Any]],
    *,
    raw_pages: Sequence[Mapping[str, Any]] | None = None,
) -> bytes:
    """Esporta il risultato OCR in testo semplice UTF-8 pulito (senza markup Markdown/HTML)."""
    raw_by_page = {int(rp.get("page", idx)): rp for idx, rp in enumerate(raw_pages or [])}
    cleaned_pages: list[str] = []
    for idx, page_item in enumerate(page_results):
        page_num = int(page_item.get("page") or (idx + 1))
        raw_page = raw_by_page.get(page_num - 1) or raw_by_page.get(idx)
        text = str(page_item.get("text") or "").strip()
        if raw_page and raw_page.get("native") and raw_page.get("tables") and "|" not in text and "<table" not in text.lower():
            # Include eventuale formattazione tabellare pulita per PDF nativi con tabelle
            plain = _clean_plain_text_from_page(_layout_page_to_markdown(raw_page, text))
        else:
            plain = _clean_plain_text_from_page(text)
        if plain:
            cleaned_pages.append(plain)
    if not cleaned_pages:
        return b""
    return ("\n\n".join(cleaned_pages).strip() + "\n").encode("utf-8")


def build_ocr_markdown_bytes(
    page_results: Sequence[Mapping[str, Any]],
    *,
    source_filename: str = "",
    raw_pages: Sequence[Mapping[str, Any]] | None = None,
) -> bytes:
    """Esporta il risultato OCR in Markdown strutturato UTF-8 con titoli, elenchi e tabelle."""
    _ = source_filename
    raw_by_page = {int(rp.get("page", idx)): rp for idx, rp in enumerate(raw_pages or [])}
    md_pages: list[str] = []

    for idx, page_item in enumerate(page_results):
        page_num = int(page_item.get("page") or (idx + 1))
        raw_page = raw_by_page.get(page_num - 1) or raw_by_page.get(idx)
        text = str(page_item.get("text") or "").strip()
        has_md_struct = bool(
            re.search(r"^#{1,3}\s+", text, re.MULTILINE)
            or _TABLE_SEP_RE.search(text)
        )
        if raw_page is not None and not raw_page.get("ai_fallback_used") and (raw_page.get("native") or not has_md_struct):
            md_text = _layout_page_to_markdown(raw_page, text)
        else:
            # Normalizza eventuali tabelle HTML semplici in pipe table GFM
            def _html_to_md(match: re.Match[str]) -> str:
                snippet = match.group(0)
                if "colspan" in snippet.lower() or "rowspan" in snippet.lower():
                    return snippet
                plain_rows = _parse_html_table_plain(snippet)
                return _rows_to_markdown_table(plain_rows) or snippet

            md_text = _HTML_TABLE_RE.sub(_html_to_md, text)

        md_text = re.sub(r"\n{3,}", "\n\n", md_text).strip()
        if md_text:
            md_pages.append(md_text)

    if not md_pages:
        return b""
    return ("\n\n---\n\n".join(md_pages).strip() + "\n").encode("utf-8")


def export_ocr_document(
    source: Path | str | bytes | bytearray,
    output_format: str = "pdf",
    *,
    filename: str = "",
    mode: str = pii_ocr.DEFAULT_MODE,
    preset: str = pii_ocr.DEFAULT_PRESET,
    ai_fallback: bool = True,
    low_conf_threshold: float = DEFAULT_LOW_CONFIDENCE_THRESHOLD,
    cache: Sha256DiskCache | None = None,
) -> tuple[bytes, dict[str, Any]]:
    """Esegue la pipeline OCR ibrida ed esporta in `.pdf`, `.docx`, `.txt` o `.md`."""
    fmt = str(output_format or "pdf").strip().lower().lstrip(".")
    if fmt == "markdown":
        fmt = "md"
    if fmt not in ("pdf", "docx", "txt", "md"):
        raise ValueError("Formato export OCR non valido: usa 'pdf', 'docx', 'txt' oppure 'md'.")

    result = run_hybrid_ocr(
        source,
        filename=filename,
        mode=mode,
        preset=preset,
        ai_fallback=ai_fallback,
        low_conf_threshold=low_conf_threshold,
        cache=cache,
    )
    pdf_bytes = result.pop("_pdfBytes")
    raw_pages = result.pop("_rawPages")

    if fmt == "pdf":
        out_bytes = build_searchable_pdf_bytes(pdf_bytes, raw_pages)
    elif fmt == "docx":
        out_bytes = build_ocr_docx_bytes(
            result["pageResults"],
            source_filename=result["filename"],
            raw_pages=raw_pages,
        )
    elif fmt == "txt":
        out_bytes = build_ocr_txt_bytes(
            result["pageResults"],
            raw_pages=raw_pages,
        )
    else:
        out_bytes = build_ocr_markdown_bytes(
            result["pageResults"],
            source_filename=result["filename"],
            raw_pages=raw_pages,
        )
    return out_bytes, result


__all__ = [
    "DEFAULT_LOW_CONFIDENCE_THRESHOLD",
    "build_ocr_docx_bytes",
    "build_ocr_markdown_bytes",
    "build_ocr_txt_bytes",
    "build_searchable_pdf_bytes",
    "evaluate_ai_fallback_triggers",
    "export_ocr_document",
    "run_hybrid_ocr",
]
