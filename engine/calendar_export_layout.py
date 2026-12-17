"""Configurazione grafica unificata e motori di rendering A4 verticale per tutti gli export DOCX e PDF del Calendario."""
from __future__ import annotations

import io
import zipfile
from dataclasses import dataclass, field
from typing import Any, Union
from xml.sax.saxutils import escape as xml_escape

import pymupdf as fitz

# ---------------------------------------------------------------------------
# 1. Configurazione grafica centralizzata (A4 verticale obbligatorio)
# ---------------------------------------------------------------------------

PAGE_WIDTH_PT: float = 595.0
PAGE_HEIGHT_PT: float = 842.0
MARGIN_TOP_PT: float = 30.0
MARGIN_BOTTOM_PT: float = 36.0
MARGIN_LEFT_PT: float = 26.0
MARGIN_RIGHT_PT: float = 26.0
CONTENT_WIDTH_PT: float = PAGE_WIDTH_PT - MARGIN_LEFT_PT - MARGIN_RIGHT_PT  # 543.0
CONTENT_BOTTOM_PT: float = PAGE_HEIGHT_PT - 40.0  # 802.0 (footer: rule 808, text 811..826)
FOOTER_RULE_Y_PT: float = 808.0
FOOTER_TEXT_Y_PT: float = 820.0

PAGE_WIDTH_TWIPS: int = 11906
PAGE_HEIGHT_TWIPS: int = 16838
MARGIN_TOP_TWIPS: int = int(round(MARGIN_TOP_PT * 20))      # 600
MARGIN_BOTTOM_TWIPS: int = int(round(MARGIN_BOTTOM_PT * 20))  # 720
MARGIN_LEFT_TWIPS: int = int(round(MARGIN_LEFT_PT * 20))    # 520
MARGIN_RIGHT_TWIPS: int = int(round(MARGIN_RIGHT_PT * 20))  # 520
CONTENT_WIDTH_TWIPS: int = PAGE_WIDTH_TWIPS - MARGIN_LEFT_TWIPS - MARGIN_RIGHT_TWIPS  # 10866

LINE_HEIGHT: float = 1.28
DOCX_FONT_FAMILY: str = "Arial"

CELL_PAD_X_PT: float = 4.5
CELL_PAD_Y_PT: float = 4.5
DOCX_CELL_PAD_TOP_DXA: int = 85
DOCX_CELL_PAD_BOTTOM_DXA: int = 85
DOCX_CELL_PAD_LEFT_DXA: int = 90
DOCX_CELL_PAD_RIGHT_DXA: int = 90

BADGE_PAD_X_PT: float = 4.0
BADGE_PAD_Y_PT: float = 1.8
BADGE_RADIUS_PT: float = 2.0

COLORS: dict[str, str] = {
    "navy": "1E3A8A",
    "blue_title": "1E4E79",
    "blue_sub": "3B72B5",
    "banner_bg": "F7EBD2",
    "ext_bg": "EFF6FF",
    "border_outer": "94A3B8",
    "border_inner": "CBD5E1",
    "text": "0F172A",
    "text_sec": "1E293B",
    "muted": "475569",
    "footer": "52606D",
    "alert": "B91C1C",
    "draft_bg": "FEF2F2",
    "holiday_bg": "E5E7EB",
    "sunday_bg": "F8FAFC",
    "zebra_bg": "F8FAFC",
    "badge_open": "147B73",
    "badge_close": "DC2626",
    "badge_draft": "DC2626",
    "badge_wedding": "CBD5E1",
    "badge_backup_bg": "00E600",
    "badge_backup_fg": "0B2E13",
    "draft_banner_bg": "FEF08A",
    "white": "FFFFFF",
}

FONT_SIZES: dict[str, float] = {
    "cover_entity": 14.0,
    "cover_title": 22.0,
    "cover_subtitle": 16.0,
    "cover_banner": 10.5,
    "cover_updated": 9.0,
    "compact_entity": 9.5,
    "compact_title": 15.0,
    "compact_subtitle": 9.0,
    "section_banner": 11.0,
    "col_header": 8.5,
    "ext_title": 8.5,
    "ext_item": 8.5,
    "date_month": 7.5,
    "date_weekday": 8.5,
    "date_day": 13.5,
    "time_main": 8.5,
    "time_opening": 7.8,
    "ev_title": 9.5,
    "ev_span": 8.0,
    "ev_desc": 8.5,
    "ev_org": 8.0,
    "ev_label": 8.0,
    "badge": 7.8,
    "note": 8.2,
    "footer": 8.0,
}

CALENDAR_INTERNAL_RATIOS: tuple[float, ...] = (0.115, 0.145, 0.360, 0.125, 0.110, 0.145)
CALENDAR_PUBLIC_RATIOS: tuple[float, ...] = (0.130, 0.170, 0.540, 0.160)
ANC_RATIOS: tuple[float, ...] = (0.130, 0.160, 0.380, 0.130, 0.200)
SPACE_REPORT_RATIOS: tuple[float, ...] = (0.145, 0.115, 0.215, 0.255, 0.155, 0.115)


def pdf_col_widths(ratios: tuple[float, ...]) -> list[float]:
    widths = [round(CONTENT_WIDTH_PT * r, 2) for r in ratios]
    if widths:
        diff = round(CONTENT_WIDTH_PT - sum(widths), 2)
        widths[-1] = round(widths[-1] + diff, 2)
    return widths


def docx_col_widths(ratios: tuple[float, ...]) -> list[int]:
    widths = [int(round(CONTENT_WIDTH_TWIPS * r)) for r in ratios]
    if widths:
        widths[-1] += CONTENT_WIDTH_TWIPS - sum(widths)
    return widths


# ---------------------------------------------------------------------------
# 2. Modello dati strutturato del documento
# ---------------------------------------------------------------------------

@dataclass
class RunSpec:
    text: str
    bold: bool = False
    italic: bool = False
    color: str = COLORS["text"]
    size_pt: float = 8.5
    shd_fill: str | None = None


@dataclass
class TextItem:
    text: str
    bold: bool = False
    italic: bool = False
    color: str = COLORS["text"]
    size_pt: float = 8.5
    space_after: float = 2.5
    align: str = "left"


@dataclass
class InlineRunsItem:
    runs: list[RunSpec]
    space_after: float = 2.5
    align: str = "left"


@dataclass
class BadgeItem:
    text: str
    bg_hex: str
    fg_hex: str
    prefix: str = ""
    prefix_color: str = COLORS["muted"]
    size_pt: float = FONT_SIZES["badge"]
    space_after: float = 3.0


CellItem = Union[TextItem, InlineRunsItem, BadgeItem]


@dataclass
class RowSpec:
    cells: list[list[CellItem]]
    fill_hex: str | None = None


@dataclass
class TableSpec:
    banner_text: str
    col_headers: list[str]
    col_ratios: tuple[float, ...]
    rows: list[RowSpec]
    extended_block: list[CellItem] | None = None
    empty_row_text: str = ""
    page_break_before: bool = False


@dataclass
class DocumentSpec:
    entity: str
    title: str
    subtitle: str
    footer_label: str
    banner: str = ""
    updated_str: str = ""
    logo_bytes: bytes = b""
    cover_page: bool = True
    sections: list[TableSpec] = field(default_factory=list)
    empty_message: str = ""
    protect_readonly: bool = False


# ---------------------------------------------------------------------------
# 3. Helper colori, font e misure PDF
# ---------------------------------------------------------------------------

_PDF_FONTS_CACHE: dict[tuple[bool, bool], fitz.Font] = {}


