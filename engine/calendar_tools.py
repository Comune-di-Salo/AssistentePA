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
import hashlib
import html
import io
import json
import os
import re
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

DATA_SUBDIR = "_dati_calendario"
EVENTS_SUBDIR = "eventi"
SPACES_FILE = "spazi.json"
META_FILE = "meta.json"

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
    {"id": "saletta_vantini", "name": "Saletta Vantini", "color": "#4ade80", "textColor": "#0b2e13", "domain": "spazi", "checkConflicts": True},
    {"id": "sala_appalti", "name": "Sala Appalti", "color": "#86efac", "textColor": "#0b2e13", "domain": "spazi", "checkConflicts": True},
    {"id": "biblioteca_auditorium", "name": "Biblioteca Auditorium", "color": "#e81cff", "textColor": "#ffffff", "domain": "spazi", "checkConflicts": True},
    {"id": "biblioteca_spazio_bimbi", "name": "Biblioteca Spazio Bimbi", "color": "#d946ef", "textColor": "#ffffff", "domain": "spazi", "checkConflicts": True},
    {"id": "biblioteca_salotto_cultura", "name": "Biblioteca Salotto Cultura", "color": "#c026d3", "textColor": "#ffffff", "domain": "spazi", "checkConflicts": True},
    {"id": "auditorium_ceccato", "name": "Auditorium P. Ceccato", "color": "#fde047", "textColor": "#3b2f00", "domain": "spazi", "checkConflicts": True},
    {"id": "centro_sociale_sala_conferenze", "name": "Centro Sociale Sala CONFERENZE", "color": "#00d4ff", "textColor": "#083344", "domain": "spazi", "checkConflicts": True},
    {"id": "centro_sociale_saletta_ritrovo", "name": "Centro Sociale Saletta di ritrovo", "color": "#22d3ee", "textColor": "#083344", "domain": "spazi", "checkConflicts": True},
    {"id": "centro_sociale_saletta_bar", "name": "Centro Sociale Saletta Bar", "color": "#38bdf8", "textColor": "#082f49", "domain": "spazi", "checkConflicts": True},
    {"id": "centro_sociale_palestra", "name": "Centro Sociale Palestra", "color": "#06b6d4", "textColor": "#ffffff", "domain": "palestre", "checkConflicts": True},
    {"id": "centro_sociale_segreteria", "name": "Centro Sociale Segreteria", "color": "#67e8f9", "textColor": "#083344", "domain": "spazi", "checkConflicts": True},
    {"id": "centro_sociale_locale_segreteria", "name": "Centro Sociale Locale adiacente alla segreteria", "color": "#a5f3fc", "textColor": "#083344", "domain": "spazi", "checkConflicts": True},
    {"id": "piazza_vittoria", "name": "Piazza Vittoria", "color": "#e2e8f0", "textColor": "#1e293b", "domain": "manifestazioni", "checkConflicts": False},
    {"id": "piazza_emanuele", "name": "Piazza V. Emanuele II", "color": "#e2e8f0", "textColor": "#1e293b", "domain": "manifestazioni", "checkConflicts": False},
    {"id": "fossa_piazza_vittorio_emanuele", "name": "Fossa Piazza Vittorio Emanuele II", "color": "#e2e8f0", "textColor": "#1e293b", "domain": "manifestazioni", "checkConflicts": False},
    {"id": "piazza_serenissima", "name": "Piazza Serenissima", "color": "#e2e8f0", "textColor": "#1e293b", "domain": "manifestazioni", "checkConflicts": False},
    {"id": "duomo", "name": "Duomo", "color": "#e2e8f0", "textColor": "#1e293b", "domain": "manifestazioni", "checkConflicts": False},
    {"id": "centro_lungolago", "name": "Centro storico / Lungolago", "color": "#e2e8f0", "textColor": "#1e293b", "domain": "manifestazioni", "checkConflicts": False},
    {"id": "giardino_baden_powell", "name": "Giardino Baden Powell", "color": "#e2e8f0", "textColor": "#1e293b", "domain": "manifestazioni", "checkConflicts": False},
    {"id": "oratorio_villa", "name": "Oratorio di Villa di Salò", "color": "#e2e8f0", "textColor": "#1e293b", "domain": "manifestazioni", "checkConflicts": False},
    {"id": "palestra_comunale", "name": "Palestra comunale", "color": "#fed7aa", "textColor": "#7c2d12", "domain": "palestre", "checkConflicts": True},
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
    }


