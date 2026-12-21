"""Test per validazione percorsi, blocco versione obsoleta, migrazione idempotente e residui SharePoint."""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
from datetime import date as dt_date
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))
import calendar_space_reports
import calendar_tools
import config_store
import startup_safety


def _with_isolated_env(fn, *, app_version: str | None = None):
    effective_ver = app_version or startup_safety.DEFAULT_MIN_REQUIRED_VERSION
    with tempfile.TemporaryDirectory(prefix="safety_test_cfg_") as cfg_dir:
        prev_dir = os.environ.get("ASSISTENTE_PA_DATA_DIR")
        prev_ver = os.environ.get("ASSISTENTE_PA_APP_VERSION")
        os.environ["ASSISTENTE_PA_DATA_DIR"] = cfg_dir
        os.environ["ASSISTENTE_PA_APP_VERSION"] = effective_ver
        startup_safety.clear_remote_version_policy()
        real_window = calendar_tools.rolling_export_window
        frozen = lambda today=None: real_window(today or dt_date(2026, 12, 1))
        try:
            with mock.patch.object(calendar_tools, "rolling_export_window", side_effect=frozen):
                return fn(Path(cfg_dir))
        finally:
            startup_safety.clear_remote_version_policy()
            if prev_dir is None:
                os.environ.pop("ASSISTENTE_PA_DATA_DIR", None)
            else:
                os.environ["ASSISTENTE_PA_DATA_DIR"] = prev_dir
            if prev_ver is None:
                os.environ.pop("ASSISTENTE_PA_APP_VERSION", None)
            else:
                os.environ["ASSISTENTE_PA_APP_VERSION"] = prev_ver


def test_version_comparison_parity():
    assert startup_safety.compare_versions("0.15.0-beta.6", "0.15.0-beta.7") == -1
    assert startup_safety.compare_versions("0.14.9", "0.15.0-beta.7") == -1
    assert startup_safety.compare_versions("0.15.0-beta.7", "0.15.0-beta.7") == 0
    assert startup_safety.compare_versions("v0.15.0-beta.7", "0.15.0-beta.7") == 0
    assert startup_safety.compare_versions("0.15.0", "0.15.0-beta.7") == 1
    assert startup_safety.compare_versions("0.15.0-rc.1", "0.15.0-beta.7") == 1


def test_path_validation_suspends_sync_without_recreating_missing_dirs():
    def _run(_cfg_dir: Path):
        with tempfile.TemporaryDirectory(prefix="safety_paths_") as base_tmp:
            base = Path(base_tmp)
            root = base / "cal_root"
            sec = base / "cs_secondary"
            bib = base / "bib_secondary"
            prov = base / "prov_secondary"
            root.mkdir()
            sec.mkdir()
            bib.mkdir()
            prov.mkdir()

            calendar_tools.save_calendar_config({
                "rootDir": str(root),
                "centroSocialeSecondaryDir": str(sec),
                "bibliotecaSecondaryDir": str(bib),
                "salaProvveditoriSecondaryDir": str(prov),
                "autoExport": True,
            })
            calendar_tools.save_event(root, {
                "title": "Conferenza Test",
                "startDate": "2026-12-20",
                "space": "Centro Sociale Sala Conferenze",
            })

            # 1) Rimozione cartelle opzionali: non devono essere ricreate e sospendono solo i target mancanti
            shutil.rmtree(sec)
            shutil.rmtree(bib)
            shutil.rmtree(prov)
            val_opt = startup_safety.validate_configured_paths()
            assert val_opt["valid"] is False
            assert set(val_opt["suspendedSyncTargets"]) == {"centroSocialeSecondary", "bibliotecaSecondary", "salaProvveditoriSecondary"}

            pub = calendar_tools.publish_exports(root)
            assert set(pub["suspendedPaths"]) == {"centroSocialeSecondary", "bibliotecaSecondary", "salaProvveditoriSecondary"}
            assert not sec.exists()
            assert not bib.exists()
            assert not prov.exists()
            assert (root / "Calendario_Eventi.xlsx").is_file()
            assert (root / "Centro_Sociale.xlsx").is_file()
            assert (root / "Sala_Provveditori.xlsx").is_file()

            # 2) Rimozione _dati_calendario/eventi: sospende DB e sync
            shutil.rmtree(root / "_dati_calendario" / "eventi")
            val_db = startup_safety.validate_configured_paths()
            assert "database" in val_db["suspendedSyncTargets"]
            assert any(m["key"] == "databaseDir" for m in val_db["missing"])
            st_db = calendar_tools.get_calendar_state()
            assert "database" in st_db["suspendedPaths"]
            assert st_db["syncStatus"]["autoSynced"] is False
            assert not (root / "_dati_calendario" / "eventi").exists()

            # 3) Rimozione completa rootDir: sospende tutto e non ricrea root
            shutil.rmtree(root)
            val_root = startup_safety.validate_configured_paths()
            assert "root" in val_root["suspendedSyncTargets"]
            startup_res = calendar_tools.sync_calendar_on_startup()
            assert startup_res["autoSynced"] is False
            assert "root" in startup_res["suspendedPaths"]
            st_root = calendar_tools.get_calendar_state()
            assert st_root["exists"] is False
            assert not root.exists()

    _with_isolated_env(_run)


