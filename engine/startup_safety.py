"""Meccanismi di sicurezza post-aggiornamento e protezione multi-utente SharePoint.

Gestisce in modo centralizzato e idempotente:
1. Validazione fisica all'avvio di tutte le cartelle configurate (senza ricreare percorsi mancanti).
2. Controllo `min_required_version` su `version.json`, `_dati_calendario/meta.json` e policy remota GitHub.
3. Migrazione idempotente dei `.json` eventi esistenti e rilevamento/archiviazione guidata dei residui obsoleti.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import shutil
import sys
import unicodedata
import uuid
from pathlib import Path
from threading import Lock
from typing import Any

import config_store

DEFAULT_MIN_REQUIRED_VERSION = "0.15.0-beta.7"
SCHEMA_VERSION = 2
ARCHIVE_SUBDIR = "_archivio_obsoleti"
LEGACY_AUDIT_FALLBACK_NAME = "Autore non registrato"

_PRERELEASE_RANK = {"alpha": 1, "a": 1, "beta": 2, "b": 2, "rc": 3}
_SEMVER_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:-(alpha|beta|rc|a|b)\.?(\d+)?)?$", re.IGNORECASE)

_REMOTE_POLICY_LOCK = Lock()
_REMOTE_VERSION_POLICY: dict[str, Any] | None = None

_IGNORED_FILENAMES = {"thumbs.db", "desktop.ini", ".ds_store"}
_EXPORT_EXTENSIONS = {".xlsx", ".docx", ".pdf"}


def _norm_space_key(name: str) -> str:
    s = unicodedata.normalize("NFKD", str(name or ""))
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    base = re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()
    tokens = [t for t in base.split() if t not in ("dei", "delle", "degli", "della", "dello", "del", "di", "la", "il", "lo", "l")]
    return " ".join(tokens) if tokens else base


_LEGACY_SPACE_REPORT_DIR_KEYS = {
    _norm_space_key("Centro Sociale"),
    _norm_space_key("Sala Provveditori"),
    _norm_space_key("Report_Sale"),
    _norm_space_key("Report Sale"),
}

EVENT_LEGACY_SPACE_MAP: dict[str, str] = {
    _norm_space_key("Pelestra Comunelae"): "Centro Sociale Palestra",
    _norm_space_key("Pelestra Comunale"): "Centro Sociale Palestra",
    _norm_space_key("Palestra Comunelae"): "Centro Sociale Palestra",
    _norm_space_key("Palestra Comunlae"): "Centro Sociale Palestra",
    _norm_space_key("Pelestra Comunae"): "Centro Sociale Palestra",
    _norm_space_key("Palestra comunale"): "Centro Sociale Palestra",
    _norm_space_key("Fossa Piazza Vittorio Emanuele II"): "Fossa - Piazza V. Emanuele II",
    _norm_space_key("Fossa Piazza V. Emanuele II"): "Fossa - Piazza V. Emanuele II",
    _norm_space_key("Piazza V. Emanuele II"): "Fossa - Piazza V. Emanuele II",
    _norm_space_key("Piazza Vittorio Emanuele II"): "Fossa - Piazza V. Emanuele II",
    _norm_space_key("Centro Sociale Sala Conferenze"): "Centro Sociale Sala Conferenze",
}


class VersionBlockedError(PermissionError):
    """Eccezione sollevata quando la versione locale dell'app è inferiore a `min_required_version`."""

    def __init__(self, policy: dict[str, Any], message: str | None = None):
        self.policy = dict(policy)
        min_ver = str(policy.get("minRequiredVersion") or "")
        cur_ver = str(policy.get("currentVersion") or "")
        default_msg = (
            f"Versione dell'app obsoleta (v{cur_ver}): è richiesta almeno la versione v{min_ver} "
            "per modificare o sincronizzare i file condivisi su SharePoint."
        )
        super().__init__(message or default_msg)


def parse_version(raw: str | None) -> tuple[int, int, int, int, int] | None:
    """Analizza una stringa semver (`X.Y.Z[-alpha|beta|rc[.N]]`) in tupla ordinabile."""
    cleaned = str(raw or "").strip()
    if not cleaned:
        return None
    match = _SEMVER_RE.fullmatch(cleaned)
    if not match:
        return None
    major, minor, patch = int(match.group(1)), int(match.group(2)), int(match.group(3))
    pre_raw = match.group(4).lower() if match.group(4) else None
    pre_num = int(match.group(5)) if match.group(5) is not None else 0
    if pre_raw is None:
        return (major, minor, patch, 999999, 0)
    return (major, minor, patch, _PRERELEASE_RANK.get(pre_raw, 0), pre_num)