def save_calendar_config(patch: dict[str, Any]) -> dict[str, Any]:
    mapped: dict[str, Any] = {}
    if "rootDir" in patch:
        root_str = str(patch.get("rootDir") or "").strip()
        if root_str:
            p = Path(root_str).expanduser()
            if not p.exists():
                raise ValueError(f"La cartella indicata non esiste: {root_str}")
            if not p.is_dir():
                raise ValueError(f"Il percorso indicato non è una cartella: {root_str}")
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
    config_store.save_config(mapped)
    cfg = get_calendar_config()
    if cfg["rootDir"]:
        root = Path(cfg["rootDir"])
        if check_folder_writable(root):
            ensure_data_structure(root, cfg)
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
    d_dir = _data_dir(root)
    e_dir = _events_dir(root)
    d_dir.mkdir(parents=True, exist_ok=True)
    e_dir.mkdir(parents=True, exist_ok=True)
    sp_path = d_dir / SPACES_FILE
    if not sp_path.is_file():
        _atomic_write_json(sp_path, DEFAULT_SPACES)
    meta_path = d_dir / META_FILE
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
            },
        )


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


def _migrate_legacy_spaces(spaces: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], bool]:
    """Sostituisce i vecchi spazi generici Biblioteca / Centro Sociale e aggiunge eventuali nuovi spazi di default."""
    ids = {s["id"] for s in spaces}
    changed = False
    out: list[dict[str, Any]] = []
    for sp in spaces:
        if sp["id"] == "biblioteca" and "biblioteca_auditorium" not in ids:
            out.extend(dict(x) for x in _BIBLIOTECA_NEW_SPACES)
            changed = True
        elif sp["id"] == "centro_sociale" and "centro_sociale_sala_conferenze" not in ids:
            out.extend(dict(x) for x in _CENTRO_SOCIALE_NEW_SPACES)
            changed = True
        else:
            out.append(sp)
    # Assicura che "Fossa Piazza Vittorio Emanuele II" sia presente nel catalogo
    if not find_duplicate_space("Fossa Piazza Vittorio Emanuele II", out):
        fossa_sp = next(s for s in DEFAULT_SPACES if s["id"] == "fossa_piazza_vittorio_emanuele")
        insert_idx = next((i + 1 for i, s in enumerate(out) if s["id"] == "piazza_emanuele"), len(out))
        out.insert(insert_idx, dict(fossa_sp))
        changed = True
    return (out, changed)