def test_obsolete_version_blocks_sharepoint_writes_and_sync():
    def _run_old(_cfg_dir: Path):
        with tempfile.TemporaryDirectory(prefix="safety_ver_old_") as sp_dir:
            root = Path(sp_dir)
            (root / "_dati_calendario" / "eventi").mkdir(parents=True)
            (root / "_dati_calendario" / "meta.json").write_text(
                json.dumps({"min_required_version": startup_safety.DEFAULT_MIN_REQUIRED_VERSION}),
                encoding="utf-8",
            )
            calendar_tools.save_calendar_config({"rootDir": str(root), "autoExport": True})

            policy = startup_safety.evaluate_version_policy(root)
            assert policy["blocked"] is True
            assert policy["minRequiredVersion"] == startup_safety.DEFAULT_MIN_REQUIRED_VERSION

            for action in (
                lambda: calendar_tools.save_event(root, {"title": "Bloccato", "startDate": "2026-12-20"}),
                lambda: calendar_tools.publish_exports(root),
                lambda: calendar_tools.save_spaces(root, calendar_tools.DEFAULT_SPACES),
                lambda: calendar_tools.delete_event(root, "evt_20261220_12345678"),
            ):
                try:
                    action()
                    raise AssertionError("Atteso VersionBlockedError per versione obsoleta")
                except startup_safety.VersionBlockedError:
                    pass

            st = calendar_tools.get_calendar_state()
            assert st["versionBlocked"] is True
            assert st["syncStatus"]["autoSynced"] is False
            assert not (root / "Calendario_Eventi.xlsx").exists()

            sync_start = calendar_tools.sync_calendar_on_startup()
            assert sync_start["autoSynced"] is False
            assert sync_start.get("versionBlocked") is True

    _with_isolated_env(_run_old, app_version="0.15.0-beta.7")

    def _run_current(_cfg_dir: Path):
        with tempfile.TemporaryDirectory(prefix="safety_ver_ok_") as sp_dir:
            root = Path(sp_dir)
            calendar_tools.save_calendar_config({"rootDir": str(root), "autoExport": False})
            meta = json.loads((root / "_dati_calendario" / "meta.json").read_text(encoding="utf-8"))
            assert meta["min_required_version"] == startup_safety.DEFAULT_MIN_REQUIRED_VERSION

            # Se SharePoint o GitHub hanno una min_required_version più alta, non viene mai abbassata
            meta["min_required_version"] = "0.16.0"
            calendar_tools._atomic_write_json(root / "_dati_calendario" / "meta.json", meta)
            startup_safety.stamp_sharepoint_min_version(root)
            meta_after = json.loads((root / "_dati_calendario" / "meta.json").read_text(encoding="utf-8"))
            assert meta_after["min_required_version"] == "0.16.0"
            assert startup_safety.evaluate_version_policy(root)["blocked"] is True

            # Verifica anche blocco da policy remota GitHub
            meta_after["min_required_version"] = startup_safety.DEFAULT_MIN_REQUIRED_VERSION
            calendar_tools._atomic_write_json(root / "_dati_calendario" / "meta.json", meta_after)
            startup_safety.set_remote_version_policy({"minRequiredVersion": "0.99.0", "reason": "Release stabile obbligatoria"})
            rem_pol = startup_safety.evaluate_version_policy(root)
            assert rem_pol["blocked"] is True
            assert rem_pol["source"] == "github"

    _with_isolated_env(_run_current, app_version=startup_safety.DEFAULT_MIN_REQUIRED_VERSION)


