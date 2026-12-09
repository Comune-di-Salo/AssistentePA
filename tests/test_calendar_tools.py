"""Test unitari e di integrazione per il motore Calendario condiviso (engine/calendar_tools.py)."""
from __future__ import annotations

import io
import os
import sys
import tempfile
import zipfile
from pathlib import Path
from unittest import mock

import openpyxl
import pymupdf as fitz

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))
import calendar_tools
import config_store


def _with_isolated_env(fn):
    """Esegue un test isolando la directory di configurazione locale dell'app."""
    with tempfile.TemporaryDirectory(prefix="cal_test_cfg_") as cfg_dir:
        prev = os.environ.get("ASSISTENTE_PA_DATA_DIR")
        os.environ["ASSISTENTE_PA_DATA_DIR"] = cfg_dir
        try:
            return fn(Path(cfg_dir))
        finally:
            if prev is None:
                os.environ.pop("ASSISTENTE_PA_DATA_DIR", None)
            else:
                os.environ["ASSISTENTE_PA_DATA_DIR"] = prev


def test_single_folder_storage_crud_move_and_conflicts():
    def _run(_cfg_dir: Path):
        with tempfile.TemporaryDirectory(prefix="cal_sharepoint_") as sp_dir:
            root = Path(sp_dir)
            cfg = calendar_tools.save_calendar_config({
                "rootDir": str(root),
                "filePrefix": "Calendario_Eventi",
                "autoExport": True,
            })
            assert Path(cfg["rootDir"]) == root.resolve()
            assert (root / "_dati_calendario" / "eventi").is_dir()
            assert (root / "_dati_calendario" / "spazi.json").is_file()

            # Crea un evento multi-giorno + evento sovrapposto + piano B pioggia
            saved_1 = calendar_tools.save_event(root, {
                "title": "Mostra Isola del Garda",
                "startDate": "2027-01-16",
                "endDate": "2027-01-24",
                "startTime": "10:00",
                "endTime": "18:00",
                "space": "Sala Provveditori",
                "category": "evento",
                "serviceNote": "ANC",
            })
            assert len(saved_1) == 1
            ev1 = saved_1[0]

            # Evento ricorrente 4 settimane (es. Corso Cinema)
            saved_rec = calendar_tools.save_event(root, {
                "title": "Corso Tema Cinema",
                "startDate": "2027-02-03",
                "endDate": "2027-02-03",
                "startTime": "17:00",
                "endTime": "18:30",
                "space": "Biblioteca",
                "category": "evento",
            }, repeat_weeks=4)
            assert len(saved_rec) == 4
            assert [e["startDate"] for e in saved_rec] == [
                "2027-02-03", "2027-02-10", "2027-02-17", "2027-02-24"
            ]

            # Evento sovrapposto in Biblioteca il 3 febbraio (16:00-17:30 vs 17:00-18:30)
            calendar_tools.save_event(root, {
                "title": "Conferenza Futuristi",
                "startDate": "2027-02-03",
                "endDate": "2027-02-03",
                "startTime": "16:00",
                "endTime": "17:30",
                "space": "Biblioteca",
                "category": "evento",
                "status": "da_confermare",
            })

            # Verifica 1 file JSON per evento
            json_files = list((root / "_dati_calendario" / "eventi").glob("*.json"))
            assert len(json_files) == 6

            state = calendar_tools.get_calendar_state()
            assert state["configured"] is True
            assert state["writable"] is True
            assert len(state["events"]) == 6
            assert len(state["conflicts"]) == 1
            assert state["conflicts"][0]["date"] == "2027-02-03"
            assert state["conflicts"][0]["space"] == "Biblioteca"

            # Spostamento evento multi-giorno preserva la durata di 8 giorni
            moved = calendar_tools.move_event(root, ev1["id"], "2027-01-20")
            assert moved["startDate"] == "2027-01-20"
            assert moved["endDate"] == "2027-01-28"

            # Eliminazione
            assert calendar_tools.delete_event(root, ev1["id"]) is True
            assert len(calendar_tools.load_events(root)) == 5

    _with_isolated_env(_run)


