"""Contratti dati centralizzati per Assistente PA.

Fornisce strutture dati tipizzate, validate e serializzabili in JSON camelCase per:
- ``CalendarEvent`` e metadati di importazione (``CalendarImportMeta``)
- ``RoomConfig`` con l'anagrafica ufficiale aggiornata e flag per le sale del Centro Sociale
- ``DashboardAlert`` per notifiche e avvisi operativi nelle aree funzionali
- ``AcroFormField`` per campi modulo espliciti/impliciti su PDF
- ``OcrPageResult`` per esiti OCR locali con confidenza media e flag fallback AI

Modulo basato esclusivamente sulla libreria standard Python per garantire importazione
istantanea anche negli smoke test e in ambienti minimi.
"""
from __future__ import annotations

import datetime as dt
import re
import unicodedata
from dataclasses import asdict, dataclass, field
from typing import Any, Literal, Mapping, Sequence

CalendarCategory = Literal[
    "evento",
    "incontro",
    "corso",
    "mostra",
    "assemblea",
    "matrimonio",
    "condominiale",
    "chiusura",
    "festivita",
]
CalendarNature = Literal["comunale", "patrocinata", "terzi", "istituzionale"]
CalendarVisibility = Literal["pubblico", "privato"]
CalendarDomain = Literal["manifestazioni", "spazi", "palestre", "istituzionale"]
CalendarStatus = Literal["confermato", "da_confermare", "annullato"]

DashboardArea = Literal[
    "trasparenza",
    "affidamenti5k",
    "spazi",
    "palestre",
    "manifestazioni",
    "calendario",
    "pdf",
    "sistema",
]
AlertPriority = Literal["critical", "high", "medium", "low", "info"]

AcroFormFieldType = Literal[
    "text",
    "checkbox",
    "radio",
    "signature",
    "date",
    "dropdown",
    "multiline",
    "button",
]

