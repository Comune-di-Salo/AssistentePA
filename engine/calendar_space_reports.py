"""Report automatici per spazio (Centro Sociale e Sala Provveditori) in .docx, .pdf e .xlsx.

Struttura nella cartella di destinazione configurata:
- cartella principale: file con gli eventi da oggi ai successivi 6 mesi (sovrascritti ad ogni sincronizzazione);
- sottocartelle `AAAA/`: file con tutti gli eventi dell'anno solare.

Il Centro Sociale produce un unico file per formato con una sezione (foglio/capitolo) distinta per ciascuna sala.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import io
import os
import stat
import zipfile
from html import escape as html_escape
from pathlib import Path
from typing import Any, Collection
from xml.sax.saxutils import escape as xml_escape

import openpyxl
import pymupdf as fitz
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

import calendar_tools

SPACE_REPORT_GROUPS: list[dict[str, Any]] = [
    {"key": "centro_sociale", "label": "Centro Sociale", "prefix": "Centro_Sociale", "match": "centro sociale", "split_rooms": True},
    {"key": "biblioteca", "label": "Biblioteca", "prefix": "Biblioteca", "match": "biblioteca", "split_rooms": True},
    {"key": "sala_provveditori", "label": "Sala Provveditori", "prefix": "Sala_Provveditori", "match": "sala provveditori", "split_rooms": False},
]
PRIMARY_SPACE_REPORT_GROUPS: tuple[str, ...] = ("centro_sociale", "sala_provveditori")
FORMATS = ("xlsx", "docx", "pdf")
COLUMNS = ["Data", "Orario", "Evento", "Descrizione", "Organizzatore", "Stato"]


def _key(name: str) -> str:
    return calendar_tools._normalize_space_key(name)


def _matches_group(sp: dict[str, Any], group: dict[str, Any]) -> bool:
    if _key(str(sp.get("name") or "")).startswith(_key(group["match"])):
        return True
    if str(sp.get("splitReportGroup") or "").strip() == group["key"]:
        return True
    if group["key"] == "centro_sociale" and bool(sp.get("isCentroSociale")):
        return True
    return False


def group_rooms(group: dict[str, Any], spaces: list[dict[str, Any]]) -> list[str]:
    """Sale appartenenti al gruppo, nell'ordine dell'anagrafica."""
    rooms = [sp["name"] for sp in spaces if _matches_group(sp, group)]
    if not rooms:
        rooms = [group["label"]]
    return rooms


def _events_for_room(events: list[dict[str, Any]], room: str) -> list[dict[str, Any]]:
    k = _key(room)
    rows = [
        ev
        for ev in events
        if str(ev.get("status") or "").strip().lower() != "annullato"
        and _key(str(ev.get("space") or "")) == k
    ]
    rows.sort(key=lambda e: (str(e.get("startDate") or ""), str(e.get("startTime") or ""), str(e.get("title") or "")))
    return rows


def _fmt_date(ev: dict[str, Any]) -> str:
    try:
        a = dt.date.fromisoformat(str(ev.get("startDate")))
        b = dt.date.fromisoformat(str(ev.get("endDate") or ev.get("startDate")))
    except ValueError:
        return str(ev.get("startDate") or "")
    if b > a:
        return f"{a.strftime('%d/%m/%Y')} – {b.strftime('%d/%m/%Y')}"
    return a.strftime("%d/%m/%Y")


def _fmt_time(ev: dict[str, Any]) -> str:
    st, en = str(ev.get("startTime") or ""), str(ev.get("endTime") or "")
    if st and en:
        return f"{st} – {en}"
    return st or ("Orari vari" if ev.get("extended") else "")


def _row(ev: dict[str, Any]) -> list[str]:
    status = calendar_tools.STATUS_LABELS.get(str(ev.get("status")), str(ev.get("status") or ""))
    return [
        _fmt_date(ev),
        _fmt_time(ev),
        str(ev.get("title") or ""),
        str(ev.get("description") or ""),
        str(ev.get("organizer") or ""),
        status,
    ]


def _sections(group: dict[str, Any], events: list[dict[str, Any]], spaces: list[dict[str, Any]]) -> list[tuple[str, list[dict[str, Any]]]]:
    if group["split_rooms"]:
        rooms = group_rooms(group, spaces)
        res = [(room, _events_for_room(events, room)) for room in rooms]
        room_keys = {_key(r) for r in rooms}
        label_key = _key(group["label"])
        if label_key not in room_keys:
            extra = _events_for_room(events, group["label"])
            if extra:
                res.append((group["label"], extra))
        return res
    rows: list[dict[str, Any]] = []
    for room in group_rooms(group, spaces):
        rows.extend(_events_for_room(events, room))
    rows.sort(key=lambda e: (str(e.get("startDate") or ""), str(e.get("startTime") or "")))
    return [(group["label"], rows)]


def _sheet_title(name: str, used: set[str]) -> str:
    base = name
    for prefix in ("Centro Sociale ", "Biblioteca "):
        if base.startswith(prefix):
            base = base[len(prefix):].strip()
            break
    base = base or name
    for ch in '[]:*?/\\':
        base = base.replace(ch, " ")
    base = base[:28]
    cand, n = base, 2
    while cand in used:
        cand = f"{base[:25]} {n}"
        n += 1
    used.add(cand)
    return cand


def build_xlsx(
    group: dict[str, Any],
    sections: list[tuple[str, list[dict[str, Any]]]],
    subtitle: str,
    *,
    protect: bool = False,
) -> bytes:
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    used: set[str] = set()
    head_fill = PatternFill("solid", fgColor="1E3A8A")
    for name, evs in sections:
        ws = wb.create_sheet(_sheet_title(name, used))
        ws["A1"] = f"{name} – {subtitle}"
        ws["A1"].font = Font(bold=True, size=14)
        ws.append([])
        ws.append(COLUMNS)
        for c in range(1, len(COLUMNS) + 1):
            cell = ws.cell(row=3, column=c)
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = head_fill
            cell.alignment = Alignment(vertical="center", wrap_text=True)
        if not evs:
            ws.append(["Nessun evento nel periodo."])
        for ev in evs:
            ws.append(_row(ev))
        widths = [24, 14, 38, 50, 28, 16]
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w
        for r in ws.iter_rows(min_row=4):
            for cell in r:
                cell.alignment = Alignment(vertical="top", wrap_text=True)
        ws.freeze_panes = "A4"
        ws.auto_filter.ref = f"A3:{get_column_letter(len(COLUMNS))}{max(ws.max_row, 3)}"
        if protect:
            ws.protection.sheet = True
            ws.protection.set_password("AssistentePA")
            ws.protection.selectLockedCells = False
            ws.protection.selectUnlockedCells = False
    if protect:
        wb.security.lockStructure = True
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_docx(
    group: dict[str, Any],
    sections: list[tuple[str, list[dict[str, Any]]]],
    subtitle: str,
    entity: str,
    *,
    protect: bool = False,
) -> bytes:
    run, para, cell = calendar_tools._docx_run, calendar_tools._docx_para, calendar_tools._docx_cell
    widths = [2300, 1500, 3300, 4300, 2400, 1700]
    body: list[str] = [
        para([run(entity, bold=True, size_pt=11, color="475569")], space_after=40),
        para([run(f"CALENDARIO {group['label'].upper()}", bold=True, size_pt=20, color="1E3A8A")], space_after=40),
        para([run(subtitle, italic=True, size_pt=11, color="475569")], space_after=200),
    ]
    for idx, (name, evs) in enumerate(sections):
        body.append(para([run(name, bold=True, size_pt=15, color="0F172A")], space_before=0 if idx == 0 else 120, space_after=80,
                         page_break_before=idx > 0))
        hdr = "".join(cell([para([run(h, bold=True, size_pt=10, color="FFFFFF")], space_after=0)], widths[i], fill="1E3A8A")
                      for i, h in enumerate(COLUMNS))
        rows = [f"<w:tr><w:trPr><w:tblHeader/></w:trPr>{hdr}</w:tr>"]
        if not evs:
            rows.append("<w:tr>" + cell([para([run("Nessun evento nel periodo.", italic=True, size_pt=10)], space_after=0)],
                                        sum(widths), grid_span=len(COLUMNS)) + "</w:tr>")
        for n, ev in enumerate(evs):
            fill = "F8FAFC" if n % 2 else None
            vals = _row(ev)
            cells = "".join(cell([para([run(v, bold=(i == 2), size_pt=10)], space_after=0)], widths[i], fill=fill)
                            for i, v in enumerate(vals))
            rows.append(f"<w:tr><w:trPr><w:cantSplit/></w:trPr>{cells}</w:tr>")
        grid = "".join(f'<w:gridCol w:w="{w}"/>' for w in widths)
        body.append(
            "<w:tbl><w:tblPr>" + f'<w:tblW w:w="{sum(widths)}" w:type="dxa"/>'
            '<w:tblBorders><w:top w:val="single" w:sz="6" w:space="0" w:color="94A3B8"/>'
            '<w:left w:val="single" w:sz="6" w:space="0" w:color="94A3B8"/>'
            '<w:bottom w:val="single" w:sz="6" w:space="0" w:color="94A3B8"/>'
            '<w:right w:val="single" w:sz="6" w:space="0" w:color="94A3B8"/>'
            '<w:insideH w:val="single" w:sz="6" w:space="0" w:color="CBD5E1"/>'
            '<w:insideV w:val="single" w:sz="6" w:space="0" w:color="CBD5E1"/></w:tblBorders></w:tblPr>'
            f"<w:tblGrid>{grid}</w:tblGrid>" + "".join(rows) + "</w:tbl>"
        )
        body.append(para([], space_after=0))
    document_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
        + "".join(body)
        + '<w:sectPr><w:pgSz w:w="16838" w:h="11906" w:orient="landscape"/>'
        '<w:pgMar w:top="650" w:right="650" w:bottom="650" w:left="650" w:header="400" w:footer="400" w:gutter="0"/>'
        "</w:sectPr></w:body></w:document>"
    )
    settings_override = (
        '<Override PartName="/word/settings.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/>'
        if protect
        else ""
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        f"{settings_override}"
        "</Types>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        "</Relationships>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("word/document.xml", document_xml.encode("utf-8"))
        if protect:
            settings_xml = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<w:settings xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                '<w:documentProtection w:edit="readOnly" w:enforcement="1"/>'
                "</w:settings>"
            )
            doc_rels = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rIdSettings" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/settings" Target="settings.xml"/>'
                "</Relationships>"
            )
            zf.writestr("word/settings.xml", settings_xml.encode("utf-8"))
            zf.writestr("word/_rels/document.xml.rels", doc_rels.encode("utf-8"))
    return buf.getvalue()


def build_pdf(group: dict[str, Any], sections: list[tuple[str, list[dict[str, Any]]]], subtitle: str, entity: str) -> bytes:
    css = (
        "body{font-family:sans-serif;font-size:9pt;color:#0f172a;}"
        "h1{font-size:18pt;color:#1e3a8a;margin:0;}h2{font-size:13pt;color:#0f172a;margin:14pt 0 4pt 0;}"
        "p.sub{color:#475569;margin:0 0 6pt 0;}"
        ".room-sec.break{page-break-before:always;}"
        "table{width:100%;border-collapse:collapse;}th{background-color:#1e3a8a;color:#ffffff;text-align:left;padding:3pt;}"
        "td{border-bottom:0.5pt solid #cbd5e1;padding:3pt;vertical-align:top;}"
    )
    parts = [f"<p class='sub'>{html_escape(entity)}</p><h1>Calendario {html_escape(group['label'])}</h1>"
             f"<p class='sub'>{html_escape(subtitle)}</p>"]
    split = len(sections) > 1
    for idx, (name, evs) in enumerate(sections):
        sec_cls = "room-sec break" if (split and idx > 0) else "room-sec"
        sec_parts = [f"<div class='{sec_cls}'><h2>{html_escape(name)}</h2>"]
        if not evs:
            sec_parts.append("<p><i>Nessun evento nel periodo.</i></p></div>")
            parts.extend(sec_parts)
            continue
        head = "".join(f"<th>{html_escape(c)}</th>" for c in COLUMNS)
        rows = []
        for ev in evs:
            v = _row(ev)
            rows.append("<tr>" + "".join(
                f"<td>{'<b>' if i == 2 else ''}{html_escape(x)}{'</b>' if i == 2 else ''}</td>" for i, x in enumerate(v)) + "</tr>")
        sec_parts.append(f"<table><tr>{head}</tr>{''.join(rows)}</table></div>")
        parts.extend(sec_parts)
    story = fitz.Story(html="<body>" + "".join(parts) + "</body>", user_css=css)
    buf = io.BytesIO()
    writer = fitz.DocumentWriter(buf)
    media = fitz.paper_rect("a4-l")
    where = media + (30, 30, -30, -30)
    more = 1
    guard = 0
    while more and guard < 400:
        dev = writer.begin_page(media)
        more, _ = story.place(where)
        story.draw(dev)
        writer.end_page()
        guard += 1
    writer.close()
    return buf.getvalue()


def build_report_payloads(
    group: dict[str, Any],
    events: list[dict[str, Any]],
    spaces: list[dict[str, Any]],
    meta: dict[str, Any],
    subtitle: str,
    *,
    protect: bool = False,
) -> dict[str, bytes]:
    clean_events = calendar_tools._strip_audit_from_events(events)
    sections = _sections(group, clean_events, spaces)
    entity = str(meta.get("entityName") or "Comune")
    return {
        "xlsx": build_xlsx(group, sections, subtitle, protect=protect),
        "docx": build_docx(group, sections, subtitle, entity, protect=protect),
        "pdf": build_pdf(group, sections, subtitle, entity),
    }


def _group_events(group: dict[str, Any], events: list[dict[str, Any]], spaces: list[dict[str, Any]]) -> list[dict[str, Any]]:
    keys = {_key(r) for r in group_rooms(group, spaces)}
    if group.get("split_rooms"):
        keys.add(_key(group["label"]))
    return [
        ev
        for ev in events
        if str(ev.get("status") or "").strip().lower() != "annullato"
        and _key(str(ev.get("space") or "")) in keys
    ]


def _set_readonly(path: Path) -> None:
    if not path.exists():
        return
    if os.name == "nt":
        os.chmod(path, stat.S_IREAD)
    else:
        os.chmod(path, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)


def _clear_readonly(path: Path) -> None:
    if not path.exists():
        return
    if os.name == "nt":
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
    else:
        st = os.stat(path)
        os.chmod(path, st.st_mode | stat.S_IWUSR)


def is_file_readonly(path: Path) -> bool:
    """Restituisce True se il file ha l'attributo di sola lettura del filesystem."""
    if not path.is_file():
        return False
    st = os.stat(path)
    if os.name == "nt":
        attrs = getattr(st, "st_file_attributes", None)
        if attrs is not None and hasattr(stat, "FILE_ATTRIBUTE_READONLY"):
            return bool(attrs & stat.FILE_ATTRIBUTE_READONLY)
        return not bool(st.st_mode & stat.S_IWRITE)
    return not bool(st.st_mode & stat.S_IWUSR)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def detect_secondary_tampering(dest: Path, tracked_hashes: dict[str, str]) -> list[dict[str, str]]:
    """Verifica se i file nella destinazione secondaria sono stati alterati, rimossi o sbloccati."""
    tampered: list[dict[str, str]] = []
    if not isinstance(tracked_hashes, dict):
        return tampered
    for rel_path, expected_hash in tracked_hashes.items():
        rel = str(rel_path or "").strip()
        if not rel or not expected_hash:
            continue
        p = dest / rel
        try:
            if not p.is_file():
                tampered.append({"file": rel, "reason": "missing"})
                continue
            actual_hash = sha256_file(p)
            if actual_hash != str(expected_hash):
                tampered.append({"file": rel, "reason": "hash_mismatch"})
            elif not is_file_readonly(p):
                tampered.append({"file": rel, "reason": "readonly_removed"})
        except OSError:
            tampered.append({"file": rel, "reason": "unreadable"})
    return tampered


