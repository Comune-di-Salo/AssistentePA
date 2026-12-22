"""Test unitari e di integrazione per il motore Calendario condiviso (engine/calendar_tools.py)."""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import zipfile
from datetime import date as dt_date, datetime as dt_datetime, timedelta as dt_timedelta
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
        real_window = calendar_tools.rolling_export_window
        # Orologio congelato: la finestra mobile di 6 mesi non deve dipendere dalla data di esecuzione.
        frozen = lambda today=None: real_window(today or __import__("datetime").date(2026, 12, 1))
        try:
            with mock.patch.object(calendar_tools, "rolling_export_window", side_effect=frozen):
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
                "space": "Biblioteca Auditorium",
                "category": "evento",
            }, repeat_weeks=4)
            assert len(saved_rec) == 4
            assert [e["startDate"] for e in saved_rec] == [
                "2027-02-03", "2027-02-10", "2027-02-17", "2027-02-24"
            ]

            # Evento sovrapposto in Biblioteca Auditorium il 3 febbraio (16:00-17:30 vs 17:00-18:30)
            calendar_tools.save_event(root, {
                "title": "Conferenza Futuristi",
                "startDate": "2027-02-03",
                "endDate": "2027-02-03",
                "startTime": "16:00",
                "endTime": "17:30",
                "space": "Biblioteca Auditorium",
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
            assert state["conflicts"][0]["space"] == "Biblioteca Auditorium"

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
                "space": "Fossa - Piazza V. Emanuele II",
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
                "Calendario_Salo.xlsx",
                "Calendario_Salo.docx",
                "Calendario_Salo_uso_interno.pdf",
                "Calendario_Salo_pubblico.pdf",
                "Calendario_Salo_ANC.pdf",
            }

            docx_path = root / "Calendario_Salo.docx"
            xlsx_path = root / "Calendario_Salo.xlsx"
            pdf_path = root / "Calendario_Salo_uso_interno.pdf"
            pdf_pub_path = root / "Calendario_Salo_pubblico.pdf"
            pdf_anc_path = root / "Calendario_Salo_ANC.pdf"
            assert docx_path.is_file() and docx_path.stat().st_size > 2000
            assert xlsx_path.is_file() and xlsx_path.stat().st_size > 2000
            assert pdf_path.is_file() and pdf_path.stat().st_size > 2000
            assert pdf_pub_path.is_file() and pdf_pub_path.stat().st_size > 1500
            assert pdf_anc_path.is_file() and pdf_anc_path.stat().st_size > 1500

            # Verifica struttura DOCX valida (A4 verticale, 6 colonne, logo + contenuti)
            with zipfile.ZipFile(docx_path, "r") as zf:
                names = set(zf.namelist())
                assert "word/document.xml" in names
                assert "word/media/comune_salo_logo.png" in names
                xml_txt = zf.read("word/document.xml").decode("utf-8")
                assert 'w:w="11906" w:h="16838"' in xml_txt
                assert 'w:orient="landscape"' not in xml_txt
                assert "CALENDARIO EVENTI" in xml_txt
                assert "BOZZA INTERNA UFFICIO" in xml_txt
                assert "ORARIO (DALLE – ALLE)" in xml_txt
                assert "EVENTO, DESCRIZIONE E LUOGO" in xml_txt
                assert "Concerto Gospel" in xml_txt
                assert "APERTURA ANC DA COMUNICARE" in xml_txt

            # Verifica Excel con 2 fogli, ordine colonne richiesto e dati corretti
            wb = openpyxl.load_workbook(xlsx_path)
            assert wb.sheetnames == ["Calendario Eventi", "Riepilogo"]
            ws = wb["Calendario Eventi"]
            assert ws.max_row == 5  # 1 header + 4 eventi
            assert ws.auto_filter.ref is not None
            hdr_vals = [ws.cell(row=1, column=i).value for i in range(1, 13)]
            assert hdr_vals[:3] == ["Mese", "Giorno settimana", "Numero giorno"]
            assert hdr_vals[5] == "Orario (dalle - alle)"
            assert hdr_vals[7:10] == ["Evento", "Descrizione", "Luogo / Spazio"]
            assert hdr_vals[11] == "Tag"

            # Verifica PDF uso interno A4 verticale multipagina + testo
            with fitz.open(pdf_path) as doc:
                assert doc.page_count >= 2
                assert doc[0].rect.height > doc[0].rect.width
                assert abs(doc[0].rect.width - 595.0) < 2.0 and abs(doc[0].rect.height - 842.0) < 2.0
                all_txt = " ".join("\n".join(p.get_text() for p in doc).split())
                assert "CALENDARIO EVENTI" in all_txt
                assert "Concerto Gospel" in all_txt
                assert "ORARIO" in all_txt

            # Verifica PDF pubblico in SharePoint esclude matrimoni, chiusure e bozze da confermare
            with fitz.open(pdf_pub_path) as pdoc:
                assert pdoc[0].rect.height > pdoc[0].rect.width
                assert abs(pdoc[0].rect.width - 595.0) < 2.0 and abs(pdoc[0].rect.height - 842.0) < 2.0
                pub_txt = " ".join("\n".join(p.get_text() for p in pdoc).split())
                assert "Concerto Gospel" in pub_txt
                assert "BOZZA INTERNA UFFICIO" not in pub_txt
                assert "TEDx Salò" not in pub_txt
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
                assert any("tedx" in t.lower() or "tedex" in t.lower() for t in draft_titles)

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
                # 1 docx calendario principale + 1 docx anno 2027 + 2 docx report sale principali (Centro_Sociale e Sala_Provveditori)
                assert {item["filename"] for item in pub["locked"]} == {
                    "Calendario_Eventi.docx",
                    "2027/Calendario_Eventi_2027.docx",
                    "Centro_Sociale.docx",
                    "Sala_Provveditori.docx",
                }
                assert {item["format"] for item in pub["locked"]} == {"docx"}
                assert "Calendario_Eventi.xlsx" in pub["written"]
                assert "Calendario_Eventi_uso_interno.pdf" in pub["written"]
                assert "Calendario_Eventi_pubblico.pdf" in pub["written"]
                assert "Calendario_Eventi_ANC.pdf" in pub["written"]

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


def test_spaces_migration_custom_duplicate_guard_and_cleanup():
    def _run(_cfg_dir: Path):
        with tempfile.TemporaryDirectory(prefix="cal_spaces_mig_") as sp_dir:
            root = Path(sp_dir)
            (root / "_dati_calendario").mkdir(parents=True, exist_ok=True)
            # Simula un vecchio spazi.json con Biblioteca e Centro Sociale generici
            legacy = [
                {"id": "sala_provveditori", "name": "Sala Provveditori", "color": "#00e600", "textColor": "#0b2e13", "domain": "spazi", "checkConflicts": True},
                {"id": "biblioteca", "name": "Biblioteca", "color": "#e81cff", "textColor": "#ffffff", "domain": "spazi", "checkConflicts": True},
                {"id": "centro_sociale", "name": "Centro Sociale", "color": "#00d4ff", "textColor": "#083344", "domain": "spazi", "checkConflicts": True},
            ]
            calendar_tools._atomic_write_json(root / "_dati_calendario" / "spazi.json", legacy)
            migrated = calendar_tools.load_spaces(root)
            names = [s["name"] for s in migrated]
            assert "Biblioteca Auditorium" in names
            assert "Biblioteca Spazio Bimbi" in names
            assert "Biblioteca Salotto Cultura" in names
            assert "Biblioteca Aula Corsi" in names
            assert "Centro Sociale Sala Conferenze" in names
            assert "Centro Sociale Saletta di ritrovo" in names
            assert "Centro Sociale Saletta Bar" in names
            assert "Centro Sociale Palestra" in names
            assert "Centro Sociale Segreteria" in names
            assert "Centro Sociale Locale adiacente alla segreteria" in names
            assert "Fossa - Piazza V. Emanuele II" in names
            assert "Biblioteca" not in names
            assert "Centro Sociale" not in names

            # Blocco doppione spazio (anche con variazione "dei" / maiuscole)
            try:
                calendar_tools.add_custom_space(root, "sala dei provveditori")
                raise AssertionError("Atteso ValueError per spazio duplicato")
            except ValueError as exc:
                assert "Sala Provveditori" in str(exc)

            # Aggiunta di un nuovo spazio Altro valido
            added = calendar_tools.add_custom_space(root, "Villa Galnica", color="#a855f7", domain="spazi")
            assert added["name"] == "Villa Galnica"

            # Pulizia automatica doppioni eventi (caso Concerto Gospel con virgolette/orari diversi)
            calendar_tools.save_event(root, {
                "title": 'Concerto Gospel a cura di "Academy Gospel Ensemble"',
                "startDate": "2026-12-24",
                "endDate": "2026-12-24",
                "startTime": "",
                "space": "Fossa - Piazza V. Emanuele II",
                "backupSpace": "Sala Provveditori",
            })
            calendar_tools.save_event(root, {
                "title": "Concerto Gospel a cura di “Academy Gospel Ensemble”",
                "startDate": "2026-12-24",
                "endDate": "2026-12-24",
                "startTime": "16:00",
                "space": "Fossa - Piazza V. Emanuele II",
                "backupSpace": "Sala Provveditori",
                "serviceNote": "ANC",
            })
            calendar_tools.save_calendar_config({"rootDir": str(root), "autoExport": False})
            st_before = calendar_tools.get_calendar_state()
            assert st_before["duplicateCount"] == 1
            assert st_before["conflicts"][0]["isDuplicate"] is True

            res_clean = calendar_tools.cleanup_duplicates(root)
            assert res_clean["removedCount"] == 1
            remaining = calendar_tools.load_events(root)
            assert len(remaining) == 1
            assert remaining[0]["startTime"] == "16:00"
            assert remaining[0]["serviceNote"] == "ANC"

            # Svuota calendario
            assert calendar_tools.clear_all_events(root) == 1
            assert len(calendar_tools.load_events(root)) == 0

    _with_isolated_env(_run)


def test_extended_events_schedule_holidays_conflicts_and_exports():
    def _run(_cfg_dir: Path):
        with tempfile.TemporaryDirectory(prefix="cal_ext_") as sp_dir:
            root = Path(sp_dir)
            calendar_tools.save_calendar_config({"rootDir": str(root), "autoExport": False})

            # Verifica festività italiane (Immacolata 8 dic, Epifania 6 gen, Pasqua/Pasquetta 2027)
            assert calendar_tools.is_italian_holiday(calendar_tools._parse_iso_date("2026-12-08")) is True
            assert calendar_tools.is_italian_holiday(calendar_tools._parse_iso_date("2027-01-06")) is True
            assert calendar_tools.is_italian_holiday(calendar_tools._parse_iso_date("2027-03-28")) is True  # Pasqua 2027
            assert calendar_tools.is_italian_holiday(calendar_tools._parse_iso_date("2027-03-29")) is True  # Pasquetta 2027
            assert calendar_tools.is_italian_holiday(calendar_tools._parse_iso_date("2026-12-10")) is False

            # Evento prolungato 30 nov 2026 -> 6 gen 2027 in sala interna: CHIUSO Lun-Ven, aperto Sab e Dom/Festivi
            saved = calendar_tools.save_event(root, {
                "title": "Mercatini di Natale",
                "startDate": "2026-11-30",
                "endDate": "2027-01-06",
                "extended": True,
                "schedule": {
                    "weekday": {"start": "", "end": ""},
                    "saturday": {"start": "10:00", "end": "20:00"},
                    "holiday": {"start": "10:00", "end": "19:00"},
                    "exceptions": "25 dic chiuso",
                },
                "space": "Sala Provveditori",
                "category": "manifestazione",
            })
            ext_ev = saved[0]
            assert ext_ev["extended"] is True
            summary = calendar_tools.format_extended_schedule_summary(ext_ev)
            assert "Lun–Ven chiuso" in summary
            assert "Sab 10:00–20:00" in summary
            assert "Dom e festivi 10:00–19:00" in summary
            assert "25 dic chiuso" in summary

            # Evento giovedì 10 dic (feriale: mercatino chiuso -> NESSUN conflitto!)
            calendar_tools.save_event(root, {
                "title": "Riunione feriale",
                "startDate": "2026-12-10",
                "endDate": "2026-12-10",
                "startTime": "15:00",
                "endTime": "17:00",
                "space": "Sala Provveditori",
            })
            # Evento martedì 8 dic (Immacolata = festivo: mercatino aperto 10-19 -> CONFLITTO!)
            calendar_tools.save_event(root, {
                "title": "Evento Immacolata",
                "startDate": "2026-12-08",
                "endDate": "2026-12-08",
                "startTime": "15:00",
                "endTime": "17:00",
                "space": "Sala Provveditori",
            })
            st = calendar_tools.get_calendar_state()
            assert len(st["conflicts"]) == 1
            assert st["conflicts"][0]["date"] == "2026-12-08"

            # Export DOCX, XLSX, PDF: fascia mensile dedicata + 1 riga sola in Excel!
            pub = calendar_tools.publish_exports(root)
            assert len(pub["locked"]) == 0
            with zipfile.ZipFile(root / "Calendario_Eventi.docx", "r") as zf:
                xml_txt = zf.read("word/document.xml").decode("utf-8")
                assert "EVENTI PROLUNGATI" in xml_txt
                assert "APERTURA: Mercatini di Natale" in xml_txt
                assert "CHIUSURA: Mercatini di Natale" in xml_txt
            wb = openpyxl.load_workbook(root / "Calendario_Eventi.xlsx")
            ws = wb["Calendario Eventi"]
            assert ws.max_row == 4  # 1 header + 3 eventi (il prolungato è 1 riga sola!)
            with fitz.open(root / "Calendario_Eventi_uso_interno.pdf") as doc:
                txt = " ".join("\n".join(p.get_text() for p in doc).split())
                assert "EVENTI PROLUNGATI" in txt
                assert "Sab 10:00–20:00" in txt

    _with_isolated_env(_run)


def test_text_normalization_classification_and_anc_exports():
    def _run(_cfg_dir: Path):
        with tempfile.TemporaryDirectory(prefix="cal_anc_") as sp_dir:
            root = Path(sp_dir)
            calendar_tools.save_calendar_config({"rootDir": str(root), "autoExport": False})

            # Normalizzazione automatica testi (TUTTO MAIUSCOLO -> Sentence case + sigle preservate)
            assert calendar_tools.normalize_calendar_text("CONCERTO STRAORDINARIO DI NATALE A SALÒ", is_title=True) == "Concerto straordinario di Natale a Salò"
            assert calendar_tools.normalize_calendar_text("corso **scrittura** autobiografica cps", is_title=True) == "Corso scrittura autobiografica CPS"
            assert calendar_tools.normalize_calendar_text("SERATE CAI", is_title=True) == "Serate CAI"

            # Evento privato (condominiale) vs evento pubblico con ANC
            ev_cond = calendar_tools.save_event(root, {
                "title": "RIUNIONE CONDOMINIALE VIA GARIBALDI",
                "startDate": "2027-04-10",
                "endDate": "2027-04-10",
                "category": "condominiale",
                "space": "Centro Sociale Saletta di ritrovo",
                "ancRequested": False,
            })[0]
            assert ev_cond["visibility"] == "privato"
            assert ev_cond["nature"] == "terzi"
            assert ev_cond["title"] == "Riunione condominiale via garibaldi"

            ev_anc = calendar_tools.save_event(root, {
                "title": "PRESENTAZIONE LIBRO IN BIBLIOTECA",
                "startDate": "2027-04-12",
                "endDate": "2027-04-12",
                "startTime": "18:00",
                "category": "incontro",
                "nature": "comunale",
                "visibility": "pubblico",
                "tags": ["Cultura", "Salò in Scena"],
                "space": "Biblioteca Auditorium",
                "ancRequested": True,
                "ancNotes": "Apertura sala ore 17:30 e chiusura finale",
            })[0]
            assert ev_anc["ancRequested"] is True
            assert "Apertura sala ore 17:30" in ev_anc["ancNotes"]

            st = calendar_tools.get_calendar_state()
            # File dedicati ANC (PDF, DOCX, XLSX): includono SOLO ev_anc e NON ev_cond!
            anc_pdf = calendar_tools.build_anc_pdf_bytes(st["events"], st["meta"])
            with fitz.open(stream=anc_pdf, filetype="pdf") as doc:
                txt = " ".join("\n".join(p.get_text() for p in doc).split())
                assert "CALENDARIO RICHIESTE ANC" in txt
                assert "Presentazione libro in biblioteca" in txt
                assert "Apertura sala ore 17:30" in txt
                assert "Riunione condominiale" not in txt

            anc_docx = calendar_tools.build_anc_docx_bytes(st["events"], st["meta"])
            with zipfile.ZipFile(io.BytesIO(anc_docx), "r") as zf:
                xml_txt = zf.read("word/document.xml").decode("utf-8")
                assert "CALENDARIO RICHIESTE ANC" in xml_txt
                assert "Presentazione libro in biblioteca" in xml_txt
                assert "Riunione condominiale" not in xml_txt

            anc_xlsx = calendar_tools.build_anc_xlsx_bytes(st["events"], st["meta"])
            wb = openpyxl.load_workbook(io.BytesIO(anc_xlsx))
            ws = wb["Richieste ANC"]
            assert ws.max_row == 2  # 1 header + 1 sola richiesta ANC!

            # PDF pubblico esclude ev_cond (privato) ma include ev_anc (pubblico)
            pub_pdf = calendar_tools.build_pdf_bytes(st["events"], st["spaces"], st["meta"], public_mode=True)
            with fitz.open(stream=pub_pdf, filetype="pdf") as pdoc:
                ptxt = " ".join("\n".join(p.get_text() for p in pdoc).split())
                assert "Presentazione libro in biblioteca" in ptxt
                assert "Riunione condominiale" not in ptxt

            # Test validazione obbligatoria Confermato vs Da confermare + missingFields + notifica ANC 1 clic
            assert "Organizzatore" in calendar_tools.get_missing_event_fields(ev_anc)
            assert "Ora fine" in calendar_tools.get_missing_event_fields(ev_anc)

            try:
                calendar_tools.save_event(
                    root,
                    {
                        "title": "Evento confermato incompleto",
                        "startDate": "2027-05-01",
                        "endDate": "2027-05-01",
                        "space": "Fossa - Piazza V. Emanuele II",
                        "status": "confermato",
                    },
                    validate_required=True,
                )
                raise AssertionError("Atteso ValueError per campi obbligatori mancanti su evento confermato")
            except ValueError as exc:
                assert "Ora inizio" in str(exc) and "Organizzatore" in str(exc)

            # Da confermare: obbligatori solo Titolo, Date, Spazio e Note interne ufficio
            try:
                calendar_tools.save_event(
                    root,
                    {
                        "title": "Bozza senza note",
                        "startDate": "2027-05-02",
                        "endDate": "2027-05-02",
                        "space": "Fossa - Piazza V. Emanuele II",
                        "status": "da_confermare",
                    },
                    validate_required=True,
                )
                raise AssertionError("Atteso ValueError per Note interne ufficio mancanti su bozza")
            except ValueError as exc:
                assert "Note interne ufficio" in str(exc)

            saved_draft = calendar_tools.save_event(
                root,
                {
                    "title": "Bozza completa",
                    "startDate": "2027-05-02",
                    "endDate": "2027-05-02",
                    "space": "Fossa - Piazza V. Emanuele II",
                    "status": "da_confermare",
                    "internalNotes": "In attesa conferma associazione",
                },
                validate_required=True,
            )[0]
            assert saved_draft["missingFields"] == []

            # Notifica ANC in 1 clic
            assert ev_anc["ancNotified"] is False
            marked = calendar_tools.mark_anc_notified(root, ev_anc["id"], notified=True)
            assert marked["ancNotified"] is True
            assert marked["ancNotifiedAt"] != ""
            reloaded_anc = next(e for e in calendar_tools.load_events(root) if e["id"] == ev_anc["id"])
            assert reloaded_anc["ancNotified"] is True

    _with_isolated_env(_run)


def test_multiformat_importers_and_excel_grid():
    def _run(_cfg_dir: Path):
        spaces = [dict(s) for s in calendar_tools.DEFAULT_SPACES]

        # 1) PDF classico verticale: continuazione tra pagine + ANC allineato al 2° evento + orari virgola + FOSSA
        doc = fitz.open()
        p1 = doc.new_page(width=595, height=842)
        p1.insert_text((105, 62), "DICEMBRE 2026", fontsize=14)
        p1.insert_text((34, 120), "11", fontsize=11)
        p1.insert_text((62, 120), "VEN", fontsize=10)
        p1.insert_text((105, 118), "Venerdì 11 dicembre ore 16,30", fontsize=10)
        p1.insert_text((105, 134), "Incontro mattutino", fontsize=10)
        p1.insert_text((105, 150), "BIBLIOTECA", fontsize=10)
        # Secondo evento stesso giorno con ANC allineato verticalmente al 2° blocco
        p1.insert_text((105, 220), "Venerdì 11 dicembre | ore 20,30", fontsize=10)
        p1.insert_text((105, 236), "Dalle 18 alle 22.00 apertura", fontsize=10)
        p1.insert_text((105, 252), '"Da Barbie a Oppenheimer"', fontsize=10)
        p1.insert_text((445, 230), "ANC", fontsize=10)
        # Evento a cavallo pagina 1 -> pagina 2
        p1.insert_text((34, 760), "13", fontsize=11)
        p1.insert_text((62, 760), "DOM", fontsize=10)
        p1.insert_text((105, 760), "Domenica 13 dicembre ore 17.00", fontsize=10)
        p1.insert_text((105, 776), "MERCATINO VINTAGE", fontsize=10)
        p2 = doc.new_page(width=595, height=842)
        p2.insert_text((105, 60), "FOSSA", fontsize=10)
        pdf_bytes = doc.tobytes()
        doc.close()

        res_pdf = calendar_tools.import_events_from_bytes("classico.pdf", pdf_bytes, mode="local")
        assert res_pdf["engineUsed"] == "local"
        assert res_pdf["parsedCount"] == 3
        ev_map = {e["title"]: e for e in res_pdf["events"]}
        barbie = next(e for e in res_pdf["events"] if "barbie" in e["title"].lower())
        assert barbie["startTime"] == "20:30"
        assert "18" in barbie["openingTime"] and "apertura" in barbie["openingTime"].lower()
        assert barbie["ancRequested"] is True
        incontro = next(e for e in res_pdf["events"] if "incontro" in e["title"].lower())
        assert incontro["startTime"] == "16:30"
        assert incontro["ancRequested"] is False  # ANC era allineato al 2° evento, non al 1°!
        mercatino = next(e for e in res_pdf["events"] if "mercatino" in e["title"].lower())
        assert mercatino["startDate"] == "2026-12-13"
        assert mercatino["space"] == "Fossa - Piazza V. Emanuele II"

        # 2) DOCX con <w:br/>, evidenziazioni e spazi multipli
        doc_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
        <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
          <w:body>
            <w:tbl>
              <w:tr><w:tc><w:p><w:r><w:t>GENNAIO 2027</w:t></w:r></w:p></w:tc></w:tr>
              <w:tr>
                <w:tc><w:p><w:r><w:t>15</w:t></w:r></w:p></w:tc>
                <w:tc><w:p><w:r><w:t>VEN</w:t></w:r></w:p></w:tc>
                <w:tc>
                  <w:p>
                    <w:r><w:rPr><w:highlight w:val="green"/></w:rPr><w:t>Sala provveditori</w:t></w:r>
                    <w:r><w:t>MOSTRA ARTE SALÒ</w:t><w:br/><w:t>ore 18.00</w:t></w:r>
                  </w:p>
                  <w:p/>
                  <w:p>
                    <w:r><w:rPr><w:color w:val="CC0000"/></w:rPr><w:t>Spettacolo da definire</w:t><w:br/><w:t>Sala Provveditori + sala giunta</w:t></w:r>
                  </w:p>
                </w:tc>
                <w:tc><w:p><w:r><w:t>ANC</w:t></w:r></w:p></w:tc>
              </w:tr>
            </w:tbl>
          </w:body>
        </w:document>"""
        docx_buf = io.BytesIO()
        with zipfile.ZipFile(docx_buf, "w") as zf:
            zf.writestr("word/document.xml", doc_xml.encode("utf-8"))
        res_docx = calendar_tools.import_events_from_bytes("classico.docx", docx_buf.getvalue(), mode="local")
        assert res_docx["parsedCount"] == 2
        mostra = next(e for e in res_docx["events"] if "mostra" in e["title"].lower())
        assert mostra["space"] == "Sala Provveditori"
        assert mostra["startTime"] == "18:00"
        spett = next(e for e in res_docx["events"] if "spettacolo" in e["title"].lower())
        assert spett["status"] == "da_confermare"
        assert "Sala Giunta" in spett["internalNotes"] or spett["backupSpace"] == "Sala Giunta"

        # 3) Excel griglia settimanale stile Centro Sociale (riga 1 giorni, riga 2 sale, riga 3+ fasce orarie)
        wb = openpyxl.Workbook()
        ws1 = wb.active
        ws1.title = "23 febbraio- 1 marzo 2026"
        ws1.cell(1, 2, "Orario")
        ws1.cell(1, 3, "23 Lunedì")
        ws1.cell(1, 4, "24 Martedì")
        ws1.cell(1, 5, "25 Mercoledì")
        ws1.cell(1, 6, "28 Sabato")
        ws1.cell(1, 8, "29 Domenica")  # Refuso reale: 2026 non è bisestile -> 01/03/2026!
        # Riga 2: intestazione sale per ciascun giorno
        ws1.cell(2, 3, "Sala CONFERENZE")
        ws1.cell(2, 4, "Sala CONFERENZE")
        ws1.cell(2, 5, "Sala CONFERENZE")
        ws1.cell(2, 6, "Sala CONFERENZE")
        ws1.cell(2, 7, "Saletta Bar")
        ws1.cell(2, 8, "Sala CONFERENZE")
        # Sabato 28: evento multi-slot con drag-fill onda1/onda2 su due sale (col 6 e col 7)
        ws1.cell(3, 2, "09:00 - 10:00")
        ws1.cell(4, 2, "10:00 - 11:00")
        ws1.cell(3, 6, "onda1")
        ws1.cell(4, 6, "onda2")
        ws1.cell(3, 7, "onda1")
        ws1.cell(4, 7, "onda2")
        # Sabato 28: evento annullato e uno da confermare (????)
        ws1.cell(5, 2, "14:00 - 15:00")
        ws1.cell(5, 6, "Riunione condominio annullata")
        ws1.cell(6, 2, "15:00 - 16:00")
        ws1.cell(6, 6, "Incontro associazione ???? NO PAGAMENTO")
        # Domenica 1 marzo: nota orchestra alle 09:00 + ballo 15:00-17:00
        ws1.cell(3, 8, "15:00-19:00 ORCHESTRA MARCO")
        ws1.cell(6, 8, "Ballo liscio con orchestra")
        ws1.cell(7, 2, "16:00 - 17:00")
        ws1.cell(7, 8, "Ballo liscio con orchestra")

        # Secondo foglio con refuso mese + anno mancante (inferito dal foglio 1) + Orario spostato a colonna 5
        ws2 = wb.create_sheet("1-7 stettembre")
        ws2.cell(1, 5, "Orario")
        ws2.cell(1, 6, "1 Martedì")
        ws2.cell(1, 7, "2 Mercoledì")
        ws2.cell(1, 8, "3 Giovedì")
        ws2.cell(1, 9, "4 Venerdì")
        ws2.cell(1, 10, "5 Sabato")
        for c_i in range(6, 11):
            ws2.cell(2, c_i, "Sala CONFERENZE")
        ws2.cell(3, 5, "18:00 - 19:00")
        ws2.cell(4, 5, "19:00 - 20:00")
        ws2.cell(5, 5, "20:00 - 21:00")
        ws2.cell(5, 7, "20:30 Conferenza serale")

        xlsx_buf = io.BytesIO()
        wb.save(xlsx_buf)
        res_xlsx = calendar_tools.import_events_from_bytes("PLANNING_2026.xlsx", xlsx_buf.getvalue(), mode="local")
        assert res_xlsx["engineUsed"] == "local"
        assert any("29 Domenica" in w and "01/03/2026" in w for w in res_xlsx["warnings"])
        # Multi-sala su Sabato 28 produce 2 eventi (uno per sala) con fascia fusa 09:00-11:00
        onda_evs = [e for e in res_xlsx["events"] if "onda" in e["title"].lower()]
        assert len(onda_evs) == 2
        assert {e["space"] for e in onda_evs} == {"Centro Sociale Sala Conferenze", "Centro Sociale Saletta Bar"}
        assert all(e["startTime"] == "09:00" and e["endTime"] == "11:00" for e in onda_evs)
        ann = next(e for e in res_xlsx["events"] if "condominio" in e["title"].lower())
        assert ann["status"] == "annullato"
        bozza = next(e for e in res_xlsx["events"] if "associazione" in e["title"].lower())
        assert bozza["status"] == "da_confermare"
        assert "no pagamento" in bozza["internalNotes"].lower()
        ballo = next(e for e in res_xlsx["events"] if "ballo" in e["title"].lower())
        assert ballo["startDate"] == "2026-03-01"
        assert "orchestra marco" in (ballo["organizer"] + " " + ballo["description"]).lower()
        assert ballo["endTime"] == "19:00"
        sett_ev = next(e for e in res_xlsx["events"] if "conferenza serale" in e["title"].lower())
        assert sett_ev["startDate"] == "2026-09-02"
        assert sett_ev["startTime"] == "20:30"

        # 4) Excel tabellare round-trip (Calendario_Eventi.xlsx di Assistente PA)
        exported_xlsx = calendar_tools.build_xlsx_bytes(
            [calendar_tools.normalize_event({
                "title": "Rassegna estiva",
                "description": "Serata musicale",
                "startDate": "2027-07-10",
                "endDate": "2027-07-10",
                "startTime": "21:00",
                "endTime": "23:00",
                "space": "Piazza Vittoria",
                "category": "evento",
                "organizer": "Comune",
                "ancRequested": True,
                "ancNotes": "Presidio evento",
            }, spaces)],
            spaces,
            {"title": "CALENDARIO EVENTI"},
        )
        res_xlsx_tab = calendar_tools.import_events_from_bytes("Calendario_Eventi.xlsx", exported_xlsx, mode="local")
        assert res_xlsx_tab["parsedCount"] == 1
        assert res_xlsx_tab["events"][0]["title"] == "Rassegna estiva"
        assert res_xlsx_tab["events"][0]["ancRequested"] is True

        # 5) ICS / ICAL / VCS (singolo evento + ricorrente RRULE con EXDATE + giornata intera)
        ics_text = "\r\n".join([
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "BEGIN:VEVENT",
            "DTSTART:20270301T170000",
            "DTEND:20270301T183000",
            "RRULE:FREQ=WEEKLY;COUNT=3",
            "EXDATE:20270308T170000",
            "SUMMARY:Corso lettura",
            "DESCRIPTION:Laboratorio settimanale",
            "LOCATION:Biblioteca Auditorium",
            "CATEGORIES:Cultura",
            "END:VEVENT",
            "BEGIN:VEVENT",
            "DTSTART;VALUE=DATE:20270425",
            "DTEND;VALUE=DATE:20270426",
            "SUMMARY:Festa della Liberazione",
            "LOCATION:Piazza Vittoria",
            "END:VEVENT",
            "END:VCALENDAR",
        ]).encode("utf-8")
        res_ics = calendar_tools.import_events_from_bytes("invito.ics", ics_text, mode="local")
        assert res_ics["sourceKind"] == "ics"
        assert res_ics["parsedCount"] == 3  # 2 occorrenze Corso lettura (8 marzo escluso) + 25 aprile
        corso_dates = sorted(e["startDate"] for e in res_ics["events"] if "corso lettura" in e["title"].lower())
        assert corso_dates == ["2027-03-01", "2027-03-15"]
        lib = next(e for e in res_ics["events"] if "liberazione" in e["title"].lower())
        assert lib["startDate"] == "2027-04-25" and lib["endDate"] == "2027-04-25"

        # 6) CSV italiano con punto e virgola
        csv_bytes = (
            "Data;Ora inizio;Ora fine;Evento;Luogo;Organizzatore;ANC\n"
            "18/05/2027;10:00;12:00;Consiglio dei ragazzi;Sala Provveditori;Comune;Sì - Apertura sala\n"
        ).encode("utf-8")
        res_csv = calendar_tools.import_events_from_bytes("eventi.csv", csv_bytes, mode="local")
        assert res_csv["sourceKind"] == "csv"
        assert res_csv["parsedCount"] == 1
        assert res_csv["events"][0]["startDate"] == "2027-05-18"
        assert res_csv["events"][0]["space"] == "Sala Provveditori"
        assert res_csv["events"][0]["ancRequested"] is True

        # 7) JSON (singolo evento) e XML (xCal + generico)
        json_bytes = (
            '{"title": "Assemblea soci", "startDate": "2027-06-03", "startTime": "18:00", '
            '"location": "Sala Giunta", "status": "da_confermare"}'
        ).encode("utf-8")
        res_json = calendar_tools.import_events_from_bytes("evento.json", json_bytes, mode="local")
        assert res_json["sourceKind"] == "json"
        assert res_json["parsedCount"] == 1
        assert res_json["events"][0]["space"] == "Sala Giunta"
        assert res_json["events"][0]["status"] == "da_confermare"

        xml_bytes = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            "<calendario><evento>"
            "<titolo>Saggio musicale</titolo><data>2027-06-20</data><ora_inizio>20:30</ora_inizio>"
            "<luogo>Duomo</luogo><organizzatore>Banda di Salò</organizzatore>"
            "</evento></calendario>"
        ).encode("utf-8")
        res_xml = calendar_tools.import_events_from_bytes("calendario.xml", xml_bytes, mode="local")
        assert res_xml["sourceKind"] == "xml"
        assert res_xml["parsedCount"] == 1
        assert res_xml["events"][0]["space"] == "Duomo"

    _with_isolated_env(_run)


def test_auto_ai_escalation_ocr_before_ai_and_selective_commit():
    def _run(_cfg_dir: Path):
        import calendar_importers
        import pii_ocr
        import trasparenza_assistant

        # Crea un PDF "scansionato" (pagina vuota senza testo -> pages_to_ocr la marca da OCR)
        scan_doc = fitz.open()
        scan_doc.new_page(width=595, height=842)
        scanned_pdf_bytes = scan_doc.tobytes()
        scan_doc.close()

        # 1) Se PDF scansionato e modelli OCR mancanti -> errore chiaro e AI NON chiamata
        with (
            mock.patch.object(config_store, "get_effective_api_keys", return_value=[{"provider": "gemini", "key": "fake-key"}]),
            mock.patch.object(trasparenza_assistant, "check_internet_connection", return_value={"online": True}),
            mock.patch.object(pii_ocr, "pages_to_ocr", return_value=[0]),
            mock.patch.object(pii_ocr, "ocr_pdf", return_value={"available": False, "pages": {}, "ocr_pages": []}),
            mock.patch.object(trasparenza_assistant, "generate_gemini_response") as ai_mock,
        ):
            try:
                calendar_tools.import_events_from_bytes("scansione.pdf", scanned_pdf_bytes, mode="auto")
                raise AssertionError("Atteso ValueError quando mancano i modelli OCR locali su PDF scansionato")
            except ValueError as exc:
                assert "ocr" in str(exc).lower()
            ai_mock.assert_not_called()

        # 2) PDF scansionato con OCR disponibile -> esegue SEMPRE prima OCR interno e manda SOLO testo estratto all'AI
        captured_prompts: list[str] = []

        def fake_ai(messages, **_kwargs):
            captured_prompts.append(messages[0]["parts"][0]["text"])
            payload = (
                '{"events": [{'
                '"title": "Convegno lago di Garda", '
                '"description": "Incontro pubblico sulla mobilità", '
                '"startDate": "2027-09-14", "endDate": "2027-09-14", '
                '"startTime": "18:00", "endTime": "20:00", '
                '"space": "Sala Provveditori", "category": "incontro", '
                '"nature": "comunale", "visibility": "pubblico", '
                '"organizer": "Comune", "status": "confermato", '
                '"ancRequested": true, "ancNotes": "Apertura sala ore 17:30", '
                '"campiEstraneiIgnorati": "dati personali inutili"'
                "}]}"
            )
            return payload, "gemini-2.5-flash", "Google Gemini"

        with (
            mock.patch.object(config_store, "get_effective_api_keys", return_value=[{"provider": "gemini", "key": "fake-key"}]),
            mock.patch.object(trasparenza_assistant, "check_internet_connection", return_value={"online": True}),
            mock.patch.object(pii_ocr, "pages_to_ocr", return_value=[0]),
            mock.patch.object(
                pii_ocr,
                "ocr_pdf",
                return_value={
                    "available": True,
                    "pages": {0: {"text": "14 settembre 2027 ore 18:00 Convegno lago di Garda - Sala Provveditori (ANC apertura 17:30)"}},
                    "ocr_pages": [0],
                },
            ) as ocr_mock,
            mock.patch.object(trasparenza_assistant, "generate_gemini_response", side_effect=fake_ai),
        ):
            res_ai = calendar_tools.import_events_from_bytes("scansione.pdf", scanned_pdf_bytes, mode="auto")
            ocr_mock.assert_called_once()
            assert res_ai["engineUsed"] == "ai"
            assert res_ai["ocrUsed"] is True
            assert res_ai["modelUsed"] == "gemini-2.5-flash"
            assert len(captured_prompts) == 1
            assert "Convegno lago di Garda" in captured_prompts[0]
            assert res_ai["parsedCount"] == 1
            ev = res_ai["events"][0]
            assert ev["title"] == "Convegno lago di Garda"
            assert ev["space"] == "Sala Provveditori"
            assert ev["ancRequested"] is True
            assert "campiEstraneiIgnorati" not in ev

        # 3) Commit selettivo + deduplicazione incrociata tra file Comune e file Centro Sociale
        with tempfile.TemporaryDirectory(prefix="cal_sel_commit_") as sp_dir:
            root = Path(sp_dir)
            calendar_tools.save_calendar_config({"rootDir": str(root), "autoExport": False})
            calendar_tools.save_event(root, {
                "title": "Da Itaca a Cefalonia - Cristina De Rossi",
                "startDate": "2026-12-04",
                "endDate": "2026-12-04",
                "startTime": "20:30",
                "space": "Centro Sociale Sala Conferenze",
            })
            # Tentativo commit selettivo con 1 duplicato (con refuso) + 1 evento nuovo
            res_commit = calendar_tools.commit_imported_events(root, [
                {
                    "title": "Da itaca a cefalionia Cristina de Rossi",
                    "startDate": "2026-12-04",
                    "endDate": "2026-12-04",
                    "startTime": "20:30",
                    "space": "Centro Sociale Sala Conferenze",
                },
                {
                    "title": "Nuovo evento selezionato",
                    "startDate": "2026-12-18",
                    "endDate": "2026-12-18",
                    "startTime": "17:00",
                    "space": "Biblioteca Auditorium",
                },
            ])
            assert res_commit["importedCount"] == 1
            assert res_commit["duplicateCount"] == 1
            loaded = calendar_tools.load_events(root)
            assert len(loaded) == 2

    _with_isolated_env(_run)



# ---------------------------------------------------------------------------
# Punto 9: anagrafica spazi, "Altro" e normalizzazione
# ---------------------------------------------------------------------------

def test_default_spaces_cleanup_and_aliases():
    names = [s["name"] for s in calendar_tools.DEFAULT_SPACES]
    for removed in ("Saletta Vantini", "Piazza V. Emanuele II", "Fossa Piazza Vittorio Emanuele II",
                    "Oratorio di Villa di Sal\u00f2", "Palestra comunale"):
        assert removed not in names
    assert "Centro Sociale Sala Conferenze" in names
    assert "Centro Sociale Sala CONFERENZE" not in names
    assert "Fossa - Piazza V. Emanuele II" in names
    assert "Biblioteca Aula Corsi" in names

    def _run(_cfg_dir: Path):
        with tempfile.TemporaryDirectory(prefix="cal_spaces_old_") as sp_dir:
            root = Path(sp_dir)
            (root / "_dati_calendario").mkdir(parents=True, exist_ok=True)
            old = [
                {"id": "saletta_vantini", "name": "Saletta Vantini", "color": "#4ade80", "textColor": "#000000", "domain": "spazi", "checkConflicts": True},
                {"id": "piazza_emanuele", "name": "Piazza V. Emanuele II", "color": "#e2e8f0", "textColor": "#1e293b", "domain": "manifestazioni", "checkConflicts": False},
                {"id": "fossa_piazza_vittorio_emanuele", "name": "Fossa Piazza Vittorio Emanuele II", "color": "#e2e8f0", "textColor": "#1e293b", "domain": "manifestazioni", "checkConflicts": False},
                {"id": "oratorio_villa", "name": "Oratorio di Villa di Sal\u00f2", "color": "#e2e8f0", "textColor": "#1e293b", "domain": "manifestazioni", "checkConflicts": False},
                {"id": "palestra_comunale", "name": "Palestra comunale", "color": "#fed7aa", "textColor": "#7c2d12", "domain": "palestre", "checkConflicts": True},
                {"id": "centro_sociale_sala_conferenze", "name": "Centro Sociale Sala CONFERENZE", "color": "#00d4ff", "textColor": "#083344", "domain": "spazi", "checkConflicts": True},
                {"id": "sala_giunta", "name": "Sala Giunta", "color": "#22c55e", "textColor": "#0b2e13", "domain": "spazi", "checkConflicts": True},
            ]
            calendar_tools._atomic_write_json(root / "_dati_calendario" / "spazi.json", old)
            names2 = [s["name"] for s in calendar_tools.load_spaces(root)]
            assert names2.count("Fossa - Piazza V. Emanuele II") == 1
            assert "Centro Sociale Sala Conferenze" in names2
            for gone in ("Saletta Vantini", "Piazza V. Emanuele II", "Fossa Piazza Vittorio Emanuele II",
                         "Oratorio di Villa di Sal\u00f2", "Palestra comunale"):
                assert gone not in names2
            # eventi storici con il vecchio nome vengono ricondotti alla voce ufficiale
            ev = calendar_tools.normalize_event({"title": "Mercatino", "startDate": "2027-02-01",
                                                 "space": "Fossa Piazza Vittorio Emanuele II"}, calendar_tools.load_spaces(root))
            assert ev["space"] == "Fossa - Piazza V. Emanuele II"
            ev = calendar_tools.normalize_event({"title": "X", "startDate": "2027-02-01",
                                                 "space": "centro sociale sala CONFERENZE"}, calendar_tools.load_spaces(root))
            assert ev["space"] == "Centro Sociale Sala Conferenze"

            # Verifica rimozione voci obsolete indipendentemente dall'id e Title Case esatto
            (root / "_dati_calendario").mkdir(parents=True, exist_ok=True)
            custom_id_old = [
                {"id": "custom_palestra", "name": "Pelestra Comunelae", "color": "#fed7aa", "textColor": "#7c2d12", "domain": "palestre", "checkConflicts": True},
                {"id": "custom_cs", "name": "CENTRO SOCIALE SALA CONFERENZE", "color": "#00d4ff", "textColor": "#083344", "domain": "spazi", "checkConflicts": True},
            ]
            calendar_tools._atomic_write_json(root / "_dati_calendario" / "spazi.json", custom_id_old)
            migrated_custom = [s["name"] for s in calendar_tools.load_spaces(root)]
            assert "Pelestra Comunelae" not in migrated_custom
            assert "Centro Sociale Sala Conferenze" in migrated_custom
            assert "Fossa - Piazza V. Emanuele II" in migrated_custom
            assert "Biblioteca Aula Corsi" in migrated_custom

            # Verifica che un spazi.json gia' migrato ai 3 precedenti spazi Biblioteca riceva Biblioteca Aula Corsi
            # senza mai toccare o riscrivere i file evt_*.json storici esistenti
            events_dir = root / "_dati_calendario" / "eventi"
            events_dir.mkdir(parents=True, exist_ok=True)
            legacy_evt_path = events_dir / "evt_20260110_legacy01.json"
            legacy_evt_raw = (
                '{\n  "id": "evt_20260110_legacy01",\n  "title": "Storico Biblioteca",\n'
                '  "startDate": "2026-01-10",\n  "space": "Biblioteca"\n}'
            ).encode("utf-8")
            legacy_evt_path.write_bytes(legacy_evt_raw)
            prior_bib_spaces = [
                {"id": "biblioteca_auditorium", "name": "Biblioteca Auditorium", "color": "#e81cff", "textColor": "#ffffff", "domain": "spazi", "checkConflicts": True},
                {"id": "biblioteca_spazio_bimbi", "name": "Biblioteca Spazio Bimbi", "color": "#d946ef", "textColor": "#ffffff", "domain": "spazi", "checkConflicts": True},
                {"id": "biblioteca_salotto_cultura", "name": "Biblioteca Salotto Cultura", "color": "#c026d3", "textColor": "#ffffff", "domain": "spazi", "checkConflicts": True},
            ]
            calendar_tools._atomic_write_json(root / "_dati_calendario" / "spazi.json", prior_bib_spaces)
            bib_aligned = [s["name"] for s in calendar_tools.load_spaces(root)]
            assert "Biblioteca Aula Corsi" in bib_aligned
            assert legacy_evt_path.read_bytes() == legacy_evt_raw

    _with_isolated_env(_run)


def test_space_fuzzy_resolution_thresholds():
    import calendar_importers
    from core import ai_adapter

    spaces = [dict(s) for s in calendar_tools.DEFAULT_SPACES]
    assert calendar_tools.resolve_space_name("Sala Provveditori", spaces)["status"] == "exact"
    r = calendar_tools.resolve_space_name("Sala Provvedditori", spaces)  # refuso
    assert r["status"] == "auto" and r["name"] == "Sala Provveditori"
    r = calendar_tools.resolve_space_name("Auditorium Ceccato", spaces)
    assert r["status"] in ("auto", "ambiguous") and r["name"] == "Auditorium P. Ceccato"
    r = calendar_tools.resolve_space_name("Villa Galnica", spaces)
    assert r["status"] == "none" and r["name"] == "Villa Galnica"
    # Nessuna voce creata automaticamente: il testo libero resta tale
    assert calendar_tools.canonical_space_name("Villa Galnica", spaces) == "Villa Galnica"

    # Dubbio semantico (0.70 <= score < 0.90) in fase di importazione -> chiama match_room_name dall'adapter AI centrale
    calendar_importers._AI_SPACE_CACHE.clear()
    with mock.patch.object(ai_adapter, "match_room_name", return_value="Centro Sociale Saletta di ritrovo") as m_ai:
        matched = calendar_importers._match_space_to_catalog("Saletta Ritrovo Sociale", spaces)
        assert matched == "Centro Sociale Saletta di ritrovo"
        m_ai.assert_called_once()

    # Nessuna corrispondenza plausibile -> mantiene testo non mappato senza aggiungerlo a DEFAULT_SPACES
    calendar_importers._AI_SPACE_CACHE.clear()
    with mock.patch.object(ai_adapter, "match_room_name", return_value=""):
        unmapped = calendar_importers._match_space_to_catalog("Villa Galnica Parco", spaces)
        assert unmapped == "Villa Galnica Parco"
        assert all(s["name"] != "Villa Galnica Parco" for s in spaces)

    # Biblioteca Aula Corsi: esatto, Levenshtein auto, pattern dedicati, fallback AI e non-interferenza con Biblioteca generica
    assert calendar_tools.resolve_space_name("Biblioteca aula corsi", spaces) == {"name": "Biblioteca Aula Corsi", "score": 1.0, "status": "exact"}
    r_aula = calendar_tools.resolve_space_name("Biblioteca aula crsi", spaces)
    assert r_aula["status"] == "auto" and r_aula["name"] == "Biblioteca Aula Corsi"
    assert calendar_importers._match_space_to_catalog("Biblioteca aula crsi", spaces) == "Biblioteca Aula Corsi"
    assert calendar_importers._match_space_to_catalog("Biblioteca - Aula Corsi", spaces) == "Biblioteca Aula Corsi"
    assert calendar_importers._match_space_to_catalog("Aula Corsi", spaces) == "Biblioteca Aula Corsi"

    calendar_importers._AI_SPACE_CACHE.clear()
    with mock.patch.object(ai_adapter, "match_room_name", return_value="Biblioteca Aula Corsi") as m_bib_ai:
        assert calendar_importers._match_space_to_catalog("Biblioteca stanza corsi", spaces) == "Biblioteca Aula Corsi"
        m_bib_ai.assert_called_once()

    calendar_importers._AI_SPACE_CACHE.clear()
    with mock.patch.object(ai_adapter, "match_room_name", return_value="") as m_gen_ai:
        assert calendar_importers._match_space_to_catalog("Biblioteca", spaces) == "Biblioteca Auditorium"
        assert calendar_importers._match_space_to_catalog("In Biblioteca", spaces) == "Biblioteca Auditorium"
        m_gen_ai.assert_not_called()


def test_p7m_import_and_ai_adapter_escalation():
    from core import ai_adapter
    from core.p7m import build_test_p7m
    import trasparenza_assistant

    def _run(_cfg_dir: Path):
        # 1) .pdf.p7m sbustato automaticamente e convertito in singoli JSON con UUID univoco
        doc = fitz.open()
        p1 = doc.new_page(width=595, height=842)
        p1.insert_text((105, 62), "MARZO 2027", fontsize=14)
        p1.insert_text((34, 120), "10", fontsize=11)
        p1.insert_text((62, 120), "MER", fontsize=10)
        p1.insert_text((105, 118), "Mercoledì 10 marzo ore 18.00", fontsize=10)
        p1.insert_text((105, 134), "Incontro pubblico P7M", fontsize=10)
        p1.insert_text((105, 150), "Sala Giunta", fontsize=10)
        pdf_bytes = doc.tobytes()
        doc.close()
        p7m_bytes = build_test_p7m(pdf_bytes)

        with tempfile.TemporaryDirectory(prefix="cal_p7m_") as sp_dir:
            root = Path(sp_dir)
            calendar_tools.save_calendar_config({"rootDir": str(root), "autoExport": False})
            res = calendar_tools.import_events_from_bytes("calendario_firmato.pdf.p7m", p7m_bytes, root, commit=True)
            assert res["extractedFromP7m"] is True
            assert res["sourceKind"] == "pdf"
            assert res["importedCount"] == 1
            json_files = list((root / "_dati_calendario" / "eventi").glob("*.json"))
            assert len(json_files) == 1

        # 2) JSON con record privo di campi obbligatori -> attiva extract_calendar_events da ai_adapter
        incomplete_json = json.dumps({"note": "Evento il 20 maggio 2027 alle 20:00 in Sala Giunta: Concerto di maggio"}).encode("utf-8")
        with (
            mock.patch.object(config_store, "get_effective_api_keys", return_value=[{"provider": "gemini", "key": "fake"}]),
            mock.patch.object(trasparenza_assistant, "check_internet_connection", return_value={"online": True}),
            mock.patch.object(
                ai_adapter,
                "extract_calendar_events",
                return_value={
                    "events": [{"title": "Concerto di maggio", "startDate": "2027-05-20", "startTime": "20:00", "space": "Sala Giunta"}],
                    "modelUsed": "gemini-2.5-flash",
                    "providerUsed": "Google Gemini",
                    "cached": False,
                    "error": "",
                },
            ) as mock_ext,
        ):
            res_ai = calendar_tools.import_events_from_bytes("note.json", incomplete_json, mode="auto")
            mock_ext.assert_called_once()
            assert res_ai["engineUsed"] == "ai"
            assert res_ai["parsedCount"] == 1
            assert res_ai["events"][0]["title"] == "Concerto di maggio"

    _with_isolated_env(_run)


# ---------------------------------------------------------------------------
# Punti 5/6: report per sala + archivio annuale
# ---------------------------------------------------------------------------

def test_space_reports_centro_sociale_sections_and_provveditori():
    def _run(_cfg_dir: Path):
        with tempfile.TemporaryDirectory(prefix="cal_rep_root_") as sp_dir:
            root = Path(sp_dir)
            calendar_tools.save_calendar_config({"rootDir": str(root), "autoExport": False})
            calendar_tools.save_event(root, {"title": "Conferenza A", "startDate": "2026-12-20", "space": "Centro Sociale Sala Conferenze"})
            calendar_tools.save_event(root, {"title": "Torneo Bar", "startDate": "2026-12-21", "space": "Centro Sociale Saletta Bar"})
            calendar_tools.save_event(root, {"title": "Giunta Straordinaria", "startDate": "2026-12-22", "space": "Sala Provveditori"})
            calendar_tools.save_event(root, {"title": "Evento Futuro", "startDate": "2027-09-10", "space": "Sala Provveditori"})
            res = calendar_tools.publish_exports(root)
            assert res["spaceReports"]["locked"] == []
            for fmt in ("docx", "pdf", "xlsx"):
                assert (root / f"Centro_Sociale.{fmt}").is_file()
                assert (root / f"Sala_Provveditori.{fmt}").is_file()
                assert (root / "2026" / f"Centro_Sociale_2026.{fmt}").is_file()
                assert (root / "2027" / f"Sala_Provveditori_2027.{fmt}").is_file()
                assert not (root / f"Biblioteca.{fmt}").exists()
            # l'evento di settembre 2027 e' fuori dalla finestra di 6 mesi ma presente nell'archivio annuale
            wb = openpyxl.load_workbook(root / "Sala_Provveditori.xlsx")
            titles = [str(c.value) for row in wb.active.iter_rows(min_row=4) for c in row]
            assert "Giunta Straordinaria" in titles and "Evento Futuro" not in titles
            wb27 = openpyxl.load_workbook(root / "2027" / "Sala_Provveditori_2027.xlsx")
            assert "Evento Futuro" in [str(c.value) for row in wb27.active.iter_rows(min_row=4) for c in row]
            # Centro Sociale: un foglio distinto per sala, mai accorpati
            wbc = openpyxl.load_workbook(root / "Centro_Sociale.xlsx")
            assert len(wbc.sheetnames) >= 6
            by_sheet = {n: [str(c.value) for row in wbc[n].iter_rows(min_row=4) for c in row] for n in wbc.sheetnames}
            conf = next(v for k, v in by_sheet.items() if "Conferenze" in k)
            bar = next(v for k, v in by_sheet.items() if "Bar" in k)
            assert "Conferenza A" in conf and "Torneo Bar" not in conf
            assert "Torneo Bar" in bar and "Conferenza A" not in bar
            with zipfile.ZipFile(root / "Centro_Sociale.docx") as zf:
                xml = zf.read("word/document.xml").decode("utf-8")
            assert "Sala Conferenze" in xml and "Saletta Bar" in xml and "Conferenza A" in xml
            with fitz.open(root / "Centro_Sociale.pdf") as doc:
                text = "".join(p.get_text() for p in doc)
            assert "Conferenza A" in text and "Torneo Bar" in text

    _with_isolated_env(_run)


# ---------------------------------------------------------------------------
# Punto 8: Elimina tutti con backup 30 giorni e ripristino; eliminazione multipla
# ---------------------------------------------------------------------------

def test_clear_all_backup_restore_expiry_and_delete_snapshot():
    def _run(_cfg_dir: Path):
        with tempfile.TemporaryDirectory(prefix="cal_trash_") as sp_dir:
            root = Path(sp_dir)
            calendar_tools.save_calendar_config({"rootDir": str(root), "autoExport": False})
            for i, d in enumerate(("2026-12-20", "2027-01-15")):
                calendar_tools.save_event(root, {"title": f"Evento {i}", "startDate": d, "space": "Sala Giunta"})
            calendar_tools.publish_exports(root)
            # storico di un anno passato: deve restare intatto
            hist = root / "2025"
            hist.mkdir()
            (hist / "Calendario_Eventi_2025.xlsx").write_bytes(b"storico")

            res = calendar_tools.clear_all_events_with_backup(root, today=dt_date(2026, 12, 10))
            assert res["removedCount"] == 2 and res["backup"]["id"]
            assert calendar_tools.load_events(root) == []
            assert not (root / "Calendario_Eventi.xlsx").exists()
            assert not (root / "2026").exists() and not (root / "2027").exists()
            assert (hist / "Calendario_Eventi_2025.xlsx").read_bytes() == b"storico"
            backup_dir = root / "_dati_calendario" / "_backup_eventi" / res["backup"]["id"]
            assert backup_dir.is_dir()

            details = calendar_tools.get_trash_snapshot_details(root, res["backup"]["id"])
            assert len(details["events"]) == 2
            assert details["snapshot"]["storageLocation"] == "_dati_calendario/_backup_eventi"

            snaps = calendar_tools.list_trash_snapshots(root)
            assert len(snaps) == 1 and snaps[0]["eventCount"] == 2
            # ripristino
            rr = calendar_tools.restore_trash_snapshot(root, snaps[0]["id"])
            assert rr["restoredCount"] == 2
            assert len(calendar_tools.load_events(root)) == 2

            # secondo backup coesistente (stesso secondo -> suffisso)
            res2 = calendar_tools.clear_all_events_with_backup(root, today=dt_date(2026, 12, 10))
            assert res2["backup"]["id"] != res["backup"]["id"]
            assert len(calendar_tools.list_trash_snapshots(root)) == 2

            # scadenza automatica a 30 giorni
            man_path = root / "_dati_calendario" / "_backup_eventi" / res["backup"]["id"] / "manifest.json"
            man = json.loads(man_path.read_text(encoding="utf-8"))
            man["expiresAt"] = (dt_datetime.now() - dt_timedelta(days=1)).isoformat()
            man_path.write_text(json.dumps(man), encoding="utf-8")
            assert calendar_tools.purge_expired_trash(root) == 1
            assert len(calendar_tools.list_trash_snapshots(root)) == 1
            # eliminazione manuale definitiva
            assert calendar_tools.delete_trash_snapshot(root, res2["backup"]["id"]) is True
            assert calendar_tools.list_trash_snapshots(root) == []

            # retrocompatibilità lettura/ripristino da eventuale backup legacy in <root>/_backup_eventi/
            legacy_snap = root / "_backup_eventi" / "20261101-120000"
            (legacy_snap / "eventi").mkdir(parents=True, exist_ok=True)
            leg_ev = calendar_tools.normalize_event({"title": "Evento Legacy", "startDate": "2026-12-28", "space": "Sala Giunta"})
            (legacy_snap / "eventi" / f"{leg_ev['id']}.json").write_text(json.dumps(leg_ev), encoding="utf-8")
            (legacy_snap / "manifest.json").write_text(json.dumps({
                "id": "20261101-120000",
                "createdAt": dt_datetime.now().isoformat(),
                "expiresAt": (dt_datetime.now() + dt_timedelta(days=10)).isoformat(),
                "eventCount": 1,
                "years": [2026],
            }), encoding="utf-8")
            assert len(calendar_tools.list_trash_snapshots(root)) == 1
            assert calendar_tools.restore_trash_snapshot(root, "20261101-120000")["restoredCount"] == 1
            assert calendar_tools.delete_trash_snapshot(root, "20261101-120000") is True

    _with_isolated_env(_run)


def test_delete_events_updates_year_archives():
    def _run(_cfg_dir: Path):
        with tempfile.TemporaryDirectory(prefix="cal_delmany_") as sp_dir:
            root = Path(sp_dir)
            calendar_tools.save_calendar_config({"rootDir": str(root), "autoExport": False})
            a = calendar_tools.save_event(root, {"title": "Uno", "startDate": "2027-03-01", "space": "Sala Giunta"})[0]
            b = calendar_tools.save_event(root, {"title": "Due", "startDate": "2027-03-02", "space": "Sala Giunta"})[0]
            calendar_tools.publish_exports(root)
            assert (root / "2027" / "Calendario_Eventi_2027.xlsx").is_file()

            # Resilienza a blocco temporaneo su uno dei .json sorgente
            real_unlink = Path.unlink

            def flaky_unlink(self_path: Path, missing_ok: bool = False):
                if self_path.name == f"{a['id']}.json":
                    raise PermissionError("Bloccato da OneDrive")
                return real_unlink(self_path, missing_ok=missing_ok)

            with mock.patch.object(Path, "unlink", flaky_unlink):
                res_partial = calendar_tools.delete_events(root, [a["id"], b["id"]])
                assert res_partial["deletedCount"] == 1
                assert res_partial["deletedIds"] == [b["id"]]
                assert len(res_partial["locked"]) == 1
                assert res_partial["locked"][0]["filename"] == f"{a['id']}.json"

            res = calendar_tools.delete_events(root, [a["id"]])
            assert res["deletedCount"] == 1 and res["years"] == [2027]
            pub = calendar_tools.publish_exports(root, extra_years=set(res["years"]))
            assert not (root / "2027").exists()
            assert any("2027" in f for f in pub["removedFiles"])

    _with_isolated_env(_run)


# ---------------------------------------------------------------------------
# Punto 7: esportazione selezione multi-formato rileggibile dall'importatore
# ---------------------------------------------------------------------------

def test_export_selected_roundtrip_structured_formats():
    import calendar_exporters
    import calendar_importers

    def _run(_cfg_dir: Path):
        with tempfile.TemporaryDirectory(prefix="cal_expsel_") as sp_dir:
            root = Path(sp_dir)
            calendar_tools.save_calendar_config({"rootDir": str(root), "autoExport": False})
            ids = []
            for t, d, st, sp in (("Concerto Estate", "2027-07-01", "21:00", "Duomo"), ("Corso Yoga", "2027-07-03", "18:00", "Sala Giunta")):
                ids.append(calendar_tools.save_event(root, {"title": t, "startDate": d, "startTime": st, "endTime": "22:00", "space": sp})[0]["id"])
            spaces = calendar_tools.load_spaces(root)
            for fmt in ("json", "csv", "xml", "ics", "vcs", "ical"):
                data, name, mime = calendar_exporters.export_events(root, ids, fmt)
                assert name.endswith("." + fmt)
                parsed = calendar_importers.parse_calendar_file(name, data, spaces, mode="local")
                titles = sorted(e["title"] for e in parsed["events"])
                assert titles == ["Concerto Estate", "Corso Yoga"], (fmt, titles)
            for fmt in ("docx", "pdf", "xlsx"):
                data, name, _ = calendar_exporters.export_events(root, ids[:1], fmt)
                assert len(data) > 1000
            try:
                calendar_exporters.export_events(root, [], "json")
                raise AssertionError("atteso ValueError")
            except ValueError:
                pass

    _with_isolated_env(_run)


# ---------------------------------------------------------------------------
# Punti 5/6: Sync multi-utente SharePoint, scorrimento giornaliero/annuale e destinazione secondaria protetta
# ---------------------------------------------------------------------------

def test_multiuser_sharepoint_mtime_and_daily_year_rollover():
    import time

    def _run(_cfg_dir: Path):
        with tempfile.TemporaryDirectory(prefix="cal_multiuser_") as sp_dir:
            root = Path(sp_dir)
            real_window = calendar_tools.rolling_export_window

            # Giorno 1: 2026-12-31
            with mock.patch.object(calendar_tools, "rolling_export_window", side_effect=lambda today=None: real_window(today or dt_date(2026, 12, 31))):
                calendar_tools.save_calendar_config({
                    "rootDir": str(root),
                    "autoExport": True,
                })
                calendar_tools.save_event(root, {
                    "title": "Concerto Fine Anno",
                    "startDate": "2026-12-31",
                    "space": "Sala Provveditori",
                })
                calendar_tools.save_event(root, {
                    "title": "Evento Estate 2027",
                    "startDate": "2027-07-01",
                    "space": "Sala Provveditori",
                })
                calendar_tools.publish_exports(root)

                # Simula un secondo collega che crea un nuovo file .json direttamente su SharePoint/OneDrive
                colleague_id = "evt_20270115_collega1"
                colleague_ev = calendar_tools.normalize_event({
                    "id": colleague_id,
                    "title": "Incontro Collega SharePoint",
                    "startDate": "2027-01-15",
                    "space": "Centro Sociale Sala Conferenze",
                })
                time.sleep(0.02)
                calendar_tools._atomic_write_json(root / "_dati_calendario" / "eventi" / f"{colleague_id}.json", colleague_ev)

                # Lettura passiva (Dashboard / get_calendar_state) legge il nuovo evento SENZA riscrivere i PDF/export
                pdf_paths = [
                    root / "Calendario_Eventi_uso_interno.pdf",
                    root / "Calendario_Eventi_pubblico.pdf",
                    root / "Calendario_Eventi_ANC.pdf",
                ]
                pdf_mtimes_before = {p.name: p.stat().st_mtime_ns for p in pdf_paths}
                st_passive = calendar_tools.get_calendar_state()
                assert st_passive["syncStatus"]["autoSynced"] is False
                assert any(e["title"] == "Incontro Collega SharePoint" for e in st_passive["events"])
                assert {p.name: p.stat().st_mtime_ns for p in pdf_paths} == pdf_mtimes_before

                # Refresh esplicito da SharePoint rilegge il nuovo evento in memoria SENZA riscrivere export su SharePoint (modello on-demand)
                st_refresh = calendar_tools.refresh_calendar_from_sharepoint()["state"]
                assert st_refresh["syncStatus"]["autoSynced"] is False
                assert any(e["title"] == "Incontro Collega SharePoint" for e in st_refresh["events"])
                assert {p.name: p.stat().st_mtime_ns for p in pdf_paths} == pdf_mtimes_before

                # Verifica che la generazione esplicita (publish_exports) includa il nuovo evento e rispetti la finestra 6 mesi
                calendar_tools.publish_exports(root)
                wb = openpyxl.load_workbook(root / "Calendario_Eventi.xlsx")
                titles_root = [str(c.value) for row in wb["Calendario Eventi"].iter_rows(min_row=2) for c in row]
                assert "Incontro Collega SharePoint" in titles_root
                assert "Evento Estate 2027" not in titles_root  # oltre i 6 mesi dal 31/12/2026
                # Il report annuale 2027 direttamente in root include Evento Estate 2027
                assert (root / "2027" / "Sala_Provveditori_2027.xlsx").is_file()

                # Nessuna modifica ulteriore -> secondo refresh non risincronizza
                st_idle = calendar_tools.refresh_calendar_from_sharepoint()["state"]
                assert st_idle["syncStatus"]["autoSynced"] is False

            # Giorno 2: cambio data e cambio d'anno (2027-01-01) senza modifiche agli eventi
            # 2027-07-01 ora rientra nella finestra mobile 2027-01-01 -> 2027-07-01!
            with mock.patch.object(calendar_tools, "rolling_export_window", side_effect=lambda today=None: real_window(today or dt_date(2027, 1, 1))):
                pdf_mtimes_day2 = {p.name: p.stat().st_mtime_ns for p in pdf_paths}
                st_day2_passive = calendar_tools.get_calendar_state()
                assert st_day2_passive["syncStatus"]["autoSynced"] is False
                assert {p.name: p.stat().st_mtime_ns for p in pdf_paths} == pdf_mtimes_day2

                st_new_day = calendar_tools.refresh_calendar_from_sharepoint()["state"]
                assert st_new_day["syncStatus"]["autoSynced"] is False
                assert {p.name: p.stat().st_mtime_ns for p in pdf_paths} == pdf_mtimes_day2

                calendar_tools.publish_exports(root)
                wb_jan = openpyxl.load_workbook(root / "Calendario_Eventi.xlsx")
                titles_jan = [str(c.value) for row in wb_jan["Calendario Eventi"].iter_rows(min_row=2) for c in row]
                assert "Evento Estate 2027" in titles_jan
                assert "Concerto Fine Anno" not in titles_jan
                assert (root / "2027" / "Calendario_Eventi_2027.xlsx").is_file()
                assert (root / "2026" / "Calendario_Eventi_2026.xlsx").is_file()

    _with_isolated_env(_run)


def test_centro_sociale_secondary_protection_and_anti_tamper():
    import calendar_space_reports

    def _run(_cfg_dir: Path):
        with (
            tempfile.TemporaryDirectory(prefix="cal_sec_root_") as sp_dir,
            tempfile.TemporaryDirectory(prefix="cal_sec_cs_") as sec_dir,
            tempfile.TemporaryDirectory(prefix="cal_sec_bib_") as bib_dir,
            tempfile.TemporaryDirectory(prefix="cal_sec_prov_") as prov_dir,
        ):
            root, sec, bib, prov = Path(sp_dir), Path(sec_dir), Path(bib_dir), Path(prov_dir)

            # Impedisci la configurazione identica a rootDir o sovrapposta tra cartelle opzionali
            calendar_tools.save_calendar_config({"rootDir": str(root), "autoExport": True})
            for cfg_key in ("centroSocialeSecondaryDir", "bibliotecaSecondaryDir", "salaProvveditoriSecondaryDir"):
                try:
                    calendar_tools.save_calendar_config({cfg_key: str(root)})
                    raise AssertionError(f"Atteso ValueError per {cfg_key} uguale a root")
                except ValueError:
                    pass

            calendar_tools.save_calendar_config({
                "centroSocialeSecondaryDir": str(sec),
                "bibliotecaSecondaryDir": str(bib),
                "salaProvveditoriSecondaryDir": str(prov),
            })
            try:
                calendar_tools.save_calendar_config({"bibliotecaSecondaryDir": str(sec)})
                raise AssertionError("Atteso ValueError per bibliotecaSecondaryDir uguale a centroSocialeSecondaryDir")
            except ValueError:
                pass

            calendar_tools.save_event(root, {"title": "Incontro Conferenze", "startDate": "2026-12-20", "space": "Centro Sociale Sala Conferenze"})
            calendar_tools.save_event(root, {"title": "Torneo Bar", "startDate": "2026-12-22", "space": "Centro Sociale Saletta Bar"})
            calendar_tools.save_event(root, {"title": "Evento Annullato CS", "startDate": "2026-12-23", "space": "Centro Sociale Palestra", "status": "annullato"})
            calendar_tools.save_event(root, {"title": "Letture Bimbi", "startDate": "2026-12-23", "space": "Biblioteca Spazio Bimbi"})
            calendar_tools.save_event(root, {"title": "Incontro Auditorium", "startDate": "2026-12-24", "space": "Biblioteca Auditorium"})
            calendar_tools.save_event(root, {"title": "Corso Informatica Base", "startDate": "2026-12-25", "space": "Biblioteca Aula Corsi"})
            calendar_tools.save_event(root, {"title": "Riunione Provveditori", "startDate": "2026-12-24", "space": "Sala Provveditori"})
            calendar_tools.save_event(root, {"title": "Evento CS Anno Prossimo", "startDate": "2027-09-10", "space": "Centro Sociale Segreteria"})

            pub = calendar_tools.publish_exports(root)
            assert pub["locked"] == []
            assert pub["centroSocialeSecondaryReports"] is not None
            assert pub["bibliotecaSecondaryReports"] is not None
            assert pub["salaProvveditoriSecondaryReports"] is not None

            # Nella cartella principale: report sale principali Centro Sociale e Sala Provveditori (non Biblioteca)
            for fmt in ("docx", "pdf", "xlsx"):
                assert (root / f"Centro_Sociale.{fmt}").is_file()
                assert (root / f"Sala_Provveditori.{fmt}").is_file()
                assert not (root / f"Biblioteca.{fmt}").exists()

            # Nella destinazione opzionale Centro Sociale devono esistere SOLO i file Centro Sociale
            for fmt in ("docx", "pdf", "xlsx"):
                main_f = sec / f"Centro_Sociale.{fmt}"
                y26_f = sec / "2026" / f"Centro_Sociale_2026.{fmt}"
                y27_f = sec / "2027" / f"Centro_Sociale_2027.{fmt}"
                assert main_f.is_file()
                assert y26_f.is_file()
                assert y27_f.is_file()
                assert calendar_space_reports.is_file_readonly(main_f) is True
                assert calendar_space_reports.is_file_readonly(y26_f) is True
                assert calendar_space_reports.is_file_readonly(y27_f) is True
                assert not (sec / f"Sala_Provveditori.{fmt}").exists()
                assert not (sec / f"Biblioteca.{fmt}").exists()

                # Destinazione opzionale Biblioteca: solo file Biblioteca in sola lettura
                bib_f = bib / f"Biblioteca.{fmt}"
                bib_26 = bib / "2026" / f"Biblioteca_2026.{fmt}"
                assert bib_f.is_file()
                assert bib_26.is_file()
                assert calendar_space_reports.is_file_readonly(bib_f) is True
                assert calendar_space_reports.is_file_readonly(bib_26) is True
                assert not (bib / f"Centro_Sociale.{fmt}").exists()
                assert not (bib / f"Sala_Provveditori.{fmt}").exists()

                # Destinazione opzionale Sala Provveditori: solo file Sala Provveditori in sola lettura
                prov_f = prov / f"Sala_Provveditori.{fmt}"
                prov_26 = prov / "2026" / f"Sala_Provveditori_2026.{fmt}"
                assert prov_f.is_file()
                assert prov_26.is_file()
                assert calendar_space_reports.is_file_readonly(prov_f) is True
                assert calendar_space_reports.is_file_readonly(prov_26) is True
                assert not (prov / f"Centro_Sociale.{fmt}").exists()
                assert not (prov / f"Biblioteca.{fmt}").exists()

            # Verifica protezione documento .xlsx e sezioni distinte + esclusione eventi annullati (Centro Sociale & Biblioteca)
            wb = openpyxl.load_workbook(sec / "Centro_Sociale.xlsx")
            assert wb.security.lockStructure is True
            assert len(wb.sheetnames) >= 6
            for sname in wb.sheetnames:
                ws = wb[sname]
                assert ws.protection.sheet is True
                vals = [str(c.value) for row in ws.iter_rows(min_row=4) for c in row]
                assert "Evento Annullato CS" not in vals
                assert "Riunione Provveditori" not in vals
            by_sheet = {n: [str(c.value) for row in wb[n].iter_rows(min_row=4) for c in row] for n in wb.sheetnames}
            assert "Incontro Conferenze" in next(v for k, v in by_sheet.items() if "Conferenze" in k)
            assert "Incontro Conferenze" not in next(v for k, v in by_sheet.items() if "Bar" in k)

            wbb = openpyxl.load_workbook(bib / "Biblioteca.xlsx")
            assert wbb.security.lockStructure is True
            assert len(wbb.sheetnames) >= 4
            bib_by_sheet = {n: [str(c.value) for row in wbb[n].iter_rows(min_row=4) for c in row] for n in wbb.sheetnames}
            assert "Letture Bimbi" in next(v for k, v in bib_by_sheet.items() if "Bimbi" in k)
            assert "Incontro Auditorium" in next(v for k, v in bib_by_sheet.items() if "Auditorium" in k)
            assert "Corso Informatica Base" in next(v for k, v in bib_by_sheet.items() if "Aula Corsi" in k)

            # Verifica esclusione dai report Centro Sociale e Sala Provveditori e inclusione nelle esportazioni generali
            wb_prov = openpyxl.load_workbook(root / "Sala_Provveditori.xlsx")
            prov_vals = [str(c.value) for sn in wb_prov.sheetnames for row in wb_prov[sn].iter_rows(min_row=4) for c in row]
            assert "Corso Informatica Base" not in prov_vals
            for gen_path in (root / "Calendario_Eventi.xlsx", root / "2026" / "Calendario_Eventi_2026.xlsx"):
                wb_gen = openpyxl.load_workbook(gen_path)
                gen_vals = [str(c.value) for sn in wb_gen.sheetnames for row in wb_gen[sn].iter_rows(min_row=1) for c in row]
                assert "Corso Informatica Base" in gen_vals

            # Verifica protezione documento .docx (word/settings.xml)
            with zipfile.ZipFile(sec / "Centro_Sociale.docx", "r") as zf:
                assert "word/settings.xml" in zf.namelist()
                settings_xml = zf.read("word/settings.xml").decode("utf-8")
                assert 'w:documentProtection w:edit="readOnly" w:enforcement="1"' in settings_xml

            # Verifica hash salvati localmente per tutte e 3 le cartelle opzionali
            sync_state = calendar_tools._load_local_sync_state(root)
            assert "Centro_Sociale.xlsx" in sync_state["secondaryFiles"]
            assert "2026/Centro_Sociale_2026.pdf" in sync_state["secondaryFiles"]
            assert "Biblioteca.xlsx" in sync_state["bibliotecaSecondaryFiles"]
            assert "Sala_Provveditori.xlsx" in sync_state["salaProvveditoriSecondaryFiles"]

            # Test anti-manomissione: nel modello on-demand lettura passiva, refresh e sync_if_needed non scrivono mai su SharePoint;
            # il ripristino completo + read-only avviene su publish_exports esplicito.
            target_xlsx = sec / "Centro_Sociale.xlsx"
            calendar_space_reports._clear_readonly(target_xlsx)
            target_xlsx.write_bytes(b"corrotto manualmente")
            st_passive = calendar_tools.get_calendar_state()
            assert st_passive["syncStatus"]["autoSynced"] is False
            st1 = calendar_tools.refresh_calendar_from_sharepoint()["state"]
            assert st1["syncStatus"]["autoSynced"] is False
            sync1 = calendar_tools.sync_if_needed(root)
            assert sync1["autoSynced"] is False
            calendar_tools.publish_exports(root)
            assert calendar_space_reports.is_file_readonly(target_xlsx) is True
            wb_restored = openpyxl.load_workbook(target_xlsx)
            assert wb_restored.security.lockStructure is True

            # Test anti-manomissione 2: rimozione solo attributo sola lettura su Biblioteca .pdf -> ripristino su publish_exports esplicito
            target_bib_pdf = bib / "Biblioteca.pdf"
            calendar_space_reports._clear_readonly(target_bib_pdf)
            assert calendar_space_reports.is_file_readonly(target_bib_pdf) is False
            calendar_tools.publish_exports(root)
            assert calendar_space_reports.is_file_readonly(target_bib_pdf) is True

            # Test anti-manomissione 3: alterazione Sala Provveditori .docx -> ripristino su publish_exports esplicito
            target_prov_docx = prov / "Sala_Provveditori.docx"
            calendar_space_reports._clear_readonly(target_prov_docx)
            target_prov_docx.write_bytes(b"alterato")
            calendar_tools.publish_exports(root)
            assert calendar_space_reports.is_file_readonly(target_prov_docx) is True

            # Test resilienza anti-lock su cartella secondaria (PermissionError su singolo file non manda in crash)
            real_atomic = calendar_tools._atomic_write_bytes

            expected_sec_docx = os.path.normcase(str((sec / "Centro_Sociale.docx").resolve()))

            def fail_sec_docx(path: Path, data: bytes):
                if os.path.normcase(str(path.resolve())) == expected_sec_docx:
                    raise PermissionError("Bloccato da Word")
                return real_atomic(path, data)

            with mock.patch.object(calendar_tools, "_atomic_write_bytes", side_effect=fail_sec_docx):
                pub_lock = calendar_tools.publish_exports(root)
                assert any(item["filename"] == "Centro_Sociale.docx" for item in pub_lock["locked"])
                assert (sec / "Centro_Sociale.xlsx").is_file()
                assert (sec / "Centro_Sociale.pdf").is_file()

    _with_isolated_env(_run)


def _assert_audit_absent_in_export_bytes(fmt: str, data: bytes, forbidden_tokens: tuple[str, ...]) -> None:
    """Verifica che nessun token operatore/audit compaia nei byte o testo estratto dell'export."""
    if fmt == "pdf":
        doc = fitz.open(stream=data, filetype="pdf")
        try:
            text = "\n".join(page.get_text("text") for page in doc)
        finally:
            doc.close()
        low = text.lower()
    elif fmt in ("docx", "xlsx"):
        parts: list[str] = []
        with zipfile.ZipFile(io.BytesIO(data), "r") as zf:
            for name in zf.namelist():
                if name.endswith(".xml"):
                    parts.append(zf.read(name).decode("utf-8", errors="ignore"))
        low = "\n".join(parts).lower()
    else:
        low = data.decode("utf-8", errors="ignore").lower()

    for tok in forbidden_tokens:
        assert tok.lower() not in low, f"Token audit/operatore {tok!r} trovato in export {fmt}!"


def test_operator_profile_audit_bulk_import_and_export_exclusion():
    def _run(cfg_dir: Path):
        import calendar_exporters
        import calendar_space_reports

        sentinel_name_a = "ZetaSentinella OperatoreUno"
        sentinel_email_a = "zeta.uno@audit-test.invalid"
        sentinel_name_b = "OmegaSentinella OperatoreDue"
        sentinel_email_b = "omega.due@audit-test.invalid"
        forbidden = (
            sentinel_name_a,
            sentinel_email_a,
            sentinel_name_b,
            sentinel_email_b,
            "created_by",
            "updated_by",
            "Inserito da",
            "Modificato da",
        )

        with (
            tempfile.TemporaryDirectory(prefix="cal_audit_sp_") as sp_dir,
            tempfile.TemporaryDirectory(prefix="cal_audit_sec_") as sec_dir,
            tempfile.TemporaryDirectory(prefix="cal_audit_bib_") as bib_dir,
            tempfile.TemporaryDirectory(prefix="cal_audit_prov_") as prov_dir,
        ):
            root = Path(sp_dir)
            sec = Path(sec_dir)
            bib = Path(bib_dir)
            prov = Path(prov_dir)

            # 1. Profilo operatore locale salvato in config.json (NON su SharePoint)
            op_a = config_store.save_operator_profile({
                "first_name": "ZetaSentinella",
                "last_name": "OperatoreUno",
                "email": sentinel_email_a,
            })
            assert op_a["configured"] is True
            assert (cfg_dir / "config.json").is_file()

            calendar_tools.save_calendar_config({
                "rootDir": str(root),
                "centroSocialeSecondaryDir": str(sec),
                "bibliotecaSecondaryDir": str(bib),
                "salaProvveditoriSecondaryDir": str(prov),
                "autoExport": True,
            })
            assert not (root / "_dati_calendario" / "config.json").exists()
            assert not (root / "_dati_calendario" / "operator_profile.json").exists()

            # 2. Inserimento singolo con Operatore A -> created_by == updated_by == Operatore A
            saved_a = calendar_tools.save_event(root, {
                "title": "Concerto Audit Test",
                "startDate": "2027-01-15",
                "endDate": "2027-01-15",
                "startTime": "20:00",
                "endTime": "22:00",
                "space": "Centro Sociale Sala Conferenze",
                "category": "evento",
                "organizer": "Comune",
                "ancRequested": True,
                "ancNotes": "Presidio",
            })
            ev_id = saved_a[0]["id"]
            ev_json = json.loads((root / "_dati_calendario" / "eventi" / f"{ev_id}.json").read_text(encoding="utf-8"))
            assert ev_json["created_by"]["full_name"] == sentinel_name_a
            assert ev_json["created_by"]["email"] == sentinel_email_a
            assert ev_json["updated_by"]["full_name"] == sentinel_name_a
            assert ev_json["updated_by"]["email"] == sentinel_email_a
            created_at_a = ev_json["created_by"]["at"]

            # 3. Modifica successiva con Operatore B -> created_by resta A, updated_by diventa B
            config_store.save_operator_profile({
                "first_name": "OmegaSentinella",
                "last_name": "OperatoreDue",
                "email": sentinel_email_b,
            })
            with mock.patch.object(calendar_tools, "_now_iso", return_value="2027-01-02T11:22:33"):
                calendar_tools.save_event(root, {
                    **ev_json,
                    "title": "Concerto Audit Test Aggiornato",
                })
            ev_after = json.loads((root / "_dati_calendario" / "eventi" / f"{ev_id}.json").read_text(encoding="utf-8"))
            assert ev_after["created_by"] == {"full_name": sentinel_name_a, "email": sentinel_email_a, "at": created_at_a}
            assert ev_after["updated_by"] == {"full_name": sentinel_name_b, "email": sentinel_email_b, "at": "2027-01-02T11:22:33"}

            # move_event e mark_anc_notified preservano created_by e aggiornano updated_by
            with mock.patch.object(calendar_tools, "_now_iso", return_value="2027-01-03T09:15:00"):
                moved = calendar_tools.move_event(root, ev_id, "2027-01-16")
            assert moved["created_by"]["full_name"] == sentinel_name_a
            assert moved["updated_by"] == {"full_name": sentinel_name_b, "email": sentinel_email_b, "at": "2027-01-03T09:15:00"}

            # 4. Retrocompatibilita' con vecchio JSON privo di created_by / updated_by
            legacy_path = root / "_dati_calendario" / "eventi" / "evt_legacy_old.json"
            legacy_path.write_text(json.dumps({
                "id": "evt_legacy_old",
                "title": "Vecchio Evento Senza Audit",
                "startDate": "2027-02-10",
                "endDate": "2027-02-10",
                "startTime": "10:00",
                "endTime": "12:00",
                "space": "Sala Provveditori",
                "category": "incontro",
                "status": "confermato",
                "organizer": "Comune",
            }), encoding="utf-8")
            loaded = calendar_tools.load_events(root)
            legacy_loaded = next(e for e in loaded if e["id"] == "evt_legacy_old")
            assert "created_by" not in legacy_loaded
            assert "updated_by" not in legacy_loaded

            # 5. Importazione massiva multi-formato (JSON con vecchio autore estraneo, CSV, ICS, XML, XLSX, DOCX, PDF, P7M)
            # Tutti gli eventi importati ereditano Operatore B corrente!
            json_bulk = json.dumps([
                {
                    "title": "Evento Bulk JSON",
                    "startDate": "2027-03-01",
                    "endDate": "2027-03-01",
                    "startTime": "09:00",
                    "endTime": "10:00",
                    "space": "Sala Provveditori",
                    "created_by": {"full_name": "Autore Esterno Falso", "email": "altro@esterno.it", "at": "2020-01-01T00:00:00"},
                }
            ]).encode("utf-8")
            res_json = calendar_tools.import_events_from_bytes("bulk.json", json_bulk, root, commit=True)
            assert res_json["importedCount"] == 1

            csv_bulk = (
                "Data inizio;Ora inizio;Ora fine;Evento;Luogo;Organizzatore\n"
                "2027-03-02;14:00;16:00;Evento Bulk CSV;Centro Sociale Sala Conferenze;Comune\n"
            ).encode("utf-8")
            res_csv = calendar_tools.import_events_from_bytes("bulk.csv", csv_bulk, root, commit=False)
            assert res_csv["newCount"] == 1
            res_commit = calendar_tools.commit_imported_events(root, res_csv["events"])
            assert res_commit["importedCount"] == 1

            ics_bulk = (
                "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\n"
                "UID:bulk-ics-1@test\r\nDTSTART:20270303T100000\r\nDTEND:20270303T113000\r\n"
                "SUMMARY:Evento Bulk ICS\r\nLOCATION:Sala Provveditori\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"
            ).encode("utf-8")
            assert calendar_tools.import_events_from_bytes("bulk.ics", ics_bulk, root, commit=True)["importedCount"] == 1

            xml_bulk = (
                '<?xml version="1.0" encoding="UTF-8"?><calendario><evento>'
                "<title>Evento Bulk XML</title><startDate>2027-03-04</startDate><endDate>2027-03-04</endDate>"
                "<startTime>15:00</startTime><endTime>17:00</endTime><space>Sala Provveditori</space>"
                "</evento></calendario>"
            ).encode("utf-8")
            assert calendar_tools.import_events_from_bytes("bulk.xml", xml_bulk, root, commit=True)["importedCount"] == 1

            # Verifica su DOCX, PDF e P7M riutilizzando export pulito con date dedicate
            sample_events_for_doc = [
                calendar_tools.normalize_event({
                    "id": "evt_doc_src",
                    "title": "Evento Bulk DOCX",
                    "startDate": "2027-03-05",
                    "endDate": "2027-03-05",
                    "startTime": "18:00",
                    "endTime": "19:30",
                    "space": "Sala Provveditori",
                    "organizer": "Comune",
                }),
            ]
            docx_bytes = calendar_tools.build_docx_bytes(sample_events_for_doc, calendar_tools.DEFAULT_SPACES, {"entityName": "Città di Salò", "title": "CALENDARIO", "banner": ""})
            assert calendar_tools.import_events_from_bytes("bulk.docx", docx_bytes, root, commit=True)["importedCount"] == 1

            sample_events_for_pdf = [
                calendar_tools.normalize_event({
                    "id": "evt_pdf_src",
                    "title": "Evento Bulk PDF",
                    "startDate": "2027-03-06",
                    "endDate": "2027-03-06",
                    "startTime": "11:00",
                    "endTime": "12:00",
                    "space": "Sala Provveditori",
                    "organizer": "Comune",
                }),
            ]
            pdf_bytes = calendar_tools.build_pdf_bytes(sample_events_for_pdf, calendar_tools.DEFAULT_SPACES, {"entityName": "Città di Salò", "title": "CALENDARIO", "banner": ""})
            assert calendar_tools.import_events_from_bytes("bulk.pdf", pdf_bytes, root, commit=True)["importedCount"] == 1

            from core.p7m import build_test_p7m
            sample_events_for_p7m = [
                calendar_tools.normalize_event({
                    "id": "evt_p7m_src",
                    "title": "Evento Bulk P7M",
                    "startDate": "2027-03-07",
                    "endDate": "2027-03-07",
                    "startTime": "16:00",
                    "endTime": "17:00",
                    "space": "Sala Provveditori",
                    "organizer": "Comune",
                }),
            ]
            p7m_pdf = calendar_tools.build_pdf_bytes(sample_events_for_p7m, calendar_tools.DEFAULT_SPACES, {"entityName": "Città di Salò", "title": "CALENDARIO", "banner": ""})
            p7m_bytes = build_test_p7m(p7m_pdf)
            assert calendar_tools.import_events_from_bytes("bulk.pdf.p7m", p7m_bytes, root, commit=True)["importedCount"] == 1

            wb = openpyxl.Workbook()
            ws = wb.active
            ws.append(["Data", "Ora inizio", "Ora fine", "Evento", "Spazio", "Organizzatore"])
            ws.append(["2027-03-08", "09:30", "11:00", "Evento Bulk XLSX", "Sala Provveditori", "Comune"])
            xlsx_buf = io.BytesIO()
            wb.save(xlsx_buf)
            assert calendar_tools.import_events_from_bytes("bulk.xlsx", xlsx_buf.getvalue(), root, commit=True)["importedCount"] == 1

            all_events = calendar_tools.load_events(root)
            bulk_titles = {
                "Evento Bulk JSON", "Evento Bulk CSV", "Evento Bulk ICS", "Evento Bulk XML",
                "Evento Bulk DOCX", "Evento Bulk PDF", "Evento Bulk P7M", "Evento Bulk XLSX",
            }
            for title in bulk_titles:
                found_ev = next((e for e in all_events if title.lower() in e["title"].lower()), None)
                assert found_ev is not None, f"Evento importato mancante: {title}"
                assert found_ev["created_by"]["full_name"] == sentinel_name_b
                assert found_ev["created_by"]["email"] == sentinel_email_b
                assert found_ev["updated_by"]["full_name"] == sentinel_name_b
                assert found_ev["updated_by"]["email"] == sentinel_email_b

            # 6. Verifica rigorosa esclusione TOTALE da tutti gli export e report
            calendar_tools.publish_exports(root)
            for p in root.glob("*"):
                if p.is_file():
                    _assert_audit_absent_in_export_bytes(p.suffix.lstrip("."), p.read_bytes(), forbidden)
            for p in (root / "2027").glob("*"):
                if p.is_file():
                    _assert_audit_absent_in_export_bytes(p.suffix.lstrip("."), p.read_bytes(), forbidden)

            for dest_dir in (sec, bib, prov):
                for p in dest_dir.rglob("*"):
                    if p.is_file():
                        _assert_audit_absent_in_export_bytes(p.suffix.lstrip("."), p.read_bytes(), forbidden)

            all_ids = [e["id"] for e in all_events]
            for fmt in calendar_exporters.ALL_FORMATS:
                exp_bytes, _fname, _mime = calendar_exporters.export_events(root, all_ids, fmt)
                _assert_audit_absent_in_export_bytes(fmt, exp_bytes, forbidden)

    _with_isolated_env(_run)


def test_calendar_config_blocks_app_dir_and_appdata_paths():
    def _run(cfg_dir: Path):
        with tempfile.TemporaryDirectory(prefix="cal_guard_") as tmp_root:
            base = Path(tmp_root)
            fake_appdata = base / "Roaming"
            fake_appdata.mkdir()
            fake_app_dir = base / "ProgramFiles" / "Assistente PA Beta"
            fake_app_sub = fake_app_dir / "resources"
            fake_app_sub.mkdir(parents=True)
            fake_exe = fake_app_dir / "resources" / "bin" / "pdfsuite-backend" / "pdfsuite-backend.exe"
            fake_exe.parent.mkdir(parents=True)
            fake_exe.write_bytes(b"")

            cfg_sub = cfg_dir / "calendario_sbagliato"
            cfg_sub.mkdir()
            appdata_sub = fake_appdata / "Assistente PA"
            appdata_sub.mkdir()
            valid_root = base / "SharePoint_Calendario"
            valid_sec = base / "SharePoint_Centro_Sociale"
            valid_bib = base / "SharePoint_Biblioteca"
            valid_prov = base / "SharePoint_Sala_Provveditori"
            for d in (valid_root, valid_sec, valid_bib, valid_prov):
                d.mkdir()

            def _assert_blocked(patch: dict):
                try:
                    calendar_tools.save_calendar_config(patch)
                except ValueError:
                    return
                raise AssertionError(f"Atteso ValueError per percorso non consentito: {patch}")

            with (
                mock.patch.dict(
                    os.environ,
                    {
                        "APPDATA": str(fake_appdata),
                        "ASSISTENTE_PA_APP_DIR": str(fake_app_dir),
                    },
                    clear=False,
                ),
                mock.patch.object(calendar_tools.sys, "frozen", True, create=True),
                mock.patch.object(calendar_tools.sys, "executable", str(fake_exe)),
            ):
                for bad_path in (cfg_dir, cfg_sub, fake_appdata, appdata_sub, fake_app_dir, fake_app_sub):
                    _assert_blocked({"rootDir": str(bad_path)})
                    _assert_blocked({"centroSocialeSecondaryDir": str(bad_path)})
                    _assert_blocked({"bibliotecaSecondaryDir": str(bad_path)})
                    _assert_blocked({"salaProvveditoriSecondaryDir": str(bad_path)})

                saved = calendar_tools.save_calendar_config({
                    "rootDir": str(valid_root),
                    "centroSocialeSecondaryDir": str(valid_sec),
                    "bibliotecaSecondaryDir": str(valid_bib),
                    "salaProvveditoriSecondaryDir": str(valid_prov),
                })
                assert Path(saved["rootDir"]) == valid_root.resolve()
                assert Path(saved["centroSocialeSecondaryDir"]) == valid_sec.resolve()
                assert Path(saved["bibliotecaSecondaryDir"]) == valid_bib.resolve()
                assert Path(saved["salaProvveditoriSecondaryDir"]) == valid_prov.resolve()

    _with_isolated_env(_run)


def test_auto_backups_refresh_and_downloadable_exports():
    def _run(_cfg_dir: Path):
        with tempfile.TemporaryDirectory(prefix="cal_autobkp_") as sp_dir, \
             tempfile.TemporaryDirectory(prefix="cal_autobkp_sec_") as sec_dir, \
             tempfile.TemporaryDirectory(prefix="cal_dl_dest_") as dl_dir:
            root = Path(sp_dir)
            sec = Path(sec_dir)
            dest = Path(dl_dir)
            calendar_tools.save_calendar_config({
                "rootDir": str(root),
                "autoExport": True,
                "centroSocialeSecondaryDir": str(sec),
            })
            calendar_tools.save_event(root, {
                "title": "Conferenza Centro Sociale",
                "startDate": "2027-02-10",
                "space": "Centro Sociale Sala Conferenze",
                "status": "confermato",
            })
            calendar_tools.publish_exports(root)

            # 1. Backup automatico all'avvio + pulizia scaduti
            expired_dir = root / "_dati_calendario" / "_backup_eventi" / "20250101-100000"
            (expired_dir / "eventi").mkdir(parents=True, exist_ok=True)
            (expired_dir / "manifest.json").write_text(json.dumps({
                "id": "20250101-100000",
                "createdAt": (dt_datetime.now() - dt_timedelta(days=40)).isoformat(),
                "expiresAt": (dt_datetime.now() - dt_timedelta(days=10)).isoformat(),
                "eventCount": 0,
            }), encoding="utf-8")

            startup_res = calendar_tools.sync_calendar_on_startup()
            assert startup_res.get("startupBackup") is None
            assert not expired_dir.exists()

            # 2. Backup automatico alla chiusura (idempotente se chiamato 2 volte)
            calendar_tools.reset_shutdown_backup_guard()
            shut1 = calendar_tools.backup_calendar_on_shutdown()
            assert shut1["created"] is True
            assert shut1["backup"]["origin"] == "shutdown"
            shut2 = calendar_tools.backup_calendar_on_shutdown()
            assert shut2.get("skipped") is True

            state = calendar_tools.get_calendar_state()
            assert state["lastBackupAt"]
            assert len(state["trash"]) == 1

            # 3. Refresh manuale da SharePoint rilegge nuovi evt_*.json dei colleghi
            colleague_ev = calendar_tools.normalize_event({
                "id": "evt_20270215_colleague",
                "title": "Evento Collega SharePoint",
                "startDate": "2027-02-15",
                "space": "Sala Provveditori",
            })
            (root / "_dati_calendario" / "eventi" / f"{colleague_ev['id']}.json").write_text(
                json.dumps(colleague_ev), encoding="utf-8"
            )
            ref = calendar_tools.refresh_calendar_from_sharepoint()
            assert ref["externalChangesDetected"] is True
            assert ref["eventCount"] == 2
            assert any(e["title"] == "Evento Collega SharePoint" for e in ref["state"]["events"])

            # 4. Lista file scaricabili virtuale (on-demand dal DB JSON) e salvataggio su cartella scelta senza propagare readonly
            listing = calendar_tools.list_downloadable_export_files()
            files = listing["files"]
            assert any(f["filename"] == "Calendario_Eventi.xlsx" and f["year"] is None for f in files)
            assert any(f["filename"] == "Centro_Sociale.pdf" and f["sourceKey"] == "root" for f in files)
            assert any(f["filename"] == "Sala_Provveditori.pdf" and f["sourceKey"] == "root" for f in files)
            assert any(f["year"] == 2027 and f["filename"].endswith(".pdf") for f in files)

            pick_ids = [
                "root::Calendario_Eventi.xlsx",
                "root::Centro_Sociale.pdf",
                "root::Sala_Provveditori.pdf",
            ]
            saved = calendar_tools.save_export_files_to_folder(pick_ids, str(dest))
            assert saved["savedCount"] == 3
            saved_names = {item["filename"] for item in saved["savedFiles"]}
            assert "Calendario_Eventi.xlsx" in saved_names
            assert "Centro_Sociale.pdf" in saved_names
            assert "Sala_Provveditori.pdf" in saved_names
            for item in saved["savedFiles"]:
                p = Path(item["path"])
                assert p.is_file()
                assert not (p.stat().st_mode & 0o200 == 0)

            # Path traversal rifiutato
            try:
                calendar_tools.save_export_files_to_folder(["root::../secret.pdf"], str(dest))
                raise AssertionError("Atteso ValueError per path traversal")
            except ValueError:
                pass

    _with_isolated_env(_run)


def _assert_pdf_portrait_and_no_overlaps(pdf_bytes: bytes, label: str, *, expect_cover: bool = True) -> None:
    import calendar_export_layout as cel

    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        assert doc.page_count >= 1, f"{label}: nessuna pagina"
        for p_idx, page in enumerate(doc):
            r = page.rect
            assert r.height > r.width, f"{label} p.{p_idx + 1}: atteso A4 verticale, trovato {r}"
            assert abs(r.width - cel.PAGE_WIDTH_PT) < 2.0 and abs(r.height - cel.PAGE_HEIGHT_PT) < 2.0, (
                f"{label} p.{p_idx + 1}: dimensioni non A4 ({r.width}x{r.height})"
            )
            txt_all = page.get_text("text")
            if not expect_cover or p_idx >= 1:
                assert f"Pagina {p_idx + 1} di {doc.page_count}" in txt_all, f"{label} p.{p_idx + 1}: footer mancante"

            # Verifica assenza di sovrapposizioni tra righe di testo e rispetto dei margini
            line_boxes: list[tuple[fitz.Rect, str]] = []
            d = page.get_text("dict")
            for block in d.get("blocks", []):
                if block.get("type") != 0:
                    continue
                for line in block.get("lines", []):
                    spans = line.get("spans", [])
                    txt = "".join(s.get("text", "") for s in spans).strip()
                    if not txt:
                        continue
                    bbox = fitz.Rect(line["bbox"])
                    assert bbox.x0 >= cel.MARGIN_LEFT_PT - 2.0, f"{label} p.{p_idx + 1}: overflow sinistro {bbox} '{txt}'"
                    assert bbox.x1 <= cel.PAGE_WIDTH_PT - cel.MARGIN_RIGHT_PT + 2.0, f"{label} p.{p_idx + 1}: overflow destro {bbox} '{txt}'"
                    if "Pagina " not in txt:
                        assert bbox.y0 >= cel.MARGIN_TOP_PT - 2.0, f"{label} p.{p_idx + 1}: overflow superiore {bbox} '{txt}'"
                        assert bbox.y1 <= cel.CONTENT_BOTTOM_PT + 3.0, f"{label} p.{p_idx + 1}: overflow inferiore {bbox} '{txt}'"
                    line_boxes.append((bbox, txt))

            for i in range(len(line_boxes)):
                b1, t1 = line_boxes[i]
                for j in range(i + 1, len(line_boxes)):
                    b2, t2 = line_boxes[j]
                    inter = b1 & b2
                    if inter.is_empty:
                        continue
                    min_h = min(b1.height, b2.height)
                    min_w = min(b1.width, b2.width)
                    if min_h > 0 and min_w > 0 and (inter.height / min_h) > 0.35 and (inter.width / min_w) > 0.15:
                        raise AssertionError(f"{label} p.{p_idx + 1}: sovrapposizione tra '{t1}' {b1} e '{t2}' {b2}")


def _assert_docx_portrait_and_footer(docx_bytes: bytes, label: str, *, expect_protect: bool = False) -> str:
    with zipfile.ZipFile(io.BytesIO(docx_bytes), "r") as zf:
        names = set(zf.namelist())
        assert "word/document.xml" in names, f"{label}: manca word/document.xml"
        assert "word/footer1.xml" in names, f"{label}: manca word/footer1.xml"
        xml_txt = zf.read("word/document.xml").decode("utf-8")
        ftr_txt = zf.read("word/footer1.xml").decode("utf-8")
        assert 'w:w="11906" w:h="16838"' in xml_txt, f"{label}: formato pagina non A4 verticale"
        assert 'w:orient="landscape"' not in xml_txt, f"{label}: orientamento landscape residuo"
        assert "PAGE" in ftr_txt and "NUMPAGES" in ftr_txt, f"{label}: numerazione pagina mancante nel footer"
        if expect_protect:
            assert "word/settings.xml" in names, f"{label}: manca protezione sola lettura"
            settings_txt = zf.read("word/settings.xml").decode("utf-8")
            assert 'w:edit="readOnly"' in settings_txt and 'w:enforcement="1"' in settings_txt
        return xml_txt


def test_unified_portrait_exports_no_empty_days_and_no_pdf_overlaps():
    def _run(_cfg_dir: Path):
        import datetime as dt
        import calendar_exporters
        import calendar_space_reports

        with tempfile.TemporaryDirectory(prefix="cal_unified_") as sp_dir:
            root = Path(sp_dir)
            sec = root / "sec_cs"
            sec.mkdir()
            calendar_tools.save_calendar_config({
                "rootDir": str(root),
                "centroSocialeSecondaryDir": str(sec),
                "autoExport": False,
                "filePrefix": "Calendario_Salo",
            })

            # Eventi solo in gennaio e aprile 2027 (febbraio e marzo vuoti, e quasi tutti i giorni vuoti)
            ev1 = calendar_tools.save_event(root, {
                "title": "Concerto Sinfonico di Apertura con Orchestra Filarmonica del Benaco",
                "description": (
                    "Programma dettagliato con musiche classiche e contemporanee eseguite dal vivo "
                    "nel salone principale con ingresso gratuito e servizio d'accoglienza."
                ),
                "startDate": "2027-01-05",
                "endDate": "2027-01-05",
                "startTime": "20:30",
                "endTime": "23:00",
                "openingTime": "Allestimento dalle 18:00",
                "space": "Centro Sociale Sala Conferenze",
                "backupSpace": "Biblioteca Auditorium",
                "category": "evento",
                "nature": "comunale",
                "visibility": "pubblico",
                "tags": ["Musica", "Cultura", "Salò in Scena"],
                "organizer": "Assessorato alla Cultura Città di Salò",
                "status": "confermato",
                "ancRequested": True,
                "ancNotes": "Presidio ingressi dalle 19:30 alle 23:30 con due volontari dedicati",
                "internalNotes": "Verificare microfoni radio e disposizione sedie prima dell'apertura.",
            })[0]

            ev2 = calendar_tools.save_event(root, {
                "title": "Consiglio Aperto e Forum Associazioni Locali del Territorio",
                "description": "Incontro operativo per programmazione attività estive, spazi e logistica.",
                "startDate": "2027-04-20",
                "endDate": "2027-04-20",
                "startTime": "17:30",
                "endTime": "19:30",
                "space": "Sala Provveditori",
                "category": "incontro",
                "nature": "patrocinata",
                "visibility": "pubblico",
                "tags": ["Partecipazione", "Estate"],
                "organizer": "Consulta Associazioni",
                "status": "da_confermare",
                "internalNotes": "Confermare disponibilità proiettore.",
            })[0]

            # Altri eventi fitti sullo stesso anno per stressare il multi-pagina senza sovrapposizioni
            extra_ids: list[str] = []
            for idx_e in range(1, 14):
                day_s = f"2027-04-{10 + idx_e:02d}"
                saved_e = calendar_tools.save_event(root, {
                    "title": f"Evento Stress Impaginazione N.{idx_e} con Titolo Lungo di Prova",
                    "description": f"Descrizione estesa dell'evento numero {idx_e} per verificare il wrapping multi-riga e il salto pagina automatico senza tagli.",
                    "startDate": day_s,
                    "endDate": day_s,
                    "startTime": "10:00",
                    "endTime": "12:30",
                    "space": "Fossa - Piazza V. Emanuele II",
                    "backupSpace": "Sala Provveditori",
                    "category": "evento",
                    "nature": "comunale",
                    "visibility": "pubblico",
                    "tags": ["Musica", "Cultura"],
                    "organizer": "Ufficio Eventi",
                    "status": "confermato",
                    "ancRequested": (idx_e % 3 == 0),
                    "ancNotes": "Servizio ANC richiesto" if (idx_e % 3 == 0) else "",
                })[0]
                extra_ids.append(saved_e["id"])

            pub = calendar_tools.publish_exports(root, today=dt.date(2027, 1, 1))
            assert not pub["locked"]

            # 1) Verifica tutti i PDF e DOCX pubblicati (rolling 6 mesi + anno 2027 + report sale + secondaria CS)
            for pdf_p in [
                root / "Calendario_Salo_uso_interno.pdf",
                root / "Calendario_Salo_pubblico.pdf",
                root / "Calendario_Salo_ANC.pdf",
                root / "2027" / "Calendario_Salo_2027_uso_interno.pdf",
                root / "2027" / "Calendario_Salo_2027_pubblico.pdf",
                root / "2027" / "Calendario_Salo_2027_ANC.pdf",
                root / "Centro_Sociale.pdf",
                root / "Sala_Provveditori.pdf",
                root / "2027" / "Centro_Sociale_2027.pdf",
                root / "2027" / "Sala_Provveditori_2027.pdf",
                sec / "Centro_Sociale.pdf",
                sec / "2027" / "Centro_Sociale_2027.pdf",
            ]:
                assert pdf_p.is_file(), f"PDF mancante: {pdf_p}"
                has_cover = "Calendario_Salo_uso_interno" in pdf_p.name or "Calendario_Salo_pubblico" in pdf_p.name or "_2027_uso_interno" in pdf_p.name or "_2027_pubblico" in pdf_p.name
                _assert_pdf_portrait_and_no_overlaps(pdf_p.read_bytes(), str(pdf_p.name), expect_cover=has_cover)

            for docx_p in [
                root / "Calendario_Salo.docx",
                root / "2027" / "Calendario_Salo_2027.docx",
                root / "Centro_Sociale.docx",
                root / "Sala_Provveditori.docx",
                root / "2027" / "Centro_Sociale_2027.docx",
                root / "2027" / "Sala_Provveditori_2027.docx",
                sec / "Centro_Sociale.docx",
                sec / "2027" / "Centro_Sociale_2027.docx",
            ]:
                assert docx_p.is_file(), f"DOCX mancante: {docx_p}"
                is_sec = sec in docx_p.parents
                _assert_docx_portrait_and_footer(docx_p.read_bytes(), str(docx_p.name), expect_protect=is_sec)

            # 2) Verifica assenza TOTALE di giorni vuoti e mesi vuoti (sia full che selezione manuale / filtro rapido)
            sparse_ids = [ev1["id"], ev2["id"]]
            for fmt in ("pdf", "docx"):
                sel_bytes, _, _ = calendar_exporters.export_events(root, sparse_ids, fmt)
                flt_bytes, _, _ = calendar_exporters.export_events(root, sparse_ids, fmt, filter_name="Eventi Estate")
                if fmt == "pdf":
                    _assert_pdf_portrait_and_no_overlaps(sel_bytes, "selezione.pdf", expect_cover=True)
                    _assert_pdf_portrait_and_no_overlaps(flt_bytes, "filtro.pdf", expect_cover=True)
                    with fitz.open(stream=flt_bytes, filetype="pdf") as fdoc:
                        ftxt = "\n".join(p.get_text("text") for p in fdoc)
                    assert "Eventi Estate (2 eventi)" in ftxt
                    assert "FEBBRAIO 2027" not in ftxt
                    assert "MARZO 2027" not in ftxt
                    assert "GEN 2027 ·" not in ftxt
                    assert "APR 2027 ·" not in ftxt
                    assert "Mercoledì" not in ftxt  # 6 gen 2027 (giorno vuoto) non deve apparire
                else:
                    _assert_docx_portrait_and_footer(sel_bytes, "selezione.docx")
                    fxml = _assert_docx_portrait_and_footer(flt_bytes, "filtro.docx")
                    assert "Eventi Estate (2 eventi)" in fxml
                    assert "FEBBRAIO 2027" not in fxml
                    assert "MARZO 2027" not in fxml
                    assert "GEN 2027 ·" not in fxml
                    assert "APR 2027 ·" not in fxml
                    assert "Mercoledì" not in fxml

            # Verifica assenza giorni/mesi vuoti anche nel file principale uso interno (gennaio + aprile, febbraio/marzo assenti)
            with fitz.open(root / "Calendario_Salo_uso_interno.pdf") as main_pdf:
                mtxt = "\n".join(p.get_text("text") for p in main_pdf)
            assert "FEBBRAIO 2027" not in mtxt
            assert "MARZO 2027" not in mtxt
            assert "GEN 2027 ·" not in mtxt
            assert "APR 2027 ·" not in mtxt

            # Verifica ANC DOCX A4 portrait
            st = calendar_tools.get_calendar_state()
            anc_docx = calendar_tools.build_anc_docx_bytes(st["events"], st["meta"])
            _assert_docx_portrait_and_footer(anc_docx, "ANC.docx")

            # Verifica Centro Sociale report sale ha sezioni separate e Sala Conferenze contiene ev1
            assert len(calendar_space_reports.SPACE_REPORT_GROUPS) >= 2

    _with_isolated_env(_run)


def test_event_locks_and_optimistic_concurrency():
    def _run(_cfg_dir: Path):
        with tempfile.TemporaryDirectory(prefix="cal_locks_") as sp_dir:
            root = Path(sp_dir)
            calendar_tools.save_calendar_config({"rootDir": str(root), "autoExport": False})
            op_a = {"first_name": "Mario", "last_name": "Rossi", "email": "mario.rossi@comune.salo.bs.it"}
            op_b = {"first_name": "Laura", "last_name": "Bianchi", "email": "laura.bianchi@comune.salo.bs.it"}

            ev = calendar_tools.save_event(
                root,
                {"title": "Consiglio Comunale", "startDate": "2027-04-10", "space": "Sala Provveditori"},
                operator=op_a,
            )[0]
            ev_id = ev["id"]
            orig_updated_at = ev["updatedAt"]

            # 1) Operatore A acquisisce il lock; Operatore B viene bloccato
            acq_a = calendar_tools.acquire_event_lock(root, ev_id, session_id="sess-a", operator=op_a)
            assert acq_a["acquired"] is True and acq_a["lockedByOther"] is False

            acq_b = calendar_tools.acquire_event_lock(root, ev_id, session_id="sess-b", operator=op_b)
            assert acq_b["acquired"] is False and acq_b["lockedByOther"] is True
            assert acq_b["lock"]["holderName"] == "Mario Rossi"

            # 2) Operatore B non può rilasciare il lock di A né salvare/eliminare/spostare
            assert calendar_tools.release_event_lock(root, ev_id, session_id="sess-b", operator=op_b) is False
            try:
                calendar_tools.save_event(
                    root,
                    {**ev, "title": "Modifica non autorizzata"},
                    operator=op_b,
                    session_id="sess-b",
                )
                raise AssertionError("Atteso CalendarConflictError per evento bloccato")
            except calendar_tools.CalendarConflictError as exc:
                assert exc.code == "EVENT_LOCKED"
                assert "Mario Rossi" in str(exc)

            # 3) Rilascio da parte di A -> A salva -> B prova a salvare con expected_updated_at vecchio
            assert calendar_tools.release_event_lock(root, ev_id, session_id="sess-a", operator=op_a) is True
            assert calendar_tools.list_event_locks(root) == {}

            saved_a = calendar_tools.save_event(
                root,
                {**ev, "title": "Consiglio Comunale (Aggiornato)"},
                operator=op_a,
                expected_updated_at=orig_updated_at,
                session_id="sess-a",
            )[0]
            assert saved_a["title"] == "Consiglio Comunale (Aggiornato)"

            try:
                calendar_tools.save_event(
                    root,
                    {**ev, "title": "Sovrascrittura tardiva di B"},
                    operator=op_b,
                    expected_updated_at=orig_updated_at,
                    session_id="sess-b",
                )
                raise AssertionError("Atteso CalendarConflictError per conflitto optimistic concurrency")
            except calendar_tools.CalendarConflictError as exc:
                assert exc.code == "EVENT_MODIFIED"
                assert "Mario Rossi" in str(exc)
                assert "Chiudi l'evento" in str(exc)

            # 4) Lock scaduto viene ignorato da list_event_locks e può essere acquisito da B
            lock_path = root / "_dati_calendario" / "locks" / f"{ev_id}.lock.json"
            calendar_tools._atomic_write_json(lock_path, {
                "eventId": ev_id,
                "holderName": "Mario Rossi",
                "holderEmail": op_a["email"],
                "sessionId": "sess-a",
                "acquiredAt": "2020-01-01T10:00:00+01:00",
                "updatedAt": "2020-01-01T10:00:00+01:00",
                "expiresAt": "2020-01-01T10:01:00+01:00",
            })
            assert calendar_tools.list_event_locks(root) == {}
            acq_b2 = calendar_tools.acquire_event_lock(root, ev_id, session_id="sess-b", operator=op_b)
            assert acq_b2["acquired"] is True
            assert calendar_tools.release_event_lock(root, ev_id, session_id="sess-b", operator=op_b) is True

    _with_isolated_env(_run)


def main():
    test_single_folder_storage_crud_move_and_conflicts()
    test_exports_docx_xlsx_pdf_and_roundtrip_import()
    test_locked_file_and_readonly_resilience()
    test_spaces_migration_custom_duplicate_guard_and_cleanup()
    test_extended_events_schedule_holidays_conflicts_and_exports()
    test_text_normalization_classification_and_anc_exports()
    test_multiformat_importers_and_excel_grid()
    test_auto_ai_escalation_ocr_before_ai_and_selective_commit()
    test_default_spaces_cleanup_and_aliases()
    test_space_fuzzy_resolution_thresholds()
    test_p7m_import_and_ai_adapter_escalation()
    test_space_reports_centro_sociale_sections_and_provveditori()
    test_clear_all_backup_restore_expiry_and_delete_snapshot()
    test_delete_events_updates_year_archives()
    test_export_selected_roundtrip_structured_formats()
    test_multiuser_sharepoint_mtime_and_daily_year_rollover()
    test_centro_sociale_secondary_protection_and_anti_tamper()
    test_operator_profile_audit_bulk_import_and_export_exclusion()
    test_calendar_config_blocks_app_dir_and_appdata_paths()
    test_auto_backups_refresh_and_downloadable_exports()
    test_unified_portrait_exports_no_empty_days_and_no_pdf_overlaps()
    test_event_locks_and_optimistic_concurrency()
    print("OK — test_calendar_tools.py: tutti i test superati.")


if __name__ == "__main__":
    main()
