"""Motore Calendario condiviso per Assistente PA.

Gestione sicura su cartella SharePoint/OneDrive sincronizzata:
- L'utente sceglie una sola cartella (dove risiedono i 5 file sempre aggiornati:
  Excel, DOCX, PDF uso interno, PDF pubblico e PDF ANC).
- All'interno viene creata automaticamente la sottocartella tecnica
  `_dati_calendario/` con 1 file JSON per singolo evento (anti-conflitto OneDrive),
  il catalogo spazi/colori (`spazi.json`) e i metadati (`meta.json`).
- Nessun dato del calendario viene mai salvato nella repository Git.
"""
from __future__ import annotations

import base64
import calendar as pycal
import datetime as dt
import difflib
import hashlib
import html
import io
import json
import os
import re
import shutil
import sys
import threading
import unicodedata
import uuid
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape as xml_escape

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
import pymupdf as fitz

import config_store
import startup_safety

DATA_SUBDIR = "_dati_calendario"
EVENTS_SUBDIR = "eventi"
SPACES_FILE = "spazi.json"
META_FILE = "meta.json"
TRASH_SUBDIR = "_backup_eventi"
TRASH_RETENTION_DAYS = 30
ROLLING_EXPORT_MONTHS = 6

ENGINE_DIR = Path(__file__).resolve().parent
DEFAULT_LOGO_PATH = ENGINE_DIR / "assets" / "comune_salo_logo.png"

MONTHS_IT = [
    "",
    "GENNAIO",
    "FEBBRAIO",
    "MARZO",
    "APRILE",
    "MAGGIO",
    "GIUGNO",
    "LUGLIO",
    "AGOSTO",
    "SETTEMBRE",
    "OTTOBRE",
    "NOVEMBRE",
    "DICEMBRE",
]
MONTHS_IT_LOWER = [m.lower() for m in MONTHS_IT]
MONTHS_SHORT_IT = ["", "GEN", "FEB", "MAR", "APR", "MAG", "GIU", "LUG", "AGO", "SET", "OTT", "NOV", "DIC"]
MONTH_NAME_TO_NUM = {m.lower(): i for i, m in enumerate(MONTHS_IT) if i > 0}
WEEKDAYS_SHORT_IT = ["LUN", "MAR", "MER", "GIO", "VEN", "SAB", "DOM"]
WEEKDAYS_FULL_IT = ["Lunedì", "Martedì", "Mercoledì", "Giovedì", "Venerdì", "Sabato", "Domenica"]

VALID_CATEGORIES = (
    "evento",
    "incontro",
    "corso",
    "mostra",
    "assemblea",
    "matrimonio",
    "condominiale",
    "chiusura",
    "festivita",
)
VALID_NATURES = ("comunale", "patrocinata", "terzi", "istituzionale")
VALID_VISIBILITIES = ("pubblico", "privato")
VALID_DOMAINS = ("manifestazioni", "spazi", "palestre", "istituzionale")
VALID_STATUSES = ("confermato", "da_confermare", "annullato")

CATEGORY_LABELS = {
    "evento": "Evento / Manifestazione",
    "incontro": "Incontro / Conferenza / Autore",
    "corso": "Corso / Laboratorio",
    "mostra": "Mostra / Rassegna",
    "assemblea": "Assemblea / Riunione",
    "matrimonio": "Matrimonio civile",
    "condominiale": "Riunione condominiale",
    "chiusura": "Logistica / Allestimento / Viabilità",
    "festivita": "Festività",
}

CATEGORY_SHORT_LABELS = {
    "evento": "Evento",
    "incontro": "Incontro",
    "corso": "Corso",
    "mostra": "Mostra",
    "assemblea": "Assemblea",
    "matrimonio": "Matrimonio",
    "condominiale": "Condominiale",
    "chiusura": "Logistica",
    "festivita": "Festività",
}

NATURE_LABELS = {
    "comunale": "Iniziativa comunale",
    "patrocinata": "Iniziativa patrocinata",
    "terzi": "Terzi / Concessione spazio",
    "istituzionale": "Uso interno / Istituzionale",
}

NATURE_SHORT_LABELS = {
    "comunale": "Comunale",
    "patrocinata": "Patrocinata",
    "terzi": "Terzi",
    "istituzionale": "Istituzionale",
}

VISIBILITY_LABELS = {
    "pubblico": "Aperto al pubblico",
    "privato": "Privato / Chiuso",
}

PRESET_TAGS = [
    "Sport",
    "Cultura",
    "Bambini",
    "Musica",
    "Teatro",
    "Salò in Scena",
    "Dialoghi sul Golfo",
    "CPS",
    "Stefylandia",
]

DOMAIN_LABELS = {
    "manifestazioni": "Manifestazioni",
    "spazi": "Gestione spazi",
    "palestre": "Gestione palestre",
    "istituzionale": "Istituzionale",
}

STATUS_LABELS = {
    "confermato": "Confermato",
    "da_confermare": "Da confermare",
    "annullato": "Annullato",
}

DEFAULT_SPACES: list[dict[str, Any]] = [
    {"id": "sala_provveditori", "name": "Sala Provveditori", "color": "#00e600", "textColor": "#0b2e13", "domain": "spazi", "checkConflicts": True},
    {"id": "sala_giunta", "name": "Sala Giunta", "color": "#22c55e", "textColor": "#0b2e13", "domain": "spazi", "checkConflicts": True},
    {"id": "sala_consiglio", "name": "Sala Consiglio", "color": "#16a34a", "textColor": "#ffffff", "domain": "spazi", "checkConflicts": True},
    {"id": "sala_appalti", "name": "Sala Appalti", "color": "#86efac", "textColor": "#0b2e13", "domain": "spazi", "checkConflicts": True},
    {"id": "biblioteca_auditorium", "name": "Biblioteca Auditorium", "color": "#e81cff", "textColor": "#ffffff", "domain": "spazi", "checkConflicts": True},
    {"id": "biblioteca_spazio_bimbi", "name": "Biblioteca Spazio Bimbi", "color": "#d946ef", "textColor": "#ffffff", "domain": "spazi", "checkConflicts": True},
    {"id": "biblioteca_salotto_cultura", "name": "Biblioteca Salotto Cultura", "color": "#c026d3", "textColor": "#ffffff", "domain": "spazi", "checkConflicts": True},
    {"id": "auditorium_ceccato", "name": "Auditorium P. Ceccato", "color": "#fde047", "textColor": "#3b2f00", "domain": "spazi", "checkConflicts": True},
    {"id": "centro_sociale_sala_conferenze", "name": "Centro Sociale Sala Conferenze", "color": "#00d4ff", "textColor": "#083344", "domain": "spazi", "checkConflicts": True},
    {"id": "centro_sociale_saletta_ritrovo", "name": "Centro Sociale Saletta di ritrovo", "color": "#22d3ee", "textColor": "#083344", "domain": "spazi", "checkConflicts": True},
    {"id": "centro_sociale_saletta_bar", "name": "Centro Sociale Saletta Bar", "color": "#38bdf8", "textColor": "#082f49", "domain": "spazi", "checkConflicts": True},
    {"id": "centro_sociale_palestra", "name": "Centro Sociale Palestra", "color": "#06b6d4", "textColor": "#ffffff", "domain": "palestre", "checkConflicts": True},
    {"id": "centro_sociale_segreteria", "name": "Centro Sociale Segreteria", "color": "#67e8f9", "textColor": "#083344", "domain": "spazi", "checkConflicts": True},
    {"id": "centro_sociale_locale_segreteria", "name": "Centro Sociale Locale adiacente alla segreteria", "color": "#a5f3fc", "textColor": "#083344", "domain": "spazi", "checkConflicts": True},
    {"id": "piazza_vittoria", "name": "Piazza Vittoria", "color": "#e2e8f0", "textColor": "#1e293b", "domain": "manifestazioni", "checkConflicts": False},
    {"id": "fossa_piazza_emanuele", "name": "Fossa - Piazza V. Emanuele II", "color": "#e2e8f0", "textColor": "#1e293b", "domain": "manifestazioni", "checkConflicts": False},
    {"id": "piazza_serenissima", "name": "Piazza Serenissima", "color": "#e2e8f0", "textColor": "#1e293b", "domain": "manifestazioni", "checkConflicts": False},
    {"id": "duomo", "name": "Duomo", "color": "#e2e8f0", "textColor": "#1e293b", "domain": "manifestazioni", "checkConflicts": False},
    {"id": "centro_lungolago", "name": "Centro storico / Lungolago", "color": "#e2e8f0", "textColor": "#1e293b", "domain": "manifestazioni", "checkConflicts": False},
    {"id": "giardino_baden_powell", "name": "Giardino Baden Powell", "color": "#e2e8f0", "textColor": "#1e293b", "domain": "manifestazioni", "checkConflicts": False},
    {"id": "online", "name": "On line", "color": "#dbeafe", "textColor": "#1e3a8a", "domain": "istituzionale", "checkConflicts": False},
    {"id": "da_definire", "name": "Da definire", "color": "#fef3c7", "textColor": "#92400e", "domain": "spazi", "checkConflicts": False},
]

_BIBLIOTECA_NEW_SPACES = [s for s in DEFAULT_SPACES if s["id"].startswith("biblioteca_")]
_CENTRO_SOCIALE_NEW_SPACES = [s for s in DEFAULT_SPACES if s["id"].startswith("centro_sociale_")]


def _now_iso() -> str:
    return dt.datetime.now().replace(microsecond=0).isoformat()


def _parse_iso_date(val: str) -> dt.date:
    s = str(val or "").strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        raise ValueError(f"Data non valida (atteso YYYY-MM-DD): {val!r}")
    return dt.date.fromisoformat(s)


def _normalize_time(val: str) -> str:
    s = str(val or "").strip().replace(".", ":")
    if not s:
        return ""
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", s)
    if not m:
        m2 = re.fullmatch(r"(\d{1,2})", s)
        if m2:
            h = int(m2.group(1))
            if 0 <= h <= 23:
                return f"{h:02d}:00"
        return ""
    h, mi = int(m.group(1)), int(m.group(2))
    if 0 <= h <= 23 and 0 <= mi <= 59:
        return f"{h:02d}:{mi:02d}"
    return ""


def _time_to_minutes(t: str) -> int | None:
    norm = _normalize_time(t)
    if not norm:
        return None
    h, m = norm.split(":")
    return int(h) * 60 + int(m)


def _normalize_hex_color(val: str, fallback: str = "#e2e8f0") -> str:
    s = str(val or "").strip()
    if re.fullmatch(r"#[0-9a-fA-F]{6}", s):
        return s.lower()
    if re.fullmatch(r"[0-9a-fA-F]{6}", s):
        return "#" + s.lower()
    return fallback


def _contrast_text_color(hex_bg: str) -> str:
    c = _normalize_hex_color(hex_bg, "#e2e8f0")[1:]
    r, g, b = int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)
    lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
    return "#111827" if lum > 0.58 else "#ffffff"


def _slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", str(text or "").strip().lower()).strip("_")
    return s[:48] or "item"


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex[:8]}.tmp")
    try:
        tmp.write_bytes(data)
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def _atomic_write_json(path: Path, payload: Any) -> None:
    raw = json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")
    _atomic_write_bytes(path, raw)


def _norm_dir_str(path_str: str) -> str:
    clean = str(path_str or "").strip()
    if not clean:
        return ""
    try:
        return os.path.normcase(str(Path(clean).expanduser().resolve()))
    except OSError:
        return os.path.normcase(clean)


SECONDARY_SPACE_TARGETS: tuple[dict[str, str], ...] = (
    {
        "cfgKey": "centroSocialeSecondaryDir",
        "storeKey": "calendar_centro_sociale_secondary_dir",
        "groupKey": "centro_sociale",
        "label": "Centro Sociale",
        "dirLabel": "opzionale Centro Sociale",
        "syncTarget": "centroSocialeSecondary",
        "reportKey": "centroSocialeSecondaryReports",
        "stateDirKey": "secondaryDir",
        "stateFilesKey": "secondaryFiles",
    },
    {
        "cfgKey": "bibliotecaSecondaryDir",
        "storeKey": "calendar_biblioteca_secondary_dir",
        "groupKey": "biblioteca",
        "label": "Biblioteca",
        "dirLabel": "opzionale Biblioteca",
        "syncTarget": "bibliotecaSecondary",
        "reportKey": "bibliotecaSecondaryReports",
        "stateDirKey": "bibliotecaSecondaryDir",
        "stateFilesKey": "bibliotecaSecondaryFiles",
    },
    {
        "cfgKey": "salaProvveditoriSecondaryDir",
        "storeKey": "calendar_sala_provveditori_secondary_dir",
        "groupKey": "sala_provveditori",
        "label": "Sala Provveditori",
        "dirLabel": "opzionale Sala Provveditori",
        "syncTarget": "salaProvveditoriSecondary",
        "reportKey": "salaProvveditoriSecondaryReports",
        "stateDirKey": "salaProvveditoriSecondaryDir",
        "stateFilesKey": "salaProvveditoriSecondaryFiles",
    },
)


def get_calendar_config() -> dict[str, Any]:
    cfg = config_store.load_config()
    return {
        "rootDir": str(cfg.get("calendar_root_dir") or "").strip(),
        "filePrefix": str(cfg.get("calendar_file_prefix") or "Calendario_Eventi").strip() or "Calendario_Eventi",
        "autoExport": bool(cfg.get("calendar_auto_export", True)),
        "docTitle": str(cfg.get("calendar_doc_title") or "CALENDARIO EVENTI").strip() or "CALENDARIO EVENTI",
        "docSubtitle": str(cfg.get("calendar_doc_subtitle") or "").strip(),
        "docBanner": str(cfg.get("calendar_doc_banner") or "BOZZA INTERNA UFFICIO – non divulgare").strip(),
        "entityName": str(cfg.get("calendar_entity_name") or "Città di Salò").strip() or "Città di Salò",
        "centroSocialeSecondaryDir": str(cfg.get("calendar_centro_sociale_secondary_dir") or "").strip(),
        "bibliotecaSecondaryDir": str(cfg.get("calendar_biblioteca_secondary_dir") or "").strip(),
        "salaProvveditoriSecondaryDir": str(cfg.get("calendar_sala_provveditori_secondary_dir") or "").strip(),
    }


def _is_same_or_subpath(candidate: Path, base: Path) -> bool:
    """Restituisce True se `candidate` coincide con `base` o è una sua sottocartella."""
    try:
        cand_norm = os.path.normcase(str(candidate.resolve()))
        base_norm = os.path.normcase(str(base.resolve()))
        return os.path.commonpath([cand_norm, base_norm]) == base_norm
    except (ValueError, OSError):
        return False


def _get_forbidden_calendar_bases() -> list[tuple[Path, str]]:
    """Elenca le cartelle interne dell'app o di sistema in cui non vanno mai salvati dati Calendario."""
    bases: list[tuple[Path, str]] = [
        (config_store.get_data_dir(), "cartella dati interna dell'applicazione (%APPDATA%)"),
    ]
    appdata = (os.getenv("APPDATA") or "").strip()
    if appdata:
        bases.append((Path(appdata), "cartella di sistema %APPDATA%"))
    app_dir = (os.getenv("ASSISTENTE_PA_APP_DIR") or "").strip()
    if app_dir:
        bases.append((Path(app_dir), "cartella di installazione dell'applicazione ({app})"))
    if getattr(sys, "frozen", False) and sys.executable:
        exe_dir = Path(sys.executable).resolve().parent
        bases.append((exe_dir, "cartella di installazione dell'applicazione ({app})"))
        if (
            exe_dir.parent.name.lower() == "bin"
            and len(exe_dir.parents) >= 3
            and exe_dir.parents[1].name.lower() == "resources"
        ):
            bases.append((exe_dir.parents[2], "cartella di installazione dell'applicazione ({app})"))
    return bases


def _assert_safe_calendar_dir(target: Path, label: str) -> None:
    """Impedisce di configurare cartelle del calendario dentro {app} o %APPDATA%."""
    for base, base_label in _get_forbidden_calendar_bases():
        if _is_same_or_subpath(target, base):
            raise ValueError(
                f"Percorso non consentito per {label}: non è possibile impostare una cartella "
                f"dentro {base_label} ({base}). Scegli una cartella di lavoro o SharePoint/OneDrive separata."
            )


def _resolve_optional_dir(raw_val: Any, label: str) -> str:
    rep_str = str(raw_val or "").strip()
    if not rep_str:
        return ""
    rp = Path(rep_str).expanduser()
    if not rp.exists():
        raise ValueError(f"La cartella {label} non esiste: {rep_str}")
    if not rp.is_dir():
        raise ValueError(f"Il percorso indicato non è una cartella: {rep_str}")
    _assert_safe_calendar_dir(rp, label)
    return str(rp.resolve())


def save_calendar_config(patch: dict[str, Any]) -> dict[str, Any]:
    prev_cfg = get_calendar_config()
    mapped: dict[str, Any] = {}
    if "rootDir" in patch:
        root_str = str(patch.get("rootDir") or "").strip()
        if root_str:
            p = Path(root_str).expanduser()
            if not p.exists():
                raise ValueError(f"La cartella indicata non esiste: {root_str}")
            if not p.is_dir():
                raise ValueError(f"Il percorso indicato non è una cartella: {root_str}")
            _assert_safe_calendar_dir(p, "cartella principale del calendario")
            mapped["calendar_root_dir"] = str(p.resolve())
        else:
            mapped["calendar_root_dir"] = ""
    if "filePrefix" in patch:
        mapped["calendar_file_prefix"] = patch.get("filePrefix")
    if "autoExport" in patch:
        mapped["calendar_auto_export"] = bool(patch.get("autoExport"))
    if "docTitle" in patch:
        mapped["calendar_doc_title"] = patch.get("docTitle")
    if "docSubtitle" in patch:
        mapped["calendar_doc_subtitle"] = patch.get("docSubtitle")
    if "docBanner" in patch:
        mapped["calendar_doc_banner"] = patch.get("docBanner")
    if "entityName" in patch:
        mapped["calendar_entity_name"] = patch.get("entityName")
    for target in SECONDARY_SPACE_TARGETS:
        cfg_key = target["cfgKey"]
        if cfg_key in patch:
            mapped[target["storeKey"]] = _resolve_optional_dir(patch.get(cfg_key), target["dirLabel"])

    eff_root = mapped["calendar_root_dir"] if "calendar_root_dir" in mapped else prev_cfg["rootDir"]
    eff_root_norm = _norm_dir_str(eff_root) if eff_root else ""
    seen_sec: dict[str, str] = {}
    for target in SECONDARY_SPACE_TARGETS:
        cfg_key = target["cfgKey"]
        store_key = target["storeKey"]
        eff_val = mapped[store_key] if store_key in mapped else prev_cfg.get(cfg_key, "")
        if eff_val:
            norm_val = _norm_dir_str(eff_val)
            if eff_root_norm and norm_val == eff_root_norm:
                raise ValueError(f"La cartella {target['dirLabel']} deve essere diversa dalla cartella principale del calendario.")
            if norm_val in seen_sec:
                raise ValueError(f"La cartella {target['dirLabel']} deve essere diversa dalla cartella {seen_sec[norm_val]}.")
            seen_sec[norm_val] = target["dirLabel"]

    config_store.save_config(mapped)
    cfg = get_calendar_config()
    if cfg["rootDir"]:
        root = Path(cfg["rootDir"])
        st = _load_local_sync_state(root)
        state_changed = False
        for target in SECONDARY_SPACE_TARGETS:
            cfg_key = target["cfgKey"]
            if cfg_key in patch and _norm_dir_str(prev_cfg.get(cfg_key, "")) != _norm_dir_str(cfg.get(cfg_key, "")):
                st[target["stateDirKey"]] = _norm_dir_str(cfg.get(cfg_key, ""))
                st[target["stateFilesKey"]] = {}
                state_changed = True
        if state_changed:
            _save_local_sync_state(root, st)
        if check_folder_writable(root) and not startup_safety.evaluate_version_policy(root)["blocked"]:
            ensure_data_structure(root, cfg)
            startup_safety.migrate_events_if_needed(root)
            startup_safety.stamp_sharepoint_min_version(root)
    return cfg


def _data_dir(root: Path) -> Path:
    return root / DATA_SUBDIR


def _events_dir(root: Path) -> Path:
    return root / DATA_SUBDIR / EVENTS_SUBDIR


def check_folder_writable(root: Path) -> bool:
    if not root.exists() or not root.is_dir():
        return False
    probe_parent = _data_dir(root) if _data_dir(root).is_dir() else root
    probe = probe_parent / f".assistente_pa_probe_{uuid.uuid4().hex[:8]}.tmp"
    try:
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        try:
            probe.unlink(missing_ok=True)
        except OSError:
            pass
        return False


def ensure_data_structure(root: Path, cfg: dict[str, Any] | None = None) -> None:
    startup_safety.assert_version_compatible(root)
    d_dir = _data_dir(root)
    e_dir = _events_dir(root)
    d_dir.mkdir(parents=True, exist_ok=True)
    e_dir.mkdir(parents=True, exist_ok=True)
    sp_path = d_dir / SPACES_FILE
    if not sp_path.is_file():
        _atomic_write_json(sp_path, DEFAULT_SPACES)
    meta_path = d_dir / META_FILE
    local_pol = startup_safety.load_local_version_policy()
    if not meta_path.is_file():
        c = cfg or get_calendar_config()
        _atomic_write_json(
            meta_path,
            {
                "entityName": c.get("entityName", "Città di Salò"),
                "title": c.get("docTitle", "CALENDARIO EVENTI"),
                "subtitle": c.get("docSubtitle", ""),
                "banner": c.get("docBanner", "BOZZA INTERNA UFFICIO – non divulgare"),
                "lastUpdated": _now_iso(),
                "lastExported": "",
                "schema_version": local_pol["schema_version"],
                "min_required_version": local_pol["min_required_version"],
                "min_required_reason": local_pol["reason"],
            },
        )
    else:
        startup_safety.stamp_sharepoint_min_version(root)


def _normalize_space(raw: dict[str, Any]) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    name = str(raw.get("name") or "").strip()
    if not name:
        return None
    color = _normalize_hex_color(raw.get("color", "#e2e8f0"))
    text_color = _normalize_hex_color(raw.get("textColor", ""), _contrast_text_color(color))
    domain = str(raw.get("domain") or "spazi").strip().lower()
    if domain not in VALID_DOMAINS:
        domain = "spazi"
    sid = str(raw.get("id") or _slugify(name)).strip() or _slugify(name)
    return {
        "id": sid,
        "name": name[:80],
        "color": color,
        "textColor": text_color,
        "domain": domain,
        "checkConflicts": bool(raw.get("checkConflicts", True)),
    }


def _normalize_text_key(text: str) -> str:
    """Normalizza un testo ignorando accenti, virgolette, punteggiatura e spazi multipli."""
    s = unicodedata.normalize("NFKD", str(text or ""))
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.lower()
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return s


def _normalize_space_key(name: str) -> str:
    base = _normalize_text_key(name)
    # Rimuove articoli/preposizioni brevi che spesso variano ("sala dei provveditori" == "sala provveditori")
    tokens = [t for t in base.split() if t not in ("dei", "delle", "degli", "della", "dello", "del", "di", "la", "il", "lo", "l")]
    return " ".join(tokens) if tokens else base


def find_duplicate_space(name: str, spaces: list[dict[str, Any]]) -> dict[str, Any] | None:
    key = _normalize_space_key(name)
    if not key:
        return None
    for s in spaces:
        if _normalize_space_key(s.get("name", "")) == key:
            return s
    return None


# Spazi eliminati dall'anagrafica predefinita e alias di nomi storici -> nome ufficiale attuale.
OBSOLETE_SPACE_KEYS = {
    _normalize_space_key(n)
    for n in (
        "Saletta Vantini",
        "Piazza V. Emanuele II",
        "Piazza Vittorio Emanuele II",
        "Fossa Piazza Vittorio Emanuele II",
        "Oratorio di Villa di Sal\u00f2",
        "Oratorio Villa di Sal\u00f2",
        "Oratorio Villa Sal\u00f2",
        "Palestra comunale",
        "Pelestra Comunelae",
        "Pelestra Comunale",
        "Palestra Comunelae",
        "Palestra Comunlae",
        "Pelestra Comunae",
    )
}
LEGACY_SPACE_ALIASES = {
    _normalize_space_key("Fossa Piazza Vittorio Emanuele II"): "Fossa - Piazza V. Emanuele II",
    _normalize_space_key("Fossa Piazza V. Emanuele II"): "Fossa - Piazza V. Emanuele II",
}
FOSSA_SPACE_NAME = "Fossa - Piazza V. Emanuele II"


def _is_obsolete_space(name: str) -> bool:
    key = _normalize_space_key(name)
    if key in LEGACY_SPACE_ALIASES:
        return False
    return key in OBSOLETE_SPACE_KEYS


def _migrate_legacy_spaces(spaces: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], bool]:
    """Allinea l'anagrafica salvata a quella ufficiale: sostituisce i vecchi spazi generici,
    elimina gli spazi dismessi per nome normalizzato, rinomina le voci storiche e aggiunge quelle nuove."""
    ids = {s["id"] for s in spaces}
    changed = False
    out: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    cs_conf_key = _normalize_space_key("Centro Sociale Sala Conferenze")
    for sp in spaces:
        key = _normalize_space_key(sp.get("name", ""))
        if sp["id"] == "biblioteca" and "biblioteca_auditorium" not in ids:
            for x in _BIBLIOTECA_NEW_SPACES:
                xk = _normalize_space_key(x["name"])
                if xk not in seen_keys:
                    out.append(dict(x))
                    seen_keys.add(xk)
            changed = True
        elif sp["id"] == "centro_sociale" and "centro_sociale_sala_conferenze" not in ids:
            for x in _CENTRO_SOCIALE_NEW_SPACES:
                xk = _normalize_space_key(x["name"])
                if xk not in seen_keys:
                    out.append(dict(x))
                    seen_keys.add(xk)
            changed = True
        elif key in LEGACY_SPACE_ALIASES and sp.get("name") != LEGACY_SPACE_ALIASES[key]:
            changed = True  # sostituita dalla voce ufficiale aggiunta sotto
        elif _is_obsolete_space(sp.get("name", "")):
            changed = True
        else:
            if (sp["id"] == "centro_sociale_sala_conferenze" or key == cs_conf_key) and sp.get("name") != "Centro Sociale Sala Conferenze":
                sp = dict(sp)
                sp["name"] = "Centro Sociale Sala Conferenze"
                changed = True
            if key in seen_keys:
                changed = True
                continue
            seen_keys.add(key)
            out.append(sp)
    if not find_duplicate_space(FOSSA_SPACE_NAME, out):
        fossa_sp = next(s for s in DEFAULT_SPACES if s["id"] == "fossa_piazza_emanuele")
        insert_idx = next((i + 1 for i, s in enumerate(out) if s["id"] == "piazza_vittoria"), len(out))
        out.insert(insert_idx, dict(fossa_sp))
        changed = True
    return (out, changed)


def _levenshtein_distance(s1: str, s2: str) -> int:
    """Distanza di Levenshtein esatta tra due stringhe."""
    if s1 == s2:
        return 0
    if len(s1) < len(s2):
        s1, s2 = s2, s1
    if not s2:
        return len(s1)
    prev_row = list(range(len(s2) + 1))
    for i, c1 in enumerate(s1):
        curr_row = [i + 1]
        for j, c2 in enumerate(s2):
            insertions = prev_row[j + 1] + 1
            deletions = curr_row[j] + 1
            substitutions = prev_row[j] + (0 if c1 == c2 else 1)
            curr_row.append(min(insertions, deletions, substitutions))
        prev_row = curr_row
    return prev_row[-1]


def _levenshtein_similarity(s1: str, s2: str) -> float:
    if not s1 or not s2:
        return 0.0
    if s1 == s2:
        return 1.0
    max_len = max(len(s1), len(s2))
    return max(0.0, 1.0 - (_levenshtein_distance(s1, s2) / max_len))