def load_spaces(root: Path) -> list[dict[str, Any]]:
    sp_path = _data_dir(root) / SPACES_FILE
    if sp_path.is_file():
        try:
            raw = json.loads(sp_path.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                cleaned = [s for s in (_normalize_space(x) for x in raw) if s]
                if cleaned:
                    migrated, changed = _migrate_legacy_spaces(cleaned)
                    if changed and check_folder_writable(root):
                        try:
                            _atomic_write_json(sp_path, migrated)
                        except OSError:
                            pass
                    return migrated
        except Exception:
            pass
    return [dict(s) for s in DEFAULT_SPACES]


def save_spaces(root: Path, spaces: list[dict[str, Any]]) -> list[dict[str, Any]]:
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
    meta = load_meta(root)
    now = _now_iso()
    meta["lastUpdated"] = now
    if exported:
        meta["lastExported"] = now
    if check_folder_writable(root):
        ensure_data_structure(root)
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

    space_name = str(raw.get("space") or "").strip()[:120]
    space_list = spaces or DEFAULT_SPACES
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

    return {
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
        "backupSpace": str(raw.get("backupSpace") or "").strip()[:120],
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
) -> list[dict[str, Any]]:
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
    base["updatedAt"] = _now_iso()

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
        target = _events_dir(root) / f"{ev['id']}.json"
        _atomic_write_json(target, ev)
        ev_out = dict(ev)
        ev_out["missingFields"] = get_missing_event_fields(ev_out)
        saved.append(ev_out)

    _touch_meta(root, exported=False)
    return saved


def mark_anc_notified(root: Path, event_id: str, *, notified: bool = True) -> dict[str, Any]:
    """Segna un evento con richiesta ANC come già notificato (o da notificare) ad ANC."""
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
    ev["ancNotified"] = bool(notified)
    ev["ancNotifiedAt"] = _now_iso() if notified else ""
    ev["updatedAt"] = _now_iso()
    _atomic_write_json(target, ev)
    _touch_meta(root, exported=False)
    ev["missingFields"] = get_missing_event_fields(ev)
    return ev


def move_event(root: Path, event_id: str, new_start_date: str) -> dict[str, Any]:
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
    ev["startDate"] = new_start.isoformat()
    ev["endDate"] = (new_start + dt.timedelta(days=span)).isoformat()
    ev["updatedAt"] = _now_iso()
    _atomic_write_json(target, ev)
    _touch_meta(root, exported=False)
    return ev


def _are_duplicate_events(ev_a: dict[str, Any], ev_b: dict[str, Any]) -> bool:
    """Riconosce eventi duplicati anche con piccole differenze di virgolette, accenti o orario."""
    if ev_a.get("startDate") != ev_b.get("startDate"):
        return False
    ta = _normalize_text_key(ev_a.get("title", ""))
    tb = _normalize_text_key(ev_b.get("title", ""))
    if not ta or not tb:
        return False
    if ta == tb:
        sa = _normalize_space_key(ev_a.get("space", ""))
        sb = _normalize_space_key(ev_b.get("space", ""))
        # Stesso giorno e stesso titolo normalizzato: duplicato salvo spazi chiaramente diversi ed entrambi valorizzati
        if not sa or not sb or sa == sb:
            return True
    # Confronto parole significative se stessa sala (o stessa sala di riserva) e stesso orario (o uno dei due vuoto)
    sa = _normalize_space_key(ev_a.get("space", ""))
    sb = _normalize_space_key(ev_b.get("space", ""))
    if sa and sb and sa == sb:
        t1, t2 = ev_a.get("startTime", ""), ev_b.get("startTime", "")
        if not t1 or not t2 or t1 == t2:
            wa = {w for w in ta.split() if len(w) >= 3}
            wb = {w for w in tb.split() if len(w) >= 3}
            if wa and wb:
                jaccard = len(wa & wb) / len(wa | wb)
                if jaccard >= 0.72:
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


def cleanup_duplicates(root: Path) -> dict[str, Any]:
    """Unisce e rimuove i doppioni nella cartella eventi, mantenendo la versione più completa."""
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
                keep["updatedAt"] = _now_iso()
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


def normalize_all_event_texts(root: Path) -> int:
    """Rilegge, regolarizza (maiuscole/spazi/tag/ANC) e risalva tutti gli eventi esistenti."""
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
                norm["updatedAt"] = _now_iso()
                _atomic_write_json(path, norm)
                updated += 1
        except Exception:
            continue
    if updated:
        _touch_meta(root, exported=False)
    return updated


def clear_all_events(root: Path) -> int:
    """Elimina tutti i file evento JSON nella cartella calendario."""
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


def _export_file_paths(root: Path, prefix: str) -> dict[str, Path]:
    safe_prefix = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", str(prefix or "Calendario_Eventi").strip()).strip(" .") or "Calendario_Eventi"
    return {
        "xlsx": root / f"{safe_prefix}.xlsx",
        "docx": root / f"{safe_prefix}.docx",
        "pdf_internal": root / f"{safe_prefix}_uso_interno.pdf",
        "pdf_public": root / f"{safe_prefix}_pubblico.pdf",
        "pdf_anc": root / f"{safe_prefix}_ANC.pdf",
    }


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


def get_calendar_state() -> dict[str, Any]:
    cfg = get_calendar_config()
    root_str = cfg["rootDir"]
    if not root_str:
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
        }

    root = Path(root_str)
    exists = root.is_dir()
    writable = check_folder_writable(root) if exists else False
    if exists and writable:
        ensure_data_structure(root, cfg)
    spaces = load_spaces(root) if exists else [dict(s) for s in DEFAULT_SPACES]
    events = load_events(root, spaces) if exists else []
    meta = load_meta(root, cfg) if exists else {
        "entityName": cfg["entityName"],
        "title": cfg["docTitle"],
        "subtitle": cfg["docSubtitle"],
        "banner": cfg["docBanner"],
        "lastUpdated": "",
        "lastExported": "",
    }
    conflicts = detect_conflicts(events, spaces)
    duplicate_count = len(find_duplicate_pairs(events))
    export_files = _describe_export_files(root, cfg["filePrefix"]) if exists else []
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