def _get_pdf_font(bold: bool = False, italic: bool = False) -> fitz.Font:
    key = (bool(bold), bool(italic))
    cached = _PDF_FONTS_CACHE.get(key)
    if cached is not None:
        return cached
    if bold and italic:
        font = fitz.Font("hebi")
    elif bold:
        font = fitz.Font("hebo")
    elif italic:
        font = fitz.Font("heit")
    else:
        font = fitz.Font("helv")
    _PDF_FONTS_CACHE[key] = font
    return font


def _hex_to_rgb(hex_color: str | None) -> tuple[float, float, float]:
    raw = str(hex_color or "000000").strip().lstrip("#")
    if len(raw) != 6:
        return (0.0, 0.0, 0.0)
    try:
        return (int(raw[0:2], 16) / 255.0, int(raw[2:4], 16) / 255.0, int(raw[4:6], 16) / 255.0)
    except ValueError:
        return (0.0, 0.0, 0.0)


def _clean_hex(hex_color: str) -> str:
    return str(hex_color or "000000").strip().lstrip("#").upper()


def _text_width(text: str, font: fitz.Font, size_pt: float) -> float:
    if not text:
        return 0.0
    return float(font.text_length(text, fontsize=size_pt))


def _break_long_token(token: str, font: fitz.Font, size_pt: float, max_width: float) -> list[str]:
    if not token:
        return [""]
    if _text_width(token, font, size_pt) <= max_width or max_width <= 4.0:
        return [token]
    parts: list[str] = []
    cur = ""
    for ch in token:
        cand = cur + ch
        if cur and _text_width(cand, font, size_pt) > max_width:
            parts.append(cur)
            cur = ch
        else:
            cur = cand
    if cur:
        parts.append(cur)
    return parts or [token]


def _wrap_text(text: str, font: fitz.Font, size_pt: float, max_width: float) -> list[str]:
    """Word-wrap rigoroso con fallback carattere per evitare qualsiasi overflow orizzontale."""
    if max_width <= 4.0:
        return [text] if text else []
    raw = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    paragraphs = raw.split("\n")
    lines: list[str] = []
    for para in paragraphs:
        stripped = " ".join(para.split())
        if not stripped:
            if len(paragraphs) > 1:
                lines.append("")
            continue
        words = stripped.split(" ")
        cur = ""
        for word in words:
            if not cur:
                if _text_width(word, font, size_pt) <= max_width:
                    cur = word
                else:
                    chunks = _break_long_token(word, font, size_pt, max_width)
                    lines.extend(chunks[:-1])
                    cur = chunks[-1]
            else:
                cand = f"{cur} {word}"
                if _text_width(cand, font, size_pt) <= max_width:
                    cur = cand
                else:
                    lines.append(cur)
                    if _text_width(word, font, size_pt) <= max_width:
                        cur = word
                    else:
                        chunks = _break_long_token(word, font, size_pt, max_width)
                        lines.extend(chunks[:-1])
                        cur = chunks[-1]
        if cur:
            lines.append(cur)
    return lines


@dataclass
class _RectOp:
    dx: float
    dy: float
    w: float
    h: float
    fill_hex: str
    radius: float = BADGE_RADIUS_PT


@dataclass
class _TextOp:
    dx: float
    baseline_dy: float
    text: str
    bold: bool
    italic: bool
    color: str
    size_pt: float


_DrawOp = Union[_RectOp, _TextOp]


def _layout_inline_runs(
    runs: list[RunSpec],
    inner_w: float,
    start_y: float,
) -> tuple[float, list[_DrawOp]]:
    """Dispone run misti inline su più righe con word-wrap esatto e padding per eventuali sfondi."""
    if not runs:
        return start_y, []

    tokens: list[tuple[str, RunSpec, bool]] = []
    for r in runs:
        raw_txt = str(r.text or "").replace("\r\n", "\n").replace("\r", "\n")
        if not raw_txt:
            continue
        if r.shd_fill:
            # Segmenti evidenziati trattati come blocco atomico (con wrap se larghi)
            tokens.append((raw_txt.strip() if not raw_txt.strip() else raw_txt, r, True))
        else:
            segs = raw_txt.split("\n")
            for s_idx, seg in enumerate(segs):
                if s_idx > 0:
                    tokens.append(("\n", r, False))
                parts = seg.split(" ")
                for p_idx, part in enumerate(parts):
                    piece = part if p_idx == len(parts) - 1 else (part + " ")
                    if piece:
                        tokens.append((piece, r, False))

    lines: list[list[tuple[str, RunSpec, float]]] = [[]]
    cur_w = 0.0

    for txt, r, is_pill in tokens:
        if txt == "\n":
            lines.append([])
            cur_w = 0.0
            continue
        font = _get_pdf_font(r.bold, r.italic)
        pad = (BADGE_PAD_X_PT * 2.0) if is_pill else 0.0
        w = _text_width(txt, font, r.size_pt) + pad
        if lines[-1] and cur_w + w > inner_w:
            # Se il segmento è un pill o una parola singola, vai a capo
            lines.append([])
            cur_w = 0.0
            txt_use = txt.lstrip(" ") if not is_pill else txt
            w = _text_width(txt_use, font, r.size_pt) + pad
        else:
            txt_use = txt
            if not lines[-1] and not is_pill:
                txt_use = txt.lstrip(" ")
                w = _text_width(txt_use, font, r.size_pt) + pad

        if w <= inner_w or not is_pill:
            if w > inner_w and not is_pill:
                wrapped = _wrap_text(txt_use, font, r.size_pt, inner_w)
                for w_idx, wline in enumerate(wrapped):
                    if w_idx > 0:
                        lines.append([])
                        cur_w = 0.0
                    lw = _text_width(wline, font, r.size_pt)
                    lines[-1].append((wline, r, lw))
                    cur_w += lw
            elif txt_use:
                lines[-1].append((txt_use, r, w))
                cur_w += w
        else:
            # Pill molto largo: spezza su righe dedicate
            wrapped = _wrap_text(txt_use.strip(), font, r.size_pt, max(12.0, inner_w - BADGE_PAD_X_PT * 2.0))
            for w_idx, wline in enumerate(wrapped):
                if w_idx > 0 or lines[-1]:
                    lines.append([])
                    cur_w = 0.0
                lw = _text_width(wline, font, r.size_pt) + BADGE_PAD_X_PT * 2.0
                lines[-1].append((wline, r, lw))
                cur_w += lw

    ops: list[_DrawOp] = []
    y = start_y
    for line in lines:
        if not line:
            y += 6.0
            continue
        max_sz = max(r.size_pt for _, r, _ in line)
        has_pill = any(bool(r.shd_fill) for _, r, _ in line)
        extra_v = BADGE_PAD_Y_PT if has_pill else 0.0
        line_h = max_sz * LINE_HEIGHT + (extra_v * 2.0 if has_pill else 0.0)
        baseline_dy = y + extra_v + 0.80 * max_sz
        x = 0.0
        for seg_txt, r, seg_w in line:
            if r.shd_fill:
                box_h = max_sz * 1.15 + BADGE_PAD_Y_PT * 2.0
                box_y = y + (line_h - box_h) * 0.5
                ops.append(_RectOp(dx=x, dy=box_y, w=min(seg_w, inner_w - x), h=box_h, fill_hex=r.shd_fill))
                ops.append(_TextOp(
                    dx=x + BADGE_PAD_X_PT,
                    baseline_dy=baseline_dy,
                    text=seg_txt.strip() if seg_txt.strip() else seg_txt,
                    bold=r.bold,
                    italic=r.italic,
                    color=r.color,
                    size_pt=r.size_pt,
                ))
            else:
                ops.append(_TextOp(
                    dx=x,
                    baseline_dy=baseline_dy,
                    text=seg_txt,
                    bold=r.bold,
                    italic=r.italic,
                    color=r.color,
                    size_pt=r.size_pt,
                ))
            x += seg_w
        y += line_h
    return y, ops