def _similarity(a: str, b: str) -> float:
    """Similarita' 0..1 basata su distanza di Levenshtein normalizzata (insensibile all'ordine dei token)."""
    ka, kb = _normalize_space_key(a), _normalize_space_key(b)
    if not ka or not kb:
        return 0.0
    r1 = _levenshtein_similarity(ka, kb)
    r2 = _levenshtein_similarity(" ".join(sorted(ka.split())), " ".join(sorted(kb.split())))
    return max(r1, r2)


SPACE_AUTO_MATCH = 0.90
SPACE_AI_MATCH = 0.70


def resolve_space_name(raw: str, spaces: list[dict[str, Any]]) -> dict[str, Any]:
    """Confronta un nome di spazio libero con l'anagrafica ufficiale.
    Restituisce {name, score, status}: status = exact | auto (>=0.90) | ambiguous (0.70-0.90, serve AI) | none."""
    clean = re.sub(r"\s+", " ", str(raw or "")).strip()
    if not clean:
        return {"name": "", "score": 0.0, "status": "none"}
    key = _normalize_space_key(clean)
    if key in LEGACY_SPACE_ALIASES:
        return {"name": LEGACY_SPACE_ALIASES[key], "score": 1.0, "status": "exact"}
    for sp in spaces:
        if _normalize_space_key(sp.get("name", "")) == key:
            return {"name": sp["name"], "score": 1.0, "status": "exact"}
    best_name, best = "", 0.0
    for sp in spaces:
        sc = _similarity(clean, sp.get("name", ""))
        if sc > best:
            best_name, best = sp["name"], sc
    if best >= SPACE_AUTO_MATCH:
        return {"name": best_name, "score": best, "status": "auto"}
    if best >= SPACE_AI_MATCH:
        return {"name": best_name, "score": best, "status": "ambiguous"}
    return {"name": clean, "score": best, "status": "none"}


def canonical_space_name(raw: str, spaces: list[dict[str, Any]]) -> str:
    """Nome ufficiale se la corrispondenza e' esatta/alias; altrimenti il testo originale (nessuna creazione di voci)."""
    res = resolve_space_name(raw, spaces)
    return res["name"] if res["status"] == "exact" else str(raw or "").strip()