def publish_exports(root: Path, cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    c = cfg or get_calendar_config()
    if not check_folder_writable(root):
        raise PermissionError("Cartella calendario in sola lettura: impossibile aggiornare i 5 file export.")
    ensure_data_structure(root, c)
    spaces = load_spaces(root)
    events = load_events(root, spaces)
    meta = load_meta(root, c)
    paths = _export_file_paths(root, c["filePrefix"])

    payloads: dict[str, bytes] = {
        "xlsx": build_xlsx_bytes(events, spaces, meta),
        "docx": build_docx_bytes(events, spaces, meta, public_mode=False),
        "pdf_internal": build_pdf_bytes(events, spaces, meta, public_mode=False),
        "pdf_public": build_pdf_bytes(events, spaces, meta, public_mode=True),
        "pdf_anc": build_anc_pdf_bytes(events, meta),
    }

    written: list[str] = []
    locked: list[dict[str, str]] = []
    for fmt, target in paths.items():
        try:
            _atomic_write_bytes(target, payloads[fmt])
            written.append(target.name)
        except PermissionError:
            locked.append({
                "format": fmt,
                "filename": target.name,
                "reason": "File attualmente aperto in un altro programma (es. Word/Excel/PDF). Chiudilo e riprova.",
            })
        except OSError as exc:
            locked.append({
                "format": fmt,
                "filename": target.name,
                "reason": str(exc),
            })

    if written:
        _touch_meta(root, exported=True)

    return {
        "written": written,
        "locked": locked,
        "updatedAt": _now_iso(),
        "exportFiles": _describe_export_files(root, c["filePrefix"]),
    }


# ---------------------------------------------------------------------------
# 4. Importatore intelligente da PDF e DOCX (formato Comune di Salò)
# ---------------------------------------------------------------------------

_SPACE_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"sala\s+(?:dei\s+)?provveditori", re.I), "Sala Provveditori"),
    (re.compile(r"sala\s+giunta", re.I), "Sala Giunta"),
    (re.compile(r"sala\s+consigli(?:o|are)", re.I), "Sala Consiglio"),
    (re.compile(r"saletta\s+vantini", re.I), "Saletta Vantini"),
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
    (re.compile(r"centro\s+sociale", re.I), "Centro Sociale Sala CONFERENZE"),
    (re.compile(r"piazza\s+vittoria", re.I), "Piazza Vittoria"),
    (re.compile(r"fossa\s+piazza\s+v(?:ittorio)?\.?\s*emanuele", re.I), "Fossa Piazza Vittorio Emanuele II"),
    (re.compile(r"piazza\s+v\.?\s*emanuele", re.I), "Piazza V. Emanuele II"),
    (re.compile(r"piazza\s+serenissima", re.I), "Piazza Serenissima"),
    (re.compile(r"\bduomo\b", re.I), "Duomo"),
    (re.compile(r"giardino\s+baden\s+powell", re.I), "Giardino Baden Powell"),
    (re.compile(r"oratorio\s+di\s+villa", re.I), "Oratorio di Villa di Salò"),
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
    """Estrae gli eventi dal formato PDF tabellare mensile del Comune di Salò (sia orizzontale 6 col. sia verticale classico)."""
    sp_list = spaces or DEFAULT_SPACES
    raw_days: list[tuple[dt.date, list[tuple[str, bool, float]], list[str]]] = []

    cur_year: int | None = None
    cur_month: int | None = None
    cur_day_num: int | None = None
    cur_lines: list[tuple[str, bool, float]] = []
    cur_notes: list[str] = []

    def flush_day():
        nonlocal cur_day_num, cur_lines, cur_notes
        if cur_year and cur_month and cur_day_num:
            max_d = pycal.monthrange(cur_year, cur_month)[1]
            if 1 <= cur_day_num <= max_d and (cur_lines or cur_notes):
                raw_days.append((dt.date(cur_year, cur_month, cur_day_num), list(cur_lines), list(cur_notes)))
        cur_lines = []
        cur_notes = []

    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        if any(float(p.rect.width or 0) > float(p.rect.height or 0) for p in doc):
            land_events = _parse_landscape_calendar_pdf(doc, sp_list)
            if land_events:
                return land_events

        page_y_offset = 0.0
        for page_idx, page in enumerate(doc):
            w = float(page.rect.width or 595.0)
            # Coordinate X colonne tipiche su A4 portrait:
            # Col 1 (numero giorno): x < 0.12*w
            # Col 2 (giorno sett): 0.12*w..0.18*w (o impilato in Col 1)
            # Col 3 (eventi): 0.10*w..0.72*w
            # Col 4 (note ANC): x >= 0.72*w
            day_col_max_x = w * 0.115
            note_col_min_x = w * 0.72

            d = page.get_text("dict")
            line_items: list[tuple[float, float, str, bool]] = []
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
                    # Controlla se il testo della riga è prevalentemente rosso (es. #cc0000 / #ff0000)
                    red_chars = 0
                    tot_chars = 0
                    for s in spans:
                        stxt = s.get("text", "").strip()
                        if not stxt:
                            continue
                        col_int = int(s.get("color", 0))
                        r = (col_int >> 16) & 0xFF
                        g = (col_int >> 8) & 0xFF
                        b = col_int & 0xFF
                        tot_chars += len(stxt)
                        if r >= 150 and g <= 85 and b <= 85:
                            red_chars += len(stxt)
                    is_red = tot_chars > 0 and (red_chars / tot_chars) >= 0.5
                    line_items.append((y0, x0, txt, is_red))

            # Ordina per riga (Y con piccola tolleranza) e poi X
            line_items.sort(key=lambda item: (round(item[0] / 3.0), item[1]))

            for y0, x0, txt, is_red in line_items:
                # Salta piè di pagina
                if y0 > float(page.rect.height or 842.0) - 34.0 and "Pagina " in txt:
                    continue
                # Salta copertina
                if page_idx == 0 and any(k in txt.upper() for k in ("CITTÀ DI SALÒ", "CALENDARIO EVENTI", "BOZZA INTERNA", "ULTIMO AGGIORNAMENTO")):
                    continue
                m_month = _MONTH_HEADER_RE.match(txt)
                if m_month:
                    flush_day()
                    cur_month = MONTH_NAME_TO_NUM[m_month.group(1).lower()]
                    cur_year = int(m_month.group(2))
                    cur_day_num = None
                    continue

                if cur_year is None or cur_month is None:
                    continue

                # Colonna numero giorno
                if x0 < day_col_max_x:
                    if re.fullmatch(r"\d{1,2}", txt):
                        num = int(txt)
                        max_d = pycal.monthrange(cur_year, cur_month)[1]
                        if 1 <= num <= max_d:
                            flush_day()
                            cur_day_num = num
                            continue
                    # Typo noto nel documento originale (18 giugno: "V" al posto di "18")
                    if txt in ("V", "L", "M", "G", "S", "D", "m") and cur_day_num is not None:
                        continue
                    if re.fullmatch(r"(?:LUN|MAR|MER|GIO|VEN|SAB|DOM|Lun|Mar|Mer|Gio|Ven|Sab|Dom|Mart|c|ven|sab|dom)", txt):
                        continue

                # Colonna destra (ANC / note operative)
                if x0 >= note_col_min_x:
                    cur_notes.append(txt)
                    continue

                # Ignora sigla breve giorno nella seconda colonna (es. "MAR", "GIO")
                if x0 < w * 0.28 and re.fullmatch(r"(?:LUN|MAR|MER|GIO|VEN|SAB|DOM|Lun|Mar|Mer|Gio|Ven|Sab|Dom|L|M|G|V|S|D)", txt):
                    continue

                if cur_day_num is not None:
                    cur_lines.append((txt, is_red, page_y_offset + y0))

            page_y_offset += float(page.rect.height or 842.0)

    flush_day()

    parsed_events: list[dict[str, Any]] = []
    for day_date, day_lines, day_notes in raw_days:
        service_str = " ".join(day_notes).strip()
        blocks = _split_day_lines_into_blocks(day_lines)
        for idx_b, blk in enumerate(blocks):
            ev = _build_event_from_block(day_date, blk, service_str if idx_b == 0 else "", sp_list)
            if ev:
                parsed_events.append(ev)

    return _merge_multiday_duplicates(parsed_events)


