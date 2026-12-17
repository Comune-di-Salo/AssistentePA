"""Test per le statistiche calendario in sola lettura e i report personalizzati PDF/DOCX/XLSX."""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import threading
import urllib.request
import zipfile
from pathlib import Path

import openpyxl
import pymupdf as fitz

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "engine"))

import calendar_stats_report
import calendar_tools


def _with_isolated_calendar(fn):
    with tempfile.TemporaryDirectory(prefix="stats_cfg_") as cfg_dir, tempfile.TemporaryDirectory(prefix="stats_sp_") as sp_dir:
        prev = os.environ.get("ASSISTENTE_PA_DATA_DIR")
        os.environ["ASSISTENTE_PA_DATA_DIR"] = cfg_dir
        try:
            root = Path(sp_dir)
            calendar_tools.save_calendar_config({"rootDir": str(root), "entityName": "Città di Salò", "filePrefix": "Cal_"})
            data_dir = root / "_dati_calendario"
            events_dir = data_dir / "eventi"
            events_dir.mkdir(parents=True, exist_ok=True)

            # Spazi legacy intenzionali per verificare che la lettura in sola lettura NON riscriva spazi.json
            legacy_spaces = [
                {"id": "sala_provveditori", "name": "Sala Provveditori", "color": "#00e600", "textColor": "#0b2e13", "domain": "spazi", "checkConflicts": True},
                {"id": "biblioteca_auditorium", "name": "Biblioteca Auditorium", "color": "#e81cff", "textColor": "#ffffff", "domain": "spazi", "checkConflicts": True},
            ]
            (data_dir / "spazi.json").write_text(json.dumps(legacy_spaces, ensure_ascii=False), encoding="utf-8")
            (data_dir / "meta.json").write_text(json.dumps({"entityName": "Città di Salò", "title": "CALENDARIO EVENTI"}, ensure_ascii=False), encoding="utf-8")

            sample_events = [
                {
                    "id": "evt_stats_1",
                    "title": "Corso Biblioteca",
                    "description": "Lezione aperta",
                    "startDate": "2026-03-14",
                    "endDate": "2026-03-14",
                    "startTime": "10:00",
                    "endTime": "12:00",
                    "space": "Biblioteca Aula Corsi",
                    "category": "corso",
                    "nature": "comunale",
                    "visibility": "pubblico",
                    "domain": "spazi",
                    "status": "confermato",
                    "organizer": "Biblioteca",
                    "ancRequested": True,
                    "ancNotes": "Apertura",
                    "ancNotified": True,
                    "created_by": {"full_name": "SEGRETO_AUTORE_CREA", "email": "segreto1@example.invalid", "at": "2026-01-01T09:00:00"},
                    "updated_by": {"full_name": "SEGRETO_AUTORE_AGG", "email": "segreto2@example.invalid", "at": "2026-01-02T09:00:00"},
                },
                {
                    "id": "evt_stats_2",
                    "title": "Riunione Ufficio",
                    "description": "Tavolo tecnico",
                    "startDate": "2026-05-20",
                    "endDate": "2026-05-20",
                    "startTime": "15:00",
                    "endTime": "16:30",
                    "space": "Sala Provveditori",
                    "category": "assemblea",
                    "nature": "istituzionale",
                    "visibility": "privato",
                    "domain": "istituzionale",
                    "status": "da_confermare",
                    "organizer": "Segreteria",
                    "ancRequested": False,
                    "created_by": {"full_name": "SEGRETO_AUTORE_CREA", "email": "segreto1@example.invalid", "at": "2026-01-03T09:00:00"},
                },
            ]
            for ev in sample_events:
                (events_dir / f"{ev['id']}.json").write_text(json.dumps(ev, ensure_ascii=False, indent=2), encoding="utf-8")

            return fn(root)
        finally:
            if prev is None:
                os.environ.pop("ASSISTENTE_PA_DATA_DIR", None)
            else:
                os.environ["ASSISTENTE_PA_DATA_DIR"] = prev


def _snapshot_tree(root: Path) -> dict[str, tuple[int, bytes]]:
    out: dict[str, tuple[int, bytes]] = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            st = p.stat()
            out[str(p.relative_to(root))] = (st.st_mtime_ns, p.read_bytes())
    return out