def _measure_cell(
    items: list[CellItem],
    col_w: float,
    pad_x: float = CELL_PAD_X_PT,
    pad_y: float = CELL_PAD_Y_PT,
) -> tuple[float, list[_DrawOp]]:
    """Misura l'altezza esatta della cella e calcola le operazioni di disegno relative."""
    inner_w = max(16.0, col_w - 2.0 * pad_x)
    y = pad_y
    ops: list[_DrawOp] = []

    for idx, item in enumerate(items):
        if isinstance(item, TextItem):
            font = _get_pdf_font(item.bold, item.italic)
            lines = _wrap_text(item.text, font, item.size_pt, inner_w)
            step = item.size_pt * LINE_HEIGHT
            for line in lines:
                if line:
                    lw = _text_width(line, font, item.size_pt)
                    dx = pad_x
                    if item.align == "center":
                        dx = pad_x + max(0.0, (inner_w - lw) * 0.5)
                    elif item.align == "right":
                        dx = pad_x + max(0.0, inner_w - lw)
                    ops.append(_TextOp(
                        dx=dx,
                        baseline_dy=y + 0.80 * item.size_pt,
                        text=line,
                        bold=item.bold,
                        italic=item.italic,
                        color=item.color,
                        size_pt=item.size_pt,
                    ))
                y += step
            if lines and idx < len(items) - 1:
                y += item.space_after

        elif isinstance(item, InlineRunsItem):
            new_y, sub_ops = _layout_inline_runs(item.runs, inner_w, y)
            for op in sub_ops:
                op.dx += pad_x
                ops.append(op)
            y = new_y
            if idx < len(items) - 1:
                y += item.space_after

        elif isinstance(item, BadgeItem):
            b_font = _get_pdf_font(True, False)
            lbl_txt = " ".join(str(item.text or "").split())
            pref_txt = str(item.prefix or "").strip()
            pref_w = 0.0
            pref_font = _get_pdf_font(True, False)
            if pref_txt:
                pref_w = _text_width(pref_txt + " ", pref_font, FONT_SIZES["ev_label"])

            lbl_w = _text_width(lbl_txt, b_font, item.size_pt)
            single_badge_w = lbl_w + BADGE_PAD_X_PT * 2.0

            if pref_txt and (pref_w + single_badge_w <= inner_w):
                # Prefisso + badge su un'unica riga senza alcuna sovrapposizione
                line_h = max(FONT_SIZES["ev_label"], item.size_pt) * 1.15 + BADGE_PAD_Y_PT * 2.0
                ops.append(_TextOp(
                    dx=pad_x,
                    baseline_dy=y + BADGE_PAD_Y_PT + 0.80 * item.size_pt,
                    text=pref_txt,
                    bold=True,
                    italic=False,
                    color=item.prefix_color,
                    size_pt=FONT_SIZES["ev_label"],
                ))
                ops.append(_RectOp(
                    dx=pad_x + pref_w,
                    dy=y,
                    w=single_badge_w,
                    h=line_h,
                    fill_hex=item.bg_hex,
                ))
                ops.append(_TextOp(
                    dx=pad_x + pref_w + BADGE_PAD_X_PT,
                    baseline_dy=y + BADGE_PAD_Y_PT + 0.80 * item.size_pt,
                    text=lbl_txt,
                    bold=True,
                    italic=False,
                    color=item.fg_hex,
                    size_pt=item.size_pt,
                ))
                y += line_h
            else:
                if pref_txt:
                    p_step = FONT_SIZES["ev_label"] * LINE_HEIGHT
                    for pline in _wrap_text(pref_txt, pref_font, FONT_SIZES["ev_label"], inner_w):
                        ops.append(_TextOp(
                            dx=pad_x,
                            baseline_dy=y + 0.80 * FONT_SIZES["ev_label"],
                            text=pline,
                            bold=True,
                            italic=False,
                            color=item.prefix_color,
                            size_pt=FONT_SIZES["ev_label"],
                        ))
                        y += p_step
                badge_inner_w = max(12.0, inner_w - BADGE_PAD_X_PT * 2.0)
                b_lines = _wrap_text(lbl_txt, b_font, item.size_pt, badge_inner_w) or [lbl_txt]
                step = item.size_pt * LINE_HEIGHT
                max_lw = max(_text_width(bl, b_font, item.size_pt) for bl in b_lines)
                box_w = min(inner_w, max_lw + BADGE_PAD_X_PT * 2.0)
                box_h = len(b_lines) * step + BADGE_PAD_Y_PT * 1.6
                ops.append(_RectOp(
                    dx=pad_x,
                    dy=y,
                    w=box_w,
                    h=box_h,
                    fill_hex=item.bg_hex,
                ))
                text_y = y + BADGE_PAD_Y_PT
                for bl in b_lines:
                    ops.append(_TextOp(
                        dx=pad_x + BADGE_PAD_X_PT,
                        baseline_dy=text_y + 0.80 * item.size_pt,
                        text=bl,
                        bold=True,
                        italic=False,
                        color=item.fg_hex,
                        size_pt=item.size_pt,
                    ))
                    text_y += step
                y += box_h
            if idx < len(items) - 1:
                y += item.space_after

    total_h = max(y + pad_y, pad_y * 2.0 + 10.0)
    return total_h, ops


def _draw_cell_ops(page: fitz.Page, ox: float, oy: float, ops: list[_DrawOp]) -> None:
    """Disegna prima tutti gli sfondi/badge, poi tutto il testo (z-order garantito)."""
    for op in ops:
        if isinstance(op, _RectOp):
            rect = fitz.Rect(ox + op.dx, oy + op.dy, ox + op.dx + op.w, oy + op.dy + op.h)
            rgb = _hex_to_rgb(op.fill_hex)
            page.draw_rect(rect, color=None, fill=rgb, width=0, radius=min(0.35, op.radius / max(op.h, 1.0)))

    for op in ops:
        if isinstance(op, _TextOp) and op.text:
            tw = fitz.TextWriter(page.rect)
            font = _get_pdf_font(op.bold, op.italic)
            tw.append((ox + op.dx, oy + op.baseline_dy), op.text, font=font, fontsize=op.size_pt)
            tw.write_text(page, color=_hex_to_rgb(op.color))


def _image_dimensions(img_bytes: bytes) -> tuple[int, int]:
    if not img_bytes:
        return (100, 100)
    try:
        pix = fitz.Pixmap(img_bytes)
        return (max(1, int(pix.width)), max(1, int(pix.height)))
    except Exception:
        return (100, 100)


# ---------------------------------------------------------------------------
# 4. Renderer PDF deterministico (A4 verticale, flow dinamico senza overlap)
# ---------------------------------------------------------------------------