VALID_CATEGORIES: tuple[str, ...] = (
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
VALID_NATURES: tuple[str, ...] = ("comunale", "patrocinata", "terzi", "istituzionale")
VALID_VISIBILITIES: tuple[str, ...] = ("pubblico", "privato")
VALID_DOMAINS: tuple[str, ...] = ("manifestazioni", "spazi", "palestre", "istituzionale")
VALID_STATUSES: tuple[str, ...] = ("confermato", "da_confermare", "annullato")
VALID_DASHBOARD_AREAS: tuple[str, ...] = (
    "trasparenza",
    "affidamenti5k",
    "spazi",
    "palestre",
    "manifestazioni",
    "calendario",
    "pdf",
    "sistema",
)
VALID_ALERT_PRIORITIES: tuple[str, ...] = ("critical", "high", "medium", "low", "info")
VALID_ACROFORM_TYPES: tuple[str, ...] = (
    "text",
    "checkbox",
    "radio",
    "signature",
    "date",
    "dropdown",
    "multiline",
    "button",
)

_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def normalize_room_key(name: str) -> str:
    """Normalizza il nome di uno spazio ignorando accenti, punteggiatura e preposizioni brevi."""
    norm = unicodedata.normalize("NFKD", str(name or ""))
    ascii_only = "".join(ch for ch in norm if not unicodedata.combining(ch)).lower()
    cleaned = re.sub(r"[^a-z0-9]+", " ", ascii_only).strip()
    if not cleaned:
        return ""
    tokens = [
        tok
        for tok in cleaned.split()
        if tok not in ("dei", "delle", "degli", "della", "dello", "del", "di", "la", "il", "lo", "l")
    ]
    return " ".join(tokens) if tokens else cleaned


def is_centro_sociale_room(name_or_id: str) -> bool:
    """Restituisce True se l'identificativo o il nome appartiene al gruppo Centro Sociale."""
    raw = str(name_or_id or "").strip().lower()
    if raw.startswith("centro_sociale_"):
        return True
    return normalize_room_key(raw).startswith("centro sociale")


def _validate_iso_date(value: str, field_name: str) -> str:
    text = str(value or "").strip()
    if not _ISO_DATE_RE.fullmatch(text):
        raise ValueError(f"{field_name} non valida (atteso YYYY-MM-DD): {value!r}")
    dt.date.fromisoformat(text)
    return text


def _normalize_hex_color(value: str, fallback: str = "#e2e8f0") -> str:
    text = str(value or "").strip()
    if _HEX_COLOR_RE.fullmatch(text):
        return text.lower()
    if re.fullmatch(r"[0-9a-fA-F]{6}", text):
        return f"#{text.lower()}"
    return fallback


@dataclass(frozen=True, slots=True)
class RoomConfig:
    """Configurazione tipizzata di una sala o spazio comunale."""

    id: str
    name: str
    color: str = "#e2e8f0"
    text_color: str = "#1e293b"
    domain: CalendarDomain = "spazi"
    check_conflicts: bool = True
    is_centro_sociale: bool = False
    aliases: tuple[str, ...] = ()
    split_report_group: str = ""

    def __post_init__(self) -> None:
        clean_id = str(self.id or "").strip()
        clean_name = re.sub(r"\s+", " ", str(self.name or "")).strip()
        if not clean_id:
            raise ValueError("RoomConfig.id obbligatorio")
        if not clean_name:
            raise ValueError("RoomConfig.name obbligatorio")
        domain = str(self.domain or "spazi").strip().lower()
        if domain not in VALID_DOMAINS:
            raise ValueError(f"Dominio spazio non valido: {self.domain!r}")
        cs_flag = bool(
            self.is_centro_sociale
            or clean_id.startswith("centro_sociale_")
            or normalize_room_key(clean_name).startswith("centro sociale")
        )
        split_group = str(self.split_report_group or "").strip()
        if not split_group:
            if cs_flag:
                split_group = "centro_sociale"
            elif clean_id.startswith("biblioteca_") or normalize_room_key(clean_name).startswith("biblioteca"):
                split_group = "biblioteca"
            elif normalize_room_key(clean_name) == "sala provveditori":
                split_group = "sala_provveditori"

        object.__setattr__(self, "id", clean_id)
        object.__setattr__(self, "name", clean_name)
        object.__setattr__(self, "color", _normalize_hex_color(self.color))
        object.__setattr__(self, "text_color", _normalize_hex_color(self.text_color, "#1e293b"))
        object.__setattr__(self, "domain", domain)
        object.__setattr__(self, "check_conflicts", bool(self.check_conflicts))
        object.__setattr__(self, "is_centro_sociale", cs_flag)
        object.__setattr__(self, "aliases", tuple(str(a).strip() for a in self.aliases if str(a).strip()))
        object.__setattr__(self, "split_report_group", split_group)

    def to_dict(self) -> dict[str, Any]:
        """Serializza la sala nel formato compatibile con `spazi.json` e frontend."""
        data: dict[str, Any] = {
            "id": self.id,
            "name": self.name,
            "color": self.color,
            "textColor": self.text_color,
            "domain": self.domain,
            "checkConflicts": self.check_conflicts,
            "isCentroSociale": self.is_centro_sociale,
        }
        if self.split_report_group:
            data["splitReportGroup"] = self.split_report_group
        if self.aliases:
            data["aliases"] = list(self.aliases)
        return data

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> RoomConfig:
        """Costruisce un ``RoomConfig`` da un dizionario camelCase o snake_case."""
        return cls(
            id=str(raw.get("id") or "").strip(),
            name=str(raw.get("name") or "").strip(),
            color=str(raw.get("color") or "#e2e8f0"),
            text_color=str(raw.get("textColor") or raw.get("text_color") or "#1e293b"),
            domain=str(raw.get("domain") or "spazi"),  # type: ignore[arg-type]
            check_conflicts=bool(raw.get("checkConflicts", raw.get("check_conflicts", True))),
            is_centro_sociale=bool(raw.get("isCentroSociale", raw.get("is_centro_sociale", False))),
            aliases=tuple(raw.get("aliases") or ()),
            split_report_group=str(raw.get("splitReportGroup") or raw.get("split_report_group") or ""),
        )


OFFICIAL_ROOMS: tuple[RoomConfig, ...] = (
    RoomConfig("sala_provveditori", "Sala Provveditori", "#00e600", "#0b2e13", "spazi", True, False, (), "sala_provveditori"),
    RoomConfig("sala_giunta", "Sala Giunta", "#22c55e", "#0b2e13", "spazi", True),
    RoomConfig("sala_consiglio", "Sala Consiglio", "#16a34a", "#ffffff", "spazi", True),
    RoomConfig("sala_appalti", "Sala Appalti", "#86efac", "#0b2e13", "spazi", True),
    RoomConfig("biblioteca_auditorium", "Biblioteca Auditorium", "#e81cff", "#ffffff", "spazi", True),
    RoomConfig("biblioteca_spazio_bimbi", "Biblioteca Spazio Bimbi", "#d946ef", "#ffffff", "spazi", True),
    RoomConfig("biblioteca_salotto_cultura", "Biblioteca Salotto Cultura", "#c026d3", "#ffffff", "spazi", True),
    RoomConfig("biblioteca_aula_corsi", "Biblioteca Aula Corsi", "#a21caf", "#ffffff", "spazi", True),
    RoomConfig("biblioteca_esterno", "Biblioteca Esterno", "#9333ea", "#ffffff", "spazi", True),
    RoomConfig("biblioteca_aula_studio", "Biblioteca Aula Studio", "#7e22ce", "#ffffff", "spazi", True),
    RoomConfig("biblioteca_corridoio_primo_piano", "Biblioteca Corridoio Primo Piano", "#86198f", "#ffffff", "spazi", True),
    RoomConfig("biblioteca_stanza_26", "Biblioteca Stanza 26", "#6b21a8", "#ffffff", "spazi", True),
    RoomConfig("auditorium_ceccato", "Auditorium P. Ceccato", "#fde047", "#3b2f00", "spazi", True),
    RoomConfig("centro_sociale_sala_conferenze", "Centro Sociale Sala Conferenze", "#00d4ff", "#083344", "spazi", True, True, ("Sala Conferenze",), "centro_sociale"),
    RoomConfig("centro_sociale_saletta_ritrovo", "Centro Sociale Saletta di ritrovo", "#22d3ee", "#083344", "spazi", True, True, ("Saletta di ritrovo",), "centro_sociale"),
    RoomConfig("centro_sociale_saletta_bar", "Centro Sociale Saletta Bar", "#38bdf8", "#082f49", "spazi", True, True, ("Saletta Bar", "Sala Bar"), "centro_sociale"),
    RoomConfig("centro_sociale_palestra", "Centro Sociale Palestra", "#06b6d4", "#ffffff", "palestre", True, True, ("Palestra Centro Sociale",), "centro_sociale"),
    RoomConfig("centro_sociale_segreteria", "Centro Sociale Segreteria", "#67e8f9", "#083344", "spazi", True, True, ("Segreteria",), "centro_sociale"),
    RoomConfig("centro_sociale_locale_segreteria", "Centro Sociale Locale adiacente alla segreteria", "#a5f3fc", "#083344", "spazi", True, True, ("Locale adiacente alla segreteria",), "centro_sociale"),
    RoomConfig("piazza_vittoria", "Piazza Vittoria", "#e2e8f0", "#1e293b", "manifestazioni", False),
    RoomConfig("fossa_piazza_emanuele", "Fossa - Piazza V. Emanuele II", "#e2e8f0", "#1e293b", "manifestazioni", False, False, ("Fossa Piazza Vittorio Emanuele II", "Fossa Piazza V. Emanuele II")),
    RoomConfig("piazza_serenissima", "Piazza Serenissima", "#e2e8f0", "#1e293b", "manifestazioni", False),
    RoomConfig("duomo", "Duomo", "#e2e8f0", "#1e293b", "manifestazioni", False),
    RoomConfig("centro_lungolago", "Centro storico / Lungolago", "#e2e8f0", "#1e293b", "manifestazioni", False),
    RoomConfig("giardino_baden_powell", "Giardino Baden Powell", "#e2e8f0", "#1e293b", "manifestazioni", False),
    RoomConfig("online", "On line", "#dbeafe", "#1e3a8a", "istituzionale", False),
    RoomConfig("da_definire", "Da definire", "#fef3c7", "#92400e", "spazi", False),
)


def get_centro_sociale_rooms(rooms: Sequence[RoomConfig] = OFFICIAL_ROOMS) -> list[RoomConfig]:
    """Restituisce tutte le sale contrassegnate come appartenenti al Centro Sociale."""
    return [room for room in rooms if room.is_centro_sociale]


def get_event_spaces(raw: Mapping[str, Any] | CalendarEvent | None) -> list[str]:
    """Restituisce l'elenco ordinato e deduplicato degli spazi associati a un evento."""
    if raw is None:
        return []
    if isinstance(raw, CalendarEvent):
        if raw.spaces:
            return list(raw.spaces)
        return [raw.space] if raw.space else []
    raw_list = raw.get("spaces")
    if not isinstance(raw_list, (list, tuple)):
        raw_list = raw.get("rooms")
    out: list[str] = []
    seen: set[str] = set()
    if isinstance(raw_list, (list, tuple)):
        for item in raw_list:
            clean = re.sub(r"\s+", " ", str(item or "")).strip()
            if clean and clean.lower() not in seen:
                seen.add(clean.lower())
                out.append(clean)
    if out:
        return out
    single = re.sub(r"\s+", " ", str(raw.get("space") or "")).strip()
    return [single] if single else []


get_event_rooms = get_event_spaces


def official_rooms_as_dicts() -> list[dict[str, Any]]:
    """Esporta l'elenco ufficiale degli spazi in formato dizionario JSON-ready."""
    return [room.to_dict() for room in OFFICIAL_ROOMS]


@dataclass(slots=True)
class CalendarScheduleSlot:
    """Fascia oraria giornaliera per eventi prolungati."""

    start: str = ""
    end: str = ""

    def to_dict(self) -> dict[str, str]:
        return {"start": self.start, "end": self.end}

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any] | None) -> CalendarScheduleSlot:
        if not isinstance(raw, Mapping):
            return cls()
        return cls(start=str(raw.get("start") or "").strip(), end=str(raw.get("end") or "").strip())


