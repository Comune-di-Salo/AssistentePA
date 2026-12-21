"""Motore di importazione multi-formato per il Calendario condiviso di Assistente PA.

Supporta:
- Deterministico (100% locale/offline):
  * DOCX e PDF formato Comune di Salò (classico 3/4 col.), formato Assistente PA (4/6 col.) e tabelle generiche
  * Excel (.xlsx / .xlsm): griglia settimanale multi-foglio (es. Centro Sociale) e tabelle elenco a righe
  * iCalendar / vCalendar (.ics, .ical, .vcs) — interi calendari con ricorrenze RRULE o singoli inviti
  * CSV / TSV (inclusi export Outlook / Google Calendar)
  * JSON (formato nativo Assistente PA o generico)
  * XML (xCal RFC 6321 e XML calendario generici)
- Valutazione automatica Locale -> AI:
  * Quando il file è scansionato, non strutturato o il parser deterministico ha bassa confidenza,
    passa automaticamente all'estrazione AI usando la chiave già configurata in Assistente PA.
  * Per i PDF esegue SEMPRE prima l'OCR interno (pii_ocr) e invia all'AI solo il testo estratto.
  * Estrae esclusivamente i campi previsti dalla struttura del calendario e li colloca nelle sezioni corrette.
"""
from __future__ import annotations

import calendar as pycal
import csv
import datetime as dt
import io
import json
import re
import unicodedata
import zipfile
from typing import Any
from xml.etree import ElementTree as ET

import openpyxl
import pymupdf as fitz

import config_store
import pii_ocr
import trasparenza_assistant

try:
    from zoneinfo import ZoneInfo
except Exception:  # pragma: no cover
    ZoneInfo = None  # type: ignore[assignment]


SUPPORTED_EXTENSIONS = (
    ".pdf",
    ".p7m",
    ".docx",
    ".xlsx",
    ".xlsm",
    ".csv",
    ".tsv",
    ".ics",
    ".ical",
    ".vcs",
    ".json",
    ".xml",
)

MONTHS_IT_MAP: dict[str, int] = {
    "gennaio": 1, "gen": 1, "genaio": 1, "genn": 1,
    "febbraio": 2, "feb": 2, "febb": 2, "febraio": 2,
    "marzo": 3, "mar": 3,
    "aprile": 4, "apr": 4,
    "maggio": 5, "mag": 5,
    "giugno": 6, "giu": 6,
    "luglio": 7, "lug": 7,
    "agosto": 8, "ago": 8,
    "settembre": 9, "set": 9, "sett": 9, "stettembre": 9, "setembre": 9,
    "ottobre": 10, "ott": 10, "otobre": 10,
    "novembre": 11, "nov": 11, "nbovembre": 11, "novmbre": 11,
    "dicembre": 12, "dic": 12, "dicmbre": 12,
    # English fallbacks
    "january": 1, "jan": 1, "february": 2, "march": 3, "april": 4,
    "may": 5, "june": 6, "jun": 6, "july": 7, "jul": 7, "august": 8, "aug": 8,
    "september": 9, "sep": 9, "sept": 9, "october": 10, "oct": 10,
    "november": 11, "december": 12, "dec": 12,
}

WEEKDAY_IT_TO_NUM: dict[str, int] = {
    "lun": 0, "lunedi": 0,
    "mar": 1, "mart": 1, "martedi": 1,
    "mer": 2, "merc": 2, "mercoledi": 2,
    "gio": 3, "giov": 3, "giovedi": 3, "govedi": 3,
    "ven": 4, "venerdi": 4,
    "sab": 5, "sabato": 5,
    "dom": 6, "domenica": 6,
}

ICS_DAY_MAP: dict[str, int] = {
    "MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6,
}

_SPACE_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"sala\s+(?:dei\s+)?provveditori", re.I), "Sala Provveditori"),
    (re.compile(r"sala\s+giunta", re.I), "Sala Giunta"),
    (re.compile(r"sala\s+consigli(?:o|are)", re.I), "Sala Consiglio"),
    (re.compile(r"sala\s+appalti", re.I), "Sala Appalti"),
    (re.compile(r"biblioteca[^\n]*spazio\s+bimbi|spazio\s+bimbi", re.I), "Biblioteca Spazio Bimbi"),
    (re.compile(r"biblioteca[^\n]*salotto\s+cultura|salotto\s+cultura", re.I), "Biblioteca Salotto Cultura"),
    (re.compile(r"biblioteca[^\n]*aula\s+corsi|\baula\s+corsi\b", re.I), "Biblioteca Aula Corsi"),
    (re.compile(r"biblioteca[^\n]*aula\s+studio|\baula\s+studio\b", re.I), "Biblioteca Aula Studio"),
    (re.compile(r"biblioteca[^\n]*corridoio(?:\s+primo\s+piano)?|\bcorridoio\s+primo\s+piano\b", re.I), "Biblioteca Corridoio Primo Piano"),
    (re.compile(r"biblioteca[^\n]*stanza\s*26|\bstanza\s*26\b", re.I), "Biblioteca Stanza 26"),
    (re.compile(r"biblioteca[^\n]*esterno|\besterno\s+biblioteca\b", re.I), "Biblioteca Esterno"),
    (re.compile(r"biblioteca[^\n]*auditorium", re.I), "Biblioteca Auditorium"),
    (re.compile(r"auditorium[^\n]*ceccato|\bal\s+ceccato\b|\bceccato\b", re.I), "Auditorium P. Ceccato"),
    (re.compile(r"centro\s+sociale[^\n]*saletta\s+di\s+ritrovo", re.I), "Centro Sociale Saletta di ritrovo"),
    (re.compile(r"centro\s+sociale[^\n]*saletta\s+bar", re.I), "Centro Sociale Saletta Bar"),
    (re.compile(r"centro\s+sociale[^\n]*palestra", re.I), "Centro Sociale Palestra"),
    (re.compile(r"centro\s+sociale[^\n]*locale\s+adiacente", re.I), "Centro Sociale Locale adiacente alla segreteria"),
    (re.compile(r"centro\s+sociale[^\n]*segreteria", re.I), "Centro Sociale Segreteria"),
    (re.compile(r"fossa\s+piazza\s+v(?:ittorio)?\.?\s*emanuele|fossa\s*-\s*piazza|fondo\s+fossa|\bfossa\b", re.I), "Fossa - Piazza V. Emanuele II"),
    (re.compile(r"piazza\s+vittoria", re.I), "Piazza Vittoria"),
    (re.compile(r"piazza\s+v(?:ittorio)?\.?\s*emanuele", re.I), "Fossa - Piazza V. Emanuele II"),
    (re.compile(r"piazza\s+serenissima", re.I), "Piazza Serenissima"),
    (re.compile(r"\bduomo\b", re.I), "Duomo"),
    (re.compile(r"giardino\s+baden\s+powell", re.I), "Giardino Baden Powell"),
    (re.compile(r"lungolago|centro\s+storico|vie\s+di\s+sal[oò]", re.I), "Centro storico / Lungolago"),
    (re.compile(r"\bon\s*line\b", re.I), "On line"),
    (re.compile(r"sala\s+da\s+definire", re.I), "Da definire"),
]

_GENERIC_SPACE_PATTERNS: list[tuple[re.Pattern[str], str, str]] = [
    (re.compile(r"\bbiblioteca\b", re.I), "Biblioteca Auditorium", "biblioteca"),
    (re.compile(r"centro\s+sociale", re.I), "Centro Sociale Sala Conferenze", "centro sociale"),
]

_CENTRO_SOCIALE_ROOM_MAP: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"sala\s+conferenz[ae]", re.I), "Centro Sociale Sala Conferenze"),
    (re.compile(r"saletta\s+di\s+ritrovo", re.I), "Centro Sociale Saletta di ritrovo"),
    (re.compile(r"sal(?:etta|a)\s+bar", re.I), "Centro Sociale Saletta Bar"),
    (re.compile(r"\bpalestra\b", re.I), "Centro Sociale Palestra"),
    (re.compile(r"locale\s+adiacente", re.I), "Centro Sociale Locale adiacente alla segreteria"),
    (re.compile(r"\bsegreteria\b", re.I), "Centro Sociale Segreteria"),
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
    r"^(?:lun|mar|mer|gio|ven|sab|dom|luned[iì]|marted[iì]|mercoled[iì]|gioved[iì]|venerd[iì]|sabato|domenica)"
    r"(?:\s+\d{1,2}\s+[a-zàèéìòù]+(?:\s+20\d{2})?)?$",
    re.I,
)
_TIME_RANGE_RE = re.compile(
    r"(?:dall[ea]\s+(?:ore\s+)?)?(\d{1,2}(?:[.:,]\d{2})?)\s*(?:alle|-|–|—)\s*(?:ore\s+)?(\d{1,2}(?:[.:,]\d{2})?)",
    re.I,
)
_TIME_STRICT_RANGE_RE = re.compile(
    r"dall[ea]\s+(?:ore\s+)?(\d{1,2}(?:[.:,]\d{2})?)\s*(?:alle|-|–|—)\s*(?:ore\s+)?(\d{1,2}(?:[.:,]\d{2})?)",
    re.I,
)
_TIME_EXPLICIT_COLON_RANGE_RE = re.compile(
    r"\b(\d{1,2}[.:,]\d{2})\s*(?:-|–|—|alle)\s*(\d{1,2}[.:,]\d{2})\b",
    re.I,
)
_TIME_UNTIL_RE = re.compile(r"fino\s+alle\s+(?:ore\s+)?(\d{1,2}(?:[.:,]\d{2})?)", re.I)
_TIME_SINGLE_RE = re.compile(r"(?:\bore\b|\bdall[ea]\b|\|)\s*(\d{1,2}(?:[.:,]\d{2})?)", re.I)
_TIME_BARE_RE = re.compile(r"\b(\d{1,2}[.:,]\d{2})\b")
_RAIN_BACKUP_RE = re.compile(r"(?:in\s+caso\s+di\s+pioggia|pioggia\s*:)\s*([^\n]+)", re.I)
_SPAN_DAYS_RE = re.compile(
    r"da\s+(?:[a-zàèéìòù]+\s+)?(\d{1,2})\s+(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)"
    r"\s+a\s+(?:[a-zàèéìòù]+\s+)?(\d{1,2})(?:\s+(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre))?",
    re.I,
)
_TWO_DAY_HEAD_RE = re.compile(
    r"(?:luned[iì]|marted[iì]|mercoled[iì]|gioved[iì]|venerd[iì]|sabato|domenica)\s+(\d{1,2})\s+e\s+"
    r"(?:luned[iì]|marted[iì]|mercoled[iì]|gioved[iì]|venerd[iì]|sabato|domenica)\s+(\d{1,2})\s+"
    r"(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)(?:\s+(20\d{2}))?",
    re.I,
)
_PHONE_RE = re.compile(r"\b(?:\+39\s*)?3\d{2}[\s.-]?\d{3}[\s.-]?\d{3,4}\b")

_MONTH_SHORT_TO_NUM = {
    "GEN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAG": 5, "GIU": 6,
    "LUG": 7, "AGO": 8, "SET": 9, "OTT": 10, "NOV": 11, "DIC": 12,
}
_LAND_ROW_START_RE = re.compile(r"^(GEN|FEB|MAR|APR|MAG|GIU|LUG|AGO|SET|OTT|NOV|DIC)\s+(20\d{2})$", re.I)
_LAND_EMPTY_ROW_RE = re.compile(r"^(GEN|FEB|MAR|APR|MAG|GIU|LUG|AGO|SET|OTT|NOV|DIC)\s+(20\d{2})\s*·", re.I)


def _strip_accents_low(text: str) -> str:
    s = unicodedata.normalize("NFKD", str(text or ""))
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return s.lower().strip()


def _norm_time(val: str) -> str:
    s = str(val or "").strip().replace(".", ":").replace(",", ":")
    if not s:
        return ""
    # Supporto formati 12h AM/PM (es. Outlook CSV)
    m_ampm = re.fullmatch(r"(\d{1,2}):(\d{2})(?::\d{2})?\s*(AM|PM)", s, re.I)
    if m_ampm:
        h, mi, ap = int(m_ampm.group(1)), int(m_ampm.group(2)), m_ampm.group(3).upper()
        if ap == "PM" and h < 12:
            h += 12
        elif ap == "AM" and h == 12:
            h = 0
        if 0 <= h <= 23 and 0 <= mi <= 59:
            return f"{h:02d}:{mi:02d}"
        return ""
    m_hms = re.fullmatch(r"(\d{1,2}):(\d{2}):\d{2}", s)
    if m_hms:
        h, mi = int(m_hms.group(1)), int(m_hms.group(2))
        if 0 <= h <= 23 and 0 <= mi <= 59:
            return f"{h:02d}:{mi:02d}"
        return ""
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", s)
    if m:
        h, mi = int(m.group(1)), int(m.group(2))
        if 0 <= h <= 23 and 0 <= mi <= 59:
            return f"{h:02d}:{mi:02d}"
        return ""
    m2 = re.fullmatch(r"(\d{1,2})", s)
    if m2:
        h = int(m2.group(1))
        if 0 <= h <= 23:
            return f"{h:02d}:00"
    return ""


def _parse_flexible_date(val: Any) -> dt.date | None:
    if isinstance(val, dt.datetime):
        return val.date()
    if isinstance(val, dt.date):
        return val
    s = str(val or "").strip()
    if not s:
        return None
    # ISO YYYY-MM-DD (con eventuale ora)
    m_iso = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})(?:[T\s].*)?$", s)
    if m_iso:
        try:
            return dt.date(int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3)))
        except ValueError:
            return None
    # DD/MM/YYYY o DD-MM-YYYY o DD.MM.YYYY
    m_dmy = re.match(r"^(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})(?:\s.*)?$", s)
    if m_dmy:
        d, mo, y = int(m_dmy.group(1)), int(m_dmy.group(2)), int(m_dmy.group(3))
        if y < 100:
            y += 2000
        # Gestione MM/DD/YYYY (es. export Outlook US) se il secondo numero > 12
        if mo > 12 and d <= 12:
            d, mo = mo, d
        try:
            return dt.date(y, mo, d)
        except ValueError:
            return None
    # Testuale italiano: "5 dicembre 2026" o "Sabato 5 dicembre 2026"
    m_it = re.search(
        r"\b(\d{1,2})\s+([a-zàèéìòù]+)\s+(20\d{2})\b",
        s,
        re.I,
    )
    if m_it:
        d = int(m_it.group(1))
        mo = MONTHS_IT_MAP.get(_strip_accents_low(m_it.group(2)))
        y = int(m_it.group(3))
        if mo:
            try:
                return dt.date(y, mo, d)
            except ValueError:
                return None
    return None


_SPACE_SEMANTIC_HINTS = (
    "sala", "saletta", "aula", "corsi", "biblioteca", "centro", "sociale", "auditorium",
    "piazza", "fossa", "palestra", "duomo", "giardino", "comune",
    "battisti", "provveditori", "conferenze", "ritrovo", "segreteria", "bar",
)

_GENERIC_COMPLEX_TOKENS: dict[str, set[str]] = {
    "biblioteca": {"biblioteca", "comunale", "civica", "salo", "in", "presso"},
    "centro sociale": {"centro", "sociale", "comunale", "salo", "in", "presso"},
}


def _resolve_catalog_name(sp_name: str, spaces: list[dict[str, Any]]) -> str:
    target = _strip_accents_low(sp_name)
    for sp in spaces:
        if _strip_accents_low(sp.get("name", "")) == target:
            return sp["name"]
    return sp_name