def test_idempotent_json_migration_preserves_past_and_future_events():
    def _run(_cfg_dir: Path):
        with tempfile.TemporaryDirectory(prefix="safety_mig_") as sp_dir:
            root = Path(sp_dir)
            e_dir = root / "_dati_calendario" / "eventi"
            e_dir.mkdir(parents=True)

            legacy_events = [
                {
                    "id": "evt_20240510_past0001",
                    "title": "Saggio Primavera",
                    "startDate": "2024-05-10",
                    "endDate": "2024-05-10",
                    "space": "Pelestra Comunelae",
                    "backupSpace": "Pelestra Comunale",
                    "updatedAt": "2024-05-01T10:00:00",
                },
                {
                    "id": "evt_20250915_past0002",
                    "title": "Assemblea Sport",
                    "startDate": "2025-09-15",
                    "endDate": "2025-09-15",
                    "space": "Palestra comunale",
                    "updatedAt": "2025-09-01T09:00:00",
                },
                {
                    "id": "evt_20270320_fut00003",
                    "title": "Convegno Futuro",
                    "startDate": "2027-03-20",
                    "endDate": "2027-03-20",
                    "space": "Centro Sociale Sala CONFERENZE",
                    "backupSpace": "Piazza V. Emanuele II",
                    "updatedAt": "2026-12-01T11:30:00",
                },
            ]
            for ev in legacy_events:
                (e_dir / f"{ev['id']}.json").write_text(json.dumps(ev, indent=2), encoding="utf-8")

            mtimes_initial = {p.name: p.stat().st_mtime_ns for p in e_dir.glob("*.json")}
            raw_initial = {p.name: p.read_bytes() for p in e_dir.glob("*.json")}

            calendar_tools.save_calendar_config({"rootDir": str(root), "autoExport": False})

            # I file evt_*.json esistenti non devono mai essere riscritti o migrati su disco
            assert {p.name: p.stat().st_mtime_ns for p in e_dir.glob("*.json")} == mtimes_initial
            assert {p.name: p.read_bytes() for p in e_dir.glob("*.json")} == raw_initial

            # La normalizzazione di sale legacy avviene in memoria in sola lettura
            loaded = {ev["id"]: ev for ev in calendar_tools.load_events(root)}
            assert loaded["evt_20240510_past0001"]["space"] == "Centro Sociale Palestra"
            assert loaded["evt_20240510_past0001"]["backupSpace"] == "Centro Sociale Palestra"
            assert loaded["evt_20250915_past0002"]["space"] == "Centro Sociale Palestra"
            assert loaded["evt_20270320_fut00003"]["space"] == "Centro Sociale Sala Conferenze"
            assert loaded["evt_20270320_fut00003"]["backupSpace"] == "Fossa - Piazza V. Emanuele II"

            # Verifica che get_calendar_state, sync_calendar_on_startup e migrate_events_if_needed non alterino mtime/contenuto
            time.sleep(0.02)
            res2 = startup_safety.migrate_events_if_needed(root, force=True)
            assert res2["ranNow"] is True
            assert res2["migratedCount"] == 0
            calendar_tools.get_calendar_state()
            calendar_tools.sync_calendar_on_startup()
            assert {p.name: p.stat().st_mtime_ns for p in e_dir.glob("*.json")} == mtimes_initial
            assert {p.name: p.read_bytes() for p in e_dir.glob("*.json")} == raw_initial

    _with_isolated_env(_run)