@dataclass(slots=True)
class CalendarExtendedSchedule:
    """Orari dettagliati settimanali per eventi multi-giorno (mostre, mercatini, piste)."""

    weekday: CalendarScheduleSlot = field(default_factory=CalendarScheduleSlot)
    saturday: CalendarScheduleSlot = field(default_factory=CalendarScheduleSlot)
    holiday: CalendarScheduleSlot = field(default_factory=CalendarScheduleSlot)
    exceptions: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "weekday": self.weekday.to_dict(),
            "saturday": self.saturday.to_dict(),
            "holiday": self.holiday.to_dict(),
            "exceptions": self.exceptions,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any] | None) -> CalendarExtendedSchedule:
        if not isinstance(raw, Mapping):
            return cls()
        return cls(
            weekday=CalendarScheduleSlot.from_dict(raw.get("weekday")),
            saturday=CalendarScheduleSlot.from_dict(raw.get("saturday")),
            holiday=CalendarScheduleSlot.from_dict(raw.get("holiday")),
            exceptions=str(raw.get("exceptions") or "").strip(),
        )


@dataclass(slots=True)
class EventAuditInfo:
    """Metadati di audit (autore e timestamp) per inserimento/modifica evento."""

    full_name: str = ""
    email: str = ""
    at: str = ""

    def __post_init__(self) -> None:
        self.full_name = re.sub(r"\s+", " ", str(self.full_name or "")).strip()[:160]
        self.email = str(self.email or "").strip().lower()[:160]
        self.at = str(self.at or "").strip()[:40]

    def to_dict(self) -> dict[str, str]:
        return {
            "full_name": self.full_name,
            "email": self.email,
            "at": self.at,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any] | None) -> EventAuditInfo | None:
        if not isinstance(raw, Mapping) or not raw:
            return None
        info = cls(
            full_name=str(raw.get("full_name") or raw.get("fullName") or "").strip(),
            email=str(raw.get("email") or "").strip(),
            at=str(raw.get("at") or "").strip(),
        )
        if not (info.full_name or info.email or info.at):
            return None
        return info


