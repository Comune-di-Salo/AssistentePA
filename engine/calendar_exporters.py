"""Esportazione personalizzata degli eventi selezionati in formati strutturati (.ics/.ical/.vcs, .json, .xml, .csv)
e, tramite i generatori del calendario, .docx/.pdf/.xlsx. I formati strutturati sono rileggibili dall'importatore."""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
from typing import Any
from xml.sax.saxutils import escape as xml_escape

import calendar_tools

EXPORT_FIELDS = [
    "id", "title", "description", "startDate", "endDate", "startTime", "endTime", "openingTime", "space", "backupSpace",
    "category", "nature", "visibility", "tags", "organizer", "status", "ancRequested", "ancNotes", "serviceNote", "internalNotes",
]
STRUCTURED_FORMATS = ("ics", "ical", "vcs", "json", "xml", "csv")
DOCUMENT_FORMATS = ("docx", "pdf", "xlsx")
ALL_FORMATS = DOCUMENT_FORMATS + STRUCTURED_FORMATS
MIME = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "ics": "text/calendar; charset=utf-8",
    "ical": "text/calendar; charset=utf-8",
    "vcs": "text/x-vcalendar; charset=utf-8",
    "json": "application/json; charset=utf-8",
    "xml": "application/xml; charset=utf-8",
    "csv": "text/csv; charset=utf-8",
}