def _draw_pdf_cover(page: fitz.Page, spec: DocumentSpec) -> None:
    y = 125.0
    if spec.logo_bytes:
        iw, ih = _image_dimensions(spec.logo_bytes)
        logo_h = 88.0
        logo_w = logo_h * (iw / ih)
        x0 = (PAGE_WIDTH_PT - logo_w) * 0.5
        page.insert_image(fitz.Rect(x0, y, x0 + logo_w, y + logo_h), stream=spec.logo_bytes)
        y += logo_h + 26.0
    else:
        y += 40.0

    def draw_centered_block(txt: str, size_pt: float, color: str, *, bold: bool = True, gap_after: float = 16.0) -> None:
        nonlocal y
        font = _get_pdf_font(bold, False)
        lines = _wrap_text(txt, font, size_pt, CONTENT_WIDTH_PT - 40.0)
        step = size_pt * 1.25
        for line in lines:
            lw = _text_width(line, font, size_pt)
            tw = fitz.TextWriter(page.rect)
            tw.append(((PAGE_WIDTH_PT - lw) * 0.5, y + 0.80 * size_pt), line, font=font, fontsize=size_pt)
            tw.write_text(page, color=_hex_to_rgb(color))
            y += step
        y += gap_after

    draw_centered_block(spec.entity, FONT_SIZES["cover_entity"], COLORS["text"], bold=True, gap_after=14.0)
    rule_w = 110.0
    page.draw_line(
        fitz.Point((PAGE_WIDTH_PT - rule_w) * 0.5, y),
        fitz.Point((PAGE_WIDTH_PT + rule_w) * 0.5, y),
        color=_hex_to_rgb(COLORS["navy"]),
        width=1.6,
    )
    y += 22.0
    draw_centered_block(spec.title, FONT_SIZES["cover_title"], COLORS["blue_title"], bold=True, gap_after=10.0)
    draw_centered_block(spec.subtitle, FONT_SIZES["cover_subtitle"], COLORS["blue_sub"], bold=True, gap_after=36.0)

    if spec.banner:
        b_font = _get_pdf_font(True, False)
        b_size = FONT_SIZES["cover_banner"]
        b_lines = _wrap_text(spec.banner, b_font, b_size, CONTENT_WIDTH_PT - 80.0)
        step = b_size * 1.28
        max_lw = max((_text_width(l, b_font, b_size) for l in b_lines), default=120.0)
        box_w = max_lw + 24.0
        box_h = len(b_lines) * step + 12.0
        bx = (PAGE_WIDTH_PT - box_w) * 0.5
        page.draw_rect(
            fitz.Rect(bx, y, bx + box_w, y + box_h),
            color=_hex_to_rgb("CA8A04"),
            fill=_hex_to_rgb(COLORS["draft_banner_bg"]),
            width=0.7,
            radius=0.15,
        )
        ty = y + 6.0
        for line in b_lines:
            lw = _text_width(line, b_font, b_size)
            tw = fitz.TextWriter(page.rect)
            tw.append(((PAGE_WIDTH_PT - lw) * 0.5, ty + 0.80 * b_size), line, font=b_font, fontsize=b_size)
            tw.write_text(page, color=_hex_to_rgb(COLORS["text"]))
            ty += step
        y += box_h + 24.0

    if spec.updated_str:
        u_font = _get_pdf_font(True, False)
        u_size = FONT_SIZES["cover_updated"]
        u_txt = f"ULTIMO AGGIORNAMENTO {spec.updated_str}"
        uw = _text_width(u_txt, u_font, u_size)
        tw = fitz.TextWriter(page.rect)
        tw.append((PAGE_WIDTH_PT - MARGIN_RIGHT_PT - uw, PAGE_HEIGHT_PT - 72.0), u_txt, font=u_font, fontsize=u_size)
        tw.write_text(page, color=_hex_to_rgb(COLORS["muted"]))


def _draw_pdf_compact_header(page: fitz.Page, spec: DocumentSpec) -> float:
    y = MARGIN_TOP_PT + 3.0
    text_x = MARGIN_LEFT_PT
    logo_bottom = y
    if spec.logo_bytes:
        iw, ih = _image_dimensions(spec.logo_bytes)
        logo_h = 40.0
        logo_w = logo_h * (iw / ih)
        page.insert_image(fitz.Rect(MARGIN_LEFT_PT, y, MARGIN_LEFT_PT + logo_w, y + logo_h), stream=spec.logo_bytes)
        text_x = MARGIN_LEFT_PT + logo_w + 12.0
        logo_bottom = y + logo_h

    avail_w = PAGE_WIDTH_PT - MARGIN_RIGHT_PT - text_x
    ty = y
    for txt, sz, col in (
        (spec.entity, FONT_SIZES["compact_entity"], COLORS["muted"]),
        (spec.title, FONT_SIZES["compact_title"], COLORS["navy"]),
        (spec.subtitle, FONT_SIZES["compact_subtitle"], COLORS["muted"]),
    ):
        if not txt:
            continue
        font = _get_pdf_font(True, False)
        step = sz * 1.22
        for line in _wrap_text(txt, font, sz, avail_w):
            tw = fitz.TextWriter(page.rect)
            tw.append((text_x, ty + 0.80 * sz), line, font=font, fontsize=sz)
            tw.write_text(page, color=_hex_to_rgb(col))
            ty += step
        ty += 1.5

    rule_y = max(logo_bottom, ty) + 6.0
    page.draw_line(
        fitz.Point(MARGIN_LEFT_PT, rule_y),
        fitz.Point(PAGE_WIDTH_PT - MARGIN_RIGHT_PT, rule_y),
        color=_hex_to_rgb(COLORS["navy"]),
        width=1.5,
    )
    return rule_y + 10.0


def _measure_table_headers(section: TableSpec, col_widths: list[float]) -> tuple[float, list[_DrawOp], float, list[tuple[float, list[_DrawOp]]]]:
    banner_items = [TextItem(section.banner_text, bold=True, color=COLORS["navy"], size_pt=FONT_SIZES["section_banner"], space_after=0.0)]
    banner_h, banner_ops = _measure_cell(banner_items, CONTENT_WIDTH_PT, pad_x=6.0, pad_y=4.5)

    hdr_measured: list[tuple[float, list[_DrawOp]]] = []
    for i, hdr in enumerate(section.col_headers):
        h_items = [TextItem(hdr, bold=True, color=COLORS["white"], size_pt=FONT_SIZES["col_header"], space_after=0.0)]
        hdr_measured.append(_measure_cell(h_items, col_widths[i], pad_x=CELL_PAD_X_PT, pad_y=4.5))
    col_hdr_h = max((h for h, _ in hdr_measured), default=18.0)
    return banner_h, banner_ops, col_hdr_h, hdr_measured


def _draw_table_headers(
    page: fitz.Page,
    y: float,
    col_widths: list[float],
    banner_h: float,
    banner_ops: list[_DrawOp],
    col_hdr_h: float,
    hdr_measured: list[tuple[float, list[_DrawOp]]],
) -> float:
    x0 = MARGIN_LEFT_PT
    # Riga banner sezione / mese
    b_rect = fitz.Rect(x0, y, x0 + CONTENT_WIDTH_PT, y + banner_h)
    page.draw_rect(b_rect, color=_hex_to_rgb(COLORS["border_outer"]), fill=_hex_to_rgb(COLORS["banner_bg"]), width=0.7)
    _draw_cell_ops(page, x0, y, banner_ops)
    y += banner_h

    # Riga intestazione colonne
    cx = x0
    for i, cw in enumerate(col_widths):
        c_rect = fitz.Rect(cx, y, cx + cw, y + col_hdr_h)
        page.draw_rect(c_rect, color=_hex_to_rgb(COLORS["border_outer"]), fill=_hex_to_rgb(COLORS["navy"]), width=0.6)
        _draw_cell_ops(page, cx, y, hdr_measured[i][1])
        cx += cw
    return y + col_hdr_h