@dataclass(slots=True)
class CalendarImportMeta:
    """Metadati di tracciabilità dell'importazione di un evento."""

    source_filename: str = ""
    source_kind: str = ""
    source_sha256: str = ""
    engine_used: Literal["local", "ai"] = "local"
    ocr_used: bool = False
    extracted_from_p7m: bool = False
    ai_model: str = ""
    ai_provider: str = ""
    raw_space: str = ""
    space_match_score: float | None = None
    imported_at: str = ""

    def __post_init__(self) -> None:
        if self.engine_used not in ("local", "ai"):
            raise ValueError(f"engine_used non valido: {self.engine_used!r}")
        if self.space_match_score is not None:
            score = float(self.space_match_score)
            if not 0.0 <= score <= 1.0:
                raise ValueError(f"space_match_score fuori intervallo [0, 1]: {score!r}")
            self.space_match_score = score

    def to_dict(self) -> dict[str, Any]:
        return {
            "sourceFilename": self.source_filename,
            "sourceKind": self.source_kind,
            "sourceSha256": self.source_sha256,
            "engineUsed": self.engine_used,
            "ocrUsed": bool(self.ocr_used),
            "extractedFromP7m": bool(self.extracted_from_p7m),
            "aiModel": self.ai_model,
            "aiProvider": self.ai_provider,
            "rawSpace": self.raw_space,
            "spaceMatchScore": self.space_match_score,
            "importedAt": self.imported_at,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any] | None) -> CalendarImportMeta | None:
        if not isinstance(raw, Mapping) or not raw:
            return None
        score_raw = raw.get("spaceMatchScore", raw.get("space_match_score"))
        return cls(
            source_filename=str(raw.get("sourceFilename") or raw.get("source_filename") or "").strip(),
            source_kind=str(raw.get("sourceKind") or raw.get("source_kind") or "").strip(),
            source_sha256=str(raw.get("sourceSha256") or raw.get("source_sha256") or "").strip(),
            engine_used=str(raw.get("engineUsed") or raw.get("engine_used") or "local").strip().lower(),  # type: ignore[arg-type]
            ocr_used=bool(raw.get("ocrUsed", raw.get("ocr_used", False))),
            extracted_from_p7m=bool(raw.get("extractedFromP7m", raw.get("extracted_from_p7m", False))),
            ai_model=str(raw.get("aiModel") or raw.get("ai_model") or "").strip(),
            ai_provider=str(raw.get("aiProvider") or raw.get("ai_provider") or "").strip(),
            raw_space=str(raw.get("rawSpace") or raw.get("raw_space") or "").strip(),
            space_match_score=float(score_raw) if score_raw is not None else None,
            imported_at=str(raw.get("importedAt") or raw.get("imported_at") or "").strip(),
        )