def _flat(ev: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k in EXPORT_FIELDS:
        v = ev.get(k, "")
        out[k] = v if isinstance(v, (list, bool)) else ("" if v is None else v)
    sp_list = ev.get("spaces")
    if isinstance(sp_list, list) and len(sp_list) > 1:
        out["spaces"] = list(sp_list)
    return out


def build_json(events: list[dict[str, Any]]) -> bytes:
    payload = {"app": "Assistente PA", "type": "calendar-events", "exportedAt": dt.datetime.now().isoformat(timespec="seconds"),
               "events": [_flat(e) for e in events]}
    return json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")


CSV_COLUMNS = [
    ("Data inizio", "startDate"), ("Data fine", "endDate"), ("Ora inizio", "startTime"), ("Ora fine", "endTime"),
    ("Apertura", "openingTime"), ("Evento", "title"), ("Descrizione", "description"), ("Luogo", "space"),
    ("Piano B", "backupSpace"), ("Tag", "tags"), ("Tipologia", "category"), ("Inquadramento", "nature"),
    ("Visibilita", "visibility"), ("ANC", "ancNotes"), ("Stato", "status"), ("Organizzatore", "organizer"),
    ("Note", "internalNotes"),
]


def build_csv(events: list[dict[str, Any]]) -> bytes:
    """CSV con intestazioni italiane riconosciute dall'importatore (separatore ';', UTF-8 con BOM per Excel)."""
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    w.writerow([h for h, _ in CSV_COLUMNS])
    for e in events:
        flat = _flat(e)
        row = []
        for _h, key in CSV_COLUMNS:
            v = flat.get(key, "")
            if key == "ancNotes" and flat.get("ancRequested") and not v:
                v = "ANC"
            row.append(", ".join(str(x) for x in v) if isinstance(v, list) else v)
        w.writerow(row)
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def build_xml(events: list[dict[str, Any]]) -> bytes:
    parts = ['<?xml version="1.0" encoding="UTF-8"?>', "<calendario>"]
    for e in events:
        parts.append("  <evento>")
        for k in EXPORT_FIELDS:
            v = _flat(e)[k]
            if isinstance(v, list):
                v = ", ".join(str(x) for x in v)
            elif isinstance(v, bool):
                v = "true" if v else "false"
            parts.append(f"    <{k}>{xml_escape(str(v))}</{k}>")
        parts.append("  </evento>")
    parts.append("</calendario>")
    return "\n".join(parts).encode("utf-8")


def _ics_escape(text: str) -> str:
    return str(text or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r\n", "\\n").replace("\n", "\\n")


def _fold(line: str) -> str:
    raw = line.encode("utf-8")
    if len(raw) <= 74:
        return line
    out, cur = [], ""
    for ch in line:
        if len((cur + ch).encode("utf-8")) > 73:
            out.append(cur)
            cur = ch
        else:
            cur += ch
    out.append(cur)
    return "\r\n ".join(out)


def build_ics(events: list[dict[str, Any]], *, vcs: bool = False) -> bytes:
    lines = ["BEGIN:VCALENDAR", "VERSION:1.0" if vcs else "VERSION:2.0", "PRODID:-//Assistente PA//Calendario//IT", "CALSCALE:GREGORIAN"]
    stamp = dt.datetime.now().strftime("%Y%m%dT%H%M%S")
    for e in events:
        sd = dt.date.fromisoformat(e["startDate"])
        ed = dt.date.fromisoformat(e.get("endDate") or e["startDate"])
        st, en = str(e.get("startTime") or ""), str(e.get("endTime") or "")
        lines += ["BEGIN:VEVENT", f"UID:{e.get('id', '')}@assistente-pa", f"DTSTAMP:{stamp}"]
        if st:
            lines.append(f"DTSTART:{sd.strftime('%Y%m%d')}T{st.replace(':', '')}00")
            end_t = en or st
            lines.append(f"DTEND:{ed.strftime('%Y%m%d')}T{end_t.replace(':', '')}00")
        else:
            lines.append(f"DTSTART;VALUE=DATE:{sd.strftime('%Y%m%d')}")
            lines.append(f"DTEND;VALUE=DATE:{(ed + dt.timedelta(days=1)).strftime('%Y%m%d')}")
        lines.append(f"SUMMARY:{_ics_escape(e.get('title', ''))}")
        if e.get("description"):
            lines.append(f"DESCRIPTION:{_ics_escape(e['description'])}")
        if e.get("space"):
            lines.append(f"LOCATION:{_ics_escape(e['space'])}")
        if e.get("organizer"):
            lines.append(f"ORGANIZER;CN={_ics_escape(e['organizer'])}:mailto:noreply@example.invalid")
        if e.get("tags"):
            lines.append("CATEGORIES:" + ",".join(_ics_escape(t) for t in e["tags"]))
        status = {"annullato": "CANCELLED", "da_confermare": "TENTATIVE"}.get(str(e.get("status")), "CONFIRMED")
        lines.append(f"STATUS:{status}")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return ("\r\n".join(_fold(l) for l in lines) + "\r\n").encode("utf-8")


def export_events(root, ids: list[str], fmt: str, *, filter_name: str = "") -> tuple[bytes, str, str]:
    """Restituisce (contenuto, nome file, mime) per gli eventi con gli id indicati."""
    fmt = str(fmt or "").strip().lower().lstrip(".")
    if fmt not in ALL_FORMATS:
        raise ValueError(f"Formato di esportazione non supportato: {fmt}")
    wanted = {str(i) for i in ids or []}
    if not wanted:
        raise ValueError("Seleziona almeno un evento da esportare.")
    spaces = calendar_tools.load_spaces(root)
    events = calendar_tools._strip_audit_from_events(
        [e for e in calendar_tools.load_events(root, spaces) if e["id"] in wanted]
    )
    if not events:
        raise ValueError("Nessuno degli eventi selezionati esiste piu'.")
    events.sort(key=lambda e: (e["startDate"], e.get("startTime") or ""))
    cfg = calendar_tools.get_calendar_config()
    meta = dict(calendar_tools.load_meta(root, cfg))
    clean_filter = str(filter_name or "").strip()
    if clean_filter:
        count_lbl = "evento" if len(events) == 1 else "eventi"
        meta["subtitle"] = f"{clean_filter} ({len(events)} {count_lbl})"
    else:
        meta["subtitle"] = f"Eventi selezionati ({len(events)})"
    if fmt == "docx":
        data = calendar_tools.build_docx_bytes(events, spaces, meta, public_mode=False)
    elif fmt == "pdf":
        data = calendar_tools.build_pdf_bytes(events, spaces, meta, public_mode=False)
    elif fmt == "xlsx":
        data = calendar_tools.build_xlsx_bytes(events, spaces, meta)
    elif fmt in ("ics", "ical"):
        data = build_ics(events)
    elif fmt == "vcs":
        data = build_ics(events, vcs=True)
    elif fmt == "json":
        data = build_json(events)
    elif fmt == "xml":
        data = build_xml(events)
    else:
        data = build_csv(events)
    name = f"{cfg['filePrefix']}_selezione.{fmt}"
    return data, name, MIME[fmt]
