"""Statistiche calendario in sola lettura e generatori di report personalizzati (PDF A4 verticale, DOCX, XLSX)."""
from __future__ import annotations

import datetime as dt
import io
import json
import re
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

import calendar_export_layout as cel
import calendar_tools

MONTHS_SHORT_IT = (
    "", "Gen", "Feb", "Mar", "Apr", "Mag", "Giu",
    "Lug", "Ago", "Set", "Ott", "Nov", "Dic",
)

WEEKDAYS_FULL_IT = (
    "Lunedì", "Martedì", "Mercoledì", "Giovedì", "Venerdì", "Sabato", "Domenica",
)

REPORT_FORMATS = ("pdf", "docx", "xlsx")
REPORT_SECTION_KEYS = ("kpi", "monthly_charts", "by_space", "by_category", "event_list")
REPORT_MIME = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


def _read_spaces_readonly(root: Path) -> list[dict[str, Any]]:
    """Legge e normalizza l'anagrafica sale in memoria senza MAI scrivere su disco."""
    sp_path = calendar_tools._data_dir(root) / calendar_tools.SPACES_FILE
    if sp_path.is_file():
        try:
            raw = json.loads(sp_path.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                cleaned = [s for s in (calendar_tools._normalize_space(x) for x in raw) if s]
                if cleaned:
                    migrated, _changed = calendar_tools._migrate_legacy_spaces(cleaned)
                    return migrated
        except Exception:
            pass
    return [dict(s) for s in calendar_tools.DEFAULT_SPACES]


def _read_meta_readonly(root: Path, cfg: dict[str, Any]) -> dict[str, Any]:
    """Legge meta.json in sola lettura con fallback dai parametri locali configurati."""
    defaults = {
        "entityName": cfg.get("entityName") or "Città di Salò",
        "title": cfg.get("docTitle") or "CALENDARIO EVENTI",
        "subtitle": cfg.get("docSubtitle") or "",
        "banner": cfg.get("docBanner") or "",
        "lastUpdated": "",
        "lastExported": "",
    }
    meta_path = calendar_tools._data_dir(root) / calendar_tools.META_FILE
    if meta_path.is_file():
        try:
            raw = json.loads(meta_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                merged = dict(defaults)
                for k in defaults:
                    if raw.get(k) is not None and str(raw.get(k)).strip():
                        merged[k] = str(raw[k]).strip()
                return merged
        except Exception:
            pass
    return defaults


def read_calendar_stats_snapshot() -> dict[str, Any]:
    """Restituisce uno snapshot completo in sola lettura per la dashboard Statistiche."""
    cfg = calendar_tools.get_calendar_config()
    root_str = str(cfg.get("rootDir") or "").strip()
    if not root_str:
        return {
            "configured": False,
            "exists": False,
            "writable": False,
            "config": cfg,
            "dataDir": "",
            "events": [],
            "spaces": [dict(s) for s in calendar_tools.DEFAULT_SPACES],
            "meta": {
                "entityName": cfg.get("entityName") or "Città di Salò",
                "title": cfg.get("docTitle") or "CALENDARIO EVENTI",
                "subtitle": cfg.get("docSubtitle") or "",
                "banner": cfg.get("docBanner") or "",
                "lastUpdated": "",
                "lastExported": "",
            },
        }
    root = Path(root_str)
    exists = root.is_dir()
    if not exists:
        return {
            "configured": True,
            "exists": False,
            "writable": False,
            "config": cfg,
            "dataDir": str(calendar_tools._data_dir(root)),
            "events": [],
            "spaces": [dict(s) for s in calendar_tools.DEFAULT_SPACES],
            "meta": _read_meta_readonly(root, cfg),
        }
    spaces = _read_spaces_readonly(root)
    events = calendar_tools.load_events(root, spaces)
    meta = _read_meta_readonly(root, cfg)
    return {
        "configured": True,
        "exists": True,
        "writable": False,
        "config": cfg,
        "dataDir": str(calendar_tools._data_dir(root)),
        "events": events,
        "spaces": spaces,
        "meta": meta,
    }


def _is_event_anc(ev: dict[str, Any]) -> bool:
    return bool(ev.get("ancRequested")) or ("anc" in str(ev.get("serviceNote") or "").lower())


def _pct(part: int, total: int) -> float:
    return round((part / total) * 100.0, 1) if total > 0 else 0.0


def _pct_str(part: int, total: int) -> str:
    return f"{_pct(part, total):.1f}%".replace(".", ",")


def _parse_iso_safe(raw: Any) -> dt.date | None:
    val = str(raw or "").strip()[:10]
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", val):
        return None
    try:
        return dt.date.fromisoformat(val)
    except ValueError:
        return None


def _month_diff_inclusive(start_d: dt.date, end_d: dt.date) -> int:
    if end_d < start_d:
        return 1
    return max(1, (end_d.year - start_d.year) * 12 + (end_d.month - start_d.month) + 1)


def _iter_month_keys(start_d: dt.date, end_d: dt.date) -> list[str]:
    keys: list[str] = []
    y, m = start_d.year, start_d.month
    while (y, m) <= (end_d.year, end_d.month):
        keys.append(f"{y:04d}-{m:02d}")
        m += 1
        if m > 12:
            m = 1
            y += 1
        if len(keys) >= 60:
            break
    return keys


def compute_stats_summary(
    events: list[dict[str, Any]],
    spaces: list[dict[str, Any]],
    *,
    date_from: str = "",
    date_to: str = "",
) -> dict[str, Any]:
    """Calcola tutte le aggregazioni statistiche senza divisioni per zero."""
    total = len(events)
    confirmed = sum(1 for e in events if e.get("status") == "confermato")
    pending = sum(1 for e in events if e.get("status") == "da_confermare")
    cancelled = sum(1 for e in events if e.get("status") == "annullato")
    anc_count = sum(1 for e in events if _is_event_anc(e))
    anc_notified = sum(1 for e in events if _is_event_anc(e) and e.get("ancNotified"))
    anc_pending = max(0, anc_count - anc_notified)

    space_color_map: dict[str, str] = {}
    for sp in spaces:
        nm = str(sp.get("name") or "").strip().lower()
        if nm:
            space_color_map[nm] = str(sp.get("color") or "#cbd5e1")

    clamp_from = _parse_iso_safe(date_from)
    clamp_to = _parse_iso_safe(date_to)

    occupied_dates: set[str] = set()
    event_start_dates: list[dt.date] = []
    month_counts: dict[str, dict[str, int]] = {}
    wd_counts: dict[int, dict[str, int]] = {i: {"count": 0, "anc": 0} for i in range(7)}
    space_agg: dict[str, dict[str, Any]] = {}
    cat_agg: dict[str, dict[str, int]] = {}
    nat_agg: dict[str, dict[str, int]] = {}
    vis_counts = {"pubblico": 0, "uso_interno": 0}

    for ev in events:
        is_anc = _is_event_anc(ev)
        is_conf = ev.get("status") == "confermato"

        sd = _parse_iso_safe(ev.get("startDate"))
        ed = _parse_iso_safe(ev.get("endDate")) or sd
        if sd is not None:
            event_start_dates.append(sd)
            mk = f"{sd.year:04d}-{sd.month:02d}"
            bucket = month_counts.setdefault(mk, {"count": 0, "anc": 0})
            bucket["count"] += 1
            if is_anc:
                bucket["anc"] += 1

            wd = sd.weekday()
            wd_counts[wd]["count"] += 1
            if is_anc:
                wd_counts[wd]["anc"] += 1

            eff_start = max(sd, clamp_from) if clamp_from else sd
            eff_end = min(ed or sd, clamp_to) if clamp_to else (ed or sd)
            if eff_end >= eff_start:
                span_days = min(366, (eff_end - eff_start).days + 1)
                for offset in range(span_days):
                    occupied_dates.add((eff_start + dt.timedelta(days=offset)).isoformat())

        ev_spaces = calendar_tools.get_event_spaces(ev) or ["(Non specificato)"]
        for idx_sp, sp_name in enumerate(ev_spaces):
            sp_col = space_color_map.get(sp_name.lower()) or (str(ev.get("spaceColor") or "") if idx_sp == 0 else "") or "#cbd5e1"
            sp_entry = space_agg.setdefault(
                sp_name,
                {
                    "name": sp_name,
                    "color": sp_col,
                    "count": 0,
                    "anc_count": 0,
                    "confirmed_count": 0,
                },
            )
            sp_entry["count"] += 1
            if is_anc:
                sp_entry["anc_count"] += 1
            if is_conf:
                sp_entry["confirmed_count"] += 1

        cat_key = str(ev.get("category") or "evento").strip() or "evento"
        c_entry = cat_agg.setdefault(cat_key, {"count": 0, "anc": 0, "confirmed": 0})
        c_entry["count"] += 1
        if is_anc:
            c_entry["anc"] += 1
        if is_conf:
            c_entry["confirmed"] += 1

        nat_key = str(ev.get("nature") or "comunale").strip() or "comunale"
        n_entry = nat_agg.setdefault(nat_key, {"count": 0, "anc": 0})
        n_entry["count"] += 1
        if is_anc:
            n_entry["anc"] += 1

        vis = str(ev.get("visibility") or "pubblico").strip()
        if vis == "privato":
            vis_counts["uso_interno"] += 1
        else:
            vis_counts["pubblico"] += 1

    by_space = sorted(
        (
            {
                **row,
                "pct": _pct(row["count"], total),
            }
            for row in space_agg.values()
        ),
        key=lambda r: (-r["count"], r["name"].lower()),
    )
    top_space = (
        {"name": by_space[0]["name"], "count": by_space[0]["count"], "pct": by_space[0]["pct"]}
        if by_space
        else None
    )

    if clamp_from and clamp_to and clamp_to >= clamp_from:
        span_months = _month_diff_inclusive(clamp_from, clamp_to)
        m_keys = (
            _iter_month_keys(clamp_from, clamp_to)
            if span_months <= 36
            else sorted(month_counts.keys())
        )
    elif event_start_dates:
        min_d, max_d = min(event_start_dates), max(event_start_dates)
        span_months = _month_diff_inclusive(min_d, max_d)
        m_keys = _iter_month_keys(min_d, max_d) if span_months <= 36 else sorted(month_counts.keys())
    else:
        span_months = 1
        m_keys = []

    monthly: list[dict[str, Any]] = []
    for mk in m_keys:
        yy, mm = int(mk[:4]), int(mk[5:7])
        cnt = month_counts.get(mk, {}).get("count", 0)
        anc_m = month_counts.get(mk, {}).get("anc", 0)
        monthly.append({
            "key": mk,
            "label": f"{MONTHS_SHORT_IT[mm]} {yy}",
            "count": cnt,
            "pct": _pct(cnt, total),
            "anc_count": anc_m,
        })

    max_wd = max((v["count"] for v in wd_counts.values()), default=0)
    weekdays = [
        {
            "index": i,
            "label": WEEKDAYS_FULL_IT[i],
            "count": wd_counts[i]["count"],
            "pct": _pct(wd_counts[i]["count"], total),
            "anc_count": wd_counts[i]["anc"],
            "is_peak": max_wd > 0 and wd_counts[i]["count"] == max_wd,
        }
        for i in range(7)
    ]

    by_category = sorted(
        (
            {
                "key": k,
                "label": calendar_tools.CATEGORY_LABELS.get(k, k.capitalize()),
                "count": v["count"],
                "pct": _pct(v["count"], total),
                "anc_count": v["anc"],
                "confirmed_count": v["confirmed"],
            }
            for k, v in cat_agg.items()
        ),
        key=lambda r: (-r["count"], r["label"].lower()),
    )

    by_nature = sorted(
        (
            {
                "key": k,
                "label": calendar_tools.NATURE_LABELS.get(k, k.capitalize()),
                "count": v["count"],
                "pct": _pct(v["count"], total),
                "anc_count": v["anc"],
            }
            for k, v in nat_agg.items()
        ),
        key=lambda r: (-r["count"], r["label"].lower()),
    )

    by_visibility = [
        {"key": "pubblico", "label": "Pubblico (Aperto al pubblico)", "count": vis_counts["pubblico"], "pct": _pct(vis_counts["pubblico"], total)},
        {"key": "uso_interno", "label": "Uso interno (Privato / Chiuso)", "count": vis_counts["uso_interno"], "pct": _pct(vis_counts["uso_interno"], total)},
        {"key": "anc", "label": "Con presidio ANC", "count": anc_count, "pct": _pct(anc_count, total)},
    ]

    active_months = sum(1 for v in month_counts.values() if v["count"] > 0)
    avg_per_month = round(total / span_months, 1) if total > 0 else 0.0

    return {
        "total": total,
        "confirmed": confirmed,
        "pending": pending,
        "cancelled": cancelled,
        "anc_count": anc_count,
        "anc_pct": _pct(anc_count, total),
        "anc_notified": anc_notified,
        "anc_pending": anc_pending,
        "top_space": top_space,
        "occupied_days": len(occupied_dates),
        "active_months": active_months,
        "span_months": span_months,
        "avg_per_month": avg_per_month,
        "monthly": monthly,
        "weekdays": weekdays,
        "by_space": by_space,
        "by_category": by_category,
        "by_nature": by_nature,
        "by_visibility": by_visibility,
    }


def _safe_filename_slug(title: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(title or "").strip()).strip("_")
    return (clean[:48] or "Report_Statistiche").lower()


def _format_date_it(iso: str) -> str:
    parts = str(iso or "").strip().split("-")
    if len(parts) == 3 and all(parts):
        return f"{parts[2]}/{parts[1]}/{parts[0]}"
    return str(iso or "")


def _build_report_doc_spec(
    events: list[dict[str, Any]],
    summary: dict[str, Any],
    meta: dict[str, Any],
    *,
    title: str,
    sections_cfg: dict[str, bool],
    filter_summary: dict[str, Any],
) -> cel.DocumentSpec:
    C = cel.COLORS
    FS = cel.FONT_SIZES
    total = summary["total"]
    period_lbl = str(filter_summary.get("periodLabel") or "Tutto lo storico").strip()
    criteria_lbl = str(filter_summary.get("criteriaText") or "").strip()
    generated_str = dt.datetime.now().strftime("%d/%m/%Y %H:%M")

    subtitle_parts = [f"Periodo: {period_lbl}"]
    if criteria_lbl:
        subtitle_parts.append(criteria_lbl)
    subtitle_parts.append(f"Generato il {generated_str}")
    subtitle = " · ".join(subtitle_parts)

    sections: list[cel.TableSpec] = []

    if sections_cfg.get("kpi"):
        top_sp = summary["top_space"]
        top_sp_val = f"{top_sp['name']} ({top_sp['count']})" if top_sp else "Nessuno spazio"
        top_sp_quota = _pct_str(top_sp["count"], total) if top_sp else "0,0%"
        kpi_rows = [
            cel.RowSpec(
                cells=[
                    [cel.TextItem("Totale eventi filtrati", bold=True, color=C["text"], size_pt=8.5, space_after=0.0)],
                    [cel.TextItem(str(total), bold=True, color=C["navy"], size_pt=9.5, space_after=0.0, align="right")],
                    [cel.TextItem(f"Confermati: {summary['confirmed']} · Da confermare: {summary['pending']} · Annullati: {summary['cancelled']}", color=C["text_sec"], size_pt=8.2, space_after=0.0)],
                    [cel.TextItem("100,0%" if total > 0 else "0,0%", bold=True, color=C["muted"], size_pt=8.5, space_after=0.0, align="right")],
                ],
                fill_hex=None,
            ),
            cel.RowSpec(
                cells=[
                    [cel.TextItem("Eventi con presidio ANC", bold=True, color=C["text"], size_pt=8.5, space_after=0.0)],
                    [cel.TextItem(str(summary["anc_count"]), bold=True, color=C["navy"], size_pt=9.5, space_after=0.0, align="right")],
                    [cel.TextItem(f"Notificati: {summary['anc_notified']} · Da notificare: {summary['anc_pending']}", color=C["text_sec"], size_pt=8.2, space_after=0.0)],
                    [cel.TextItem(_pct_str(summary["anc_count"], total), bold=True, color=C["navy"], size_pt=8.5, space_after=0.0, align="right")],
                ],
                fill_hex=C["zebra_bg"],
            ),
            cel.RowSpec(
                cells=[
                    [cel.TextItem("Spazio più utilizzato", bold=True, color=C["text"], size_pt=8.5, space_after=0.0)],
                    [cel.TextItem(top_sp_val, bold=True, color=C["navy"], size_pt=8.8, space_after=0.0, align="right")],
                    [cel.TextItem("Sala o luogo con maggior numero di eventi nel periodo", color=C["text_sec"], size_pt=8.2, space_after=0.0)],
                    [cel.TextItem(top_sp_quota, bold=True, color=C["muted"], size_pt=8.5, space_after=0.0, align="right")],
                ],
                fill_hex=None,
            ),
            cel.RowSpec(
                cells=[
                    [cel.TextItem("Media eventi / mese", bold=True, color=C["text"], size_pt=8.5, space_after=0.0)],
                    [cel.TextItem(f"{summary['avg_per_month']:.1f}".replace(".", ","), bold=True, color=C["navy"], size_pt=9.5, space_after=0.0, align="right")],
                    [cel.TextItem(f"Giorni occupati: {summary['occupied_days']} · Mesi attivi: {summary['active_months']} su {summary['span_months']}", color=C["text_sec"], size_pt=8.2, space_after=0.0)],
                    [cel.TextItem("-", color=C["muted"], size_pt=8.5, space_after=0.0, align="right")],
                ],
                fill_hex=C["zebra_bg"],
            ),
        ]
        sections.append(cel.TableSpec(
            banner_text="1. INDICATORI CHIAVE (KPI SINTETICI)",
            col_headers=["Indicatore", "Valore", "Dettaglio", "Quota"],
            col_ratios=(0.27, 0.21, 0.41, 0.11),
            rows=kpi_rows,
        ))

    if sections_cfg.get("monthly_charts"):
        monthly_rows: list[cel.RowSpec] = []
        for idx, m in enumerate(summary["monthly"]):
            fill = C["zebra_bg"] if idx % 2 == 1 else None
            monthly_rows.append(cel.RowSpec(
                cells=[
                    [cel.TextItem(m["label"], bold=True, color=C["text"], size_pt=8.5, space_after=0.0)],
                    [cel.TextItem(str(m["count"]), bold=True, color=C["navy"], size_pt=8.5, space_after=0.0, align="right")],
                    [cel.TextItem(_pct_str(m["count"], total), color=C["text_sec"], size_pt=8.5, space_after=0.0, align="right")],
                    [cel.TextItem(str(m["anc_count"]), color=C["text_sec"], size_pt=8.5, space_after=0.0, align="right")],
                ],
                fill_hex=fill,
            ))
        sections.append(cel.TableSpec(
            banner_text="2A. ANDAMENTO MENSILE DEGLI EVENTI",
            col_headers=["Mese", "Eventi", "% sul totale", "Con presidio ANC"],
            col_ratios=(0.38, 0.20, 0.21, 0.21),
            rows=monthly_rows,
            empty_row_text="Nessun dato mensile disponibile per i filtri selezionati.",
        ))

        wd_rows: list[cel.RowSpec] = []
        for idx, wd in enumerate(summary["weekdays"]):
            fill = C["zebra_bg"] if idx % 2 == 1 else None
            note_items: list[cel.CellItem] = (
                [cel.BadgeItem("PICCO", bg_hex=C["badge_open"], fg_hex=C["white"], size_pt=7.5, space_after=0.0)]
                if wd["is_peak"]
                else [cel.TextItem("-", color=C["muted"], size_pt=8.2, space_after=0.0)]
            )
            wd_rows.append(cel.RowSpec(
                cells=[
                    [cel.TextItem(wd["label"], bold=True, color=C["text"], size_pt=8.5, space_after=0.0)],
                    [cel.TextItem(str(wd["count"]), bold=True, color=C["navy"], size_pt=8.5, space_after=0.0, align="right")],
                    [cel.TextItem(_pct_str(wd["count"], total), color=C["text_sec"], size_pt=8.5, space_after=0.0, align="right")],
                    [cel.TextItem(str(wd["anc_count"]), color=C["text_sec"], size_pt=8.5, space_after=0.0, align="right")],
                    note_items,
                ],
                fill_hex=fill,
            ))
        sections.append(cel.TableSpec(
            banner_text="2B. UTILIZZO PER GIORNO DELLA SETTIMANA (LUNEDI - DOMENICA)",
            col_headers=["Giorno", "Eventi", "% sul totale", "Eventi ANC", "Livello"],
            col_ratios=(0.32, 0.16, 0.18, 0.16, 0.18),
            rows=wd_rows,
        ))

    if sections_cfg.get("by_space"):
        sp_rows: list[cel.RowSpec] = []
        for idx, sp in enumerate(summary["by_space"]):
            fill = C["zebra_bg"] if idx % 2 == 1 else None
            sp_rows.append(cel.RowSpec(
                cells=[
                    [cel.TextItem(sp["name"], bold=True, color=C["text"], size_pt=8.5, space_after=0.0)],
                    [cel.TextItem(str(sp["count"]), bold=True, color=C["navy"], size_pt=8.5, space_after=0.0, align="right")],
                    [cel.TextItem(_pct_str(sp["count"], total), color=C["text_sec"], size_pt=8.5, space_after=0.0, align="right")],
                    [cel.TextItem(str(sp["anc_count"]), color=C["text_sec"], size_pt=8.5, space_after=0.0, align="right")],
                    [cel.TextItem(str(sp["confirmed_count"]), color=C["text_sec"], size_pt=8.5, space_after=0.0, align="right")],
                ],
                fill_hex=fill,
            ))
        if sp_rows:
            sp_rows.append(cel.RowSpec(
                cells=[
                    [cel.TextItem("TOTALE COMPLESSIVO", bold=True, color=C["navy"], size_pt=8.5, space_after=0.0)],
                    [cel.TextItem(str(total), bold=True, color=C["navy"], size_pt=8.5, space_after=0.0, align="right")],
                    [cel.TextItem("100,0%", bold=True, color=C["navy"], size_pt=8.5, space_after=0.0, align="right")],
                    [cel.TextItem(str(summary["anc_count"]), bold=True, color=C["navy"], size_pt=8.5, space_after=0.0, align="right")],
                    [cel.TextItem(str(summary["confirmed"]), bold=True, color=C["navy"], size_pt=8.5, space_after=0.0, align="right")],
                ],
                fill_hex=C["ext_bg"],
            ))
        sections.append(cel.TableSpec(
            banner_text="3. RIEPILOGO PER SPAZIO / SALA",
            col_headers=["Spazio / Sala", "Eventi", "% sul totale", "Eventi ANC", "Confermati"],
            col_ratios=(0.44, 0.13, 0.15, 0.14, 0.14),
            rows=sp_rows,
            empty_row_text="Nessuno spazio registrato per i filtri selezionati.",
        ))

    if sections_cfg.get("by_category"):
        cat_rows: list[cel.RowSpec] = []
        for idx, cat in enumerate(summary["by_category"]):
            fill = C["zebra_bg"] if idx % 2 == 1 else None
            cat_rows.append(cel.RowSpec(
                cells=[
                    [cel.TextItem(cat["label"], bold=True, color=C["text"], size_pt=8.5, space_after=0.0)],
                    [cel.TextItem(str(cat["count"]), bold=True, color=C["navy"], size_pt=8.5, space_after=0.0, align="right")],
                    [cel.TextItem(_pct_str(cat["count"], total), color=C["text_sec"], size_pt=8.5, space_after=0.0, align="right")],
                    [cel.TextItem(str(cat["anc_count"]), color=C["text_sec"], size_pt=8.5, space_after=0.0, align="right")],
                    [cel.TextItem(str(cat["confirmed_count"]), color=C["text_sec"], size_pt=8.5, space_after=0.0, align="right")],
                ],
                fill_hex=fill,
            ))
        sections.append(cel.TableSpec(
            banner_text="4A. RIPARTIZIONE PER TIPOLOGIA",
            col_headers=["Tipologia", "Eventi", "% sul totale", "Eventi ANC", "Confermati"],
            col_ratios=(0.44, 0.13, 0.15, 0.14, 0.14),
            rows=cat_rows,
            empty_row_text="Nessuna tipologia presente per i filtri selezionati.",
        ))

        dim_rows: list[cel.RowSpec] = []
        for nat in summary["by_nature"]:
            dim_rows.append(cel.RowSpec(
                cells=[
                    [cel.TextItem("Inquadramento", bold=True, color=C["muted"], size_pt=8.2, space_after=0.0)],
                    [cel.TextItem(nat["label"], bold=True, color=C["text"], size_pt=8.5, space_after=0.0)],
                    [cel.TextItem(str(nat["count"]), bold=True, color=C["navy"], size_pt=8.5, space_after=0.0, align="right")],
                    [cel.TextItem(_pct_str(nat["count"], total), color=C["text_sec"], size_pt=8.5, space_after=0.0, align="right")],
                ],
                fill_hex=None,
            ))
        for vis in summary["by_visibility"]:
            dim_rows.append(cel.RowSpec(
                cells=[
                    [cel.TextItem("Visibilità / ANC", bold=True, color=C["muted"], size_pt=8.2, space_after=0.0)],
                    [cel.TextItem(vis["label"], bold=True, color=C["text"], size_pt=8.5, space_after=0.0)],
                    [cel.TextItem(str(vis["count"]), bold=True, color=C["navy"], size_pt=8.5, space_after=0.0, align="right")],
                    [cel.TextItem(_pct_str(vis["count"], total), color=C["text_sec"], size_pt=8.5, space_after=0.0, align="right")],
                ],
                fill_hex=C["zebra_bg"],
            ))
        sections.append(cel.TableSpec(
            banner_text="4B. INQUADRAMENTO E VISIBILITA",
            col_headers=["Dimensione", "Voce", "Eventi", "% sul totale"],
            col_ratios=(0.24, 0.46, 0.14, 0.16),
            rows=dim_rows,
        ))

    if sections_cfg.get("event_list"):
        ev_rows: list[cel.RowSpec] = []
        for idx, ev in enumerate(events):
            sd_it = _format_date_it(ev.get("startDate", ""))
            ed_it = _format_date_it(ev.get("endDate", "") or ev.get("startDate", ""))
            date_lbl = sd_it if sd_it == ed_it else f"{sd_it} - {ed_it}"
            st_t = str(ev.get("startTime") or "").strip()
            en_t = str(ev.get("endTime") or "").strip()
            time_lbl = f"{st_t} - {en_t}" if (st_t and en_t) else (f"Dalle {st_t}" if st_t else "-")

            c_title: list[cel.CellItem] = [
                cel.TextItem(str(ev.get("title") or "(Senza titolo)"), bold=True, color=C["text"], size_pt=8.6, space_after=1.5),
            ]
            if ev.get("organizer"):
                c_title.append(cel.TextItem(f"Org: {ev['organizer']}", color=C["muted"], size_pt=7.8, space_after=0.0))

            cat_lbl = calendar_tools.CATEGORY_SHORT_LABELS.get(str(ev.get("category") or "evento"), str(ev.get("category") or ""))
            nat_lbl = calendar_tools.NATURE_SHORT_LABELS.get(str(ev.get("nature") or "comunale"), str(ev.get("nature") or ""))
            st_lbl = calendar_tools.STATUS_LABELS.get(str(ev.get("status") or "confermato"), str(ev.get("status") or ""))
            vis_lbl = "Uso interno" if ev.get("visibility") == "privato" else "Pubblico"

            c_meta: list[cel.CellItem] = [
                cel.TextItem(f"{cat_lbl} · {nat_lbl}", bold=True, color=C["text_sec"], size_pt=8.0, space_after=1.5),
                cel.TextItem(f"{vis_lbl} · {st_lbl}", color=C["muted"], size_pt=7.8, space_after=0.0),
            ]

            anc_req, anc_note = calendar_tools._event_anc_info(ev)
            c_anc: list[cel.CellItem] = []
            if anc_req:
                c_anc.append(cel.BadgeItem("ANC", bg_hex=C["navy"], fg_hex=C["white"], size_pt=7.4, space_after=1.5 if anc_note else 0.0))
                if anc_note:
                    c_anc.append(cel.TextItem(anc_note, color=C["navy"], size_pt=7.6, space_after=0.0))
            else:
                c_anc.append(cel.TextItem("-", color=C["muted"], size_pt=8.0, space_after=0.0, align="center"))

            row_fill = C["draft_bg"] if ev.get("status") == "da_confermare" else (C["zebra_bg"] if idx % 2 == 1 else None)
            ev_rows.append(cel.RowSpec(
                cells=[
                    [cel.TextItem(date_lbl, bold=True, color=C["text"], size_pt=8.0, space_after=0.0)],
                    [cel.TextItem(time_lbl, color=C["text_sec"], size_pt=8.0, space_after=0.0)],
                    c_title,
                    [cel.TextItem(str(ev.get("space") or "-"), bold=True, color=C["text"], size_pt=8.0, space_after=0.0)],
                    c_meta,
                    c_anc,
                ],
                fill_hex=row_fill,
            ))

        sections.append(cel.TableSpec(
            banner_text=f"5. ELENCO DETTAGLIATO EVENTI FILTRATI ({len(events)})",
            col_headers=["Data", "Orario", "Evento", "Spazio", "Tipologia / Stato", "ANC"],
            col_ratios=(0.14, 0.11, 0.30, 0.18, 0.17, 0.10),
            rows=ev_rows,
            empty_row_text="Nessun evento corrisponde ai filtri selezionati.",
        ))

    return cel.DocumentSpec(
        entity=str(meta.get("entityName") or "Città di Salò"),
        title=title,
        subtitle=subtitle,
        footer_label="Report Statistiche Calendario",
        banner="",
        updated_str=generated_str,
        logo_bytes=calendar_tools._read_logo_bytes(),
        cover_page=False,
        sections=sections,
        empty_message="Nessuna sezione selezionata o nessun evento disponibile.",
    )


def _style_xlsx_sheet_header(ws: Any, headers: list[str], *, row_idx: int = 1) -> None:
    header_fill = PatternFill("solid", fgColor="1E3A8A")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    thin = Side(border_style="thin", color="94A3B8")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    for col_idx, h in enumerate(headers, start=1):
        c = ws.cell(row=row_idx, column=col_idx, value=h)
        c.fill = header_fill
        c.font = header_font
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = border
    ws.row_dimensions[row_idx].height = 24


def _build_stats_xlsx(
    events: list[dict[str, Any]],
    summary: dict[str, Any],
    meta: dict[str, Any],
    *,
    title: str,
    sections_cfg: dict[str, bool],
    filter_summary: dict[str, Any],
) -> bytes:
    wb = openpyxl.Workbook()
    default_ws = wb.active
    first_sheet_used = False

    def next_sheet(sheet_title: str) -> Any:
        nonlocal first_sheet_used
        if not first_sheet_used:
            first_sheet_used = True
            default_ws.title = sheet_title
            ws = default_ws
        else:
            ws = wb.create_sheet(sheet_title)
        ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE
        ws.page_setup.paperSize = ws.PAPERSIZE_A4
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        return ws

    thin = Side(border_style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    zebra_fill = PatternFill("solid", fgColor="F8FAFC")
    total_fill = PatternFill("solid", fgColor="EFF6FF")
    total = summary["total"]
    period_lbl = str(filter_summary.get("periodLabel") or "Tutto lo storico").strip()
    criteria_lbl = str(filter_summary.get("criteriaText") or "").strip()
    subtitle_line = f"{meta.get('entityName', 'Città di Salò')} — Periodo: {period_lbl}" + (f" · {criteria_lbl}" if criteria_lbl else "")

    def add_banner(ws: Any) -> None:
        ws.append([title])
        ws["A1"].font = Font(name="Calibri", size=14, bold=True, color="1E3A8A")
        ws.append([subtitle_line])
        ws["A2"].font = Font(name="Calibri", size=10, color="475569")
        ws.append([])

    def style_data_row(ws: Any, r_idx: int, ncols: int, *, is_zebra: bool = False, is_total: bool = False) -> None:
        for ci in range(1, ncols + 1):
            cell = ws.cell(row=r_idx, column=ci)
            cell.border = border
            cell.font = Font(name="Calibri", size=10.5, bold=(is_total or ci == 1), color="1E3A8A" if is_total else "0F172A")
            if is_total:
                cell.fill = total_fill
            elif is_zebra:
                cell.fill = zebra_fill
            cell.alignment = Alignment(horizontal="right" if ci > 1 and isinstance(cell.value, (int, float)) else "left", vertical="center", wrap_text=True)

    if sections_cfg.get("kpi"):
        ws = next_sheet("Riepilogo KPI")
        add_banner(ws)
        _style_xlsx_sheet_header(ws, ["Indicatore", "Valore", "Dettaglio", "Quota %"], row_idx=4)
        top_sp = summary["top_space"]
        rows = [
            ("Totale eventi", summary["total"], f"Confermati: {summary['confirmed']} · Da confermare: {summary['pending']} · Annullati: {summary['cancelled']}", 100.0 if total > 0 else 0.0),
            ("Eventi con presidio ANC", summary["anc_count"], f"Notificati: {summary['anc_notified']} · Da notificare: {summary['anc_pending']}", summary["anc_pct"]),
            ("Spazio più utilizzato", f"{top_sp['name']} ({top_sp['count']})" if top_sp else "Nessuno", "Spazio con più eventi nel periodo", top_sp["pct"] if top_sp else 0.0),
            ("Media eventi / mese", summary["avg_per_month"], f"Giorni occupati: {summary['occupied_days']} · Mesi attivi: {summary['active_months']}/{summary['span_months']}", "-"),
        ]
        for idx, r in enumerate(rows):
            ws.append(list(r))
            style_data_row(ws, ws.max_row, 4, is_zebra=idx % 2 == 1)
        for col, w in zip(("A", "B", "C", "D"), (30, 28, 48, 14)):
            ws.column_dimensions[col].width = w

    if sections_cfg.get("monthly_charts"):
        ws = next_sheet("Andamento Mensile")
        add_banner(ws)
        _style_xlsx_sheet_header(ws, ["Mese", "Eventi", "% sul totale", "Eventi ANC"], row_idx=4)
        for idx, m in enumerate(summary["monthly"]):
            ws.append([m["label"], m["count"], m["pct"], m["anc_count"]])
            style_data_row(ws, ws.max_row, 4, is_zebra=idx % 2 == 1)
        ws.append([])
        wd_hdr_row = ws.max_row + 1
        _style_xlsx_sheet_header(ws, ["Giorno settimana", "Eventi", "% sul totale", "Eventi ANC", "Picco"], row_idx=wd_hdr_row)
        for idx, wd in enumerate(summary["weekdays"]):
            ws.append([wd["label"], wd["count"], wd["pct"], wd["anc_count"], "PICCO" if wd["is_peak"] else ""])
            style_data_row(ws, ws.max_row, 5, is_zebra=idx % 2 == 1)
        for col, w in zip(("A", "B", "C", "D", "E"), (24, 14, 16, 16, 14)):
            ws.column_dimensions[col].width = w

    if sections_cfg.get("by_space"):
        ws = next_sheet("Per Spazio")
        add_banner(ws)
        _style_xlsx_sheet_header(ws, ["Spazio / Sala", "Eventi", "% sul totale", "Eventi ANC", "Confermati"], row_idx=4)
        for idx, sp in enumerate(summary["by_space"]):
            ws.append([sp["name"], sp["count"], sp["pct"], sp["anc_count"], sp["confirmed_count"]])
            style_data_row(ws, ws.max_row, 5, is_zebra=idx % 2 == 1)
        ws.append(["TOTALE", total, 100.0 if total > 0 else 0.0, summary["anc_count"], summary["confirmed"]])
        style_data_row(ws, ws.max_row, 5, is_total=True)
        for col, w in zip(("A", "B", "C", "D", "E"), (38, 14, 16, 16, 16)):
            ws.column_dimensions[col].width = w

    if sections_cfg.get("by_category"):
        ws = next_sheet("Per Tipologia")
        add_banner(ws)
        _style_xlsx_sheet_header(ws, ["Tipologia", "Eventi", "% sul totale", "Eventi ANC", "Confermati"], row_idx=4)
        for idx, cat in enumerate(summary["by_category"]):
            ws.append([cat["label"], cat["count"], cat["pct"], cat["anc_count"], cat["confirmed_count"]])
            style_data_row(ws, ws.max_row, 5, is_zebra=idx % 2 == 1)
        ws.append([])
        nat_hdr = ws.max_row + 1
        _style_xlsx_sheet_header(ws, ["Dimensione", "Voce", "Eventi", "% sul totale"], row_idx=nat_hdr)
        for idx, nat in enumerate(summary["by_nature"]):
            ws.append(["Inquadramento", nat["label"], nat["count"], nat["pct"]])
            style_data_row(ws, ws.max_row, 4, is_zebra=idx % 2 == 1)
        for idx, vis in enumerate(summary["by_visibility"]):
            ws.append(["Visibilità / ANC", vis["label"], vis["count"], vis["pct"]])
            style_data_row(ws, ws.max_row, 4, is_zebra=idx % 2 == 1)
        for col, w in zip(("A", "B", "C", "D", "E"), (34, 32, 16, 16, 16)):
            ws.column_dimensions[col].width = w

    if sections_cfg.get("event_list"):
        ws = next_sheet("Elenco Eventi")
        add_banner(ws)
        headers = [
            "Data inizio", "Data fine", "Orario", "Evento", "Spazio / Sala",
            "Tipologia", "Inquadramento", "Visibilità", "Stato", "ANC", "Organizzatore",
        ]
        _style_xlsx_sheet_header(ws, headers, row_idx=4)
        for idx, ev in enumerate(events):
            st_t = str(ev.get("startTime") or "").strip()
            en_t = str(ev.get("endTime") or "").strip()
            t_lbl = f"{st_t} - {en_t}" if (st_t and en_t) else (st_t or "-")
            anc_req, anc_note = calendar_tools._event_anc_info(ev)
            anc_val = (f"Sì — {anc_note}" if anc_note else "Sì") if anc_req else "No"
            ws.append([
                ev.get("startDate", ""),
                ev.get("endDate", "") or ev.get("startDate", ""),
                t_lbl,
                ev.get("title", ""),
                ev.get("space", ""),
                calendar_tools.CATEGORY_LABELS.get(str(ev.get("category") or "evento"), str(ev.get("category") or "")),
                calendar_tools.NATURE_LABELS.get(str(ev.get("nature") or "comunale"), str(ev.get("nature") or "")),
                calendar_tools.VISIBILITY_LABELS.get(str(ev.get("visibility") or "pubblico"), str(ev.get("visibility") or "")),
                calendar_tools.STATUS_LABELS.get(str(ev.get("status") or "confermato"), str(ev.get("status") or "")),
                anc_val,
                ev.get("organizer", ""),
            ])
            style_data_row(ws, ws.max_row, len(headers), is_zebra=idx % 2 == 1)
        widths = [13, 13, 15, 34, 28, 24, 22, 18, 15, 20, 24]
        for idx, w in enumerate(widths, start=1):
            ws.column_dimensions[get_column_letter(idx)].width = w

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_custom_stats_report(
    root: Path,
    *,
    title: str,
    fmt: str,
    sections: dict[str, bool] | None = None,
    event_ids: list[str] | None = None,
    filter_summary: dict[str, Any] | None = None,
) -> tuple[bytes, str, str]:
    """Genera un report statistiche personalizzato in PDF (A4 verticale), DOCX o XLSX in sola lettura."""
    norm_fmt = str(fmt or "").strip().lower().lstrip(".")
    if norm_fmt not in REPORT_FORMATS:
        raise ValueError(f"Formato report non supportato: {fmt}")

    clean_sections = {k: bool((sections or {}).get(k)) for k in REPORT_SECTION_KEYS}
    if not any(clean_sections.values()):
        raise ValueError("Seleziona almeno una sezione da includere nel report.")

    clean_title = str(title or "").strip() or "Report Statistiche Calendario"
    f_sum = dict(filter_summary or {})

    cfg = calendar_tools.get_calendar_config()
    spaces = _read_spaces_readonly(root)
    all_events = calendar_tools.load_events(root, spaces)
    meta = _read_meta_readonly(root, cfg)

    if event_ids is not None:
        wanted = {str(x) for x in event_ids}
        selected = [ev for ev in all_events if str(ev.get("id") or "") in wanted]
    else:
        selected = list(all_events)

    clean_events = calendar_tools._strip_audit_from_events(selected)
    clean_events.sort(key=lambda e: (str(e.get("startDate") or ""), str(e.get("startTime") or "99:99"), str(e.get("title") or "").lower()))

    summary = compute_stats_summary(
        clean_events,
        spaces,
        date_from=str(f_sum.get("dateFrom") or ""),
        date_to=str(f_sum.get("dateTo") or ""),
    )

    if norm_fmt == "xlsx":
        data = _build_stats_xlsx(
            clean_events,
            summary,
            meta,
            title=clean_title,
            sections_cfg=clean_sections,
            filter_summary=f_sum,
        )
    else:
        spec = _build_report_doc_spec(
            clean_events,
            summary,
            meta,
            title=clean_title,
            sections_cfg=clean_sections,
            filter_summary=f_sum,
        )
        if norm_fmt == "pdf":
            data = cel.render_pdf_document(spec)
        else:
            data = cel.render_docx_document(spec)

    prefix = str(cfg.get("filePrefix") or "Calendario_Eventi").strip() or "Calendario_Eventi"
    slug = _safe_filename_slug(clean_title)
    filename = f"{prefix}_statistiche_{slug}.{norm_fmt}"
    return data, filename, REPORT_MIME[norm_fmt]