def _match_space_to_catalog(raw_space: str, spaces: list[dict[str, Any]]) -> str:
    """Mappa il nome di uno spazio su un elemento del catalogo spaces se compatibile."""
    clean = re.sub(r"\s+", " ", str(raw_space or "")).strip(" -–—:.,;")
    if not clean:
        return ""
    low = _strip_accents_low(clean)
    # 1. Match esatto sul catalogo
    for sp in spaces:
        if _strip_accents_low(sp.get("name", "")) == low:
            return sp["name"]
    # 2. Distanza di Levenshtein esatta / automatica (>= 0.90) sull'anagrafica ufficiale
    import calendar_tools

    res = calendar_tools.resolve_space_name(clean, spaces)
    if res["status"] in ("exact", "auto"):
        return res["name"]
    # 3. Match su pattern specifici noti (Salò + Biblioteca + Centro Sociale)
    for pat, sp_name in _SPACE_PATTERNS:
        if pat.search(clean):
            return _resolve_catalog_name(sp_name, spaces)
    for pat, sp_name in _CENTRO_SOCIALE_ROOM_MAP:
        if pat.search(clean):
            return _resolve_catalog_name(sp_name, spaces)
    # 4. Match per inclusione su spazi catalogo (evitando falsi positivi corti)
    for sp in spaces:
        sn = _strip_accents_low(sp.get("name", ""))
        if len(sn) >= 5 and (sn in low or (len(low) >= 6 and low in sn)):
            return sp["name"]
    # 5. Caso dubbio Levenshtein (0.70-0.90): delega all'adapter AI centrale
    tokens = set(calendar_tools._normalize_space_key(clean).split())
    if res["status"] == "ambiguous":
        ai_name = _ai_match_space(clean, spaces)
        if ai_name:
            return ai_name
    # 6. Fallback generico di complesso solo se non ambiguo e privo di parole specifiche di sala
    if res["status"] != "ambiguous" and tokens:
        for pat, sp_name, prefix_low in _GENERIC_SPACE_PATTERNS:
            allowed = _GENERIC_COMPLEX_TOKENS.get(prefix_low, set())
            if pat.search(clean) and tokens <= allowed:
                return _resolve_catalog_name(sp_name, spaces)
    # 7. Bassa confidenza con indizi di luogo -> escalation AI
    has_venue_hint = any(tok in _SPACE_SEMANTIC_HINTS for tok in tokens)
    if res["status"] == "none" and res["score"] >= 0.45 and has_venue_hint:
        ai_name = _ai_match_space(clean, spaces)
        if ai_name:
            return ai_name
    return clean[:120]


_AI_SPACE_CACHE: dict[tuple[str, tuple[str, ...]], str] = {}


def _ai_match_space(raw: str, spaces: list[dict[str, Any]]) -> str:
    """Fallback AI (solo caso dubbio): associa il testo a una voce ufficiale oppure \"\"."""
    names_key = tuple(str(s.get("name") or "") for s in spaces)
    key = (raw.lower(), names_key)
    if key in _AI_SPACE_CACHE:
        return _AI_SPACE_CACHE[key]
    try:
        from core.ai_adapter import match_room_name
    except ImportError:  # pragma: no cover
        from engine.core.ai_adapter import match_room_name

    result = match_room_name(raw, spaces, silent_fallback=True)
    _AI_SPACE_CACHE[key] = result
    return result


def _detect_spaces_in_text(text: str, spaces: list[dict[str, Any]]) -> tuple[str, str, list[str]]:
    """Restituisce (spazio_principale, piano_b_pioggia, eventuali_spazi_aggiuntivi)."""
    backup = ""
    cleaned_for_main = text
    m_rain = _RAIN_BACKUP_RE.search(text)
    if m_rain:
        backup = _match_space_to_catalog(m_rain.group(1), spaces)
        # Se il testo dopo "in caso di pioggia" contiene altro, estrai il primo match pulito
        rain_matched = False
        for pat, sp_name in _SPACE_PATTERNS:
            if pat.search(m_rain.group(1)):
                backup = _match_space_to_catalog(sp_name, spaces)
                rain_matched = True
                break
        if not rain_matched:
            for pat, sp_name, _prefix_low in _GENERIC_SPACE_PATTERNS:
                if pat.search(m_rain.group(1)):
                    backup = _match_space_to_catalog(sp_name, spaces)
                    break
        cleaned_for_main = _RAIN_BACKUP_RE.sub("", text)

    found: list[str] = []
    for pat, sp_name in _SPACE_PATTERNS:
        if pat.search(cleaned_for_main):
            mapped = _match_space_to_catalog(sp_name, spaces)
            if mapped and mapped not in found:
                found.append(mapped)
    for pat, sp_name, prefix_low in _GENERIC_SPACE_PATTERNS:
        if pat.search(cleaned_for_main) and not any(_strip_accents_low(f).startswith(prefix_low) for f in found):
            mapped = _match_space_to_catalog(sp_name, spaces)
            if mapped and mapped not in found:
                found.append(mapped)

    # Verifica anche eventuali spazi personalizzati nel catalogo utente non coperti dai pattern
    if not found:
        low_txt = _strip_accents_low(cleaned_for_main)
        for sp in spaces:
            sn = _strip_accents_low(sp.get("name", ""))
            if len(sn) >= 5 and sn in low_txt:
                found.append(sp["name"])
                break

    if not found:
        return ("", backup, [])
    return (found[0], backup, found[1:])


def _infer_classification_and_tags(
    title: str,
    desc: str,
    space: str,
    *,
    raw_cat: str = "",
    raw_tags: list[str] | None = None,
) -> tuple[str, str, str, list[str]]:
    """Classifica l'evento nella tassonomia Calendario (category, nature, visibility, tags)."""
    combined = f"{title}\n{desc}".lower()
    tags: list[str] = list(raw_tags or [])
    seen_t = {t.lower() for t in tags}

    def add_tag(lbl: str) -> None:
        if lbl.lower() not in seen_t:
            seen_t.add(lbl.lower())
            tags.append(lbl)

    if "salò in scena" in combined or "salo in scena" in combined:
        add_tag("Salò in Scena")
    if "dialoghi sul golfo" in combined:
        add_tag("Dialoghi sul Golfo")
    if "stefylandia" in combined:
        add_tag("Stefylandia")
    if any(k in combined for k in ("concerto", "orchestra", "coro", "musica", "banda", "pianista", "vivaldi", "gospel", "jazz", "vokalensemble", "ballo con orchestra", "ballo liscio con orchestra")):
        add_tag("Musica")
    if any(k in combined for k in ("teatr", "spettacolo teatrale", "operetta", "compagnia teatrale")):
        add_tag("Teatro")
    if any(k in combined for k in ("bambin", "bimbi", "famiglie", "giocoleria", "magia per bambini", "pinocchio", "santa lucia", "trenino")):
        add_tag("Bambini")
    if any(k in combined for k in ("triathlon", "podistica", "running", "neon run", "karate", "galà dello sport", "sport", "yoga", "ginnastica", "body tonic")):
        add_tag("Sport")
    if any(k in combined for k in ("conferenza", "mostra", "visite guidate", "salotto d'autore", "presentazione del volume", "pres. libro", "diario di viaggio", "pittura", "storia", "museo")):
        add_tag("Cultura")

    # Categoria
    rc = _strip_accents_low(raw_cat)
    if rc in ("evento", "incontro", "corso", "mostra", "assemblea", "matrimonio", "condominiale", "chiusura", "festivita"):
        category = rc
    elif re.search(r"\bmatrimoni[o]?\b", combined):
        category = "matrimonio"
    elif re.search(r"\bcondomini[oa]\w*\b|\bgestioni\s+condominiali\b|\bsirio\b|\bcastiello\b|\bciato\b", combined):
        category = "condominiale"
    elif re.search(r"\bchiusura\b|\bsmontaggio\b|\bapertura\s+segreteria\b", combined):
        category = "chiusura"
    elif re.fullmatch(r"(?:pasqua|pasquetta|natale|capodanno|ferragosto|epifania)", combined.strip()):
        category = "festivita"
    elif re.search(r"\bmostra\b|\besposizione\b", combined):
        category = "mostra"
    elif re.search(r"\bcorso\b|\blaboratorio\b|\byoga\b|\bginnastica\b|\bbody\s+tonic\b|\bdanza\s+creativa\b|\binglese\b|\binformatica\b|\battivit[aà]\s+manuali\b|\bballo\s+liscio\b|\bballo\s+latino\b|\bformative\b|\bprove\s+(?:generali|spettacolo)\b", combined):
        category = "corso"
    elif re.search(r"\bcommissione\b|\briunione\b|\bassemblea\b|\bcomitato\s+di\s+gestione\b|\bsegretario\b|\bccnl\b|\briservata\s+per\b|\bgiunta\b|\bincontro\s+(?:volontari|con\s+i\s+soci)\b", combined):
        category = "assemblea"
    elif re.search(r"\bconferenza\b|\bconvegno\b|\bdiario\s+di\s+viaggio\b|\bsalotto\s+d['’]autore\b|\bciclo\s+di\s+incontri\b|\bpresentazione\b|\bpres\.\s*libro\b|\bserate\s+cai\b|\bincontro\s+pubblico\b|\bdialoghi\s+sul\s+golfo\b|\bincontri\s+di\s+giardinaggio\b|\btede?x\b|\beducazione\s+finanziaria\b|\bserata\s+sulla\b|\bgarda\s+storia\b", combined):
        category = "incontro"
    else:
        category = "evento"

    # Natura & visibilità
    if category in ("matrimonio", "condominiale"):
        nature = "terzi"
        visibility = "privato"
    elif category == "chiusura":
        nature = "istituzionale"
        visibility = "privato"
    elif any(k in combined for k in ("commissione", "segretario", "ccnl", "ufficio demografici", "corso anusca", "riservata per", "comitato di gestione", "riunione soci", "assemblea volontari", "assemblea ordinaria", "assemblea sindacale", "sindaco", "coprogettazione")):
        nature = "istituzionale"
        visibility = "privato"
    elif any(k in combined for k in ("soroptimist", "associazione", "gruppo alpini", "fondazione", "amici dell'arte", "amici del duomo", "chiaro del bosco", "vespa club", "garda running", "centro antiviolenza", "accademia", "banda", "mutuo soccorso", "anteas", "acli", "acat", "comunità energ")):
        nature = "patrocinata"
        visibility = "pubblico"
    else:
        nature = "comunale"
        visibility = "pubblico"

    if category == "corso" and any(k in combined for k in ("ufficio demografici", "corso provincia", "anusca")):
        nature = "istituzionale"
        visibility = "privato"

    return (category, nature, visibility, tags)


def _extract_organizer_from_text(text: str) -> str:
    if not text:
        return ""
    m = re.search(r"(?:a\s+cura\s+d(?:i|ell['’]|el|ella)|curato\s+d(?:a|all['’]))\s*([^\n.;]+)", text, re.I)
    if m:
        org = re.sub(r"\s+", " ", m.group(1)).strip(" -–—:.,;\"'“”")
        if org:
            return org[:160]
    known_orgs: list[tuple[re.Pattern[str], str]] = [
        (re.compile(r"fondazione\s+opcl", re.I), "Fondazione OPCL"),
        (re.compile(r"soroptimist\s+alto\s+garda", re.I), "Soroptimist Alto Garda"),
        (re.compile(r"soroptimist\s+garda\s+sud", re.I), "Soroptimist Garda Sud"),
        (re.compile(r"gruppo\s+alpini\s+di\s+sal[oò]", re.I), "Gruppo Alpini di Salò"),
        (re.compile(r"associazione\s+6\s+luglio", re.I), "Associazione 6 Luglio"),
        (re.compile(r"centro\s+antiviolenza\s+chiare\s+acque", re.I), "Centro Antiviolenza Chiare Acque"),
        (re.compile(r"gruppo\s+amici\s+dell['’]arte", re.I), "Gruppo Amici dell'Arte"),
        (re.compile(r"amici\s+del\s+duomo", re.I), "Amici del Duomo"),
        (re.compile(r"chiaro\s+del\s+bosco", re.I), "Associazione Il Chiaro del Bosco"),
        (re.compile(r"accademia(?:\s+di\s+musica)?\s+san\s+carlo", re.I), "Accademia di Musica San Carlo"),
        (re.compile(r"garda\s+running", re.I), "Garda Running"),
        (re.compile(r"ufficio\s+demografici", re.I), "Comune - Ufficio Demografici"),
        (re.compile(r"vespa\s+club(?:\s+sal[oò])?", re.I), "Vespa Club Salò"),
        (re.compile(r"\bserate\s+cai\b", re.I), "CAI Salò"),
        (re.compile(r"\bateneo\b", re.I), "Ateneo di Salò"),
        (re.compile(r"vigili\s+del\s+fuoco", re.I), "Vigili del Fuoco"),
    ]
    for pat, label in known_orgs:
        if pat.search(text):
            return label
    return ""


def _extract_times_from_sources(time_sources: list[str]) -> tuple[str, str, str]:
    """Estrae (startTime, endTime, openingTime) da una lista ordinata di righe."""
    start_time = ""
    end_time = ""
    opening_time = ""

    for line in time_sources:
        if not line or line.strip() in ("—", "-"):
            continue
        low = line.lower()
        if "apertura" in low and (_TIME_STRICT_RANGE_RE.search(line) or _TIME_EXPLICIT_COLON_RANGE_RE.search(line)):
            if not opening_time:
                opening_time = line.strip()[:100]
            continue

        m_rng = _TIME_STRICT_RANGE_RE.search(line) or _TIME_EXPLICIT_COLON_RANGE_RE.search(line)
        if m_rng and not start_time:
            st = _norm_time(m_rng.group(1))
            en = _norm_time(m_rng.group(2))
            if st:
                start_time = st
                end_time = en
                continue

        if not end_time:
            m_until = _TIME_UNTIL_RE.search(line)
            if m_until:
                en = _norm_time(m_until.group(1))
                if en:
                    end_time = en

        if not start_time:
            m_s = _TIME_SINGLE_RE.search(line)
            if m_s:
                st = _norm_time(m_s.group(1))
                if st:
                    start_time = st

    if not start_time:
        joined = "\n".join(time_sources)
        m_b = _TIME_BARE_RE.search(joined)
        if m_b:
            start_time = _norm_time(m_b.group(1))

    return (start_time, end_time, opening_time)


def _detect_source_kind(filename: str, file_bytes: bytes) -> str:
    low = str(filename or "").strip().lower()
    if low.endswith((".ics", ".ical", ".ifb", ".vcs")):
        return "ics"
    if low.endswith((".xlsx", ".xlsm")):
        return "xlsx"
    if low.endswith(".docx"):
        return "docx"
    if low.endswith(".pdf"):
        return "pdf"
    if low.endswith((".csv", ".tsv")):
        return "csv"
    if low.endswith(".json"):
        return "json"
    if low.endswith(".xml"):
        return "xml"

    # Sniffing sui byte se l'estensione manca o è ambigua
    if file_bytes.startswith(b"%PDF-"):
        return "pdf"
    if file_bytes.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(file_bytes), "r") as zf:
                names = set(zf.namelist())
                if "xl/workbook.xml" in names:
                    return "xlsx"
                if "word/document.xml" in names:
                    return "docx"
        except Exception:
            pass
    head = file_bytes[:512].decode("utf-8", errors="ignore").lstrip("\ufeff \t\r\n")
    head_up = head.upper()
    if head_up.startswith("BEGIN:VCALENDAR") or head_up.startswith("BEGIN:VEVENT"):
        return "ics"
    if head.startswith("{") or head.startswith("["):
        return "json"
    if head.startswith("<?xml") or head.startswith("<"):
        return "xml"
    text_lines = [ln for ln in file_bytes[:4096].decode("utf-8", errors="ignore").splitlines() if ln.strip()]
    if len(text_lines) >= 2:
        for delim in (";", "\t", ","):
            counts = [ln.count(delim) for ln in text_lines[:5]]
            if counts[0] >= 1 and all(c == counts[0] for c in counts):
                return "csv"
    raise ValueError(
        "Formato non supportato. Formati accettati: PDF, PDF.P7M/.P7M, DOCX, Excel (.xlsx/.xlsm), "
        "iCalendar (.ics/.ical/.vcs), CSV, JSON e XML."
    )