def load_spaces(root: Path) -> list[dict[str, Any]]:
    sp_path = _data_dir(root) / SPACES_FILE
    if sp_path.is_file():
        try:
            raw = json.loads(sp_path.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                cleaned = [s for s in (_normalize_space(x) for x in raw) if s]
                if cleaned:
                    migrated, changed = _migrate_legacy_spaces(cleaned)
                    if changed and check_folder_writable(root) and not startup_safety.evaluate_version_policy(root)["blocked"]:
                        try:
                            _atomic_write_json(sp_path, migrated)
                        except OSError:
                            pass
                    return migrated
        except Exception:
            pass
    return [dict(s) for s in DEFAULT_SPACES]


def save_spaces(root: Path, spaces: list[dict[str, Any]]) -> list[dict[str, Any]]:
    startup_safety.assert_version_compatible(root)
    if not check_folder_writable(root):
        raise PermissionError("Cartella calendario in sola lettura: non hai i permessi di modifica.")
    ensure_data_structure(root)
    cleaned: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    seen_keys: dict[str, str] = {}
    for raw in spaces:
        item = _normalize_space(raw)
        if not item:
            continue
        k = _normalize_space_key(item["name"])
        if k in seen_keys:
            raise ValueError(f"Lo spazio «{item['name']}» è già presente come «{seen_keys[k]}».")
        seen_keys[k] = item["name"]
        if item["id"] in seen_ids:
            item["id"] = f"{item['id']}_{len(cleaned) + 1}"
        seen_ids.add(item["id"])
        cleaned.append(item)
    if not cleaned:
        raise ValueError("Inserisci almeno uno spazio nel catalogo.")
    _atomic_write_json(_data_dir(root) / SPACES_FILE, cleaned)
    return cleaned


def add_custom_space(root: Path, name: str, *, color: str = "#94a3b8", domain: str = "spazi") -> dict[str, Any]:
    """Aggiunge un nuovo spazio verificando che non esista già un doppione nel catalogo."""
    clean_name = str(name or "").strip()
    if not clean_name:
        raise ValueError("Specifica il nome del nuovo spazio.")
    spaces = load_spaces(root)
    dup = find_duplicate_space(clean_name, spaces)
    if dup is not None:
        raise ValueError(f"Lo spazio «{clean_name}» esiste già nell'elenco come «{dup['name']}».")
    new_item = _normalize_space({
        "id": _slugify(clean_name),
        "name": clean_name,
        "color": color,
        "domain": domain,
        "checkConflicts": True,
    })
    assert new_item is not None
    updated = save_spaces(root, spaces + [new_item])
    return next(s for s in updated if _normalize_space_key(s["name"]) == _normalize_space_key(clean_name))


def load_meta(root: Path, cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    c = cfg or get_calendar_config()
    meta = {
        "entityName": c.get("entityName", "Città di Salò"),
        "title": c.get("docTitle", "CALENDARIO EVENTI"),
        "subtitle": c.get("docSubtitle", ""),
        "banner": c.get("docBanner", "BOZZA INTERNA UFFICIO – non divulgare"),
        "lastUpdated": "",
        "lastExported": "",
    }
    meta_path = _data_dir(root) / META_FILE
    if meta_path.is_file():
        try:
            loaded = json.loads(meta_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                meta.update({k: v for k, v in loaded.items() if v is not None})
        except Exception:
            pass
    # Le impostazioni locali hanno precedenza se modificate dall'utente
    meta["entityName"] = c.get("entityName") or meta["entityName"]
    meta["title"] = c.get("docTitle") or meta["title"]
    if c.get("docSubtitle"):
        meta["subtitle"] = c["docSubtitle"]
    meta["banner"] = c.get("docBanner", meta["banner"])
    return meta


def _touch_meta(root: Path, *, exported: bool = False) -> dict[str, Any]:
    startup_safety.assert_version_compatible(root)
    meta = load_meta(root)
    now = _now_iso()
    meta["lastUpdated"] = now
    if exported:
        meta["lastExported"] = now
    if check_folder_writable(root):
        ensure_data_structure(root)
        local_pol = startup_safety.load_local_version_policy()
        sp_min, sp_reason = startup_safety.read_sharepoint_min_version(root)
        local_min = str(local_pol.get("min_required_version") or startup_safety.DEFAULT_MIN_REQUIRED_VERSION)
        eff_min = sp_min if (sp_min and startup_safety.compare_versions(sp_min, local_min) > 0) else local_min
        meta["schema_version"] = max(int(meta.get("schema_version") or 0), int(local_pol.get("schema_version") or startup_safety.SCHEMA_VERSION))
        meta["min_required_version"] = eff_min
        meta["min_required_reason"] = sp_reason or str(meta.get("min_required_reason") or "") or str(local_pol.get("reason") or "")
        _atomic_write_json(_data_dir(root) / META_FILE, meta)
    return meta


def _find_space_meta(space_name: str, spaces: list[dict[str, Any]]) -> dict[str, Any] | None:
    low = str(space_name or "").strip().lower()
    if not low:
        return None
    for s in spaces:
        if s["name"].lower() == low:
            return s
    for s in spaces:
        if low in s["name"].lower() or s["name"].lower() in low:
            return s
    return None


def _easter_sunday(year: int) -> dt.date:
    """Calcolo esatto della domenica di Pasqua (algoritmo gregoriano)."""
    a = year % 19
    b = year // 100
    c = year % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = ((h + l - 7 * m + 114) % 31) + 1
    return dt.date(year, month, day)


def is_italian_holiday(d: dt.date) -> bool:
    """Restituisce True per le festività nazionali italiane (fisse + Pasqua/Pasquetta)."""
    if (d.month, d.day) in {
        (1, 1),   # Capodanno
        (1, 6),   # Epifania
        (4, 25),  # Liberazione
        (5, 1),   # Festa del Lavoro
        (6, 2),   # Festa della Repubblica
        (8, 15),  # Ferragosto
        (11, 1),  # Ognissanti
        (12, 8),  # Immacolata
        (12, 25), # Natale
        (12, 26), # Santo Stefano
    }:
        return True
    easter = _easter_sunday(d.year)
    return d == easter or d == easter + dt.timedelta(days=1)


def _normalize_schedule(raw_sched: Any) -> dict[str, Any]:
    src = raw_sched if isinstance(raw_sched, dict) else {}

    def _slot(key: str) -> dict[str, str]:
        s = src.get(key)
        if not isinstance(s, dict):
            return {"start": "", "end": ""}
        return {
            "start": _normalize_time(str(s.get("start") or "")),
            "end": _normalize_time(str(s.get("end") or "")),
        }

    return {
        "weekday": _slot("weekday"),
        "saturday": _slot("saturday"),
        "holiday": _slot("holiday"),
        "exceptions": str(src.get("exceptions") or "").strip()[:240],
    }


def _schedule_has_any_hours(sched: dict[str, Any]) -> bool:
    for key in ("weekday", "saturday", "holiday"):
        slot = sched.get(key) or {}
        if slot.get("start") or slot.get("end"):
            return True
    return False


def format_extended_schedule_summary(ev: dict[str, Any]) -> str:
    """Genera una sintesi leggibile degli orari di un evento prolungato."""
    sched = _normalize_schedule(ev.get("schedule"))
    has_any = _schedule_has_any_hours(sched)
    parts: list[str] = []

    def _fmt_slot(label: str, key: str) -> None:
        slot = sched[key]
        st, en = slot["start"], slot["end"]
        if st and en:
            parts.append(f"{label} {st}–{en}")
        elif st:
            parts.append(f"{label} dalle {st}")
        elif has_any:
            parts.append(f"{label} chiuso")

    if has_any:
        _fmt_slot("Lun–Ven", "weekday")
        _fmt_slot("Sab", "saturday")
        _fmt_slot("Dom e festivi", "holiday")
    summary = " | ".join(parts)
    exc = sched.get("exceptions", "")
    if exc:
        summary = f"{summary} · {exc}" if summary else exc
    return summary


_KEEP_UPPER_WORDS = {
    "ANC", "CAI", "CPS", "CCNL", "OPCL", "SICP", "SIAE", "CCR", "ASACOM",
    "PA", "PDF", "ASD", "SSD", "AVIS", "CRI", "ENPALS", "INPS", "II", "III", "IV", "VI", "X",
}
_PROPER_NOUNS: dict[str, str] = {
    "salò": "Salò",
    "salo": "Salò",
    "garda": "Garda",
    "natale": "Natale",
    "capodanno": "Capodanno",
    "pasqua": "Pasqua",
    "pasquetta": "Pasquetta",
    "carnevale": "Carnevale",
    "duomo": "Duomo",
    "vivaldi": "Vivaldi",
    "stefylandia": "Stefylandia",
    "soroptimist": "Soroptimist",
    "millemiglia": "MilleMiglia",
    "triathlon": "Triathlon",
    "tedex": "TEDx",
    "tedx": "TEDx",
    "pinocchio": "Pinocchio",
    "collodi": "Collodi",
    "barbie": "Barbie",
    "oppenheimer": "Oppenheimer",
    "boccioni": "Boccioni",
    "battisti": "Battisti",
    "ceccato": "Ceccato",
    "provveditori": "Provveditori",
    "vantini": "Vantini",
    "vittoria": "Vittoria",
    "serenissima": "Serenissima",
    "emanuele": "Emanuele",
    "baden": "Baden",
    "powell": "Powell",
    "lucia": "Lucia",
    "stefano": "Stefano",
    "barbara": "Barbara",
}


def normalize_calendar_text(raw: str, *, is_title: bool = False) -> str:
    """Regolarizza maiuscole/minuscole, spazi e rimuove marker di formattazione disomogenei."""
    s = str(raw or "").replace("\r\n", "\n").replace("\r", "\n")
    s = re.sub(r"\*\*([^*]+)\*\*", r"\1", s)
    s = re.sub(r"__([^_]+)__", r"\1", s)
    lines_out: list[str] = []
    for line in s.split("\n"):
        cleaned = re.sub(r"[ \t]+", " ", line).strip()
        if not cleaned:
            continue
        letters = [ch for ch in cleaned if ch.isalpha()]
        upper_ratio = (sum(1 for ch in letters if ch.isupper()) / len(letters)) if letters else 0.0
        if len(letters) >= 4 and upper_ratio >= 0.70:
            def _fix_word(match: re.Match[str]) -> str:
                w = match.group(0)
                up = w.upper()
                if up in _KEEP_UPPER_WORDS:
                    return up
                low = w.lower()
                if low in _PROPER_NOUNS:
                    return _PROPER_NOUNS[low]
                return low

            cleaned = re.sub(r"[A-Za-zÀ-ÖØ-öø-ÿ]+", _fix_word, cleaned)
        else:
            def _fix_known(match: re.Match[str]) -> str:
                w = match.group(0)
                if w.upper() in _KEEP_UPPER_WORDS and (w.isupper() or (len(w) <= 4 and w.lower() in ("anc", "cai", "cps", "ccnl", "siae"))):
                    return w.upper()
                if w.lower() in ("salò", "stefylandia", "millemiglia"):
                    return _PROPER_NOUNS[w.lower()]
                return w

            cleaned = re.sub(r"[A-Za-zÀ-ÖØ-öø-ÿ]+", _fix_known, cleaned)

        for idx_ch, ch in enumerate(cleaned):
            if ch.isalpha():
                cleaned = cleaned[:idx_ch] + ch.upper() + cleaned[idx_ch + 1:]
                break
        lines_out.append(cleaned)
    result = " ".join(lines_out) if is_title else "\n".join(lines_out)
    return result.strip()


def _normalize_audit_entry(raw: Any) -> dict[str, str] | None:
    """Normalizza un blocco audit (`created_by` / `updated_by`) se valorizzato; altrimenti None."""
    if not isinstance(raw, dict) or not raw:
        return None
    full_name = re.sub(r"\s+", " ", str(raw.get("full_name") or raw.get("fullName") or "")).strip()[:160]
    email = str(raw.get("email") or "").strip().lower()[:160]
    at = str(raw.get("at") or "").strip()[:40]
    if not (full_name or email or at):
        return None
    return {
        "full_name": full_name,
        "email": email,
        "at": at,
    }


def _build_operator_audit(operator: dict[str, Any] | None = None, *, timestamp: str | None = None) -> dict[str, str] | None:
    """Costruisce il blocco `{full_name, email, at}` dal profilo operatore locale corrente."""
    src = operator if isinstance(operator, dict) else config_store.get_operator_profile()
    norm = config_store.normalize_operator_profile(src)
    if not norm["full_name"] or not norm["email"]:
        return None
    return {
        "full_name": norm["full_name"],
        "email": norm["email"],
        "at": str(timestamp or _now_iso()).strip()[:40],
    }


def _strip_audit_from_events(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Rimuove rigorosamente `created_by` e `updated_by` dagli eventi destinati a qualsiasi export."""
    cleaned: list[dict[str, Any]] = []
    for ev in events or []:
        if not isinstance(ev, dict):
            continue
        item = dict(ev)
        item.pop("created_by", None)
        item.pop("updated_by", None)
        item.pop("createdBy", None)
        item.pop("updatedBy", None)
        cleaned.append(item)
    return cleaned


def normalize_event(raw: dict[str, Any], spaces: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("Evento non valido")
    title = normalize_calendar_text(str(raw.get("title") or ""), is_title=True)
    if not title:
        raise ValueError("Il titolo dell'evento è obbligatorio")
    start_d = _parse_iso_date(str(raw.get("startDate") or ""))
    end_raw = str(raw.get("endDate") or "").strip()
    end_d = _parse_iso_date(end_raw) if end_raw else start_d
    if end_d < start_d:
        raise ValueError("La data di fine non può precedere la data di inizio")

    start_time = _normalize_time(str(raw.get("startTime") or ""))
    end_time = _normalize_time(str(raw.get("endTime") or ""))
    opening_time = normalize_calendar_text(str(raw.get("openingTime") or ""), is_title=True)[:100]

    raw_cat = str(raw.get("category") or "evento").strip().lower()
    raw_nature = str(raw.get("nature") or "").strip().lower()
    raw_vis = str(raw.get("visibility") or "").strip().lower()

    if raw_cat == "manifestazione":
        category = "evento"
    elif raw_cat == "istituzionale":
        category = "assemblea"
        if not raw_nature:
            raw_nature = "istituzionale"
    elif raw_cat in VALID_CATEGORIES:
        category = raw_cat
    else:
        category = "evento"

    if raw_nature in VALID_NATURES:
        nature = raw_nature
    elif category in ("matrimonio", "condominiale"):
        nature = "terzi"
    elif category == "chiusura":
        nature = "istituzionale"
    else:
        nature = "comunale"

    if category in ("matrimonio", "condominiale", "chiusura"):
        visibility = "privato"
    elif raw_vis in VALID_VISIBILITIES:
        visibility = raw_vis
    elif nature == "istituzionale":
        visibility = "privato"
    else:
        visibility = "pubblico"

    raw_tags = raw.get("tags")
    tags: list[str] = []
    if isinstance(raw_tags, list):
        seen_t: set[str] = set()
        for t in raw_tags:
            clean_t = normalize_calendar_text(str(t or ""), is_title=True)[:40]
            if clean_t and clean_t.lower() not in seen_t:
                seen_t.add(clean_t.lower())
                tags.append(clean_t)
    elif isinstance(raw_tags, str) and raw_tags.strip():
        seen_t = set()
        for t in raw_tags.split(","):
            clean_t = normalize_calendar_text(t, is_title=True)[:40]
            if clean_t and clean_t.lower() not in seen_t:
                seen_t.add(clean_t.lower())
                tags.append(clean_t)

    legacy_service = str(raw.get("serviceNote") or "").strip()[:180]
    if "ancRequested" in raw:
        anc_requested = bool(raw.get("ancRequested"))
        anc_notes = str(raw.get("ancNotes") or "").strip()[:240]
        if anc_requested and not anc_notes and legacy_service and legacy_service.upper() != "ANC":
            anc_notes = legacy_service
    else:
        anc_requested = bool(legacy_service) and ("anc" in legacy_service.lower())
        anc_notes = "" if legacy_service.upper() == "ANC" else legacy_service

    if anc_requested:
        service_note = f"ANC — {anc_notes}" if anc_notes and "anc" not in anc_notes.lower() else (anc_notes or "ANC")
        anc_notified = bool(raw.get("ancNotified", False))
        anc_notified_at = str(raw.get("ancNotifiedAt") or "").strip()[:40] if anc_notified else ""
    else:
        anc_notes = ""
        anc_notified = False
        anc_notified_at = ""
        service_note = "" if "anc" in legacy_service.lower() else legacy_service

    space_list = spaces or DEFAULT_SPACES
    space_name = canonical_space_name(str(raw.get("space") or "").strip()[:120], space_list)
    sp_match = _find_space_meta(space_name, space_list)
    if raw.get("spaceColor"):
        space_color = _normalize_hex_color(str(raw.get("spaceColor")))
    elif sp_match:
        space_color = sp_match["color"]
    elif category == "matrimonio":
        space_color = "#cbd5e1"
    elif category == "chiusura":
        space_color = "#ef4444"
    else:
        space_color = "#e2e8f0"

    domain = str(raw.get("domain") or "").strip().lower()
    if domain not in VALID_DOMAINS:
        if sp_match and sp_match.get("domain") in VALID_DOMAINS:
            domain = sp_match["domain"]
        elif category in ("evento", "mostra"):
            domain = "manifestazioni"
        elif category in ("matrimonio", "condominiale", "corso", "incontro"):
            domain = "spazi"
        else:
            domain = "istituzionale"

    status = str(raw.get("status") or "confermato").strip().lower()
    if status not in VALID_STATUSES:
        status = "confermato"

    eid = str(raw.get("id") or "").strip()
    if not eid or not re.fullmatch(r"[A-Za-z0-9_-]{4,64}", eid):
        eid = f"evt_{start_d.strftime('%Y%m%d')}_{uuid.uuid4().hex[:8]}"

    extended = bool(raw.get("extended", False)) and end_d > start_d
    schedule = _normalize_schedule(raw.get("schedule"))

    out = {
        "id": eid,
        "title": title[:220],
        "description": normalize_calendar_text(str(raw.get("description") or ""))[:2000],
        "startDate": start_d.isoformat(),
        "endDate": end_d.isoformat(),
        "startTime": start_time,
        "endTime": end_time,
        "openingTime": opening_time,
        "extended": extended,
        "schedule": schedule,
        "space": space_name,
        "spaceColor": space_color,
        "backupSpace": canonical_space_name(str(raw.get("backupSpace") or "").strip()[:120], space_list),
        "category": category,
        "nature": nature,
        "visibility": visibility,
        "tags": tags,
        "domain": domain,
        "status": status,
        "organizer": normalize_calendar_text(str(raw.get("organizer") or ""), is_title=True)[:200],
        "ancRequested": anc_requested,
        "ancNotes": anc_notes,
        "ancNotified": anc_notified,
        "ancNotifiedAt": anc_notified_at,
        "serviceNote": service_note[:180],
        "internalNotes": str(raw.get("internalNotes") or "").strip()[:1000],
        "updatedAt": str(raw.get("updatedAt") or _now_iso()),
    }
    if isinstance(raw.get("importMeta"), dict) and raw["importMeta"]:
        out["importMeta"] = dict(raw["importMeta"])
    created_by = _normalize_audit_entry(raw.get("created_by") if raw.get("created_by") is not None else raw.get("createdBy"))
    updated_by = _normalize_audit_entry(raw.get("updated_by") if raw.get("updated_by") is not None else raw.get("updatedBy"))
    if created_by is not None:
        out["created_by"] = created_by
    if updated_by is not None:
        out["updated_by"] = updated_by
    return out


def get_missing_event_fields(ev: dict[str, Any]) -> list[str]:
    """Restituisce l'elenco dei campi obbligatori mancanti in base allo stato (Confermato vs Da confermare)."""
    status = str(ev.get("status") or "confermato").strip().lower()
    if status == "annullato":
        return []

    missing: list[str] = []
    if not str(ev.get("title") or "").strip():
        missing.append("Titolo evento")
    if not str(ev.get("startDate") or "").strip():
        missing.append("Data inizio")
    if not str(ev.get("endDate") or "").strip():
        missing.append("Data fine")
    if not str(ev.get("space") or "").strip():
        missing.append("Spazio / Sala")

    if status == "da_confermare":
        if not str(ev.get("internalNotes") or "").strip():
            missing.append("Note interne ufficio")
        return missing

    # Stato == "confermato": tutti i dati operativi obbligatori
    is_extended = bool(ev.get("extended"))
    is_holiday = ev.get("category") == "festivita"
    if is_extended:
        sched = ev.get("schedule") or {}
        has_any_slot = any(
            bool((sched.get(k) or {}).get("start"))
            for k in ("weekday", "saturday", "holiday")
        )
        if not has_any_slot:
            missing.append("Orari evento prolungato")
    elif not is_holiday:
        if not str(ev.get("startTime") or "").strip():
            missing.append("Ora inizio")
        if not str(ev.get("endTime") or "").strip():
            missing.append("Ora fine")

    if str(ev.get("category") or "").strip() not in VALID_CATEGORIES:
        missing.append("Tipologia")
    if str(ev.get("nature") or "").strip() not in VALID_NATURES:
        missing.append("Inquadramento amministrativo")
    if str(ev.get("visibility") or "").strip() not in VALID_VISIBILITIES:
        missing.append("Visibilità")
    if not str(ev.get("organizer") or "").strip():
        missing.append("Organizzatore")

    return missing


def load_events(root: Path, spaces: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    e_dir = _events_dir(root)
    if not e_dir.is_dir():
        return []
    sp = spaces or load_spaces(root)
    events: list[dict[str, Any]] = []
    for path in sorted(e_dir.glob("*.json")):
        if path.name.startswith("."):
            continue
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            ev = normalize_event(raw, sp)
            ev["missingFields"] = get_missing_event_fields(ev)
            events.append(ev)
        except Exception:
            continue
    events.sort(key=lambda e: (e["startDate"], e["startTime"] or "99:99", e["title"].lower()))
    return events


def save_event(
    root: Path,
    raw_event: dict[str, Any],
    *,
    repeat_weeks: int = 1,
    validate_required: bool = False,
    operator: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    startup_safety.assert_version_compatible(root)
    if not check_folder_writable(root):
        raise PermissionError("Cartella calendario in sola lettura: non hai i permessi di modifica.")
    ensure_data_structure(root)
    spaces = load_spaces(root)
    base = normalize_event(raw_event, spaces)
    if validate_required:
        missing = get_missing_event_fields(base)
        if missing:
            st_lbl = STATUS_LABELS.get(base["status"], base["status"]).lower()
            raise ValueError(f"Compila i campi obbligatori per un evento {st_lbl}: {', '.join(missing)}.")
    now_iso = _now_iso()
    base["updatedAt"] = now_iso
    audit_now = _build_operator_audit(operator, timestamp=now_iso)

    raw_id = str(raw_event.get("id") or "").strip()
    existing_path = _events_dir(root) / f"{base['id']}.json"
    is_existing_update = bool(raw_id) and existing_path.is_file()
    existing_created_by: dict[str, str] | None = None
    if is_existing_update:
        try:
            existing_raw = json.loads(existing_path.read_text(encoding="utf-8"))
            existing_created_by = _normalize_audit_entry(
                existing_raw.get("created_by") if existing_raw.get("created_by") is not None else existing_raw.get("createdBy")
            )
        except Exception:
            existing_created_by = None

    count = max(1, min(52, int(repeat_weeks or 1)))
    saved: list[dict[str, Any]] = []
    start_d = _parse_iso_date(base["startDate"])
    span_days = (_parse_iso_date(base["endDate"]) - start_d).days

    for idx in range(count):
        ev = dict(base)
        if idx > 0:
            next_start = start_d + dt.timedelta(days=7 * idx)
            ev["id"] = f"evt_{next_start.strftime('%Y%m%d')}_{uuid.uuid4().hex[:8]}"
            ev["startDate"] = next_start.isoformat()
            ev["endDate"] = (next_start + dt.timedelta(days=span_days)).isoformat()

        if idx == 0 and is_existing_update:
            if existing_created_by is not None:
                ev["created_by"] = dict(existing_created_by)
            else:
                ev.pop("created_by", None)
            if audit_now is not None:
                ev["updated_by"] = dict(audit_now)
        else:
            if audit_now is not None:
                ev["created_by"] = dict(audit_now)
                ev["updated_by"] = dict(audit_now)

        target = _events_dir(root) / f"{ev['id']}.json"
        _atomic_write_json(target, ev)
        ev_out = dict(ev)
        ev_out["missingFields"] = get_missing_event_fields(ev_out)
        saved.append(ev_out)

    _touch_meta(root, exported=False)
    return saved


def mark_anc_notified(
    root: Path,
    event_id: str,
    *,
    notified: bool = True,
    operator: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Segna un evento con richiesta ANC come già notificato (o da notificare) ad ANC."""
    startup_safety.assert_version_compatible(root)
    if not check_folder_writable(root):
        raise PermissionError("Cartella calendario in sola lettura: non hai i permessi di modifica.")
    safe_id = str(event_id or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{4,64}", safe_id):
        raise ValueError("Identificativo evento non valido")
    target = _events_dir(root) / f"{safe_id}.json"
    if not target.is_file():
        raise FileNotFoundError("Evento non trovato nella cartella calendario")
    spaces = load_spaces(root)
    ev = normalize_event(json.loads(target.read_text(encoding="utf-8")), spaces)
    if not ev.get("ancRequested"):
        raise ValueError("Questo evento non ha una richiesta ANC attiva.")
    now_iso = _now_iso()
    ev["ancNotified"] = bool(notified)
    ev["ancNotifiedAt"] = now_iso if notified else ""
    ev["updatedAt"] = now_iso
    audit_now = _build_operator_audit(operator, timestamp=now_iso)
    if audit_now is not None:
        ev["updated_by"] = dict(audit_now)
    _atomic_write_json(target, ev)
    _touch_meta(root, exported=False)
    ev["missingFields"] = get_missing_event_fields(ev)
    return ev


def move_event(
    root: Path,
    event_id: str,
    new_start_date: str,
    *,
    operator: dict[str, Any] | None = None,
) -> dict[str, Any]:
    startup_safety.assert_version_compatible(root)
    if not check_folder_writable(root):
        raise PermissionError("Cartella calendario in sola lettura: non hai i permessi di modifica.")
    safe_id = str(event_id or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{4,64}", safe_id):
        raise ValueError("Identificativo evento non valido")
    target = _events_dir(root) / f"{safe_id}.json"
    if not target.is_file():
        raise FileNotFoundError("Evento non trovato nella cartella calendario")
    spaces = load_spaces(root)
    ev = normalize_event(json.loads(target.read_text(encoding="utf-8")), spaces)
    old_start = _parse_iso_date(ev["startDate"])
    old_end = _parse_iso_date(ev["endDate"])
    new_start = _parse_iso_date(new_start_date)
    span = (old_end - old_start).days
    now_iso = _now_iso()
    ev["startDate"] = new_start.isoformat()
    ev["endDate"] = (new_start + dt.timedelta(days=span)).isoformat()
    ev["updatedAt"] = now_iso
    audit_now = _build_operator_audit(operator, timestamp=now_iso)
    if audit_now is not None:
        ev["updated_by"] = dict(audit_now)
    _atomic_write_json(target, ev)
    _touch_meta(root, exported=False)
    return ev


def _same_or_compatible_space(sa: str, sb: str) -> bool:
    """Due spazi sono compatibili per deduplica solo se uguali o se uno dei due è generico/vuoto.
    Due sale distinte dello stesso complesso (es. Sala CONFERENZE vs Saletta Bar) NON sono duplicati."""
    if not sa or not sb or sa == sb:
        return True
    for generic in ("centro sociale", "biblioteca"):
        if (sa == generic and sb.startswith(generic)) or (sb == generic and sa.startswith(generic)):
            return True
    return False


def _are_duplicate_events(ev_a: dict[str, Any], ev_b: dict[str, Any]) -> bool:
    """Riconosce eventi duplicati anche con piccole differenze di virgolette, accenti, refusi o orario."""
    if ev_a.get("startDate") != ev_b.get("startDate"):
        return False
    ta = _normalize_text_key(ev_a.get("title", ""))
    tb = _normalize_text_key(ev_b.get("title", ""))
    if not ta or not tb:
        return False
    sa = _normalize_space_key(ev_a.get("space", ""))
    sb = _normalize_space_key(ev_b.get("space", ""))
    if ta == tb:
        # Stesso giorno e stesso titolo normalizzato: duplicato salvo spazi chiaramente diversi ed entrambi valorizzati
        if _same_or_compatible_space(sa, sb):
            return True
    # Confronto parole significative / similarità se stessa sala (o stesso complesso, es. Centro Sociale)
    # e stesso orario (o uno dei due vuoto)
    if sa and sb and _same_or_compatible_space(sa, sb):
        t1, t2 = ev_a.get("startTime", ""), ev_b.get("startTime", "")
        if not t1 or not t2 or t1 == t2:
            if len(ta) >= 8 and len(tb) >= 8 and (ta in tb or tb in ta):
                return True
            wa = {w for w in ta.split() if len(w) >= 3}
            wb = {w for w in tb.split() if len(w) >= 3}
            if wa and wb:
                jaccard = len(wa & wb) / len(wa | wb)
                if jaccard >= 0.58:
                    return True
            if difflib.SequenceMatcher(None, ta, tb).ratio() >= 0.78:
                return True
            # Controllo incrociato titolo <-> descrizione (es. "Diario di viaggio" + sottotitolo nel file Comune vs titolo diretto in Excel)
            da = _normalize_text_key(ev_a.get("description", ""))
            db = _normalize_text_key(ev_b.get("description", ""))
            if len(ta) >= 10 and db and ta in db:
                return True
            if len(tb) >= 10 and da and tb in da:
                return True
    return False


def _event_richness_score(ev: dict[str, Any]) -> tuple[int, int, int, str]:
    """Sceglie quale copia tenere tra due duplicati (preferisce quella con più dettagli)."""
    filled = sum(1 for k in ("startTime", "endTime", "openingTime", "space", "backupSpace", "organizer", "serviceNote", "internalNotes") if ev.get(k))
    status_rank = 1 if ev.get("status") == "confermato" else 0
    return (filled, len(ev.get("description", "")), status_rank, ev.get("updatedAt", ""))


def find_duplicate_pairs(events: list[dict[str, Any]]) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    pairs: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for i in range(len(events)):
        for j in range(i + 1, len(events)):
            if _are_duplicate_events(events[i], events[j]):
                pairs.append((events[i], events[j]))
    return pairs


def cleanup_duplicates(root: Path, *, operator: dict[str, Any] | None = None) -> dict[str, Any]:
    """Unisce e rimuove i doppioni nella cartella eventi, mantenendo la versione più completa."""
    startup_safety.assert_version_compatible(root)
    if not check_folder_writable(root):
        raise PermissionError("Cartella calendario in sola lettura: non hai i permessi di modifica.")
    spaces = load_spaces(root)
    events = load_events(root, spaces)
    removed_ids: set[str] = set()
    merged_count = 0

    for i in range(len(events)):
        ev_a = events[i]
        if ev_a["id"] in removed_ids:
            continue
        for j in range(i + 1, len(events)):
            ev_b = events[j]
            if ev_b["id"] in removed_ids:
                continue
            if not _are_duplicate_events(ev_a, ev_b):
                continue
            keep, drop = (ev_a, ev_b) if _event_richness_score(ev_a) >= _event_richness_score(ev_b) else (ev_b, ev_a)
            # Copia eventuali campi utili presenti solo nella copia eliminata
            changed = False
            for field in ("startTime", "endTime", "openingTime", "space", "backupSpace", "organizer", "serviceNote", "internalNotes", "description"):
                if not keep.get(field) and drop.get(field):
                    keep[field] = drop[field]
                    changed = True
            if drop["endDate"] > keep["endDate"]:
                keep["endDate"] = drop["endDate"]
                changed = True
            if changed:
                now_iso = _now_iso()
                keep["updatedAt"] = now_iso
                audit_now = _build_operator_audit(operator, timestamp=now_iso)
                if audit_now is not None:
                    keep["updated_by"] = dict(audit_now)
                _atomic_write_json(_events_dir(root) / f"{keep['id']}.json", keep)
            target_drop = _events_dir(root) / f"{drop['id']}.json"
            target_drop.unlink(missing_ok=True)
            removed_ids.add(drop["id"])
            merged_count += 1
            if drop["id"] == ev_a["id"]:
                break

    if removed_ids:
        _touch_meta(root, exported=False)
    return {"removedCount": len(removed_ids), "mergedPairs": merged_count}


def normalize_all_event_texts(root: Path, *, operator: dict[str, Any] | None = None) -> int:
    """Rilegge, regolarizza (maiuscole/spazi/tag/ANC) e risalva tutti gli eventi esistenti."""
    startup_safety.assert_version_compatible(root)
    if not check_folder_writable(root):
        raise PermissionError("Cartella calendario in sola lettura: non hai i permessi di modifica.")
    e_dir = _events_dir(root)
    if not e_dir.is_dir():
        return 0
    spaces = load_spaces(root)
    updated = 0
    for path in sorted(e_dir.glob("*.json")):
        if path.name.startswith("."):
            continue
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            norm = normalize_event(raw, spaces)
            if norm != raw:
                now_iso = _now_iso()
                norm["updatedAt"] = now_iso
                audit_now = _build_operator_audit(operator, timestamp=now_iso)
                if audit_now is not None:
                    norm["updated_by"] = dict(audit_now)
                _atomic_write_json(path, norm)
                updated += 1
        except Exception:
            continue
    if updated:
        _touch_meta(root, exported=False)
    return updated


def clear_all_events(root: Path) -> int:
    """Elimina tutti i file evento JSON nella cartella calendario."""
    startup_safety.assert_version_compatible(root)
    if not check_folder_writable(root):
        raise PermissionError("Cartella calendario in sola lettura: non hai i permessi di modifica.")
    e_dir = _events_dir(root)
    if not e_dir.is_dir():
        return 0
    removed = 0
    for path in list(e_dir.glob("*.json")):
        if path.name.startswith("."):
            continue
        path.unlink(missing_ok=True)
        removed += 1
    if removed:
        _touch_meta(root, exported=False)
    return removed


def delete_event(root: Path, event_id: str) -> bool:
    startup_safety.assert_version_compatible(root)
    if not check_folder_writable(root):
        raise PermissionError("Cartella calendario in sola lettura: non hai i permessi di modifica.")
    safe_id = str(event_id or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{4,64}", safe_id):
        raise ValueError("Identificativo evento non valido")
    target = _events_dir(root) / f"{safe_id}.json"
    if not target.is_file():
        return False
    target.unlink()
    _touch_meta(root, exported=False)
    return True


def _iter_event_dates(ev: dict[str, Any]) -> list[str]:
    d0 = _parse_iso_date(ev["startDate"])
    d1 = _parse_iso_date(ev["endDate"])
    days: list[str] = []
    cur = d0
    # Limita a 366 giorni per evitare loop su dati anomali
    limit = 366
    while cur <= d1 and len(days) < limit:
        days.append(cur.isoformat())
        cur += dt.timedelta(days=1)
    return days


def _event_time_interval_for_day(ev: dict[str, Any], day_iso: str) -> tuple[int, int] | None:
    """Restituisce l'intervallo [start_min, end_min) per quel giorno, oppure None se chiuso."""
    if ev.get("extended"):
        sched = _normalize_schedule(ev.get("schedule"))
        if _schedule_has_any_hours(sched):
            d = _parse_iso_date(day_iso)
            if d.weekday() == 6 or is_italian_holiday(d):
                slot = sched["holiday"]
            elif d.weekday() == 5:
                slot = sched["saturday"]
            else:
                slot = sched["weekday"]
            s = _time_to_minutes(slot.get("start", ""))
            e = _time_to_minutes(slot.get("end", ""))
            if s is None and e is None:
                return None  # Chiuso in questo giorno!
            if s is not None and e is None:
                return (s, min(24 * 60, s + 90))
            if s is None and e is not None:
                return (max(0, e - 90), e)
            return (s, e) if e > s else (s, min(24 * 60, s + 90))
    s = _time_to_minutes(ev.get("startTime", ""))
    e = _time_to_minutes(ev.get("endTime", ""))
    if s is None and e is None:
        return (0, 24 * 60)
    if s is not None and e is None:
        return (s, min(24 * 60, s + 90))
    if s is None and e is not None:
        return (max(0, e - 90), e)
    if e <= s:
        return (s, min(24 * 60, s + 90))
    return (s, e)


def _spaces_conflict_key(name: str, spaces: list[dict[str, Any]]) -> str | None:
    raw = str(name or "").strip()
    if not raw:
        return None
    low = raw.lower()
    if any(tok in low for tok in ("da definire", "on line", "online", "piazza", "lungolago", "centro storico", "duomo", "giardino", "vie di")):
        return None
    sp = _find_space_meta(raw, spaces)
    if sp and not sp.get("checkConflicts", True):
        return None
    return sp["name"].lower() if sp else low


def detect_conflicts(events: list[dict[str, Any]], spaces: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    sp_list = spaces or DEFAULT_SPACES
    slots: dict[tuple[str, str], list[tuple[dict[str, Any], bool]]] = {}
    for ev in events:
        if ev.get("status") == "annullato" or ev.get("category") in ("chiusura", "festivita"):
            continue
        days = _iter_event_dates(ev)
        primary_key = _spaces_conflict_key(ev.get("space", ""), sp_list)
        if primary_key:
            for d in days:
                slots.setdefault((d, primary_key), []).append((ev, False))
        backup_key = _spaces_conflict_key(ev.get("backupSpace", ""), sp_list)
        if backup_key and backup_key != primary_key:
            for d in days:
                slots.setdefault((d, backup_key), []).append((ev, True))

    conflicts: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str, str]] = set()
    for (day, _space_key), entries in sorted(slots.items()):
        if len(entries) < 2:
            continue
        for i in range(len(entries)):
            ev_a, is_backup_a = entries[i]
            iv_a = _event_time_interval_for_day(ev_a, day)
            if iv_a is None:
                continue
            a0, a1 = iv_a
            for j in range(i + 1, len(entries)):
                ev_b, is_backup_b = entries[j]
                if ev_a["id"] == ev_b["id"]:
                    continue
                iv_b = _event_time_interval_for_day(ev_b, day)
                if iv_b is None:
                    continue
                b0, b1 = iv_b
                if a0 < b1 and b0 < a1:
                    pair = tuple(sorted((ev_a["id"], ev_b["id"])))
                    key = (day, pair[0], pair[1])
                    if key in seen_pairs:
                        continue
                    seen_pairs.add(key)
                    space_label = ev_a.get("backupSpace") if is_backup_a else ev_a.get("space")
                    severity = "warning" if (is_backup_a or is_backup_b) else "conflict"
                    is_dup = _are_duplicate_events(ev_a, ev_b)
                    conflicts.append({
                        "date": day,
                        "space": space_label or _space_key,
                        "severity": severity,
                        "isDuplicate": is_dup,
                        "eventIds": [ev_a["id"], ev_b["id"]],
                        "titles": [ev_a["title"], ev_b["title"]],
                        "times": [_format_event_time_label(ev_a), _format_event_time_label(ev_b)],
                        "message": (
                            f"{day} · {space_label}: "
                            + ("probabile doppione di " if is_dup else "possibile sovrapposizione tra ")
                            + f"«{ev_a['title']}»"
                            + ("" if is_dup else f" e «{ev_b['title']}»")
                            + (" (include sala di riserva pioggia)" if severity == "warning" else "")
                        ),
                    })
    return conflicts


def _safe_export_prefix(prefix: str) -> str:
    return re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", str(prefix or "Calendario_Eventi").strip()).strip(" .") or "Calendario_Eventi"


def _export_file_paths(root: Path, prefix: str) -> dict[str, Path]:
    safe_prefix = _safe_export_prefix(prefix)
    return {
        "xlsx": root / f"{safe_prefix}.xlsx",
        "docx": root / f"{safe_prefix}.docx",
        "pdf_internal": root / f"{safe_prefix}_uso_interno.pdf",
        "pdf_public": root / f"{safe_prefix}_pubblico.pdf",
        "pdf_anc": root / f"{safe_prefix}_ANC.pdf",
    }


def _year_export_file_paths(root: Path, prefix: str, year: int) -> dict[str, Path]:
    """Percorsi dei 5 file annuali, es. `2026/Calendario_Eventi_2026.xlsx`."""
    return _export_file_paths(root / str(int(year)), f"{_safe_export_prefix(prefix)}_{int(year)}")


def _add_months(d: dt.date, months: int) -> dt.date:
    total = d.year * 12 + (d.month - 1) + months
    y, m = total // 12, total % 12 + 1
    return dt.date(y, m, min(d.day, pycal.monthrange(y, m)[1]))


def rolling_export_window(today: dt.date | None = None) -> tuple[dt.date, dt.date]:
    """Finestra dei 5 file principali: da oggi ai successivi 6 mesi."""
    start = today or dt.date.today()
    return start, _add_months(start, ROLLING_EXPORT_MONTHS)


def _event_overlaps_range(ev: dict[str, Any], start: dt.date, end: dt.date) -> bool:
    """Vero se l'evento è attivo in almeno un giorno del periodo (inclusi quelli già iniziati e ancora in corso)."""
    s = str(ev.get("startDate") or "")
    e = str(ev.get("endDate") or s)
    return bool(s) and s <= end.isoformat() and e >= start.isoformat()


def _event_years(ev: dict[str, Any]) -> set[int]:
    try:
        y0 = _parse_iso_date(ev["startDate"]).year
        y1 = _parse_iso_date(ev.get("endDate") or ev["startDate"]).year
    except Exception:
        return set()
    return set(range(y0, max(y0, y1) + 1))


def event_years_by_ids(root: Path, ids: list[str]) -> set[int]:
    """Anni coinvolti dagli eventi indicati (da leggere PRIMA di modificarli/eliminarli)."""
    years: set[int] = set()
    e_dir = _events_dir(root)
    for raw_id in ids or []:
        safe_id = str(raw_id or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{4,64}", safe_id):
            continue
        path = e_dir / f"{safe_id}.json"
        if not path.is_file():
            continue
        try:
            years |= _event_years(json.loads(path.read_text(encoding="utf-8")))
        except Exception:
            continue
    return years


def _list_year_folders(root: Path) -> list[int]:
    years: list[int] = []
    if not root.is_dir():
        return years
    for child in root.iterdir():
        if child.is_dir() and re.fullmatch(r"(19|20|21)\d{2}", child.name):
            years.append(int(child.name))
    return sorted(years)


def _describe_year_exports(root: Path, prefix: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for year in _list_year_folders(root):
        files = []
        for fmt, p in _year_export_file_paths(root, prefix, year).items():
            if p.is_file():
                try:
                    st = p.stat()
                    mtime = dt.datetime.fromtimestamp(st.st_mtime).replace(microsecond=0).isoformat()
                    size = st.st_size
                except OSError:
                    mtime, size = "", 0
                files.append({"format": fmt, "filename": p.name, "path": str(p), "exists": True, "size": size, "updatedAt": mtime})
        if files:
            out.append({"year": year, "folder": str(root / str(year)), "files": files})
    return out


def _describe_export_files(root: Path, prefix: str) -> list[dict[str, Any]]:
    result = []
    for fmt, p in _export_file_paths(root, prefix).items():
        exists = p.is_file()
        mtime = ""
        size = 0
        if exists:
            try:
                st = p.stat()
                size = st.st_size
                mtime = dt.datetime.fromtimestamp(st.st_mtime).replace(microsecond=0).isoformat()
            except OSError:
                pass
        result.append({
            "format": fmt,
            "filename": p.name,
            "path": str(p),
            "exists": exists,
            "size": size,
            "updatedAt": mtime,
        })
    return result


def _sync_state_path() -> Path:
    return config_store.get_data_dir() / "calendar_sync_state.json"


def _root_sync_key(root: Path) -> str:
    try:
        return os.path.normcase(str(root.resolve()))
    except OSError:
        return os.path.normcase(str(root))


def _load_all_sync_states() -> dict[str, Any]:
    path = _sync_state_path()
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except Exception:
        return {}


def _load_local_sync_state(root: Path) -> dict[str, Any]:
    all_states = _load_all_sync_states()
    entry = all_states.get(_root_sync_key(root))
    return dict(entry) if isinstance(entry, dict) else {}


def _save_local_sync_state(root: Path, entry: dict[str, Any]) -> None:
    try:
        all_states = _load_all_sync_states()
        all_states[_root_sync_key(root)] = entry
        _atomic_write_json(_sync_state_path(), all_states)
    except OSError:
        pass


def compute_events_fingerprint(root: Path) -> str:
    """Impronta leggera basata su mtime_ns e size dei file .json in _dati_calendario/eventi/ e spazi.json."""
    entries: list[tuple[str, int, int]] = []
    e_dir = _events_dir(root)
    if e_dir.is_dir():
        try:
            with os.scandir(e_dir) as it:
                for de in it:
                    if not de.name.endswith(".json") or de.name.startswith("."):
                        continue
                    try:
                        st = de.stat()
                        entries.append((f"e/{de.name}", int(st.st_mtime_ns), int(st.st_size)))
                    except OSError:
                        continue
        except OSError:
            pass
    sp_path = _data_dir(root) / SPACES_FILE
    if sp_path.is_file():
        try:
            st = sp_path.stat()
            entries.append((SPACES_FILE, int(st.st_mtime_ns), int(st.st_size)))
        except OSError:
            pass
    entries.sort(key=lambda item: item[0])
    h = hashlib.sha256()
    for name, mtime_ns, size in entries:
        h.update(f"{name}:{mtime_ns}:{size}\n".encode("utf-8"))
    return h.hexdigest()


def _has_any_event_files(root: Path) -> bool:
    e_dir = _events_dir(root)
    if not e_dir.is_dir():
        return False
    try:
        with os.scandir(e_dir) as it:
            for de in it:
                if de.name.endswith(".json") and not de.name.startswith("."):
                    return True
    except OSError:
        return False
    return False


def _config_sync_signature(cfg: dict[str, Any]) -> str:
    parts = [
        str(cfg.get("filePrefix") or ""),
        str(cfg.get("docTitle") or ""),
        str(cfg.get("docSubtitle") or ""),
        str(cfg.get("docBanner") or ""),
        str(cfg.get("entityName") or ""),
        *(_norm_dir_str(str(cfg.get(target["cfgKey"]) or "")) for target in SECONDARY_SPACE_TARGETS),
    ]
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def get_calendar_state() -> dict[str, Any]:
    cfg = get_calendar_config()
    root_str = cfg["rootDir"]
    if not root_str:
        safety = startup_safety.run_startup_safety_checks(cfg, run_migration=False)
        return {
            "configured": False,
            "exists": False,
            "writable": False,
            "config": cfg,
            "dataDir": "",
            "events": [],
            "spaces": [dict(s) for s in DEFAULT_SPACES],
            "meta": {
                "entityName": cfg["entityName"],
                "title": cfg["docTitle"],
                "subtitle": cfg["docSubtitle"],
                "banner": cfg["docBanner"],
                "lastUpdated": "",
                "lastExported": "",
            },
            "conflicts": [],
            "duplicateCount": 0,
            "exportFiles": [],
            "trash": [],
            "lastBackupAt": "",
            "syncStatus": {"autoSynced": False, "reasons": [], "locked": [], "restoredSecondaryFiles": [], "lastSyncDate": ""},
            "operatorProfile": config_store.get_operator_profile(),
            "versionBlocked": bool(safety["versionPolicy"]["blocked"]),
            "versionPolicy": safety["versionPolicy"],
            "suspendedPaths": list(safety["paths"]["suspendedSyncTargets"]),
            "pathValidation": safety["paths"],
            "legacyResidues": safety["legacyResidues"],
            "migration": safety["migration"],
        }

    root = Path(root_str)
    exists = root.is_dir()
    writable = check_folder_writable(root) if exists else False
    safety = startup_safety.run_startup_safety_checks(cfg, run_migration=True)
    version_blocked = bool(safety["versionPolicy"]["blocked"])
    suspended_paths = list(safety["paths"]["suspendedSyncTargets"])
    db_ready = bool(exists and "root" not in suspended_paths and "database" not in suspended_paths)
    if db_ready and writable and not version_blocked:
        ensure_data_structure(root, cfg)
    spaces = load_spaces(root) if db_ready else [dict(s) for s in DEFAULT_SPACES]
    events = load_events(root, spaces) if db_ready else []
    meta = load_meta(root, cfg) if db_ready else {
        "entityName": cfg["entityName"],
        "title": cfg["docTitle"],
        "subtitle": cfg["docSubtitle"],
        "banner": cfg["docBanner"],
        "lastUpdated": "",
        "lastExported": "",
    }
    trash: list[dict[str, Any]] = []
    sync_status: dict[str, Any] = {
        "autoSynced": False,
        "reasons": [],
        "locked": [],
        "restoredSecondaryFiles": [],
        "lastSyncDate": "",
    }
    if db_ready and writable and not version_blocked:
        try:
            purge_expired_trash(root)
        except Exception:
            pass
        try:
            sync_status = sync_if_needed(root, cfg, events=events, spaces=spaces, meta=meta)
            if sync_status.get("autoSynced"):
                meta = load_meta(root, cfg)
        except Exception:
            pass
    if db_ready:
        try:
            trash = list_trash_snapshots(root)
        except Exception:
            trash = []
    conflicts = detect_conflicts(events, spaces)
    duplicate_count = len(find_duplicate_pairs(events))
    export_files = _describe_export_files(root, cfg["filePrefix"]) if db_ready else []
    year_exports = _describe_year_exports(root, cfg["filePrefix"]) if db_ready else []
    win_start, win_end = rolling_export_window()
    last_backup_at = str(trash[0].get("createdAt") or "") if trash else ""
    return {
        "configured": True,
        "exists": exists,
        "writable": writable,
        "config": cfg,
        "dataDir": str(_data_dir(root)),
        "events": events,
        "spaces": spaces,
        "meta": meta,
        "conflicts": conflicts,
        "duplicateCount": duplicate_count,
        "exportFiles": export_files,
        "yearExports": year_exports,
        "rollingWindow": {"start": win_start.isoformat(), "end": win_end.isoformat()},
        "trash": trash,
        "lastBackupAt": last_backup_at,
        "syncStatus": sync_status,
        "operatorProfile": config_store.get_operator_profile(),
        "versionBlocked": version_blocked,
        "versionPolicy": safety["versionPolicy"],
        "suspendedPaths": suspended_paths,
        "pathValidation": safety["paths"],
        "legacyResidues": safety["legacyResidues"],
        "migration": safety["migration"],
    }


# ---------------------------------------------------------------------------
# Export helpers (mesi, etichette, colori, stemma)
# ---------------------------------------------------------------------------

def _collect_months(events: list[dict[str, Any]]) -> list[tuple[int, int]]:
    months: set[tuple[int, int]] = set()
    for ev in events:
        if ev.get("status") == "annullato":
            continue
        d0 = _parse_iso_date(ev["startDate"])
        d1 = _parse_iso_date(ev["endDate"])
        y, m = d0.year, d0.month
        while (y, m) <= (d1.year, d1.month):
            months.add((y, m))
            m += 1
            if m > 12:
                m = 1
                y += 1
    if not months:
        today = dt.date.today()
        months.add((today.year, today.month))
    ordered = sorted(months)
    # Riempi eventuali mesi vuoti intermedi tra il primo e l'ultimo mese
    full: list[tuple[int, int]] = []
    y, m = ordered[0]
    end_y, end_m = ordered[-1]
    while (y, m) <= (end_y, end_m) and len(full) < 36:
        full.append((y, m))
        m += 1
        if m > 12:
            m = 1
            y += 1
    return full


def _events_by_day(events: list[dict[str, Any]], *, public_mode: bool = False) -> dict[str, list[dict[str, Any]]]:
    by_day: dict[str, list[dict[str, Any]]] = {}
    for ev in events:
        if ev.get("status") == "annullato":
            continue
        if public_mode and (
            ev.get("status") != "confermato"
            or ev.get("visibility") != "pubblico"
        ):
            continue
        if ev.get("extended"):
            # Gli eventi prolungati compaiono nella fascia mensile dedicata e come apertura/chiusura nei due giorni estremi
            by_day.setdefault(ev["startDate"], []).append({**ev, "_marker": "start"})
            if ev["endDate"] != ev["startDate"]:
                by_day.setdefault(ev["endDate"], []).append({**ev, "_marker": "end"})
            continue
        for day_iso in _iter_event_dates(ev):
            by_day.setdefault(day_iso, []).append(ev)
    for day_list in by_day.values():
        day_list.sort(key=lambda e: (e["startTime"] or "99:99", e["title"].lower()))
    return by_day


def _extended_events_for_month(events: list[dict[str, Any]], year: int, month: int, *, public_mode: bool = False) -> list[dict[str, Any]]:
    first_iso = dt.date(year, month, 1).isoformat()
    last_iso = dt.date(year, month, pycal.monthrange(year, month)[1]).isoformat()
    out: list[dict[str, Any]] = []
    for ev in events:
        if not ev.get("extended") or ev.get("status") == "annullato":
            continue
        if public_mode and (
            ev.get("status") != "confermato"
            or ev.get("visibility") != "pubblico"
        ):
            continue
        if ev["startDate"] <= last_iso and ev["endDate"] >= first_iso:
            out.append(ev)
    return out


def _format_event_time_label(ev: dict[str, Any]) -> str:
    if ev.get("extended"):
        sched_lbl = format_extended_schedule_summary(ev)
        if sched_lbl:
            return sched_lbl
    st = ev.get("startTime") or ""
    en = ev.get("endTime") or ""
    if st and en:
        return f"dalle {st} alle {en}"
    if st:
        return f"ore {st}"
    return ""


def _format_day_header_it(day_date: dt.date, ev: dict[str, Any]) -> str:
    wd = WEEKDAYS_FULL_IT[day_date.weekday()]
    month_l = MONTHS_IT_LOWER[day_date.month]
    if ev["startDate"] != ev["endDate"]:
        d0 = _parse_iso_date(ev["startDate"])
        d1 = _parse_iso_date(ev["endDate"])
        span = f"Dal {d0.day} {MONTHS_IT_LOWER[d0.month]} al {d1.day} {MONTHS_IT_LOWER[d1.month]} {d1.year}"
        t_lbl = _format_event_time_label(ev)
        return f"{span} | {t_lbl}" if t_lbl else span
    base = f"{wd} {day_date.day} {month_l} {day_date.year}"
    t_lbl = _format_event_time_label(ev)
    return f"{base} | {t_lbl}" if t_lbl else base


def _compute_subtitle(events: list[dict[str, Any]], meta: dict[str, Any]) -> str:
    if meta.get("subtitle"):
        return str(meta["subtitle"])
    months = _collect_months(events)
    years = sorted({y for y, _ in months})
    if not years:
        return str(dt.date.today().year)
    return str(years[0]) if len(years) == 1 else f"{years[0]} - {years[-1]}"


def _read_logo_bytes() -> bytes:
    if DEFAULT_LOGO_PATH.is_file():
        return DEFAULT_LOGO_PATH.read_bytes()
    return b""


def _format_time_col(ev: dict[str, Any]) -> tuple[str, str]:
    """Restituisce (orario principale 'Dalle ... alle ...', eventuale apertura/allestimento)."""
    if ev.get("extended"):
        sched_lbl = format_extended_schedule_summary(ev)
        return (sched_lbl or "Evento continuativo", ev.get("openingTime") or "")
    st = ev.get("startTime") or ""
    en = ev.get("endTime") or ""
    if st and en:
        primary = f"Dalle {st} alle {en}"
    elif st:
        primary = f"Dalle {st}"
    elif ev.get("category") in ("festivita", "mostra"):
        primary = "Tutto il giorno"
    else:
        primary = "—"
    return (primary, ev.get("openingTime") or "")


def _event_tag_pills(ev: dict[str, Any], *, public_mode: bool = False) -> list[tuple[str, str, str]]:
    """Restituisce lista di (etichetta, bg_hex, fg_hex) per la colonna Tag."""
    pills: list[tuple[str, str, str]] = []
    cat = ev.get("category", "evento")
    cat_lbl = CATEGORY_SHORT_LABELS.get(cat, cat)
    if cat == "matrimonio":
        pills.append((cat_lbl, "E2E8F0", "0F172A"))
    elif cat == "chiusura":
        pills.append((cat_lbl, "FEE2E2", "991B1B"))
    elif cat == "festivita":
        pills.append((cat_lbl, "FEF3C7", "92400E"))
    else:
        pills.append((cat_lbl, "DBEAFE", "1E3A8A"))

    nat = ev.get("nature", "comunale")
    nat_lbl = NATURE_SHORT_LABELS.get(nat, nat)
    if not public_mode or nat in ("comunale", "patrocinata"):
        pills.append((nat_lbl, "F1F5F9", "1E293B"))

    if not public_mode and ev.get("visibility") == "privato":
        pills.append(("Privato", "FEE2E2", "991B1B"))

    for t in ev.get("tags") or []:
        pills.append((f"#{t}", "CCFBF1", "115E59"))
    return pills


def _event_anc_info(ev: dict[str, Any]) -> tuple[bool, str]:
    if ev.get("ancRequested"):
        note = (ev.get("ancNotes") or ev.get("serviceNote") or "").strip()
        if note.upper() == "ANC":
            note = ""
        return (True, note)
    return (False, "")


def _event_notes_items(ev: dict[str, Any]) -> list[tuple[str, bool]]:
    """Restituisce lista di (testo, is_alert) per la colonna Note."""
    items: list[tuple[str, bool]] = []
    if ev.get("status") == "da_confermare":
        items.append(("DA CONFERMARE", True))
    if ev.get("internalNotes"):
        items.append((str(ev["internalNotes"]).strip(), False))
    if not ev.get("ancRequested") and ev.get("serviceNote"):
        items.append((str(ev["serviceNote"]).strip(), False))
    return items


# ---------------------------------------------------------------------------
# 1. Generatore DOCX nativo (OOXML puro, A4 orizzontale ad alta leggibilità)
# ---------------------------------------------------------------------------

def _docx_run(
    text: str,
    *,
    bold: bool = False,
    italic: bool = False,
    color: str = "0F172A",
    size_pt: float = 10.5,
    shd_fill: str | None = None,
) -> str:
    sz = int(round(size_pt * 2))
    rpr = [
        '<w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/>',
        f'<w:color w:val="{color.lstrip("#")}"/>',
        f'<w:sz w:val="{sz}"/><w:szCs w:val="{sz}"/>',
    ]
    if bold:
        rpr.append("<w:b/>")
    if italic:
        rpr.append("<w:i/>")
    if shd_fill:
        rpr.append(f'<w:shd w:val="clear" w:color="auto" w:fill="{shd_fill.lstrip("#")}"/>')
    safe = xml_escape(text or "")
    return f'<w:r><w:rPr>{"".join(rpr)}</w:rPr><w:t xml:space="preserve">{safe}</w:t></w:r>'


def _docx_para(
    runs: list[str],
    *,
    align: str | None = None,
    space_before: int = 0,
    space_after: int = 40,
    page_break_before: bool = False,
) -> str:
    ppr = [f'<w:spacing w:before="{space_before}" w:after="{space_after}" w:line="252" w:lineRule="auto"/>']
    if align:
        ppr.append(f'<w:jc w:val="{align}"/>')
    if page_break_before:
        ppr.append("<w:pageBreakBefore/>")
    return f'<w:p><w:pPr>{"".join(ppr)}</w:pPr>{"".join(runs)}</w:p>'


def _docx_cell(
    paragraphs: list[str],
    width_twips: int,
    *,
    fill: str | None = None,
    grid_span: int = 1,
    v_align: str = "top",
) -> str:
    tcpr = [f'<w:tcW w:w="{width_twips}" w:type="dxa"/>']
    if grid_span > 1:
        tcpr.append(f'<w:gridSpan w:val="{grid_span}"/>')
    if fill:
        tcpr.append(f'<w:shd w:val="clear" w:color="auto" w:fill="{fill.lstrip("#")}"/>')
    tcpr.append(f'<w:vAlign w:val="{v_align}"/>')
    tcpr.append(
        '<w:tcMar><w:top w:w="90" w:type="dxa"/><w:bottom w:w="90" w:type="dxa"/>'
        '<w:left w:w="110" w:type="dxa"/><w:right w:w="110" w:type="dxa"/></w:tcMar>'
    )
    body = "".join(paragraphs) if paragraphs else _docx_para([], space_after=0)
    return f'<w:tc><w:tcPr>{"".join(tcpr)}</w:tcPr>{body}</w:tc>'


def build_docx_bytes(
    events: list[dict[str, Any]],
    spaces: list[dict[str, Any]],
    meta: dict[str, Any],
    *,
    public_mode: bool = False,
) -> bytes:
    logo_bytes = _read_logo_bytes()
    has_logo = bool(logo_bytes)
    subtitle = _compute_subtitle(events, meta)
    entity = str(meta.get("entityName") or "Città di Salò")
    title = str(meta.get("title") or "CALENDARIO EVENTI")
    banner = "" if public_mode else str(meta.get("banner") or "BOZZA INTERNA UFFICIO – non divulgare")
    updated_str = dt.datetime.now().strftime("%d/%m/%Y %H:%M")

    body_parts: list[str] = []

    # --- Copertina (A4 Orizzontale) ---
    if has_logo:
        cx, cy = 1220000, 1340000
        drawing = (
            "<w:r><w:drawing>"
            '<wp:inline distT="0" distB="0" distL="0" distR="0">'
            f'<wp:extent cx="{cx}" cy="{cy}"/>'
            '<wp:docPr id="1" name="Stemma"/>'
            '<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
            '<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
            '<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
            '<pic:nvPicPr><pic:cNvPr id="0" name="comune_salo_logo.png"/><pic:cNvPicPr/></pic:nvPicPr>'
            '<pic:blipFill><a:blip r:embed="rIdLogo"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
            f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
            '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>'
            "</pic:pic></a:graphicData></a:graphic>"
            "</wp:inline></w:drawing></w:r>"
        )
        body_parts.append(_docx_para([drawing], align="center", space_before=360, space_after=180))
    else:
        body_parts.append(_docx_para([], space_before=600, space_after=160))

    body_parts.append(_docx_para([_docx_run(entity, bold=True, size_pt=18, color="0F172A")], align="center", space_after=300))
    body_parts.append(_docx_para([_docx_run(title, bold=True, size_pt=28, color="1E4E79")], align="center", space_after=120))
    body_parts.append(_docx_para([_docx_run(subtitle, bold=True, size_pt=24, color="3B72B5")], align="center", space_after=560))
    if banner:
        body_parts.append(_docx_para([_docx_run(f" {banner} ", bold=True, size_pt=13, color="0F172A", shd_fill="FFFF00")], align="center", space_after=520))
    body_parts.append(_docx_para([_docx_run(f"ULTIMO AGGIORNAMENTO {updated_str}", bold=True, size_pt=11, color="334155")], align="right", space_before=360, space_after=100))

    # --- Tabelle mensili (A4 Orizzontale: 16838 - 1300 = 15538 twips) ---
    months = _collect_months(events)
    by_day = _events_by_day(events, public_mode=public_mode)
    if public_mode:
        col_widths = [1900, 2300, 8438, 2900]
        col_headers = ["DATA", "ORARIO (DALLE – ALLE)", "EVENTO, DESCRIZIONE E LUOGO", "TAG"]
    else:
        col_widths = [1650, 1950, 5938, 2050, 1950, 2000]
        col_headers = ["DATA", "ORARIO (DALLE – ALLE)", "EVENTO, DESCRIZIONE E LUOGO", "TAG", "ANC", "NOTE"]
    total_w = sum(col_widths)
    num_cols = len(col_widths)

    for idx_m, (year, month) in enumerate(months):
        month_label = f"{MONTHS_IT[month]} {year}"
        month_short = MONTHS_SHORT_IT[month]
        if idx_m == 0:
            body_parts.append(_docx_para([], page_break_before=True, space_after=0))
        else:
            body_parts.append(_docx_para([], space_before=240, space_after=60))

        rows_xml: list[str] = []
        # Intestazione mese + intestazione colonne (ripetute ad ogni cambio pagina)
        hdr_p = _docx_para([_docx_run(month_label, bold=True, size_pt=14, color="1E3A8A")], space_after=0)
        rows_xml.append(
            "<w:tr><w:trPr><w:tblHeader/></w:trPr>"
            + _docx_cell([hdr_p], total_w, fill="F7EBD2", grid_span=num_cols)
            + "</w:tr>"
        )
        col_hdr_cells = "".join(
            _docx_cell(
                [_docx_para([_docx_run(h_lbl, bold=True, size_pt=10.5, color="FFFFFF")], space_after=0)],
                col_widths[i],
                fill="1E3A8A",
            )
            for i, h_lbl in enumerate(col_headers)
        )
        rows_xml.append(f"<w:tr><w:trPr><w:tblHeader/></w:trPr>{col_hdr_cells}</w:tr>")

        ext_month = _extended_events_for_month(events, year, month, public_mode=public_mode)
        if ext_month:
            ext_paras = [
                _docx_para([_docx_run("EVENTI PROLUNGATI / CONTINUATIVI ATTIVI NEL MESE", bold=True, size_pt=10.5, color="1E3A8A")], space_after=40)
            ]
            for ext_ev in ext_month:
                d0 = _parse_iso_date(ext_ev["startDate"])
                d1 = _parse_iso_date(ext_ev["endDate"])
                span_txt = f"dal {d0.strftime('%d/%m/%Y')} al {d1.strftime('%d/%m/%Y')}"
                sched_txt = format_extended_schedule_summary(ext_ev)
                runs = [
                    _docx_run(f"• {ext_ev['title']} ", bold=True, size_pt=11, color="B91C1C" if ext_ev.get("status") == "da_confermare" else "0F172A"),
                    _docx_run(f"({span_txt})", bold=True, size_pt=10, color="334155"),
                ]
                if ext_ev.get("space"):
                    runs.append(_docx_run(f" · {ext_ev['space']}", bold=True, size_pt=10, color="0F172A"))
                if sched_txt:
                    runs.append(_docx_run(f" — {sched_txt}", size_pt=10, color="1E293B"))
                ext_paras.append(_docx_para(runs, space_after=30))
            rows_xml.append("<w:tr>" + _docx_cell(ext_paras, total_w, fill="EFF6FF", grid_span=num_cols) + "</w:tr>")

        days_in_month = pycal.monthrange(year, month)[1]
        for day_num in range(1, days_in_month + 1):
            cur_date = dt.date(year, month, day_num)
            day_iso = cur_date.isoformat()
            wd_full = WEEKDAYS_FULL_IT[cur_date.weekday()]
            day_events = by_day.get(day_iso, [])
            is_sunday = cur_date.weekday() == 6

            if not day_events:
                if public_mode:
                    continue
                row_fill = "F8FAFC" if is_sunday else None
                c_date_empty = [
                    _docx_para(
                        [
                            _docx_run(f"{month_short} {year} · ", size_pt=8.5, color="64748B"),
                            _docx_run(f"{wd_full} ", bold=is_sunday, size_pt=9.5, color="B91C1C" if is_sunday else "475569"),
                            _docx_run(str(day_num), bold=True, size_pt=11, color="B91C1C" if is_sunday else "334155"),
                        ],
                        space_after=0,
                    )
                ]
                empty_cells = _docx_cell(c_date_empty, col_widths[0], fill=row_fill)
                for ci in range(1, num_cols):
                    empty_cells += _docx_cell([_docx_para([], space_after=0)], col_widths[ci], fill=row_fill)
                rows_xml.append(f"<w:tr><w:trPr><w:cantSplit/></w:trPr>{empty_cells}</w:tr>")
                continue

            for ev in day_events:
                is_draft = ev.get("status") == "da_confermare"
                is_holiday = ev.get("category") == "festivita"
                txt_col = "B91C1C" if is_draft else "0F172A"
                row_fill = "E5E7EB" if is_holiday else ("FEF2F2" if is_draft else ("F8FAFC" if is_sunday else None))

                # Col 1: Mese, giorno settimana, numero del giorno
                day_num_col = "B91C1C" if (is_sunday or is_holiday) else "0F172A"
                c_date = [
                    _docx_para([_docx_run(f"{month_short} {year}", bold=True, size_pt=9, color="475569")], space_after=10),
                    _docx_para([_docx_run(wd_full, bold=True, size_pt=10.5, color="B91C1C" if is_sunday else "1E293B")], space_after=10),
                    _docx_para([_docx_run(str(day_num), bold=True, size_pt=16, color=day_num_col)], space_after=0),
                ]

                # Col 2: Orario (dalle - alle)
                main_time, opening_time = _format_time_col(ev)
                c_time = [_docx_para([_docx_run(main_time, bold=True, size_pt=11, color=txt_col)], space_after=20 if opening_time else 0)]
                if opening_time:
                    c_time.append(_docx_para([_docx_run(opening_time, size_pt=9.5, color="334155")], space_after=0))

                # Col 3: Nome evento, descrizione e luogo
                c_ev: list[str] = []
                if ev.get("_marker") == "start":
                    c_ev.append(_docx_para([_docx_run(f" APERTURA: {ev['title']} ", bold=True, size_pt=12, color="FFFFFF", shd_fill="147B73")], space_after=30))
                elif ev.get("_marker") == "end":
                    c_ev.append(_docx_para([_docx_run(f" CHIUSURA: {ev['title']} ", bold=True, size_pt=12, color="FFFFFF", shd_fill="DC2626")], space_after=30))
                elif ev.get("category") == "chiusura":
                    c_ev.append(_docx_para([_docx_run(f" {ev['title'].upper()} ", bold=True, size_pt=11.5, color="FFFFFF", shd_fill="DC2626")], space_after=30))
                elif ev.get("category") == "festivita":
                    c_ev.append(_docx_para([_docx_run(ev["title"].upper(), bold=True, size_pt=12, color="0F172A")], space_after=20))
                elif ev.get("category") == "matrimonio":
                    runs_w = [_docx_run(" MATRIMONIO ", bold=True, size_pt=11, color="0F172A", shd_fill="CBD5E1")]
                    if ev["title"].strip().lower() != "matrimonio":
                        runs_w.append(_docx_run(f"  {ev['title']}", bold=True, size_pt=11.5, color=txt_col))
                    c_ev.append(_docx_para(runs_w, space_after=30))
                else:
                    c_ev.append(_docx_para([_docx_run(ev["title"], bold=True, size_pt=12, color=txt_col)], space_after=30))

                if ev["startDate"] != ev["endDate"]:
                    d0 = _parse_iso_date(ev["startDate"])
                    d1 = _parse_iso_date(ev["endDate"])
                    span_lbl = f"Dal {d0.day} {MONTHS_IT_LOWER[d0.month]} al {d1.day} {MONTHS_IT_LOWER[d1.month]} {d1.year}"
                    c_ev.append(_docx_para([_docx_run(span_lbl, bold=True, size_pt=9.5, color="1E4E79")], space_after=20))
                if ev.get("description"):
                    c_ev.append(_docx_para([_docx_run(ev["description"], size_pt=10.5, color=txt_col)], space_after=25))
                if ev.get("organizer"):
                    c_ev.append(_docx_para([_docx_run(ev["organizer"], italic=True, size_pt=10, color="334155")], space_after=25))

                if ev.get("space"):
                    bg = _normalize_hex_color(ev.get("spaceColor", "#e2e8f0")).lstrip("#").upper()
                    fg = _contrast_text_color("#" + bg).lstrip("#").upper()
                    c_ev.append(
                        _docx_para(
                            [
                                _docx_run("Luogo: ", bold=True, size_pt=10, color="475569"),
                                _docx_run(f" {ev['space']} ", bold=True, size_pt=10.5, color=fg, shd_fill=bg),
                            ],
                            space_after=20 if ev.get("backupSpace") else 0,
                        )
                    )
                if ev.get("backupSpace"):
                    c_ev.append(
                        _docx_para(
                            [
                                _docx_run("Pioggia: ", bold=True, size_pt=9.5, color="334155"),
                                _docx_run(f" {ev['backupSpace']} ", bold=True, size_pt=10, color="0B2E13", shd_fill="00E600"),
                            ],
                            space_after=0,
                        )
                    )

                # Col 4: Tag
                pills = _event_tag_pills(ev, public_mode=public_mode)
                c_tags = [
                    _docx_para([_docx_run(f" {lbl} ", bold=True, size_pt=9.5, color=fg_h, shd_fill=bg_h)], space_after=30)
                    for lbl, bg_h, fg_h in pills
                ]

                row_cells = (
                    _docx_cell(c_date, col_widths[0], fill=row_fill)
                    + _docx_cell(c_time, col_widths[1], fill=row_fill)
                    + _docx_cell(c_ev, col_widths[2], fill=row_fill)
                    + _docx_cell(c_tags, col_widths[3], fill=row_fill)
                )

                if not public_mode:
                    # Col 5: ANC
                    anc_req, anc_note = _event_anc_info(ev)
                    c_anc: list[str] = []
                    if anc_req:
                        c_anc.append(_docx_para([_docx_run(" ANC ", bold=True, size_pt=10, color="FFFFFF", shd_fill="1E3A8A")], space_after=25 if anc_note else 0))
                        if anc_note:
                            c_anc.append(_docx_para([_docx_run(anc_note, bold=True, size_pt=10, color="1E3A8A")], space_after=0))
                    # Col 6: Note
                    c_notes: list[str] = []
                    for n_txt, is_alert in _event_notes_items(ev):
                        if is_alert:
                            c_notes.append(_docx_para([_docx_run(f" {n_txt} ", bold=True, size_pt=10, color="FFFFFF", shd_fill="DC2626")], space_after=25))
                        else:
                            c_notes.append(_docx_para([_docx_run(n_txt, size_pt=10, color="1E293B")], space_after=20))

                    row_cells += _docx_cell(c_anc, col_widths[4], fill=row_fill) + _docx_cell(c_notes, col_widths[5], fill=row_fill)

                rows_xml.append(f"<w:tr><w:trPr><w:cantSplit/></w:trPr>{row_cells}</w:tr>")

        tbl_grid = "".join(f'<w:gridCol w:w="{w}"/>' for w in col_widths)
        tbl_xml = (
            "<w:tbl>"
            "<w:tblPr>"
            f'<w:tblW w:w="{total_w}" w:type="dxa"/>'
            "<w:tblBorders>"
            '<w:top w:val="single" w:sz="6" w:space="0" w:color="94A3B8"/>'
            '<w:left w:val="single" w:sz="6" w:space="0" w:color="94A3B8"/>'
            '<w:bottom w:val="single" w:sz="6" w:space="0" w:color="94A3B8"/>'
            '<w:right w:val="single" w:sz="6" w:space="0" w:color="94A3B8"/>'
            '<w:insideH w:val="single" w:sz="6" w:space="0" w:color="CBD5E1"/>'
            '<w:insideV w:val="single" w:sz="6" w:space="0" w:color="CBD5E1"/>'
            "</w:tblBorders>"
            "</w:tblPr>"
            f"<w:tblGrid>{tbl_grid}</w:tblGrid>"
            + "".join(rows_xml)
            + "</w:tbl>"
        )
        body_parts.append(tbl_xml)

    document_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing">'
        "<w:body>"
        + "".join(body_parts)
        + '<w:sectPr><w:pgSz w:w="16838" w:h="11906" w:orient="landscape"/>'
        '<w:pgMar w:top="650" w:right="650" w:bottom="650" w:left="650" w:header="400" w:footer="400" w:gutter="0"/>'
        "</w:sectPr></w:body></w:document>"
    )

    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Default Extension="png" ContentType="image/png"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        "</Types>"
    )
    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        "</Relationships>"
    )
    doc_rels_items = ""
    if has_logo:
        doc_rels_items = (
            '<Relationship Id="rIdLogo" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" '
            'Target="media/comune_salo_logo.png"/>'
        )
    doc_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{doc_rels_items}</Relationships>'
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types.encode("utf-8"))
        zf.writestr("_rels/.rels", root_rels.encode("utf-8"))
        zf.writestr("word/document.xml", document_xml.encode("utf-8"))
        zf.writestr("word/_rels/document.xml.rels", doc_rels.encode("utf-8"))
        if has_logo:
            zf.writestr("word/media/comune_salo_logo.png", logo_bytes)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 2. Generatore Excel (.xlsx) con openpyxl (ordine colonne e alta leggibilità)
# ---------------------------------------------------------------------------

def build_xlsx_bytes(
    events: list[dict[str, Any]],
    spaces: list[dict[str, Any]],
    meta: dict[str, Any],
) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Calendario Eventi"
    ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0

    thin = Side(border_style="thin", color="94A3B8")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    headers = [
        "Mese",
        "Giorno settimana",
        "Numero giorno",
        "Data inizio",
        "Data fine",
        "Orario (dalle - alle)",
        "Apertura / Allestimento",
        "Evento",
        "Descrizione",
        "Luogo / Spazio",
        "Piano B (pioggia)",
        "Tag",
        "Tipologia",
        "Inquadramento",
        "Visibilità",
        "ANC",
        "Stato",
        "Organizzatore / Ufficio",
        "Note",
    ]
    ws.append(headers)

    header_fill = PatternFill("solid", fgColor="1E3A8A")
    header_font = Font(name="Calibri", size=12, bold=True, color="FFFFFF")
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border
    ws.row_dimensions[1].height = 30

    active_events = [e for e in events if e.get("status") != "annullato"]
    for row_idx, ev in enumerate(active_events, start=2):
        d0 = _parse_iso_date(ev["startDate"])
        month_lbl = f"{MONTHS_IT[d0.month]} {d0.year}"
        wd_lbl = WEEKDAYS_FULL_IT[d0.weekday()]
        main_time, opening_time = _format_time_col(ev)
        anc_req, anc_note = _event_anc_info(ev)
        anc_cell_val = (f"Sì — {anc_note}" if anc_note else "Sì") if anc_req else ""
        tags_lbl = ", ".join(f"#{t}" for t in (ev.get("tags") or []))
        notes_parts = [txt for txt, is_al in _event_notes_items(ev) if not is_al]

        row_vals = [
            month_lbl,
            wd_lbl,
            d0.day,
            ev["startDate"],
            ev["endDate"],
            main_time,
            opening_time,
            ev["title"],
            ev.get("description", ""),
            ev.get("space", ""),
            ev.get("backupSpace", ""),
            tags_lbl,
            CATEGORY_LABELS.get(ev.get("category", "evento"), ev.get("category", "")),
            NATURE_LABELS.get(ev.get("nature", "comunale"), ev.get("nature", "")),
            VISIBILITY_LABELS.get(ev.get("visibility", "pubblico"), ev.get("visibility", "")),
            anc_cell_val,
            STATUS_LABELS.get(ev.get("status", "confermato"), ev.get("status", "")),
            ev.get("organizer", ""),
            " · ".join(notes_parts),
        ]
        ws.append(row_vals)
        is_draft = ev.get("status") == "da_confermare"
        base_font = Font(name="Calibri", size=11, color="B91C1C" if is_draft else "0F172A")
        bold_font = Font(name="Calibri", size=11.5, bold=True, color="B91C1C" if is_draft else "0F172A")
        for col_idx in range(1, len(headers) + 1):
            c = ws.cell(row=row_idx, column=col_idx)
            c.font = bold_font if col_idx in (3, 6, 8) else base_font
            c.alignment = Alignment(
                horizontal="center" if col_idx == 3 else "left",
                vertical="top",
                wrap_text=True,
            )
            c.border = border
            if is_draft:
                c.fill = PatternFill("solid", fgColor="FEF2F2")
            elif ev.get("category") == "matrimonio":
                c.fill = PatternFill("solid", fgColor="F1F5F9")
            elif ev.get("category") == "festivita":
                c.fill = PatternFill("solid", fgColor="E5E7EB")

        # Colora la cella dello spazio (colonna 10)
        if ev.get("space"):
            bg = _normalize_hex_color(ev.get("spaceColor", "#e2e8f0")).lstrip("#").upper()
            fg = _contrast_text_color("#" + bg).lstrip("#").upper()
            sp_cell = ws.cell(row=row_idx, column=10)
            sp_cell.fill = PatternFill("solid", fgColor=bg)
            sp_cell.font = Font(name="Calibri", size=11, bold=True, color=fg)

        # Evidenzia cella ANC (colonna 16)
        if anc_req:
            anc_cell = ws.cell(row=row_idx, column=16)
            anc_cell.fill = PatternFill("solid", fgColor="DBEAFE")
            anc_cell.font = Font(name="Calibri", size=11, bold=True, color="1E3A8A")

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{max(1, len(active_events) + 1)}"

    widths = [17, 15, 11, 13, 13, 24, 22, 36, 44, 26, 22, 22, 22, 22, 16, 26, 16, 24, 28]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w

    # --- Foglio 2: Riepilogo ---
    ws2 = wb.create_sheet("Riepilogo")
    ws2.append([f"{meta.get('entityName', 'Città di Salò')} — {meta.get('title', 'CALENDARIO EVENTI')} {_compute_subtitle(events, meta)}"])
    ws2["A1"].font = Font(name="Calibri", size=15, bold=True, color="1E3A8A")
    ws2.append([f"Ultimo aggiornamento: {dt.datetime.now().strftime('%d/%m/%Y %H:%M')}"])
    ws2["A2"].font = Font(name="Calibri", size=11, color="334155")
    ws2.append([])

    conflicts = detect_conflicts(events, spaces)
    ws2.append(["Indicatore", "Valore"])
    for col in (1, 2):
        ws2.cell(row=4, column=col).fill = header_fill
        ws2.cell(row=4, column=col).font = header_font
    summary_rows = [
        ("Totale eventi attivi", len(active_events)),
        ("Eventi confermati", sum(1 for e in active_events if e.get("status") == "confermato")),
        ("Eventi da confermare", sum(1 for e in active_events if e.get("status") == "da_confermare")),
        ("Matrimoni civili", sum(1 for e in active_events if e.get("category") == "matrimonio")),
        ("Eventi con richiesta ANC", sum(1 for e in active_events if e.get("ancRequested"))),
        ("Sovrapposizioni sale rilevate", len(conflicts)),
    ]
    for k, v in summary_rows:
        ws2.append([k, v])
        ws2.cell(row=ws2.max_row, column=1).font = Font(name="Calibri", size=11)
        ws2.cell(row=ws2.max_row, column=2).font = Font(name="Calibri", size=11, bold=True)

    ws2.append([])
    ws2.append(["Spazio", "Numero eventi"])
    sp_hdr_row = ws2.max_row
    for col in (1, 2):
        ws2.cell(row=sp_hdr_row, column=col).fill = header_fill
        ws2.cell(row=sp_hdr_row, column=col).font = header_font
    by_space: dict[str, int] = {}
    for ev in active_events:
        k = ev.get("space") or "(Non specificato)"
        by_space[k] = by_space.get(k, 0) + 1
    for sp_name, cnt in sorted(by_space.items(), key=lambda x: (-x[1], x[0].lower())):
        ws2.append([sp_name, cnt])
        ws2.cell(row=ws2.max_row, column=1).font = Font(name="Calibri", size=11)
        ws2.cell(row=ws2.max_row, column=2).font = Font(name="Calibri", size=11, bold=True)

    ws2.column_dimensions["A"].width = 44
    ws2.column_dimensions["B"].width = 18

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 3. Generatore PDF istituzionale con PyMuPDF Story (A4 Orizzontale alta leggibilità)
# ---------------------------------------------------------------------------

def build_pdf_bytes(
    events: list[dict[str, Any]],
    spaces: list[dict[str, Any]],
    meta: dict[str, Any],
    *,
    public_mode: bool = False,
) -> bytes:
    logo_bytes = _read_logo_bytes()
    logo_b64 = base64.b64encode(logo_bytes).decode("ascii") if logo_bytes else ""
    entity = html.escape(str(meta.get("entityName") or "Città di Salò"))
    title = html.escape(str(meta.get("title") or "CALENDARIO EVENTI"))
    subtitle = html.escape(_compute_subtitle(events, meta))
    banner = "" if public_mode else html.escape(str(meta.get("banner") or "BOZZA INTERNA UFFICIO – non divulgare"))
    updated_str = dt.datetime.now().strftime("%d/%m/%Y %H:%M")

    months = _collect_months(events)
    by_day = _events_by_day(events, public_mode=public_mode)
    num_cols = 4 if public_mode else 6

    cover_html = [
        '<div class="cover">',
        f'<img class="logo" src="data:image/png;base64,{logo_b64}" />' if logo_b64 else "",
        f'<div class="entity">{entity}</div>',
        f'<div class="doc-title">{title}</div>',
        f'<div class="doc-sub">{subtitle}</div>',
        f'<div class="draft-banner"><span>{banner}</span></div>' if banner else "",
        f'<div class="updated">ULTIMO AGGIORNAMENTO {updated_str}</div>',
        "</div>",
    ]

    if public_mode:
        colgroup_html = ""
        col_headers_html = (
            '<tr class="col-hdr">'
            '<th width="86" style="width:86pt">DATA</th>'
            '<th width="112" style="width:112pt">ORARIO (DALLE – ALLE)</th>'
            '<th width="384" style="width:384pt">EVENTO, DESCRIZIONE E LUOGO</th>'
            '<th width="128" style="width:128pt">TAG</th>'
            "</tr>"
        )
    else:
        colgroup_html = ""
        col_headers_html = (
            '<tr class="col-hdr">'
            '<th width="72" style="width:72pt">DATA</th>'
            '<th width="90" style="width:90pt">ORARIO (DALLE – ALLE)</th>'
            '<th width="268" style="width:268pt">EVENTO, DESCRIZIONE E LUOGO</th>'
            '<th width="86" style="width:86pt">TAG</th>'
            '<th width="92" style="width:92pt">ANC</th>'
            '<th width="92" style="width:92pt">NOTE</th>'
            "</tr>"
        )

    tables_html: list[str] = []
    for year, month in months:
        month_label = f"{MONTHS_IT[month]} {year}"
        month_short = MONTHS_SHORT_IT[month]
        rows: list[str] = []
        ext_month = _extended_events_for_month(events, year, month, public_mode=public_mode)
        if ext_month:
            ext_items: list[str] = []
            for ext_ev in ext_month:
                d0 = _parse_iso_date(ext_ev["startDate"])
                d1 = _parse_iso_date(ext_ev["endDate"])
                sched_txt = format_extended_schedule_summary(ext_ev)
                cls = "ext-item draft" if ext_ev.get("status") == "da_confermare" else "ext-item"
                ext_items.append(
                    f'<div class="{cls}"><b>{html.escape(ext_ev["title"])}</b> '
                    f'({d0.strftime("%d/%m/%Y")} – {d1.strftime("%d/%m/%Y")})'
                    + (f' · <b>{html.escape(ext_ev["space"])}</b>' if ext_ev.get("space") else "")
                    + (f' — {html.escape(sched_txt)}' if sched_txt else "")
                    + "</div>"
                )
            rows.append(
                f'<tr class="ext-row"><td colspan="{num_cols}">'
                f'<div class="ext-title">EVENTI PROLUNGATI / CONTINUATIVI ATTIVI NEL MESE</div>'
                f'{"".join(ext_items)}</td></tr>'
            )

        days_in_month = pycal.monthrange(year, month)[1]
        for day_num in range(1, days_in_month + 1):
            cur_date = dt.date(year, month, day_num)
            day_iso = cur_date.isoformat()
            wd_full = WEEKDAYS_FULL_IT[cur_date.weekday()]
            day_events = by_day.get(day_iso, [])
            is_sunday = cur_date.weekday() == 6

            if not day_events:
                if public_mode:
                    continue
                row_cls = "empty-day sunday" if is_sunday else "empty-day"
                empty_tds = "".join("<td></td>" for _ in range(num_cols - 1))
                rows.append(
                    f'<tr class="{row_cls}">'
                    f'<td class="c-date-empty"><span class="dm-sm">{month_short} {year}</span> · '
                    f'<span class="wd-sm{" sun-txt" if is_sunday else ""}">{wd_full}</span> '
                    f'<b class="dn-sm{" sun-txt" if is_sunday else ""}">{day_num}</b></td>'
                    f"{empty_tds}</tr>"
                )
                continue

            for ev in day_events:
                is_draft = ev.get("status") == "da_confermare"
                is_holiday = ev.get("category") == "festivita"
                row_cls = "holiday" if is_holiday else ("draft-row" if is_draft else ("sunday" if is_sunday else ""))

                # Col 1: Mese, giorno settimana, numero del giorno
                sun_cls = " sun-txt" if (is_sunday or is_holiday) else ""
                date_html = (
                    f'<div class="d-month">{month_short} {year}</div>'
                    f'<div class="d-wd{sun_cls}">{wd_full}</div>'
                    f'<div class="d-num{sun_cls}">{day_num}</div>'
                )

                # Col 2: Orario (dalle - alle)
                main_time, opening_time = _format_time_col(ev)
                time_html = f'<div class="t-main">{html.escape(main_time)}</div>'
                if opening_time:
                    time_html += f'<div class="t-open">{html.escape(opening_time)}</div>'

                # Col 3: Nome evento, descrizione e luogo
                ev_parts: list[str] = []
                if ev.get("_marker") == "start":
                    ev_parts.append(f'<div><span class="badge-open">APERTURA: {html.escape(ev["title"])}</span></div>')
                elif ev.get("_marker") == "end":
                    ev_parts.append(f'<div><span class="badge-close">CHIUSURA: {html.escape(ev["title"])}</span></div>')
                elif ev.get("category") == "chiusura":
                    ev_parts.append(f'<div><span class="badge-close">{html.escape(ev["title"].upper())}</span></div>')
                elif ev.get("category") == "festivita":
                    ev_parts.append(f'<div class="ev-title">{html.escape(ev["title"].upper())}</div>')
                elif ev.get("category") == "matrimonio":
                    extra_t = f' <span class="ev-title">{html.escape(ev["title"])}</span>' if ev["title"].strip().lower() != "matrimonio" else ""
                    ev_parts.append(f'<div><span class="badge-wedding">MATRIMONIO</span>{extra_t}</div>')
                else:
                    ev_parts.append(f'<div class="ev-title">{html.escape(ev["title"])}</div>')

                if ev["startDate"] != ev["endDate"]:
                    d0 = _parse_iso_date(ev["startDate"])
                    d1 = _parse_iso_date(ev["endDate"])
                    span_lbl = f"Dal {d0.day} {MONTHS_IT_LOWER[d0.month]} al {d1.day} {MONTHS_IT_LOWER[d1.month]} {d1.year}"
                    ev_parts.append(f'<div class="ev-span">{html.escape(span_lbl)}</div>')
                if ev.get("description"):
                    ev_parts.append(f'<div class="ev-desc">{html.escape(ev["description"])}</div>')
                if ev.get("organizer"):
                    ev_parts.append(f'<div class="ev-org">{html.escape(ev["organizer"])}</div>')
                if ev.get("space"):
                    bg = _normalize_hex_color(ev.get("spaceColor", "#e2e8f0"))
                    fg = _contrast_text_color(bg)
                    ev_parts.append(
                        f'<div class="ev-place"><span class="place-lbl">Luogo:</span> '
                        f'<span class="space-badge" style="background-color:{bg};color:{fg};">'
                        f'{html.escape(ev["space"])}</span></div>'
                    )
                if ev.get("backupSpace"):
                    ev_parts.append(
                        f'<div class="ev-place"><span class="place-lbl">Pioggia:</span> '
                        f'<span class="space-badge" style="background-color:#00e600;color:#0b2e13;">'
                        f'{html.escape(ev["backupSpace"])}</span></div>'
                    )

                # Col 4: Tag
                pills = _event_tag_pills(ev, public_mode=public_mode)
                tags_html = "".join(
                    f'<div class="tag-line"><span class="tag-pill" style="background-color:#{bg_h};color:#{fg_h};">'
                    f'{html.escape(lbl)}</span></div>'
                    for lbl, bg_h, fg_h in pills
                )

                if public_mode:
                    rows.append(
                        f'<tr class="{row_cls}">'
                        f'<td class="c-date-pub">{date_html}</td>'
                        f'<td class="c-time-pub">{time_html}</td>'
                        f'<td class="c-ev-pub">{"".join(ev_parts)}</td>'
                        f'<td class="c-tag-pub">{tags_html}</td>'
                        "</tr>"
                    )
                else:
                    anc_req, anc_note = _event_anc_info(ev)
                    anc_html = ""
                    if anc_req:
                        anc_html = '<div><span class="badge-anc">ANC</span></div>'
                        if anc_note:
                            anc_html += f'<div class="anc-note">{html.escape(anc_note)}</div>'

                    notes_html = ""
                    for n_txt, is_al in _event_notes_items(ev):
                        if is_al:
                            notes_html += f'<div><span class="badge-draft">{html.escape(n_txt)}</span></div>'
                        else:
                            notes_html += f'<div class="note-item">{html.escape(n_txt)}</div>'

                    rows.append(
                        f'<tr class="{row_cls}">'
                        f'<td class="c-date">{date_html}</td>'
                        f'<td class="c-time">{time_html}</td>'
                        f'<td class="c-ev">{"".join(ev_parts)}</td>'
                        f'<td class="c-tag">{tags_html}</td>'
                        f'<td class="c-anc">{anc_html}</td>'
                        f'<td class="c-note">{notes_html}</td>'
                        "</tr>"
                    )

        if public_mode and not rows:
            continue

        tables_html.append(
            f'<div class="month-wrap">'
            f'<table>{colgroup_html}<thead>'
            f'<tr class="month-hdr"><th colspan="{num_cols}">{html.escape(month_label)}</th></tr>'
            f'{col_headers_html}</thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div>'
        )

    if not tables_html:
        tables_html.append(
            '<div class="empty-cal">Nessun evento confermato e aperto al pubblico attualmente in calendario.</div>'
        )

    doc_html = f"""<!DOCTYPE html>
<html lang="it">
<head><meta charset="utf-8"/><style>
  body {{ font-family: sans-serif; font-size: 10.5pt; color: #0f172a; margin: 0; line-height: 1.32; }}
  .cover {{ text-align: center; padding-top: 40pt; page-break-after: always; }}
  .logo {{ width: 92pt; height: auto; margin-bottom: 12pt; }}
  .entity {{ font-size: 17pt; font-weight: bold; color: #0f172a; margin-bottom: 22pt; }}
  .doc-title {{ font-size: 26pt; font-weight: bold; color: #1e4e79; margin-bottom: 8pt; }}
  .doc-sub {{ font-size: 22pt; font-weight: bold; color: #3b72b5; margin-bottom: 42pt; }}
  .draft-banner span {{ background-color: #ffff00; color: #0f172a; font-weight: bold; font-size: 13pt; padding: 4pt 10pt; }}
  .updated {{ margin-top: 48pt; text-align: right; font-size: 10.5pt; font-weight: bold; color: #334155; }}
  .month-wrap {{ margin-bottom: 16pt; }}
  table {{ width: 100%; border-collapse: collapse; table-layout: fixed; }}
  tr.month-hdr th {{ background-color: #f7ebd2; color: #1e3a8a; text-align: left; font-size: 13.5pt; font-weight: bold; padding: 6pt 8pt; border: 0.8pt solid #94a3b8; }}
  tr.col-hdr th {{ background-color: #1e3a8a; color: #ffffff; text-align: left; font-size: 10pt; font-weight: bold; padding: 6pt 7pt; border: 0.8pt solid #94a3b8; }}
  td {{ border: 0.7pt solid #cbd5e1; padding: 6pt 7pt; vertical-align: top; }}
  .c-date {{ width: 72pt; }}
  .c-time {{ width: 90pt; }}
  .c-ev {{ width: 268pt; }}
  .c-tag {{ width: 86pt; }}
  .c-anc {{ width: 92pt; }}
  .c-note {{ width: 92pt; }}
  .c-date-pub {{ width: 86pt; }}
  .c-time-pub {{ width: 112pt; }}
  .c-ev-pub {{ width: 384pt; }}
  .c-tag-pub {{ width: 128pt; }}
  tr.empty-day td {{ padding: 3pt 7pt; color: #64748b; }}
  .c-date-empty {{ font-size: 9pt; }}
  .dm-sm {{ font-size: 8pt; color: #64748b; }}
  .wd-sm {{ font-size: 9pt; }}
  .dn-sm {{ font-size: 10.5pt; color: #334155; }}
  .d-month {{ font-size: 8.5pt; font-weight: bold; color: #475569; text-transform: uppercase; }}
  .d-wd {{ font-size: 10pt; font-weight: bold; color: #1e293b; margin-top: 1pt; }}
  .d-num {{ font-size: 16pt; font-weight: bold; color: #0f172a; line-height: 1.1; margin-top: 2pt; }}
  .sun-txt {{ color: #b91c1c; }}
  .t-main {{ font-size: 11pt; font-weight: bold; color: #0f172a; }}
  .t-open {{ font-size: 9.5pt; color: #334155; margin-top: 3pt; }}
  tr.holiday td {{ background-color: #e5e7eb; }}
  tr.sunday td {{ background-color: #f8fafc; }}
  tr.draft-row td {{ background-color: #fef2f2; }}
  tr.draft-row .t-main, tr.draft-row .ev-title, tr.draft-row .ev-desc {{ color: #b91c1c; }}
  .ev-title {{ font-size: 12pt; font-weight: bold; color: #0f172a; margin-bottom: 2pt; }}
  .ev-span {{ font-size: 9.5pt; font-weight: bold; color: #1e4e79; margin-bottom: 2pt; }}
  .ev-desc {{ font-size: 10.5pt; color: #1e293b; margin-top: 2pt; }}
  .ev-org {{ font-size: 10pt; font-style: italic; color: #334155; margin-top: 2pt; }}
  .ev-place {{ margin-top: 4pt; font-size: 10pt; }}
  .place-lbl {{ font-weight: bold; color: #475569; }}
  .space-badge {{ font-weight: bold; padding: 2pt 6pt; font-size: 10.5pt; }}
  .badge-wedding {{ background-color: #cbd5e1; color: #0f172a; font-weight: bold; padding: 2pt 6pt; font-size: 10.5pt; }}
  .badge-close {{ background-color: #dc2626; color: #ffffff; font-weight: bold; padding: 2pt 6pt; font-size: 11pt; }}
  .badge-open {{ background-color: #147b73; color: #ffffff; font-weight: bold; padding: 2pt 6pt; font-size: 11pt; }}
  .tag-line {{ margin-bottom: 3pt; }}
  .tag-pill {{ font-weight: bold; font-size: 9.5pt; padding: 1.5pt 5pt; }}
  .badge-anc {{ background-color: #1e3a8a; color: #ffffff; font-weight: bold; font-size: 9.5pt; padding: 2pt 6pt; }}
  .anc-note {{ font-size: 10pt; font-weight: bold; color: #1e3a8a; margin-top: 3pt; }}
  .badge-draft {{ background-color: #dc2626; color: #ffffff; font-weight: bold; font-size: 9.5pt; padding: 2pt 5pt; }}
  .note-item {{ font-size: 10pt; color: #1e293b; margin-top: 3pt; }}
  tr.ext-row td {{ background-color: #eff6ff; padding: 7pt 8pt; }}
  .ext-title {{ font-size: 9.5pt; font-weight: bold; color: #1e3a8a; margin-bottom: 4pt; }}
  .ext-item {{ font-size: 10.5pt; margin-bottom: 3pt; }}
  .ext-item.draft {{ color: #b91c1c; }}
  .empty-cal {{ text-align: center; padding: 40pt; font-size: 12pt; color: #475569; }}
</style></head>
<body>{"".join(cover_html)}{"".join(tables_html)}</body></html>"""

    story = fitz.Story(html=doc_html)
    mediabox = fitz.paper_rect("a4-l")
    where = mediabox + (26, 26, -26, -34)
    writer = fitz.DocumentWriter(out_buf := io.BytesIO())
    more = True
    while more:
        dev = writer.begin_page(mediabox)
        more, _filled = story.place(where)
        story.draw(dev)
        writer.end_page()
    writer.close()

    # Aggiungi numerazione pagina pulita (dalla pagina 2 in poi)
    out_buf.seek(0)
    with fitz.open(stream=out_buf.getvalue(), filetype="pdf") as pdf_doc:
        total = pdf_doc.page_count
        kind_lbl = "Calendario Eventi Pubblico" if public_mode else "Calendario Eventi (Uso Interno)"
        for i in range(1, total):
            page = pdf_doc[i]
            rect = fitz.Rect(26, mediabox.height - 24, mediabox.width - 26, mediabox.height - 8)
            page.insert_textbox(
                rect,
                f"{meta.get('entityName', 'Città di Salò')} · {kind_lbl} · Pagina {i + 1} di {total}",
                fontsize=8.5,
                color=(0.32, 0.38, 0.44),
                align=2,
            )
        return pdf_doc.tobytes(garbage=3, deflate=True)


# ---------------------------------------------------------------------------
# 3b. Generatori dedicati RICHIESTE ANC (PDF, DOCX, Excel — solo eventi ANC)
# ---------------------------------------------------------------------------

def _anc_events(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = [e for e in events if e.get("status") != "annullato" and e.get("ancRequested")]
    out.sort(key=lambda e: (e["startDate"], e["startTime"] or "99:99", e["title"].lower()))
    return out


def build_anc_xlsx_bytes(events: list[dict[str, Any]], meta: dict[str, Any]) -> bytes:
    anc_list = _anc_events(events)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Richieste ANC"
    ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    thin = Side(border_style="thin", color="94A3B8")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    header_fill = PatternFill("solid", fgColor="1E3A8A")
    header_font = Font(name="Calibri", size=12, bold=True, color="FFFFFF")

    headers = [
        "Mese",
        "Giorno settimana",
        "Numero giorno",
        "Data inizio",
        "Data fine",
        "Orario (dalle - alle)",
        "Apertura / Allestimento",
        "Evento",
        "Descrizione",
        "Luogo / Spazio",
        "Piano B (pioggia)",
        "Tag",
        "Note per ANC",
        "Stato",
    ]
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        c = ws.cell(row=1, column=col_idx)
        c.fill = header_fill
        c.font = header_font
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = border
    ws.row_dimensions[1].height = 28

    for row_idx, ev in enumerate(anc_list, start=2):
        d0 = _parse_iso_date(ev["startDate"])
        main_time, opening_time = _format_time_col(ev)
        _, anc_note = _event_anc_info(ev)
        ws.append([
            f"{MONTHS_IT[d0.month]} {d0.year}",
            WEEKDAYS_FULL_IT[d0.weekday()],
            d0.day,
            ev["startDate"],
            ev["endDate"],
            main_time,
            opening_time,
            ev["title"],
            ev.get("description", ""),
            ev.get("space", ""),
            ev.get("backupSpace", ""),
            ", ".join(f"#{t}" for t in (ev.get("tags") or [])),
            anc_note or "Richiesta presidio / apertura ANC",
            STATUS_LABELS.get(ev.get("status", "confermato"), ""),
        ])
        for col_idx in range(1, len(headers) + 1):
            c = ws.cell(row=row_idx, column=col_idx)
            c.font = Font(
                name="Calibri",
                size=11,
                bold=(col_idx in (3, 6, 8, 13)),
                color="B91C1C" if ev.get("status") == "da_confermare" else ("1E3A8A" if col_idx == 13 else "0F172A"),
            )
            c.alignment = Alignment(horizontal="center" if col_idx == 3 else "left", vertical="top", wrap_text=True)
            c.border = border
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{max(1, len(anc_list) + 1)}"
    for i, w in enumerate([17, 15, 11, 13, 13, 24, 22, 34, 38, 26, 22, 20, 36, 16], start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_anc_docx_bytes(events: list[dict[str, Any]], meta: dict[str, Any]) -> bytes:
    anc_list = _anc_events(events)
    entity = str(meta.get("entityName") or "Città di Salò")
    updated_str = dt.datetime.now().strftime("%d/%m/%Y %H:%M")

    body_parts: list[str] = [
        _docx_para([_docx_run(entity, bold=True, size_pt=14, color="0F172A")], space_after=40),
        _docx_para([_docx_run("CALENDARIO RICHIESTE ANC", bold=True, size_pt=20, color="1E3A8A")], space_after=60),
        _docx_para([_docx_run(f"Aggiornato al {updated_str} · Totale richieste: {len(anc_list)}", bold=True, size_pt=10.5, color="334155")], space_after=200),
    ]

    col_widths = [1900, 2200, 5838, 2200, 3400]
    total_w = sum(col_widths)
    headers = ["DATA", "ORARIO (DALLE – ALLE)", "EVENTO, DESCRIZIONE E LUOGO", "TAG", "NOTE PER ANC"]
    rows_xml: list[str] = [
        "<w:tr><w:trPr><w:tblHeader/></w:trPr>"
        + "".join(
            _docx_cell([_docx_para([_docx_run(h, bold=True, size_pt=10.5, color="FFFFFF")], space_after=0)], col_widths[i], fill="1E3A8A")
            for i, h in enumerate(headers)
        )
        + "</w:tr>"
    ]

    for ev in anc_list:
        d0 = _parse_iso_date(ev["startDate"])
        d1 = _parse_iso_date(ev["endDate"])
        wd_txt = WEEKDAYS_FULL_IT[d0.weekday()]
        main_time, opening_time = _format_time_col(ev)
        is_draft = ev.get("status") == "da_confermare"
        txt_col = "B91C1C" if is_draft else "0F172A"
        row_fill = "FEF2F2" if is_draft else None

        p_date = [
            _docx_para([_docx_run(f"{MONTHS_SHORT_IT[d0.month]} {d0.year}", bold=True, size_pt=9, color="475569")], space_after=10),
            _docx_para([_docx_run(wd_txt, bold=True, size_pt=10.5, color="1E293B")], space_after=10),
            _docx_para([_docx_run(str(d0.day), bold=True, size_pt=16, color=txt_col)], space_after=10 if d1 != d0 else 0),
        ]
        if d1 != d0:
            p_date.append(_docx_para([_docx_run(f"→ {d1.strftime('%d/%m/%Y')}", bold=True, size_pt=9.5, color="1E4E79")], space_after=0))

        p_time = [_docx_para([_docx_run(main_time, bold=True, size_pt=11, color=txt_col)], space_after=20 if opening_time else 0)]
        if opening_time:
            p_time.append(_docx_para([_docx_run(opening_time, size_pt=9.5, color="334155")], space_after=0))

        p_ev = [_docx_para([_docx_run(ev["title"], bold=True, size_pt=12, color=txt_col)], space_after=25)]
        if ev.get("description"):
            p_ev.append(_docx_para([_docx_run(ev["description"], size_pt=10.5, color=txt_col)], space_after=20))
        if ev.get("organizer"):
            p_ev.append(_docx_para([_docx_run(ev["organizer"], italic=True, size_pt=10, color="334155")], space_after=20))
        if ev.get("space"):
            bg = _normalize_hex_color(ev.get("spaceColor", "#e2e8f0")).lstrip("#").upper()
            fg = _contrast_text_color("#" + bg).lstrip("#").upper()
            p_ev.append(
                _docx_para(
                    [_docx_run("Luogo: ", bold=True, size_pt=10, color="475569"), _docx_run(f" {ev['space']} ", bold=True, size_pt=10.5, color=fg, shd_fill=bg)],
                    space_after=20 if ev.get("backupSpace") else 0,
                )
            )
        if ev.get("backupSpace"):
            p_ev.append(_docx_para([_docx_run(f"Pioggia: {ev['backupSpace']}", bold=True, size_pt=9.5, color="1E293B")], space_after=0))
        if is_draft:
            p_ev.append(_docx_para([_docx_run(" DA CONFERMARE ", bold=True, size_pt=9.5, color="FFFFFF", shd_fill="DC2626")], space_before=30, space_after=0))

        p_tags = [
            _docx_para([_docx_run(f" {lbl} ", bold=True, size_pt=9.5, color=fg_h, shd_fill=bg_h)], space_after=25)
            for lbl, bg_h, fg_h in _event_tag_pills(ev, public_mode=False)
        ]

        _, anc_note = _event_anc_info(ev)
        note_txt = anc_note or "Richiesto servizio ANC"
        p_note = [_docx_para([_docx_run(note_txt, bold=True, size_pt=11, color="1E3A8A")], space_after=0)]

        rows_xml.append(
            "<w:tr><w:trPr><w:cantSplit/></w:trPr>"
            + _docx_cell(p_date, col_widths[0], fill=row_fill)
            + _docx_cell(p_time, col_widths[1], fill=row_fill)
            + _docx_cell(p_ev, col_widths[2], fill=row_fill)
            + _docx_cell(p_tags, col_widths[3], fill=row_fill)
            + _docx_cell(p_note, col_widths[4], fill=row_fill)
            + "</w:tr>"
        )

    if not anc_list:
        rows_xml.append(
            "<w:tr>"
            + _docx_cell([_docx_para([_docx_run("Nessuna richiesta ANC attualmente presente.", italic=True, size_pt=11, color="64748B")], align="center", space_after=0)], total_w, grid_span=5)
            + "</w:tr>"
        )

    tbl_grid = "".join(f'<w:gridCol w:w="{w}"/>' for w in col_widths)
    body_parts.append(
        "<w:tbl><w:tblPr>"
        f'<w:tblW w:w="{total_w}" w:type="dxa"/>'
        '<w:tblBorders><w:top w:val="single" w:sz="6" w:space="0" w:color="94A3B8"/>'
        '<w:left w:val="single" w:sz="6" w:space="0" w:color="94A3B8"/>'
        '<w:bottom w:val="single" w:sz="6" w:space="0" w:color="94A3B8"/>'
        '<w:right w:val="single" w:sz="6" w:space="0" w:color="94A3B8"/>'
        '<w:insideH w:val="single" w:sz="6" w:space="0" w:color="CBD5E1"/>'
        '<w:insideV w:val="single" w:sz="6" w:space="0" w:color="CBD5E1"/></w:tblBorders></w:tblPr>'
        f"<w:tblGrid>{tbl_grid}</w:tblGrid>{''.join(rows_xml)}</w:tbl>"
    )

    document_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f'<w:body>{"".join(body_parts)}'
        '<w:sectPr><w:pgSz w:w="16838" w:h="11906" w:orient="landscape"/><w:pgMar w:top="650" w:right="650" w:bottom="650" w:left="650"/></w:sectPr>'
        "</w:body></w:document>"
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        "</Types>"
    )
    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        "</Relationships>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types.encode("utf-8"))
        zf.writestr("_rels/.rels", root_rels.encode("utf-8"))
        zf.writestr("word/document.xml", document_xml.encode("utf-8"))
    return buf.getvalue()


def build_anc_pdf_bytes(events: list[dict[str, Any]], meta: dict[str, Any]) -> bytes:
    anc_list = _anc_events(events)
    logo_bytes = _read_logo_bytes()
    logo_b64 = base64.b64encode(logo_bytes).decode("ascii") if logo_bytes else ""
    entity = html.escape(str(meta.get("entityName") or "Città di Salò"))
    updated_str = dt.datetime.now().strftime("%d/%m/%Y %H:%M")

    rows: list[str] = []
    for ev in anc_list:
        d0 = _parse_iso_date(ev["startDate"])
        d1 = _parse_iso_date(ev["endDate"])
        wd_txt = WEEKDAYS_FULL_IT[d0.weekday()]
        is_sunday = d0.weekday() == 6
        sun_cls = " sun-txt" if is_sunday else ""
        date_html = (
            f'<div class="d-month">{MONTHS_SHORT_IT[d0.month]} {d0.year}</div>'
            f'<div class="d-wd{sun_cls}">{wd_txt}</div>'
            f'<div class="d-num{sun_cls}">{d0.day}</div>'
            + (f'<div class="d-span">→ {d1.strftime("%d/%m/%Y")}</div>' if d1 != d0 else "")
        )
        main_time, opening_time = _format_time_col(ev)
        time_html = f'<div class="t-main">{html.escape(main_time)}</div>'
        if opening_time:
            time_html += f'<div class="t-open">{html.escape(opening_time)}</div>'

        ev_parts = [f'<div class="ev-title">{html.escape(ev["title"])}</div>']
        if ev.get("description"):
            ev_parts.append(f'<div class="ev-desc">{html.escape(ev["description"])}</div>')
        if ev.get("organizer"):
            ev_parts.append(f'<div class="ev-org">{html.escape(ev["organizer"])}</div>')
        if ev.get("space"):
            bg = _normalize_hex_color(ev.get("spaceColor", "#e2e8f0"))
            fg = _contrast_text_color(bg)
            ev_parts.append(
                f'<div class="ev-place"><span class="place-lbl">Luogo:</span> '
                f'<span class="sp" style="background-color:{bg};color:{fg};">{html.escape(ev["space"])}</span></div>'
            )
        if ev.get("backupSpace"):
            ev_parts.append(
                f'<div class="ev-place"><span class="place-lbl">Pioggia:</span> '
                f'<span class="sp" style="background-color:#00e600;color:#0b2e13;">{html.escape(ev["backupSpace"])}</span></div>'
            )
        if ev.get("status") == "da_confermare":
            ev_parts.append('<div style="margin-top:4pt;"><span class="badge-draft">DA CONFERMARE</span></div>')

        tags_html = "".join(
            f'<div class="tag-line"><span class="tag-pill" style="background-color:#{bg_h};color:#{fg_h};">'
            f'{html.escape(lbl)}</span></div>'
            for lbl, bg_h, fg_h in _event_tag_pills(ev, public_mode=False)
        )

        _, anc_note = _event_anc_info(ev)
        note_txt = html.escape(anc_note or "Richiesto servizio ANC")
        cls = "draft" if ev.get("status") == "da_confermare" else ""
        rows.append(
            f'<tr class="{cls}">'
            f"<td>{date_html}</td>"
            f"<td>{time_html}</td>"
            f'<td>{"".join(ev_parts)}</td>'
            f"<td>{tags_html}</td>"
            f'<td class="note">{note_txt}</td>'
            "</tr>"
        )
    if not rows:
        rows.append('<tr><td colspan="5" style="text-align:center;color:#475569;padding:24pt;font-size:11.5pt;">Nessuna richiesta ANC attualmente presente.</td></tr>')

    doc_html = f"""<!DOCTYPE html>
<html lang="it"><head><meta charset="utf-8"/><style>
  body {{ font-family: sans-serif; font-size: 10.5pt; color: #0f172a; margin: 0; line-height: 1.32; }}
  .head {{ display: flex; align-items: center; margin-bottom: 12pt; border-bottom: 2pt solid #1e3a8a; padding-bottom: 8pt; }}
  .logo {{ width: 46pt; height: auto; margin-right: 12pt; }}
  .entity {{ font-size: 11.5pt; font-weight: bold; color: #334155; }}
  .title {{ font-size: 18pt; font-weight: bold; color: #1e3a8a; }}
  .meta {{ font-size: 10pt; font-weight: bold; color: #475569; margin-top: 2pt; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 8pt; }}
  th {{ background-color: #1e3a8a; color: #ffffff; text-align: left; padding: 6pt 7pt; font-size: 10pt; font-weight: bold; border: 0.8pt solid #94a3b8; }}
  td {{ border: 0.7pt solid #cbd5e1; padding: 6pt 7pt; vertical-align: top; }}
  tr.draft td {{ background-color: #fef2f2; }}
  tr.draft .ev-title, tr.draft .t-main {{ color: #b91c1c; }}
  .d-month {{ font-size: 8.5pt; font-weight: bold; color: #475569; }}
  .d-wd {{ font-size: 10pt; font-weight: bold; color: #1e293b; }}
  .d-num {{ font-size: 16pt; font-weight: bold; color: #0f172a; line-height: 1.1; }}
  .d-span {{ font-size: 9pt; font-weight: bold; color: #1e4e79; margin-top: 2pt; }}
  .sun-txt {{ color: #b91c1c; }}
  .t-main {{ font-size: 11pt; font-weight: bold; color: #0f172a; }}
  .t-open {{ font-size: 9.5pt; color: #334155; margin-top: 3pt; }}
  .ev-title {{ font-size: 12pt; font-weight: bold; color: #0f172a; }}
  .ev-desc {{ font-size: 10.5pt; color: #1e293b; margin-top: 2pt; }}
  .ev-org {{ font-size: 10pt; font-style: italic; color: #334155; margin-top: 2pt; }}
  .ev-place {{ margin-top: 4pt; font-size: 10pt; }}
  .place-lbl {{ font-weight: bold; color: #475569; }}
  .sp {{ font-weight: bold; padding: 2pt 6pt; font-size: 10.5pt; }}
  .tag-line {{ margin-bottom: 3pt; }}
  .tag-pill {{ font-weight: bold; font-size: 9.5pt; padding: 1.5pt 5pt; }}
  .badge-draft {{ background-color: #dc2626; color: #ffffff; font-weight: bold; font-size: 9.5pt; padding: 2pt 5pt; }}
  .note {{ font-weight: bold; font-size: 11pt; color: #1e3a8a; }}
</style></head><body>
  <div class="head">
    {f'<img class="logo" src="data:image/png;base64,{logo_b64}"/>' if logo_b64 else ''}
    <div>
      <div class="entity">{entity}</div>
      <div class="title">CALENDARIO RICHIESTE ANC</div>
      <div class="meta">Aggiornato al {updated_str} · Totale richieste: {len(anc_list)}</div>
    </div>
  </div>
  <table>
    <thead><tr><th width="82" style="width:82pt">DATA</th><th width="100" style="width:100pt">ORARIO (DALLE – ALLE)</th><th width="272" style="width:272pt">EVENTO, DESCRIZIONE E LUOGO</th><th width="90" style="width:90pt">TAG</th><th width="166" style="width:166pt">NOTE PER ANC</th></tr></thead>
    <tbody>{"".join(rows)}</tbody>
  </table>
</body></html>"""

    story = fitz.Story(html=doc_html)
    mediabox = fitz.paper_rect("a4-l")
    where = mediabox + (26, 26, -26, -34)
    writer = fitz.DocumentWriter(out_buf := io.BytesIO())
    more = True
    while more:
        dev = writer.begin_page(mediabox)
        more, _ = story.place(where)
        story.draw(dev)
        writer.end_page()
    writer.close()
    out_buf.seek(0)
    with fitz.open(stream=out_buf.getvalue(), filetype="pdf") as pdf_doc:
        total = pdf_doc.page_count
        for i in range(total):
            page = pdf_doc[i]
            rect = fitz.Rect(26, mediabox.height - 24, mediabox.width - 26, mediabox.height - 8)
            page.insert_textbox(
                rect,
                f"{meta.get('entityName', 'Città di Salò')} · Richieste ANC · Pagina {i + 1} di {total}",
                fontsize=8.5,
                color=(0.32, 0.38, 0.44),
                align=2,
            )
        return pdf_doc.tobytes(garbage=3, deflate=True)


def _build_export_payloads(events: list[dict[str, Any]], spaces: list[dict[str, Any]], meta: dict[str, Any]) -> dict[str, bytes]:
    clean_events = _strip_audit_from_events(events)
    return {
        "xlsx": build_xlsx_bytes(clean_events, spaces, meta),
        "docx": build_docx_bytes(clean_events, spaces, meta, public_mode=False),
        "pdf_internal": build_pdf_bytes(clean_events, spaces, meta, public_mode=False),
        "pdf_public": build_pdf_bytes(clean_events, spaces, meta, public_mode=True),
        "pdf_anc": build_anc_pdf_bytes(clean_events, meta),
    }


def _write_export_set(
    paths: dict[str, Path],
    payloads: dict[str, bytes],
    label_prefix: str,
    written: list[str],
    locked: list[dict[str, str]],
) -> None:
    for fmt, target in paths.items():
        label = f"{label_prefix}{target.name}"
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            _atomic_write_bytes(target, payloads[fmt])
            written.append(label)
        except PermissionError:
            locked.append({
                "format": fmt,
                "filename": label,
                "reason": "File attualmente aperto in un altro programma (es. Word/Excel/PDF). Chiudilo e riprova.",
            })
        except OSError as exc:
            locked.append({"format": fmt, "filename": label, "reason": str(exc)})


def _remove_year_export_files(root: Path, prefix: str, year: int, locked: list[dict[str, str]]) -> list[str]:
    """Elimina i 5 file di un anno (e la cartella, se resta vuota)."""
    removed: list[str] = []
    for fmt, p in _year_export_file_paths(root, prefix, year).items():
        if not p.is_file():
            continue
        try:
            p.unlink()
            removed.append(f"{year}/{p.name}")
        except OSError as exc:
            locked.append({"format": fmt, "filename": f"{year}/{p.name}", "reason": str(exc)})
    folder = root / str(year)
    try:
        if folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()
    except OSError:
        pass
    return removed


def publish_exports(
    root: Path,
    cfg: dict[str, Any] | None = None,
    *,
    today: dt.date | None = None,
    extra_years: set[int] | None = None,
) -> dict[str, Any]:
    """Aggiorna i file del calendario in SharePoint:
    - cartella principale: 5 file con gli eventi da oggi ai successivi 6 mesi (sovrascritti);
    - sottocartelle `AAAA/`: 5 file con tutti gli eventi di ciascun anno solare.
    `extra_years` = anni toccati da una modifica/eliminazione: se restano senza eventi, i loro file vengono rimossi.
    """
    c = cfg or get_calendar_config()
    startup_safety.assert_version_compatible(root)
    if not check_folder_writable(root):
        raise PermissionError("Cartella calendario in sola lettura: impossibile aggiornare i 5 file export.")
    ensure_data_structure(root, c)
    spaces = load_spaces(root)
    events = _strip_audit_from_events(load_events(root, spaces))
    meta = load_meta(root, c)
    prefix = c["filePrefix"]

    written: list[str] = []
    year_written: list[str] = []
    removed_files: list[str] = []
    locked: list[dict[str, str]] = []

    # 1) Cartella principale: finestra mobile da oggi a +6 mesi
    win_start, win_end = rolling_export_window(today)
    today_date = win_start
    window_events = [ev for ev in events if _event_overlaps_range(ev, win_start, win_end)]
    meta_window = dict(meta)
    meta_window["subtitle"] = c.get("docSubtitle") or f"Dal {win_start.strftime('%d/%m/%Y')} al {win_end.strftime('%d/%m/%Y')}"
    _write_export_set(
        _export_file_paths(root, prefix),
        _build_export_payloads(window_events, spaces, meta_window),
        "",
        written,
        locked,
    )

    # 2) Cartelle annuali: tutti gli eventi dell'anno solare (gli eventi a cavallo d'anno finiscono in entrambi)
    years_with_events: set[int] = set()
    for ev in events:
        years_with_events |= _event_years(ev)
    existing_current_future_years = {y for y in _list_year_folders(root) if y >= today_date.year}
    for year in sorted(years_with_events | existing_current_future_years | set(extra_years or set())):
        y_start, y_end = dt.date(year, 1, 1), dt.date(year, 12, 31)
        year_events = [ev for ev in events if _event_overlaps_range(ev, y_start, y_end)]
        if not year_events:
            removed_files.extend(_remove_year_export_files(root, prefix, year, locked))
            continue
        meta_year = dict(meta)
        meta_year["subtitle"] = f"Anno {year}"
        _write_export_set(
            _year_export_file_paths(root, prefix, year),
            _build_export_payloads(year_events, spaces, meta_year),
            f"{year}/",
            year_written,
            locked,
        )

    suspended_paths: list[str] = []
    space_reports: dict[str, Any] | None = None
    try:
        import calendar_space_reports
        space_reports = calendar_space_reports.publish_space_reports(
            root,
            events,
            spaces,
            meta,
            c,
            today=today_date,
            groups=calendar_space_reports.PRIMARY_SPACE_REPORT_GROUPS,
        )
        locked.extend(space_reports.get("locked") or [])
    except Exception as exc:  # il fallimento dei report sale non deve bloccare i file principali
        space_reports = {"written": [], "yearWritten": [], "removedFiles": [], "locked": [], "error": str(exc)}
        locked.append({"format": "space_reports", "filename": str(root), "reason": str(exc)})

    local_state = _load_local_sync_state(root)
    restored_secondary_files: list[str] = []
    secondary_reports_by_key: dict[str, dict[str, Any] | None] = {}
    sync_state_payload: dict[str, Any] = {
        "lastSyncDate": today_date.isoformat(),
        "lastSyncAt": _now_iso(),
        "eventsFingerprint": compute_events_fingerprint(root),
        "configSignature": _config_sync_signature(c),
    }

    for target in SECONDARY_SPACE_TARGETS:
        sec_dir_str = str(c.get(target["cfgKey"]) or "").strip()
        sec_dir_norm = _norm_dir_str(sec_dir_str)
        prev_hashes = (
            dict(local_state.get(target["stateFilesKey"]) or {})
            if sec_dir_norm and _norm_dir_str(str(local_state.get(target["stateDirKey"]) or "")) == sec_dir_norm
            else {}
        )
        sec_report: dict[str, Any] | None = None
        updated_hashes: dict[str, str] = {}
        if sec_dir_str:
            sec_dir_path = Path(sec_dir_str)
            if not sec_dir_path.is_dir():
                suspended_paths.append(target["syncTarget"])
                sec_report = {
                    "written": [],
                    "yearWritten": [],
                    "removedFiles": [],
                    "locked": [],
                    "fileHashes": prev_hashes,
                    "restoredFiles": [],
                    "suspended": True,
                    "dir": sec_dir_str,
                }
                updated_hashes = prev_hashes
            else:
                try:
                    import calendar_space_reports
                    sec_report = calendar_space_reports.publish_space_reports(
                        sec_dir_path,
                        events,
                        spaces,
                        meta,
                        c,
                        today=today_date,
                        groups={target["groupKey"]},
                        protect_readonly=True,
                        previous_hashes=prev_hashes,
                    )
                    locked.extend(sec_report.get("locked") or [])
                    restored_secondary_files.extend(sec_report.get("restoredFiles") or [])
                    updated_hashes = dict(sec_report.get("fileHashes") or {})
                except Exception as exc:
                    sec_report = {
                        "written": [],
                        "yearWritten": [],
                        "removedFiles": [],
                        "locked": [],
                        "fileHashes": prev_hashes,
                        "restoredFiles": [],
                        "error": str(exc),
                    }
                    updated_hashes = prev_hashes
                    locked.append({"format": target["syncTarget"], "filename": sec_dir_str, "reason": str(exc)})
        secondary_reports_by_key[target["reportKey"]] = sec_report
        sync_state_payload[target["stateDirKey"]] = sec_dir_norm
        sync_state_payload[target["stateFilesKey"]] = updated_hashes

    _save_local_sync_state(root, sync_state_payload)

    if written or year_written:
        _touch_meta(root, exported=True)

    return {
        "spaceReports": space_reports,
        "centroSocialeSecondaryReports": secondary_reports_by_key.get("centroSocialeSecondaryReports"),
        "bibliotecaSecondaryReports": secondary_reports_by_key.get("bibliotecaSecondaryReports"),
        "salaProvveditoriSecondaryReports": secondary_reports_by_key.get("salaProvveditoriSecondaryReports"),
        "restoredSecondaryFiles": restored_secondary_files,
        "suspendedPaths": suspended_paths,
        "written": written,
        "yearWritten": year_written,
        "removedFiles": removed_files,
        "locked": locked,
        "updatedAt": _now_iso(),
        "rollingWindow": {"start": win_start.isoformat(), "end": win_end.isoformat()},
        "exportFiles": _describe_export_files(root, prefix),
        "yearExports": _describe_year_exports(root, prefix),
    }


def sync_if_needed(
    root: Path,
    cfg: dict[str, Any] | None = None,
    *,
    today: dt.date | None = None,
    events: list[dict[str, Any]] | None = None,
    spaces: list[dict[str, Any]] | None = None,
    meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Controlla scorrimento data giornaliera, modifiche JSON da altri utenti e integrità destinazioni opzionali."""
    c = cfg or get_calendar_config()
    if startup_safety.evaluate_version_policy(root)["blocked"]:
        return {"autoSynced": False, "reasons": [], "locked": [], "restoredSecondaryFiles": [], "lastSyncDate": "", "versionBlocked": True}
    if not root.is_dir() or not _data_dir(root).is_dir() or not _events_dir(root).is_dir():
        return {"autoSynced": False, "reasons": [], "locked": [], "restoredSecondaryFiles": [], "lastSyncDate": "", "suspendedPaths": ["root", "database"]}
    if not check_folder_writable(root):
        return {"autoSynced": False, "reasons": [], "locked": [], "restoredSecondaryFiles": [], "lastSyncDate": ""}

    today_date = rolling_export_window(today)[0]
    today_str = today_date.isoformat()
    local_state = _load_local_sync_state(root)
    cur_fp = compute_events_fingerprint(root)
    cur_cfg_sig = _config_sync_signature(c)
    meta_obj = meta if meta is not None else load_meta(root, c)
    has_events = bool(events) if events is not None else _has_any_event_files(root)

    last_sync_date = str(local_state.get("lastSyncDate") or "")
    last_exported_date = str(meta_obj.get("lastExported") or "")[:10]
    prev_fp = str(local_state.get("eventsFingerprint") or "")
    prev_cfg_sig = str(local_state.get("configSignature") or "")

    reasons: list[str] = []
    effective_sync_date = last_sync_date or last_exported_date
    if (has_events or bool(prev_fp)) and effective_sync_date < today_str:
        reasons.append("daily_rollover")
    if (prev_fp and prev_fp != cur_fp) or (not prev_fp and has_events):
        if "external_changes" not in reasons:
            reasons.append("external_changes")
    if (has_events or bool(prev_fp)) and prev_cfg_sig and prev_cfg_sig != cur_cfg_sig:
        reasons.append("config_changed")

    tampered_targets: list[tuple[dict[str, str], str, str, dict[str, str]]] = []
    for target in SECONDARY_SPACE_TARGETS:
        sec_dir_str = str(c.get(target["cfgKey"]) or "").strip()
        sec_dir_exists = bool(sec_dir_str) and Path(sec_dir_str).is_dir()
        sec_dir_norm = _norm_dir_str(sec_dir_str)
        prev_sec_dir = _norm_dir_str(str(local_state.get(target["stateDirKey"]) or ""))
        prev_hashes = dict(local_state.get(target["stateFilesKey"]) or {}) if (sec_dir_norm and prev_sec_dir == sec_dir_norm) else {}
        if (has_events or bool(prev_fp)) and sec_dir_exists and not prev_hashes and has_events:
            if "config_changed" not in reasons:
                reasons.append("config_changed")
        if sec_dir_exists and prev_hashes:
            try:
                import calendar_space_reports
                if calendar_space_reports.detect_secondary_tampering(Path(sec_dir_str), prev_hashes):
                    if "secondary_tampered" not in reasons:
                        reasons.append("secondary_tampered")
                    tampered_targets.append((target, sec_dir_str, sec_dir_norm, prev_hashes))
            except Exception:
                pass

    if c.get("autoExport") and reasons and (has_events or prev_fp != cur_fp):
        pub = publish_exports(root, c, today=today_date)
        return {
            "autoSynced": True,
            "reasons": reasons,
            "locked": pub.get("locked") or [],
            "restoredSecondaryFiles": pub.get("restoredSecondaryFiles") or [],
            "suspendedPaths": pub.get("suspendedPaths") or [],
            "lastSyncDate": today_str,
        }

    if "secondary_tampered" in reasons and tampered_targets:
        import calendar_space_reports
        sp_list = spaces if spaces is not None else load_spaces(root)
        ev_list = events if events is not None else load_events(root, sp_list)
        all_locked: list[dict[str, str]] = []
        all_restored: list[str] = []
        any_synced = False
        for target, sec_dir_str, sec_dir_norm, prev_hashes in tampered_targets:
            try:
                sec_res = calendar_space_reports.publish_space_reports(
                    Path(sec_dir_str),
                    ev_list,
                    sp_list,
                    meta_obj,
                    c,
                    today=today_date,
                    groups={target["groupKey"]},
                    protect_readonly=True,
                    previous_hashes=prev_hashes,
                )
                local_state[target["stateDirKey"]] = sec_dir_norm
                local_state[target["stateFilesKey"]] = dict(sec_res.get("fileHashes") or {})
                all_locked.extend(sec_res.get("locked") or [])
                all_restored.extend(sec_res.get("restoredFiles") or [])
                any_synced = True
            except Exception as exc:
                all_locked.append({"format": target["syncTarget"], "filename": sec_dir_str, "reason": str(exc)})
        _save_local_sync_state(root, local_state)
        return {
            "autoSynced": any_synced,
            "reasons": ["secondary_tampered"],
            "locked": all_locked,
            "restoredSecondaryFiles": all_restored,
            "lastSyncDate": last_sync_date,
        }

    return {
        "autoSynced": False,
        "reasons": [],
        "locked": [],
        "restoredSecondaryFiles": [],
        "lastSyncDate": last_sync_date,
    }


_SHUTDOWN_BACKUP_LOCK = threading.Lock()
_SHUTDOWN_BACKUP_DONE = False

DOWNLOADABLE_EXPORT_EXTS = {".xlsx", ".docx", ".pdf"}
_EXPORT_MIME_BY_EXT = {
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".pdf": "application/pdf",
}


def reset_shutdown_backup_guard() -> None:
    """Ripristina la guardia di chiusura (usato nei test unitari)."""
    global _SHUTDOWN_BACKUP_DONE
    with _SHUTDOWN_BACKUP_LOCK:
        _SHUTDOWN_BACKUP_DONE = False


def sync_calendar_on_startup() -> dict[str, Any]:
    """Sincronizza all'avvio del backend locale se configurato (cambio data o modifiche SharePoint)
    ed esegue il backup automatico iniziale con retention a 30 giorni."""
    try:
        cfg = get_calendar_config()
        safety = startup_safety.run_startup_safety_checks(cfg, run_migration=True)
        if safety["versionPolicy"]["blocked"]:
            return {"autoSynced": False, "reasons": [], "locked": [], "restoredSecondaryFiles": [], "lastSyncDate": "", "versionBlocked": True}
        suspended = list(safety["paths"]["suspendedSyncTargets"])
        if "root" in suspended or "database" in suspended:
            return {"autoSynced": False, "reasons": [], "locked": [], "restoredSecondaryFiles": [], "lastSyncDate": "", "suspendedPaths": suspended}
        root_str = cfg.get("rootDir") or ""
        if not root_str:
            return {"autoSynced": False, "reasons": [], "locked": [], "restoredSecondaryFiles": [], "lastSyncDate": ""}
        root = Path(root_str)
        if not root.is_dir() or not check_folder_writable(root):
            return {"autoSynced": False, "reasons": [], "locked": [], "restoredSecondaryFiles": [], "lastSyncDate": ""}
        ensure_data_structure(root, cfg)
        startup_backup = None
        try:
            startup_backup = create_calendar_backup(root, cfg, origin="startup", skip_if_empty=True, purge_expired=True)
        except Exception:
            startup_backup = None
        res = sync_if_needed(root, cfg)
        res["startupBackup"] = startup_backup
        return res
    except Exception:
        return {"autoSynced": False, "reasons": [], "locked": [], "restoredSecondaryFiles": [], "lastSyncDate": ""}


def backup_calendar_on_shutdown(*, force: bool = False) -> dict[str, Any]:
    """Esegue un backup automatico pulito e rapido alla chiusura dell'applicazione."""
    global _SHUTDOWN_BACKUP_DONE
    with _SHUTDOWN_BACKUP_LOCK:
        if _SHUTDOWN_BACKUP_DONE and not force:
            return {"created": False, "skipped": True, "backup": None}
        _SHUTDOWN_BACKUP_DONE = True
    try:
        cfg = get_calendar_config()
        safety = startup_safety.run_startup_safety_checks(cfg, run_migration=False)
        if safety["versionPolicy"]["blocked"]:
            return {"created": False, "backup": None, "versionBlocked": True}
        suspended = list(safety["paths"]["suspendedSyncTargets"])
        if "root" in suspended or "database" in suspended:
            return {"created": False, "backup": None, "suspendedPaths": suspended}
        root_str = cfg.get("rootDir") or ""
        if not root_str:
            return {"created": False, "backup": None}
        root = Path(root_str)
        if not root.is_dir() or not check_folder_writable(root):
            return {"created": False, "backup": None}
        backup = create_calendar_backup(root, cfg, origin="shutdown", skip_if_empty=True, purge_expired=True)
        return {"created": bool(backup), "backup": backup}
    except Exception:
        return {"created": False, "backup": None}


def refresh_calendar_from_sharepoint() -> dict[str, Any]:
    """Forza la rilettura immediata dei file JSON dalla cartella SharePoint condivisa."""
    cfg = get_calendar_config()
    root_str = cfg.get("rootDir") or ""
    if not root_str:
        raise ValueError("Configura prima la cartella SharePoint del calendario.")
    root = Path(root_str)
    if not root.is_dir():
        raise ValueError(f"La cartella SharePoint collegata non è raggiungibile: {root_str}")
    local_state = _load_local_sync_state(root)
    prev_fp = str(local_state.get("eventsFingerprint") or "")
    cur_fp = compute_events_fingerprint(root)
    external_changes = bool(prev_fp and prev_fp != cur_fp)
    state = get_calendar_state()
    sync_reasons = list((state.get("syncStatus") or {}).get("reasons") or [])
    return {
        "state": state,
        "eventCount": len(state.get("events") or []),
        "externalChangesDetected": external_changes or ("external_changes" in sync_reasons),
        "refreshedAt": _now_iso(),
    }


def _configured_export_sources(cfg: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    c = cfg or get_calendar_config()
    sources: list[dict[str, Any]] = []
    root_str = str(c.get("rootDir") or "").strip()
    if root_str:
        sources.append({
            "sourceKey": "root",
            "sourceLabel": "Cartella principale SharePoint",
            "dir": Path(root_str),
            "isSecondary": False,
            "targetLabel": "",
        })
    for target in SECONDARY_SPACE_TARGETS:
        sec_str = str(c.get(target["cfgKey"]) or "").strip()
        if sec_str:
            sources.append({
                "sourceKey": target["syncTarget"],
                "sourceLabel": f"{target['label']} (cartella dedicata)",
                "dir": Path(sec_str),
                "isSecondary": True,
                "targetLabel": target["label"],
            })
    return sources


def _classify_downloadable_group(
    *,
    source_key: str,
    target_label: str,
    is_secondary: bool,
    year: int | None,
    filename: str,
) -> str:
    if is_secondary:
        base = f"{target_label} — Cartella dedicata"
        return f"{base} (Anno {year})" if year else f"{base} (finestra 6 mesi)"
    low = filename.lower()
    is_space_report = low.startswith("centro_sociale") or low.startswith("sala_provveditori") or low.startswith("biblioteca")
    kind = "Report sale" if is_space_report else "Calendario generale"
    return f"{kind} — Anno {year}" if year else f"{kind} (finestra 6 mesi)"


def list_downloadable_export_files(cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Elenca tutti i file export (.xlsx, .docx, .pdf) generati nelle cartelle SharePoint configurate."""
    c = cfg or get_calendar_config()
    entries: list[dict[str, Any]] = []
    seen_real_paths: set[str] = set()

    for src in _configured_export_sources(c):
        base_dir: Path = src["dir"]
        if not base_dir.is_dir():
            continue
        scan_dirs: list[tuple[Path, int | None]] = [(base_dir, None)]
        for yr in sorted(_list_year_folders(base_dir), reverse=True):
            scan_dirs.append((base_dir / str(yr), yr))

        for folder, yr in scan_dirs:
            try:
                children = sorted(folder.iterdir(), key=lambda p: p.name.lower())
            except OSError:
                continue
            for item in children:
                if not item.is_file():
                    continue
                name = item.name
                if name.startswith(".") or name.startswith("~$"):
                    continue
                ext = item.suffix.lower()
                if ext not in DOWNLOADABLE_EXPORT_EXTS:
                    continue
                try:
                    real_key = os.path.normcase(str(item.resolve()))
                    if real_key in seen_real_paths:
                        continue
                    seen_real_paths.add(real_key)
                    st = item.stat()
                    mtime = dt.datetime.fromtimestamp(st.st_mtime).replace(microsecond=0).isoformat()
                    size = int(st.st_size)
                except OSError:
                    continue
                rel_posix = item.relative_to(base_dir).as_posix()
                entries.append({
                    "id": f"{src['sourceKey']}::{rel_posix}",
                    "sourceKey": src["sourceKey"],
                    "sourceLabel": src["sourceLabel"],
                    "groupLabel": _classify_downloadable_group(
                        source_key=src["sourceKey"],
                        target_label=src["targetLabel"],
                        is_secondary=bool(src["isSecondary"]),
                        year=yr,
                        filename=name,
                    ),
                    "year": yr,
                    "relativePath": rel_posix,
                    "filename": name,
                    "ext": ext.lstrip("."),
                    "size": size,
                    "updatedAt": mtime,
                    "_isSecondary": 1 if src["isSecondary"] else 0,
                    "_isSpaceReport": 1 if (name.lower().startswith("centro_sociale") or name.lower().startswith("sala_provveditori") or name.lower().startswith("biblioteca")) else 0,
                })

    entries.sort(
        key=lambda e: (
            e["_isSecondary"],
            0 if e["year"] is None else 1,
            -(e["year"] or 0),
            e["_isSpaceReport"],
            e["sourceKey"],
            e["filename"].lower(),
        )
    )
    for e in entries:
        e.pop("_isSecondary", None)
        e.pop("_isSpaceReport", None)
    return {"files": entries, "total": len(entries), "scannedAt": _now_iso()}


def _resolve_downloadable_export_file(file_id: str, cfg: dict[str, Any] | None = None) -> tuple[dict[str, Any], Path]:
    raw_id = str(file_id or "").strip()
    if "::" not in raw_id:
        raise ValueError("Identificativo file non valido.")
    source_key, rel_str = raw_id.split("::", 1)
    rel_clean = rel_str.replace("\\", "/").strip("/")
    if not rel_clean or ".." in rel_clean.split("/"):
        raise ValueError("Percorso file non consentito.")
    rel_path = Path(rel_clean)
    if rel_path.is_absolute():
        raise ValueError("Percorso file non consentito.")
    if any(part.startswith(".") or part.startswith("~$") for part in rel_path.parts):
        raise ValueError("File non consentito.")
    if len(rel_path.parts) > 2:
        raise ValueError("Livello cartella non consentito.")
    if len(rel_path.parts) == 2 and not re.fullmatch(r"(19|20|21)\d{2}", rel_path.parts[0]):
        raise ValueError("Sottocartella export non valida.")
    if rel_path.suffix.lower() not in DOWNLOADABLE_EXPORT_EXTS:
        raise ValueError("Estensione file non consentita.")

    c = cfg or get_calendar_config()
    src = next((s for s in _configured_export_sources(c) if s["sourceKey"] == source_key), None)
    if src is None:
        raise FileNotFoundError("Cartella sorgente non configurata.")
    base_dir = Path(src["dir"])
    if not base_dir.is_dir():
        raise FileNotFoundError("Cartella sorgente non trovata.")
    candidate = (base_dir / rel_path).resolve()
    if not _is_same_or_subpath(candidate, base_dir):
        raise ValueError("Percorso file fuori dalla cartella configurata.")
    if not candidate.is_file():
        raise FileNotFoundError(f"File non trovato: {rel_path.name}")
    meta = {
        "id": raw_id,
        "sourceKey": source_key,
        "sourceLabel": src["sourceLabel"],
        "isSecondary": bool(src["isSecondary"]),
        "filename": candidate.name,
        "ext": candidate.suffix.lower().lstrip("."),
        "mime": _EXPORT_MIME_BY_EXT.get(candidate.suffix.lower(), "application/octet-stream"),
    }
    return meta, candidate


def save_export_files_to_folder(
    file_ids: list[str],
    destination_dir: str,
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Copia i file selezionati in una cartella locale scelta dall'utente senza aprirli."""
    c = cfg or get_calendar_config()
    dest_str = str(destination_dir or "").strip()
    if not dest_str:
        raise ValueError("Seleziona una cartella di destinazione.")
    dest = Path(dest_str).expanduser()
    if not dest.exists() or not dest.is_dir():
        raise ValueError(f"La cartella di destinazione non esiste: {dest_str}")
    _assert_safe_calendar_dir(dest, "cartella di destinazione")
    root_str = str(c.get("rootDir") or "").strip()
    if root_str and _is_same_or_subpath(dest, _data_dir(Path(root_str))):
        raise ValueError("Non è possibile salvare file dentro _dati_calendario/.")

    clean_ids = [str(fid or "").strip() for fid in (file_ids or []) if str(fid or "").strip()]
    if not clean_ids:
        raise ValueError("Seleziona almeno un file da scaricare.")

    dest_resolved = dest.resolve()
    saved: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    used_names: set[str] = set()

    for fid in dict.fromkeys(clean_ids):
        try:
            meta, src_path = _resolve_downloadable_export_file(fid, c)
            stem = src_path.stem
            suffix = src_path.suffix
            out_name = src_path.name
            if out_name.lower() in used_names:
                tag = "_dedicata" if meta["isSecondary"] else ""
                candidate_name = f"{stem}{tag}{suffix}" if tag else f"{stem}_2{suffix}"
                idx = 2
                while candidate_name.lower() in used_names:
                    candidate_name = f"{stem}{tag}_{idx}{suffix}"
                    idx += 1
                out_name = candidate_name
            used_names.add(out_name.lower())
            target_path = dest_resolved / out_name
            # copyfile copia il contenuto senza propagare eventuali flag di sola lettura dei report protetti.
            shutil.copyfile(src_path, target_path)
            saved.append({
                "id": fid,
                "filename": out_name,
                "path": str(target_path),
                "size": target_path.stat().st_size,
            })
        except Exception as exc:
            errors.append({"id": fid, "error": str(exc)})

    if not saved and errors:
        raise ValueError(errors[0]["error"])
    return {
        "savedCount": len(saved),
        "destinationDir": str(dest_resolved),
        "savedFiles": saved,
        "errors": errors,
    }


def build_export_files_zip(file_ids: list[str], cfg: dict[str, Any] | None = None) -> bytes:
    """Impacchetta più file export selezionati in un archivio ZIP per il download via browser."""
    c = cfg or get_calendar_config()
    clean_ids = [str(fid or "").strip() for fid in (file_ids or []) if str(fid or "").strip()]
    if not clean_ids:
        raise ValueError("Seleziona almeno un file da scaricare.")
    buf = io.BytesIO()
    used_names: set[str] = set()
    added = 0
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for fid in dict.fromkeys(clean_ids):
            meta, src_path = _resolve_downloadable_export_file(fid, c)
            out_name = src_path.name
            if out_name.lower() in used_names:
                stem, suffix = src_path.stem, src_path.suffix
                tag = "_dedicata" if meta["isSecondary"] else "_2"
                out_name = f"{stem}{tag}{suffix}"
                idx = 2
                while out_name.lower() in used_names:
                    out_name = f"{stem}{tag}_{idx}{suffix}"
                    idx += 1
            used_names.add(out_name.lower())
            zf.write(src_path, arcname=out_name)
            added += 1
    if added == 0:
        raise ValueError("Nessun file disponibile per il download.")
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Eliminazione multipla, eliminazione massiva con backup 30 giorni e ripristino
# ---------------------------------------------------------------------------

def delete_events(root: Path, ids: list[str]) -> dict[str, Any]:
    """Elimina più eventi (file JSON) gestendo in modo sicuro eventuali file bloccati.
    Restituisce conteggio, ID eliminati, anni coinvolti ed eventuali file bloccati."""
    startup_safety.assert_version_compatible(root)
    if not check_folder_writable(root):
        raise PermissionError("Cartella calendario in sola lettura: non hai i permessi di modifica.")
    clean_ids = [str(x or "").strip() for x in (ids or [])]
    clean_ids = [x for x in clean_ids if re.fullmatch(r"[A-Za-z0-9_-]{4,64}", x)]
    years: set[int] = set()
    deleted = 0
    deleted_ids: list[str] = []
    locked: list[dict[str, str]] = []
    for safe_id in dict.fromkeys(clean_ids):
        target = _events_dir(root) / f"{safe_id}.json"
        if not target.is_file():
            continue
        ev_years: set[int] = set()
        try:
            ev_years = _event_years(json.loads(target.read_text(encoding="utf-8")))
        except Exception:
            ev_years = set()
        try:
            target.unlink()
            deleted += 1
            deleted_ids.append(safe_id)
            years |= ev_years
        except PermissionError:
            locked.append({
                "format": "json",
                "filename": target.name,
                "reason": "File evento momentaneamente bloccato dalla sincronizzazione SharePoint/OneDrive. Riprova tra qualche secondo.",
            })
        except OSError as exc:
            locked.append({"format": "json", "filename": target.name, "reason": str(exc)})
    if deleted:
        _touch_meta(root, exported=False)
    return {"deletedCount": deleted, "deletedIds": deleted_ids, "years": sorted(years), "locked": locked}


def _trash_dir(root: Path) -> Path:
    """Backup delle eliminazioni massive in SharePoint: `_dati_calendario/_backup_eventi`."""
    return _data_dir(root) / TRASH_SUBDIR


def _legacy_trash_dir(root: Path) -> Path:
    """Vecchia posizione backup (<root>/_backup_eventi), mantenuta in lettura per retrocompatibilità."""
    return root / TRASH_SUBDIR


def _iter_trash_roots(root: Path) -> list[Path]:
    primary = _trash_dir(root)
    legacy = _legacy_trash_dir(root)
    roots: list[Path] = []
    for p in (primary, legacy):
        if p.is_dir():
            roots.append(p)
    return roots


def _resolve_snapshot_dir(root: Path, snapshot_id: str) -> Path | None:
    sid = _valid_snapshot_id(snapshot_id)
    for base in (_trash_dir(root), _legacy_trash_dir(root)):
        cand = base / sid
        if cand.is_dir():
            return cand
    return None


def _summarize_snapshot_events(events_dir: Path, *, limit: int = 200) -> tuple[list[dict[str, Any]], bool]:
    items: list[dict[str, Any]] = []
    if not events_dir.is_dir():
        return ([], False)
    for p in events_dir.glob("*.json"):
        if p.name.startswith("."):
            continue
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(raw, dict):
            continue
        items.append({
            "id": str(raw.get("id") or p.stem),
            "title": str(raw.get("title") or "").strip(),
            "startDate": str(raw.get("startDate") or ""),
            "endDate": str(raw.get("endDate") or raw.get("startDate") or ""),
            "startTime": str(raw.get("startTime") or ""),
            "space": str(raw.get("space") or ""),
            "status": str(raw.get("status") or "confermato"),
        })
    items.sort(key=lambda e: (e["startDate"], e["startTime"] or "99:99", e["title"].lower()))
    truncated = len(items) > limit
    return (items[:limit], truncated)


def _valid_snapshot_id(snapshot_id: str) -> str:
    sid = str(snapshot_id or "").strip()
    if not re.fullmatch(r"\d{8}-\d{6}(?:-\d{1,3})?", sid):
        raise ValueError("Identificativo backup non valido")
    return sid


def create_calendar_backup(
    root: Path,
    cfg: dict[str, Any] | None = None,
    *,
    origin: str = "manual",
    skip_if_empty: bool = True,
    purge_expired: bool = True,
) -> dict[str, Any] | None:
    """Crea un backup completo con timestamp in `_dati_calendario/_backup_eventi/` e applica la retention a 30 giorni."""
    c = cfg or get_calendar_config()
    startup_safety.assert_version_compatible(root)
    if not check_folder_writable(root):
        raise PermissionError("Cartella calendario in sola lettura: impossibile creare il backup.")
    ensure_data_structure(root, c)
    if purge_expired:
        try:
            purge_expired_trash(root)
        except Exception:
            pass
    e_dir = _events_dir(root)
    event_files = [p for p in e_dir.glob("*.json") if not p.name.startswith(".")]
    if not event_files and skip_if_empty:
        return None

    now = dt.datetime.now().replace(microsecond=0)
    base_id = now.strftime("%Y%m%d-%H%M%S")
    snap_id = base_id
    n = 1
    while (_trash_dir(root) / snap_id).exists() or (_legacy_trash_dir(root) / snap_id).exists():
        snap_id = f"{base_id}-{n}"
        n += 1
    snap_dir = _trash_dir(root) / snap_id
    (snap_dir / EVENTS_SUBDIR).mkdir(parents=True, exist_ok=True)

    years: set[int] = set()
    for p in event_files:
        shutil.copy2(p, snap_dir / EVENTS_SUBDIR / p.name)
        try:
            years |= _event_years(json.loads(p.read_text(encoding="utf-8")))
        except Exception:
            pass
    sp_path = _data_dir(root) / SPACES_FILE
    if sp_path.is_file():
        shutil.copy2(sp_path, snap_dir / SPACES_FILE)
    meta_path = _data_dir(root) / META_FILE
    if meta_path.is_file():
        shutil.copy2(meta_path, snap_dir / META_FILE)

    summary, summary_truncated = _summarize_snapshot_events(snap_dir / EVENTS_SUBDIR, limit=50)
    manifest = {
        "id": snap_id,
        "createdAt": now.isoformat(),
        "expiresAt": (now + dt.timedelta(days=TRASH_RETENTION_DAYS)).isoformat(),
        "eventCount": len(event_files),
        "years": sorted(years),
        "origin": str(origin or "manual"),
        "storageLocation": f"{DATA_SUBDIR}/{TRASH_SUBDIR}",
        "eventsSummary": summary,
        "summaryTruncated": summary_truncated,
    }
    _atomic_write_json(snap_dir / "manifest.json", manifest)

    # Verifica integrità del backup prima di proseguire
    if len(list((snap_dir / EVENTS_SUBDIR).glob("*.json"))) != len(event_files):
        shutil.rmtree(snap_dir, ignore_errors=True)
        raise OSError("Backup non riuscito: verifica integrità snapshot fallita.")
    return manifest


def clear_all_events_with_backup(root: Path, cfg: dict[str, Any] | None = None, *, today: dt.date | None = None) -> dict[str, Any]:
    """Elimina TUTTI gli eventi salvando prima un backup in SharePoint (`_dati_calendario/_backup_eventi/`)
    ripristinabile per 30 giorni. Elimina i file export della cartella principale, le cartelle annuali
    dell'anno in corso/futuri e aggiorna report sale e cartella secondaria Centro Sociale; gli anni passati restano intatti.
    """
    c = cfg or get_calendar_config()
    startup_safety.assert_version_compatible(root)
    if not check_folder_writable(root):
        raise PermissionError("Cartella calendario in sola lettura: non hai i permessi di modifica.")
    ensure_data_structure(root, c)
    e_dir = _events_dir(root)
    event_files = [p for p in e_dir.glob("*.json") if not p.name.startswith(".")]
    if not event_files:
        return {"removedCount": 0, "backup": None, "removedFiles": [], "locked": []}

    manifest = create_calendar_backup(root, c, origin="clear_all", skip_if_empty=True, purge_expired=True)
    if manifest is None:
        return {"removedCount": 0, "backup": None, "removedFiles": [], "locked": []}

    removed_events = 0
    locked: list[dict[str, str]] = []
    for p in event_files:
        try:
            p.unlink(missing_ok=True)
            removed_events += 1
        except OSError as exc:
            locked.append({"format": "json", "filename": p.name, "reason": str(exc)})

    removed_files: list[str] = []
    for fmt, p in _export_file_paths(root, c["filePrefix"]).items():
        if p.is_file():
            try:
                p.unlink()
                removed_files.append(p.name)
            except OSError as exc:
                locked.append({"format": fmt, "filename": p.name, "reason": str(exc)})
    cur_year = (today or dt.date.today()).year
    for year in _list_year_folders(root):
        if year >= cur_year:
            removed_files.extend(_remove_year_export_files(root, c["filePrefix"], year, locked))

    try:
        import calendar_space_reports
        removed_files.extend(
            calendar_space_reports.clear_space_reports(
                root,
                cur_year,
                locked,
                groups=calendar_space_reports.PRIMARY_SPACE_REPORT_GROUPS,
            )
        )
    except Exception as exc:
        locked.append({"format": "space_reports", "filename": str(root), "reason": str(exc)})

    for target in SECONDARY_SPACE_TARGETS:
        sec_dir = str(c.get(target["cfgKey"]) or "").strip()
        if sec_dir:
            try:
                import calendar_space_reports
                removed_files.extend(
                    calendar_space_reports.clear_space_reports(
                        Path(sec_dir),
                        cur_year,
                        locked,
                        groups={target["groupKey"]},
                        protect_readonly=True,
                    )
                )
            except Exception as exc:
                locked.append({"format": target["syncTarget"], "filename": sec_dir, "reason": str(exc)})

    local_state = _load_local_sync_state(root)
    if local_state:
        for target in SECONDARY_SPACE_TARGETS:
            files_key = target["stateFilesKey"]
            prev_sec = dict(local_state.get(files_key) or {})
            kept_sec: dict[str, str] = {}
            for rel, h_val in prev_sec.items():
                if "/" in rel:
                    yr_part = rel.split("/", 1)[0]
                    if yr_part.isdigit() and int(yr_part) < cur_year:
                        kept_sec[rel] = h_val
            local_state[files_key] = kept_sec
        local_state["eventsFingerprint"] = compute_events_fingerprint(root)
        _save_local_sync_state(root, local_state)

    _touch_meta(root, exported=False)
    return {"removedCount": removed_events, "backup": manifest, "removedFiles": removed_files, "locked": locked}


def list_trash_snapshots(root: Path) -> list[dict[str, Any]]:
    roots = _iter_trash_roots(root)
    if not roots:
        return []
    now = dt.datetime.now()
    legacy_root = _legacy_trash_dir(root)
    seen_ids: set[str] = set()
    out: list[dict[str, Any]] = []
    for base in roots:
        for child in base.iterdir():
            if child.name in seen_ids:
                continue
            man_path = child / "manifest.json"
            if not child.is_dir() or not man_path.is_file():
                continue
            try:
                man = json.loads(man_path.read_text(encoding="utf-8"))
                expires = dt.datetime.fromisoformat(str(man.get("expiresAt")))
            except Exception:
                continue
            if expires <= now:
                continue
            seen_ids.add(child.name)
            man["id"] = child.name
            man["daysLeft"] = max(0, (expires - now).days)
            man["legacy"] = (base == legacy_root)
            if not isinstance(man.get("eventsSummary"), list):
                summary, trunc = _summarize_snapshot_events(child / EVENTS_SUBDIR, limit=50)
                man["eventsSummary"] = summary
                man["summaryTruncated"] = trunc
            out.append(man)
    out.sort(key=lambda m: str(m.get("createdAt") or ""), reverse=True)
    return out


def get_trash_snapshot_details(root: Path, snapshot_id: str) -> dict[str, Any]:
    """Restituisce metadati e lista completa (ordinata) degli eventi salvati in un backup per ispezione Time-Machine."""
    snap_dir = _resolve_snapshot_dir(root, snapshot_id)
    if snap_dir is None or not (snap_dir / "manifest.json").is_file():
        raise FileNotFoundError("Backup non trovato o già eliminato.")
    man = json.loads((snap_dir / "manifest.json").read_text(encoding="utf-8"))
    expires = dt.datetime.fromisoformat(str(man.get("expiresAt")))
    now = dt.datetime.now()
    man["id"] = snap_dir.name
    man["daysLeft"] = max(0, (expires - now).days)
    man["expired"] = expires <= now
    events, truncated = _summarize_snapshot_events(snap_dir / EVENTS_SUBDIR, limit=1000)
    return {
        "snapshot": man,
        "events": events,
        "truncated": truncated,
    }


def purge_expired_trash(root: Path, *, now: dt.datetime | None = None) -> int:
    """Elimina definitivamente i backup più vecchi di 30 giorni."""
    roots = _iter_trash_roots(root)
    if not roots:
        return 0
    ref = now or dt.datetime.now()
    legacy_root = _legacy_trash_dir(root)
    removed = 0
    for base in roots:
        for child in list(base.iterdir()):
            man_path = child / "manifest.json"
            if not child.is_dir() or not man_path.is_file():
                continue
            try:
                expires = dt.datetime.fromisoformat(str(json.loads(man_path.read_text(encoding="utf-8")).get("expiresAt")))
            except Exception:
                continue
            if expires <= ref:
                shutil.rmtree(child, ignore_errors=True)
                removed += 1
        if base == legacy_root:
            try:
                if base.is_dir() and not any(base.iterdir()):
                    base.rmdir()
            except OSError:
                pass
    return removed


def restore_trash_snapshot(root: Path, snapshot_id: str) -> dict[str, Any]:
    """Ripristina gli eventi di un backup, saltando quelli già presenti (stesso id o doppione)."""
    startup_safety.assert_version_compatible(root)
    if not check_folder_writable(root):
        raise PermissionError("Cartella calendario in sola lettura: non hai i permessi di modifica.")
    sid = _valid_snapshot_id(snapshot_id)
    snap_dir = _resolve_snapshot_dir(root, sid)
    snap_events_dir = (snap_dir / EVENTS_SUBDIR) if snap_dir else None
    if snap_dir is None or snap_events_dir is None or not snap_events_dir.is_dir():
        raise FileNotFoundError("Backup non trovato o già eliminato.")
    man_path = snap_dir / "manifest.json"
    if man_path.is_file():
        try:
            expires = dt.datetime.fromisoformat(str(json.loads(man_path.read_text(encoding="utf-8")).get("expiresAt")))
            if expires <= dt.datetime.now():
                raise ValueError("Questo backup ha superato i 30 giorni ed è scaduto.")
        except ValueError:
            raise
        except Exception:
            pass
    ensure_data_structure(root)
    spaces = load_spaces(root)
    existing = load_events(root, spaces)
    existing_ids = {e["id"] for e in existing}
    restored = 0
    skipped = 0
    for p in sorted(snap_events_dir.glob("*.json")):
        try:
            ev = normalize_event(json.loads(p.read_text(encoding="utf-8")), spaces)
        except Exception:
            continue
        if ev["id"] in existing_ids or any(_are_duplicate_events(ev, ex) for ex in existing):
            skipped += 1
            continue
        _atomic_write_json(_events_dir(root) / f"{ev['id']}.json", ev)
        existing.append(ev)
        existing_ids.add(ev["id"])
        restored += 1
    if restored:
        _touch_meta(root, exported=False)
    return {"restoredCount": restored, "skippedCount": skipped, "snapshotId": sid}


def delete_trash_snapshot(root: Path, snapshot_id: str) -> bool:
    startup_safety.assert_version_compatible(root)
    if not check_folder_writable(root):
        raise PermissionError("Cartella calendario in sola lettura: non hai i permessi di modifica.")
    sid = _valid_snapshot_id(snapshot_id)
    deleted_any = False
    for base in (_trash_dir(root), _legacy_trash_dir(root)):
        target = base / sid
        if target.is_dir():
            shutil.rmtree(target)
            deleted_any = True
        if base == _legacy_trash_dir(root):
            try:
                if base.is_dir() and not any(base.iterdir()):
                    base.rmdir()
            except OSError:
                pass
    return deleted_any


def delete_all_trash(root: Path) -> int:
    startup_safety.assert_version_compatible(root)
    if not check_folder_writable(root):
        raise PermissionError("Cartella calendario in sola lettura: non hai i permessi di modifica.")
    removed = 0
    for snap in list_trash_snapshots(root):
        if delete_trash_snapshot(root, snap["id"]):
            removed += 1
    return removed


# ---------------------------------------------------------------------------
# 4. Importatore intelligente da PDF e DOCX (formato Comune di Salò)
# ---------------------------------------------------------------------------

_SPACE_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"sala\s+(?:dei\s+)?provveditori", re.I), "Sala Provveditori"),
    (re.compile(r"sala\s+giunta", re.I), "Sala Giunta"),
    (re.compile(r"sala\s+consigli(?:o|are)", re.I), "Sala Consiglio"),
    (re.compile(r"sala\s+appalti", re.I), "Sala Appalti"),
    (re.compile(r"biblioteca[^\n]*spazio\s+bimbi|spazio\s+bimbi", re.I), "Biblioteca Spazio Bimbi"),
    (re.compile(r"biblioteca[^\n]*salotto\s+cultura|salotto\s+cultura", re.I), "Biblioteca Salotto Cultura"),
    (re.compile(r"biblioteca[^\n]*auditorium|\bbiblioteca\b", re.I), "Biblioteca Auditorium"),
    (re.compile(r"auditorium[^\n]*ceccato|\bal\s+ceccato\b|\bceccato\b", re.I), "Auditorium P. Ceccato"),
    (re.compile(r"centro\s+sociale[^\n]*saletta\s+di\s+ritrovo", re.I), "Centro Sociale Saletta di ritrovo"),
    (re.compile(r"centro\s+sociale[^\n]*saletta\s+bar", re.I), "Centro Sociale Saletta Bar"),
    (re.compile(r"centro\s+sociale[^\n]*palestra", re.I), "Centro Sociale Palestra"),
    (re.compile(r"centro\s+sociale[^\n]*locale\s+adiacente", re.I), "Centro Sociale Locale adiacente alla segreteria"),
    (re.compile(r"centro\s+sociale[^\n]*segreteria", re.I), "Centro Sociale Segreteria"),
    (re.compile(r"centro\s+sociale", re.I), "Centro Sociale Sala Conferenze"),
    (re.compile(r"piazza\s+vittoria", re.I), "Piazza Vittoria"),
    (re.compile(r"fossa\s+piazza\s+v(?:ittorio)?\.?\s*emanuele|fossa\s*-\s*piazza", re.I), "Fossa - Piazza V. Emanuele II"),
    (re.compile(r"piazza\s+v(?:ittorio)?\.?\s*emanuele", re.I), "Fossa - Piazza V. Emanuele II"),
    (re.compile(r"piazza\s+serenissima", re.I), "Piazza Serenissima"),
    (re.compile(r"\bduomo\b", re.I), "Duomo"),
    (re.compile(r"giardino\s+baden\s+powell", re.I), "Giardino Baden Powell"),
    (re.compile(r"lungolago|centro\s+storico|vie\s+di\s+sal[oò]", re.I), "Centro storico / Lungolago"),
    (re.compile(r"\bon\s*line\b", re.I), "On line"),
    (re.compile(r"sala\s+da\s+definire", re.I), "Da definire"),
]

_MONTH_HEADER_RE = re.compile(
    r"^(GENNAIO|FEBBRAIO|MARZO|APRILE|MAGGIO|GIUGNO|LUGLIO|AGOSTO|SETTEMBRE|OTTOBRE|NOVEMBRE|DICEMBRE)\s+(20\d{2})$",
    re.I,
)
_WEEKDAY_HEAD_RE = re.compile(
    r"^(?:(?:luned[iì]|marted[iì]|mercoled[iì]|gioved[iì]|venerd[iì]|sabato|domenica|merc)\b\s*\d{1,2}\b|"
    r"\d{1,2}\s+(?:gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)\b|"
    r"\d{1,2}/\d{2}/20\d{2}|"
    r"da\s+(?:luned[iì]|marted[iì]|mercoled[iì]|gioved[iì]|venerd[iì]|sabato|domenica)\s+\d{1,2})",
    re.I,
)
_EMPTY_WEEKDAY_ONLY_RE = re.compile(
    r"^(?:lun|mar|mer|gio|ven|sab|dom|luned[iì]|marted[iì]|mercoled[iì]|gioved[iì]|venerd[iì]|sabato|domenica)(?:\s+\d{1,2}\s+[a-z]+\s+20\d{2})?$",
    re.I,
)
_TIME_RANGE_RE = re.compile(r"dall[ea]\s+(?:ore\s+)?(\d{1,2}[.:]\d{2})\s*(?:alle|-|–)\s*(?:ore\s+)?(\d{1,2}[.:]\d{2})", re.I)
_TIME_SINGLE_RE = re.compile(r"(?:\bore\b|\bdall[ea]\b|\|)\s*(\d{1,2}[.:]\d{2})", re.I)
_TIME_BARE_RE = re.compile(r"\b(\d{1,2}[.:]\d{2})\b")
_RAIN_BACKUP_RE = re.compile(r"(?:in\s+caso\s+di\s+pioggia|pioggia\s*:)\s*([^\n]+)", re.I)
_SPAN_DAYS_RE = re.compile(
    r"da\s+(?:[a-zàèéìòù]+\s+)?(\d{1,2})\s+(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)\s+a\s+(?:[a-zàèéìòù]+\s+)?(\d{1,2})(?:\s+(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre))?",
    re.I,
)


def _detect_space_in_text(text: str) -> tuple[str, str]:
    backup = ""
    m_rain = _RAIN_BACKUP_RE.search(text)
    cleaned_for_main = text
    if m_rain:
        for pat, sp_name in _SPACE_PATTERNS:
            if pat.search(m_rain.group(1)):
                backup = sp_name
                break
        cleaned_for_main = _RAIN_BACKUP_RE.sub("", text)
    for pat, sp_name in _SPACE_PATTERNS:
        if pat.search(cleaned_for_main):
            return (sp_name, backup)
    return ("", backup)


def _build_event_from_block(
    day_date: dt.date,
    lines: list[tuple[str, bool]],
    service_note: str,
    spaces: list[dict[str, Any]],
    *,
    extra_time: str = "",
    extra_tags: str = "",
    anc_text: str = "",
    force_draft: bool = False,
) -> dict[str, Any] | None:
    clean_lines = [(re.sub(r"\s+", " ", t).strip(), is_red) for t, is_red in lines if t and t.strip()]
    if not clean_lines:
        return None
    full_text = "\n".join(t for t, _ in clean_lines)
    if _EMPTY_WEEKDAY_ONLY_RE.fullmatch(full_text.strip()):
        return None

    red_ratio = sum(1 for _, r in clean_lines if r) / max(1, len(clean_lines))
    is_draft = force_draft or red_ratio >= 0.45 or "??" in full_text

    # Estrai orari (prima dalla colonna Orario dedicata, poi dal testo blocco)
    start_time = ""
    end_time = ""
    opening_time = ""
    time_sources = ([extra_time] if extra_time and extra_time.strip() not in ("—", "-") else []) + [l for l, _ in clean_lines]
    for line in time_sources:
        if "apertura" in line.lower() and _TIME_RANGE_RE.search(line):
            opening_time = line
            continue
        m_rng = _TIME_RANGE_RE.search(line)
        if m_rng and not start_time:
            start_time = _normalize_time(m_rng.group(1))
            end_time = _normalize_time(m_rng.group(2))
        elif not start_time:
            m_s = _TIME_SINGLE_RE.search(line)
            if m_s:
                start_time = _normalize_time(m_s.group(1))
    if not start_time:
        m_b = _TIME_BARE_RE.search(extra_time or full_text)
        if m_b:
            start_time = _normalize_time(m_b.group(1))

    # Categoria
    low_full = full_text.lower()
    if re.search(r"\bmatrimoni[o]?\b", low_full):
        category = "matrimonio"
    elif re.search(r"\bchiusura\b|\bsmontaggio\b", low_full):
        category = "chiusura"
    elif re.fullmatch(r"(?:pasqua|pasquetta|natale|capodanno|ferragosto|epifania)", low_full.strip()):
        category = "festivita"
    elif any(k in low_full for k in ("commissione", "segretario", "ccnl", "ufficio demografici", "corso anusca", "riservata per")):
        category = "istituzionale"
    elif any(k in low_full for k in ("triathlon", "millemiglia", "mercatin", "festa di capodanno", "fuochi", "carnevale", "botanica", "neon run", "family party", "vivi salò", "magnifica salodium", "piazza")):
        category = "manifestazione"
    else:
        category = "evento"

    space_name, backup_space = _detect_space_in_text(full_text)

    # Titolo e descrizione: rimuovi la riga iniziale di sola data/orario e le righe di solo nome sala
    body_lines: list[str] = []
    skip_next_space_cont = False
    for idx, (line, _) in enumerate(clean_lines):
        if skip_next_space_cont:
            skip_next_space_cont = False
            if space_name and line.lower().strip(" .:") in space_name.lower():
                continue
        if idx == 0 and _WEEKDAY_HEAD_RE.match(line):
            # Se la riga contiene anche testo dopo la data/orario (es. "corso tema cinema..."), tienila!
            stripped_head = re.sub(
                r"^(?:(?:luned[iì]|marted[iì]|mercoled[iì]|gioved[iì]|venerd[iì]|sabato|domenica|merc)\s+)?"
                r"(?:\d{1,2}(?:/\d{2}/20\d{2}|\s+[a-zàèéìòù]+(?:\s+20\d{2})?))\s*"
                r"(?:(?:\||-|–)\s*)?"
                r"(?:(?:dall[ea]\s+(?:ore\s+)?\d{1,2}[.:]\d{2}\s*(?:alle|-|–)\s*(?:ore\s+)?\d{1,2}[.:]\d{2})|"
                r"(?:(?:alle\s+)?ore\s+\d{1,2}[.:]\d{2})|"
                r"(?:sera|mattina|pomeriggio))?",
                "",
                line,
                flags=re.I,
            ).strip(" |-–:")
            stripped_head = re.sub(r"^(?:(?:alle\s+)?ore\s+\d{1,2}[.:]\d{2}|dall[ea]\s+\d{1,2}[.:]\d{2}\s+alle\s+\d{1,2}[.:]\d{2})\s*", "", stripped_head, flags=re.I).strip(" |-–:")
            if len(stripped_head) >= 4:
                body_lines.append(stripped_head)
            continue
        if _SPAN_DAYS_RE.fullmatch(line.strip()):
            continue
        # Rimuovi eventuale prefisso "Sala provveditori" appiccicato al titolo ("Sala provveditoriMOSTRA...")
        cleaned_line = re.sub(r"^(?:sala\s+(?:dei\s+)?provveditori)\s*(?=[A-Z])", "", line, flags=re.I).strip()
        if not cleaned_line:
            continue
        # Se la riga inizia con "Luogo:" (nuovo formato export), saltala (e l'eventuale continuazione a capo)
        if re.match(r"^luogo\s*:", cleaned_line, flags=re.I):
            skip_next_space_cont = True
            continue
        # Se la riga è esattamente solo il nome dello spazio, non usarla come titolo
        place_probe = cleaned_line.lower().replace("presso l'", "").replace("presso ", "").strip(" .:")
        if not place_probe:
            continue
        if space_name and place_probe in (
            space_name.lower(),
            "biblioteca",
            "sala provveditori",
            "sala dei provveditori",
            "sala consiglio",
            "sala consigliare",
            "sala giunta",
            "centro sociale",
            "auditorium ceccato",
            "auditorium p. ceccato del battisti",
            "duomo",
            "on line",
            "sala da definire",
        ):
            continue
        if opening_time and cleaned_line == opening_time:
            continue
        if _RAIN_BACKUP_RE.search(cleaned_line):
            continue
        if re.fullmatch(
            r"(?:(?:\||-|–)\s*)?(?:(?:alle\s+)?ore\s+\d{1,2}[.:]\d{2}|dall[ea]\s+(?:ore\s+)?\d{1,2}[.:]\d{2}(?:\s*(?:alle|-|–)\s*(?:ore\s+)?\d{1,2}[.:]\d{2})?)",
            cleaned_line,
            flags=re.I,
        ):
            continue
        body_lines.append(cleaned_line)

    if category == "matrimonio":
        title = "Matrimonio"
        extra_desc = " · ".join(l for l in body_lines if l.lower() != "matrimonio")
    elif body_lines:
        title = body_lines[0]
        extra_desc = "\n".join(body_lines[1:])
    else:
        title = clean_lines[0][0]
        extra_desc = ""

    # Estrai organizzatore se presente ("a cura di ...")
    organizer = ""
    m_org = re.search(r"a\s+cura\s+d(?:i|ell['’])\s*([^\n]+)", extra_desc, re.I)
    if m_org:
        organizer = m_org.group(0).strip()

    end_date = day_date
    m_span = _SPAN_DAYS_RE.search(full_text)
    if m_span:
        try:
            m1 = MONTH_NAME_TO_NUM.get(m_span.group(2).lower(), day_date.month)
            d2 = int(m_span.group(3))
            m2 = MONTH_NAME_TO_NUM.get((m_span.group(4) or m_span.group(2)).lower(), m1)
            y2 = day_date.year + (1 if m2 < m1 else 0)
            cand_end = dt.date(y2, m2, d2)
            if cand_end >= day_date:
                end_date = cand_end
        except ValueError:
            pass

    parsed_tags = [m.group(1) for m in re.finditer(r"#([A-Za-zÀ-ÖØ-öø-ÿ0-9_-]{2,40})", extra_tags or "")]
    anc_clean = re.sub(r"^\s*ANC\s*", "", (anc_text or "").strip(), flags=re.I).strip(" -–—:")
    anc_req = bool((anc_text or "").strip()) or ("anc" in (service_note or "").lower())
    clean_internal = re.sub(r"\bDA\s+CONFERMARE\b", "", (service_note or ""), flags=re.I).strip(" -–—·")

    payload: dict[str, Any] = {
        "title": title,
        "description": extra_desc,
        "startDate": day_date.isoformat(),
        "endDate": end_date.isoformat(),
        "startTime": start_time,
        "endTime": end_time,
        "openingTime": opening_time,
        "space": space_name,
        "backupSpace": backup_space,
        "category": category,
        "status": "da_confermare" if is_draft else "confermato",
        "organizer": organizer,
        "tags": parsed_tags,
    }
    if anc_text:
        payload["ancRequested"] = True
        payload["ancNotes"] = anc_clean
        payload["internalNotes"] = clean_internal
    else:
        payload["serviceNote"] = clean_internal
        if anc_req:
            payload["ancRequested"] = True

    return normalize_event(payload, spaces)


def _split_day_lines_into_blocks(lines: list[tuple[str, bool, float]]) -> list[list[tuple[str, bool]]]:
    """Divide le righe di una cella giorno in uno o più blocchi evento."""
    if not lines:
        return []
    blocks: list[list[tuple[str, bool]]] = []
    cur: list[tuple[str, bool]] = []
    prev_y: float | None = None
    prev_red: bool | None = None

    for text, is_red, y in lines:
        starts_new = False
        if cur:
            gap = (y - prev_y) if prev_y is not None else 0.0
            if gap > 22.0:
                starts_new = True
            elif _WEEKDAY_HEAD_RE.match(text) and not (len(cur) == 1 and re.search(r"\bchiusura\b|\bsmontaggio\b", cur[0][0], re.I) is None and False):
                # Nuova intestazione di data/giorno -> nuovo evento nella stessa cella
                starts_new = True
            elif prev_red is not None and is_red != prev_red and gap > 14.0:
                starts_new = True
        if starts_new and cur:
            blocks.append(cur)
            cur = []
        cur.append((text, is_red))
        prev_y = y
        prev_red = is_red
    if cur:
        blocks.append(cur)
    return blocks


def _merge_multiday_duplicates(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Unisce eventi identici copiati su giorni consecutivi (es. Mostra Isola del Garda 16-24 gen, Salò Botanica, Carnevale)."""
    events_sorted = sorted(events, key=lambda e: (e["startDate"], e["title"].lower()))
    merged: list[dict[str, Any]] = []
    for ev in events_sorted:
        norm_title = re.sub(r"\s+", " ", ev["title"].strip().lower())
        norm_space = ev.get("space", "").strip().lower()
        ev_start = _parse_iso_date(ev["startDate"])
        ev_end = _parse_iso_date(ev["endDate"])
        matched = None
        for prev in reversed(merged):
            p_title = re.sub(r"\s+", " ", prev["title"].strip().lower())
            p_space = prev.get("space", "").strip().lower()
            if p_title != norm_title or p_space != norm_space:
                continue
            if prev.get("startTime", "") != ev.get("startTime", ""):
                continue
            p_start = _parse_iso_date(prev["startDate"])
            p_end = _parse_iso_date(prev["endDate"])
            # Se cade dentro il range esistente o è il giorno subito successivo -> fondi!
            if p_start <= ev_start <= p_end + dt.timedelta(days=1):
                matched = prev
                break
        if matched is not None:
            m_end = _parse_iso_date(matched["endDate"])
            if ev_end > m_end:
                matched["endDate"] = ev_end.isoformat()
            if not matched.get("serviceNote") and ev.get("serviceNote"):
                matched["serviceNote"] = ev["serviceNote"]
            if len(ev.get("description", "")) > len(matched.get("description", "")):
                matched["description"] = ev["description"]
        else:
            merged.append(ev)
    return merged


def _extract_day_number_from_cell(text: str, max_d: int) -> int | None:
    cleaned = re.sub(r"\b20\d{2}\b", "", text or "").strip()
    m = re.match(r"^(\d{1,2})\b", cleaned) or re.search(r"\b(\d{1,2})\b", cleaned)
    if not m:
        return None
    num = int(m.group(1))
    return num if 1 <= num <= max_d else None


_MONTH_SHORT_TO_NUM = {m: i for i, m in enumerate(MONTHS_SHORT_IT) if i > 0}
_LAND_ROW_START_RE = re.compile(r"^(GEN|FEB|MAR|APR|MAG|GIU|LUG|AGO|SET|OTT|NOV|DIC)\s+(20\d{2})$", re.I)
_LAND_EMPTY_ROW_RE = re.compile(r"^(GEN|FEB|MAR|APR|MAG|GIU|LUG|AGO|SET|OTT|NOV|DIC)\s+(20\d{2})\s*·", re.I)


def _parse_landscape_calendar_pdf(doc: Any, sp_list: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Estrae gli eventi dal formato PDF orizzontale a 6 (o 4) colonne generato da Assistente PA."""
    parsed_events: list[dict[str, Any]] = []

    # Determina e memorizza le coordinate X delle colonne una sola volta su tutto il documento
    # (le pagine di continuazione di un mese non ripetono l'intestazione colonne in fitz.Story)
    c1 = c2 = c3 = c4 = c5 = None
    doc_has_six_col = False

    for page_idx, page in enumerate(doc):
        w = float(page.rect.width or 842.0)
        h = float(page.rect.height or 595.0)
        if w <= h:
            continue

        d = page.get_text("dict")
        items: list[tuple[float, float, str, bool]] = []
        for block in d.get("blocks", []):
            if block.get("type") != 0:
                continue
            for line in block.get("lines", []):
                spans = line.get("spans", [])
                if not spans:
                    continue
                txt = "".join(s.get("text", "") for s in spans).strip()
                if not txt:
                    continue
                x0 = float(line["bbox"][0])
                y0 = float(line["bbox"][1])
                if y0 > h - 30.0 and "Pagina " in txt:
                    continue
                red_c = 0
                tot_c = 0
                for sp in spans:
                    st = sp.get("text", "").strip()
                    if not st:
                        continue
                    ci = int(sp.get("color", 0))
                    rr, gg, bb = (ci >> 16) & 0xFF, (ci >> 8) & 0xFF, ci & 0xFF
                    tot_c += len(st)
                    if rr >= 150 and gg <= 85 and bb <= 85:
                        red_c += len(st)
                is_red = tot_c > 0 and (red_c / tot_c) >= 0.45
                items.append((y0, x0, txt, is_red))

        if not items:
            continue
        # Salta copertina
        if page_idx == 0 and any("ULTIMO AGGIORNAMENTO" in t.upper() or "CALENDARIO EVENTI" in t.upper() for _, _, t, _ in items):
            if not any(_LAND_ROW_START_RE.match(t) for _, _, t, _ in items):
                continue

        if any(t.upper() == "ANC" or t.upper() == "NOTE" for _, _, t, _ in items):
            doc_has_six_col = True

        if c1 is None:
            margin = 26.0
            usable = max(200.0, w - 2.0 * margin)
            if doc_has_six_col:
                c1 = margin + usable * 0.11
                c2 = margin + usable * 0.24
                c3 = margin + usable * 0.61
                c4 = margin + usable * 0.74
                c5 = margin + usable * 0.87
            else:
                c1 = margin + usable * 0.13
                c2 = margin + usable * 0.29
                c3 = margin + usable * 0.83
                c4 = w + 10.0
                c5 = w + 10.0

        # Trova le coordinate Y delle righe intestazione colonne ("DATA") e aggiorna c1..c5 solo da quelle righe
        hdr_ys = [hy for hy, hx, ht, _ in items if ht == "DATA" and hx < margin + 30.0]
        if hdr_ys:
            for hy, hx, ht, _ in items:
                if not any(abs(hy - y_ref) <= 4.0 for y_ref in hdr_ys):
                    continue
                hu = ht.upper()
                if hu.startswith("ORARIO"):
                    c1 = hx - 4.0
                elif hu.startswith("EVENTO"):
                    c2 = hx - 4.0
                elif hu == "TAG":
                    c3 = hx - 4.0
                elif hu == "ANC":
                    c4 = hx - 4.0
                elif hu == "NOTE":
                    c5 = hx - 4.0

        # Individua tutti i confini verticali (righe evento, righe vuote, intestazioni mese/colonna, fascia prolungati)
        boundaries: list[tuple[float, str, int, int]] = []
        for y0, x0, txt, _ in items:
            if x0 < c1 + 4.0:
                m_ev = _LAND_ROW_START_RE.match(txt)
                if m_ev:
                    mo = _MONTH_SHORT_TO_NUM.get(m_ev.group(1).upper(), 0)
                    yr = int(m_ev.group(2))
                    if mo:
                        boundaries.append((y0, "event", yr, mo))
                        continue
                if _LAND_EMPTY_ROW_RE.match(txt):
                    boundaries.append((y0, "sep", 0, 0))
                    continue
                if txt.upper() == "DATA" or txt.upper().startswith("EVENTI PROLUNGATI") or _MONTH_HEADER_RE.match(txt):
                    boundaries.append((y0, "sep", 0, 0))
                    continue

        boundaries.sort(key=lambda b: b[0])
        for b_idx, (y_start, kind, yr, mo) in enumerate(boundaries):
            if kind != "event":
                continue
            y_end = boundaries[b_idx + 1][0] - 2.5 if b_idx + 1 < len(boundaries) else h - 30.0
            band = [it for it in items if (y_start - 3.0) <= it[0] < y_end]
            band.sort(key=lambda it: (round(it[0] / 2.5), it[1]))

            date_txts: list[str] = []
            time_txts: list[str] = []
            ev_lines: list[tuple[str, bool]] = []
            tag_txts: list[str] = []
            anc_txts: list[str] = []
            note_txts: list[str] = []

            for _y, x0, txt, is_red in band:
                if x0 < c1:
                    date_txts.append(txt)
                elif x0 < c2:
                    time_txts.append(txt)
                elif x0 < c3:
                    ev_lines.append((txt, is_red))
                elif x0 < c4:
                    tag_txts.append(txt)
                elif x0 < c5:
                    anc_txts.append(txt)
                else:
                    note_txts.append(txt)

            if not ev_lines:
                continue
            max_d = pycal.monthrange(yr, mo)[1]
            day_num = _extract_day_number_from_cell(" ".join(date_txts), max_d)
            if day_num is None:
                continue
            day_date = dt.date(yr, mo, day_num)
            time_txt = " ".join(time_txts).strip()
            tag_txt = " ".join(tag_txts).strip()
            anc_txt = " ".join(anc_txts).strip()
            note_txt = " ".join(note_txts).strip()
            is_draft = ("da confermare" in re.sub(r"\s+", " ", note_txt.lower())) or bool(ev_lines and ev_lines[0][1])

            ev = _build_event_from_block(
                day_date,
                ev_lines,
                note_txt,
                sp_list,
                extra_time=time_txt,
                extra_tags=tag_txt,
                anc_text=anc_txt,
                force_draft=is_draft,
            )
            if ev:
                parsed_events.append(ev)

    return _merge_multiday_duplicates(parsed_events)


def parse_calendar_pdf(pdf_bytes: bytes, spaces: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Estrae gli eventi da PDF calendario (delegato al motore modulare calendar_importers)."""
    import calendar_importers

    sp_list = spaces or DEFAULT_SPACES
    return list(calendar_importers.parse_pdf_detailed(pdf_bytes, sp_list).get("events") or [])


def parse_calendar_docx(docx_bytes: bytes, spaces: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Estrae gli eventi da Word (.docx) calendario (delegato al motore modulare calendar_importers)."""
    import calendar_importers

    sp_list = spaces or DEFAULT_SPACES
    return list(calendar_importers.parse_docx_detailed(docx_bytes, sp_list).get("events") or [])


def _event_fingerprint(ev: dict[str, Any]) -> str:
    raw = "|".join([
        ev.get("startDate", ""),
        ev.get("endDate", ""),
        ev.get("startTime", ""),
        re.sub(r"\s+", " ", ev.get("title", "").strip().lower()),
        ev.get("space", "").strip().lower(),
    ])
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def import_events_from_bytes(
    filename: str,
    file_bytes: bytes,
    root: Path | None = None,
    *,
    commit: bool = False,
    mode: str = "auto",
    operator: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Importa un calendario completo o singoli eventi da PDF, DOCX, Excel, ICS/ICAL/VCS, CSV/TSV, JSON o XML.

    Supporta valutazione automatica Locale -> AI (`mode="auto"`), solo locale (`mode="local"`) o AI forzata (`mode="ai"`).
    """
    import calendar_importers

    spaces = load_spaces(root) if (root and root.is_dir()) else [dict(s) for s in DEFAULT_SPACES]
    parsed_res = calendar_importers.parse_calendar_file(filename, file_bytes, spaces, mode=mode)
    parsed = list(parsed_res.get("events") or [])
    source_kind = str(parsed_res.get("sourceKind") or "")

    existing = load_events(root, spaces) if (root and root.is_dir()) else []
    used_ids: set[str] = {e["id"] for e in existing}

    to_add: list[dict[str, Any]] = []
    skipped_duplicates = 0
    for ev in parsed:
        is_dup = any(_are_duplicate_events(ev, ex) for ex in existing) or any(
            _are_duplicate_events(ev, prev) for prev in to_add
        )
        if is_dup:
            skipped_duplicates += 1
            continue
        if not ev.get("id") or ev["id"] in used_ids:
            ev = dict(ev)
            ev["id"] = f"evt_{ev['startDate'].replace('-', '')}_{uuid.uuid4().hex[:8]}"
        used_ids.add(ev["id"])
        to_add.append(ev)

    imported_count = 0
    if commit:
        if not root or not root.is_dir():
            raise ValueError("Configura prima la cartella SharePoint del calendario.")
        startup_safety.assert_version_compatible(root)
        if not check_folder_writable(root):
            raise PermissionError("Cartella calendario in sola lettura: impossibile importare eventi.")
        ensure_data_structure(root)
        now_iso = _now_iso()
        audit_now = _build_operator_audit(operator, timestamp=now_iso)
        for ev in to_add:
            ev["updatedAt"] = now_iso
            if audit_now is not None:
                ev["created_by"] = dict(audit_now)
                ev["updated_by"] = dict(audit_now)
            else:
                ev.pop("created_by", None)
                ev.pop("updated_by", None)
            _atomic_write_json(_events_dir(root) / f"{ev['id']}.json", ev)
            imported_count += 1
        if imported_count > 0:
            _touch_meta(root, exported=False)

    return {
        "sourceKind": source_kind,
        "detectedFormat": parsed_res.get("detectedFormat", source_kind.upper()),
        "engineUsed": parsed_res.get("engineUsed", "local"),
        "aiReason": parsed_res.get("aiReason", ""),
        "modelUsed": parsed_res.get("modelUsed", ""),
        "providerUsed": parsed_res.get("providerUsed", ""),
        "ocrUsed": bool(parsed_res.get("ocrUsed", False)),
        "extractedFromP7m": bool(parsed_res.get("extractedFromP7m", False)),
        "originalFilename": str(parsed_res.get("originalFilename") or ""),
        "warnings": list(parsed_res.get("warnings") or []),
        "parsedCount": len(parsed),
        "newCount": len(to_add),
        "duplicateCount": skipped_duplicates,
        "importedCount": imported_count,
        "events": to_add if not commit else [],
        "preview": [
            {
                "id": e["id"],
                "startDate": e["startDate"],
                "endDate": e["endDate"],
                "startTime": e["startTime"],
                "endTime": e["endTime"],
                "title": e["title"],
                "description": e["description"],
                "space": e["space"],
                "spaceColor": e["spaceColor"],
                "category": e["category"],
                "nature": e["nature"],
                "visibility": e["visibility"],
                "status": e["status"],
                "organizer": e["organizer"],
                "ancRequested": e["ancRequested"],
                "ancNotes": e["ancNotes"],
                "internalNotes": e["internalNotes"],
                "serviceNote": e["serviceNote"],
            }
            for e in to_add[:500]
        ],
    }


def commit_imported_events(
    root: Path,
    raw_events: list[dict[str, Any]],
    *,
    operator: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Salva nel calendario esclusivamente gli eventi selezionati/confermati dall'utente in anteprima import."""
    if not root or not root.is_dir():
        raise ValueError("Configura prima la cartella SharePoint del calendario.")
    startup_safety.assert_version_compatible(root)
    if not check_folder_writable(root):
        raise PermissionError("Cartella calendario in sola lettura: impossibile importare eventi.")
    if not isinstance(raw_events, list):
        raise ValueError("Elenco eventi da importare non valido.")

    ensure_data_structure(root)
    spaces = load_spaces(root)
    existing = load_events(root, spaces)
    used_ids: set[str] = {e["id"] for e in existing}

    imported_count = 0
    skipped_duplicates = 0
    added: list[dict[str, Any]] = []
    now_iso = _now_iso()
    audit_now = _build_operator_audit(operator, timestamp=now_iso)

    for raw in raw_events:
        if not isinstance(raw, dict):
            continue
        ev = normalize_event(raw, spaces)
        is_dup = any(_are_duplicate_events(ev, ex) for ex in existing) or any(
            _are_duplicate_events(ev, prev) for prev in added
        )
        if is_dup:
            skipped_duplicates += 1
            continue
        if not ev.get("id") or ev["id"] in used_ids:
            ev["id"] = f"evt_{ev['startDate'].replace('-', '')}_{uuid.uuid4().hex[:8]}"
        used_ids.add(ev["id"])
        ev["updatedAt"] = now_iso
        if audit_now is not None:
            ev["created_by"] = dict(audit_now)
            ev["updated_by"] = dict(audit_now)
        else:
            ev.pop("created_by", None)
            ev.pop("updated_by", None)
        _atomic_write_json(_events_dir(root) / f"{ev['id']}.json", ev)
        added.append(ev)
        imported_count += 1

    if imported_count > 0:
        _touch_meta(root, exported=False)

    return {
        "importedCount": imported_count,
        "duplicateCount": skipped_duplicates,
    }