@dataclass(slots=True)
class CalendarEvent:
    """Contratto dati centralizzato per un evento del Calendario condiviso."""

    id: str
    title: str
    start_date: str
    end_date: str = ""
    description: str = ""
    start_time: str = ""
    end_time: str = ""
    opening_time: str = ""
    extended: bool = False
    schedule: CalendarExtendedSchedule = field(default_factory=CalendarExtendedSchedule)
    space: str = ""
    spaces: list[str] = field(default_factory=list)
    space_color: str = "#e2e8f0"
    backup_space: str = ""
    category: CalendarCategory = "evento"
    nature: CalendarNature = "comunale"
    visibility: CalendarVisibility = "pubblico"
    tags: list[str] = field(default_factory=list)
    domain: CalendarDomain = "manifestazioni"
    status: CalendarStatus = "confermato"
    organizer: str = ""
    anc_requested: bool = False
    anc_notes: str = ""
    anc_notified: bool = False
    anc_notified_at: str = ""
    missing_fields: list[str] = field(default_factory=list)
    service_note: str = ""
    internal_notes: str = ""
    updated_at: str = ""
    import_meta: CalendarImportMeta | None = None
    created_by: EventAuditInfo | None = None
    updated_by: EventAuditInfo | None = None

    def __post_init__(self) -> None:
        self.id = str(self.id or "").strip()
        self.title = re.sub(r"\s+", " ", str(self.title or "")).strip()
        if not self.id:
            raise ValueError("CalendarEvent.id obbligatorio")
        if not self.title:
            raise ValueError("CalendarEvent.title obbligatorio")
        self.start_date = _validate_iso_date(self.start_date, "startDate")
        self.end_date = _validate_iso_date(self.end_date or self.start_date, "endDate")
        if self.end_date < self.start_date:
            raise ValueError(f"endDate ({self.end_date}) precede startDate ({self.start_date})")

        if self.category not in VALID_CATEGORIES:
            raise ValueError(f"Categoria non valida: {self.category!r}")
        if self.nature not in VALID_NATURES:
            raise ValueError(f"Natura evento non valida: {self.nature!r}")
        if self.visibility not in VALID_VISIBILITIES:
            raise ValueError(f"Visibilità non valida: {self.visibility!r}")
        if self.domain not in VALID_DOMAINS:
            raise ValueError(f"Dominio non valido: {self.domain!r}")
        if self.status not in VALID_STATUSES:
            raise ValueError(f"Stato non valido: {self.status!r}")

        clean_spaces: list[str] = []
        seen_spaces: set[str] = set()
        for item in self.spaces:
            clean_sp = re.sub(r"\s+", " ", str(item or "")).strip()
            if clean_sp and clean_sp.lower() not in seen_spaces:
                seen_spaces.add(clean_sp.lower())
                clean_spaces.append(clean_sp)
        single_space = re.sub(r"\s+", " ", str(self.space or "")).strip()
        if len(clean_spaces) > 1:
            self.spaces = clean_spaces
            self.space = ", ".join(clean_spaces)
        elif len(clean_spaces) == 1:
            self.spaces = []
            self.space = clean_spaces[0]
        else:
            self.spaces = []
            self.space = single_space
        self.space_color = _normalize_hex_color(self.space_color)
        self.backup_space = re.sub(r"\s+", " ", str(self.backup_space or "")).strip()
        self.tags = [str(t).strip() for t in self.tags if str(t).strip()]
        self.missing_fields = [str(f).strip() for f in self.missing_fields if str(f).strip()]
        if not self.updated_at:
            self.updated_at = dt.datetime.now().replace(microsecond=0).isoformat()

    def to_dict(self) -> dict[str, Any]:
        """Serializza l'evento nel formato camelCase usato in ``eventi/<id>.json``."""
        payload: dict[str, Any] = {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "startDate": self.start_date,
            "endDate": self.end_date,
            "startTime": self.start_time,
            "endTime": self.end_time,
            "openingTime": self.opening_time,
            "extended": bool(self.extended),
            "schedule": self.schedule.to_dict(),
            "space": self.space,
            "spaceColor": self.space_color,
            "backupSpace": self.backup_space,
            "category": self.category,
            "nature": self.nature,
            "visibility": self.visibility,
            "tags": list(self.tags),
            "domain": self.domain,
            "status": self.status,
            "organizer": self.organizer,
            "ancRequested": bool(self.anc_requested),
            "ancNotes": self.anc_notes,
            "ancNotified": bool(self.anc_notified),
            "ancNotifiedAt": self.anc_notified_at,
            "missingFields": list(self.missing_fields),
            "serviceNote": self.service_note,
            "internalNotes": self.internal_notes,
            "updatedAt": self.updated_at,
        }
        if len(self.spaces) > 1:
            payload["spaces"] = list(self.spaces)
        if self.import_meta is not None:
            payload["importMeta"] = self.import_meta.to_dict()
        if self.created_by is not None:
            payload["created_by"] = self.created_by.to_dict()
        if self.updated_by is not None:
            payload["updated_by"] = self.updated_by.to_dict()
        return payload

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> CalendarEvent:
        """Costruisce e valida un ``CalendarEvent`` da dizionario JSON."""
        import_meta_raw = raw.get("importMeta") or raw.get("import_meta")
        created_by_raw = raw.get("created_by") if raw.get("created_by") is not None else raw.get("createdBy")
        updated_by_raw = raw.get("updated_by") if raw.get("updated_by") is not None else raw.get("updatedBy")
        return cls(
            id=str(raw.get("id") or "").strip(),
            title=str(raw.get("title") or "").strip(),
            start_date=str(raw.get("startDate") or raw.get("start_date") or "").strip(),
            end_date=str(raw.get("endDate") or raw.get("end_date") or raw.get("startDate") or "").strip(),
            description=str(raw.get("description") or ""),
            start_time=str(raw.get("startTime") or raw.get("start_time") or ""),
            end_time=str(raw.get("endTime") or raw.get("end_time") or ""),
            opening_time=str(raw.get("openingTime") or raw.get("opening_time") or ""),
            extended=bool(raw.get("extended", False)),
            schedule=CalendarExtendedSchedule.from_dict(raw.get("schedule")),
            space=str(raw.get("space") or ""),
            spaces=list(raw.get("spaces") or raw.get("rooms") or []),
            space_color=str(raw.get("spaceColor") or raw.get("space_color") or "#e2e8f0"),
            backup_space=str(raw.get("backupSpace") or raw.get("backup_space") or ""),
            category=str(raw.get("category") or "evento").strip().lower(),  # type: ignore[arg-type]
            nature=str(raw.get("nature") or "comunale").strip().lower(),  # type: ignore[arg-type]
            visibility=str(raw.get("visibility") or "pubblico").strip().lower(),  # type: ignore[arg-type]
            tags=list(raw.get("tags") or []),
            domain=str(raw.get("domain") or "manifestazioni").strip().lower(),  # type: ignore[arg-type]
            status=str(raw.get("status") or "confermato").strip().lower(),  # type: ignore[arg-type]
            organizer=str(raw.get("organizer") or ""),
            anc_requested=bool(raw.get("ancRequested", raw.get("anc_requested", False))),
            anc_notes=str(raw.get("ancNotes") or raw.get("anc_notes") or ""),
            anc_notified=bool(raw.get("ancNotified", raw.get("anc_notified", False))),
            anc_notified_at=str(raw.get("ancNotifiedAt") or raw.get("anc_notified_at") or ""),
            missing_fields=list(raw.get("missingFields") or raw.get("missing_fields") or []),
            service_note=str(raw.get("serviceNote") or raw.get("service_note") or ""),
            internal_notes=str(raw.get("internalNotes") or raw.get("internal_notes") or ""),
            updated_at=str(raw.get("updatedAt") or raw.get("updated_at") or ""),
            import_meta=CalendarImportMeta.from_dict(import_meta_raw),
            created_by=EventAuditInfo.from_dict(created_by_raw),
            updated_by=EventAuditInfo.from_dict(updated_by_raw),
        )