def parse_calendar_docx(docx_bytes: bytes, spaces: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Estrae gli eventi da un file Word (.docx) con tabelle mensili."""
    sp_list = spaces or DEFAULT_SPACES
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    with zipfile.ZipFile(io.BytesIO(docx_bytes), "r") as zf:
        xml_bytes = zf.read("word/document.xml")
    root_el = ET.fromstring(xml_bytes)

    cur_year: int | None = None
    cur_month: int | None = None
    parsed_events: list[dict[str, Any]] = []

    def extract_cell_lines(tc: ET.Element) -> list[tuple[str, bool, float]]:
        out: list[tuple[str, bool, float]] = []
        y_fake = 0.0
        for p in tc.findall(".//w:p", ns):
            parts: list[str] = []
            red_chars = 0
            tot_chars = 0
            for r in p.findall(".//w:r", ns):
                t_val = "".join(t.text or "" for t in r.findall(".//w:t", ns))
                if not t_val:
                    continue
                parts.append(t_val)
                st = t_val.strip()
                if st:
                    tot_chars += len(st)
                    col_el = r.find("./w:rPr/w:color", ns)
                    if col_el is not None:
                        cval = (col_el.attrib.get(f"{{{ns['w']}}}val") or "").upper()
                        if len(cval) == 6 and all(ch in "0123456789ABCDEF" for ch in cval):
                            rr, gg, bb = int(cval[0:2], 16), int(cval[2:4], 16), int(cval[4:6], 16)
                            if rr >= 150 and gg <= 85 and bb <= 85:
                                red_chars += len(st)
            line_txt = "".join(parts).strip()
            if not line_txt:
                y_fake += 26.0  # riga vuota = separatore tra eventi nella stessa cella
                continue
            is_red = tot_chars > 0 and (red_chars / tot_chars) >= 0.5
            out.append((line_txt, is_red, y_fake))
            y_fake += 12.0
        return out

    for tbl in root_el.findall(".//w:tbl", ns):
        for tr in tbl.findall("./w:tr", ns):
            cells = tr.findall("./w:tc", ns)
            if not cells:
                continue
            row_texts = [" ".join(t for t, _, _ in extract_cell_lines(c)).strip() for c in cells]
            # Controlla intestazione mese in qualsiasi cella
            found_month = False
            for rt in row_texts:
                m_mo = _MONTH_HEADER_RE.match(rt)
                if m_mo:
                    cur_month = MONTH_NAME_TO_NUM[m_mo.group(1).lower()]
                    cur_year = int(m_mo.group(2))
                    found_month = True
                    break
            if found_month or cur_year is None or cur_month is None:
                continue

            first_up = row_texts[0].upper() if row_texts else ""
            if first_up == "DATA" or first_up.startswith("EVENTI PROLUNGATI"):
                continue

            # Trova il numero del giorno nella prima cella (sia formato classico "5" sia nuovo "DIC 2026 Sabato 5")
            max_d = pycal.monthrange(cur_year, cur_month)[1]
            day_num = _extract_day_number_from_cell(row_texts[0], max_d)
            if day_num is None:
                continue
            day_date = dt.date(cur_year, cur_month, day_num)

            # Nuovo formato orizzontale a 6 colonne: Data | Orario | Evento, desc. e luogo | Tag | ANC | Note
            if len(cells) == 6:
                ev_lines = extract_cell_lines(cells[2])
                if not ev_lines:
                    continue
                ev = _build_event_from_block(
                    day_date,
                    [(t, r) for t, r, _ in ev_lines],
                    row_texts[5],
                    sp_list,
                    extra_time=row_texts[1],
                    extra_tags=row_texts[3],
                    anc_text=row_texts[4],
                    force_draft=("da confermare" in row_texts[5].lower()),
                )
                if ev:
                    parsed_events.append(ev)
                continue

            # Supporta anche tabelle a 4 colonne (num | wd | eventi | note) e 3 colonne (num+wd | eventi | note)
            if len(cells) >= 4:
                ev_cell = cells[2]
                note_text = row_texts[3]
            elif len(cells) == 3:
                ev_cell = cells[1]
                note_text = row_texts[2]
            elif len(cells) == 2:
                ev_cell = cells[1]
                note_text = ""
            else:
                continue

            day_lines = extract_cell_lines(ev_cell)
            blocks = _split_day_lines_into_blocks(day_lines)
            for idx_b, blk in enumerate(blocks):
                ev = _build_event_from_block(day_date, blk, note_text if idx_b == 0 else "", sp_list)
                if ev:
                    parsed_events.append(ev)

    return _merge_multiday_duplicates(parsed_events)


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
) -> dict[str, Any]:
    low = str(filename or "").strip().lower()
    spaces = load_spaces(root) if (root and root.is_dir()) else [dict(s) for s in DEFAULT_SPACES]

    if low.endswith(".docx") or file_bytes.startswith(b"PK\x03\x04"):
        parsed = parse_calendar_docx(file_bytes, spaces)
        source_kind = "docx"
    elif low.endswith(".pdf") or file_bytes.startswith(b"%PDF-"):
        parsed = parse_calendar_pdf(file_bytes, spaces)
        source_kind = "pdf"
    else:
        raise ValueError("Formato non supportato: carica un file .pdf oppure .docx del calendario.")

    existing = load_events(root, spaces) if (root and root.is_dir()) else []

    to_add: list[dict[str, Any]] = []
    skipped_duplicates = 0
    for ev in parsed:
        is_dup = any(_are_duplicate_events(ev, ex) for ex in existing) or any(
            _are_duplicate_events(ev, prev) for prev in to_add
        )
        if is_dup:
            skipped_duplicates += 1
            continue
        to_add.append(ev)

    imported_count = 0
    if commit:
        if not root or not root.is_dir():
            raise ValueError("Configura prima la cartella SharePoint del calendario.")
        if not check_folder_writable(root):
            raise PermissionError("Cartella calendario in sola lettura: impossibile importare eventi.")
        ensure_data_structure(root)
        for ev in to_add:
            ev["updatedAt"] = _now_iso()
            _atomic_write_json(_events_dir(root) / f"{ev['id']}.json", ev)
            imported_count += 1
        if imported_count > 0:
            _touch_meta(root, exported=False)

    return {
        "sourceKind": source_kind,
        "parsedCount": len(parsed),
        "newCount": len(to_add),
        "duplicateCount": skipped_duplicates,
        "importedCount": imported_count,
        "events": to_add if not commit else [],
        "preview": [
            {
                "startDate": e["startDate"],
                "endDate": e["endDate"],
                "startTime": e["startTime"],
                "title": e["title"],
                "space": e["space"],
                "spaceColor": e["spaceColor"],
                "category": e["category"],
                "status": e["status"],
                "serviceNote": e["serviceNote"],
            }
            for e in to_add[:250]
        ],
    }