def test_exports_docx_xlsx_pdf_and_roundtrip_import():
    def _run(_cfg_dir: Path):
        with tempfile.TemporaryDirectory(prefix="cal_export_") as sp_dir:
            root = Path(sp_dir)
            calendar_tools.save_calendar_config({
                "rootDir": str(root),
                "filePrefix": "Calendario_Salo",
                "autoExport": False,
            })

            calendar_tools.save_event(root, {
                "title": "Matrimonio",
                "startDate": "2026-12-05",
                "endDate": "2026-12-05",
                "startTime": "10:00",
                "space": "Sala Provveditori",
                "category": "matrimonio",
                "serviceNote": "ANC",
            })
            calendar_tools.save_event(root, {
                "title": "Concerto Gospel",
                "description": "A cura di Academy Gospel Ensemble",
                "startDate": "2026-12-24",
                "endDate": "2026-12-24",
                "startTime": "16:00",
                "space": "Piazza V. Emanuele II",
                "backupSpace": "Sala Provveditori",
                "category": "manifestazione",
                "status": "confermato",
            })
            calendar_tools.save_event(root, {
                "title": "Tedex Salo",
                "startDate": "2027-02-27",
                "endDate": "2027-02-27",
                "startTime": "17:00",
                "space": "Auditorium P. Ceccato",
                "category": "evento",
                "status": "da_confermare",
            })
            calendar_tools.save_event(root, {
                "title": "Chiusura mercatini Natale",
                "startDate": "2027-01-03",
                "endDate": "2027-01-03",
                "category": "chiusura",
                "serviceNote": "APERTURA ANC DA COMUNICARE",
            })

            pub = calendar_tools.publish_exports(root)
            assert len(pub["locked"]) == 0
            assert set(pub["written"]) == {
                "Calendario_Salo.docx",
                "Calendario_Salo.xlsx",
                "Calendario_Salo.pdf",
            }

            docx_path = root / "Calendario_Salo.docx"
            xlsx_path = root / "Calendario_Salo.xlsx"
            pdf_path = root / "Calendario_Salo.pdf"
            assert docx_path.is_file() and docx_path.stat().st_size > 2000
            assert xlsx_path.is_file() and xlsx_path.stat().st_size > 2000
            assert pdf_path.is_file() and pdf_path.stat().st_size > 2000

            # Verifica struttura DOCX valida e presenza logo + contenuti
            with zipfile.ZipFile(docx_path, "r") as zf:
                names = set(zf.namelist())
                assert "word/document.xml" in names
                assert "word/media/comune_salo_logo.png" in names
                xml_txt = zf.read("word/document.xml").decode("utf-8")
                assert "CALENDARIO EVENTI" in xml_txt
                assert "BOZZA INTERNA UFFICIO" in xml_txt
                assert "Concerto Gospel" in xml_txt
                assert "APERTURA ANC DA COMUNICARE" in xml_txt

            # Verifica Excel con 2 fogli e dati corretti
            wb = openpyxl.load_workbook(xlsx_path)
            assert wb.sheetnames == ["Calendario Eventi", "Riepilogo"]
            ws = wb["Calendario Eventi"]
            assert ws.max_row == 5  # 1 header + 4 eventi
            assert ws.auto_filter.ref is not None

            # Verifica PDF multipagina + testo
            with fitz.open(pdf_path) as doc:
                assert doc.page_count >= 2
                all_txt = "\n".join(p.get_text() for p in doc)
                assert "CALENDARIO EVENTI" in all_txt
                assert "Concerto Gospel" in all_txt

            # Verifica PDF pubblico esclude matrimoni, chiusure e bozze da confermare
            state = calendar_tools.get_calendar_state()
            pub_pdf = calendar_tools.build_pdf_bytes(state["events"], state["spaces"], state["meta"], public_mode=True)
            with fitz.open(stream=pub_pdf, filetype="pdf") as pdoc:
                pub_txt = "\n".join(p.get_text() for p in pdoc)
                assert "Concerto Gospel" in pub_txt
                assert "BOZZA INTERNA UFFICIO" not in pub_txt
                assert "Tedex Salo" not in pub_txt
                assert "MATRIMONIO" not in pub_txt

            # Round-trip Import da DOCX e da PDF in una seconda cartella pulita
            with tempfile.TemporaryDirectory(prefix="cal_reimport_") as sp2:
                root2 = Path(sp2)
                res_docx = calendar_tools.import_events_from_bytes("Calendario_Salo.docx", docx_path.read_bytes(), root2, commit=True)
                assert res_docx["sourceKind"] == "docx"
                assert res_docx["importedCount"] >= 4
                # Secondo import sullo stesso file non deve creare duplicati
                res_docx_again = calendar_tools.import_events_from_bytes("Calendario_Salo.docx", docx_path.read_bytes(), root2, commit=True)
                assert res_docx_again["importedCount"] == 0
                assert res_docx_again["duplicateCount"] >= 4

            with tempfile.TemporaryDirectory(prefix="cal_reimport_pdf_") as sp3:
                root3 = Path(sp3)
                res_pdf = calendar_tools.import_events_from_bytes("Calendario_Salo.pdf", pdf_path.read_bytes(), root3, commit=True)
                assert res_pdf["sourceKind"] == "pdf"
                assert res_pdf["importedCount"] >= 3
                loaded_pdf_events = calendar_tools.load_events(root3)
                draft_titles = [e["title"] for e in loaded_pdf_events if e["status"] == "da_confermare"]
                assert any("Tedex" in t for t in draft_titles)

    _with_isolated_env(_run)


def test_locked_file_and_readonly_resilience():
    def _run(_cfg_dir: Path):
        with tempfile.TemporaryDirectory(prefix="cal_lock_") as sp_dir:
            root = Path(sp_dir)
            calendar_tools.save_calendar_config({"rootDir": str(root), "autoExport": False})
            calendar_tools.save_event(root, {
                "title": "Riunione Giunta",
                "startDate": "2027-03-10",
                "endDate": "2027-03-10",
                "space": "Sala Giunta",
                "category": "istituzionale",
            })

            real_atomic = calendar_tools._atomic_write_bytes

            def flaky_write(path: Path, data: bytes):
                if path.suffix == ".docx":
                    raise PermissionError("File aperto in Word")
                return real_atomic(path, data)

            with mock.patch.object(calendar_tools, "_atomic_write_bytes", side_effect=flaky_write):
                pub = calendar_tools.publish_exports(root)
                assert len(pub["locked"]) == 1
                assert pub["locked"][0]["format"] == "docx"
                assert "Calendario_Eventi.xlsx" in pub["written"]
                assert "Calendario_Eventi.pdf" in pub["written"]

            # Simulazione cartella in sola lettura
            with mock.patch.object(calendar_tools, "check_folder_writable", return_value=False):
                st = calendar_tools.get_calendar_state()
                assert st["writable"] is False
                try:
                    calendar_tools.save_event(root, {"title": "Bloccato", "startDate": "2027-03-11"})
                    raise AssertionError("Atteso PermissionError su cartella sola lettura")
                except PermissionError:
                    pass

    _with_isolated_env(_run)


def main():
    test_single_folder_storage_crud_move_and_conflicts()
    test_exports_docx_xlsx_pdf_and_roundtrip_import()
    test_locked_file_and_readonly_resilience()
    print("OK — test_calendar_tools.py: tutti i test superati.")


if __name__ == "__main__":
    main()
