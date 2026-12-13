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


def _with_isolated_env(fn, *, app_version: str = "0.15.0-beta.7"):
    with tempfile.TemporaryDirectory(prefix="safety_test_cfg_") as cfg_dir:
        prev_dir = os.environ.get("ASSISTENTE_PA_DATA_DIR")
        prev_ver = os.environ.get("ASSISTENTE_PA_APP_VERSION")
        os.environ["ASSISTENTE_PA_DATA_DIR"] = cfg_dir
        os.environ["ASSISTENTE_PA_APP_VERSION"] = app_version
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
            rep = base / "space_reports"
            sec = base / "cs_secondary"
            root.mkdir()
            rep.mkdir()
            sec.mkdir()

            calendar_tools.save_calendar_config({
                "rootDir": str(root),
                "spaceReportsDir": str(rep),
                "centroSocialeSecondaryDir": str(sec),
                "autoExport": True,
            })
            calendar_tools.save_event(root, {
                "title": "Conferenza Test",
                "startDate": "2026-12-20",
                "space": "Centro Sociale Sala Conferenze",
            })

            # 1) Rimozione cartelle opzionali: non devono essere ricreate e sospendono solo i target mancanti
            shutil.rmtree(rep)
            shutil.rmtree(sec)
            val_opt = startup_safety.validate_configured_paths()
            assert val_opt["valid"] is False
            assert set(val_opt["suspendedSyncTargets"]) == {"spaceReports", "centroSocialeSecondary"}

            pub = calendar_tools.publish_exports(root)
            assert set(pub["suspendedPaths"]) == {"spaceReports", "centroSocialeSecondary"}
            assert not rep.exists()
            assert not sec.exists()
            assert (root / "Calendario_Eventi.xlsx").is_file()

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
                json.dumps({"min_required_version": "0.15.0-beta.7"}),
                encoding="utf-8",
            )
            calendar_tools.save_calendar_config({"rootDir": str(root), "autoExport": True})

            policy = startup_safety.evaluate_version_policy(root)
            assert policy["blocked"] is True
            assert policy["minRequiredVersion"] == "0.15.0-beta.7"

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

    _with_isolated_env(_run_old, app_version="0.15.0-beta.6")

    def _run_current(_cfg_dir: Path):
        with tempfile.TemporaryDirectory(prefix="safety_ver_ok_") as sp_dir:
            root = Path(sp_dir)
            calendar_tools.save_calendar_config({"rootDir": str(root), "autoExport": False})
            meta = json.loads((root / "_dati_calendario" / "meta.json").read_text(encoding="utf-8"))
            assert meta["min_required_version"] == "0.15.0-beta.7"

            # Se SharePoint o GitHub hanno una min_required_version più alta, non viene mai abbassata
            meta["min_required_version"] = "0.16.0"
            calendar_tools._atomic_write_json(root / "_dati_calendario" / "meta.json", meta)
            startup_safety.stamp_sharepoint_min_version(root)
            meta_after = json.loads((root / "_dati_calendario" / "meta.json").read_text(encoding="utf-8"))
            assert meta_after["min_required_version"] == "0.16.0"
            assert startup_safety.evaluate_version_policy(root)["blocked"] is True

            # Verifica anche blocco da policy remota GitHub
            meta_after["min_required_version"] = "0.15.0-beta.7"
            calendar_tools._atomic_write_json(root / "_dati_calendario" / "meta.json", meta_after)
            startup_safety.set_remote_version_policy({"minRequiredVersion": "0.15.0", "reason": "Release stabile obbligatoria"})
            rem_pol = startup_safety.evaluate_version_policy(root)
            assert rem_pol["blocked"] is True
            assert rem_pol["source"] == "github"

    _with_isolated_env(_run_current, app_version="0.15.0-beta.7")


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

            calendar_tools.save_calendar_config({"rootDir": str(root), "autoExport": False})

            cfg_saved = config_store.load_config()
            assert cfg_saved["migrated_to_version"] == "0.15.0-beta.7"

            ev_past = json.loads((e_dir / "evt_20240510_past0001.json").read_text(encoding="utf-8"))
            ev_past2 = json.loads((e_dir / "evt_20250915_past0002.json").read_text(encoding="utf-8"))
            ev_fut = json.loads((e_dir / "evt_20270320_fut00003.json").read_text(encoding="utf-8"))

            assert ev_past["space"] == "Centro Sociale Palestra"
            assert ev_past["backupSpace"] == "Centro Sociale Palestra"
            assert ev_past["created_by"]["full_name"] == "Autore non registrato"
            assert ev_past["updated_by"]["full_name"] == "Autore non registrato"

            assert ev_past2["space"] == "Centro Sociale Palestra"
            assert ev_fut["space"] == "Centro Sociale Sala Conferenze"
            assert ev_fut["backupSpace"] == "Fossa - Piazza V. Emanuele II"
            assert ev_fut["created_by"]["full_name"] == "Autore non registrato"

            # Verifica idempotenza stretta anche con force=True
            mtimes_before = {p.name: p.stat().st_mtime_ns for p in e_dir.glob("*.json")}
            time.sleep(0.02)
            res2 = startup_safety.migrate_events_if_needed(root, force=True)
            assert res2["ranNow"] is True
            assert res2["migratedCount"] == 0
            mtimes_after = {p.name: p.stat().st_mtime_ns for p in e_dir.glob("*.json")}
            assert mtimes_before == mtimes_after

    _with_isolated_env(_run)