def _draw_row(
    page: fitz.Page,
    y: float,
    col_widths: list[float],
    row_h: float,
    measured_cells: list[tuple[float, list[_DrawOp]]],
    fill_hex: str | None,
) -> float:
    x0 = MARGIN_LEFT_PT
    row_rect = fitz.Rect(x0, y, x0 + CONTENT_WIDTH_PT, y + row_h)
    if fill_hex:
        page.draw_rect(row_rect, color=None, fill=_hex_to_rgb(fill_hex), width=0)

    cx = x0
    inner_border = _hex_to_rgb(COLORS["border_inner"])
    outer_border = _hex_to_rgb(COLORS["border_outer"])
    for i, cw in enumerate(col_widths):
        c_rect = fitz.Rect(cx, y, cx + cw, y + row_h)
        page.draw_rect(c_rect, color=inner_border, fill=None, width=0.5)
        _draw_cell_ops(page, cx, y, measured_cells[i][1])
        cx += cw

    # Bordo esterno sinistra/destra più nitido
    page.draw_line(fitz.Point(x0, y), fitz.Point(x0, y + row_h), color=outer_border, width=0.7)
    page.draw_line(fitz.Point(x0 + CONTENT_WIDTH_PT, y), fitz.Point(x0 + CONTENT_WIDTH_PT, y + row_h), color=outer_border, width=0.7)
    page.draw_line(fitz.Point(x0, y + row_h), fitz.Point(x0 + CONTENT_WIDTH_PT, y + row_h), color=inner_border, width=0.5)
    return y + row_h


def render_pdf_document(spec: DocumentSpec) -> bytes:
    """Genera un documento PDF A4 verticale con layout deterministico a zero sovrapposizioni."""
    doc = fitz.open()

    def new_page() -> tuple[fitz.Page, float]:
        p = doc.new_page(width=PAGE_WIDTH_PT, height=PAGE_HEIGHT_PT)
        return p, MARGIN_TOP_PT

    if spec.cover_page:
        cover_p, _ = new_page()
        _draw_pdf_cover(cover_p, spec)
        page, y = new_page()
    else:
        page, _ = new_page()
        y = _draw_pdf_compact_header(page, spec)

    fresh_page_y = MARGIN_TOP_PT

    if not spec.sections:
        msg = spec.empty_message or "Nessun evento presente nel periodo."
        m_items = [TextItem(msg, italic=True, color=COLORS["muted"], size_pt=10.5, space_after=0.0, align="center")]
        mh, mops = _measure_cell(m_items, CONTENT_WIDTH_PT, pad_x=16.0, pad_y=20.0)
        page.draw_rect(
            fitz.Rect(MARGIN_LEFT_PT, y + 12.0, MARGIN_LEFT_PT + CONTENT_WIDTH_PT, y + 12.0 + mh),
            color=_hex_to_rgb(COLORS["border_inner"]),
            fill=_hex_to_rgb(COLORS["sunday_bg"]),
            width=0.6,
        )
        _draw_cell_ops(page, MARGIN_LEFT_PT, y + 12.0, mops)
    else:
        for s_idx, section in enumerate(spec.sections):
            col_widths = pdf_col_widths(section.col_ratios)
            banner_h, banner_ops, col_hdr_h, hdr_measured = _measure_table_headers(section, col_widths)

            ext_h = 0.0
            ext_ops: list[_DrawOp] = []
            if section.extended_block:
                ext_h, ext_ops = _measure_cell(section.extended_block, CONTENT_WIDTH_PT, pad_x=6.0, pad_y=5.0)

            rows_to_draw = list(section.rows)
            if not rows_to_draw and section.empty_row_text:
                empty_cells: list[list[CellItem]] = [[] for _ in col_widths]
                empty_cells[0] = [TextItem(section.empty_row_text, italic=True, color=COLORS["muted"], size_pt=8.5, space_after=0.0)]
                rows_to_draw = [RowSpec(cells=empty_cells, fill_hex=None)]

            first_row_h = 24.0
            if rows_to_draw:
                r0_cells = [_measure_cell(rows_to_draw[0].cells[i], col_widths[i]) for i in range(len(col_widths))]
                first_row_h = max(h for h, _ in r0_cells)

            if section.page_break_before and y > fresh_page_y + 1.0:
                page, y = new_page()
            elif s_idx > 0 and y > fresh_page_y + 1.0:
                y += 10.0

            # Prevenzione intestazione orfana: header + eventuale fascia prolungati + almeno una riga
            needed_start = banner_h + col_hdr_h + ext_h + min(first_row_h, 110.0)
            if y > fresh_page_y + 1.0 and (y + needed_start > CONTENT_BOTTOM_PT):
                page, y = new_page()

            y = _draw_table_headers(page, y, col_widths, banner_h, banner_ops, col_hdr_h, hdr_measured)

            if section.extended_block:
                if y + ext_h > CONTENT_BOTTOM_PT and y > fresh_page_y + banner_h + col_hdr_h + 1.0:
                    page, y = new_page()
                    y = _draw_table_headers(page, y, col_widths, banner_h, banner_ops, col_hdr_h, hdr_measured)
                e_rect = fitz.Rect(MARGIN_LEFT_PT, y, MARGIN_LEFT_PT + CONTENT_WIDTH_PT, y + ext_h)
                page.draw_rect(e_rect, color=_hex_to_rgb(COLORS["border_inner"]), fill=_hex_to_rgb(COLORS["ext_bg"]), width=0.6)
                page.draw_line(fitz.Point(MARGIN_LEFT_PT, y), fitz.Point(MARGIN_LEFT_PT, y + ext_h), color=_hex_to_rgb(COLORS["border_outer"]), width=0.7)
                page.draw_line(fitz.Point(MARGIN_LEFT_PT + CONTENT_WIDTH_PT, y), fitz.Point(MARGIN_LEFT_PT + CONTENT_WIDTH_PT, y + ext_h), color=_hex_to_rgb(COLORS["border_outer"]), width=0.7)
                _draw_cell_ops(page, MARGIN_LEFT_PT, y, ext_ops)
                y += ext_h

            if not rows_to_draw:
                continue

            if len(section.rows) == 0 and section.empty_row_text:
                # Riga span intero per messaggio "Nessun evento nel periodo."
                e_items = [TextItem(section.empty_row_text, italic=True, color=COLORS["muted"], size_pt=8.5, space_after=0.0, align="center")]
                eh, eops = _measure_cell(e_items, CONTENT_WIDTH_PT, pad_x=6.0, pad_y=6.0)
                if y + eh > CONTENT_BOTTOM_PT:
                    page, y = new_page()
                    y = _draw_table_headers(page, y, col_widths, banner_h, banner_ops, col_hdr_h, hdr_measured)
                page.draw_rect(
                    fitz.Rect(MARGIN_LEFT_PT, y, MARGIN_LEFT_PT + CONTENT_WIDTH_PT, y + eh),
                    color=_hex_to_rgb(COLORS["border_outer"]),
                    fill=None,
                    width=0.6,
                )
                _draw_cell_ops(page, MARGIN_LEFT_PT, y, eops)
                y += eh
                continue

            for row in rows_to_draw:
                measured_cells = [
                    _measure_cell(row.cells[i] if i < len(row.cells) else [], col_widths[i])
                    for i in range(len(col_widths))
                ]
                row_h = max((h for h, _ in measured_cells), default=18.0)

                if y + row_h > CONTENT_BOTTOM_PT:
                    # Evita di spezzare la riga: passa a pagina successiva e ripeti le intestazioni
                    if y > fresh_page_y + banner_h + col_hdr_h + 1.0:
                        page, y = new_page()
                        y = _draw_table_headers(page, y, col_widths, banner_h, banner_ops, col_hdr_h, hdr_measured)

                # Caso estremo: riga singola più alta dell'intera area utile di una pagina
                max_body_h = CONTENT_BOTTOM_PT - y
                if row_h > max_body_h:
                    # Split verticale pulito dei blocchi operazione per righe gigantesche
                    remaining_ops = [list(ops) for _, ops in measured_cells]
                    offset_y = 0.0
                    while any(remaining_ops):
                        avail = CONTENT_BOTTOM_PT - y
                        if avail < 24.0:
                            page, y = new_page()
                            y = _draw_table_headers(page, y, col_widths, banner_h, banner_ops, col_hdr_h, hdr_measured)
                            avail = CONTENT_BOTTOM_PT - y
                        chunk_cells: list[tuple[float, list[_DrawOp]]] = []
                        next_remaining: list[list[_DrawOp]] = []
                        max_used_h = 18.0
                        for c_ops in remaining_ops:
                            keep: list[_DrawOp] = []
                            later: list[_DrawOp] = []
                            for op in c_ops:
                                rel_y = (op.dy if isinstance(op, _RectOp) else op.baseline_dy) - offset_y
                                op_bottom = (op.dy + op.h - offset_y) if isinstance(op, _RectOp) else (op.baseline_dy + op.size_pt * 0.3 - offset_y)
                                if op_bottom <= avail - CELL_PAD_Y_PT or not keep:
                                    shifted = _RectOp(op.dx, rel_y + CELL_PAD_Y_PT, op.w, op.h, op.fill_hex, op.radius) if isinstance(op, _RectOp) else _TextOp(op.dx, rel_y + CELL_PAD_Y_PT, op.text, op.bold, op.italic, op.color, op.size_pt)
                                    keep.append(shifted)
                                    max_used_h = max(max_used_h, (shifted.dy + shifted.h if isinstance(shifted, _RectOp) else shifted.baseline_dy + shifted.size_pt * 0.35) + CELL_PAD_Y_PT)
                                else:
                                    later.append(op)
                            chunk_cells.append((max_used_h, keep))
                            next_remaining.append(later)
                        chunk_h = min(avail, max_used_h)
                        y = _draw_row(page, y, col_widths, chunk_h, chunk_cells, row.fill_hex)
                        offset_y += chunk_h - CELL_PAD_Y_PT * 2.0
                        remaining_ops = next_remaining
                        if any(remaining_ops):
                            page, y = new_page()
                            y = _draw_table_headers(page, y, col_widths, banner_h, banner_ops, col_hdr_h, hdr_measured)
                    continue

                y = _draw_row(page, y, col_widths, row_h, measured_cells, row.fill_hex)

    # Piè di pagina unificato (dalla pagina 2 se presente copertina, altrimenti da pagina 1)
    total_pages = doc.page_count
    start_footer_idx = 1 if spec.cover_page else 0
    f_font = _get_pdf_font(False, False)
    f_size = FONT_SIZES["footer"]
    for idx in range(start_footer_idx, total_pages):
        p = doc[idx]
        p.draw_line(
            fitz.Point(MARGIN_LEFT_PT, FOOTER_RULE_Y_PT),
            fitz.Point(PAGE_WIDTH_PT - MARGIN_RIGHT_PT, FOOTER_RULE_Y_PT),
            color=_hex_to_rgb(COLORS["border_inner"]),
            width=0.5,
        )
        f_txt = f"{spec.entity} · {spec.footer_label} · Pagina {idx + 1} di {total_pages}"
        fw = _text_width(f_txt, f_font, f_size)
        tw = fitz.TextWriter(p.rect)
        tw.append((PAGE_WIDTH_PT - MARGIN_RIGHT_PT - fw, FOOTER_TEXT_Y_PT), f_txt, font=f_font, fontsize=f_size)
        tw.write_text(p, color=_hex_to_rgb(COLORS["footer"]))

    try:
        doc.subset_fonts()
    except Exception:
        pass
    out = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return out