@dataclass(slots=True)
class DashboardAlert:
    """Avviso o promemoria mostrato nella dashboard/home operativa di Assistente PA."""

    id: str
    area: DashboardArea
    icon: str
    title: str
    priority: AlertPriority
    description: str
    action_label: str = ""
    action_target: str = ""
    created_at: str = ""
    dismissible: bool = True
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.id = str(self.id or "").strip()
        self.title = str(self.title or "").strip()
        self.icon = str(self.icon or "").strip() or "info"
        self.description = str(self.description or "").strip()
        if not self.id:
            raise ValueError("DashboardAlert.id obbligatorio")
        if not self.title:
            raise ValueError("DashboardAlert.title obbligatorio")
        if self.area not in VALID_DASHBOARD_AREAS:
            raise ValueError(f"Area funzionale non valida: {self.area!r}")
        if self.priority not in VALID_ALERT_PRIORITIES:
            raise ValueError(f"Priorità avviso non valida: {self.priority!r}")
        if not self.created_at:
            self.created_at = dt.datetime.now().replace(microsecond=0).isoformat()

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "area": self.area,
            "icon": self.icon,
            "title": self.title,
            "priority": self.priority,
            "description": self.description,
            "actionLabel": self.action_label,
            "actionTarget": self.action_target,
            "createdAt": self.created_at,
            "dismissible": bool(self.dismissible),
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> DashboardAlert:
        return cls(
            id=str(raw.get("id") or "").strip(),
            area=str(raw.get("area") or "sistema").strip().lower(),  # type: ignore[arg-type]
            icon=str(raw.get("icon") or "info").strip(),
            title=str(raw.get("title") or "").strip(),
            priority=str(raw.get("priority") or "info").strip().lower(),  # type: ignore[arg-type]
            description=str(raw.get("description") or "").strip(),
            action_label=str(raw.get("actionLabel") or raw.get("action_label") or ""),
            action_target=str(raw.get("actionTarget") or raw.get("action_target") or ""),
            created_at=str(raw.get("createdAt") or raw.get("created_at") or ""),
            dismissible=bool(raw.get("dismissible", True)),
            metadata=dict(raw.get("metadata") or {}),
        )