# ---------------------------------------------------------------------------
# Costruzione evento da blocco testuale (DOCX / PDF formato Salò e Assistente PA)
# ---------------------------------------------------------------------------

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
    highlight_hint: str = "",
) -> dict[str, Any] | None:
    import calendar_tools

    clean_lines = [(re.sub(r"\s+", " ", t).strip(), is_red) for t, is_red in lines if t and t.strip()]
    if not clean_lines:
        return None
    full_text = "\n".join(t for t, _ in clean_lines)
    if _EMPTY_WEEKDAY_ONLY_RE.fullmatch(full_text.strip()):
        return None

    # Salta blocchi che sono SOLO una data senza contenuto (es. "Giovedì 31 dicembre" isolato)
    if len(clean_lines) == 1 and _WEEKDAY_HEAD_RE.fullmatch(clean_lines[0][0].strip(" |-–:")):
        return None

    red_ratio = sum(1 for _, r in clean_lines if r) / max(1, len(clean_lines))
    is_draft = force_draft or red_ratio >= 0.45 or "??" in full_text

    time_sources = ([extra_time] if extra_time and extra_time.strip() not in ("—", "-") else []) + [l for l, _ in clean_lines]
    start_time, end_time, opening_time = _extract_times_from_sources(time_sources)

    space_name, backup_space, extra_spaces = _detect_spaces_in_text(full_text, spaces)
    if not space_name and highlight_hint:
        space_name = _match_space_to_catalog(highlight_hint, spaces)

    body_lines: list[str] = []
    skip_next_space_cont = False
    for idx, (line, _) in enumerate(clean_lines):
        if skip_next_space_cont:
            skip_next_space_cont = False
            if space_name and line.lower().strip(" .:") in space_name.lower():
                continue
        if idx == 0 and (_WEEKDAY_HEAD_RE.match(line) or _TWO_DAY_HEAD_RE.match(line)):
            stripped_head = re.sub(
                r"^(?:(?:luned[iì]|marted[iì]|mercoled[iì]|gioved[iì]|venerd[iì]|sabato|domenica|merc)\s+\d{1,2}\s+e\s+)?"
                r"(?:(?:luned[iì]|marted[iì]|mercoled[iì]|gioved[iì]|venerd[iì]|sabato|domenica|merc)\s+)?"
                r"(?:\d{1,2}(?:/\d{2}/20\d{2}|\s+[a-zàèéìòù]+(?:\s+20\d{2})?))\s*"
                r"(?:(?:\||-|–|—)\s*)?"
                r"(?:(?:dall[ea]\s+(?:ore\s+)?\d{1,2}(?:[.:,]\d{2})?\s*(?:alle|-|–|—)\s*(?:ore\s+)?\d{1,2}(?:[.:,]\d{2})?)|"
                r"(?:(?:alle\s+)?ore\s+\d{1,2}(?:[.:,]\d{2})?)|"
                r"(?:\d{1,2}[.:,]\d{2})|"
                r"(?:sera|mattina|pomeriggio))?",
                "",
                line,
                flags=re.I,
            ).strip(" |-–—:")
            stripped_head = re.sub(
                r"^(?:(?:alle\s+)?ore\s+\d{1,2}(?:[.:,]\d{2})?|dall[ea]\s+(?:ore\s+)?\d{1,2}(?:[.:,]\d{2})?(?:\s*(?:alle|-|–|—)\s*(?:ore\s+)?\d{1,2}(?:[.:,]\d{2})?)?)\s*",
                "",
                stripped_head,
                flags=re.I,
            ).strip(" |-–—:")
            if len(stripped_head) >= 4:
                body_lines.append(stripped_head)
            continue
        if _SPAN_DAYS_RE.fullmatch(line.strip()):
            continue
        cleaned_line = re.sub(r"^(?:sala\s+(?:dei\s+)?provveditori)\s*(?=[A-ZÀ-Ö])", "", line, flags=re.I).strip()
        if not cleaned_line:
            continue
        if re.match(r"^luogo\s*:", cleaned_line, flags=re.I):
            skip_next_space_cont = True
            continue
        place_probe = _strip_accents_low(cleaned_line).replace("presso l'", "").replace("presso ", "").strip(" .:")
        if not place_probe:
            continue
        if space_name and (
            place_probe == _strip_accents_low(space_name)
            or place_probe in (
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
                "online",
                "sala da definire",
                "fossa",
            )
            or re.fullmatch(r"(?:biblioteca|sala\s+(?:dei\s+)?provveditori|sala\s+giunta|sala\s+consigli(?:o|are)|auditorium\s+ceccato)\s*(?:[-–—]?\s*ore\s*\d{1,2}(?:[.:,]\d{2})?)?", place_probe, re.I)
            or (extra_spaces and "+" in cleaned_line and "provveditori" in place_probe)
        ):
            continue
        if opening_time and cleaned_line == opening_time:
            continue
        if _RAIN_BACKUP_RE.search(cleaned_line):
            continue
        if re.fullmatch(
            r"(?:(?:\||-|–|—)\s*)?(?:(?:alle\s+)?ore\s+\d{1,2}(?:[.:,]\d{2})?|dall[ea]\s+(?:ore\s+)?\d{1,2}(?:[.:,]\d{2})?(?:\s*(?:alle|-|–|—)\s*(?:ore\s+)?\d{1,2}(?:[.:,]\d{2})?)?)",
            cleaned_line,
            flags=re.I,
        ):
            continue
        body_lines.append(cleaned_line)

    if not body_lines:
        # Se tutto il testo era una riga sola (es. "EVENTO IN BIBLIOTECA" o "MATRIMONIO")
        fallback_line = clean_lines[0][0]
        if _WEEKDAY_HEAD_RE.fullmatch(fallback_line.strip(" |-–—:")):
            return None
        body_lines = [fallback_line]

    prelim_title = body_lines[0]
    prelim_desc = "\n".join(body_lines[1:])

    parsed_tags = [m.group(1) for m in re.finditer(r"#([A-Za-zÀ-ÖØ-öø-ÿ0-9_-]{2,40})", extra_tags or "")]
    category, nature, visibility, tags = _infer_classification_and_tags(
        prelim_title, prelim_desc, space_name, raw_tags=parsed_tags
    )

    if category == "matrimonio":
        title = "Matrimonio"
        extra_desc = " · ".join(l for l in body_lines if l.lower() != "matrimonio")
    else:
        title = prelim_title
        extra_desc = prelim_desc

    organizer = _extract_organizer_from_text(full_text)

    end_date = day_date
    m_span = _SPAN_DAYS_RE.search(full_text)
    if m_span:
        try:
            m1 = MONTHS_IT_MAP.get(_strip_accents_low(m_span.group(2)), day_date.month)
            d2 = int(m_span.group(3))
            m2 = MONTHS_IT_MAP.get(_strip_accents_low(m_span.group(4) or m_span.group(2)), m1)
            y2 = day_date.year + (1 if m2 < m1 else 0)
            cand_end = dt.date(y2, m2, d2)
            if cand_end >= day_date:
                end_date = cand_end
        except ValueError:
            pass
    else:
        m_two = _TWO_DAY_HEAD_RE.search(full_text)
        if m_two:
            try:
                d2 = int(m_two.group(2))
                mo = MONTHS_IT_MAP.get(_strip_accents_low(m_two.group(3)), day_date.month)
                y = int(m_two.group(4)) if m_two.group(4) else day_date.year
                cand_end = dt.date(y, mo, d2)
                if cand_end >= day_date:
                    end_date = cand_end
            except ValueError:
                pass

    anc_clean = re.sub(r"^\s*ANC\s*", "", (anc_text or "").strip(), flags=re.I).strip(" -–—:")
    anc_req = bool((anc_text or "").strip()) or ("anc" in (service_note or "").lower())
    clean_internal_parts: list[str] = []
    sn_clean = re.sub(r"\bDA\s+CONFERMARE\b", "", (service_note or ""), flags=re.I).strip(" -–—·")
    if sn_clean and not ("anc" in sn_clean.lower() and anc_req):
        clean_internal_parts.append(sn_clean)
    if extra_spaces:
        clean_internal_parts.append(f"Sale aggiuntive: {', '.join(extra_spaces)}")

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
        "nature": nature,
        "visibility": visibility,
        "status": "da_confermare" if is_draft else "confermato",
        "organizer": organizer,
        "tags": tags,
        "internalNotes": " · ".join(clean_internal_parts),
    }
    if anc_req:
        payload["ancRequested"] = True
        payload["ancNotes"] = anc_clean or ("" if sn_clean.upper() == "ANC" else (sn_clean if "anc" in sn_clean.lower() else ""))

    return calendar_tools.normalize_event(payload, spaces)


def _split_day_lines_into_blocks(
    lines: list[tuple[str, bool, int, float]]
) -> list[tuple[list[tuple[str, bool]], int, float, float]]:
    """Divide le righe di una cella giorno in blocchi evento, preservando la continuità tra cambio pagina.

    Input:  [(text, is_red, page_idx, y0), ...]
    Output: [(lines_without_pos, start_page, y_min, y_max), ...]
    """
    if not lines:
        return []
    blocks: list[tuple[list[tuple[str, bool]], int, float, float]] = []
    cur: list[tuple[str, bool]] = []
    cur_page = lines[0][2]
    cur_ymin = lines[0][3]
    cur_ymax = lines[0][3]
    prev_page: int | None = None
    prev_y: float | None = None
    prev_red: bool | None = None

    for text, is_red, page_idx, y0 in lines:
        starts_new = False
        if cur:
            same_page = (prev_page == page_idx)
            gap = (y0 - prev_y) if (same_page and prev_y is not None) else 12.0

            # Se il blocco corrente è SOLO una riga di intestazione data ("Giovedì 31 dicembre"),
            # non aprirne uno nuovo ma aggancia la riga successiva, salvo un'altra intestazione data.
            cur_is_header_only = len(cur) == 1 and bool(_WEEKDAY_HEAD_RE.fullmatch(cur[0][0].strip(" |-–—:")))

            if _WEEKDAY_HEAD_RE.match(text) or _TWO_DAY_HEAD_RE.match(text):
                starts_new = True
            elif same_page and gap > 22.0 and not cur_is_header_only:
                starts_new = True
            elif prev_red is not None and is_red != prev_red and (gap > 14.0 or not same_page):
                starts_new = True

        if starts_new and cur:
            blocks.append((cur, cur_page, cur_ymin, cur_ymax))
            cur = []
            cur_page = page_idx
            cur_ymin = y0
            cur_ymax = y0

        if not cur:
            cur_page = page_idx
            cur_ymin = y0
        cur.append((text, is_red))
        cur_ymax = y0 if page_idx == cur_page else cur_ymax + 20.0
        prev_page = page_idx
        prev_y = y0
        prev_red = is_red

    if cur:
        blocks.append((cur, cur_page, cur_ymin, cur_ymax))
    return blocks