# ---------------------------------------------------------------------------
# 5. Renderer DOCX OOXML simmetrico (A4 verticale, parametri condivisi)
# ---------------------------------------------------------------------------

def docx_run(
    text: str,
    *,
    bold: bool = False,
    italic: bool = False,
    color: str = COLORS["text"],
    size_pt: float = 8.5,
    shd_fill: str | None = None,
) -> str:
    sz = int(round(size_pt * 2))
    rpr = [
        f'<w:rFonts w:ascii="{DOCX_FONT_FAMILY}" w:hAnsi="{DOCX_FONT_FAMILY}" w:cs="{DOCX_FONT_FAMILY}"/>',
        f'<w:color w:val="{_clean_hex(color)}"/>',
        f'<w:sz w:val="{sz}"/><w:szCs w:val="{sz}"/>',
    ]
    if bold:
        rpr.append("<w:b/>")
    if italic:
        rpr.append("<w:i/>")
    if shd_fill:
        rpr.append(f'<w:shd w:val="clear" w:color="auto" w:fill="{_clean_hex(shd_fill)}"/>')
    safe = xml_escape(text or "")
    return f'<w:r><w:rPr>{"".join(rpr)}</w:rPr><w:t xml:space="preserve">{safe}</w:t></w:r>'


def docx_para(
    runs: list[str],
    *,
    align: str | None = None,
    space_before: int = 0,
    space_after: int = 40,
    page_break_before: bool = False,
) -> str:
    ppr = [f'<w:spacing w:before="{space_before}" w:after="{space_after}" w:line="276" w:lineRule="auto"/>']
    if align:
        ppr.append(f'<w:jc w:val="{align}"/>')
    if page_break_before:
        ppr.append("<w:pageBreakBefore/>")
    return f'<w:p><w:pPr>{"".join(ppr)}</w:pPr>{"".join(runs)}</w:p>'


def docx_cell(
    paragraphs: list[str],
    width_twips: int,
    *,
    fill: str | None = None,
    grid_span: int = 1,
    v_align: str = "top",
    no_pad: bool = False,
    borders_xml: str = "",
) -> str:
    tcpr = [f'<w:tcW w:w="{width_twips}" w:type="dxa"/>']
    if grid_span > 1:
        tcpr.append(f'<w:gridSpan w:val="{grid_span}"/>')
    if fill:
        tcpr.append(f'<w:shd w:val="clear" w:color="auto" w:fill="{_clean_hex(fill)}"/>')
    if borders_xml:
        tcpr.append(f"<w:tcBorders>{borders_xml}</w:tcBorders>")
    tcpr.append(f'<w:vAlign w:val="{v_align}"/>')
    if no_pad:
        tcpr.append('<w:tcMar><w:top w:w="0" w:type="dxa"/><w:bottom w:w="0" w:type="dxa"/><w:left w:w="0" w:type="dxa"/><w:right w:w="0" w:type="dxa"/></w:tcMar>')
    else:
        tcpr.append(
            f'<w:tcMar><w:top w:w="{DOCX_CELL_PAD_TOP_DXA}" w:type="dxa"/>'
            f'<w:bottom w:w="{DOCX_CELL_PAD_BOTTOM_DXA}" w:type="dxa"/>'
            f'<w:left w:w="{DOCX_CELL_PAD_LEFT_DXA}" w:type="dxa"/>'
            f'<w:right w:w="{DOCX_CELL_PAD_RIGHT_DXA}" w:type="dxa"/></w:tcMar>'
        )
    body = "".join(paragraphs) if paragraphs else docx_para([], space_after=0)
    return f'<w:tc><w:tcPr>{"".join(tcpr)}</w:tcPr>{body}</w:tc>'