def test_legacy_residues_detection_archive_and_ignore():
    def _run(_cfg_dir: Path):
        with (
            tempfile.TemporaryDirectory(prefix="safety_res_root_") as r_dir,
            tempfile.TemporaryDirectory(prefix="safety_res_sec_") as sec_dir,
            tempfile.TemporaryDirectory(prefix="safety_res_bib_") as bib_dir,
            tempfile.TemporaryDirectory(prefix="safety_res_prov_") as prov_dir,
        ):
            root, sec, bib, prov = Path(r_dir), Path(sec_dir), Path(bib_dir), Path(prov_dir)
            calendar_tools.save_calendar_config({
                "rootDir": str(root),
                "centroSocialeSecondaryDir": str(sec),
                "bibliotecaSecondaryDir": str(bib),
                "salaProvveditoriSecondaryDir": str(prov),
                "autoExport": True,
            })
            calendar_tools.save_event(root, {
                "title": "Incontro Centro Sociale",
                "startDate": "2026-12-22",
                "space": "Centro Sociale Sala Conferenze",
            })
            calendar_tools.save_event(root, {
                "title": "Letture Biblioteca",
                "startDate": "2026-12-22",
                "space": "Biblioteca Auditorium",
            })
            calendar_tools.save_event(root, {
                "title": "Riunione Sala Provveditori",
                "startDate": "2026-12-22",
                "space": "Sala Provveditori",
            })
            calendar_tools.publish_exports(root)

            # Inserisci residui obsoleti accanto ai file attivi (i report sale in root non devono essere segnalati)
            legacy_backup = root / "_backup_eventi" / "snap_old"
            legacy_backup.mkdir(parents=True)
            (legacy_backup / "manifest.json").write_text("{}", encoding="utf-8")
            legacy_root_pdf = root / "Vecchio_Calendario_2024.pdf"
            legacy_root_pdf.write_bytes(b"%PDF-1.4")
            legacy_sec_pdf = sec / "Sala_Provveditori.pdf"
            legacy_sec_pdf.write_bytes(b"%PDF-1.4")
            calendar_space_reports._set_readonly(legacy_sec_pdf)
            legacy_bib_xlsx = bib / "Centro_Sociale.xlsx"
            legacy_bib_xlsx.write_bytes(b"old-xlsx")
            legacy_prov_docx = prov / "Biblioteca.docx"
            legacy_prov_docx.write_bytes(b"old-docx")

            detected = startup_safety.detect_legacy_residues()
            rel_names = {item["relativePath"] for item in detected["pending"]}
            assert rel_names == {
                "_backup_eventi",
                "Vecchio_Calendario_2024.pdf",
                "Sala_Provveditori.pdf",
                "Centro_Sociale.xlsx",
                "Biblioteca.docx",
            }
            # Mai eliminati dal rilevamento
            assert legacy_root_pdf.is_file()
            assert legacy_sec_pdf.is_file()

            # Test Ignora su un elemento
            ign_res = startup_safety.ignore_legacy_residues([str(legacy_root_pdf)])
            assert len(ign_res["safety"]["legacyResidues"]["pending"]) == 4

            # Test Sposta in _archivio_obsoleti sui rimanenti pending
            arch_res = startup_safety.archive_legacy_residues()
            assert arch_res["archivedCount"] == 4
            assert arch_res["locked"] == []
            assert not legacy_backup.exists()
            assert not legacy_sec_pdf.exists()
            assert not legacy_bib_xlsx.exists()
            assert not legacy_prov_docx.exists()
            assert (root / "_archivio_obsoleti" / "_backup_eventi" / "snap_old" / "manifest.json").is_file()
            assert (sec / "_archivio_obsoleti" / "Sala_Provveditori.pdf").is_file()
            assert (bib / "_archivio_obsoleti" / "Centro_Sociale.xlsx").is_file()
            assert (prov / "_archivio_obsoleti" / "Biblioteca.docx").is_file()
            # I file attivi non vengono mai toccati
            assert (root / "Calendario_Eventi.xlsx").is_file()
            assert (root / "Centro_Sociale.xlsx").is_file()
            assert (root / "Sala_Provveditori.xlsx").is_file()
            assert (sec / "Centro_Sociale.xlsx").is_file()
            assert (bib / "Biblioteca.xlsx").is_file()
            assert (prov / "Sala_Provveditori.xlsx").is_file()

    _with_isolated_env(_run)


