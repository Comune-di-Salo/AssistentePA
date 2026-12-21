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
        and any(_key(sp) == k for sp in calendar_tools.get_event_spaces(ev))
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


def _build_space_report_doc_spec(
    group: dict[str, Any],
    sections: list[tuple[str, list[dict[str, Any]]]],
    subtitle: str,
    entity: str,
    *,
    protect: bool = False,
):
    import calendar_export_layout as cel

    C = cel.COLORS
    FS = cel.FONT_SIZES
    split = len(sections) > 1
    table_specs: list[cel.TableSpec] = []

    for idx, (name, evs) in enumerate(sections):
        rows: list[cel.RowSpec] = []
        for n, ev in enumerate(evs):
            is_draft = str(ev.get("status") or "").strip().lower() == "da_confermare"
            txt_col = C["alert"] if is_draft else C["text"]
            row_fill = C["draft_bg"] if is_draft else (C["zebra_bg"] if n % 2 else None)
            vals = _row(ev)
            status_bg = C["badge_draft"] if is_draft else "DCFCE7"
            status_fg = C["white"] if is_draft else "166534"
            cells: list[list[cel.CellItem]] = [
                [cel.TextItem(vals[0], bold=True, color=txt_col, size_pt=FS["ev_desc"], space_after=0.0)],
                [cel.TextItem(vals[1] or "—", bold=bool(vals[1]), color=txt_col, size_pt=FS["ev_desc"], space_after=0.0)],
                [cel.TextItem(vals[2], bold=True, color=txt_col, size_pt=FS["ev_title"] - 0.5, space_after=0.0)],
                [cel.TextItem(vals[3], color=C["text_sec"], size_pt=FS["ev_desc"], space_after=0.0)] if vals[3] else [],
                [cel.TextItem(vals[4], italic=True, color=C["muted"], size_pt=FS["ev_org"], space_after=0.0)] if vals[4] else [],
                [cel.BadgeItem(vals[5], bg_hex=status_bg, fg_hex=status_fg, size_pt=FS["badge"], space_after=0.0)] if vals[5] else [],
            ]
            rows.append(cel.RowSpec(cells=cells, fill_hex=row_fill))

        table_specs.append(cel.TableSpec(
            banner_text=name,
            col_headers=[c.upper() for c in COLUMNS],
            col_ratios=cel.SPACE_REPORT_RATIOS,
            rows=rows,
            empty_row_text="Nessun evento nel periodo.",
            page_break_before=bool(split and idx > 0),
        ))

    return cel.DocumentSpec(
        entity=entity,
        title=f"CALENDARIO {group['label'].upper()}",
        subtitle=subtitle,
        footer_label=f"Report {group['label']}",
        logo_bytes=calendar_tools._read_logo_bytes(),
        cover_page=False,
        sections=table_specs,
        protect_readonly=protect,
    )


def build_docx(
    group: dict[str, Any],
    sections: list[tuple[str, list[dict[str, Any]]]],
    subtitle: str,
    entity: str,
    *,
    protect: bool = False,
) -> bytes:
    import calendar_export_layout
    return calendar_export_layout.render_docx_document(
        _build_space_report_doc_spec(group, sections, subtitle, entity, protect=protect)
    )



def build_pdf(group: dict[str, Any], sections: list[tuple[str, list[dict[str, Any]]]], subtitle: str, entity: str) -> bytes:
    import calendar_export_layout
    return calendar_export_layout.render_pdf_document(
        _build_space_report_doc_spec(group, sections, subtitle, entity, protect=False)
    )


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