def _merge_multiday_duplicates(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Unisce eventi identici ripetuti su giorni consecutivi (es. Mostra Isola del Garda, Salò Botanica, Carnevale)."""
    events_sorted = sorted(events, key=lambda e: (e["startDate"], e["title"].lower()))
    merged: list[dict[str, Any]] = []
    for ev in events_sorted:
        norm_title = re.sub(r"\s+", " ", ev["title"].strip().lower())
        norm_space = ev.get("space", "").strip().lower()
        ev_start = dt.date.fromisoformat(ev["startDate"])
        ev_end = dt.date.fromisoformat(ev["endDate"])
        matched = None
        for prev in reversed(merged):
            p_title = re.sub(r"\s+", " ", prev["title"].strip().lower())
            p_space = prev.get("space", "").strip().lower()
            if p_title != norm_title or p_space != norm_space:
                continue
            if prev.get("startTime", "") != ev.get("startTime", ""):
                continue
            p_start = dt.date.fromisoformat(prev["startDate"])
            p_end = dt.date.fromisoformat(prev["endDate"])
            if p_start <= ev_start <= p_end + dt.timedelta(days=1):
                matched = prev
                break
        if matched is not None:
            m_end = dt.date.fromisoformat(matched["endDate"])
            if ev_end > m_end:
                matched["endDate"] = ev_end.isoformat()
            if not matched.get("ancRequested") and ev.get("ancRequested"):
                matched["ancRequested"] = True
                matched["ancNotes"] = ev.get("ancNotes", "")
                matched["serviceNote"] = ev.get("serviceNote", "")
            elif not matched.get("serviceNote") and ev.get("serviceNote"):
                matched["serviceNote"] = ev["serviceNote"]
            if len(ev.get("description", "")) > len(matched.get("description", "")):
                matched["description"] = ev["description"]
            if not matched.get("organizer") and ev.get("organizer"):
                matched["organizer"] = ev["organizer"]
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


# ---------------------------------------------------------------------------
# 1. Parser PDF (Assistente PA landscape + Salò classico portrait + tabelle generiche)
# ---------------------------------------------------------------------------

def _parse_landscape_calendar_pdf(doc: Any, sp_list: list[dict[str, Any]]) -> list[dict[str, Any]]:
    parsed_events: list[dict[str, Any]] = []
    c1 = c2 = c3 = c4 = c5 = None
    doc_has_six_col = False

    for page_idx, page in enumerate(doc):
        w = float(page.rect.width or 595.0)
        h = float(page.rect.height or 842.0)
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
                if y0 > h - 36.0 and "Pagina " in txt:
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
        if page_idx == 0 and any("ULTIMO AGGIORNAMENTO" in t.upper() or "CALENDARIO EVENTI" in t.upper() for _, _, t, _ in items):
            if not any(_LAND_ROW_START_RE.match(t) for _, _, t, _ in items):
                continue

        if any(t.upper() == "ANC" or t.upper() == "NOTE" for _, _, t, _ in items):
            doc_has_six_col = True

        margin = 26.0
        if c1 is None:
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

        hdr_ys = [hy for hy, hx, ht, _ in items if ht == "DATA" and hx < margin + 35.0]
        if hdr_ys:
            for hy, hx, ht, _ in items:
                if not any(abs(hy - y_ref) <= 6.0 for y_ref in hdr_ys):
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
                if _LAND_EMPTY_ROW_RE.match(txt) or txt.upper() == "DATA" or txt.upper().startswith("EVENTI PROLUNGATI") or _MONTH_HEADER_RE.match(txt):
                    boundaries.append((y0, "sep", 0, 0))
                    continue

        boundaries.sort(key=lambda b: b[0])
        for b_idx, (y_start, kind, yr, mo) in enumerate(boundaries):
            if kind != "event":
                continue
            y_end = boundaries[b_idx + 1][0] - 2.5 if b_idx + 1 < len(boundaries) else h - 36.0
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
            note_txt = " ".join(note_txts).strip()
            is_draft = ("da confermare" in re.sub(r"\s+", " ", note_txt.lower())) or bool(ev_lines and ev_lines[0][1])

            ev = _build_event_from_block(
                day_date,
                ev_lines,
                note_txt,
                sp_list,
                extra_time=" ".join(time_txts).strip(),
                extra_tags=" ".join(tag_txts).strip(),
                anc_text=" ".join(anc_txts).strip(),
                force_draft=is_draft,
            )
            if ev:
                parsed_events.append(ev)

    return _merge_multiday_duplicates(parsed_events)


def _match_notes_to_blocks_by_y(
    blocks: list[tuple[list[tuple[str, bool]], int, float, float]],
    notes: list[tuple[str, int, float]],
) -> dict[int, str]:
    """Associa ciascuna nota della colonna destra (es. ANC) al blocco evento verticalmente più vicino."""
    if not blocks or not notes:
        return {}
    by_block: dict[int, list[str]] = {}
    for note_txt, n_page, n_y in notes:
        best_idx = 0
        best_dist = float("inf")
        for idx, (_blines, b_page, b_ymin, b_ymax) in enumerate(blocks):
            if b_page == n_page:
                if b_ymin - 8.0 <= n_y <= b_ymax + 12.0:
                    dist = 0.0
                else:
                    dist = min(abs(n_y - b_ymin), abs(n_y - b_ymax))
            else:
                dist = 1000.0 * abs(b_page - n_page) + abs(n_y - b_ymin)
            if dist < best_dist:
                best_dist = dist
                best_idx = idx
        by_block.setdefault(best_idx, []).append(note_txt)
    return {k: " ".join(v).strip() for k, v in by_block.items()}


def _parse_generic_rows_table(
    rows: list[list[Any]],
    spaces: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Parser deterministico per qualsiasi tabella (Excel / CSV / DOCX / PDF) con intestazioni standard."""
    import calendar_tools

    if not rows or len(rows) < 2:
        return []

    header_idx: int | None = None
    col_map: dict[str, int] = {}

    header_aliases: dict[str, tuple[str, ...]] = {
        "start_date": ("data inizio", "start date", "data", "giorno", "date", "dal"),
        "end_date": ("data fine", "end date", "al", "fine"),
        "start_time": ("ora inizio", "start time", "dalle", "inizio ora"),
        "end_time": ("ora fine", "end time", "alle", "fine ora"),
        "time_range": ("orario", "orari", "ora", "fascia oraria", "time"),
        "opening_time": ("apertura", "allestimento"),
        "title": ("evento", "titolo", "oggetto", "subject", "iniziativa", "attivita", "manifestazione", "nome evento", "title", "summary"),
        "description": ("descrizione", "dettagli", "programma", "description"),
        "space": ("luogo", "spazio", "sala", "sede", "location", "impianto", "struttura"),
        "backup_space": ("piano b", "pioggia", "riserva"),
        "tags": ("tag", "tags", "etichette", "categories"),
        "category": ("tipologia", "categoria", "tipo", "category"),
        "nature": ("inquadramento", "natura"),
        "visibility": ("visibilita", "pubblico", "privato"),
        "anc": ("anc", "note per anc"),
        "status": ("stato", "status", "conferma"),
        "organizer": ("organizzatore", "ufficio", "promotore", "ente", "associazione", "a cura di", "organizer"),
        "notes": ("note", "note interne", "annotazioni", "osservazioni", "notes"),
    }

    for r_idx in range(min(10, len(rows))):
        row = rows[r_idx]
        norm_headers = [
            re.sub(r"\([^)]*\)", "", _strip_accents_low(str(cell or ""))).strip(" :_-/")
            for cell in row
        ]
        candidate: dict[str, int] = {}
        # Passata 1: corrispondenza esatta prioritaria (es. "data inizio" batte "giorno settimana")
        for c_idx, h in enumerate(norm_headers):
            if not h:
                continue
            for field, aliases in header_aliases.items():
                if field in candidate:
                    continue
                if h in aliases:
                    candidate[field] = c_idx
                    break
        # Passata 2: corrispondenza per prefisso/token sui campi ancora scoperti
        for c_idx, h in enumerate(norm_headers):
            if not h or c_idx in candidate.values():
                continue
            if h in ("giorno settimana", "numero giorno", "giorno della settimana"):
                continue
            for field, aliases in header_aliases.items():
                if field in candidate:
                    continue
                if any(h.startswith(a) or a in [p.strip() for p in h.split("/")] for a in aliases):
                    candidate[field] = c_idx
                    break
        if "start_date" in candidate and "title" in candidate:
            header_idx = r_idx
            col_map = candidate
            break

    if header_idx is None:
        return []

    events: list[dict[str, Any]] = []
    for row in rows[header_idx + 1:]:
        if not row or all(not str(c or "").strip() for c in row):
            continue

        def _val(key: str) -> Any:
            idx = col_map.get(key)
            if idx is None or idx >= len(row):
                return ""
            return row[idx]

        start_d = _parse_flexible_date(_val("start_date"))
        raw_title = str(_val("title") or "").strip()
        if not start_d or not raw_title:
            continue
        end_d = _parse_flexible_date(_val("end_date")) or start_d
        if end_d < start_d:
            end_d = start_d

        st = _norm_time(str(_val("start_time") or ""))
        en = _norm_time(str(_val("end_time") or ""))
        tr = str(_val("time_range") or "").strip()
        if tr and (not st or not en):
            t_st, t_en, _ = _extract_times_from_sources([tr])
            st = st or t_st
            en = en or t_en

        raw_space = str(_val("space") or "").strip()
        space_name = _match_space_to_catalog(raw_space, spaces) if raw_space else ""
        backup_raw = str(_val("backup_space") or "").strip()
        backup_space = _match_space_to_catalog(backup_raw, spaces) if backup_raw else ""
        desc = str(_val("description") or "").strip()

        raw_tags_str = str(_val("tags") or "").strip()
        raw_tags = [t.strip(" #") for t in re.split(r"[,;]", raw_tags_str) if t.strip(" #")]

        raw_cat_str = _strip_accents_low(str(_val("category") or ""))
        cat_hint = ""
        for k in ("matrimonio", "condominiale", "chiusura", "festivita", "mostra", "corso", "incontro", "assemblea", "evento"):
            if k in raw_cat_str or (k == "chiusura" and "logistica" in raw_cat_str):
                cat_hint = k
                break

        category, nature, visibility, tags = _infer_classification_and_tags(
            raw_title, desc, space_name, raw_cat=cat_hint, raw_tags=raw_tags
        )

        raw_nat = _strip_accents_low(str(_val("nature") or ""))
        if "comunal" in raw_nat:
            nature = "comunale"
        elif "patrocin" in raw_nat:
            nature = "patrocinata"
        elif "terz" in raw_nat:
            nature = "terzi"
        elif "istituz" in raw_nat or "interno" in raw_nat:
            nature = "istituzionale"

        raw_vis = _strip_accents_low(str(_val("visibility") or ""))
        if "privat" in raw_vis or "chiuso" in raw_vis:
            visibility = "privato"
        elif "pubblic" in raw_vis:
            visibility = "pubblico"

        raw_status = _strip_accents_low(str(_val("status") or ""))
        if "annull" in raw_status or "cancel" in raw_status:
            status = "annullato"
        elif "confermare" in raw_status or "bozza" in raw_status or "tentative" in raw_status or "??" in raw_title:
            status = "da_confermare"
        else:
            status = "confermato"

        anc_raw = str(_val("anc") or "").strip()
        anc_req = bool(anc_raw) and _strip_accents_low(anc_raw) not in ("no", "0", "false", "-", "—")
        anc_notes = ""
        if anc_req:
            cleaned_anc = re.sub(r"^(?:s[iì]|yes|true|anc)\s*(?:[-–—:]\s*)?", "", anc_raw, flags=re.I).strip()
            anc_notes = cleaned_anc

        organizer = str(_val("organizer") or "").strip() or _extract_organizer_from_text(f"{raw_title}\n{desc}")
        notes = str(_val("notes") or "").strip()

        ev = calendar_tools.normalize_event({
            "title": raw_title,
            "description": desc,
            "startDate": start_d.isoformat(),
            "endDate": end_d.isoformat(),
            "startTime": st,
            "endTime": en,
            "openingTime": str(_val("opening_time") or "").strip(),
            "space": space_name,
            "backupSpace": backup_space,
            "category": category,
            "nature": nature,
            "visibility": visibility,
            "tags": tags,
            "status": status,
            "organizer": organizer,
            "ancRequested": anc_req,
            "ancNotes": anc_notes,
            "internalNotes": notes,
        }, spaces)
        events.append(ev)

    return events


def parse_pdf_detailed(pdf_bytes: bytes, spaces: list[dict[str, Any]]) -> dict[str, Any]:
    """Parsa un PDF e valuta se è strutturato o richiede OCR + AI."""
    warnings: list[str] = []
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        if doc.needs_pass:
            raise ValueError("Il file PDF è protetto da password.")
        n_pages = doc.page_count
        if n_pages == 0:
            return {"events": [], "detectedFormat": "PDF vuoto", "needsAi": False, "aiReason": "", "warnings": []}

        scanned_pages = pii_ocr.pages_to_ocr(doc, "auto")
        image_scanned_pages = [idx for idx in scanned_pages if doc[idx].get_images()]
        is_full_scan = len(scanned_pages) == n_pages or len(image_scanned_pages) >= max(1, (n_pages + 1) // 2)
        if is_full_scan:
            return {
                "events": [],
                "detectedFormat": f"PDF scansionato ({len(scanned_pages)}/{n_pages} pagine immagine)",
                "needsAi": True,
                "aiReason": f"Rilevate {len(scanned_pages)} pagine scansionate senza testo nativo: richiesto OCR interno + estrazione AI.",
                "warnings": warnings,
                "scannedPages": scanned_pages,
            }

        # 1) Formato Assistente PA (4/6 colonne, A4 verticale o orizzontale legacy)
        def _looks_like_assistente_pa_pdf() -> bool:
            for p in doc:
                if float(p.rect.width or 0) > float(p.rect.height or 0):
                    return True
                ptxt = p.get_text("text") or ""
                lines_u = [ln.strip().upper() for ln in ptxt.splitlines() if ln.strip()]
                has_hdr = "DATA" in lines_u and any(ln.startswith("ORARIO") for ln in lines_u)
                has_row = any(_LAND_ROW_START_RE.match(ln) for ln in lines_u)
                if has_hdr and has_row:
                    return True
            return False

        if _looks_like_assistente_pa_pdf():
            land_events = _parse_landscape_calendar_pdf(doc, spaces)
            if land_events:
                return {
                    "events": land_events,
                    "detectedFormat": "PDF Calendario Assistente PA",
                    "needsAi": False,
                    "aiReason": "",
                    "warnings": warnings,
                }

        # 2) Formato verticale mensile Comune di Salò (3/4 colonne, con continuità multi-pagina e ANC per Y)
        raw_days: list[tuple[dt.date, list[tuple[str, bool, int, float]], list[tuple[str, int, float]]]] = []
        cur_year: int | None = None
        cur_month: int | None = None
        cur_day_num: int | None = None
        cur_lines: list[tuple[str, bool, int, float]] = []
        cur_notes: list[tuple[str, int, float]] = []
        month_headers_found = 0
        total_text_chars = 0

        def flush_day() -> None:
            nonlocal cur_lines, cur_notes
            if cur_year and cur_month and cur_day_num:
                max_d = pycal.monthrange(cur_year, cur_month)[1]
                if 1 <= cur_day_num <= max_d and (cur_lines or cur_notes):
                    raw_days.append((dt.date(cur_year, cur_month, cur_day_num), list(cur_lines), list(cur_notes)))
            cur_lines = []
            cur_notes = []

        for page_idx, page in enumerate(doc):
            w = float(page.rect.width or 595.0)
            h = float(page.rect.height or 842.0)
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
                    total_text_chars += len(txt)
                    x0 = float(line["bbox"][0])
                    y0 = float(line["bbox"][1])
                    red_chars = 0
                    tot_chars = 0
                    for s in spans:
                        stxt = s.get("text", "").strip()
                        if not stxt:
                            continue
                        col_int = int(s.get("color", 0))
                        rr, gg, bb = (col_int >> 16) & 0xFF, (col_int >> 8) & 0xFF, col_int & 0xFF
                        tot_chars += len(stxt)
                        if rr >= 150 and gg <= 85 and bb <= 85:
                            red_chars += len(stxt)
                    is_red = tot_chars > 0 and (red_chars / tot_chars) >= 0.5
                    line_items.append((y0, x0, txt, is_red))

            # Le celle numero giorno e le intestazioni mese possono avere y0 leggermente
            # inferiore o superiore (2-5 pt) rispetto alla prima riga della colonna eventi
            # per diversa altezza font: anticipandole di 6 pt in ordinamento si evita che
            # la prima riga di un giorno finisca sul giorno precedente.
            def _sort_key_pdf(item: tuple[float, float, str, bool]) -> tuple[float, float]:
                iy, ix, itxt, _ = item
                if (ix < day_col_max_x and re.fullmatch(r"\d{1,2}", itxt)) or _MONTH_HEADER_RE.match(itxt):
                    return (iy - 6.0, ix)
                return (iy, ix)

            line_items.sort(key=_sort_key_pdf)

            for y0, x0, txt, is_red in line_items:
                if y0 > h - 34.0 and "Pagina " in txt:
                    continue
                if re.fullmatch(r"20\d{2}(?:\s*[-–—]\s*20\d{2})?", txt):
                    continue
                if page_idx == 0 and any(k in txt.upper() for k in ("CITTÀ DI SALÒ", "CALENDARIO EVENTI", "BOZZA INTERNA", "ULTIMO AGGIORNAMENTO")):
                    continue
                m_month = _MONTH_HEADER_RE.match(txt)
                if m_month:
                    flush_day()
                    cur_month = MONTHS_IT_MAP[_strip_accents_low(m_month.group(1))]
                    cur_year = int(m_month.group(2))
                    cur_day_num = None
                    month_headers_found += 1
                    continue

                if cur_year is None or cur_month is None:
                    continue

                if x0 < day_col_max_x:
                    if re.fullmatch(r"\d{1,2}", txt):
                        num = int(txt)
                        max_d = pycal.monthrange(cur_year, cur_month)[1]
                        if 1 <= num <= max_d:
                            flush_day()
                            cur_day_num = num
                            continue
                    if txt in ("V", "L", "M", "G", "S", "D", "m") and cur_day_num is not None:
                        continue
                    if re.fullmatch(r"(?:LUN|MAR|MER|GIO|VEN|SAB|DOM|Lun|Mar|Mer|Gio|Ven|Sab|Dom|Mart|c|ven|sab|dom)", txt):
                        continue

                if x0 >= note_col_min_x:
                    cur_notes.append((txt, page_idx, y0))
                    continue

                if x0 < w * 0.28 and re.fullmatch(r"(?:LUN|MAR|MER|GIO|VEN|SAB|DOM|Lun|Mar|Mer|Gio|Ven|Sab|Dom|L|M|G|V|S|D)", txt):
                    continue

                if cur_day_num is not None:
                    cur_lines.append((txt, is_red, page_idx, y0))

        flush_day()

        if month_headers_found > 0:
            parsed_events: list[dict[str, Any]] = []
            for day_date, day_lines, day_notes in raw_days:
                blocks = _split_day_lines_into_blocks(day_lines)
                notes_by_idx = _match_notes_to_blocks_by_y(blocks, day_notes)
                for idx_b, (blk_lines, _bp, _ymin, _ymax) in enumerate(blocks):
                    note_for_blk = notes_by_idx.get(idx_b, "")
                    anc_for_blk = note_for_blk if "anc" in note_for_blk.lower() else ""
                    ev = _build_event_from_block(
                        day_date,
                        blk_lines,
                        "" if anc_for_blk else note_for_blk,
                        spaces,
                        anc_text=anc_for_blk,
                    )
                    if ev:
                        parsed_events.append(ev)
            merged = _merge_multiday_duplicates(parsed_events)
            if merged:
                return {
                    "events": merged,
                    "detectedFormat": "PDF Calendario tabellare mensile",
                    "needsAi": False,
                    "aiReason": "",
                    "warnings": warnings,
                }

        # 3) Tentativo su tabelle generiche PDF (find_tables di PyMuPDF)
        generic_rows: list[list[Any]] = []
        for page in doc:
            try:
                tf = page.find_tables()
                for tbl in (tf.tables if tf else []):
                    extracted = tbl.extract() or []
                    generic_rows.extend(extracted)
            except Exception:
                continue
        if generic_rows:
            gen_events = _parse_generic_rows_table(generic_rows, spaces)
            if gen_events:
                return {
                    "events": gen_events,
                    "detectedFormat": "PDF tabella generica",
                    "needsAi": False,
                    "aiReason": "",
                    "warnings": warnings,
                }

        needs_ai = total_text_chars >= 30
        return {
            "events": [],
            "detectedFormat": "PDF non tabellare / formato libero",
            "needsAi": needs_ai,
            "aiReason": "Il PDF non segue una struttura calendario tabellare standard: avvio estrazione automatica con AI." if needs_ai else "",
            "warnings": warnings,
        }


# ---------------------------------------------------------------------------
# 2. Parser DOCX (Salò classico + Assistente PA 6 col. + tabelle generiche)
# ---------------------------------------------------------------------------

_HIGHLIGHT_TO_SPACE_HINT: dict[str, str] = {
    "green": "Sala Provveditori",
    "magenta": "Biblioteca Auditorium",
    "yellow": "Auditorium P. Ceccato",
    "cyan": "Centro Sociale Sala Conferenze",
}


def parse_docx_detailed(docx_bytes: bytes, spaces: list[dict[str, Any]]) -> dict[str, Any]:
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    with zipfile.ZipFile(io.BytesIO(docx_bytes), "r") as zf:
        xml_bytes = zf.read("word/document.xml")
    root_el = ET.fromstring(xml_bytes)
    w_ns = f"{{{ns['w']}}}"

    def extract_cell_lines(tc: ET.Element) -> tuple[list[tuple[str, bool, int, float]], str]:
        """Estrae righe dalla cella gestendo <w:br/>, testo rosso e cambi di evidenziazione."""
        out: list[tuple[str, bool, int, float]] = []
        y_fake = 0.0
        hint_space = ""

        for p in tc.findall(".//w:p", ns):
            sublines: list[list[tuple[str, bool, str]]] = [[]]
            for r in p.findall(".//w:r", ns):
                col_el = r.find("./w:rPr/w:color", ns)
                is_run_red = False
                if col_el is not None:
                    cval = (col_el.attrib.get(f"{w_ns}val") or "").upper()
                    if len(cval) == 6 and all(ch in "0123456789ABCDEF" for ch in cval):
                        rr, gg, bb = int(cval[0:2], 16), int(cval[2:4], 16), int(cval[4:6], 16)
                        is_run_red = rr >= 150 and gg <= 85 and bb <= 85

                hl_el = r.find("./w:rPr/w:highlight", ns)
                hl_val = (hl_el.attrib.get(f"{w_ns}val") or "").lower() if hl_el is not None else ""
                if not hl_val:
                    shd_el = r.find("./w:rPr/w:shd", ns)
                    if shd_el is not None:
                        fill_val = (shd_el.attrib.get(f"{w_ns}fill") or "").upper()
                        if fill_val in ("00FF00", "00E600", "22C55E", "16A34A"):
                            hl_val = "green"
                        elif fill_val in ("FF00FF", "E81CFF", "D946EF"):
                            hl_val = "magenta"
                        elif fill_val in ("FFFF00", "FDE047"):
                            hl_val = "yellow"
                        elif fill_val in ("00FFFF", "00D4FF"):
                            hl_val = "cyan"

                if hl_val in _HIGHLIGHT_TO_SPACE_HINT and not hint_space:
                    hint_space = _HIGHLIGHT_TO_SPACE_HINT[hl_val]

                for child in list(r):
                    tag = child.tag
                    if tag in (f"{w_ns}br", f"{w_ns}cr"):
                        sublines.append([])
                    elif tag == f"{w_ns}t" and child.text:
                        sublines[-1].append((child.text, is_run_red, hl_val))

            emitted_any = False
            for segs in sublines:
                # Inserisci uno spazio se due run adiacenti hanno highlight diverso senza spazio
                parts: list[str] = []
                prev_hl = ""
                red_chars = 0
                tot_chars = 0
                for txt_seg, seg_red, seg_hl in segs:
                    if parts and prev_hl != seg_hl and parts[-1] and not parts[-1][-1].isspace() and not txt_seg[0].isspace():
                        parts.append(" ")
                    parts.append(txt_seg)
                    prev_hl = seg_hl
                    st = txt_seg.strip()
                    if st:
                        tot_chars += len(st)
                        if seg_red:
                            red_chars += len(st)
                line_txt = "".join(parts).strip()
                if not line_txt:
                    continue
                is_red = tot_chars > 0 and (red_chars / tot_chars) >= 0.5
                out.append((line_txt, is_red, 0, y_fake))
                y_fake += 12.0
                emitted_any = True
            if not emitted_any:
                y_fake += 26.0
        return (out, hint_space)

    cur_year: int | None = None
    cur_month: int | None = None
    month_headers_found = 0
    parsed_events: list[dict[str, Any]] = []
    generic_tables_rows: list[list[str]] = []

    for tbl in root_el.findall(".//w:tbl", ns):
        tbl_rows_plain: list[list[str]] = []
        for tr in tbl.findall("./w:tr", ns):
            cells = tr.findall("./w:tc", ns)
            if not cells:
                continue
            cell_extracted = [extract_cell_lines(c) for c in cells]
            row_texts = [" ".join(t for t, _, _, _ in ce[0]).strip() for ce in cell_extracted]
            tbl_rows_plain.append(row_texts)

            found_month = False
            for rt in row_texts:
                m_mo = _MONTH_HEADER_RE.match(rt)
                if m_mo:
                    cur_month = MONTHS_IT_MAP[_strip_accents_low(m_mo.group(1))]
                    cur_year = int(m_mo.group(2))
                    month_headers_found += 1
                    found_month = True
                    break
            if found_month or cur_year is None or cur_month is None:
                continue

            first_up = row_texts[0].upper() if row_texts else ""
            if first_up == "DATA" or first_up.startswith("EVENTI PROLUNGATI"):
                continue

            max_d = pycal.monthrange(cur_year, cur_month)[1]
            day_num = _extract_day_number_from_cell(row_texts[0], max_d)
            if day_num is None:
                continue
            day_date = dt.date(cur_year, cur_month, day_num)

            # Formato Assistente PA a 6 colonne
            if len(cells) == 6:
                ev_lines, hl_hint = cell_extracted[2]
                if not ev_lines:
                    continue
                ev = _build_event_from_block(
                    day_date,
                    [(t, r) for t, r, _, _ in ev_lines],
                    row_texts[5],
                    spaces,
                    extra_time=row_texts[1],
                    extra_tags=row_texts[3],
                    anc_text=row_texts[4],
                    force_draft=("da confermare" in row_texts[5].lower()),
                    highlight_hint=hl_hint,
                )
                if ev:
                    parsed_events.append(ev)
                continue

            # Formato classico 4 col (num|wd|eventi|note), 3 col (num+wd|eventi|note), 2 col
            if len(cells) >= 4:
                ev_lines, hl_hint = cell_extracted[2]
                note_lines, _ = cell_extracted[3]
            elif len(cells) == 3:
                ev_lines, hl_hint = cell_extracted[1]
                note_lines, _ = cell_extracted[2]
            elif len(cells) == 2:
                ev_lines, hl_hint = cell_extracted[1]
                note_lines = []
            else:
                continue

            blocks = _split_day_lines_into_blocks(ev_lines)
            note_items = [(t, p, y) for t, _, p, y in note_lines]
            notes_by_idx = _match_notes_to_blocks_by_y(blocks, note_items)
            for idx_b, (blk_lines, _bp, _ymin, _ymax) in enumerate(blocks):
                note_for_blk = notes_by_idx.get(idx_b, "")
                anc_for_blk = note_for_blk if "anc" in note_for_blk.lower() else ""
                ev = _build_event_from_block(
                    day_date,
                    blk_lines,
                    "" if anc_for_blk else note_for_blk,
                    spaces,
                    anc_text=anc_for_blk,
                    highlight_hint=hl_hint if len(blocks) == 1 else "",
                )
                if ev:
                    parsed_events.append(ev)
        generic_tables_rows.extend(tbl_rows_plain)

    if month_headers_found > 0 and parsed_events:
        return {
            "events": _merge_multiday_duplicates(parsed_events),
            "detectedFormat": "DOCX Calendario tabellare mensile",
            "needsAi": False,
            "aiReason": "",
            "warnings": [],
        }

    # Fallback: tabella generica in DOCX (Data | Ora | Evento | Luogo ...)
    if generic_tables_rows:
        gen_events = _parse_generic_rows_table(generic_tables_rows, spaces)
        if gen_events:
            return {
                "events": gen_events,
                "detectedFormat": "DOCX tabella generica",
                "needsAi": False,
                "aiReason": "",
                "warnings": [],
            }

    all_text = _extract_docx_plain_text(docx_bytes)
    needs_ai = len(all_text.strip()) >= 30
    return {
        "events": [],
        "detectedFormat": "DOCX formato libero / non tabellare",
        "needsAi": needs_ai,
        "aiReason": "Il documento Word non ha una tabella calendario standard: avvio estrazione automatica con AI." if needs_ai else "",
        "warnings": [],
    }


def _extract_docx_plain_text(docx_bytes: bytes) -> str:
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    w_ns = f"{{{ns['w']}}}"
    with zipfile.ZipFile(io.BytesIO(docx_bytes), "r") as zf:
        root_el = ET.fromstring(zf.read("word/document.xml"))
    lines: list[str] = []
    for p in root_el.findall(".//w:p", ns):
        parts: list[str] = []
        for r in p.findall(".//w:r", ns):
            for child in list(r):
                if child.tag in (f"{w_ns}br", f"{w_ns}cr"):
                    parts.append("\n")
                elif child.tag == f"{w_ns}t" and child.text:
                    parts.append(child.text)
        txt = "".join(parts).strip()
        if txt:
            lines.append(txt)
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 3. Parser Excel (.xlsx / .xlsm): Tabellare + Griglia settimanale multi-foglio
# ---------------------------------------------------------------------------

def _parse_sheet_week_header(sheet_name: str) -> dict[str, Any] | None:
    """Estrae giorno/mese/anno dal nome del foglio settimanale (tollerante a refusi e anno mancante)."""
    s = _strip_accents_low(sheet_name)
    s = re.sub(r"[°º]", "", s)
    s = re.sub(r"(\d)([a-z])", r"\1 \2", s)
    s = re.sub(r"([a-z])(\d)", r"\1 \2", s)
    s = re.sub(r"\s+", " ", s).strip(" -–—")

    year_m = re.search(r"\b(20\d{2})\b", s)
    year = int(year_m.group(1)) if year_m else None
    s_no_year = re.sub(r"\b20\d{2}\b", "", s).strip(" -–—")

    # Caso A: due mesi (es. "23 febbraio - 1 marzo", "28 dicembre - 3 gennaio", "27 dic - 2 genaio")
    m_two = re.match(r"^(\d{1,2})\s+([a-z]+)\s*[-–—]\s*(\d{1,2})\s+([a-z]+)$", s_no_year)
    if m_two:
        d1 = int(m_two.group(1))
        mo1 = MONTHS_IT_MAP.get(m_two.group(2))
        d2 = int(m_two.group(3))
        mo2 = MONTHS_IT_MAP.get(m_two.group(4))
        if mo1 and mo2:
            # Se il nome finisce con anno (es. "28 dicembre-3 gennaio 2027"), l'anno di start è year-1
            start_year = (year - 1) if (year and mo2 < mo1) else year
            return {"d1": d1, "m1": mo1, "d2": d2, "m2": mo2, "start_year": start_year, "end_year": year}

    # Caso B: un solo mese (es. "9 - 15 febbraio", "5 - 11 aprile")
    m_one = re.match(r"^(\d{1,2})\s*[-–—]\s*(\d{1,2})\s+([a-z]+)$", s_no_year)
    if m_one:
        d1 = int(m_one.group(1))
        d2 = int(m_one.group(2))
        mo = MONTHS_IT_MAP.get(m_one.group(3))
        if mo:
            return {"d1": d1, "m1": mo, "d2": d2, "m2": mo, "start_year": year, "end_year": year}

    return None


def _parse_grid_time_slot(val: Any) -> tuple[str, str] | None:
    """Interpreta le etichette di fascia oraria della colonna Orario (es. '9,00-9,30', '15-00-15,30', 18.0, 19.45)."""
    if val is None:
        return None
    if isinstance(val, (int, float)):
        h = int(val)
        mi = int(round((float(val) - h) * 100))
        if 0 <= h <= 23 and 0 <= mi <= 59:
            st = f"{h:02d}:{mi:02d}"
            # Fascia standard 30 min (per 19:45 -> 20:00)
            end_mins = (h * 60 + mi) + (15 if mi == 45 else 30)
            en = f"{min(23, end_mins // 60):02d}:{end_mins % 60:02d}"
            return (st, en)
        return None
    s = str(val).strip()
    if not s:
        return None
    # "15-00-15,30" (trattino al posto della virgola nel primo orario)
    m_weird = re.fullmatch(r"(\d{1,2})-(\d{2})\s*[-–—]\s*(\d{1,2})[.,:](\d{2})", s)
    if m_weird:
        st = _norm_time(f"{m_weird.group(1)}:{m_weird.group(2)}")
        en = _norm_time(f"{m_weird.group(3)}:{m_weird.group(4)}")
        return (st, en) if (st and en) else None
    m_rng = re.fullmatch(r"(\d{1,2}[.,:]\d{2})\s*[-–—]\s*(\d{1,2}[.,:]\d{2})", s)
    if m_rng:
        st = _norm_time(m_rng.group(1))
        en = _norm_time(m_rng.group(2))
        return (st, en) if (st and en) else None
    m_single = re.fullmatch(r"(\d{1,2})[.,:](\d{2})", s)
    if m_single:
        h, mi = int(m_single.group(1)), int(m_single.group(2))
        if 0 <= h <= 23 and 0 <= mi <= 59:
            st = f"{h:02d}:{mi:02d}"
            end_mins = (h * 60 + mi) + (15 if mi == 45 else 30)
            en = f"{min(23, end_mins // 60):02d}:{end_mins % 60:02d}"
            return (st, en)
    return None


def _drag_fill_canonical_key(text: str) -> str:
    """Normalizza il testo cella per fondere i drag-fill accidentali di Excel (es. 22:00/22:01, onda1..4, 1-2..1-8)."""
    s = _strip_accents_low(text)
    s = re.sub(r"\s+", " ", s).strip()
    # Rimuove "no pagamento" solo dal confronto di continuità (es. prima cella "Mutuo soccorso NO PAGAMENTO", poi "Mutuo soccorso")
    s = re.sub(r"\bno\s+pagamento\b", "", s).strip()
    # Rimuove eventuali ore finali incrementate (es. "20:00 - 22:01" -> "20:00 - 22:")
    s = re.sub(r"\b(\d{1,2}:\d{2})\s*-\s*\d{1,2}:\d{2}\b", r"\1", s)
    # Rimuove sequenze numeriche finali (es. "1 - 2" .. "1 - 8" oppure "onda1" .. "onda4")
    s = re.sub(r"(?:\b\d+\s*-\s*\d+|\d+)\s*$", "", s).strip(" -–—:")
    return s


def _parse_weekly_grid_workbook(wb: Any, spaces: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[str]]:
    """Parsa un workbook Excel a griglia settimanale multi-foglio (es. Centro Sociale)."""
    import calendar_tools

    sheet_names = list(wb.sheetnames)
    parsed_headers = [_parse_sheet_week_header(name) for name in sheet_names]
    valid_week_sheets = sum(1 for h in parsed_headers if h is not None)
    if valid_week_sheets == 0:
        return ([], [])

    # Deduzione anni mancanti in avanti e indietro lungo la sequenza dei fogli
    last_year: int | None = None
    last_month: int | None = None
    for hdr in parsed_headers:
        if hdr is None:
            continue
        if hdr["start_year"] is not None:
            last_year = hdr["start_year"]
            last_month = hdr["m1"]
        elif last_year is not None:
            yr = last_year + (1 if (last_month is not None and hdr["m1"] < last_month and last_month >= 11) else 0)
            hdr["start_year"] = yr
            hdr["end_year"] = yr + (1 if hdr["m2"] < hdr["m1"] else 0)
            last_year = hdr["end_year"]
            last_month = hdr["m2"]

    # Passata all'indietro per eventuali primi fogli senza anno
    next_year: int | None = None
    next_month: int | None = None
    for hdr in reversed(parsed_headers):
        if hdr is None:
            continue
        if hdr["start_year"] is not None:
            next_year = hdr["start_year"]
            next_month = hdr["m1"]
        elif next_year is not None:
            yr = next_year - (1 if (next_month is not None and hdr["m1"] > next_month and next_month <= 2) else 0)
            hdr["start_year"] = yr
            hdr["end_year"] = yr + (1 if hdr["m2"] < hdr["m1"] else 0)
            next_year = yr
            next_month = hdr["m1"]

    events: list[dict[str, Any]] = []
    warnings: list[str] = []

    for s_idx, sheet_name in enumerate(sheet_names):
        hdr = parsed_headers[s_idx]
        if hdr is None or hdr["start_year"] is None:
            continue
        try:
            week_start = dt.date(hdr["start_year"], hdr["m1"], hdr["d1"])
        except ValueError:
            warnings.append(f"Foglio «{sheet_name}»: data iniziale non valida, saltato.")
            continue

        ws = wb[sheet_name]
        max_row = min(ws.max_row or 0, 80)
        max_col = min(ws.max_column or 0, 100)
        if max_row < 4 or max_col < 5:
            continue

        grid = [
            [ws.cell(row=r, column=c).value for c in range(1, max_col + 1)]
            for r in range(1, max_row + 1)
        ]

        # Trova la colonna "Orario" (quella con il maggior numero di fasce orarie valide)
        time_col_idx: int | None = None
        best_slot_count = 0
        for c_idx in range(max_col):
            cnt = 0
            for r_idx in range(max_row):
                if _parse_grid_time_slot(grid[r_idx][c_idx]) is not None:
                    cnt += 1
            if cnt > best_slot_count:
                best_slot_count = cnt
                time_col_idx = c_idx

        if time_col_idx is None or best_slot_count < 3:
            continue

        # Trova righe con fasce orarie valide nella time_col_idx
        time_rows: list[tuple[int, str, str]] = []
        for r_idx in range(max_row):
            slot = _parse_grid_time_slot(grid[r_idx][time_col_idx])
            if slot is not None:
                time_rows.append((r_idx, slot[0], slot[1]))
        first_time_row = time_rows[0][0]

        # Trova la riga dei giorni (sopra first_time_row, a partire da time_col_idx + 1)
        day_row_idx: int | None = None
        day_cols: list[tuple[int, dt.date]] = []
        for r_idx in range(max(0, first_time_row - 4), first_time_row):
            found_days: list[tuple[int, dt.date]] = []
            for c_idx in range(time_col_idx + 1, max_col):
                val = grid[r_idx][c_idx]
                if val is None:
                    continue
                s_val = _strip_accents_low(str(val))
                s_val = re.sub(r"[°º]", "", s_val)
                m_day = re.match(r"^(\d{1,2})\s*([a-z]+)$", s_val)
                if not m_day:
                    continue
                day_num = int(m_day.group(1))
                wd_tok = m_day.group(2)
                wd_num = WEEKDAY_IT_TO_NUM.get(wd_tok) or WEEKDAY_IT_TO_NUM.get(wd_tok[:3])
                if wd_num is None:
                    continue
                # Calcola data esatta a partire da week_start (gestisce anche typo "29 Domenica" a feb 2026)
                offset = (wd_num - week_start.weekday()) % 7
                cand_date = week_start + dt.timedelta(days=offset)
                if cand_date.day != day_num and day_num == 29 and cand_date.month == 3 and cand_date.day == 1:
                    warnings.append(f"Foglio «{sheet_name}»: corretto '29 Domenica' in 01/03/{cand_date.year}.")
                found_days.append((c_idx, cand_date))
            if len(found_days) >= 5:
                day_row_idx = r_idx
                day_cols = found_days
                break

        if day_row_idx is None or not day_cols:
            continue

        # Riga delle sale (subito sotto day_row_idx)
        room_row_idx = day_row_idx + 1
        if room_row_idx >= max_row:
            continue

        # Verifica se questo foglio usa i nomi sale del Centro Sociale
        room_labels_sample = " ".join(
            str(grid[room_row_idx][c] or "") for c in range(time_col_idx + 1, max_col)
        )
        is_centro_sociale_grid = bool(
            re.search(r"sala\s+conferenz|saletta\s+di\s+ritrovo|saletta\s+bar", room_labels_sample, re.I)
        )

        # Mappa ciascuna colonna (da day_cols[0] in poi) a (data, spazio)
        col_assignments: list[tuple[int, dt.date, str]] = []
        for d_i, (start_c, cur_date) in enumerate(day_cols):
            end_c = day_cols[d_i + 1][0] if d_i + 1 < len(day_cols) else min(max_col, start_c + 7)
            for offset_c, c_idx in enumerate(range(start_c, end_c)):
                raw_room = str(grid[room_row_idx][c_idx] or "").strip()
                if not raw_room:
                    # Fallback posizionale se una singola intestazione sala è vuota (es. 12-18 luglio 2027 B2)
                    if is_centro_sociale_grid and offset_c == 0:
                        raw_room = "Sala CONFERENZE"
                    else:
                        continue
                if is_centro_sociale_grid:
                    mapped_room = ""
                    for pat, sp_name in _CENTRO_SOCIALE_ROOM_MAP:
                        if pat.search(raw_room):
                            mapped_room = _match_space_to_catalog(sp_name, spaces)
                            break
                    if not mapped_room:
                        mapped_room = _match_space_to_catalog(f"Centro Sociale {raw_room}", spaces)
                else:
                    mapped_room = _match_space_to_catalog(raw_room, spaces)
                col_assignments.append((c_idx, cur_date, mapped_room))

        # Raccogli gli eventi grezzi per questo foglio (fondendo le righe contigue della stessa colonna)
        sheet_events: list[dict[str, Any]] = []
        sunday_orchestra_notes: dict[str, tuple[str, str, str]] = {}  # day_iso -> (st, en, text)

        for c_idx, cur_date, room_name in col_assignments:
            # Controlla anche eventuale riga "Orario" sopra first_time_row (es. riga 3 contiene "15:00-19:00 ragnoli..." in alcuni fogli!)
            for pre_r in range(room_row_idx + 1, first_time_row):
                pre_txt = re.sub(r"\s+", " ", str(grid[pre_r][c_idx] or "")).strip()
                if pre_txt and len(pre_txt) >= 3:
                    m_orc = re.match(r"^(\d{1,2}[:.]\d{2})\s*[-–— ]+\s*(\d{1,2}[:.]\d{2})\s+(.+)$", pre_txt)
                    if m_orc and cur_date.weekday() == 6:
                        sunday_orchestra_notes[cur_date.isoformat()] = (
                            _norm_time(m_orc.group(1)),
                            _norm_time(m_orc.group(2)),
                            m_orc.group(3).strip(),
                        )

            runs: list[dict[str, Any]] = []
            for r_idx, slot_st, slot_en in time_rows:
                raw_cell = str(grid[r_idx][c_idx] or "").strip()
                raw_cell = re.sub(r"\s+", " ", raw_cell).strip()
                if not raw_cell or re.fullmatch(r"[.,;:_\-–—]+", raw_cell):
                    continue

                # Caso speciale: nota orchestra domenicale scritta nella riga 9,00-9,30 (es. "15:00-19:00 marzia pace...")
                m_orc = re.match(r"^(\d{1,2}[:.]\d{2})\s*[-–— ]+\s*(\d{1,2}[:.]\d{2})\s+(.+)$", raw_cell)
                if m_orc and cur_date.weekday() == 6 and slot_st <= "10:00":
                    sunday_orchestra_notes[cur_date.isoformat()] = (
                        _norm_time(m_orc.group(1)),
                        _norm_time(m_orc.group(2)),
                        m_orc.group(3).strip(),
                    )
                    continue

                canon = _drag_fill_canonical_key(raw_cell)
                if runs and runs[-1]["canon"] == canon and runs[-1]["last_r"] == r_idx - 1:
                    runs[-1]["end"] = slot_en
                    runs[-1]["last_r"] = r_idx
                    if len(raw_cell) > len(runs[-1]["text"]) and not re.search(r"(?:22:0[1-9]|onda[2-9]|1\s*-\s*[3-9])$", raw_cell, re.I):
                        runs[-1]["text"] = raw_cell
                else:
                    runs.append({
                        "canon": canon,
                        "text": raw_cell,
                        "start": slot_st,
                        "end": slot_en,
                        "last_r": r_idx,
                    })

            for run in runs:
                txt = run["text"]
                st_time = run["start"]
                en_time = run["end"]
                notes_parts: list[str] = []

                # Rimuovi orario esplicito all'inizio della cella (es. "20:30 Corea del sud...")
                m_lead_t = re.match(r"^(\d{1,2}[:.]\d{2})\s+(.+)$", txt)
                if m_lead_t:
                    explicit_st = _norm_time(m_lead_t.group(1))
                    if explicit_st:
                        st_time = explicit_st
                        txt = m_lead_t.group(2).strip()

                # Estrai eventuale range orario esplicito nel testo (es. "acat -convegno 20:00 - 22:00")
                m_in_rng = re.search(r"\b(\d{1,2}[:.]\d{2})\s*[-–—]\s*(\d{1,2}[:.]\d{2})\b", txt)
                if m_in_rng:
                    t1 = _norm_time(m_in_rng.group(1))
                    t2 = _norm_time(m_in_rng.group(2))
                    if t1 and t2:
                        st_time, en_time = t1, t2
                        txt = re.sub(r"\b\d{1,2}[:.]\d{2}\s*[-–—]\s*\d{1,2}[:.]\d{2}\b", "", txt).strip(" -–—:")

                # Rimuovi numeri drag-fill finali tipo "1 - 2" su "corso inglese base intermedio 1-2" solo se drag-fill (onda1)
                txt = re.sub(r"\b(onda)\s*1\b", r"\1", txt, flags=re.I)

                # Estrai note amministrative/interne ("NO PAGAMENTO", telefoni privati)
                if re.search(r"\bno\s+pagamento\b", txt, re.I):
                    notes_parts.append("No pagamento")
                    txt = re.sub(r"\bno\s+pagamento\b", "", txt, flags=re.I).strip(" -–—:")

                m_phone = _PHONE_RE.search(txt)
                if m_phone:
                    # Rimuove cellulare dal titolo pubblico e lo lascia eventualmente solo come nota interna se serve
                    txt = re.sub(r"\([^)]*3\d{2}[^)]*\)", "", txt).strip()
                    txt = _PHONE_RE.sub("", txt).strip(" -–—:")

                low_t = txt.lower()
                if "annullat" in low_t:
                    status = "annullato"
                elif "??" in txt:
                    status = "da_confermare"
                    txt = txt.replace("?", "").strip(" -–—")
                else:
                    status = "confermato"

                if not txt:
                    continue

                category, nature, visibility, tags = _infer_classification_and_tags(txt, "", room_name)
                organizer = _extract_organizer_from_text(txt)

                ev = calendar_tools.normalize_event({
                    "title": txt,
                    "description": "",
                    "startDate": cur_date.isoformat(),
                    "endDate": cur_date.isoformat(),
                    "startTime": st_time,
                    "endTime": en_time,
                    "space": room_name,
                    "category": category,
                    "nature": nature,
                    "visibility": visibility,
                    "tags": tags,
                    "status": status,
                    "organizer": organizer,
                    "internalNotes": " · ".join(notes_parts),
                }, spaces)
                sheet_events.append(ev)

        # Associa la nota orchestra domenicale agli eventi "Ballo ... con orchestra" della stessa domenica
        for day_iso, (orc_st, orc_en, orc_name) in sunday_orchestra_notes.items():
            matched_ballo = [
                ev for ev in sheet_events
                if ev["startDate"] == day_iso and "ballo" in ev["title"].lower() and "orchestra" in ev["title"].lower()
            ]
            if matched_ballo:
                for ev in matched_ballo:
                    if not ev.get("organizer"):
                        ev["organizer"] = calendar_tools.normalize_calendar_text(orc_name, is_title=True)
                    else:
                        ev["description"] = (ev.get("description") + f"\nOrchestra: {orc_name}").strip()
                    if orc_st and not ev.get("startTime"):
                        ev["startTime"] = orc_st
                    if orc_en and (not ev.get("endTime") or ev["endTime"] < orc_en):
                        ev["endTime"] = orc_en
            else:
                # Se quella domenica non ha righe "ballo", importa comunque l'evento orchestra al suo orario reale 15:00-19:00
                ev_orc = calendar_tools.normalize_event({
                    "title": f"Ballo con orchestra — {orc_name}",
                    "startDate": day_iso,
                    "endDate": day_iso,
                    "startTime": orc_st,
                    "endTime": orc_en,
                    "space": _match_space_to_catalog("Centro Sociale Palestra", spaces),
                    "category": "evento",
                    "nature": "comunale",
                    "visibility": "pubblico",
                    "tags": ["Musica"],
                    "organizer": orc_name,
                    "status": "confermato",
                }, spaces)
                sheet_events.append(ev_orc)

        events.extend(sheet_events)

    return (events, warnings)


def parse_xlsx_detailed(xlsx_bytes: bytes, spaces: list[dict[str, Any]]) -> dict[str, Any]:
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes), data_only=True)
    sheet_names = list(wb.sheetnames)
    if not sheet_names:
        return {"events": [], "detectedFormat": "Excel vuoto", "needsAi": False, "aiReason": "", "warnings": []}

    # 1) Prova layout griglia settimanale multi-foglio (es. Centro Sociale)
    grid_events, grid_warnings = _parse_weekly_grid_workbook(wb, spaces)
    if grid_events:
        return {
            "events": grid_events,
            "detectedFormat": f"Excel griglia settimanale ({len(sheet_names)} fogli)",
            "needsAi": False,
            "aiReason": "",
            "warnings": grid_warnings[:25],
        }

    # 2) Prova layout tabellare a righe su tutti i fogli (incluso round-trip Assistente PA)
    tab_events: list[dict[str, Any]] = []
    non_empty_cells = 0
    for name in sheet_names:
        if _strip_accents_low(name) == "riepilogo":
            continue
        ws = wb[name]
        rows = [
            [ws.cell(row=r, column=c).value for c in range(1, min(ws.max_column or 0, 50) + 1)]
            for r in range(1, min(ws.max_row or 0, 2000) + 1)
        ]
        for row in rows:
            non_empty_cells += sum(1 for c in row if str(c or "").strip())
        tab_events.extend(_parse_generic_rows_table(rows, spaces))

    if tab_events:
        return {
            "events": tab_events,
            "detectedFormat": f"Excel tabellare ({len(sheet_names)} {'foglio' if len(sheet_names) == 1 else 'fogli'})",
            "needsAi": False,
            "aiReason": "",
            "warnings": [],
        }

    needs_ai = non_empty_cells >= 4
    return {
        "events": [],
        "detectedFormat": "Excel formato non standard",
        "needsAi": needs_ai,
        "aiReason": "Il file Excel non corrisponde né a una tabella standard né a una griglia settimanale: avvio estrazione automatica con AI." if needs_ai else "",
        "warnings": [],
    }