def test_startup_and_dashboard_state_never_rewrite_export_pdfs():
    """Avvio server e mount Dashboard (GET /api/calendar/state) non devono mai rigenerare o
    riscrivere i PDF principali (`uso_interno`, `pubblico`, `ANC`), gli altri export o `evt_*.json`."""
    import datetime as dt_mod
    from unittest import mock

    def _run(_cfg_dir: Path):
        with tempfile.TemporaryDirectory(prefix="safety_no_pdf_upload_") as r_dir:
            root = Path(r_dir)
            real_window = calendar_tools.rolling_export_window

            with mock.patch.object(
                calendar_tools,
                "rolling_export_window",
                side_effect=lambda today=None: real_window(today or dt_mod.date(2026, 12, 20)),
            ):
                calendar_tools.save_calendar_config({
                    "rootDir": str(root),
                    "autoExport": True,
                })
                calendar_tools.save_event(root, {
                    "title": "Evento Natale",
                    "startDate": "2026-12-22",
                    "space": "Sala Provveditori",
                    "visibility": "pubblico",
                    "ancRequested": True,
                    "ancNotes": "Presidio ingresso",
                })
                calendar_tools.publish_exports(root)

            export_targets = [
                root / "Calendario_Eventi_uso_interno.pdf",
                root / "Calendario_Eventi_pubblico.pdf",
                root / "Calendario_Eventi_ANC.pdf",
                root / "Calendario_Eventi.docx",
                root / "Calendario_Eventi.xlsx",
            ]
            for p in export_targets:
                assert p.is_file(), f"Export atteso mancante: {p.name}"

            e_dir = root / "_dati_calendario" / "eventi"
            # Simula: 1) nuovo PC (stato sync locale cancellato), 2) giorno successivo, 3) nuovo evt_*.json da collega
            sync_state_file = config_store.get_data_dir() / "calendar_sync_state.json"
            if sync_state_file.is_file():
                sync_state_file.unlink()

            colleague_ev = calendar_tools.normalize_event({
                "id": "evt_20261224_collega",
                "title": "Incontro Collega",
                "startDate": "2026-12-24",
                "space": "Biblioteca Auditorium",
            })
            (e_dir / f"{colleague_ev['id']}.json").write_text(
                json.dumps(colleague_ev, indent=2), encoding="utf-8"
            )

            export_mtimes_before = {p.name: p.stat().st_mtime_ns for p in export_targets}
            export_bytes_before = {p.name: p.read_bytes() for p in export_targets}
            evt_mtimes_before = {p.name: p.stat().st_mtime_ns for p in e_dir.glob("*.json")}
            evt_bytes_before = {p.name: p.read_bytes() for p in e_dir.glob("*.json")}

            time.sleep(0.03)
            with mock.patch.object(
                calendar_tools,
                "rolling_export_window",
                side_effect=lambda today=None: real_window(today or dt_mod.date(2026, 12, 21)),
            ):
                startup_res = calendar_tools.sync_calendar_on_startup()
                assert startup_res["autoSynced"] is False

                dash_state = calendar_tools.get_calendar_state()
                assert dash_state["syncStatus"]["autoSynced"] is False
                # Gli avvisi Dashboard leggono comunque il nuovo evento del collega in memoria
                assert any(ev["title"] == "Incontro Collega" for ev in dash_state["events"])

                # Zero riscritture / upload di PDF, DOCX, XLSX e evt_*.json
                assert {p.name: p.stat().st_mtime_ns for p in export_targets} == export_mtimes_before
                assert {p.name: p.read_bytes() for p in export_targets} == export_bytes_before
                assert {p.name: p.stat().st_mtime_ns for p in e_dir.glob("*.json")} == evt_mtimes_before
                assert {p.name: p.read_bytes() for p in e_dir.glob("*.json")} == evt_bytes_before

                # Il click esplicito su "Aggiorna / Rileggi da SharePoint" continua invece a riallineare
                ref_res = calendar_tools.refresh_calendar_from_sharepoint()
                assert ref_res["state"]["syncStatus"]["autoSynced"] is True
                assert {p.name: p.stat().st_mtime_ns for p in e_dir.glob("*.json")} == evt_mtimes_before

    _with_isolated_env(_run)


def main():
    test_version_comparison_parity()
    test_path_validation_suspends_sync_without_recreating_missing_dirs()
    test_obsolete_version_blocks_sharepoint_writes_and_sync()
    test_idempotent_json_migration_preserves_past_and_future_events()
    test_legacy_residues_detection_archive_and_ignore()
    test_startup_and_dashboard_state_never_rewrite_export_pdfs()
    print("OK — test_startup_safety.py: tutti i test superati.")


if __name__ == "__main__":
    main()