def test_stats_snapshot_and_reports_are_strictly_readonly_and_strip_audit():
    def _run(root: Path):
        before = _snapshot_tree(root)

        snap = calendar_stats_report.read_calendar_stats_snapshot()
        assert snap["configured"] is True
        assert snap["exists"] is True
        assert snap["writable"] is False
        assert len(snap["events"]) == 2
        assert any(sp["name"] == "Biblioteca Aula Corsi" for sp in snap["spaces"])

        all_sections = {k: True for k in calendar_stats_report.REPORT_SECTION_KEYS}
        filter_summary = {"periodLabel": "Anno corrente (2026)", "criteriaText": "Spazi: Tutti", "dateFrom": "2026-01-01", "dateTo": "2026-12-31"}

        # 1. PDF A4 verticale + verifica zero leak audit
        pdf_bytes, pdf_name, pdf_mime = calendar_stats_report.build_custom_stats_report(
            root,
            title="Report Statistiche 2026",
            fmt="pdf",
            sections=all_sections,
            event_ids=["evt_stats_1", "evt_stats_2"],
            filter_summary=filter_summary,
        )
        assert pdf_name.endswith(".pdf")
        assert pdf_mime == "application/pdf"
        with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
            assert doc.page_count >= 1
            for page in doc:
                assert 590.0 <= page.rect.width <= 600.0
                assert 838.0 <= page.rect.height <= 846.0
            full_pdf_text = "\n".join(p.get_text() for p in doc)
        assert "Report Statistiche 2026" in full_pdf_text
        assert "Biblioteca Aula Corsi" in full_pdf_text
        assert "SEGRETO_AUTORE" not in full_pdf_text
        assert "segreto1@example.invalid" not in full_pdf_text

        # 2. DOCX OOXML A4 verticale + solo sottoinsieme di sezioni + zero leak audit
        docx_bytes, docx_name, docx_mime = calendar_stats_report.build_custom_stats_report(
            root,
            title="Solo KPI e Elenco",
            fmt="docx",
            sections={"kpi": True, "monthly_charts": False, "by_space": False, "by_category": False, "event_list": True},
            event_ids=["evt_stats_1"],
            filter_summary=filter_summary,
        )
        assert docx_name.endswith(".docx")
        assert "wordprocessingml" in docx_mime
        with zipfile.ZipFile(io.BytesIO(docx_bytes)) as zf:
            doc_xml = zf.read("word/document.xml").decode("utf-8")
        assert "Solo KPI e Elenco" in doc_xml
        assert 'w:w="11906" w:h="16838"' in doc_xml
        assert "SEGRETO_AUTORE" not in doc_xml
        assert "segreto1@example.invalid" not in doc_xml

        # 3. XLSX multi-foglio + verifica assenza audit
        xlsx_bytes, xlsx_name, _ = calendar_stats_report.build_custom_stats_report(
            root,
            title="Report Excel 2026",
            fmt="xlsx",
            sections=all_sections,
            event_ids=["evt_stats_1", "evt_stats_2"],
            filter_summary=filter_summary,
        )
        assert xlsx_name.endswith(".xlsx")
        wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes))
        assert set(wb.sheetnames) == {"Riepilogo KPI", "Andamento Mensile", "Per Spazio", "Per Tipologia", "Elenco Eventi"}
        all_xlsx_vals = " ".join(
            str(cell.value)
            for ws in wb.worksheets
            for row in ws.iter_rows()
            for cell in row
            if cell.value is not None
        )
        assert "Biblioteca Aula Corsi" in all_xlsx_vals
        assert "SEGRETO_AUTORE" not in all_xlsx_vals
        assert "segreto2@example.invalid" not in all_xlsx_vals

        # 4. Caso limite 0 eventi filtrati (nessun ZeroDivisionError in nessun formato)
        for fmt in ("pdf", "docx", "xlsx"):
            empty_bytes, _, _ = calendar_stats_report.build_custom_stats_report(
                root,
                title="Report Vuoto",
                fmt=fmt,
                sections=all_sections,
                event_ids=[],
                filter_summary=filter_summary,
            )
            assert len(empty_bytes) > 200

        after = _snapshot_tree(root)
        assert after == before, "La lettura statistiche e i report non devono mai modificare la cartella SharePoint!"

    _with_isolated_calendar(_run)


def test_stats_http_endpoints():
    from server import Handler, Server

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def _run(root: Path):
        before = _snapshot_tree(root)
        srv = Server(("127.0.0.1", 0), Handler)
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        try:
            with opener.open(f"{base}/api/calendar/stats/data", timeout=15) as resp:
                assert resp.status == 200
                snap = json.loads(resp.read().decode("utf-8"))
                assert snap["configured"] is True
                assert snap["writable"] is False
                assert len(snap["events"]) == 2

            payload = json.dumps({
                "title": "Report HTTP",
                "format": "pdf",
                "sections": {"kpi": True, "monthly_charts": True, "by_space": True, "by_category": True, "event_list": True},
                "eventIds": ["evt_stats_1"],
                "filterSummary": {"periodLabel": "Anno 2026"},
            }).encode("utf-8")
            req = urllib.request.Request(
                f"{base}/api/calendar/stats/report",
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with opener.open(req, timeout=15) as resp:
                assert resp.status == 200
                body = resp.read()
                assert body.startswith(b"%PDF-")

            after = _snapshot_tree(root)
            assert after == before
        finally:
            srv.shutdown()
            srv.server_close()
            srv.tmp.cleanup()

    _with_isolated_calendar(_run)