# ---------------------------------------------------------------------------
# 4. Parser iCalendar / vCalendar (.ics, .ical, .vcs)
# ---------------------------------------------------------------------------

def _ics_unescape(val: str) -> str:
    return (
        val.replace("\\n", "\n")
        .replace("\\N", "\n")
        .replace("\\,", ",")
        .replace("\\;", ";")
        .replace("\\\\", "\\")
        .strip()
    )


def _parse_ics_datetime(raw_val: str, params: dict[str, str]) -> tuple[dt.date, str, bool] | None:
    """Restituisce (date, HH:MM o '', is_all_day)."""
    v = raw_val.strip()
    if not v:
        return None
    if params.get("VALUE", "").upper() == "DATE" or re.fullmatch(r"\d{8}", v):
        m = re.match(r"^(\d{4})(\d{2})(\d{2})", v)
        if not m:
            return None
        try:
            return (dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3))), "", True)
        except ValueError:
            return None

    m = re.match(r"^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})?(Z)?$", v)
    if not m:
        return None
    try:
        y, mo, d, hh, mi = int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4)), int(m.group(5))
        sec = int(m.group(6) or 0)
        is_utc = bool(m.group(7))
        dt_obj = dt.datetime(y, mo, d, hh, mi, sec)
        if is_utc:
            if ZoneInfo is not None:
                try:
                    dt_obj = dt_obj.replace(tzinfo=dt.timezone.utc).astimezone(ZoneInfo("Europe/Rome")).replace(tzinfo=None)
                except Exception:
                    dt_obj = dt_obj.replace(tzinfo=dt.timezone.utc).astimezone().replace(tzinfo=None)
            else:
                dt_obj = dt_obj.replace(tzinfo=dt.timezone.utc).astimezone().replace(tzinfo=None)
        return (dt_obj.date(), f"{dt_obj.hour:02d}:{dt_obj.minute:02d}", False)
    except ValueError:
        return None