def _cell_items_to_docx_paras(items: list[CellItem]) -> list[str]:
    paras: list[str] = []
    for idx, item in enumerate(items):
        sa = int(round(item.space_after * 16)) if idx < len(items) - 1 else 0
        if isinstance(item, TextItem):
            align = item.align if item.align in ("left", "center", "right") else None
            paras.append(docx_para(
                [docx_run(item.text, bold=item.bold, italic=item.italic, color=item.color, size_pt=item.size_pt)],
                align=align,
                space_after=sa,
            ))
        elif isinstance(item, InlineRunsItem):
            align = item.align if item.align in ("left", "center", "right") else None
            runs = [
                docx_run(r.text, bold=r.bold, italic=r.italic, color=r.color, size_pt=r.size_pt, shd_fill=r.shd_fill)
                for r in item.runs
            ]
            paras.append(docx_para(runs, align=align, space_after=sa))
        elif isinstance(item, BadgeItem):
            runs: list[str] = []
            if item.prefix:
                runs.append(docx_run(f"{item.prefix} ", bold=True, color=item.prefix_color, size_pt=FONT_SIZES["ev_label"]))
            runs.append(docx_run(f" {item.text} ", bold=True, color=item.fg_hex, size_pt=item.size_pt, shd_fill=item.bg_hex))
            paras.append(docx_para(runs, space_after=sa))
    return paras or [docx_para([], space_after=0)]


def _docx_logo_drawing(logo_bytes: bytes, max_height_emu: int) -> str:
    iw, ih = _image_dimensions(logo_bytes)
    cy = max_height_emu
    cx = int(round(cy * (iw / ih)))
    return (
        "<w:r><w:drawing>"
        '<wp:inline distT="0" distB="0" distL="0" distR="0">'
        f'<wp:extent cx="{cx}" cy="{cy}"/>'
        '<wp:docPr id="1" name="Stemma"/>'
        '<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        '<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        '<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        '<pic:nvPicPr><pic:cNvPr id="0" name="comune_salo_logo.png"/><pic:cNvPicPr/></pic:nvPicPr>'
        '<pic:blipFill><a:blip r:embed="rIdLogo"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
        f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>'
        "</pic:pic></a:graphicData></a:graphic>"
        "</wp:inline></w:drawing></w:r>"
    )


def _docx_footer_xml(spec: DocumentSpec) -> str:
    prefix_txt = xml_escape(f"{spec.entity} · {spec.footer_label} · Pagina ")
    sz = int(round(FONT_SIZES["footer"] * 2))
    col = _clean_hex(COLORS["footer"])
    bdr = _clean_hex(COLORS["border_inner"])
    rpr = f'<w:rPr><w:rFonts w:ascii="{DOCX_FONT_FAMILY}" w:hAnsi="{DOCX_FONT_FAMILY}" w:cs="{DOCX_FONT_FAMILY}"/><w:color w:val="{col}"/><w:sz w:val="{sz}"/><w:szCs w:val="{sz}"/></w:rPr>'
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:ftr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:p><w:pPr>"
        f'<w:pBdr><w:top w:val="single" w:sz="4" w:space="4" w:color="{bdr}"/></w:pBdr>'
        '<w:jc w:val="right"/><w:spacing w:before="40" w:after="0"/>'
        "</w:pPr>"
        f'<w:r>{rpr}<w:t xml:space="preserve">{prefix_txt}</w:t></w:r>'
        '<w:r><w:fldChar w:fldCharType="begin"/></w:r>'
        f'<w:r>{rpr}<w:instrText xml:space="preserve"> PAGE </w:instrText></w:r>'
        '<w:r><w:fldChar w:fldCharType="separate"/></w:r>'
        f'<w:r>{rpr}<w:t>1</w:t></w:r>'
        '<w:r><w:fldChar w:fldCharType="end"/></w:r>'
        f'<w:r>{rpr}<w:t xml:space="preserve"> di </w:t></w:r>'
        '<w:r><w:fldChar w:fldCharType="begin"/></w:r>'
        f'<w:r>{rpr}<w:instrText xml:space="preserve"> NUMPAGES </w:instrText></w:r>'
        '<w:r><w:fldChar w:fldCharType="separate"/></w:r>'
        f'<w:r>{rpr}<w:t>1</w:t></w:r>'
        '<w:r><w:fldChar w:fldCharType="end"/></w:r>'
        "</w:p></w:ftr>"
    )