def _is_target_tampered(path: Path, label: str, previous_hashes: dict[str, str] | None) -> bool:
    if not previous_hashes or label not in previous_hashes:
        return False
    expected = str(previous_hashes.get(label) or "")
    if not expected:
        return False
    if not path.is_file():
        return True
    try:
        if sha256_file(path) != expected:
            return True
        if not is_file_readonly(path):
            return True
    except OSError:
        return True
    return False


def _write(
    path: Path,
    data: bytes,
    label: str,
    written: list[str],
    locked: list[dict[str, str]],
    fmt: str,
    *,
    protect_readonly: bool = False,
    previous_hashes: dict[str, str] | None = None,
    file_hashes: dict[str, str] | None = None,
    restored_files: list[str] | None = None,
) -> None:
    was_tampered = protect_readonly and _is_target_tampered(path, label, previous_hashes)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        if protect_readonly and path.exists():
            _clear_readonly(path)
        calendar_tools._atomic_write_bytes(path, data)
        if protect_readonly:
            _set_readonly(path)
            if file_hashes is not None:
                file_hashes[label] = sha256_bytes(data)
            if was_tampered and restored_files is not None:
                restored_files.append(label)
        written.append(label)
    except PermissionError:
        if protect_readonly and path.exists():
            try:
                _set_readonly(path)
            except OSError:
                pass
        if protect_readonly and file_hashes is not None and previous_hashes and label in previous_hashes:
            file_hashes[label] = previous_hashes[label]
        locked.append({"format": fmt, "filename": label, "reason": "File attualmente aperto in un altro programma. Chiudilo e riprova."})
    except OSError as exc:
        if protect_readonly and path.exists():
            try:
                _set_readonly(path)
            except OSError:
                pass
        if protect_readonly and file_hashes is not None and previous_hashes and label in previous_hashes:
            file_hashes[label] = previous_hashes[label]
        locked.append({"format": fmt, "filename": label, "reason": str(exc)})


