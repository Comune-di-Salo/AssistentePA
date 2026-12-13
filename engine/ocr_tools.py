"""Motore OCR trasversale ibrido (Deterministico ONNX -> Fallback AI + cache SHA-256).

Fornisce:
- Sbustamento trasparente `.p7m` / `.pdf.p7m` tramite `core.p7m` (senza alterare gli originali)
- Livello 1 (Deterministico): OCR locale ONNX (`pii_ocr`) con cache SHA-256 su disco
- Livello 2 (Fallback automatico AI): `core.ai_adapter.refine_ocr_content` attivato solo su
  bassa confidenza media, pagine degradate o tabelle complesse da ricostruire
- Esportazione in PDF ricercabile (text-layer invisibile `render_mode=3`) oppure DOCX OOXML formattato
"""
from __future__ import annotations

import io
import re
import zipfile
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
_BULLET_RE = re.compile(r"^\s*[-*•●▪◦]\s+(.+?)\s*$")
_NUMBERED_RE = re.compile(r"^\s*(\d{1,3}[\.\)]|[a-zA-Z]\))\s+(.+?)\s*$")
_TABLE_SEP_RE = re.compile(r"^\s*\|?(?:\s*:?-{2,}:?\s*\|)+\s*:?-{2,}:?\s*\|?\s*$")
_INLINE_MD_RE = re.compile(r"(\*\*[^*]+\*\*|\*[^*\n]+\*)")
_ANOMALOUS_SYMBOL_RE = re.compile(r"[^\w\s.,;:!?\'\"()\[\]/\\\-–—€%°§@#+=*<>«»]", re.UNICODE)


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
                    "lines": [],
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
                "ai_fallback_used": page_res.ai_fallback_used,
                "size": raw_ocr.get("size"),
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
    bold: bool = False,
    italic: bool = False,
    color: str = "0F172A",
    size_pt: float = 10.5,
) -> str:
    sz = int(round(size_pt * 2))
    rpr = [
        '<w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/>',
        f'<w:color w:val="{color.lstrip("#")}"/>',
        f'<w:sz w:val="{sz}"/><w:szCs w:val="{sz}"/>',
    ]
    if bold:
        rpr.append("<w:b/>")
    if italic:
        rpr.append("<w:i/>")
    safe = xml_escape(_clean_xml_text(text))
    return f'<w:r><w:rPr>{"".join(rpr)}</w:rPr><w:t xml:space="preserve">{safe}</w:t></w:r>'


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
    space_before: int = 0,
    space_after: int = 80,
    indent_left: int = 0,
    page_break_before: bool = False,
) -> str:
    ppr = []
    if style:
        ppr.append(f'<w:pStyle w:val="{style}"/>')
    ppr.append(f'<w:spacing w:before="{space_before}" w:after="{space_after}" w:line="264" w:lineRule="auto"/>')
    if indent_left > 0:
        ppr.append(f'<w:ind w:left="{indent_left}"/>')
    if page_break_before:
        ppr.append("<w:pageBreakBefore/>")
    return f'<w:p><w:pPr>{"".join(ppr)}</w:pPr>{"".join(runs)}</w:p>'


def _docx_cell(
    paragraphs: list[str],
    width_twips: int,
    *,
    fill: str | None = None,
    v_align: str = "top",
) -> str:
    tcpr = [f'<w:tcW w:w="{width_twips}" w:type="dxa"/>']
    if fill:
        tcpr.append(f'<w:shd w:val="clear" w:color="auto" w:fill="{fill.lstrip("#")}"/>')
    tcpr.append(f'<w:vAlign w:val="{v_align}"/>')
    tcpr.append(
        '<w:tcMar><w:top w:w="80" w:type="dxa"/><w:bottom w:w="80" w:type="dxa"/>'
        '<w:left w:w="100" w:type="dxa"/><w:right w:w="100" w:type="dxa"/></w:tcMar>'
    )
    body = "".join(paragraphs) if paragraphs else _docx_para([], space_after=0)
    return f'<w:tc><w:tcPr>{"".join(tcpr)}</w:tcPr>{body}</w:tc>'


