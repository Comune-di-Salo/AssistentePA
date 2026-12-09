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

            # Verifica struttura DOCX valida (A4 orizzontale, 6 colonne, logo + contenuti)
            with zipfile.ZipFile(docx_path, "r") as zf:
                names = set(zf.namelist())
                assert "word/document.xml" in names
                assert "word/media/comune_salo_logo.png" in names
                xml_txt = zf.read("word/document.xml").decode("utf-8")
                assert 'w:orient="landscape"' in xml_txt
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

            # Verifica PDF uso interno A4 orizzontale multipagina + testo
            with fitz.open(pdf_path) as doc:
                assert doc.page_count >= 2
                assert doc[0].rect.width > doc[0].rect.height
                all_txt = " ".join("\n".join(p.get_text() for p in doc).split())
                assert "CALENDARIO EVENTI" in all_txt
                assert "Concerto Gospel" in all_txt
                assert "ORARIO" in all_txt

            # Verifica PDF pubblico in SharePoint esclude matrimoni, chiusure e bozze da confermare
            with fitz.open(pdf_pub_path) as pdoc:
                assert pdoc[0].rect.width > pdoc[0].rect.height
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
                assert len(pub["locked"]) == 1
                assert pub["locked"][0]["format"] == "docx"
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
            assert "Centro Sociale Sala CONFERENZE" in names
            assert "Centro Sociale Saletta di ritrovo" in names
            assert "Centro Sociale Saletta Bar" in names
            assert "Centro Sociale Palestra" in names
            assert "Centro Sociale Segreteria" in names
            assert "Centro Sociale Locale adiacente alla segreteria" in names
            assert "Fossa Piazza Vittorio Emanuele II" in names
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
                "space": "Piazza V. Emanuele II",
                "backupSpace": "Sala Provveditori",
            })
            calendar_tools.save_event(root, {
                "title": "Concerto Gospel a cura di “Academy Gospel Ensemble”",
                "startDate": "2026-12-24",
                "endDate": "2026-12-24",
                "startTime": "16:00",
                "space": "Piazza V. Emanuele II",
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
                        "space": "Fossa Piazza Vittorio Emanuele II",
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
                        "space": "Fossa Piazza Vittorio Emanuele II",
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
                    "space": "Fossa Piazza Vittorio Emanuele II",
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


def main():
    test_single_folder_storage_crud_move_and_conflicts()
    test_exports_docx_xlsx_pdf_and_roundtrip_import()
    test_locked_file_and_readonly_resilience()
    test_spaces_migration_custom_duplicate_guard_and_cleanup()
    test_extended_events_schedule_holidays_conflicts_and_exports()
    test_text_normalization_classification_and_anc_exports()
    print("OK — test_calendar_tools.py: tutti i test superati.")


if __name__ == "__main__":
    main()