def _expand_ics_rrule(
    start_d: dt.date,
    rrule_str: str,
    exdates: set[dt.date],
    *,
    max_occurrences: int = 104,
) -> list[dt.date]:
    if not rrule_str:
        return [start_d]
    parts: dict[str, str] = {}
    for item in rrule_str.split(";"):
        if "=" in item:
            k, v = item.split("=", 1)
            parts[k.strip().upper()] = v.strip().upper()
    freq = parts.get("FREQ", "")
    if freq not in ("DAILY", "WEEKLY", "MONTHLY", "YEARLY"):
        return [start_d]

    interval = max(1, int(parts.get("INTERVAL", "1") or "1"))
    count = int(parts["COUNT"]) if parts.get("COUNT", "").isdigit() else max_occurrences
    count = max(1, min(count, max_occurrences))

    until_d: dt.date | None = None
    if "UNTIL" in parts:
        parsed_u = _parse_ics_datetime(parts["UNTIL"], {})
        if parsed_u:
            until_d = parsed_u[0]
    if until_d is None:
        until_d = start_d + dt.timedelta(days=730)

    byday_nums: list[int] = []
    if "BYDAY" in parts:
        for tok in parts["BYDAY"].split(","):
            code = tok[-2:]
            if code in ICS_DAY_MAP:
                byday_nums.append(ICS_DAY_MAP[code])

    dates: list[dt.date] = []
    generated = 0
    cur = start_d
    guard = 0
    while generated < count and cur <= until_d and guard < 1500:
        guard += 1
        if freq == "WEEKLY" and byday_nums:
            week_mon = cur - dt.timedelta(days=cur.weekday())
            for wd in sorted(set(byday_nums)):
                cand = week_mon + dt.timedelta(days=wd)
                if cand < start_d or cand > until_d:
                    continue
                generated += 1
                if cand not in exdates and cand not in dates:
                    dates.append(cand)
                if generated >= count:
                    break
            cur = week_mon + dt.timedelta(days=7 * interval)
        else:
            generated += 1
            if cur not in exdates:
                dates.append(cur)
            if freq == "DAILY":
                cur += dt.timedelta(days=interval)
            elif freq == "WEEKLY":
                cur += dt.timedelta(days=7 * interval)
            elif freq == "MONTHLY":
                mo_total = (cur.year * 12 + (cur.month - 1)) + interval
                ny, nm = mo_total // 12, (mo_total % 12) + 1
                nd = min(start_d.day, pycal.monthrange(ny, nm)[1])
                cur = dt.date(ny, nm, nd)
            elif freq == "YEARLY":
                ny = cur.year + interval
                nd = min(start_d.day, pycal.monthrange(ny, cur.month)[1])
                cur = dt.date(ny, cur.month, nd)

    return dates or [start_d]