def compare_versions(a_raw: str | None, b_raw: str | None) -> int:
    """Confronta due versioni semver con parità rispetto a `desktop/updater.cjs`."""
    a = parse_version(a_raw)
    b = parse_version(b_raw)
    if a is None or b is None:
        return 0
    if a == b:
        return 0
    return 1 if a > b else -1


def get_app_version() -> str:
    """Restituisce la versione corrente dell'applicazione in esecuzione."""
    env_ver = (os.getenv("ASSISTENTE_PA_APP_VERSION") or os.getenv("PDF_SUITE_APP_VERSION") or "").strip()
    if env_ver:
        return env_ver.lstrip("vV")
    pkg_file = Path(__file__).resolve().parents[1] / "desktop" / "package.json"
    if pkg_file.is_file():
        try:
            ver = str(json.loads(pkg_file.read_text(encoding="utf-8")).get("version") or "").strip()
            if ver:
                return ver.lstrip("vV")
        except Exception:
            pass
    return "0.0.0"


def _candidate_version_json_paths() -> list[Path]:
    paths: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        paths.append(Path(meipass) / "version.json")
    paths.append(Path(__file__).resolve().parents[1] / "version.json")
    return paths


def load_local_version_policy() -> dict[str, Any]:
    """Legge il file `version.json` locale (con fallback sicuro a `DEFAULT_MIN_REQUIRED_VERSION`)."""
    fallback = {
        "schema_version": SCHEMA_VERSION,
        "min_required_version": DEFAULT_MIN_REQUIRED_VERSION,
        "reason": "Aggiornamento obbligatorio per compatibilità schema eventi e sicurezza SharePoint.",
        "updated_at": "",
    }
    for candidate in _candidate_version_json_paths():
        if not candidate.is_file():
            continue
        try:
            data = json.loads(candidate.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                continue
            min_ver = str(data.get("min_required_version") or data.get("minRequiredVersion") or "").strip()
            if parse_version(min_ver) is None:
                min_ver = DEFAULT_MIN_REQUIRED_VERSION
            return {
                "schema_version": int(data.get("schema_version") or SCHEMA_VERSION),
                "min_required_version": min_ver.lstrip("vV"),
                "reason": str(data.get("reason") or fallback["reason"]).strip(),
                "updated_at": str(data.get("updated_at") or "").strip(),
            }
        except Exception:
            continue
    return fallback


def set_remote_version_policy(policy: dict[str, Any] | None) -> dict[str, Any] | None:
    """Salva in memoria la policy ricevuta dall'auto-updater GitHub."""
    global _REMOTE_VERSION_POLICY
    with _REMOTE_POLICY_LOCK:
        if not isinstance(policy, dict):
            _REMOTE_VERSION_POLICY = None
            return None
        min_ver = str(policy.get("minRequiredVersion") or policy.get("min_required_version") or "").strip().lstrip("vV")
        if parse_version(min_ver) is None:
            _REMOTE_VERSION_POLICY = None
            return None
        _REMOTE_VERSION_POLICY = {
            "min_required_version": min_ver,
            "reason": str(policy.get("reason") or "").strip(),
            "source": str(policy.get("source") or "github").strip() or "github",
        }
        return dict(_REMOTE_VERSION_POLICY)


def get_remote_version_policy() -> dict[str, Any] | None:
    with _REMOTE_POLICY_LOCK:
        return dict(_REMOTE_VERSION_POLICY) if _REMOTE_VERSION_POLICY else None


def clear_remote_version_policy() -> None:
    global _REMOTE_VERSION_POLICY
    with _REMOTE_POLICY_LOCK:
        _REMOTE_VERSION_POLICY = None


def read_sharepoint_min_version(root: Path | None) -> tuple[str, str]:
    """Legge `min_required_version` e motivo da `_dati_calendario/meta.json` se presente."""
    if not root:
        return ("", "")
    import calendar_tools
    meta_path = calendar_tools._data_dir(root) / calendar_tools.META_FILE
    if not meta_path.is_file():
        return ("", "")
    try:
        loaded = json.loads(meta_path.read_text(encoding="utf-8"))
        if not isinstance(loaded, dict):
            return ("", "")
        raw_ver = str(loaded.get("min_required_version") or loaded.get("minRequiredVersion") or "").strip().lstrip("vV")
        if parse_version(raw_ver) is None:
            return ("", "")
        reason = str(loaded.get("min_required_reason") or loaded.get("minRequiredReason") or "").strip()
        return (raw_ver, reason)
    except Exception:
        return ("", "")


def evaluate_version_policy(
    root: Path | None = None,
    *,
    app_version: str | None = None,
    remote_policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Confronta la versione corrente con il massimo tra `version.json`, SharePoint `meta.json` e GitHub."""
    current = (app_version or get_app_version()).strip().lstrip("vV")
    local_pol = load_local_version_policy()
    local_min = str(local_pol.get("min_required_version") or DEFAULT_MIN_REQUIRED_VERSION)
    local_reason = str(local_pol.get("reason") or "")

    sp_min, sp_reason = read_sharepoint_min_version(root)
    rem_pol = remote_policy if isinstance(remote_policy, dict) else get_remote_version_policy()
    rem_min = ""
    rem_reason = ""
    if isinstance(rem_pol, dict):
        cand = str(rem_pol.get("min_required_version") or rem_pol.get("minRequiredVersion") or "").strip().lstrip("vV")
        if parse_version(cand) is not None:
            rem_min = cand
            rem_reason = str(rem_pol.get("reason") or "").strip()

    candidates: list[tuple[str, str, str]] = [("local", local_min, local_reason)]
    if sp_min:
        candidates.append(("sharepoint", sp_min, sp_reason))
    if rem_min:
        candidates.append(("github", rem_min, rem_reason))

    effective_source = "local"
    effective_min = local_min
    effective_reason = local_reason
    for src, ver, rsn in candidates[1:]:
        cmp = compare_versions(ver, effective_min)
        if cmp > 0:
            effective_min = ver
            effective_source = src
            effective_reason = rsn or effective_reason
        elif cmp == 0 and rsn and not effective_reason:
            effective_reason = rsn

    blocked = bool(
        parse_version(current) is not None
        and parse_version(effective_min) is not None
        and compare_versions(current, effective_min) < 0
    )
    return {
        "currentVersion": current,
        "minRequiredVersion": effective_min,
        "blocked": blocked,
        "source": effective_source,
        "reason": effective_reason,
        "schemaVersion": int(local_pol.get("schema_version") or SCHEMA_VERSION),
        "sources": {
            "local": local_min,
            "sharepoint": sp_min,
            "remote": rem_min,
        },
    }


def assert_version_compatible(root: Path | None = None, *, app_version: str | None = None) -> dict[str, Any]:
    """Solleva `VersionBlockedError` se la versione corrente è inferiore a `min_required_version`."""
    policy = evaluate_version_policy(root, app_version=app_version)
    if policy["blocked"]:
        raise VersionBlockedError(policy)
    return policy


def stamp_sharepoint_min_version(root: Path) -> bool:
    """Aggiorna `_dati_calendario/meta.json` con la `min_required_version` più alta (mai al ribasso)."""
    import calendar_tools
    if not root.is_dir() or not calendar_tools.check_folder_writable(root):
        return False
    policy = evaluate_version_policy(root)
    if policy["blocked"]:
        return False
    d_dir = calendar_tools._data_dir(root)
    if not d_dir.is_dir():
        return False
    meta_path = d_dir / calendar_tools.META_FILE
    existing: dict[str, Any] = {}
    if meta_path.is_file():
        try:
            loaded = json.loads(meta_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                existing = loaded
        except Exception:
            existing = {}

    local_pol = load_local_version_policy()
    local_min = str(local_pol.get("min_required_version") or DEFAULT_MIN_REQUIRED_VERSION)
    existing_min = str(existing.get("min_required_version") or existing.get("minRequiredVersion") or "").strip().lstrip("vV")
    target_min = existing_min if (parse_version(existing_min) and compare_versions(existing_min, local_min) > 0) else local_min

    try:
        existing_schema = int(existing.get("schema_version") or 0)
    except Exception:
        existing_schema = 0
    target_schema = max(existing_schema, int(local_pol.get("schema_version") or SCHEMA_VERSION))
    target_reason = str(existing.get("min_required_reason") or "").strip() or str(local_pol.get("reason") or "").strip()

    if (
        existing.get("min_required_version") == target_min
        and existing.get("schema_version") == target_schema
        and existing.get("min_required_reason") == target_reason
    ):
        return False

    cfg = calendar_tools.get_calendar_config()
    updated = {
        "entityName": existing.get("entityName") or cfg.get("entityName", "Città di Salò"),
        "title": existing.get("title") or cfg.get("docTitle", "CALENDARIO EVENTI"),
        "subtitle": existing.get("subtitle", cfg.get("docSubtitle", "")),
        "banner": existing.get("banner", cfg.get("docBanner", "BOZZA INTERNA UFFICIO – non divulgare")),
        "lastUpdated": existing.get("lastUpdated", ""),
        "lastExported": existing.get("lastExported", ""),
        **existing,
        "schema_version": target_schema,
        "min_required_version": target_min,
        "min_required_reason": target_reason,
    }
    calendar_tools._atomic_write_json(meta_path, updated)
    return True


def validate_configured_paths(cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Verifica l'esistenza fisica su disco di tutte le cartelle configurate senza mai crearle."""
    import calendar_tools
    c = cfg or calendar_tools.get_calendar_config()
    checked: list[dict[str, Any]] = []
    missing: list[dict[str, Any]] = []
    suspended: list[str] = []

    def _add_suspended(target: str) -> None:
        if target not in suspended:
            suspended.append(target)

    root_str = str(c.get("rootDir") or "").strip()
    if root_str:
        root_path = Path(root_str)
        root_ok = root_path.is_dir()
        root_entry = {
            "key": "rootDir",
            "configKey": "rootDir",
            "syncTarget": "root",
            "label": "Cartella principale SharePoint (esportazioni calendario)",
            "path": root_str,
            "exists": root_ok,
            "optional": False,
        }
        checked.append(root_entry)
        if not root_ok:
            missing.append({**root_entry, "reason": "La cartella principale del calendario non esiste o non è più raggiungibile su disco."})
            _add_suspended("root")
            _add_suspended("database")
        else:
            data_dir = calendar_tools._data_dir(root_path)
            events_dir = calendar_tools._events_dir(root_path)
            db_ok = data_dir.is_dir() and events_dir.is_dir()
            db_entry = {
                "key": "databaseDir",
                "configKey": "rootDir",
                "syncTarget": "database",
                "label": "Cartella database eventi (.json)",
                "path": str(events_dir),
                "exists": db_ok,
                "optional": False,
            }
            checked.append(db_entry)
            if not db_ok:
                missing.append({
                    **db_entry,
                    "path": str(root_path),
                    "missingSubdir": str(events_dir),
                    "reason": "La sottocartella tecnica `_dati_calendario/eventi` risulta spostata o rimossa.",
                })
                _add_suspended("database")
                _add_suspended("root")

    rep_str = str(c.get("spaceReportsDir") or "").strip()
    if rep_str:
        rep_ok = Path(rep_str).is_dir()
        rep_entry = {
            "key": "spaceReportsDir",
            "configKey": "spaceReportsDir",
            "syncTarget": "spaceReports",
            "label": "Cartella report sale (Centro Sociale e Sala Provveditori)",
            "path": rep_str,
            "exists": rep_ok,
            "optional": True,
        }
        checked.append(rep_entry)
        if not rep_ok:
            missing.append({**rep_entry, "reason": "La cartella dei report per sale non esiste più sul percorso configurato."})
            _add_suspended("spaceReports")

    sec_str = str(c.get("centroSocialeSecondaryDir") or "").strip()
    if sec_str:
        sec_ok = Path(sec_str).is_dir()
        sec_entry = {
            "key": "centroSocialeSecondaryDir",
            "configKey": "centroSocialeSecondaryDir",
            "syncTarget": "centroSocialeSecondary",
            "label": "Cartella secondaria Centro Sociale",
            "path": sec_str,
            "exists": sec_ok,
            "optional": True,
        }
        checked.append(sec_entry)
        if not sec_ok:
            missing.append({**sec_entry, "reason": "La cartella secondaria dedicata al Centro Sociale non esiste più sul percorso configurato."})
            _add_suspended("centroSocialeSecondary")

    return {
        "valid": len(missing) == 0,
        "checked": checked,
        "missing": missing,
        "suspendedSyncTargets": suspended,
    }


def normalize_legacy_event_space(raw_space: str, spaces: list[dict[str, Any]] | None = None) -> str:
    """Normalizza i vecchi nomi/refusi di sala negli eventi JSON verso i nomi ufficiali."""
    import calendar_tools
    clean = re.sub(r"\s+", " ", str(raw_space or "")).strip()
    if not clean:
        return ""
    key = calendar_tools._normalize_space_key(clean)
    if key in EVENT_LEGACY_SPACE_MAP:
        return EVENT_LEGACY_SPACE_MAP[key]
    for sp in (spaces or calendar_tools.DEFAULT_SPACES):
        if calendar_tools._normalize_space_key(sp.get("name", "")) == key:
            return str(sp["name"])
    for sp in calendar_tools.DEFAULT_SPACES:
        if calendar_tools._normalize_space_key(sp.get("name", "")) == key:
            return str(sp["name"])
    return clean


def _has_valid_audit_entry(raw_val: Any) -> bool:
    if not isinstance(raw_val, dict):
        return False
    return bool(str(raw_val.get("full_name") or raw_val.get("fullName") or "").strip() or str(raw_val.get("email") or "").strip())


def _safe_audit_fallback(raw: dict[str, Any]) -> dict[str, str]:
    ts = str(raw.get("updatedAt") or "").strip()[:40]
    return {
        "full_name": LEGACY_AUDIT_FALLBACK_NAME,
        "email": "",
        "at": ts,
    }


def migrate_events_if_needed(
    root: Path,
    *,
    app_version: str | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Esegue la migrazione idempotente dei file `.json` eventi al primo avvio post-aggiornamento."""
    import calendar_tools
    current_ver = (app_version or get_app_version()).strip().lstrip("vV")
    cfg = config_store.load_config()
    norm_root = calendar_tools._norm_dir_str(str(root))
    migrated_roots = dict(cfg.get("migrated_roots") or {})
    root_migrated_ver = str(migrated_roots.get(norm_root) or "").strip()
    global_migrated_ver = str(cfg.get("migrated_to_version") or "").strip()

    already_migrated = bool(
        not force
        and root_migrated_ver
        and compare_versions(root_migrated_ver, current_ver) >= 0
        and global_migrated_ver
        and compare_versions(global_migrated_ver, current_ver) >= 0
    )
    if already_migrated:
        return {
            "ranNow": False,
            "migratedToVersion": current_ver,
            "scannedCount": 0,
            "migratedCount": 0,
            "spacesNormalized": 0,
            "auditFallbacksAdded": 0,
            "errors": [],
        }

    assert_version_compatible(root, app_version=current_ver)
    events_dir = calendar_tools._events_dir(root)
    if not root.is_dir() or not events_dir.is_dir() or not calendar_tools.check_folder_writable(root):
        return {
            "ranNow": False,
            "migratedToVersion": global_migrated_ver,
            "scannedCount": 0,
            "migratedCount": 0,
            "spacesNormalized": 0,
            "auditFallbacksAdded": 0,
            "errors": [],
        }

    spaces = calendar_tools.load_spaces(root)
    space_color_by_name = {
        str(sp["name"]): str(sp.get("color") or "#e2e8f0")
        for sp in spaces
        if sp.get("name")
    }

    scanned = 0
    migrated_count = 0
    spaces_normalized = 0
    audit_added = 0
    errors: list[dict[str, str]] = []

    for json_path in sorted(events_dir.glob("*.json")):
        if json_path.name.startswith("."):
            continue
        scanned += 1
        try:
            raw = json.loads(json_path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise ValueError("Il file JSON non contiene un oggetto evento valido.")
        except Exception as exc:
            errors.append({"file": json_path.name, "error": str(exc)})
            continue

        updated = dict(raw)
        file_changed = False

        raw_space = str(updated.get("space") or "").strip()
        norm_space = normalize_legacy_event_space(raw_space, spaces)
        if norm_space != raw_space:
            updated["space"] = norm_space
            spaces_normalized += 1
            file_changed = True
        if norm_space in space_color_by_name and updated.get("spaceColor") != space_color_by_name[norm_space]:
            updated["spaceColor"] = space_color_by_name[norm_space]
            file_changed = True

        raw_backup = str(updated.get("backupSpace") or "").strip()
        if raw_backup:
            norm_backup = normalize_legacy_event_space(raw_backup, spaces)
            if norm_backup != raw_backup:
                updated["backupSpace"] = norm_backup
                spaces_normalized += 1
                file_changed = True

        created_norm = calendar_tools._normalize_audit_entry(
            updated.get("created_by") if updated.get("created_by") is not None else updated.get("createdBy")
        )
        if created_norm is None or not _has_valid_audit_entry(created_norm):
            created_norm = _safe_audit_fallback(updated)
            updated["created_by"] = created_norm
            audit_added += 1
            file_changed = True
        elif updated.get("created_by") != created_norm:
            updated["created_by"] = created_norm
            file_changed = True

        updated_norm = calendar_tools._normalize_audit_entry(
            updated.get("updated_by") if updated.get("updated_by") is not None else updated.get("updatedBy")
        )
        if updated_norm is None or not _has_valid_audit_entry(updated_norm):
            updated["updated_by"] = dict(created_norm)
            audit_added += 1
            file_changed = True
        elif updated.get("updated_by") != updated_norm:
            updated["updated_by"] = updated_norm
            file_changed = True

        if file_changed:
            calendar_tools._atomic_write_json(json_path, updated)
            migrated_count += 1

    stamp_sharepoint_min_version(root)
    migrated_roots[norm_root] = current_ver
    config_store.save_config({
        "migrated_to_version": current_ver,
        "migrated_roots": migrated_roots,
    })

    return {
        "ranNow": True,
        "migratedToVersion": current_ver,
        "scannedCount": scanned,
        "migratedCount": migrated_count,
        "spacesNormalized": spaces_normalized,
        "auditFallbacksAdded": audit_added,
        "errors": errors,
    }


def _is_ignored_system_name(name: str) -> bool:
    low = name.lower()
    return (
        name.startswith(".")
        or name.startswith("~$")
        or low.endswith(".tmp")
        or low in _IGNORED_FILENAMES
    )


def _is_year_folder_name(name: str) -> bool:
    return bool(re.fullmatch(r"(19|20|21)\d{2}", name))


def _make_residue_item(base_dir: Path, target: Path, location: str, kind: str, reason: str) -> dict[str, Any]:
    import calendar_tools
    rel = str(target.relative_to(base_dir).as_posix())
    item_type = "directory" if target.is_dir() else "file"
    size = 0
    if target.is_file():
        try:
            size = target.stat().st_size
        except OSError:
            size = 0
    return {
        "path": str(target),
        "normPath": calendar_tools._norm_dir_str(str(target)),
        "baseDir": str(base_dir),
        "relativePath": rel,
        "name": target.name,
        "location": location,
        "itemType": item_type,
        "kind": kind,
        "reason": reason,
        "size": size,
    }


def detect_legacy_residues(cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Rileva file o cartelle legacy nelle directory SharePoint senza eliminare mai nulla."""
    import calendar_space_reports
    import calendar_tools
    c = cfg or calendar_tools.get_calendar_config()
    local_cfg = config_store.load_config()
    ignored_set = {calendar_tools._norm_dir_str(p) for p in (local_cfg.get("ignored_legacy_residues") or []) if p}

    items: list[dict[str, Any]] = []
    seen_norm: set[str] = set()

    def _add(item: dict[str, Any]) -> None:
        if item["normPath"] not in seen_norm:
            seen_norm.add(item["normPath"])
            items.append(item)

    root_str = str(c.get("rootDir") or "").strip()
    root_norm = calendar_tools._norm_dir_str(root_str)
    prefix = str(c.get("filePrefix") or "Calendario_Eventi")

    if root_str and Path(root_str).is_dir():
        root = Path(root_str)
        expected_root_files = {p.name.lower() for p in calendar_tools._export_file_paths(root, prefix).values()}
        for entry in sorted(root.iterdir(), key=lambda p: p.name.lower()):
            if _is_ignored_system_name(entry.name) or entry.name in (calendar_tools.DATA_SUBDIR, ARCHIVE_SUBDIR):
                continue
            if entry.is_dir():
                if entry.name == calendar_tools.TRASH_SUBDIR:
                    _add(_make_residue_item(
                        root,
                        entry,
                        "Cartella principale",
                        "legacy_backup_dir",
                        "Vecchia posizione del cestino backup eventi (ora in `_dati_calendario/_backup_eventi`).",
                    ))
                    continue
                if _is_year_folder_name(entry.name):
                    year = int(entry.name)
                    expected_year_files = {p.name.lower() for p in calendar_tools._year_export_file_paths(root, prefix, year).values()}
                    for y_entry in sorted(entry.iterdir(), key=lambda p: p.name.lower()):
                        if _is_ignored_system_name(y_entry.name) or y_entry.name == ARCHIVE_SUBDIR:
                            continue
                        if y_entry.is_file() and y_entry.suffix.lower() in _EXPORT_EXTENSIONS:
                            if y_entry.name.lower() not in expected_year_files:
                                _add(_make_residue_item(
                                    root,
                                    y_entry,
                                    f"Archivio annuale {year}",
                                    "legacy_year_export",
                                    f"File di esportazione obsoleto nella cartella annuale `{year}`.",
                                ))
                    continue
                norm_dir_key = calendar_tools._normalize_space_key(entry.name)
                if norm_dir_key in calendar_tools.OBSOLETE_SPACE_KEYS or norm_dir_key in _LEGACY_SPACE_REPORT_DIR_KEYS:
                    _add(_make_residue_item(
                        root,
                        entry,
                        "Cartella principale",
                        "legacy_room_dir",
                        "Cartella legacy di sala o vecchi report non più prevista nella struttura corrente.",
                    ))
                continue
            if entry.is_file() and entry.suffix.lower() in _EXPORT_EXTENSIONS:
                if entry.name.lower() not in expected_root_files:
                    _add(_make_residue_item(
                        root,
                        entry,
                        "Cartella principale",
                        "legacy_root_export",
                        "File di esportazione obsoleto o con vecchio prefisso non più gestito dalla struttura attuale.",
                    ))

    rep_str = str(c.get("spaceReportsDir") or "").strip()
    rep_norm = calendar_tools._norm_dir_str(rep_str)
    if rep_str and rep_norm != root_norm and Path(rep_str).is_dir():
        rep = Path(rep_str)
        expected_rep_files = {
            f"{grp['prefix']}.{fmt}".lower()
            for grp in calendar_space_reports.SPACE_REPORT_GROUPS
            for fmt in calendar_space_reports.FORMATS
        }
        for entry in sorted(rep.iterdir(), key=lambda p: p.name.lower()):
            if _is_ignored_system_name(entry.name) or entry.name == ARCHIVE_SUBDIR:
                continue
            if entry.is_dir():
                if _is_year_folder_name(entry.name):
                    year = int(entry.name)
                    expected_year_rep = {
                        f"{grp['prefix']}_{year}.{fmt}".lower()
                        for grp in calendar_space_reports.SPACE_REPORT_GROUPS
                        for fmt in calendar_space_reports.FORMATS
                    }
                    for y_entry in sorted(entry.iterdir(), key=lambda p: p.name.lower()):
                        if _is_ignored_system_name(y_entry.name) or y_entry.name == ARCHIVE_SUBDIR:
                            continue
                        if y_entry.is_file() and y_entry.suffix.lower() in _EXPORT_EXTENSIONS:
                            if y_entry.name.lower() not in expected_year_rep:
                                _add(_make_residue_item(
                                    rep,
                                    y_entry,
                                    f"Report sale ({year})",
                                    "legacy_space_report_year",
                                    f"Report sala obsoleto nella sottocartella `{year}`.",
                                ))
                else:
                    _add(_make_residue_item(
                        rep,
                        entry,
                        "Report sale",
                        "legacy_space_report_dir",
                        "Sottocartella legacy nella directory report sale.",
                    ))
                continue
            if entry.is_file() and entry.suffix.lower() in _EXPORT_EXTENSIONS:
                if entry.name.lower() not in expected_rep_files:
                    _add(_make_residue_item(
                        rep,
                        entry,
                        "Report sale",
                        "legacy_space_report",
                        "Vecchio file report sala non più previsto dalla struttura corrente (ora unificato per gruppo).",
                    ))

    sec_str = str(c.get("centroSocialeSecondaryDir") or "").strip()
    sec_norm = calendar_tools._norm_dir_str(sec_str)
    if sec_str and sec_norm not in (root_norm, rep_norm) and Path(sec_str).is_dir():
        sec = Path(sec_str)
        expected_sec_files = {f"centro_sociale.{fmt}" for fmt in calendar_space_reports.FORMATS}
        for entry in sorted(sec.iterdir(), key=lambda p: p.name.lower()):
            if _is_ignored_system_name(entry.name) or entry.name == ARCHIVE_SUBDIR:
                continue
            if entry.is_dir():
                if _is_year_folder_name(entry.name):
                    year = int(entry.name)
                    expected_year_sec = {f"centro_sociale_{year}.{fmt}" for fmt in calendar_space_reports.FORMATS}
                    for y_entry in sorted(entry.iterdir(), key=lambda p: p.name.lower()):
                        if _is_ignored_system_name(y_entry.name) or y_entry.name == ARCHIVE_SUBDIR:
                            continue
                        if y_entry.is_file() and y_entry.suffix.lower() in _EXPORT_EXTENSIONS:
                            if y_entry.name.lower() not in expected_year_sec:
                                _add(_make_residue_item(
                                    sec,
                                    y_entry,
                                    f"Centro Sociale secondaria ({year})",
                                    "legacy_secondary_year",
                                    f"File obsoleto o non pertinente nella cartella secondaria Centro Sociale (`{year}`).",
                                ))
                else:
                    _add(_make_residue_item(
                        sec,
                        entry,
                        "Centro Sociale secondaria",
                        "legacy_secondary_dir",
                        "Sottocartella non prevista nella directory secondaria Centro Sociale.",
                    ))
                continue
            if entry.is_file() and entry.suffix.lower() in _EXPORT_EXTENSIONS:
                if entry.name.lower() not in expected_sec_files:
                    _add(_make_residue_item(
                        sec,
                        entry,
                        "Centro Sociale secondaria",
                        "legacy_secondary_file",
                        "File obsoleto o di altra sala presente nella cartella dedicata esclusivamente al Centro Sociale.",
                    ))

    pending = [item for item in items if item["normPath"] not in ignored_set]
    return {
        "archiveFolderName": ARCHIVE_SUBDIR,
        "items": items,
        "pending": pending,
        "count": len(items),
        "pendingCount": len(pending),
    }


def _unique_archive_destination(dest_path: Path) -> Path:
    if not dest_path.exists():
        return dest_path
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    if dest_path.is_dir():
        cand = dest_path.with_name(f"{dest_path.name}_{stamp}")
    else:
        cand = dest_path.with_name(f"{dest_path.stem}_{stamp}{dest_path.suffix}")
    if not cand.exists():
        return cand
    return dest_path.with_name(f"{dest_path.stem}_{stamp}_{uuid.uuid4().hex[:4]}{dest_path.suffix}")


def _clear_readonly_tree(target: Path) -> None:
    import calendar_space_reports
    if target.is_file():
        calendar_space_reports._clear_readonly(target)
        return
    if target.is_dir():
        for child in target.rglob("*"):
            if child.is_file():
                try:
                    calendar_space_reports._clear_readonly(child)
                except OSError:
                    pass


def archive_legacy_residues(
    target_paths: list[str] | None = None,
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Sposta in `<baseDir>/_archivio_obsoleti/` i residui obsoleti rilevati senza mai eliminarli."""
    import calendar_tools
    detected = detect_legacy_residues(cfg)
    allowed_by_norm = {item["normPath"]: item for item in detected["items"]}
    if target_paths is None:
        selected = list(detected["pending"])
    else:
        selected = []
        seen: set[str] = set()
        for raw_p in target_paths:
            norm_p = calendar_tools._norm_dir_str(raw_p)
            if norm_p in allowed_by_norm and norm_p not in seen:
                seen.add(norm_p)
                selected.append(allowed_by_norm[norm_p])

    archived: list[dict[str, str]] = []
    locked: list[dict[str, str]] = []

    for item in selected:
        src = Path(item["path"])
        base = Path(item["baseDir"])
        if not src.exists():
            continue
        dest = _unique_archive_destination(base / ARCHIVE_SUBDIR / item["relativePath"])
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            _clear_readonly_tree(src)
            shutil.move(str(src), str(dest))
            archived.append({"source": str(src), "destination": str(dest), "relativePath": item["relativePath"]})
        except PermissionError:
            locked.append({"path": str(src), "name": item["name"], "reason": "File aperto in un altro programma."})
        except OSError as exc:
            locked.append({"path": str(src), "name": item["name"], "reason": str(exc)})

        parent_dir = src.parent
        if parent_dir != base and parent_dir.is_dir() and _is_year_folder_name(parent_dir.name):
            try:
                if not any(parent_dir.iterdir()):
                    parent_dir.rmdir()
            except OSError:
                pass

    return {
        "archived": archived,
        "archivedCount": len(archived),
        "locked": locked,
        "safety": run_startup_safety_checks(cfg, run_migration=False),
    }


def ignore_legacy_residues(target_paths: list[str] | None = None, cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Salva nelle impostazioni locali i residui obsoleti che l'utente ha scelto di ignorare."""
    import calendar_tools
    detected = detect_legacy_residues(cfg)
    if target_paths is None:
        to_ignore = [item["normPath"] for item in detected["pending"]]
    else:
        to_ignore = [calendar_tools._norm_dir_str(p) for p in target_paths if str(p or "").strip()]
    local_cfg = config_store.load_config()
    merged = list(local_cfg.get("ignored_legacy_residues") or [])
    seen = {calendar_tools._norm_dir_str(x) for x in merged}
    for norm_p in to_ignore:
        if norm_p and norm_p not in seen:
            seen.add(norm_p)
            merged.append(norm_p)
    config_store.save_config({"ignored_legacy_residues": merged})
    return {
        "ignored": to_ignore,
        "safety": run_startup_safety_checks(cfg, run_migration=False),
    }


def run_startup_safety_checks(
    cfg: dict[str, Any] | None = None,
    *,
    run_migration: bool = True,
) -> dict[str, Any]:
    """Esegue in sequenza validazione percorsi, controllo versione, migrazione sicura e scansione residui."""
    import calendar_tools
    c = cfg or calendar_tools.get_calendar_config()
    paths = validate_configured_paths(c)
    root_str = str(c.get("rootDir") or "").strip()
    root = Path(root_str) if root_str and "root" not in paths["suspendedSyncTargets"] else None

    version_policy = evaluate_version_policy(root)
    migration: dict[str, Any] = {
        "ranNow": False,
        "migratedToVersion": str(config_store.load_config().get("migrated_to_version") or ""),
        "scannedCount": 0,
        "migratedCount": 0,
        "spacesNormalized": 0,
        "auditFallbacksAdded": 0,
        "errors": [],
    }

    if (
        run_migration
        and not version_policy["blocked"]
        and root is not None
        and "database" not in paths["suspendedSyncTargets"]
        and calendar_tools.check_folder_writable(root)
    ):
        try:
            migration = migrate_events_if_needed(root)
        except VersionBlockedError:
            version_policy = evaluate_version_policy(root)
    elif (
        not version_policy["blocked"]
        and root is not None
        and "database" not in paths["suspendedSyncTargets"]
        and calendar_tools.check_folder_writable(root)
    ):
        try:
            stamp_sharepoint_min_version(root)
        except Exception:
            pass

    residues = detect_legacy_residues(c)
    return {
        "paths": paths,
        "versionPolicy": version_policy,
        "migration": migration,
        "legacyResidues": residues,
    }