def render_docx_document(spec: DocumentSpec) -> bytes:
    """Genera un documento DOCX OOXML nativo A4 verticale simmetrico al PDF."""
    has_logo = bool(spec.logo_bytes)
    body_parts: list[str] = []

    if spec.cover_page:
        if has_logo:
            body_parts.append(docx_para([_docx_logo_drawing(spec.logo_bytes, 1120000)], align="center", space_before=900, space_after=240))
        else:
            body_parts.append(docx_para([], space_before=1400, space_after=200))
        body_parts.append(docx_para([docx_run(spec.entity, bold=True, size_pt=FONT_SIZES["cover_entity"], color=COLORS["text"])], align="center", space_after=260))
        body_parts.append(docx_para([docx_run(spec.title, bold=True, size_pt=FONT_SIZES["cover_title"], color=COLORS["blue_title"])], align="center", space_after=140))
        body_parts.append(docx_para([docx_run(spec.subtitle, bold=True, size_pt=FONT_SIZES["cover_subtitle"], color=COLORS["blue_sub"])], align="center", space_after=520))
        if spec.banner:
            body_parts.append(docx_para([docx_run(f"  {spec.banner}  ", bold=True, size_pt=FONT_SIZES["cover_banner"], color=COLORS["text"], shd_fill=COLORS["draft_banner_bg"])], align="center", space_after=520))
        if spec.updated_str:
            body_parts.append(docx_para([docx_run(f"ULTIMO AGGIORNAMENTO {spec.updated_str}", bold=True, size_pt=FONT_SIZES["cover_updated"], color=COLORS["muted"])], align="right", space_before=1200, space_after=100))
    else:
        # Intestazione compatta simmetrica al PDF (tabella 2 colonne senza bordi esterni + riga inferiore blu)
        navy_bdr = f'<w:bottom w:val="single" w:sz="12" w:space="0" w:color="{_clean_hex(COLORS["navy"])}"/>'
        no_bdrs = '<w:top w:val="none"/><w:left w:val="none"/><w:bottom w:val="none"/><w:right w:val="none"/><w:insideH w:val="none"/><w:insideV w:val="none"/>'
        text_paras = [
            docx_para([docx_run(spec.entity, bold=True, size_pt=FONT_SIZES["compact_entity"], color=COLORS["muted"])], space_after=20),
            docx_para([docx_run(spec.title, bold=True, size_pt=FONT_SIZES["compact_title"], color=COLORS["navy"])], space_after=20),
            docx_para([docx_run(spec.subtitle, bold=True, size_pt=FONT_SIZES["compact_subtitle"], color=COLORS["muted"])], space_after=60),
        ]
        if has_logo:
            logo_col_w = 1100
            txt_col_w = CONTENT_WIDTH_TWIPS - logo_col_w
            hdr_row = (
                "<w:tr>"
                + docx_cell([docx_para([_docx_logo_drawing(spec.logo_bytes, 508000)], space_after=40)], logo_col_w, v_align="center", no_pad=True, borders_xml=navy_bdr)
                + docx_cell(text_paras, txt_col_w, v_align="center", no_pad=True, borders_xml=navy_bdr)
                + "</w:tr>"
            )
            hdr_grid = f'<w:gridCol w:w="{logo_col_w}"/><w:gridCol w:w="{txt_col_w}"/>'
        else:
            hdr_row = "<w:tr>" + docx_cell(text_paras, CONTENT_WIDTH_TWIPS, v_align="center", no_pad=True, borders_xml=navy_bdr) + "</w:tr>"
            hdr_grid = f'<w:gridCol w:w="{CONTENT_WIDTH_TWIPS}"/>'
        body_parts.append(
            "<w:tbl><w:tblPr>"
            f'<w:tblW w:w="{CONTENT_WIDTH_TWIPS}" w:type="dxa"/><w:tblLayout w:type="fixed"/>'
            f"<w:tblBorders>{no_bdrs}</w:tblBorders></w:tblPr>"
            f"<w:tblGrid>{hdr_grid}</w:tblGrid>{hdr_row}</w:tbl>"
        )
        body_parts.append(docx_para([], space_after=80))

    if not spec.sections:
        msg = spec.empty_message or "Nessun evento presente nel periodo."
        body_parts.append(docx_para(
            [docx_run(msg, italic=True, size_pt=10.5, color=COLORS["muted"])],
            align="center",
            space_before=360,
            space_after=120,
            page_break_before=spec.cover_page,
        ))
    else:
        for s_idx, section in enumerate(spec.sections):
            col_widths = docx_col_widths(section.col_ratios)
            num_cols = len(col_widths)
            if (s_idx == 0 and spec.cover_page) or (s_idx > 0 and section.page_break_before):
                body_parts.append(docx_para([], page_break_before=True, space_after=0))
            elif s_idx > 0:
                body_parts.append(docx_para([], space_before=140, space_after=40))

            rows_xml: list[str] = []
            # Riga banner mese / sezione (ripetuta su cambio pagina)
            banner_p = docx_para([docx_run(section.banner_text, bold=True, size_pt=FONT_SIZES["section_banner"], color=COLORS["navy"])], space_after=0)
            rows_xml.append(
                "<w:tr><w:trPr><w:tblHeader/><w:cantSplit/></w:trPr>"
                + docx_cell([banner_p], CONTENT_WIDTH_TWIPS, fill=COLORS["banner_bg"], grid_span=num_cols)
                + "</w:tr>"
            )
            # Riga intestazione colonne (ripetuta su cambio pagina)
            col_hdr_cells = "".join(
                docx_cell(
                    [docx_para([docx_run(h_lbl, bold=True, size_pt=FONT_SIZES["col_header"], color=COLORS["white"])], space_after=0)],
                    col_widths[i],
                    fill=COLORS["navy"],
                )
                for i, h_lbl in enumerate(section.col_headers)
            )
            rows_xml.append(f"<w:tr><w:trPr><w:tblHeader/><w:cantSplit/></w:trPr>{col_hdr_cells}</w:tr>")

            if section.extended_block:
                ext_paras = _cell_items_to_docx_paras(section.extended_block)
                rows_xml.append(
                    "<w:tr><w:trPr><w:cantSplit/></w:trPr>"
                    + docx_cell(ext_paras, CONTENT_WIDTH_TWIPS, fill=COLORS["ext_bg"], grid_span=num_cols)
                    + "</w:tr>"
                )

            if not section.rows and section.empty_row_text:
                rows_xml.append(
                    "<w:tr><w:trPr><w:cantSplit/></w:trPr>"
                    + docx_cell(
                        [docx_para([docx_run(section.empty_row_text, italic=True, size_pt=8.5, color=COLORS["muted"])], align="center", space_after=0)],
                        CONTENT_WIDTH_TWIPS,
                        grid_span=num_cols,
                    )
                    + "</w:tr>"
                )
            else:
                for row in section.rows:
                    row_cells = "".join(
                        docx_cell(
                            _cell_items_to_docx_paras(row.cells[i] if i < len(row.cells) else []),
                            col_widths[i],
                            fill=row.fill_hex,
                        )
                        for i in range(num_cols)
                    )
                    rows_xml.append(f"<w:tr><w:trPr><w:cantSplit/></w:trPr>{row_cells}</w:tr>")

            tbl_grid = "".join(f'<w:gridCol w:w="{w}"/>' for w in col_widths)
            b_outer = _clean_hex(COLORS["border_outer"])
            b_inner = _clean_hex(COLORS["border_inner"])
            body_parts.append(
                "<w:tbl><w:tblPr>"
                f'<w:tblW w:w="{CONTENT_WIDTH_TWIPS}" w:type="dxa"/>'
                '<w:tblLayout w:type="fixed"/>'
                "<w:tblBorders>"
                f'<w:top w:val="single" w:sz="6" w:space="0" w:color="{b_outer}"/>'
                f'<w:left w:val="single" w:sz="6" w:space="0" w:color="{b_outer}"/>'
                f'<w:bottom w:val="single" w:sz="6" w:space="0" w:color="{b_outer}"/>'
                f'<w:right w:val="single" w:sz="6" w:space="0" w:color="{b_outer}"/>'
                f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{b_inner}"/>'
                f'<w:insideV w:val="single" w:sz="4" w:space="0" w:color="{b_inner}"/>'
                "</w:tblBorders></w:tblPr>"
                f"<w:tblGrid>{tbl_grid}</w:tblGrid>"
                + "".join(rows_xml)
                + "</w:tbl>"
            )

    title_pg = "<w:titlePg/>" if spec.cover_page else ""
    document_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing">'
        "<w:body>"
        + "".join(body_parts)
        + "<w:sectPr>"
        '<w:footerReference w:type="default" r:id="rIdFooter"/>'
        f'<w:pgSz w:w="{PAGE_WIDTH_TWIPS}" w:h="{PAGE_HEIGHT_TWIPS}"/>'
        f'<w:pgMar w:top="{MARGIN_TOP_TWIPS}" w:right="{MARGIN_RIGHT_TWIPS}" w:bottom="{MARGIN_BOTTOM_TWIPS}" w:left="{MARGIN_LEFT_TWIPS}" w:header="360" w:footer="360" w:gutter="0"/>'
        f"{title_pg}"
        "</w:sectPr></w:body></w:document>"
    )

    settings_override = (
        '<Override PartName="/word/settings.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/>'
        if spec.protect_readonly
        else ""
    )
    png_default = '<Default Extension="png" ContentType="image/png"/>' if has_logo else ""
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        f"{png_default}"
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '<Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/>'
        f"{settings_override}"
        "</Types>"
    )
    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        "</Relationships>"
    )
    doc_rels_items = [
        '<Relationship Id="rIdFooter" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer1.xml"/>'
    ]
    if has_logo:
        doc_rels_items.append(
            '<Relationship Id="rIdLogo" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/comune_salo_logo.png"/>'
        )
    if spec.protect_readonly:
        doc_rels_items.append(
            '<Relationship Id="rIdSettings" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/settings" Target="settings.xml"/>'
        )
    doc_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{"".join(doc_rels_items)}</Relationships>'
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types.encode("utf-8"))
        zf.writestr("_rels/.rels", root_rels.encode("utf-8"))
        zf.writestr("word/document.xml", document_xml.encode("utf-8"))
        zf.writestr("word/footer1.xml", _docx_footer_xml(spec).encode("utf-8"))
        zf.writestr("word/_rels/document.xml.rels", doc_rels.encode("utf-8"))
        if has_logo:
            zf.writestr("word/media/comune_salo_logo.png", spec.logo_bytes)
        if spec.protect_readonly:
            settings_xml = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<w:settings xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                '<w:documentProtection w:edit="readOnly" w:enforcement="1"/>'
                "</w:settings>"
            )
            zf.writestr("word/settings.xml", settings_xml.encode("utf-8"))
    return buf.getvalue()