def parse_ics_detailed(file_bytes: bytes, spaces: list[dict[str, Any]]) -> dict[str, Any]:
    import calendar_tools

    text = file_bytes.decode("utf-8-sig", errors="replace")
    # RFC 5545 line unfolding
    unfolded = re.sub(r"\r?\n[ \t]", "", text)
    raw_lines = unfolded.splitlines()

    events: list[dict[str, Any]] = []
    in_event = False
    props: dict[str, list[tuple[dict[str, str], str]]] = {}

    def flush_vevent() -> None:
        if not props:
            return
        dtstart_list = props.get("DTSTART") or []
        summary_list = props.get("SUMMARY") or []
        if not dtstart_list or not summary_list:
            return
        st_parsed = _parse_ics_datetime(dtstart_list[0][1], dtstart_list[0][0])
        if not st_parsed:
            return
        start_d, start_t, is_all_day = st_parsed

        end_d = start_d
        end_t = ""
        dtend_list = props.get("DTEND") or []
        if dtend_list:
            en_parsed = _parse_ics_datetime(dtend_list[0][1], dtend_list[0][0])
            if en_parsed:
                en_date, en_time, en_all_day = en_parsed
                if is_all_day or en_all_day:
                    # RFC 5545: DTEND su eventi all-day è esclusivo
                    end_d = en_date - dt.timedelta(days=1) if en_date > start_d else start_d
                else:
                    end_d = en_date if en_date >= start_d else start_d
                    end_t = en_time

        title = _ics_unescape(summary_list[0][1])
        desc = _ics_unescape((props.get("DESCRIPTION") or [({}, "")])[0][1])
        loc_raw = _ics_unescape((props.get("LOCATION") or [({}, "")])[0][1])
        space_name = _match_space_to_catalog(loc_raw, spaces) if loc_raw else ""

        org_entry = (props.get("ORGANIZER") or [({}, "")])[0]
        organizer = _ics_unescape(org_entry[0].get("CN", "")) or re.sub(r"^mailto:", "", org_entry[1], flags=re.I).strip()
        if not organizer:
            organizer = _extract_organizer_from_text(f"{title}\n{desc}")

        status_raw = ((props.get("STATUS") or [({}, "")])[0][1]).upper()
        if status_raw == "CANCELLED":
            status = "annullato"
        elif status_raw == "TENTATIVE":
            status = "da_confermare"
        else:
            status = "confermato"

        raw_tags: list[str] = []
        for _p, cval in props.get("CATEGORIES") or []:
            for tok in _ics_unescape(cval).split(","):
                if tok.strip():
                    raw_tags.append(tok.strip())

        category, nature, visibility, tags = _infer_classification_and_tags(
            title, desc, space_name, raw_tags=raw_tags
        )

        exdates: set[dt.date] = set()
        for ex_p, ex_v in props.get("EXDATE") or []:
            for tok in ex_v.split(","):
                parsed_ex = _parse_ics_datetime(tok, ex_p)
                if parsed_ex:
                    exdates.add(parsed_ex[0])

        rrule_val = ((props.get("RRULE") or [({}, "")])[0][1]).strip()
        occ_dates = _expand_ics_rrule(start_d, rrule_val, exdates)
        span_days = (end_d - start_d).days

        for occ_start in occ_dates:
            occ_end = occ_start + dt.timedelta(days=span_days)
            ev = calendar_tools.normalize_event({
                "title": title,
                "description": desc,
                "startDate": occ_start.isoformat(),
                "endDate": occ_end.isoformat(),
                "startTime": start_t,
                "endTime": end_t,
                "space": space_name,
                "category": category,
                "nature": nature,
                "visibility": visibility,
                "tags": tags,
                "status": status,
                "organizer": organizer,
                "ancRequested": "anc" in f"{title} {desc}".lower() and bool(re.search(r"\banc\b", f"{title} {desc}", re.I)),
            }, spaces)
            events.append(ev)

    for raw_ln in raw_lines:
        ln = raw_ln.strip()
        up = ln.upper()
        if up == "BEGIN:VEVENT":
            in_event = True
            props = {}
            continue
        if up == "END:VEVENT":
            if in_event:
                flush_vevent()
            in_event = False
            props = {}
            continue
        if not in_event or ":" not in ln:
            continue
        left, val = ln.split(":", 1)
        left_parts = left.split(";")
        prop_name = left_parts[0].strip().upper()
        params: dict[str, str] = {}
        for p_item in left_parts[1:]:
            if "=" in p_item:
                pk, pv = p_item.split("=", 1)
                params[pk.strip().upper()] = pv.strip().strip('"')
        props.setdefault(prop_name, []).append((params, val))

    fmt_lbl = "iCalendar (.ics) — singolo evento" if len(events) == 1 else f"iCalendar (.ics) — {len(events)} eventi"
    return {
        "events": events,
        "detectedFormat": fmt_lbl,
        "needsAi": False,
        "aiReason": "",
        "warnings": [],
    }


# ---------------------------------------------------------------------------
# 5. Parser CSV / TSV
# ---------------------------------------------------------------------------

def parse_csv_detailed(file_bytes: bytes, spaces: list[dict[str, Any]]) -> dict[str, Any]:
    text = ""
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = file_bytes.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if not text.strip():
        return {"events": [], "detectedFormat": "CSV vuoto", "needsAi": False, "aiReason": "", "warnings": []}

    sample = text[:4096]
    delimiter = ";"
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=";,\t|")
        delimiter = dialect.delimiter
    except Exception:
        if sample.count(";") >= sample.count(",") and sample.count(";") >= sample.count("\t"):
            delimiter = ";"
        elif sample.count("\t") > sample.count(","):
            delimiter = "\t"
        else:
            delimiter = ","

    rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    events = _parse_generic_rows_table(rows, spaces)
    non_empty_data_rows = sum(1 for r in rows[1:] if any(str(c or "").strip() for c in r))
    if events:
        missing_mandatory = non_empty_data_rows > len(events) and len(text.strip()) >= 30
        return {
            "events": events,
            "detectedFormat": f"CSV tabellare ({len(events)} {'evento' if len(events) == 1 else 'eventi'})",
            "needsAi": missing_mandatory,
            "aiReason": (
                "Alcune righe CSV risultano prive di campi obbligatori (titolo o data): avvio completamento AI."
                if missing_mandatory
                else ""
            ),
            "warnings": [],
        }

    needs_ai = len(text.strip()) >= 30
    return {
        "events": [],
        "detectedFormat": "CSV con colonne non standard",
        "needsAi": needs_ai,
        "aiReason": "Intestazioni CSV non riconosciute automaticamente: avvio estrazione automatica con AI." if needs_ai else "",
        "warnings": [],
    }


# ---------------------------------------------------------------------------
# 6. Parser JSON
# ---------------------------------------------------------------------------

def _normalize_generic_dict_event(item: dict[str, Any], spaces: list[dict[str, Any]]) -> dict[str, Any] | None:
    import calendar_tools

    if not isinstance(item, dict):
        return None
    # Supporta chiavi sia native Assistente PA sia generiche/Google Calendar/Italiane
    low_map = {_strip_accents_low(k): v for k, v in item.items()}

    def pick(*keys: str) -> Any:
        for k in keys:
            if k in item and item[k] not in (None, ""):
                return item[k]
            lk = _strip_accents_low(k)
            if lk in low_map and low_map[lk] not in (None, ""):
                return low_map[lk]
        return ""

    title = str(pick("title", "titolo", "summary", "evento", "oggetto", "name", "nome") or "").strip()
    if not title:
        return None

    raw_start = pick("startDate", "dataInizio", "data_inizio", "data", "date", "dtstart", "start")
    raw_end = pick("endDate", "dataFine", "data_fine", "dtend", "end")
    start_time = _norm_time(str(pick("startTime", "oraInizio", "ora_inizio", "ora", "start_time") or ""))
    end_time = _norm_time(str(pick("endTime", "oraFine", "ora_fine", "end_time") or ""))

    if isinstance(raw_start, dict):
        s_val = raw_start.get("dateTime") or raw_start.get("date") or ""
        if "T" in str(s_val) and not start_time:
            m_t = re.search(r"T(\d{2}:\d{2})", str(s_val))
            if m_t:
                start_time = m_t.group(1)
        raw_start = s_val
    elif isinstance(raw_start, str) and "T" in raw_start and not start_time:
        m_t = re.search(r"T(\d{2}:\d{2})", raw_start)
        if m_t:
            start_time = m_t.group(1)

    if isinstance(raw_end, dict):
        e_val = raw_end.get("dateTime") or raw_end.get("date") or ""
        if "T" in str(e_val) and not end_time:
            m_t = re.search(r"T(\d{2}:\d{2})", str(e_val))
            if m_t:
                end_time = m_t.group(1)
        raw_end = e_val
    elif isinstance(raw_end, str) and "T" in raw_end and not end_time:
        m_t = re.search(r"T(\d{2}:\d{2})", raw_end)
        if m_t:
            end_time = m_t.group(1)

    start_d = _parse_flexible_date(raw_start)
    if not start_d:
        return None
    end_d = _parse_flexible_date(raw_end) or start_d
    if end_d < start_d:
        end_d = start_d

    orario_str = str(pick("orario", "time", "fascia") or "").strip()
    if orario_str and (not start_time or not end_time):
        t_st, t_en, _ = _extract_times_from_sources([orario_str])
        start_time = start_time or t_st
        end_time = end_time or t_en

    desc = str(pick("description", "descrizione", "dettagli") or "").strip()
    raw_space = str(pick("space", "spazio", "luogo", "sala", "location") or "").strip()
    space_name = _match_space_to_catalog(raw_space, spaces) if raw_space else ""
    backup_raw = str(pick("backupSpace", "pianoB", "pioggia") or "").strip()
    backup_space = _match_space_to_catalog(backup_raw, spaces) if backup_raw else ""

    raw_tags = pick("tags", "tag", "categories")
    if isinstance(raw_tags, str):
        tags_list = [t.strip(" #") for t in re.split(r"[,;]", raw_tags) if t.strip(" #")]
    elif isinstance(raw_tags, list):
        tags_list = [str(t).strip(" #") for t in raw_tags if str(t).strip(" #")]
    else:
        tags_list = []

    category, nature, visibility, tags = _infer_classification_and_tags(
        title,
        desc,
        space_name,
        raw_cat=str(pick("category", "categoria", "tipologia") or ""),
        raw_tags=tags_list,
    )
    if str(pick("nature", "natura", "inquadramento") or "").strip().lower() in calendar_tools.VALID_NATURES:
        nature = str(pick("nature", "natura", "inquadramento")).strip().lower()
    if str(pick("visibility", "visibilita") or "").strip().lower() in calendar_tools.VALID_VISIBILITIES:
        visibility = str(pick("visibility", "visibilita")).strip().lower()

    raw_status = _strip_accents_low(str(pick("status", "stato") or ""))
    if raw_status in ("annullato", "cancelled", "canceled"):
        status = "annullato"
    elif raw_status in ("da_confermare", "da confermare", "tentative", "bozza"):
        status = "da_confermare"
    else:
        status = "confermato"

    organizer = str(pick("organizer", "organizzatore", "ufficio", "ente") or "").strip()
    if isinstance(pick("organizer"), dict):
        organizer = str(pick("organizer").get("displayName") or pick("organizer").get("email") or "").strip()
    if not organizer:
        organizer = _extract_organizer_from_text(f"{title}\n{desc}")

    payload: dict[str, Any] = {
        "title": title,
        "description": desc,
        "startDate": start_d.isoformat(),
        "endDate": end_d.isoformat(),
        "startTime": start_time,
        "endTime": end_time,
        "openingTime": str(pick("openingTime", "apertura") or "").strip(),
        "extended": bool(pick("extended", "prolungato") or False),
        "schedule": pick("schedule") if isinstance(pick("schedule"), dict) else None,
        "space": space_name,
        "backupSpace": backup_space,
        "category": category,
        "nature": nature,
        "visibility": visibility,
        "tags": tags,
        "status": status,
        "organizer": organizer,
        "ancRequested": bool(pick("ancRequested", "anc") or False),
        "ancNotes": str(pick("ancNotes", "noteAnc") or "").strip(),
        "serviceNote": str(pick("serviceNote") or "").strip(),
        "internalNotes": str(pick("internalNotes", "note", "noteInterne") or "").strip(),
    }
    return calendar_tools.normalize_event(payload, spaces)


def parse_json_detailed(file_bytes: bytes, spaces: list[dict[str, Any]]) -> dict[str, Any]:
    text = file_bytes.decode("utf-8-sig", errors="replace").strip()
    if not text:
        return {"events": [], "detectedFormat": "JSON vuoto", "needsAi": False, "aiReason": "", "warnings": []}
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        return {
            "events": [],
            "detectedFormat": "JSON non valido",
            "needsAi": len(text) >= 30,
            "aiReason": f"JSON malformato ({exc}): avvio estrazione automatica con AI.",
            "warnings": [f"JSON non valido: {exc}"],
        }

    candidates: list[dict[str, Any]] = []
    if isinstance(data, list):
        candidates = [x for x in data if isinstance(x, dict)]
    elif isinstance(data, dict):
        for key in ("events", "eventi", "items", "entries", "data", "calendario"):
            if isinstance(data.get(key), list):
                candidates = [x for x in data[key] if isinstance(x, dict)]
                break
        if not candidates:
            candidates = [data]

    events = [ev for ev in (_normalize_generic_dict_event(c, spaces) for c in candidates) if ev is not None]
    if events:
        missing_mandatory = len(events) < len(candidates) and len(text) >= 30
        fmt_lbl = "JSON — singolo evento" if len(events) == 1 else f"JSON — {len(events)} eventi"
        return {
            "events": events,
            "detectedFormat": fmt_lbl,
            "needsAi": missing_mandatory,
            "aiReason": (
                "Alcuni oggetti JSON sono privi di campi obbligatori (titolo o data): avvio completamento AI."
                if missing_mandatory
                else ""
            ),
            "warnings": [],
        }

    return {
        "events": [],
        "detectedFormat": "JSON con schema non standard",
        "needsAi": len(text) >= 30,
        "aiReason": "Schema JSON non riconosciuto automaticamente: avvio estrazione automatica con AI.",
        "warnings": [],
    }


# ---------------------------------------------------------------------------
# 7. Parser XML (xCal RFC 6321 e XML calendario generici)
# ---------------------------------------------------------------------------