def test_legacy_residues_detection_archive_and_ignore():
    def _run(_cfg_dir: Path):
        with (
            tempfile.TemporaryDirectory(prefix="safety_res_root_") as r_dir,
            tempfile.TemporaryDirectory(prefix="safety_res_rep_") as rep_dir,
            tempfile.TemporaryDirectory(prefix="safety_res_sec_") as sec_dir,
        ):
            root, rep, sec = Path(r_dir), Path(rep_dir), Path(sec_dir)
            calendar_tools.save_calendar_config({
                "rootDir": str(root),
                "spaceReportsDir": str(rep),
                "centroSocialeSecondaryDir": str(sec),
                "autoExport": True,
            })
            calendar_tools.save_event(root, {
                "title": "Incontro Centro Sociale",
                "startDate": "2026-12-22",
                "space": "Centro Sociale Sala Conferenze",
            })
            calendar_tools.publish_exports(root)

            # Inserisci residui obsoleti accanto ai file attivi
            legacy_backup = root / "_backup_eventi" / "snap_old"
            legacy_backup.mkdir(parents=True)
            (legacy_backup / "manifest.json").write_text("{}", encoding="utf-8")
            legacy_root_pdf = root / "Vecchio_Calendario_2024.pdf"
            legacy_root_pdf.write_bytes(b"%PDF-1.4")
            legacy_rep_xlsx = rep / "Centro_Sociale_Sala_Conferenze.xlsx"
            legacy_rep_xlsx.write_bytes(b"old-xlsx")
            legacy_sec_pdf = sec / "Sala_Provveditori.pdf"
            legacy_sec_pdf.write_bytes(b"%PDF-1.4")
            calendar_space_reports._set_readonly(legacy_sec_pdf)

            detected = startup_safety.detect_legacy_residues()
            rel_names = {item["relativePath"] for item in detected["pending"]}
            assert rel_names == {
                "_backup_eventi",
                "Vecchio_Calendario_2024.pdf",
                "Centro_Sociale_Sala_Conferenze.xlsx",
                "Sala_Provveditori.pdf",
            }
            # Mai eliminati dal rilevamento
            assert legacy_root_pdf.is_file()
            assert legacy_sec_pdf.is_file()

            # Test Ignora su un elemento
            ign_res = startup_safety.ignore_legacy_residues([str(legacy_root_pdf)])
            assert len(ign_res["safety"]["legacyResidues"]["pending"]) == 3

            # Test Sposta in _archivio_obsoleti sui rimanenti pending
            arch_res = startup_safety.archive_legacy_residues()
            assert arch_res["archivedCount"] == 3
            assert arch_res["locked"] == []
            assert not legacy_backup.exists()
            assert not legacy_rep_xlsx.exists()
            assert not legacy_sec_pdf.exists()
            assert (root / "_archivio_obsoleti" / "_backup_eventi" / "snap_old" / "manifest.json").is_file()
            assert (rep / "_archivio_obsoleti" / "Centro_Sociale_Sala_Conferenze.xlsx").is_file()
            assert (sec / "_archivio_obsoleti" / "Sala_Provveditori.pdf").is_file()
            # I file attivi non vengono mai toccati
            assert (root / "Calendario_Eventi.xlsx").is_file()
            assert (rep / "Centro_Sociale.xlsx").is_file()
            assert (sec / "Centro_Sociale.xlsx").is_file()

    _with_isolated_env(_run)


def main():
    test_version_comparison_parity()
    test_path_validation_suspends_sync_without_recreating_missing_dirs()
    test_obsolete_version_blocks_sharepoint_writes_and_sync()
    test_idempotent_json_migration_preserves_past_and_future_events()
    test_legacy_residues_detection_archive_and_ignore()
    print("OK — test_startup_safety.py: tutti i test superati.")


if __name__ == "__main__":
    main()