def _parse_pipe_row(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    return [cell.strip() for cell in stripped.split("|")]


def _docx_table(rows_data: list[list[str]], page_break_before: bool = False) -> str:
    usable_width = 9638  # A4 portrait (11906 - 2 * 1134 dxa)
    col_count = max((len(r) for r in rows_data), default=1)
    col_w = max(900, usable_width // col_count)
    widths = [col_w] * col_count
    widths[-1] += usable_width - sum(widths)

    xml_rows: list[str] = []
    for r_idx, row in enumerate(rows_data):
        padded = row + [""] * (col_count - len(row))
        is_header = r_idx == 0
        fill = "1E3A8A" if is_header else ("F8FAFC" if r_idx % 2 == 1 else None)
        color = "FFFFFF" if is_header else "0F172A"
        cells = [
            _docx_cell(
                [_docx_para(_docx_inline_runs(val, base_bold=is_header, color=color, size_pt=9.5), space_after=0)],
                widths[c_idx],
                fill=fill,
            )
            for c_idx, val in enumerate(padded[:col_count])
        ]
        trpr = "<w:trPr><w:tblHeader/><w:cantSplit/></w:trPr>" if is_header else "<w:trPr><w:cantSplit/></w:trPr>"
        xml_rows.append(f"<w:tr>{trpr}{''.join(cells)}</w:tr>")

    grid = "".join(f'<w:gridCol w:w="{w}"/>' for w in widths)
    prefix = _docx_para([], space_after=0, page_break_before=True) if page_break_before else ""
    return (
        prefix
        + "<w:tbl><w:tblPr>"
        + f'<w:tblW w:w="{usable_width}" w:type="dxa"/>'
        + '<w:tblBorders><w:top w:val="single" w:sz="6" w:space="0" w:color="CBD5E1"/>'
        + '<w:left w:val="single" w:sz="6" w:space="0" w:color="CBD5E1"/>'
        + '<w:bottom w:val="single" w:sz="6" w:space="0" w:color="CBD5E1"/>'
        + '<w:right w:val="single" w:sz="6" w:space="0" w:color="CBD5E1"/>'
        + '<w:insideH w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
        + '<w:insideV w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/></w:tblBorders></w:tblPr>'
        + f"<w:tblGrid>{grid}</w:tblGrid>"
        + "".join(xml_rows)
        + "</w:tbl>"
        + _docx_para([], space_after=80)
    )


def _markdown_to_docx_blocks(text: str, *, first_on_page: bool = False) -> list[str]:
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

        # Blocco tabella Markdown
        if "|" in stripped and i + 1 < len(lines) and (
            _TABLE_SEP_RE.fullmatch(lines[i + 1].strip()) or "|" in lines[i + 1]
        ):
            table_rows: list[list[str]] = []
            while i < len(lines) and "|" in lines[i].strip():
                cand = lines[i].strip()
                if not _TABLE_SEP_RE.fullmatch(cand):
                    table_rows.append(_parse_pipe_row(cand))
                i += 1
            if table_rows:
                blocks.append(_docx_table(table_rows, page_break_before=next_break()))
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
                    page_break_before=next_break(),
                )
            )
            i += 1
            continue

        bullet_m = _BULLET_RE.match(raw)
        if bullet_m:
            blocks.append(
                _docx_para(
                    [_docx_run("• ", bold=True, color="1E3A8A", size_pt=10.5)]
                    + _docx_inline_runs(bullet_m.group(1), size_pt=10.5),
                    space_after=40,
                    indent_left=360,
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
                    indent_left=360,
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


def build_ocr_docx_bytes(
    page_results: Sequence[Mapping[str, Any]],
    *,
    title: str = "",
    source_filename: str = "",
) -> bytes:
    """Genera un documento `.docx` OOXML ben formattato dal risultato OCR multipagina."""
    doc_title = str(title or Path(source_filename or "Documento_OCR").stem).strip() or "Documento OCR"
    body: list[str] = [
        _docx_para(
            [_docx_run(doc_title, bold=True, size_pt=16.0, color="1E3A8A")],
            style="Heading1",
            space_after=60,
        )
    ]
    if source_filename:
        body.append(
            _docx_para(
                [_docx_run(f"Sorgente: {source_filename} · Pagine: {len(page_results)}", italic=True, size_pt=9.5, color="64748B")],
                space_after=160,
            )
        )

    for idx, page_item in enumerate(page_results):
        page_num = int(page_item.get("page") or (idx + 1))
        page_text = str(page_item.get("text") or "").strip()
        need_break = idx > 0
        if not page_text:
            body.append(
                _docx_para(
                    [_docx_run(f"[Pagina {page_num}: nessun testo rilevato]", italic=True, size_pt=10.0, color="64748B")],
                    space_after=100,
                    page_break_before=need_break,
                )
            )
            continue
        blocks = _markdown_to_docx_blocks(page_text, first_on_page=need_break)
        body.extend(blocks)

    document_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
        + "".join(body)
        + '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
        + '<w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134" w:header="708" w:footer="708" w:gutter="0"/>'
        + "</w:sectPr></w:body></w:document>"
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
    """Esegue la pipeline OCR ibrida ed esporta in `.pdf` ricercabile o `.docx` formattato."""
    fmt = str(output_format or "pdf").strip().lower().lstrip(".")
    if fmt not in ("pdf", "docx"):
        raise ValueError("Formato export OCR non valido: usa 'pdf' oppure 'docx'.")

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
    else:
        out_bytes = build_ocr_docx_bytes(
            result["pageResults"],
            source_filename=result["filename"],
        )
    return out_bytes, result


__all__ = [
    "DEFAULT_LOW_CONFIDENCE_THRESHOLD",
    "build_ocr_docx_bytes",
    "build_searchable_pdf_bytes",
    "evaluate_ai_fallback_triggers",
    "export_ocr_document",
    "run_hybrid_ocr",
]