@dataclass(slots=True)
class AcroFormField:
    """Campo AcroForm esplicito o implicito rilevato su una pagina PDF."""

    field_type: AcroFormFieldType
    page: int
    bbox: tuple[float, float, float, float]
    label: str
    confidence: float = 1.0
    name: str = ""
    value: str = ""
    required: bool = False
    normalized: bool = True
    source: Literal["native", "heuristic", "ai"] = "native"

    def __post_init__(self) -> None:
        if self.field_type not in VALID_ACROFORM_TYPES:
            raise ValueError(f"Tipo campo AcroForm non valido: {self.field_type!r}")
        if int(self.page) < 1:
            raise ValueError(f"Numero pagina AcroForm non valido: {self.page!r}")
        self.page = int(self.page)
        if len(self.bbox) != 4:
            raise ValueError("bbox deve contenere esattamente 4 coordinate (x0, y0, x1, y1)")
        x0, y0, x1, y1 = (float(v) for v in self.bbox)
        if x1 < x0 or y1 < y0:
            raise ValueError(f"bbox invertito non valido: {self.bbox!r}")
        if self.normalized and any(not 0.0 <= v <= 1.0 for v in (x0, y0, x1, y1)):
            raise ValueError(f"Coordinate normalizzate fuori intervallo [0, 1]: {self.bbox!r}")
        self.bbox = (round(x0, 5), round(y0, 5), round(x1, 5), round(y1, 5))
        self.label = str(self.label or "").strip()
        if not self.label:
            raise ValueError("AcroFormField.label obbligatorio")
        conf = float(self.confidence)
        if not 0.0 <= conf <= 1.0:
            raise ValueError(f"confidence fuori intervallo [0, 1]: {conf!r}")
        self.confidence = round(conf, 4)
        if self.source not in ("native", "heuristic", "ai"):
            raise ValueError(f"source AcroForm non valida: {self.source!r}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "fieldType": self.field_type,
            "page": self.page,
            "bbox": list(self.bbox),
            "label": self.label,
            "confidence": self.confidence,
            "name": self.name,
            "value": self.value,
            "required": bool(self.required),
            "normalized": bool(self.normalized),
            "source": self.source,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> AcroFormField:
        bbox_raw = raw.get("bbox")
        if not isinstance(bbox_raw, (list, tuple)) or len(bbox_raw) != 4:
            raise ValueError("AcroFormField.bbox non valido")
        return cls(
            field_type=str(raw.get("fieldType") or raw.get("field_type") or "text").strip().lower(),  # type: ignore[arg-type]
            page=int(raw.get("page") or 1),
            bbox=(float(bbox_raw[0]), float(bbox_raw[1]), float(bbox_raw[2]), float(bbox_raw[3])),
            label=str(raw.get("label") or "").strip(),
            confidence=float(raw.get("confidence", 1.0)),
            name=str(raw.get("name") or ""),
            value=str(raw.get("value") or ""),
            required=bool(raw.get("required", False)),
            normalized=bool(raw.get("normalized", True)),
            source=str(raw.get("source") or "native").strip().lower(),  # type: ignore[arg-type]
        )


@dataclass(slots=True)
class OcrPageResult:
    """Risultato tipizzato di una pagina elaborata da OCR locale con eventuale fallback AI."""

    page: int
    text: str
    avg_confidence: float
    ai_fallback_used: bool = False
    needs_ai_fallback: bool = False
    engine: str = "onnx"
    dpi: int = 200
    angle: float = 0.0
    line_count: int = 0
    source_sha256: str = ""
    warnings: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if int(self.page) < 1:
            raise ValueError(f"Numero pagina OCR non valido: {self.page!r}")
        self.page = int(self.page)
        conf = float(self.avg_confidence)
        if not 0.0 <= conf <= 1.0:
            raise ValueError(f"avg_confidence fuori intervallo [0, 1]: {conf!r}")
        self.avg_confidence = round(conf, 4)
        self.text = str(self.text or "")
        self.ai_fallback_used = bool(self.ai_fallback_used)
        self.needs_ai_fallback = bool(self.needs_ai_fallback)
        self.line_count = max(0, int(self.line_count))
        self.warnings = [str(w).strip() for w in self.warnings if str(w).strip()]

    def to_dict(self) -> dict[str, Any]:
        return {
            "page": self.page,
            "text": self.text,
            "avgConfidence": self.avg_confidence,
            "aiFallbackUsed": self.ai_fallback_used,
            "needsAiFallback": self.needs_ai_fallback,
            "engine": self.engine,
            "dpi": self.dpi,
            "angle": self.angle,
            "lineCount": self.line_count,
            "sourceSha256": self.source_sha256,
            "warnings": list(self.warnings),
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> OcrPageResult:
        return cls(
            page=int(raw.get("page") or 1),
            text=str(raw.get("text") or ""),
            avg_confidence=float(raw.get("avgConfidence", raw.get("avg_confidence", 0.0))),
            ai_fallback_used=bool(raw.get("aiFallbackUsed", raw.get("ai_fallback_used", False))),
            needs_ai_fallback=bool(raw.get("needsAiFallback", raw.get("needs_ai_fallback", False))),
            engine=str(raw.get("engine") or "onnx"),
            dpi=int(raw.get("dpi") or 200),
            angle=float(raw.get("angle") or 0.0),
            line_count=int(raw.get("lineCount", raw.get("line_count", 0))),
            source_sha256=str(raw.get("sourceSha256") or raw.get("source_sha256") or ""),
            warnings=list(raw.get("warnings") or []),
        )

    @classmethod
    def from_pii_ocr_dict(
        cls,
        raw: Mapping[str, Any],
        *,
        page_base: int = 1,
        low_conf_threshold: float = 0.72,
        source_sha256: str = "",
    ) -> OcrPageResult:
        """Converte il dizionario prodotto da ``pii_ocr.ocr_page()`` in ``OcrPageResult``."""
        lines = raw.get("lines") or []
        scores = [
            float(ln["score"])
            for ln in lines
            if isinstance(ln, Mapping) and ln.get("score") is not None
        ]
        avg_conf = sum(scores) / len(scores) if scores else 0.0
        avg_conf = max(0.0, min(1.0, avg_conf))
        page_idx = int(raw.get("page", 0))
        page_num = page_idx + page_base if page_idx >= 0 else 1
        text = str(raw.get("text") or "")
        return cls(
            page=max(1, page_num),
            text=text,
            avg_confidence=avg_conf,
            ai_fallback_used=False,
            needs_ai_fallback=(avg_conf < low_conf_threshold) or (not text.strip()),
            engine="onnx",
            dpi=int(raw.get("dpi") or 200),
            angle=float(raw.get("angle") or 0.0),
            line_count=len(lines),
            source_sha256=source_sha256,
        )


__all__ = [
    "AcroFormField",
    "AcroFormFieldType",
    "AlertPriority",
    "CalendarCategory",
    "CalendarDomain",
    "CalendarEvent",
    "CalendarExtendedSchedule",
    "CalendarImportMeta",
    "CalendarNature",
    "CalendarScheduleSlot",
    "CalendarStatus",
    "CalendarVisibility",
    "DashboardAlert",
    "DashboardArea",
    "EventAuditInfo",
    "OFFICIAL_ROOMS",
    "OcrPageResult",
    "RoomConfig",
    "VALID_ACROFORM_TYPES",
    "VALID_ALERT_PRIORITIES",
    "VALID_CATEGORIES",
    "VALID_DASHBOARD_AREAS",
    "VALID_DOMAINS",
    "VALID_NATURES",
    "VALID_STATUSES",
    "VALID_VISIBILITIES",
    "asdict",
    "get_centro_sociale_rooms",
    "get_event_rooms",
    "get_event_spaces",
    "is_centro_sociale_room",
    "normalize_room_key",
    "official_rooms_as_dicts",
]