def _local_tag(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower() if "}" in tag else tag.lower()


def parse_xml_detailed(file_bytes: bytes, spaces: list[dict[str, Any]]) -> dict[str, Any]:
    text = file_bytes.decode("utf-8-sig", errors="replace").strip()
    if not text:
        return {"events": [], "detectedFormat": "XML vuoto", "needsAi": False, "aiReason": "", "warnings": []}
    try:
        root_el = ET.fromstring(text)
    except ET.ParseError as exc:
        return {
            "events": [],
            "detectedFormat": "XML non valido",
            "needsAi": len(text) >= 30,
            "aiReason": f"XML malformato ({exc}): avvio estrazione automatica con AI.",
            "warnings": [f"XML malformato: {exc}"],
        }

    event_tags = {"vevent", "event", "evento", "appuntamento", "manifestazione", "item", "entry", "record", "row"}
    nodes: list[ET.Element] = []
    if _local_tag(root_el.tag) in event_tags:
        nodes.append(root_el)
    else:
        for el in root_el.iter():
            if _local_tag(el.tag) in event_tags:
                nodes.append(el)

    events: list[dict[str, Any]] = []
    for node in nodes:
        obj: dict[str, Any] = {}
        # Attributi sul nodo evento
        for ak, av in node.attrib.items():
            obj[_local_tag(ak)] = av
        # Figli (gestisce anche xCal <properties><summary><text>...</text></summary>...)
        for child in node.iter():
            if child is node:
                continue
            ctag = _local_tag(child.tag)
            if ctag in ("properties", "parameters", "components", "text", "date", "date-time"):
                continue
            val = ""
            # xCal nested <text> / <date> / <date-time>
            sub_txt = None
            for sub in list(child):
                if _local_tag(sub.tag) in ("text", "date", "date-time", "cal-address"):
                    sub_txt = (sub.text or "").strip()
                    break
            if sub_txt:
                val = sub_txt
            elif child.text and child.text.strip():
                val = child.text.strip()
            if val and ctag not in obj:
                obj[ctag] = val

        # Gestione valori date xCal / ISO compatti (es. 20270315T180000)
        for k in ("dtstart", "dtend"):
            if k in obj and re.match(r"^\d{8}(?:T\d{6}Z?)?$", str(obj[k])):
                parsed_dt = _parse_ics_datetime(str(obj[k]), {})
                if parsed_dt:
                    d_iso = parsed_dt[0].isoformat()
                    if k == "dtstart":
                        obj["startDate"] = d_iso
                        if parsed_dt[1]:
                            obj["startTime"] = parsed_dt[1]
                    else:
                        obj["endDate"] = d_iso
                        if parsed_dt[1]:
                            obj["endTime"] = parsed_dt[1]

        ev = _normalize_generic_dict_event(obj, spaces)
        if ev is not None:
            events.append(ev)

    if events:
        missing_mandatory = len(events) < len(nodes) and len(text) >= 30
        fmt_lbl = "XML calendario — singolo evento" if len(events) == 1 else f"XML calendario — {len(events)} eventi"
        return {
            "events": events,
            "detectedFormat": fmt_lbl,
            "needsAi": missing_mandatory,
            "aiReason": (
                "Alcuni nodi XML sono privi di campi obbligatori (titolo o data): avvio completamento AI."
                if missing_mandatory
                else ""
            ),
            "warnings": [],
        }

    return {
        "events": [],
        "detectedFormat": "XML con schema non standard",
        "needsAi": len(text) >= 30,
        "aiReason": "Schema XML non riconosciuto automaticamente: avvio estrazione automatica con AI.",
        "warnings": [],
    }


# ---------------------------------------------------------------------------
# 8. Pipeline OCR interno (PDF) + Estrazione AI con schema calendario rigoroso
# ---------------------------------------------------------------------------

def _extract_text_for_ai(
    source_kind: str,
    file_bytes: bytes,
) -> tuple[str, bool, list[str]]:
    """Prepara il testo pulito da inviare all'AI.

    REGOLA PDF: esegue prima l'OCR interno (`pii_ocr.ocr_pdf`) sulle pagine scansionate/senza testo,
    e restituisce solo il testo estratto (mai il PDF binario grezzo).
    """
    warnings: list[str] = []
    ocr_used = False

    if source_kind == "pdf":
        cfg = config_store.load_config()
        ocr_preset = str(cfg.get("ocr_preset") or "balanced")
        with fitz.open(stream=file_bytes, filetype="pdf") as doc:
            if doc.needs_pass:
                raise ValueError("Il file PDF è protetto da password.")
            todo_ocr = pii_ocr.pages_to_ocr(doc, "auto")
            ocr_pages_map: dict[int, str] = {}

            if todo_ocr:
                ocr_res = pii_ocr.ocr_pdf(file_bytes, mode="auto", preset=ocr_preset)
                if not ocr_res.get("available"):
                    raise ValueError(
                        "Questo PDF contiene pagine scansionate: prima di inviarlo all'AI è necessario "
                        "l'OCR interno locale, ma i modelli OCR non sono ancora installati. "
                        "Scaricali nelle Impostazioni (sezione Privacy / OCR locale) e riprova."
                    )
                ocr_used = True
                for p_idx, p_data in (ocr_res.get("pages") or {}).items():
                    ocr_pages_map[int(p_idx)] = str(p_data.get("text") or "").strip()
                warnings.append(f"Eseguito OCR interno locale su {len(todo_ocr)} {'pagina' if len(todo_ocr) == 1 else 'pagine'} prima dell'invio all'AI.")

            parts: list[str] = []
            for p_idx, page in enumerate(doc):
                if p_idx in ocr_pages_map:
                    txt = ocr_pages_map[p_idx]
                else:
                    txt = (page.get_text("text") or "").strip()
                if txt:
                    parts.append(f"--- PAGINA {p_idx + 1} ---\n{txt}")
            return ("\n\n".join(parts), ocr_used, warnings)

    if source_kind == "docx":
        return (_extract_docx_plain_text(file_bytes), False, warnings)

    if source_kind == "xlsx":
        wb = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=True)
        parts = []
        for name in wb.sheetnames:
            ws = wb[name]
            lines_s: list[str] = []
            for r in range(1, min(ws.max_row or 0, 400) + 1):
                vals = [str(ws.cell(row=r, column=c).value or "").strip() for c in range(1, min(ws.max_column or 0, 50) + 1)]
                if any(vals):
                    lines_s.append(" | ".join(v for v in vals if v))
            if lines_s:
                parts.append(f"=== FOGLIO: {name} ===\n" + "\n".join(lines_s))
        return ("\n\n".join(parts), False, warnings)

    # CSV, JSON, XML, ICS
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return (file_bytes.decode(enc), False, warnings)
        except UnicodeDecodeError:
            continue
    return (file_bytes.decode("utf-8", errors="ignore"), False, warnings)


def _chunk_text_for_ai(text: str, max_chars: int = 16000) -> list[str]:
    clean = text.strip()
    if len(clean) <= max_chars:
        return [clean] if clean else []
    chunks: list[str] = []
    cur: list[str] = []
    cur_len = 0
    for block in re.split(r"\n{2,}", clean):
        b_len = len(block) + 2
        if cur and cur_len + b_len > max_chars:
            chunks.append("\n\n".join(cur))
            cur = [block]
            cur_len = b_len
        else:
            cur.append(block)
            cur_len += b_len
    if cur:
        chunks.append("\n\n".join(cur))
    return chunks


def _parse_json_from_ai_response(raw_text: str) -> list[dict[str, Any]]:
    s = str(raw_text or "").strip()
    # Estrai eventuale blocco ```json ... ```
    m_fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", s, re.I)
    if m_fence:
        s = m_fence.group(1).strip()
    # Trova primo { o [
    start_obj = s.find("{")
    start_arr = s.find("[")
    starts = [i for i in (start_obj, start_arr) if i >= 0]
    if not starts:
        raise ValueError("La risposta AI non contiene un elenco JSON valido di eventi.")
    s = s[min(starts):]
    # Taglia eventuale testo dopo la chiusura JSON
    end_idx = max(s.rfind("}"), s.rfind("]"))
    if end_idx > 0:
        s = s[:end_idx + 1]

    data = json.loads(s)
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    if isinstance(data, dict):
        for k in ("events", "eventi", "items"):
            if isinstance(data.get(k), list):
                return [x for x in data[k] if isinstance(x, dict)]
        if data.get("title") and data.get("startDate"):
            return [data]
    return []


def _extract_events_with_ai(
    filename: str,
    source_kind: str,
    file_bytes: bytes,
    spaces: list[dict[str, Any]],
) -> dict[str, Any]:
    """Estrae esclusivamente i campi calendario usando OCR interno (su PDF) + adapter AI centrale."""
    import calendar_tools
    try:
        from core.ai_adapter import extract_calendar_events
    except ImportError:  # pragma: no cover
        from engine.core.ai_adapter import extract_calendar_events

    if not config_store.get_effective_api_keys():
        raise ValueError(
            "Questo file richiede l'estrazione assistita con AI, ma non è configurata alcuna chiave API. "
            "Inserisci una chiave API nelle Impostazioni dell'app e riprova."
        )

    net = trasparenza_assistant.check_internet_connection()
    if not net.get("online", True):
        raise ValueError(
            "Questo file richiede l'estrazione con AI, ma il PC risulta offline. "
            "Connettiti a internet oppure carica un formato calendario standard (.ics, .xlsx, .csv, .json, .xml)."
        )

    raw_text, ocr_used, warnings = _extract_text_for_ai(source_kind, file_bytes)
    if not raw_text.strip():
        raise ValueError("Nessun testo leggibile trovato nel documento caricato.")

    today_str = dt.date.today().isoformat()
    chunks = _chunk_text_for_ai(raw_text, max_chars=16000)
    if len(chunks) > 12:
        warnings.append(f"Documento molto esteso: analizzati i primi 12 blocchi di testo su {len(chunks)}.")
        chunks = chunks[:12]

    all_events: list[dict[str, Any]] = []
    model_used = ""
    provider_used = ""

    trasparenza_assistant._start_ai_activity(
        role="calendario",
        action="Importazione eventi calendario",
        phase="Estrazione strutturata eventi dal documento…",
    )
    try:
        for idx, chunk in enumerate(chunks, 1):
            chunk_label = f"{filename} (blocco {idx}/{len(chunks)})" if len(chunks) > 1 else filename
            ai_out = extract_calendar_events(
                chunk,
                spaces,
                filename=chunk_label,
                source_kind=source_kind,
                today_iso=today_str,
                use_cache=True,
                silent_fallback=False,
            )
            model_used = str(ai_out.get("modelUsed") or model_used)
            provider_used = str(ai_out.get("providerUsed") or provider_used)
            for item in ai_out.get("events") or []:
                if not isinstance(item, dict):
                    continue
                try:
                    clean_item = dict(item)
                    if clean_item.get("space"):
                        clean_item["space"] = _match_space_to_catalog(str(clean_item["space"]), spaces)
                    if clean_item.get("backupSpace"):
                        clean_item["backupSpace"] = _match_space_to_catalog(str(clean_item["backupSpace"]), spaces)
                    ev = calendar_tools.normalize_event(clean_item, spaces)
                    all_events.append(ev)
                except Exception:
                    continue
    finally:
        trasparenza_assistant._finish_ai_activity()

    merged = _merge_multiday_duplicates(all_events)
    return {
        "events": merged,
        "engineUsed": "ai",
        "modelUsed": model_used,
        "providerUsed": provider_used,
        "ocrUsed": ocr_used,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# Entrypoint unificato con valutazione automatica Locale <-> AI
# ---------------------------------------------------------------------------

def _merge_det_and_ai_events(det_events: list[dict[str, Any]], ai_events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    import calendar_tools

    if not det_events:
        return ai_events
    if not ai_events:
        return det_events
    merged = list(det_events)
    for aev in ai_events:
        if not any(calendar_tools._are_duplicate_events(aev, dev) for dev in merged):
            merged.append(aev)
    return merged


def parse_calendar_file(
    filename: str,
    file_bytes: bytes,
    spaces: list[dict[str, Any]],
    *,
    mode: str = "auto",
) -> dict[str, Any]:
    """Analizza qualsiasi file calendario/documento decidendo automaticamente tra motore locale e AI."""
    try:
        from core.p7m import unwrap_document_bytes
    except ImportError:  # pragma: no cover
        from engine.core.p7m import unwrap_document_bytes

    unwrapped = unwrap_document_bytes(file_bytes, filename, require_pdf=False)
    filename = unwrapped.filename
    file_bytes = unwrapped.payload
    extracted_from_p7m = bool(unwrapped.extracted_from_p7m)
    original_filename = unwrapped.original_filename

    clean_mode = str(mode or "auto").strip().lower()
    if clean_mode not in ("auto", "local", "ai"):
        clean_mode = "auto"

    source_kind = _detect_source_kind(filename, file_bytes)

    if clean_mode == "ai":
        ai_res = _extract_events_with_ai(filename, source_kind, file_bytes, spaces)
        return {
            "sourceKind": source_kind,
            "detectedFormat": f"{source_kind.upper()} (estrazione AI richiesta)",
            "engineUsed": "ai",
            "aiReason": "Estrazione AI richiesta dall'utente.",
            "modelUsed": ai_res["modelUsed"],
            "providerUsed": ai_res["providerUsed"],
            "ocrUsed": ai_res["ocrUsed"],
            "extractedFromP7m": extracted_from_p7m,
            "originalFilename": original_filename,
            "warnings": ai_res["warnings"],
            "events": ai_res["events"],
        }

    # Stadio 1: parser deterministico locale
    det: dict[str, Any]
    try:
        if source_kind == "pdf":
            det = parse_pdf_detailed(file_bytes, spaces)
        elif source_kind == "docx":
            det = parse_docx_detailed(file_bytes, spaces)
        elif source_kind == "xlsx":
            det = parse_xlsx_detailed(file_bytes, spaces)
        elif source_kind == "ics":
            det = parse_ics_detailed(file_bytes, spaces)
        elif source_kind == "csv":
            det = parse_csv_detailed(file_bytes, spaces)
        elif source_kind == "json":
            det = parse_json_detailed(file_bytes, spaces)
        elif source_kind == "xml":
            det = parse_xml_detailed(file_bytes, spaces)
        else:  # pragma: no cover
            raise ValueError(f"Formato non supportato: {source_kind}")
    except Exception as exc:
        if "protetto da password" in str(exc).lower():
            raise
        det = {
            "events": [],
            "detectedFormat": f"{source_kind.upper()} non strutturato",
            "needsAi": True,
            "aiReason": f"Parsing deterministico non riuscito ({exc}): avvio estrazione automatica con AI.",
            "warnings": [f"Parsing deterministico interrotto: {exc}"],
        }

    events = list(det.get("events") or [])
    warnings = list(det.get("warnings") or [])
    needs_ai = bool(det.get("needsAi"))
    ai_reason = str(det.get("aiReason") or "")
    detected_fmt = str(det.get("detectedFormat") or source_kind.upper())

    if not needs_ai and events and ("generica" in detected_fmt.lower() or "tabellare" in detected_fmt.lower()):
        weak = sum(1 for e in events if not str(e.get("space") or "").strip() and not str(e.get("startTime") or "").strip())
        if weak * 2 >= len(events):
            needs_ai = True
            ai_reason = "Mancano campi operativi obbligatori (spazio o orario) nel formato tabellare: avvio estrazione AI."

    # Stadio 2: passaggio automatico all'AI solo se necessario e mode == "auto"
    if clean_mode == "auto" and needs_ai:
        has_key = bool(config_store.get_effective_api_keys())
        if not has_key:
            warnings.append(
                f"{ai_reason} Nessuna chiave API configurata: inserisci una chiave nelle Impostazioni per attivare l'estrazione AI automatica."
            )
            return {
                "sourceKind": source_kind,
                "detectedFormat": detected_fmt,
                "engineUsed": "local",
                "aiReason": ai_reason,
                "modelUsed": "",
                "providerUsed": "",
                "ocrUsed": False,
                "extractedFromP7m": extracted_from_p7m,
                "originalFilename": original_filename,
                "warnings": warnings,
                "events": events,
            }

        try:
            ai_res = _extract_events_with_ai(filename, source_kind, file_bytes, spaces)
        except Exception as exc:
            if events:
                warnings.append(f"Completamento AI non disponibile ({exc}): mantenuti i soli eventi estratti localmente.")
                return {
                    "sourceKind": source_kind,
                    "detectedFormat": detected_fmt,
                    "engineUsed": "local",
                    "aiReason": ai_reason,
                    "modelUsed": "",
                    "providerUsed": "",
                    "ocrUsed": False,
                    "extractedFromP7m": extracted_from_p7m,
                    "originalFilename": original_filename,
                    "warnings": warnings,
                    "events": events,
                }
            raise

        merged_events = _merge_det_and_ai_events(events, ai_res["events"])
        return {
            "sourceKind": source_kind,
            "detectedFormat": detected_fmt,
            "engineUsed": "ai",
            "aiReason": ai_reason,
            "modelUsed": ai_res["modelUsed"],
            "providerUsed": ai_res["providerUsed"],
            "ocrUsed": ai_res["ocrUsed"],
            "extractedFromP7m": extracted_from_p7m,
            "originalFilename": original_filename,
            "warnings": warnings + list(ai_res.get("warnings") or []),
            "events": merged_events,
        }

    return {
        "sourceKind": source_kind,
        "detectedFormat": detected_fmt,
        "engineUsed": "local",
        "aiReason": "",
        "modelUsed": "",
        "providerUsed": "",
        "ocrUsed": False,
        "extractedFromP7m": extracted_from_p7m,
        "originalFilename": original_filename,
        "warnings": warnings,
        "events": events,
    }