def publish_space_reports(
    dest: Path,
    events: list[dict[str, Any]],
    spaces: list[dict[str, Any]],
    meta: dict[str, Any],
    cfg: dict[str, Any],
    *,
    today: dt.date | None = None,
    groups: Collection[str] | None = None,
    protect_readonly: bool = False,
    previous_hashes: dict[str, str] | None = None,
) -> dict[str, Any]:
    dest.mkdir(parents=True, exist_ok=True)
    written: list[str] = []
    year_written: list[str] = []
    removed: list[str] = []
    locked: list[dict[str, str]] = []
    file_hashes: dict[str, str] = {}
    restored_files: list[str] = []
    clean_events = calendar_tools._strip_audit_from_events(events)
    selected_groups = [g for g in SPACE_REPORT_GROUPS if groups is None or g["key"] in groups]
    win_start, win_end = calendar_tools.rolling_export_window(today)
    for group in selected_groups:
        g_events = _group_events(group, clean_events, spaces)
        window = [e for e in g_events if calendar_tools._event_overlaps_range(e, win_start, win_end)]
        sub = f"Dal {win_start.strftime('%d/%m/%Y')} al {win_end.strftime('%d/%m/%Y')}"
        payloads = build_report_payloads(group, window, spaces, meta, sub, protect=protect_readonly)
        for fmt in FORMATS:
            name = f"{group['prefix']}.{fmt}"
            _write(
                dest / name,
                payloads[fmt],
                name,
                written,
                locked,
                fmt,
                protect_readonly=protect_readonly,
                previous_hashes=previous_hashes,
                file_hashes=file_hashes,
                restored_files=restored_files,
            )
        years: set[int] = set()
        for e in g_events:
            years |= calendar_tools._event_years(e)
        for ydir in sorted(d for d in dest.iterdir() if d.is_dir() and d.name.isdigit() and len(d.name) == 4):
            if any((ydir / f"{group['prefix']}_{ydir.name}.{f}").exists() for f in FORMATS):
                years.add(int(ydir.name))
        for year in sorted(years):
            y_events = [e for e in g_events if calendar_tools._event_overlaps_range(e, dt.date(year, 1, 1), dt.date(year, 12, 31))]
            ydir = dest / str(year)
            if not y_events:
                for fmt in FORMATS:
                    f = ydir / f"{group['prefix']}_{year}.{fmt}"
                    if f.is_file():
                        try:
                            if protect_readonly:
                                _clear_readonly(f)
                            f.unlink()
                            removed.append(f"{year}/{f.name}")
                        except OSError as exc:
                            if protect_readonly and f.exists():
                                try:
                                    _set_readonly(f)
                                except OSError:
                                    pass
                            locked.append({"format": fmt, "filename": f"{year}/{f.name}", "reason": str(exc)})
                try:
                    if ydir.is_dir() and not any(ydir.iterdir()):
                        ydir.rmdir()
                except OSError:
                    pass
                continue
            payloads = build_report_payloads(group, y_events, spaces, meta, f"Anno {year}", protect=protect_readonly)
            for fmt in FORMATS:
                name = f"{group['prefix']}_{year}.{fmt}"
                _write(
                    ydir / name,
                    payloads[fmt],
                    f"{year}/{name}",
                    year_written,
                    locked,
                    fmt,
                    protect_readonly=protect_readonly,
                    previous_hashes=previous_hashes,
                    file_hashes=file_hashes,
                    restored_files=restored_files,
                )
    return {
        "written": written,
        "yearWritten": year_written,
        "removedFiles": removed,
        "locked": locked,
        "dir": str(dest),
        "fileHashes": file_hashes,
        "restoredFiles": restored_files,
    }


def clear_space_reports(
    dest: Path,
    from_year: int,
    locked: list[dict[str, str]],
    *,
    groups: Collection[str] | None = None,
    protect_readonly: bool = False,
) -> list[str]:
    """Dopo "Elimina tutti": rimuove i report della finestra mobile e quelli dell'anno in corso e futuri (storico intatto)."""
    removed: list[str] = []
    if not dest.is_dir():
        return removed
    selected_groups = [g for g in SPACE_REPORT_GROUPS if groups is None or g["key"] in groups]
    for group in selected_groups:
        targets = [dest / f"{group['prefix']}.{fmt}" for fmt in FORMATS]
        for ydir in dest.iterdir():
            if ydir.is_dir() and ydir.name.isdigit() and len(ydir.name) == 4 and int(ydir.name) >= from_year:
                targets += [ydir / f"{group['prefix']}_{ydir.name}.{fmt}" for fmt in FORMATS]
        for f in targets:
            if f.is_file():
                try:
                    if protect_readonly:
                        _clear_readonly(f)
                    f.unlink()
                    removed.append(str(f.relative_to(dest).as_posix()))
                except OSError as exc:
                    if protect_readonly and f.exists():
                        try:
                            _set_readonly(f)
                        except OSError:
                            pass
                    locked.append({"format": f.suffix.lstrip("."), "filename": str(f.relative_to(dest).as_posix()), "reason": str(exc)})
    for ydir in dest.iterdir():
        try:
            if ydir.is_dir() and ydir.name.isdigit() and not any(ydir.iterdir()):
                ydir.rmdir()
        except OSError:
            pass
    return removed
