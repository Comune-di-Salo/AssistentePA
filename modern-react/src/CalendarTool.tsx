import * as React from "react";
import {
  computeEventMissingFields,
  computeUpcomingCalendarAlerts,
  getTodayIso,
} from "./calendarAlerts";
import {parentDirOf, saveBlobWithFeedback} from "./fileSave";
import {CalendarInteractiveAlerts} from "./CalendarAlertsPanel";
import {CalendarExportBanner, type CalendarExportedFile} from "./CalendarExportBanner";
import {CalendarDownloadModal, type CalendarDownloadCompletePayload} from "./CalendarDownloadModal";
import {CalendarCustomFilterModal} from "./CalendarCustomFilterModal";
import {
  describeCustomFilterDateRange,
  loadCustomQuickFilters,
  MAX_CUSTOM_QUICK_FILTERS,
  matchesCustomQuickFilter,
  resolveCustomFilterDateRange,
  sanitizeCustomFilterFilenameSlug,
  saveCustomQuickFilters,
  summarizeCustomFilterCriteria,
  type CalendarCustomQuickFilter,
  type CalendarCustomQuickFilterDraft,
} from "./calendarCustomFilters";
import {OperatorProfileModal} from "./OperatorProfileModal";
import {
  getEventRooms,
  type CalendarCategory,
  CalendarDomain,
  CalendarEvent,
  CalendarEventLock,
  CalendarExtendedSchedule,
  CalendarImportResult,
  CalendarNature,
  CalendarSpace,
  CalendarStateResponse,
  CalendarStatus,
  CalendarTrashEventSummary,
  CalendarTrashSnapshot,
  CalendarVisibility,
  EventAuditMeta,
  OperatorProfile,
} from "./types";

const MONTHS_IT = [
  "Gennaio",
  "Febbraio",
  "Marzo",
  "Aprile",
  "Maggio",
  "Giugno",
  "Luglio",
  "Agosto",
  "Settembre",
  "Ottobre",
  "Novembre",
  "Dicembre",
];
const MONTHS_SHORT_IT = ["GEN", "FEB", "MAR", "APR", "MAG", "GIU", "LUG", "AGO", "SET", "OTT", "NOV", "DIC"];
const WEEKDAYS_SHORT = ["Lun", "Mar", "Mer", "Gio", "Ven", "Sab", "Dom"];
const WEEKDAYS_FULL = ["Lunedì", "Martedì", "Mercoledì", "Giovedì", "Venerdì", "Sabato", "Domenica"];

const CATEGORY_SHORT_LABELS: Record<CalendarCategory, string> = {
  evento: "Evento",
  incontro: "Incontro",
  corso: "Corso",
  mostra: "Mostra",
  assemblea: "Assemblea",
  matrimonio: "Matrimonio",
  condominiale: "Condominiale",
  chiusura: "Logistica",
  festivita: "Festività",
};

const NATURE_SHORT_LABELS: Record<CalendarNature, string> = {
  comunale: "Comunale",
  patrocinata: "Patrocinata",
  terzi: "Terzi",
  istituzionale: "Istituzionale",
};

const CATEGORY_LABELS: Record<CalendarCategory, string> = {
  evento: "Evento / Manifestazione",
  incontro: "Incontro / Conferenza / Autore",
  corso: "Corso / Laboratorio",
  mostra: "Mostra / Rassegna",
  assemblea: "Assemblea / Riunione",
  matrimonio: "Matrimonio civile",
  condominiale: "Riunione condominiale",
  chiusura: "Logistica / Allestimento / Viabilità",
  festivita: "Festività",
};

const NATURE_LABELS: Record<CalendarNature, string> = {
  comunale: "Iniziativa comunale",
  patrocinata: "Iniziativa patrocinata",
  terzi: "Terzi / Concessione spazio",
  istituzionale: "Uso interno / Istituzionale",
};

const VISIBILITY_LABELS: Record<CalendarVisibility, string> = {
  pubblico: "Aperto al pubblico",
  privato: "Privato / Chiuso",
};

const PRESET_TAGS = [
  "Sport",
  "Cultura",
  "Bambini",
  "Musica",
  "Teatro",
  "Salò in Scena",
  "Dialoghi sul Golfo",
  "CPS",
  "Stefylandia",
];

const DOMAIN_LABELS: Record<CalendarDomain, string> = {
  manifestazioni: "Manifestazioni",
  spazi: "Gestione spazi",
  palestre: "Gestione palestre",
  istituzionale: "Istituzionale",
};

const STATUS_LABELS: Record<CalendarStatus, string> = {
  confermato: "Confermato",
  da_confermare: "Da confermare",
  annullato: "Annullato",
};

type ViewMode = "next30" | "table" | "list" | "month";

type EventDraft = {
  id?: string;
  title: string;
  description: string;
  startDate: string;
  endDate: string;
  startTime: string;
  endTime: string;
  openingTime: string;
  extended: boolean;
  schedule: CalendarExtendedSchedule;
  space: string;
  spaces: string[];
  spaceColor: string;
  backupSpace: string;
  category: CalendarCategory;
  nature: CalendarNature;
  visibility: CalendarVisibility;
  tags: string[];
  domain: CalendarDomain;
  status: CalendarStatus;
  organizer: string;
  ancRequested: boolean;
  ancNotes: string;
  ancNotified: boolean;
  ancNotifiedAt: string;
  serviceNote: string;
  internalNotes: string;
  repeatWeeks: number;
};

const ANC_QUICK_TAGS = [
  "Solo apertura",
  "Solo chiusura",
  "Apertura e chiusura sala",
  "Presidio evento",
];

type SpaceGroupFilter = "" | "centro_sociale" | "biblioteca" | "sala_provveditori";

const QUICK_SPACE_FILTERS: Array<{id: SpaceGroupFilter; label: string; color?: string; title: string}> = [
  {id: "", label: "Tutti gli spazi", title: "Mostra tutti gli spazi"},
  {id: "centro_sociale", label: "Centro Sociale", color: "#00d4ff", title: "Filtra tutte le sale del Centro Sociale"},
  {id: "biblioteca", label: "Biblioteca", color: "#e81cff", title: "Filtra tutti gli spazi della Biblioteca"},
  {id: "sala_provveditori", label: "Sala Provveditori", color: "#00e600", title: "Filtra gli eventi in Sala Provveditori (incluso piano B pioggia)"},
];

function matchesSpaceGroup(ev: CalendarEvent, group: SpaceGroupFilter): boolean {
  if (!group) return true;
  const spList = getEventRooms(ev).map(s => s.toLocaleLowerCase("it"));
  const bk = (ev.backupSpace || "").toLocaleLowerCase("it");
  if (group === "centro_sociale") {
    return spList.some(sp => sp.includes("centro sociale")) || bk.includes("centro sociale");
  }
  if (group === "biblioteca") {
    return spList.some(sp => sp.includes("biblioteca")) || bk.includes("biblioteca");
  }
  if (group === "sala_provveditori") {
    return (
      spList.some(sp => sp.includes("sala provveditori") || sp.includes("sala dei provveditori")) ||
      bk.includes("sala provveditori") ||
      bk.includes("sala dei provveditori")
    );
  }
  return true;
}

function resolveSpaceColor(spaceName: string, spaces: CalendarSpace[], fallback: string = "#e2e8f0"): string {
  const clean = spaceName.trim().toLocaleLowerCase("it");
  const match = spaces.find(s => s.name.trim().toLocaleLowerCase("it") === clean);
  return match?.color || fallback;
}

type OrganizerChoice = "" | "Comune" | "Fondazione" | "Altro";

function parseOrganizerChoice(org: string): {mode: OrganizerChoice; other: string} {
  const clean = (org || "").trim();
  if (!clean) return {mode: "", other: ""};
  if (clean.toLowerCase() === "comune") return {mode: "Comune", other: ""};
  if (clean.toLowerCase() === "fondazione") return {mode: "Fondazione", other: ""};
  return {mode: "Altro", other: clean};
}

function emptySchedule(): CalendarExtendedSchedule {
  return {
    weekday: {start: "", end: ""},
    saturday: {start: "", end: ""},
    holiday: {start: "", end: ""},
    exceptions: "",
  };
}

function formatExtendedSchedule(sched?: CalendarExtendedSchedule): string {
  if (!sched) return "";
  const hasAny = Boolean(
    sched.weekday?.start || sched.weekday?.end ||
    sched.saturday?.start || sched.saturday?.end ||
    sched.holiday?.start || sched.holiday?.end
  );
  const parts: string[] = [];
  const add = (label: string, slot?: {start: string; end: string}) => {
    const st = slot?.start || "";
    const en = slot?.end || "";
    if (st && en) parts.push(`${label} ${st}–${en}`);
    else if (st) parts.push(`${label} dalle ${st}`);
    else if (hasAny) parts.push(`${label} chiuso`);
  };
  if (hasAny) {
    add("Lun–Ven", sched.weekday);
    add("Sab", sched.saturday);
    add("Dom e festivi", sched.holiday);
  }
  const base = parts.join(" | ");
  const exc = (sched.exceptions || "").trim();
  if (exc) return base ? `${base} · ${exc}` : exc;
  return base;
}

const IMPORT_FILE_ACCEPT =
  ".pdf,.p7m,.docx,.xlsx,.xlsm,.csv,.tsv,.ics,.ical,.vcs,.json,.xml," +
  "application/pdf,application/pkcs7-mime," +
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document," +
  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet," +
  "text/calendar,text/csv,application/json,application/xml,text/xml";

function todayIso(): string {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
}

function isoDate(y: number, mZero: number, d: number): string {
  return `${y}-${String(mZero + 1).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
}

function formatDateIt(iso: string): string {
  const parts = String(iso || "").split("-");
  if (parts.length !== 3) return iso;
  return `${parts[2]}/${parts[1]}/${parts[0]}`;
}

function formatDateTimeIt(iso: string): string {
  if (!iso) return "Mai";
  const [dPart, tPart] = iso.split("T");
  const d = formatDateIt(dPart || "");
  const t = (tPart || "").slice(0, 5);
  return t ? `${d} ${t}` : d;
}

function formatDateTimeExactIt(iso: string): string {
  if (!iso) return "Mai";
  const [dPart, tPart] = iso.split("T");
  const d = formatDateIt(dPart || "");
  const t = (tPart || "").slice(0, 8);
  return t ? `${d} ${t}` : d;
}

const UNKNOWN_AUTHOR_LABEL = "Autore non registrato";

function getCreatorLabel(ev: Pick<CalendarEvent, "created_by">): string {
  return ev.created_by?.full_name?.trim() || UNKNOWN_AUTHOR_LABEL;
}

function getUpdaterLabel(ev: Pick<CalendarEvent, "updated_by">): string {
  return ev.updated_by?.full_name?.trim() || "";
}

function hasDistinctUpdater(ev: Pick<CalendarEvent, "created_by" | "updated_by">): boolean {
  const upd = ev.updated_by?.full_name?.trim() || "";
  if (!upd) return false;
  const cre = ev.created_by?.full_name?.trim() || "";
  if (!cre) return true;
  if (upd !== cre) return true;
  const updAt = ev.updated_by?.at || "";
  const creAt = ev.created_by?.at || "";
  return Boolean(updAt && creAt && updAt !== creAt);
}

function formatAuditDetail(audit?: EventAuditMeta | null): string {
  if (!audit) return "";
  const parts: string[] = [];
  if (audit.email) parts.push(audit.email);
  if (audit.at) parts.push(formatDateTimeIt(audit.at));
  return parts.join(" · ");
}

function formatEventTime(ev: {startTime: string; endTime: string}): string {
  if (ev.startTime && ev.endTime) return `${ev.startTime}–${ev.endTime}`;
  if (ev.startTime) return `ore ${ev.startTime}`;
  return "";
}

function contrastText(hex: string): string {
  const clean = (hex || "#e2e8f0").replace("#", "");
  if (clean.length !== 6) return "#111827";
  const r = parseInt(clean.slice(0, 2), 16);
  const g = parseInt(clean.slice(2, 4), 16);
  const b = parseInt(clean.slice(4, 6), 16);
  const lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255;
  return lum > 0.58 ? "#111827" : "#ffffff";
}

function normalizeSpaceKey(raw: string): string {
  const base = String(raw || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .trim();
  const tokens = base.split(" ").filter(t => t && !["dei", "delle", "degli", "della", "dello", "del", "di", "la", "il", "lo", "l"].includes(t));
  return tokens.length ? tokens.join(" ") : base;
}

function findDuplicateSpace(raw: string, spaces: CalendarSpace[]): CalendarSpace | null {
  const key = normalizeSpaceKey(raw);
  if (!key) return null;
  for (const sp of spaces) {
    if (normalizeSpaceKey(sp.name) === key) return sp;
  }
  return null;
}

type ListExportFormat = "docx" | "pdf" | "xlsx" | "ics" | "ical" | "vcs" | "json" | "xml" | "csv";

const LIST_EXPORT_FORMATS: Array<{value: ListExportFormat; label: string}> = [
  {value: "docx", label: "Word (.docx)"},
  {value: "pdf", label: "PDF (.pdf)"},
  {value: "xlsx", label: "Excel (.xlsx)"},
  {value: "ics", label: "iCalendar (.ics)"},
  {value: "ical", label: "iCalendar (.ical)"},
  {value: "vcs", label: "vCalendar (.vcs)"},
  {value: "json", label: "JSON (.json)"},
  {value: "xml", label: "XML (.xml)"},
  {value: "csv", label: "CSV (.csv)"},
];

const DIRECT_EXPORT_BUTTONS: Array<{value: ListExportFormat; label: string}> = [
  {value: "pdf", label: "PDF"},
  {value: "docx", label: "DOCX"},
  {value: "xlsx", label: "Excel (.xlsx)"},
  {value: "xml", label: "XML"},
  {value: "csv", label: "CSV"},
  {value: "json", label: "JSON"},
  {value: "ics", label: "ICS"},
  {value: "ical", label: "iCal"},
  {value: "vcs", label: "vCal"},
];

function MultiSpaceCombobox({
  spaces,
  selectedSpaces,
  onChange,
  disabled = false,
  placeholder = "Cerca e aggiungi uno o più spazi…",
  ariaLabel = "Spazi o sale evento",
  allowOther = false,
  otherMode = false,
  otherText = "",
  otherColor = "#94a3b8",
  onOtherModeChange,
  onOtherTextChange,
  onOtherColorChange,
}: {
  spaces: CalendarSpace[];
  selectedSpaces: string[];
  onChange: (nextSpaces: string[]) => void;
  disabled?: boolean;
  placeholder?: string;
  ariaLabel?: string;
  allowOther?: boolean;
  otherMode?: boolean;
  otherText?: string;
  otherColor?: string;
  onOtherModeChange?: (active: boolean) => void;
  onOtherTextChange?: (text: string) => void;
  onOtherColorChange?: (color: string) => void;
}) {
  const [open, setOpen] = React.useState(false);
  const [query, setQuery] = React.useState("");
  const wrapRef = React.useRef<HTMLDivElement | null>(null);

  React.useEffect(() => {
    const onDocClick = (ev: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(ev.target as Node)) {
        setOpen(false);
        setQuery("");
      }
    };
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, []);

  const trimmedQ = query.trim();
  const normQ = normalizeSpaceKey(trimmedQ);
  const matches = React.useMemo(() => {
    if (!trimmedQ) return spaces;
    return spaces.filter(sp => {
      const nName = normalizeSpaceKey(sp.name);
      const rawLow = sp.name.toLowerCase();
      return nName.includes(normQ) || rawLow.includes(trimmedQ.toLowerCase());
    });
  }, [spaces, normQ, trimmedQ]);

  const duplicateInOther = otherMode ? findDuplicateSpace(otherText, spaces) : null;
  const selectedKeys = new Set(selectedSpaces.map(s => s.trim().toLocaleLowerCase("it")));

  const toggleSpace = (name: string) => {
    const key = name.trim().toLocaleLowerCase("it");
    if (!key) return;
    const exists = selectedSpaces.some(s => s.trim().toLocaleLowerCase("it") === key);
    const next = exists
      ? selectedSpaces.filter(s => s.trim().toLocaleLowerCase("it") !== key)
      : [...selectedSpaces, name];
    onChange(next);
    setQuery("");
  };

  const removeSpace = (name: string) => {
    const key = name.trim().toLocaleLowerCase("it");
    onChange(selectedSpaces.filter(s => s.trim().toLocaleLowerCase("it") !== key));
  };

  return (
    <div className="calSpaceCombo" ref={wrapRef}>
      {selectedSpaces.length > 0 && (
        <div className="calSpaceChips" role="list" aria-label="Spazi selezionati">
          {selectedSpaces.map(spName => {
            const meta = spaces.find(s => s.name === spName);
            return (
              <span key={spName} className="calSpaceChip" role="listitem" title={spName}>
                <span className="calSpaceComboDot" style={{background: meta?.color || "#cbd5e1"}} aria-hidden="true" />
                <span className="calSpaceChipLabel">{spName}</span>
                {!disabled && (
                  <button
                    type="button"
                    className="calSpaceChipRemove"
                    aria-label={`Rimuovi ${spName}`}
                    onClick={() => removeSpace(spName)}
                  >
                    ×
                  </button>
                )}
              </span>
            );
          })}
          {selectedSpaces.length >= 3 && (
            <span className="calSpaceChipCount">{selectedSpaces.length} spazi</span>
          )}
        </div>
      )}

      <div className="calSpaceComboInputWrap">
        <input
          type="text"
          disabled={disabled}
          value={query}
          aria-label={ariaLabel}
          placeholder={selectedSpaces.length > 0 ? "Aggiungi un altro spazio…" : placeholder}
          onFocus={() => {
            if (!disabled) setOpen(true);
          }}
          onChange={e => {
            setQuery(e.target.value);
            setOpen(true);
          }}
          onKeyDown={e => {
            if (e.key === "Escape") {
              setOpen(false);
              setQuery("");
            } else if (e.key === "Enter" && open && matches.length === 1) {
              e.preventDefault();
              toggleSpace(matches[0].name);
            }
          }}
        />
        {!disabled && query && (
          <button
            type="button"
            className="calSpaceComboClear"
            aria-label={`Pulisci ricerca ${ariaLabel}`}
            onMouseDown={e => {
              e.preventDefault();
              setQuery("");
            }}
          >
            ✕
          </button>
        )}
      </div>

      {open && !disabled && (
        <div className="calSpaceComboMenu" role="listbox" aria-multiselectable="true" aria-label={`Suggerimenti ${ariaLabel}`}>
          {matches.map(sp => {
            const isSel = selectedKeys.has(sp.name.trim().toLocaleLowerCase("it"));
            return (
              <button
                key={sp.id}
                type="button"
                role="option"
                aria-selected={isSel}
                className={`calSpaceComboOpt ${isSel ? "selected" : ""}`}
                onMouseDown={e => {
                  e.preventDefault();
                  toggleSpace(sp.name);
                }}
              >
                <span className="calSpaceComboDot" style={{background: sp.color}} />
                <span className="calSpaceComboName">{sp.name}</span>
                {isSel && <span className="calSpaceComboCheck" aria-hidden="true">✓</span>}
                <small className="calSpaceComboDom">{DOMAIN_LABELS[sp.domain]}</small>
              </button>
            );
          })}

          {matches.length === 0 && (
            <div className="calSpaceComboEmpty">Nessuno spazio trovato per «{trimmedQ}»</div>
          )}

          {allowOther && (
            <button
              type="button"
              className={`calSpaceComboOpt otherOpt ${otherMode ? "selected" : ""}`}
              onMouseDown={e => {
                e.preventDefault();
                const nextActive = !otherMode;
                onOtherModeChange?.(nextActive);
                if (nextActive && trimmedQ && trimmedQ.toLowerCase() !== "altro" && matches.length === 0) {
                  onOtherTextChange?.(trimmedQ);
                }
                setOpen(false);
                setQuery("");
              }}
            >
              <span>
                {otherMode
                  ? "✓ + Altro (spazio personalizzato attivo)"
                  : `+ Altro${trimmedQ && trimmedQ.toLowerCase() !== "altro" && matches.length === 0 ? `: «${trimmedQ}»` : " (specifica un altro spazio…)"}`}
              </span>
            </button>
          )}
        </div>
      )}

      {allowOther && otherMode && (
        <div className="calOtherSpaceBox">
          <label className="calOtherLabel">
            <span>Specifica cos'è «Altro» *</span>
            <input
              type="text"
              required
              disabled={disabled}
              value={otherText}
              aria-label="Specifica nuovo spazio Altro"
              placeholder="Es. Villa Galnica / Campo sportivo…"
              onChange={e => onOtherTextChange?.(e.target.value)}
            />
          </label>
          {duplicateInOther ? (
            <div className="calSpaceDupWarn" role="alert">
              <span>
                ⚠ Lo spazio <strong>«{otherText.trim()}»</strong> esiste già nell'elenco come{" "}
                <strong>«{duplicateInOther.name}»</strong>.
              </span>
              <button
                type="button"
                className="btn light small"
                onClick={() => {
                  onOtherModeChange?.(false);
                  onOtherTextChange?.("");
                  if (!selectedKeys.has(duplicateInOther.name.trim().toLocaleLowerCase("it"))) {
                    onChange([...selectedSpaces, duplicateInOther.name]);
                  }
                }}
              >
                Usa «{duplicateInOther.name}»
              </button>
            </div>
          ) : (
            otherText.trim() && (
              <div className="calOtherSaveRow">
                <small className="calOtherHint">
                  Valore valido solo per questo evento (non viene aggiunto all'elenco predefinito degli spazi).
                </small>
                <input
                  type="color"
                  disabled={disabled}
                  value={otherColor}
                  title="Colore etichetta per questo evento"
                  onChange={e => onOtherColorChange?.(e.target.value)}
                />
              </div>
            )
          )}
        </div>
      )}
    </div>
  );
}

function SpaceCombobox({
  spaces,
  value,
  onChange,
  disabled = false,
  placeholder = "Scrivi per cercare uno spazio…",
  emptyLabel = "(Nessuno spazio)",
  ariaLabel = "Seleziona spazio",
  allowOther = false,
  otherMode = false,
  otherText = "",
  otherColor = "#94a3b8",
  onOtherModeChange,
  onOtherTextChange,
  onOtherColorChange,
  compact = false,
}: {
  spaces: CalendarSpace[];
  value: string;
  onChange: (spaceName: string) => void;
  disabled?: boolean;
  placeholder?: string;
  emptyLabel?: string;
  ariaLabel?: string;
  allowOther?: boolean;
  otherMode?: boolean;
  otherText?: string;
  otherColor?: string;
  onOtherModeChange?: (active: boolean) => void;
  onOtherTextChange?: (text: string) => void;
  onOtherColorChange?: (color: string) => void;
  compact?: boolean;
}) {
  const [open, setOpen] = React.useState(false);
  const [query, setQuery] = React.useState(otherMode ? "Altro" : value);
  const wrapRef = React.useRef<HTMLDivElement | null>(null);

  React.useEffect(() => {
    setQuery(otherMode ? "Altro" : value);
  }, [value, otherMode]);

  React.useEffect(() => {
    const onDocClick = (ev: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(ev.target as Node)) {
        setOpen(false);
        setQuery(otherMode ? "Altro" : value);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, [otherMode, value]);

  const trimmedQ = query.trim();
  const normQ = normalizeSpaceKey(trimmedQ);
  const showAll = !trimmedQ || (!otherMode && trimmedQ === value) || (otherMode && trimmedQ.toLowerCase() === "altro");
  const matches = React.useMemo(() => {
    if (showAll) return spaces;
    return spaces.filter(sp => {
      const nName = normalizeSpaceKey(sp.name);
      const rawLow = sp.name.toLowerCase();
      return nName.includes(normQ) || rawLow.includes(trimmedQ.toLowerCase());
    });
  }, [spaces, showAll, normQ, trimmedQ]);

  const duplicateInOther = otherMode ? findDuplicateSpace(otherText, spaces) : null;
  const selectedMeta = !otherMode ? spaces.find(s => s.name === value) : null;

  const pickSpace = (name: string) => {
    onOtherModeChange?.(false);
    onOtherTextChange?.("");
    onChange(name);
    setQuery(name);
    setOpen(false);
  };

  const pickOther = (seedText = "") => {
    onOtherModeChange?.(true);
    if (seedText) onOtherTextChange?.(seedText);
    setQuery("Altro");
    setOpen(false);
  };

  return (
    <div className={`calSpaceCombo ${compact ? "compact" : ""}`} ref={wrapRef}>
      <div className="calSpaceComboInputWrap">
        {selectedMeta && (
          <span className="calSpaceComboSwatch" style={{background: selectedMeta.color}} aria-hidden="true"/>
        )}
        <input
          type="text"
          disabled={disabled}
          value={query}
          aria-label={ariaLabel}
          placeholder={placeholder}
          onFocus={() => {
            if (!disabled) {
              setOpen(true);
              if (query === value || query === "Altro") setQuery("");
            }
          }}
          onChange={e => {
            const nextVal = e.target.value;
            setQuery(nextVal);
            setOpen(true);
            if (!nextVal.trim() && !allowOther) {
              onChange("");
            }
          }}
          onKeyDown={e => {
            if (e.key === "Escape") {
              setOpen(false);
              setQuery(otherMode ? "Altro" : value);
            } else if (e.key === "Enter" && open) {
              if (matches.length === 1) {
                e.preventDefault();
                pickSpace(matches[0].name);
              }
            }
          }}
        />
        {!disabled && (value || otherMode || query) && (
          <button
            type="button"
            className="calSpaceComboClear"
            aria-label={`Pulisci ${ariaLabel}`}
            onMouseDown={e => {
              e.preventDefault();
              pickSpace("");
            }}
          >
            ✕
          </button>
        )}
      </div>

      {open && !disabled && (
        <div className="calSpaceComboMenu" role="listbox" aria-label={`Suggerimenti ${ariaLabel}`}>
          <button
            type="button"
            className={`calSpaceComboOpt muted ${!value && !otherMode ? "selected" : ""}`}
            onMouseDown={e => {
              e.preventDefault();
              pickSpace("");
            }}
          >
            <span>{emptyLabel}</span>
          </button>

          {matches.map(sp => (
            <button
              key={sp.id}
              type="button"
              role="option"
              aria-selected={!otherMode && value === sp.name}
              className={`calSpaceComboOpt ${!otherMode && value === sp.name ? "selected" : ""}`}
              onMouseDown={e => {
                e.preventDefault();
                pickSpace(sp.name);
              }}
            >
              <span className="calSpaceComboDot" style={{background: sp.color}}/>
              <span className="calSpaceComboName">{sp.name}</span>
              <small className="calSpaceComboDom">{DOMAIN_LABELS[sp.domain]}</small>
            </button>
          ))}

          {matches.length === 0 && (
            <div className="calSpaceComboEmpty">Nessuno spazio trovato per «{trimmedQ}»</div>
          )}

          {allowOther && (
            <button
              type="button"
              className={`calSpaceComboOpt otherOpt ${otherMode ? "selected" : ""}`}
              onMouseDown={e => {
                e.preventDefault();
                const seed = trimmedQ && trimmedQ.toLowerCase() !== "altro" && matches.length === 0 ? trimmedQ : otherText;
                pickOther(seed);
              }}
            >
              <span>
                + Altro{trimmedQ && trimmedQ.toLowerCase() !== "altro" && matches.length === 0 ? `: «${trimmedQ}»` : " (specifica un altro spazio…)"}
              </span>
            </button>
          )}
        </div>
      )}

      {allowOther && otherMode && (
        <div className="calOtherSpaceBox">
          <label className="calOtherLabel">
            <span>Specifica cos'è «Altro» *</span>
            <input
              type="text"
              required
              disabled={disabled}
              value={otherText}
              aria-label="Specifica nuovo spazio Altro"
              placeholder="Es. Villa Galnica / Campo sportivo…"
              onChange={e => onOtherTextChange?.(e.target.value)}
            />
          </label>
          {duplicateInOther ? (
            <div className="calSpaceDupWarn" role="alert">
              <span>
                ⚠ Lo spazio <strong>«{otherText.trim()}»</strong> esiste già nell'elenco come{" "}
                <strong>«{duplicateInOther.name}»</strong>.
              </span>
              <button
                type="button"
                className="btn light small"
                onClick={() => pickSpace(duplicateInOther.name)}
              >
                Usa «{duplicateInOther.name}»
              </button>
            </div>
          ) : (
            otherText.trim() && (
              <div className="calOtherSaveRow">
                <small className="calOtherHint">
                  Valore valido solo per questo evento (non viene aggiunto all'elenco predefinito degli spazi).
                </small>
                <input
                  type="color"
                  value={otherColor}
                  title="Colore etichetta per questo evento"
                  onChange={e => onOtherColorChange?.(e.target.value)}
                />
              </div>
            )
          )}
        </div>
      )}
    </div>
  );
}

function eventOccursOn(ev: CalendarEvent, dayIso: string): boolean {
  if (ev.extended) {
    return ev.startDate === dayIso || ev.endDate === dayIso;
  }
  return ev.startDate <= dayIso && dayIso <= (ev.endDate || ev.startDate);
}

function extendedOverlapsRange(ev: CalendarEvent, rangeStart: string, rangeEnd: string): boolean {
  if (!ev.extended) return false;
  return ev.startDate <= rangeEnd && (ev.endDate || ev.startDate) >= rangeStart;
}

function makeEmptyDraft(dateStr: string, spaces: CalendarSpace[]): EventDraft {
  const first = spaces[0];
  return {
    title: "",
    description: "",
    startDate: dateStr,
    endDate: dateStr,
    startTime: "",
    endTime: "",
    openingTime: "",
    extended: false,
    schedule: emptySchedule(),
    space: first?.name || "",
    spaces: first?.name ? [first.name] : [],
    spaceColor: first?.color || "#e2e8f0",
    backupSpace: "",
    category: "evento",
    nature: "comunale",
    visibility: "pubblico",
    tags: [],
    domain: "manifestazioni",
    status: "confermato",
    organizer: "",
    ancRequested: false,
    ancNotes: "",
    ancNotified: false,
    ancNotifiedAt: "",
    serviceNote: "",
    internalNotes: "",
    repeatWeeks: 1,
  };
}

function buildMonthGrid(year: number, monthZero: number): Array<{date: string; day: number; inMonth: boolean; isSunday: boolean}> {
  const firstOfMonth = new Date(year, monthZero, 1);
  const startDow = (firstOfMonth.getDay() + 6) % 7; // 0 = Lun .. 6 = Dom
  const daysInMonth = new Date(year, monthZero + 1, 0).getDate();
  const prevMonthDays = new Date(year, monthZero, 0).getDate();

  const cells: Array<{date: string; day: number; inMonth: boolean; isSunday: boolean}> = [];
  for (let i = startDow - 1; i >= 0; i--) {
    const d = prevMonthDays - i;
    const prevDate = new Date(year, monthZero - 1, d);
    cells.push({
      date: isoDate(prevDate.getFullYear(), prevDate.getMonth(), d),
      day: d,
      inMonth: false,
      isSunday: prevDate.getDay() === 0,
    });
  }
  for (let d = 1; d <= daysInMonth; d++) {
    const cur = new Date(year, monthZero, d);
    cells.push({
      date: isoDate(year, monthZero, d),
      day: d,
      inMonth: true,
      isSunday: cur.getDay() === 0,
    });
  }
  const trailing = (7 - (cells.length % 7)) % 7;
  for (let d = 1; d <= trailing; d++) {
    const nextDate = new Date(year, monthZero + 1, d);
    cells.push({
      date: isoDate(nextDate.getFullYear(), nextDate.getMonth(), d),
      day: d,
      inMonth: false,
      isSunday: nextDate.getDay() === 0,
    });
  }
  return cells;
}

type CalendarSaveFailure = {
  title: string;
  cause: string;
  resolution: string;
  technicalDetail: string;
  code?: string;
};

class CalendarApiError extends Error {
  status: number;
  code?: string;
  causeText?: string;
  resolution?: string;
  technicalDetail?: string;
  holderName?: string;
  at?: string;

  constructor(
    message: string,
    meta: {
      status: number;
      code?: string;
      cause?: string;
      resolution?: string;
      technicalDetail?: string;
      holderName?: string;
      at?: string;
    }
  ) {
    super(message);
    this.name = "CalendarApiError";
    this.status = meta.status;
    this.code = meta.code;
    this.causeText = meta.cause;
    this.resolution = meta.resolution;
    this.technicalDetail = meta.technicalDetail;
    this.holderName = meta.holderName;
    this.at = meta.at;
  }
}

async function apiJson(url: string, options?: RequestInit) {
  const res = await fetch(url, options);
  const body = await res.json().catch(() => ({error: "Risposta non valida dal server locale"}));
  if (!res.ok) {
    throw new CalendarApiError(body.error || "Errore durante l'operazione sul calendario", {
      status: res.status,
      code: typeof body.code === "string" ? body.code : undefined,
      cause: typeof body.cause === "string" ? body.cause : undefined,
      resolution: typeof body.resolution === "string" ? body.resolution : undefined,
      technicalDetail: typeof body.technicalDetail === "string" ? body.technicalDetail : undefined,
      holderName: typeof body.holderName === "string" ? body.holderName : undefined,
      at: typeof body.at === "string" ? body.at : undefined,
    });
  }
  return body;
}

export function CalendarTool({
  onBack,
  backLabel = "← Home",
  onTerminateSession,
  isBeta: _isBeta = false,
  isActive = true,
  operatorProfile = null,
  onOperatorProfileSaved,
  onStateChange,
  onBusyChange,
  focusEventRequest = null,
}: {
  onBack: () => void;
  backLabel?: string;
  onTerminateSession?: () => void;
  isBeta?: boolean;
  isActive?: boolean;
  operatorProfile?: OperatorProfile | null;
  onOperatorProfileSaved?: (profile: OperatorProfile) => void;
  onStateChange?: (state: CalendarStateResponse) => void;
  onBusyChange?: (busy: boolean, label: string) => void;
  focusEventRequest?: {eventId: string; seq: number} | null;
}) {
  const now = React.useMemo(() => new Date(), []);
  const [calState, setCalState] = React.useState<CalendarStateResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState("");
  const [notice, setNoticeRaw] = React.useState("");
  const [showExportsInBanner, setShowExportsInBanner] = React.useState(false);
  const [exportedFiles, setExportedFiles] = React.useState<CalendarExportedFile[]>([]);

  const setNotice = React.useCallback((msg: string) => {
    setNoticeRaw(msg);
    setShowExportsInBanner(false);
  }, []);

  const recordExportedFiles = React.useCallback(
    (summary: string, items: Array<{filename: string; path: string; folderPath?: string}>) => {
      const nowTs = Date.now();
      const incoming: CalendarExportedFile[] = items
        .filter(it => Boolean(it.filename || it.path))
        .map((it, idx) => ({
          id: `${nowTs}-${idx}-${it.path || it.filename}`,
          filename: it.filename || (it.path ? it.path.split(/[\\/]/).pop() || it.path : "file"),
          path: it.path || "",
          folderPath: it.folderPath || (it.path ? parentDirOf(it.path) : ""),
          savedAt: nowTs + idx,
        }))
        .reverse();
      if (incoming.length > 0) {
        setExportedFiles(prev => {
          const normKey = (p: string) => p.replace(/\\/g, "/").toLowerCase();
          const incomingKeys = new Set(incoming.map(f => (f.path ? normKey(f.path) : "")).filter(Boolean));
          const kept = prev.filter(f => !f.path || !incomingKeys.has(normKey(f.path)));
          return [...incoming, ...kept].slice(0, 50);
        });
      }
      setNoticeRaw(summary);
      setShowExportsInBanner(incoming.length > 0);
    },
    []
  );
  const [syncWarning, setSyncWarning] = React.useState("");

  // Navigazione mese & vista
  const [viewMode, setViewMode] = React.useState<ViewMode>("next30");
  const [cursorYear, setCursorYear] = React.useState(now.getFullYear());
  const [cursorMonth, setCursorMonth] = React.useState(now.getMonth());
  const monthTodayCellRef = React.useRef<HTMLDivElement | null>(null);
  const monthAutoScrolledRef = React.useRef(false);

  // Filtri
  const [search, setSearch] = React.useState("");
  const [filterSpace, setFilterSpace] = React.useState("");
  const [filterSpaceGroup, setFilterSpaceGroup] = React.useState<SpaceGroupFilter>("");
  const [filterCategory, setFilterCategory] = React.useState("");
  const [filterNature, setFilterNature] = React.useState("");
  const [filterVisibility, setFilterVisibility] = React.useState("");
  const [filterStatus, setFilterStatus] = React.useState("");
  const [filterAuthor, setFilterAuthor] = React.useState("");
  const [listDateFrom, setListDateFrom] = React.useState(() => todayIso());
  const [listDateTo, setListDateTo] = React.useState("");
  const [onlyAnc, setOnlyAnc] = React.useState(false);
  const [onlyIncomplete, setOnlyIncomplete] = React.useState(false);
  const [customFilters, setCustomFilters] = React.useState<CalendarCustomQuickFilter[]>(() =>
    loadCustomQuickFilters()
  );
  const [activeCustomFilterId, setActiveCustomFilterId] = React.useState<string | null>(null);
  const [customFilterModalOpen, setCustomFilterModalOpen] = React.useState(false);
  const [editingCustomFilter, setEditingCustomFilter] =
    React.useState<CalendarCustomQuickFilter | null>(null);
  const [confirmDeleteCustomFilterId, setConfirmDeleteCustomFilterId] = React.useState<string | null>(
    null
  );
  const prevListDateRangeRef = React.useRef<{from: string; to: string} | null>(null);
  const [tagInput, setTagInput] = React.useState("");

  // Setup / Impostazioni
  const [folderInput, setFolderInput] = React.useState("");
  const [settingsOpen, setSettingsOpen] = React.useState(false);
  const [settingsTab, setSettingsTab] = React.useState<"general" | "spaces">("general");
  const [settingsNotice, setSettingsNotice] = React.useState("");
  const [downloadModalOpen, setDownloadModalOpen] = React.useState(false);
  const [cfgPrefix, setCfgPrefix] = React.useState("Calendario_Eventi");
  const [cfgAutoExport, setCfgAutoExport] = React.useState(true);
  const [cfgEntity, setCfgEntity] = React.useState("Città di Salò");
  const [cfgTitle, setCfgTitle] = React.useState("CALENDARIO EVENTI");
  const [cfgSubtitle, setCfgSubtitle] = React.useState("");
  const [cfgBanner, setCfgBanner] = React.useState("BOZZA INTERNA UFFICIO – non divulgare");
  const [cfgCentroSocialeSecondaryDir, setCfgCentroSocialeSecondaryDir] = React.useState("");
  const [cfgBibliotecaSecondaryDir, setCfgBibliotecaSecondaryDir] = React.useState("");
  const [cfgSalaProvveditoriSecondaryDir, setCfgSalaProvveditoriSecondaryDir] = React.useState("");
  const settingsOpenRef = React.useRef(false);
  settingsOpenRef.current = settingsOpen;
  const lastRefreshRef = React.useRef(0);
  const lastKnownDateRef = React.useRef(todayIso());

  // Gestione spazi
  const [spacesDraft, setSpacesDraft] = React.useState<CalendarSpace[]>([]);
  const [newSpaceName, setNewSpaceName] = React.useState("");
  const [newSpaceColor, setNewSpaceColor] = React.useState("#00e600");
  const [newSpaceDomain, setNewSpaceDomain] = React.useState<CalendarDomain>("spazi");

  // Modale Evento
  const sessionIdRef = React.useRef<string>(
    typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
      ? crypto.randomUUID()
      : `cal_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`
  );
  const [eventLocks, setEventLocks] = React.useState<Record<string, CalendarEventLock>>({});
  const editingUpdatedAtRef = React.useRef<string>("");
  const wasLockedByOtherRef = React.useRef<boolean>(false);
  const lastLockHolderNameRef = React.useRef<string>("");
  const [modalLockInfoNote, setModalLockInfoNote] = React.useState("");
  const [eventModalOpen, setEventModalOpen] = React.useState(false);
  const [eventDraft, setEventDraft] = React.useState<EventDraft>(() => makeEmptyDraft(todayIso(), []));
  const [editingAudit, setEditingAudit] = React.useState<{created_by?: EventAuditMeta | null; updated_by?: EventAuditMeta | null} | null>(null);
  const [spaceOtherMode, setSpaceOtherMode] = React.useState(false);
  const [spaceOtherText, setSpaceOtherText] = React.useState("");
  const [spaceOtherColor, setSpaceOtherColor] = React.useState("#94a3b8");
  const [organizerMode, setOrganizerMode] = React.useState<OrganizerChoice>("");
  const [organizerOtherText, setOrganizerOtherText] = React.useState("");
  const [formValidationError, setFormValidationError] = React.useState("");
  const [saveFailure, setSaveFailure] = React.useState<CalendarSaveFailure | null>(null);
  const [copiedSaveDiag, setCopiedSaveDiag] = React.useState(false);
  const [dragEventId, setDragEventId] = React.useState<string | null>(null);
  const [dragOverDate, setDragOverDate] = React.useState<string>("");

  // Vista Elenco: selezione multipla + export/cancellazione massiva
  const [selectedListIds, setSelectedListIds] = React.useState<Record<string, boolean>>({});
  const [selectedExportFormat, setSelectedExportFormat] = React.useState<ListExportFormat>("docx");

  // Time-Machine Backup & Ripristino (30 giorni)
  const [backupModalOpen, setBackupModalOpen] = React.useState(false);
  const [selectedBackupId, setSelectedBackupId] = React.useState("");
  const [backupPreviewEvents, setBackupPreviewEvents] = React.useState<CalendarTrashEventSummary[]>([]);
  const [backupPreviewLoading, setBackupPreviewLoading] = React.useState(false);

  // Modale Importazione multi-formato
  const [importModalOpen, setImportModalOpen] = React.useState(false);
  const [importFile, setImportFile] = React.useState<File | null>(null);
  const [importPreview, setImportPreview] = React.useState<CalendarImportResult | null>(null);
  const [importSelectedIds, setImportSelectedIds] = React.useState<Record<string, boolean>>({});
  const [importDateFrom, setImportDateFrom] = React.useState("");
  const [importDateTo, setImportDateTo] = React.useState("");
  const [importIncludeCancelled, setImportIncludeCancelled] = React.useState(false);
  const [importSearch, setImportSearch] = React.useState("");
  const [importDragActive, setImportDragActive] = React.useState(false);
  const importInputRef = React.useRef<HTMLInputElement | null>(null);

  const syncFormFromState = React.useCallback((st: CalendarStateResponse, force = false) => {
    if (force || !settingsOpenRef.current) {
      setFolderInput(st.config.rootDir || "");
      setCfgPrefix(st.config.filePrefix || "Calendario_Eventi");
      setCfgAutoExport(Boolean(st.config.autoExport));
      setCfgEntity(st.config.entityName || "Città di Salò");
      setCfgTitle(st.config.docTitle || "CALENDARIO EVENTI");
      setCfgSubtitle(st.config.docSubtitle || "");
      setCfgBanner(st.config.docBanner ?? "BOZZA INTERNA UFFICIO – non divulgare");
      setCfgCentroSocialeSecondaryDir(st.config.centroSocialeSecondaryDir || "");
      setCfgBibliotecaSecondaryDir(st.config.bibliotecaSecondaryDir || "");
      setCfgSalaProvveditoriSecondaryDir(st.config.salaProvveditoriSecondaryDir || "");
    }
    setSpacesDraft(st.spaces || []);
  }, []);

  const loadState = React.useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      const data = (await apiJson("/api/calendar/state")) as CalendarStateResponse;
      lastRefreshRef.current = Date.now();
      lastKnownDateRef.current = todayIso();
      setCalState(data);
      setEventLocks(data.eventLocks || {});
      syncFormFromState(data);
      const lockedItems = data.syncStatus?.locked || [];
      if (lockedItems.length > 0) {
        setSyncWarning(
          `Alcuni file SharePoint risultano aperti o bloccati e sono stati saltati senza interrompere l'app: ${lockedItems.map(x => x.filename).join(", ")}.`
        );
      } else if (data.syncStatus?.autoSynced) {
        setSyncWarning("");
      }
      const restored = data.syncStatus?.restoredSecondaryFiles || [];
      if (restored.length > 0) {
        setNotice(`Ripristinati automaticamente ${restored.length} file protetti alterati: ${restored.join(", ")}.`);
      } else if (silent && data.syncStatus?.autoSynced && data.syncStatus.reasons?.includes("external_changes")) {
        setNotice("Rilevati e sincronizzati aggiornamenti da SharePoint.");
      }
      setError("");
    } catch (err: any) {
      setError(err?.message || String(err));
    } finally {
      setLoading(false);
    }
  }, [syncFormFromState]);

  React.useEffect(() => {
    loadState(false);
  }, [loadState]);

  const effectiveOperator = operatorProfile ?? calState?.operatorProfile ?? null;
  const operatorBlocked = Boolean(effectiveOperator && !effectiveOperator.configured);

  const isCalReady = Boolean(calState?.configured && calState?.exists);
  React.useEffect(() => {
    if (!isCalReady || !isActive) return;
    const canAutoRefresh = () => !busy && !operatorBlocked && !settingsOpen && !eventModalOpen && !importModalOpen && !backupModalOpen && !downloadModalOpen;
    const onFocusOrVisible = () => {
      if (document.visibilityState === "hidden") return;
      if (!canAutoRefresh()) return;
      if (Date.now() - lastRefreshRef.current < 3000) return;
      loadState(true);
    };
    window.addEventListener("focus", onFocusOrVisible);
    document.addEventListener("visibilitychange", onFocusOrVisible);
    const timer = window.setInterval(() => {
      if (!canAutoRefresh()) return;
      if (todayIso() !== lastKnownDateRef.current || Date.now() - lastRefreshRef.current >= 55000) {
        loadState(true);
      }
    }, 60000);
    const locksTimer = window.setInterval(async () => {
      if (document.visibilityState === "hidden" || busy || operatorBlocked) return;
      try {
        const res = await apiJson("/api/calendar/locks");
        if (res && typeof res.eventLocks === "object") {
          setEventLocks(res.eventLocks || {});
        }
      } catch {
        // Ignora errori transitori di polling lock
      }
    }, 6000);
    return () => {
      window.removeEventListener("focus", onFocusOrVisible);
      document.removeEventListener("visibilitychange", onFocusOrVisible);
      window.clearInterval(timer);
      window.clearInterval(locksTimer);
    };
  }, [backupModalOpen, busy, downloadModalOpen, eventModalOpen, importModalOpen, isActive, isCalReady, loadState, operatorBlocked, settingsOpen]);

  const getOtherEventLock = React.useCallback((eventId: string): CalendarEventLock | null => {
    if (!eventId) return null;
    const lock = eventLocks[eventId];
    if (!lock) return null;
    if (lock.sessionId && lock.sessionId === sessionIdRef.current) return null;
    return lock;
  }, [eventLocks]);

  const activeModalLock = eventModalOpen && eventDraft.id ? getOtherEventLock(eventDraft.id) : null;
  const canEditEvent = Boolean(calState?.writable) && !activeModalLock;

  React.useEffect(() => {
    if (calState) onStateChange?.(calState);
  }, [calState, onStateChange]);

  React.useEffect(() => {
    onBusyChange?.(busy, busy ? "Elaborazione Calendario in corso…" : "");
  }, [busy, onBusyChange]);

  React.useEffect(() => {
    return () => {
      onBusyChange?.(false, "");
    };
  }, [onBusyChange]);

  React.useEffect(() => {
    const valid = new Set((calState?.events || []).map(e => e.id));
    setSelectedListIds(prev => {
      const next: Record<string, boolean> = {};
      let changed = false;
      for (const [id, checked] of Object.entries(prev)) {
        if (checked && valid.has(id)) next[id] = true;
        else if (checked) changed = true;
      }
      return changed ? next : prev;
    });
  }, [calState?.events]);

  const summarizeExport = (exportResult: any): string => {
    if (!exportResult) return "";
    const written = exportResult.written || [];
    const locked = exportResult.locked || [];
    const restored = exportResult.restoredSecondaryFiles || [];
    if (locked.length > 0) {
      const lockedNames = locked.map((x: any) => x.filename).join(", ");
      setSyncWarning(`Alcuni file SharePoint risultano aperti o bloccati e sono stati saltati senza interrompere l'app: ${lockedNames}.`);
    } else {
      setSyncWarning("");
    }
    const extra = restored.length > 0 ? ` Ripristinati file protetti: ${restored.join(", ")}.` : "";
    if (locked.length > 0) {
      const lockedNames = locked.map((x: any) => x.filename).join(", ");
      return ` File aggiornati: ${written.length}. File saltati perché aperti altrove: ${lockedNames}.${extra}`;
    }
    if (written.length > 0) {
      return ` Aggiornati su SharePoint: ${written.join(", ")}.${extra}`;
    }
    return extra;
  };

  const handleBrowseTargetFolder = async (currentPath: string, setter: (nextPath: string) => void) => {
    const bridge = (window as any).pdfSuiteDesktop;
    if (bridge?.selectFolder) {
      const res = await bridge.selectFolder(currentPath || "");
      if (!res?.cancelled && res?.path) {
        setter(res.path);
        setError("");
      }
      return;
    }
    setNotice("In modalità browser incolla il percorso locale della cartella SharePoint sincronizzata (es. C:\\Users\\...\\Comune di Salò\\Calendario).");
  };

  const handleBrowseFolder = async () => {
    await handleBrowseTargetFolder(folderInput, setFolderInput);
  };

  const handleOpenFolderInExplorer = async () => {
    const bridge = (window as any).pdfSuiteDesktop;
    if (bridge?.openFolder && calState?.config.rootDir) {
      await bridge.openFolder(calState.config.rootDir);
    }
  };

  const handleSaveConfig = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    const targetDir = folderInput.trim();
    if (!targetDir) {
      setError("Inserisci o seleziona la cartella SharePoint del calendario.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const next = (await apiJson("/api/calendar/config", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
          rootDir: targetDir,
          filePrefix: cfgPrefix,
          autoExport: cfgAutoExport,
          entityName: cfgEntity,
          docTitle: cfgTitle,
          docSubtitle: cfgSubtitle,
          docBanner: cfgBanner,
          centroSocialeSecondaryDir: cfgCentroSocialeSecondaryDir.trim(),
          bibliotecaSecondaryDir: cfgBibliotecaSecondaryDir.trim(),
          salaProvveditoriSecondaryDir: cfgSalaProvveditoriSecondaryDir.trim(),
        }),
      })) as CalendarStateResponse;
      setCalState(next);
      syncFormFromState(next, true);
      setSettingsOpen(false);
      setNotice(
        next.writable
          ? `Cartella collegata. Dati JSON in _dati_calendario/ e file export (inclusi report sale) pronti in ${next.config.rootDir}.`
          : "Cartella collegata in sola lettura (secondo i permessi SharePoint del tuo account)."
      );
    } catch (err: any) {
      setError(err?.message || String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleDisconnectFolder = async () => {
    if (!window.confirm("Scollegare questa cartella SharePoint da questo PC? Nessun file su SharePoint verrà eliminato.")) return;
    setBusy(true);
    try {
      const next = (await apiJson("/api/calendar/config", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({rootDir: ""}),
      })) as CalendarStateResponse;
      setCalState(next);
      syncFormFromState(next, true);
      setSettingsOpen(false);
      setNotice("Cartella scollegata da questo PC.");
    } catch (err: any) {
      setError(err?.message || String(err));
    } finally {
      setBusy(false);
    }
  };

  const handlePublishExports = async () => {
    setBusy(true);
    setError("");
    setSettingsNotice("");
    try {
      const res = await apiJson("/api/calendar/export", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({}),
      });
      setCalState(res.state);
      const locked = res.exportResult?.locked || [];
      const written = res.exportResult?.written || [];
      const restored = res.exportResult?.restoredSecondaryFiles || [];
      if (locked.length > 0) {
        setSyncWarning(
          `Alcuni file sono aperti altrove e sono stati saltati senza interrompere l'app: ${locked.map((x: any) => `${x.filename} (${x.reason})`).join("; ")}`
        );
      } else {
        setSyncWarning("");
      }
      if (written.length > 0 || restored.length > 0) {
        const restoredMsg = restored.length > 0 ? ` Ripristinati file protetti: ${restored.join(", ")}.` : "";
        const msg = `Aggiornati in SharePoint: ${written.join(", ")}.${restoredMsg}`;
        setNotice(msg);
        setSettingsNotice(msg);
      } else if (locked.length === 0) {
        const msg = "Esportazioni SharePoint già aggiornate.";
        setNotice(msg);
        setSettingsNotice(msg);
      }
    } catch (err: any) {
      setError(err?.message || String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleRefreshCalendarFromSharePoint = async () => {
    setBusy(true);
    setError("");
    setSettingsNotice("");
    try {
      const res = await apiJson("/api/calendar/refresh", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({}),
      });
      lastRefreshRef.current = Date.now();
      lastKnownDateRef.current = todayIso();
      if (res.state) {
        setCalState(res.state);
        syncFormFromState(res.state, true);
      }
      const lockedItems = res.state?.syncStatus?.locked || [];
      if (lockedItems.length > 0) {
        setSyncWarning(
          `Alcuni file SharePoint risultano aperti o bloccati e sono stati saltati senza interrompere l'app: ${lockedItems.map((x: any) => x.filename).join(", ")}.`
        );
      } else if (res.state?.syncStatus?.autoSynced) {
        setSyncWarning("");
      }
      const count = Number(res.eventCount ?? res.state?.events?.length ?? 0);
      const msg = res.externalChangesDetected
        ? `Calendario aggiornato da SharePoint: rilevate e caricate modifiche dei colleghi (${count} eventi totali).`
        : `Calendario riallineato da SharePoint (${count} eventi caricati).`;
      setNotice(msg);
      setSettingsNotice(msg);
    } catch (err: any) {
      setError(err?.message || String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleNormalizeAllTexts = async () => {
    if (!calState?.writable) return;
    setBusy(true);
    setError("");
    try {
      const res = await apiJson("/api/calendar/events/normalize-texts", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({}),
      });
      setCalState(res.state);
      const count = res.updatedCount || 0;
      setNotice(
        (count > 0
          ? `Regolarizzati maiuscole, spazi e campi su ${count} ${count === 1 ? "evento" : "eventi"}.`
          : "Tutti i testi risultano già uniformi.")
        + summarizeExport(res.exportResult)
      );
    } catch (err: any) {
      setError(err?.message || String(err));
    } finally {
      setBusy(false);
    }
  };

  const releaseLockQuietly = React.useCallback((eventId: string) => {
    if (!eventId) return;
    fetch("/api/calendar/locks/release", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({eventId, sessionId: sessionIdRef.current}),
    })
      .then(r => r.json().catch(() => null))
      .then(res => {
        if (res && typeof res.eventLocks === "object") {
          setEventLocks(res.eventLocks || {});
        }
      })
      .catch(() => {});
  }, []);

  const closeEventModal = React.useCallback(() => {
    const idToRelease = eventDraft.id;
    setEventModalOpen(false);
    setSaveFailure(null);
    setCopiedSaveDiag(false);
    wasLockedByOtherRef.current = false;
    lastLockHolderNameRef.current = "";
    setModalLockInfoNote("");
    if (idToRelease) releaseLockQuietly(idToRelease);
  }, [eventDraft.id, releaseLockQuietly]);

  const applyEventToDraft = React.useCallback((ev: CalendarEvent) => {
    const allSpaces = calState?.spaces || [];
    const evRooms = getEventRooms(ev);
    const knownRooms = evRooms.filter(r => allSpaces.some(s => s.name === r));
    const unknownRooms = evRooms.filter(r => !allSpaces.some(s => s.name === r));
    const knownSpace = unknownRooms.length === 0;
    const parsedOrg = parseOrganizerChoice(ev.organizer || "");
    editingUpdatedAtRef.current = ev.updatedAt || "";
    setEditingAudit({
      created_by: ev.created_by ?? null,
      updated_by: ev.updated_by ?? null,
    });
    setEventDraft({
      id: ev.id,
      title: ev.title,
      description: ev.description,
      startDate: ev.startDate,
      endDate: ev.endDate,
      startTime: ev.startTime,
      endTime: ev.endTime,
      openingTime: ev.openingTime,
      extended: Boolean(ev.extended),
      schedule: ev.schedule ? {
        weekday: {...(ev.schedule.weekday || {start: "", end: ""})},
        saturday: {...(ev.schedule.saturday || {start: "", end: ""})},
        holiday: {...(ev.schedule.holiday || {start: "", end: ""})},
        exceptions: ev.schedule.exceptions || "",
      } : emptySchedule(),
      space: ev.space,
      spaces: knownRooms,
      spaceColor: ev.spaceColor,
      backupSpace: ev.backupSpace,
      category: ev.category,
      nature: ev.nature || "comunale",
      visibility: ev.visibility || "pubblico",
      tags: Array.isArray(ev.tags) ? [...ev.tags] : [],
      domain: ev.domain,
      status: ev.status,
      organizer: ev.organizer,
      ancRequested: Boolean(ev.ancRequested || (ev.serviceNote && ev.serviceNote.toLowerCase().includes("anc"))),
      ancNotes: ev.ancNotes || (ev.serviceNote && ev.serviceNote.toUpperCase() !== "ANC" ? ev.serviceNote : ""),
      ancNotified: Boolean(ev.ancNotified),
      ancNotifiedAt: ev.ancNotifiedAt || "",
      serviceNote: ev.serviceNote,
      internalNotes: ev.internalNotes,
      repeatWeeks: 1,
    });
    setSpaceOtherMode(!knownSpace && unknownRooms.length > 0);
    setSpaceOtherText(!knownSpace ? unknownRooms[0] : "");
    setSpaceOtherColor(ev.spaceColor || "#94a3b8");
    setOrganizerMode(parsedOrg.mode);
    setOrganizerOtherText(parsedOrg.other);
  }, [calState?.spaces]);

  const openNewEvent = (dateStr?: string) => {
    if (!calState?.writable || operatorBlocked) return;
    const baseDate = dateStr || isoDate(cursorYear, cursorMonth, 1);
    editingUpdatedAtRef.current = "";
    wasLockedByOtherRef.current = false;
    lastLockHolderNameRef.current = "";
    setModalLockInfoNote("");
    setEventDraft(makeEmptyDraft(baseDate, calState.spaces));
    setEditingAudit(null);
    setSpaceOtherMode(false);
    setSpaceOtherText("");
    setSpaceOtherColor("#94a3b8");
    setOrganizerMode("");
    setOrganizerOtherText("");
    setFormValidationError("");
    setSaveFailure(null);
    setCopiedSaveDiag(false);
    setTagInput("");
    setEventModalOpen(true);
  };

  const openEditEvent = (ev: CalendarEvent) => {
    const existingLock = getOtherEventLock(ev.id);
    wasLockedByOtherRef.current = Boolean(existingLock);
    lastLockHolderNameRef.current = existingLock?.holderName || "";
    setModalLockInfoNote("");
    applyEventToDraft(ev);
    setFormValidationError("");
    setSaveFailure(null);
    setCopiedSaveDiag(false);
    setEventModalOpen(true);
    if (calState?.writable && !operatorBlocked) {
      apiJson("/api/calendar/locks/acquire", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({eventId: ev.id, sessionId: sessionIdRef.current}),
      })
        .then(res => {
          if (res && typeof res.eventLocks === "object") {
            setEventLocks(res.eventLocks || {});
          }
          if (res?.lockedByOther && res?.lock) {
            wasLockedByOtherRef.current = true;
            lastLockHolderNameRef.current = res.lock.holderName || "";
          }
        })
        .catch(() => {});
    }
  };

  React.useEffect(() => {
    if (!eventModalOpen || !eventDraft.id || !calState?.writable) return;
    const evId = eventDraft.id;
    if (activeModalLock) {
      wasLockedByOtherRef.current = true;
      lastLockHolderNameRef.current = activeModalLock.holderName;
      return;
    }
    if (wasLockedByOtherRef.current) {
      wasLockedByOtherRef.current = false;
      const prevHolder = lastLockHolderNameRef.current || "Il collega";
      lastLockHolderNameRef.current = "";
      (async () => {
        try {
          const data = (await apiJson("/api/calendar/state")) as CalendarStateResponse;
          setCalState(data);
          setEventLocks(data.eventLocks || {});
          const fresh = (data.events || []).find(x => x.id === evId);
          if (fresh) applyEventToDraft(fresh);
          const acq = await apiJson("/api/calendar/locks/acquire", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({eventId: evId, sessionId: sessionIdRef.current}),
          });
          if (acq && typeof acq.eventLocks === "object") {
            setEventLocks(acq.eventLocks || {});
          }
          if (!acq?.lockedByOther) {
            setModalLockInfoNote(`${prevHolder} ha terminato: evento aggiornato.`);
          }
        } catch {
          // Ignora errori transitori
        }
      })();
      return;
    }
    const hb = window.setInterval(() => {
      apiJson("/api/calendar/locks/acquire", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({eventId: evId, sessionId: sessionIdRef.current}),
      })
        .then(res => {
          if (res && typeof res.eventLocks === "object") {
            setEventLocks(res.eventLocks || {});
          }
        })
        .catch(() => {});
    }, 18000);
    return () => window.clearInterval(hb);
  }, [activeModalLock, applyEventToDraft, calState?.writable, eventDraft.id, eventModalOpen]);

  const openEditEventRef = React.useRef(openEditEvent);
  openEditEventRef.current = openEditEvent;
  const lastHandledFocusSeqRef = React.useRef(0);
  React.useEffect(() => {
    if (!focusEventRequest || focusEventRequest.seq <= lastHandledFocusSeqRef.current) return;
    const target = (calState?.events || []).find(ev => ev.id === focusEventRequest.eventId);
    if (!target) return;
    lastHandledFocusSeqRef.current = focusEventRequest.seq;
    openEditEventRef.current(target);
  }, [calState?.events, focusEventRequest]);

  const handleSpacesSelectInForm = (nextSpaces: string[]) => {
    const first = nextSpaces[0] || "";
    const match = (calState?.spaces || []).find(s => s.name === first);
    setEventDraft(prev => ({
      ...prev,
      spaces: nextSpaces,
      space: nextSpaces.length > 1 ? nextSpaces.join(", ") : first,
      spaceColor: match?.color || "#e2e8f0",
      domain: match?.domain || prev.domain,
    }));
  };

  const executeSaveEvent = async () => {
    if (!calState?.writable || operatorBlocked) {
      setSaveFailure({
        title: "L'evento NON è stato salvato",
        cause: operatorBlocked
          ? "Profilo operatore locale non configurato."
          : "Cartella SharePoint in sola lettura o non raggiungibile.",
        resolution: operatorBlocked
          ? "Configura il Profilo Operatore e poi clicca «Riprova salvataggio»."
          : "Verifica i permessi di scrittura sulla cartella SharePoint e la connessione OneDrive, poi clicca «Riprova salvataggio».",
        technicalDetail: operatorBlocked ? "OPERATOR_PROFILE_MISSING" : "FOLDER_READONLY_OR_UNREACHABLE",
        code: operatorBlocked ? "OPERATOR_MISSING" : "PERMISSION_DENIED",
      });
      return;
    }

    const combinedSpaces = [...eventDraft.spaces];
    let finalSpaceColor = eventDraft.spaceColor;

    if (spaceOtherMode) {
      const cleanOther = spaceOtherText.trim();
      if (!cleanOther) {
        setSaveFailure(null);
        setFormValidationError("Hai scelto «Altro» per lo spazio: specifica il nome dello spazio.");
        return;
      }
      const dup = findDuplicateSpace(cleanOther, calState.spaces);
      if (dup) {
        setSaveFailure(null);
        setFormValidationError(`Lo spazio «${cleanOther}» esiste già nell'elenco come «${dup.name}». Seleziona quello esistente.`);
        return;
      }
      if (!combinedSpaces.some(s => s.trim().toLocaleLowerCase("it") === cleanOther.toLocaleLowerCase("it"))) {
        combinedSpaces.push(cleanOther);
      }
      if (combinedSpaces.length === 1) {
        finalSpaceColor = spaceOtherColor;
      }
    }

    const finalSpace = combinedSpaces.length > 1 ? combinedSpaces.join(", ") : (combinedSpaces[0] || "");

    const finalOrganizer =
      organizerMode === "Comune"
        ? "Comune"
        : organizerMode === "Fondazione"
          ? "Fondazione"
          : organizerMode === "Altro"
            ? organizerOtherText.trim()
            : "";

    if (organizerMode === "Altro" && !finalOrganizer && eventDraft.status === "confermato") {
      setSaveFailure(null);
      setFormValidationError("Hai scelto «Altro» come organizzatore: specifica chi organizza l'evento.");
      return;
    }

    const finalEndDate = eventDraft.endDate && eventDraft.endDate >= eventDraft.startDate ? eventDraft.endDate : eventDraft.startDate;
    const candidateEvent = {
      ...eventDraft,
      space: finalSpace,
      spaces: combinedSpaces.length > 1 ? combinedSpaces : undefined,
      spaceColor: finalSpaceColor,
      organizer: finalOrganizer,
      endDate: finalEndDate,
    };

    const missing = computeEventMissingFields(candidateEvent);
    if (missing.length > 0) {
      const stLbl = (STATUS_LABELS[eventDraft.status] || eventDraft.status).toLowerCase();
      setSaveFailure(null);
      setFormValidationError(`Compila i campi obbligatori per un evento ${stLbl}: ${missing.join(", ")}.`);
      return;
    }

    setFormValidationError("");
    setSaveFailure(null);
    setCopiedSaveDiag(false);
    setBusy(true);
    setError("");
    try {
      const payload: any = {
        event: candidateEvent,
        repeatWeeks: eventDraft.id ? 1 : Math.max(1, Number(eventDraft.repeatWeeks) || 1),
        validateRequired: true,
        expectedUpdatedAt: eventDraft.id ? editingUpdatedAtRef.current : undefined,
        sessionId: sessionIdRef.current,
      };
      const res = await apiJson("/api/calendar/events", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify(payload),
      });
      const savedList = Array.isArray(res?.saved) ? res.saved : [];
      if (savedList.length === 0 || !savedList[0]?.id) {
        throw new CalendarApiError("Verifica salvataggio fallita: il server non ha restituito la conferma dell'evento salvato.", {
          status: 500,
          code: "VERIFY_EMPTY_RESPONSE",
          cause: "La risposta del server non contiene la conferma di avvenuta scrittura del file evento.",
          resolution: "Attendi qualche secondo e clicca «Riprova salvataggio».",
          technicalDetail: "VERIFY_EMPTY_RESPONSE: /api/calendar/events returned empty saved array",
        });
      }
      setCalState(res.state);
      setEventLocks(res.state?.eventLocks || {});
      setSpacesDraft(res.state.spaces);
      closeEventModal();
      const savedCount = savedList.length;
      setNotice(
        (eventDraft.id
          ? `Evento «${eventDraft.title}» aggiornato e verificato.`
          : savedCount > 1
            ? `Creati e verificati ${savedCount} eventi ricorrenti «${eventDraft.title}».`
            : `Evento «${eventDraft.title}» aggiunto al calendario e verificato.`)
        + summarizeExport(res.exportResult)
      );
    } catch (err: any) {
      const isApiErr = err instanceof CalendarApiError;
      const rawMsg = err?.message || String(err);
      const isNetwork = !isApiErr && /failed to fetch|networkerror|load failed|fetch/i.test(rawMsg);
      setSaveFailure({
        title: "L'evento NON è stato salvato",
        cause:
          (isApiErr && err.causeText)
            ? err.causeText
            : isNetwork
              ? "Connessione al server locale interrotta o cartella SharePoint momentaneamente non raggiungibile."
              : rawMsg,
        resolution:
          (isApiErr && err.resolution)
            ? err.resolution
            : isNetwork
              ? "Verifica che l'app sia attiva e che OneDrive/rete funzionino, poi clicca «Riprova salvataggio»."
              : "Controlla i dati inseriti e clicca «Riprova salvataggio». I dati inseriti nel modulo non sono andati persi.",
        technicalDetail:
          (isApiErr && err.technicalDetail)
            ? err.technicalDetail
            : `${isApiErr ? `HTTP ${err.status} ${err.code || ""}` : "CLIENT_ERROR"}: ${rawMsg}`,
        code: isApiErr ? err.code : isNetwork ? "NETWORK_ERROR" : "CLIENT_ERROR",
      });
    } finally {
      setBusy(false);
    }
  };

  const handleSaveEvent = async (e: React.FormEvent) => {
    e.preventDefault();
    await executeSaveEvent();
  };

  const handleReloadConflictedEvent = async () => {
    if (!eventDraft.id) return;
    setBusy(true);
    try {
      const data = (await apiJson("/api/calendar/state")) as CalendarStateResponse;
      setCalState(data);
      setEventLocks(data.eventLocks || {});
      const fresh = (data.events || []).find(ev => ev.id === eventDraft.id);
      if (fresh) {
        applyEventToDraft(fresh);
        setSaveFailure(null);
        setFormValidationError("");
        setModalLockInfoNote("Versione aggiornata caricata: puoi riapplicare la tua modifica e salvare.");
      } else {
        setSaveFailure({
          title: "Evento non più trovato",
          cause: "L'evento risulta eliminato o spostato su SharePoint da un altro utente.",
          resolution: "Chiudi il modulo per aggiornare l'elenco oppure salva come nuovo evento.",
          technicalDetail: `EVENT_NOT_FOUND_ON_RELOAD: id=${eventDraft.id}`,
          code: "NOT_FOUND",
        });
      }
    } catch (err: any) {
      setSaveFailure({
        title: "Impossibile ricaricare l'evento",
        cause: err?.message || String(err),
        resolution: "Verifica la connessione/OneDrive e riprova.",
        technicalDetail: `RELOAD_ERROR: ${err?.message || String(err)}`,
        code: "RELOAD_ERROR",
      });
    } finally {
      setBusy(false);
    }
  };

  const handleCopySaveDiagnostic = async () => {
    if (!saveFailure) return;
    const text = [
      saveFailure.title,
      `Codice: ${saveFailure.code || "N/D"}`,
      `Causa: ${saveFailure.cause}`,
      `Soluzione: ${saveFailure.resolution}`,
      `Dettaglio tecnico: ${saveFailure.technicalDetail}`,
    ].join("\n");
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(text);
        setCopiedSaveDiag(true);
        window.setTimeout(() => setCopiedSaveDiag(false), 2500);
      }
    } catch {
      // Clipboard non disponibile
    }
  };

  const handleMarkAncNotified = async (eventId: string, label: string, notified = true) => {
    if (!eventId || !calState?.writable) return;
    setBusy(true);
    setError("");
    try {
      const res = await apiJson("/api/calendar/events/anc-notified", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({id: eventId, notified, sessionId: sessionIdRef.current}),
      });
      setCalState(res.state);
      setEventLocks(res.state?.eventLocks || {});
      setNotice(
        notified
          ? `Richiesta ANC per «${label}» segnata come notificata.`
          : `Richiesta ANC per «${label}» rimessa tra quelle da notificare.`
      );
    } catch (err: any) {
      setError(err?.message || String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteEventById = async (eventId: string, label: string) => {
    if (!eventId || !calState?.writable) return;
    if (!window.confirm(`Eliminare l'evento «${label}» dal calendario condiviso?`)) return;
    setBusy(true);
    setError("");
    try {
      const res = await apiJson("/api/calendar/events/delete", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
          id: eventId,
          expectedUpdatedAt: eventDraft.id === eventId ? editingUpdatedAtRef.current : undefined,
          sessionId: sessionIdRef.current,
        }),
      });
      setCalState(res.state);
      setEventLocks(res.state?.eventLocks || {});
      closeEventModal();
      setNotice(`Evento «${label}» eliminato.` + summarizeExport(res.exportResult));
    } catch (err: any) {
      setError(err?.message || String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteEvent = async () => {
    if (!eventDraft.id) return;
    await handleDeleteEventById(eventDraft.id, eventDraft.title);
  };

  const handleCleanupDuplicates = async () => {
    if (!calState?.writable) return;
    if (!window.confirm("Unire ed eliminare automaticamente tutti gli eventi duplicati rilevati? Per ogni coppia verrà mantenuta la versione più completa.")) return;
    setBusy(true);
    setError("");
    try {
      const res = await apiJson("/api/calendar/events/cleanup-duplicates", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({}),
      });
      setCalState(res.state);
      const removed = res.cleanupResult?.removedCount || 0;
      setNotice(
        (removed > 0
          ? `Rimossi ${removed} ${removed === 1 ? "doppione" : "doppioni"} dal calendario.`
          : "Nessun doppione da rimuovere.")
        + summarizeExport(res.exportResult)
      );
    } catch (err: any) {
      setError(err?.message || String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleClearAllEvents = async () => {
    if (!calState?.writable) return;
    const confirmed = window.confirm(
      "Eliminare TUTTI gli eventi attivi dal calendario condiviso?\n\n" +
      "• Prima della cancellazione verrà salvato un backup completo su SharePoint (_dati_calendario/_backup_eventi/) con data e ora esatta, ripristinabile entro 30 giorni dalla «Cronologia backup».\n" +
      "• I file della finestra 6 mesi, l'anno corrente, i report sale e le cartelle opzionali verranno aggiornati/svuotati.\n" +
      "• Gli archivi storici degli anni passati resteranno intatti."
    );
    if (!confirmed) return;
    setBusy(true);
    setError("");
    try {
      const res = await apiJson("/api/calendar/events/clear", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({}),
      });
      setCalState(res.state);
      setSelectedListIds({});
      setSettingsOpen(false);
      const locked = res.clearResult?.locked || [];
      if (locked.length > 0) {
        setSyncWarning(
          `Alcuni file non sono stati rimossi perché aperti o bloccati: ${locked.map((x: any) => x.filename).join(", ")}.`
        );
      } else {
        setSyncWarning("");
      }
      const backupStamp = res.clearResult?.backup?.createdAt
        ? ` Backup salvato su SharePoint (${formatDateTimeIt(res.clearResult.backup.createdAt)}), ripristinabile entro 30 giorni.`
        : "";
      setNotice(`Calendario svuotato (${res.removedCount || 0} eventi rimossi).${backupStamp}`);
    } catch (err: any) {
      setError(err?.message || String(err));
    } finally {
      setBusy(false);
    }
  };

  const loadBackupPreview = React.useCallback(async (snap: CalendarTrashSnapshot | undefined) => {
    if (!snap) {
      setBackupPreviewEvents([]);
      return;
    }
    setBackupPreviewEvents(snap.eventsSummary || []);
    setBackupPreviewLoading(true);
    try {
      const res = await apiJson(`/api/calendar/trash/preview?id=${encodeURIComponent(snap.id)}`);
      if (Array.isArray(res?.events)) {
        setBackupPreviewEvents(res.events);
      }
    } catch {
      // Mantiene il riepilogo locale del manifest se il dettaglio non è disponibile
    } finally {
      setBackupPreviewLoading(false);
    }
  }, []);

  const openBackupModal = () => {
    const snaps = calState?.trash || [];
    const first = snaps[0];
    setSelectedBackupId(first?.id || "");
    setBackupModalOpen(true);
    if (first) {
      void loadBackupPreview(first);
    } else {
      setBackupPreviewEvents([]);
    }
  };

  const handleSelectBackupSnapshot = (snap: CalendarTrashSnapshot) => {
    setSelectedBackupId(snap.id);
    void loadBackupPreview(snap);
  };

  const handleRestoreBackup = async (snap: CalendarTrashSnapshot) => {
    if (!calState?.writable) return;
    if (!window.confirm(`Ripristinare ${snap.eventCount} eventi dal backup del ${formatDateTimeIt(snap.createdAt)} e ri-sincronizzare tutti i report SharePoint?`)) {
      return;
    }
    setBusy(true);
    setError("");
    try {
      const res = await apiJson("/api/calendar/trash/restore", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({id: snap.id}),
      });
      setCalState(res.state);
      const r = res.result || {};
      setBackupModalOpen(false);
      setNotice(
        `Ripristinati ${r.restoredCount || 0} eventi dal backup del ${formatDateTimeIt(snap.createdAt)}` +
        (r.skippedCount ? ` (${r.skippedCount} già presenti saltati)` : "") +
        "." +
        summarizeExport(res.exportResult)
      );
    } catch (err: any) {
      setError(err?.message || String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteBackup = async (snap: CalendarTrashSnapshot) => {
    if (!calState?.writable) return;
    if (!window.confirm(
      `ATTENZIONE: operazione IRREVERSIBILE.\n\nEliminare definitivamente il backup del ${formatDateTimeIt(snap.createdAt)} (${snap.eventCount} eventi)? Non sarà più possibile recuperarlo.`
    )) {
      return;
    }
    setBusy(true);
    setError("");
    try {
      const res = await apiJson("/api/calendar/trash/delete", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({id: snap.id}),
      });
      setCalState(res.state);
      const remaining: CalendarTrashSnapshot[] = res.state?.trash || [];
      const nextSnap = remaining[0];
      setSelectedBackupId(nextSnap?.id || "");
      if (nextSnap) void loadBackupPreview(nextSnap);
      else setBackupPreviewEvents([]);
      setNotice(`Backup del ${formatDateTimeIt(snap.createdAt)} eliminato definitivamente.`);
    } catch (err: any) {
      setError(err?.message || String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteAllBackups = async () => {
    if (!calState?.writable) return;
    if (!window.confirm(
      "ATTENZIONE: operazione IRREVERSIBILE.\n\nEliminare definitivamente TUTTI i backup salvati su SharePoint? Gli eventi non potranno più essere ripristinati."
    )) {
      return;
    }
    setBusy(true);
    setError("");
    try {
      const res = await apiJson("/api/calendar/trash/delete-all", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({}),
      });
      setCalState(res.state);
      setSelectedBackupId("");
      setBackupPreviewEvents([]);
      setNotice(`Eliminati definitivamente ${res.result?.deletedCount || 0} backup.`);
    } catch (err: any) {
      setError(err?.message || String(err));
    } finally {
      setBusy(false);
    }
  };

  const activeCustomFilter = React.useMemo(
    () => customFilters.find(f => f.id === activeCustomFilterId) || null,
    [customFilters, activeCustomFilterId]
  );

  const deactivateCustomFilter = React.useCallback(() => {
    setActiveCustomFilterId(null);
    if (prevListDateRangeRef.current) {
      setListDateFrom(prevListDateRangeRef.current.from);
      setListDateTo(prevListDateRangeRef.current.to);
      prevListDateRangeRef.current = null;
    }
  }, []);

  const activateCustomFilter = React.useCallback(
    (filter: CalendarCustomQuickFilter) => {
      if (activeCustomFilterId === filter.id) {
        deactivateCustomFilter();
        return;
      }
      if (!activeCustomFilterId) {
        prevListDateRangeRef.current = {from: listDateFrom, to: listDateTo};
      }
      setFilterSpace("");
      setFilterSpaceGroup("");
      setFilterCategory("");
      setFilterNature("");
      setFilterVisibility("");
      setFilterStatus("");
      setFilterAuthor("");
      setOnlyAnc(false);
      setOnlyIncomplete(false);
      const range = resolveCustomFilterDateRange(filter, todayIso());
      setListDateFrom(range.from);
      setListDateTo(range.to);
      setActiveCustomFilterId(filter.id);
      setConfirmDeleteCustomFilterId(null);
    },
    [activeCustomFilterId, deactivateCustomFilter, listDateFrom, listDateTo]
  );

  const handleSaveCustomFilter = React.useCallback(
    (draft: CalendarCustomQuickFilterDraft) => {
      const nowIso = new Date().toISOString();
      const targetId = draft.id || `cf_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`;
      const isEditing = Boolean(draft.id && customFilters.some(f => f.id === draft.id));
      if (!isEditing && customFilters.length >= MAX_CUSTOM_QUICK_FILTERS) {
        setError(`Limite massimo di ${MAX_CUSTOM_QUICK_FILTERS} filtri personalizzati raggiunto.`);
        setCustomFilterModalOpen(false);
        return;
      }
      const nextFilter: CalendarCustomQuickFilter = {
        id: targetId,
        name: draft.name.trim(),
        spaces: [...draft.spaces],
        categories: [...draft.categories],
        natures: [...draft.natures],
        visibilities: [...draft.visibilities],
        statuses: [...draft.statuses],
        authors: [...draft.authors],
        tags: [...draft.tags],
        onlyAnc: Boolean(draft.onlyAnc),
        onlyIncomplete: Boolean(draft.onlyIncomplete),
        datePreset: draft.datePreset,
        dateFrom: draft.dateFrom || "",
        dateTo: draft.dateTo || "",
        createdAt: isEditing
          ? customFilters.find(f => f.id === targetId)?.createdAt || nowIso
          : nowIso,
        updatedAt: nowIso,
      };
      const updated = isEditing
        ? customFilters.map(f => (f.id === targetId ? nextFilter : f))
        : [...customFilters, nextFilter].slice(0, MAX_CUSTOM_QUICK_FILTERS);
      setCustomFilters(updated);
      saveCustomQuickFilters(updated);
      if (activeCustomFilterId === targetId) {
        const range = resolveCustomFilterDateRange(nextFilter, todayIso());
        setListDateFrom(range.from);
        setListDateTo(range.to);
      }
      setCustomFilterModalOpen(false);
      setEditingCustomFilter(null);
      setNotice(
        isEditing
          ? `Filtro rapido «${nextFilter.name}» aggiornato (solo in locale).`
          : `Filtro rapido «${nextFilter.name}» salvato (solo in locale).`
      );
    },
    [activeCustomFilterId, customFilters, setNotice]
  );

  const handleDeleteCustomFilter = React.useCallback(
    (id: string) => {
      const target = customFilters.find(f => f.id === id);
      const next = customFilters.filter(f => f.id !== id);
      setCustomFilters(next);
      saveCustomQuickFilters(next);
      setConfirmDeleteCustomFilterId(null);
      if (activeCustomFilterId === id) {
        deactivateCustomFilter();
      }
      if (target) {
        setNotice(`Filtro rapido «${target.name}» eliminato.`);
      }
    },
    [activeCustomFilterId, customFilters, deactivateCustomFilter, setNotice]
  );

  const handleExportSelected = async (
    ids: string[],
    formatOverride?: ListExportFormat,
    customFilterName?: string
  ) => {
    if (ids.length === 0) return;
    const fmt = formatOverride || selectedExportFormat;
    setBusy(true);
    setError("");
    try {
      const res = await fetch("/api/calendar/events/export-selected", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({ids, format: fmt, filterName: customFilterName || ""}),
      });
      if (!res.ok) {
        const errBody = await res.json().catch(() => ({error: "Esportazione non riuscita"}));
        throw new Error(errBody.error || "Esportazione non riuscita");
      }
      const blob = await res.blob();
      const prefix = calState?.config.filePrefix || "Calendario_Eventi";
      const filename = customFilterName
        ? `${prefix}_${sanitizeCustomFilterFilenameSlug(customFilterName)}.${fmt}`
        : `${prefix}_selezione.${fmt}`;
      const saveRes = await saveBlobWithFeedback(blob, filename, {
        title: "Salva esportazione calendario",
      });
      if (saveRes.status === "cancelled") {
        setNotice(saveRes.notice);
        return;
      }
      const summary = customFilterName
        ? `Esportati ${ids.length} ${ids.length === 1 ? "evento" : "eventi"} (${customFilterName} · ${fmt.toUpperCase()})`
        : `Esportati ${ids.length} ${ids.length === 1 ? "evento" : "eventi"}`;
      recordExportedFiles(summary, [
        {
          filename,
          path: saveRes.path,
          folderPath: saveRes.path ? parentDirOf(saveRes.path) : "",
        },
      ]);
    } catch (err: any) {
      setError(err?.message || String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteSelected = async (ids: string[]) => {
    if (!calState?.writable || ids.length === 0) return;
    if (!window.confirm(`Eliminare definitivamente i ${ids.length} ${ids.length === 1 ? "evento selezionato" : "eventi selezionati"} dal database condiviso e aggiornare tutti i report SharePoint?`)) {
      return;
    }
    setBusy(true);
    setError("");
    try {
      const res = await apiJson("/api/calendar/events/delete-many", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({ids, sessionId: sessionIdRef.current}),
      });
      setCalState(res.state);
      const remainingValid = new Set((res.state?.events || []).map((e: CalendarEvent) => e.id));
      setSelectedListIds(prev => {
        const next: Record<string, boolean> = {};
        for (const [k, v] of Object.entries(prev)) {
          if (v && remainingValid.has(k)) next[k] = true;
        }
        return next;
      });
      const delCount = res.deletedCount || 0;
      const locked = res.locked || [];
      const extraMsg = summarizeExport(res.exportResult);
      if (delCount > 0) {
        setNotice(`Eliminati ${delCount} ${delCount === 1 ? "evento" : "eventi"}.${extraMsg}`);
      } else if (locked.length > 0) {
        setNotice("Nessun evento eliminato: i file risultano momentaneamente bloccati dalla sincronizzazione.");
      }
    } catch (err: any) {
      setError(err?.message || String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleMoveEvent = async (eventId: string, targetDate: string) => {
    if (!calState?.writable) return;
    const ev = calState.events.find(x => x.id === eventId);
    if (!ev || ev.startDate === targetDate) return;
    setBusy(true);
    setError("");
    try {
      const res = await apiJson("/api/calendar/events/move", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
          id: eventId,
          startDate: targetDate,
          expectedUpdatedAt: ev.updatedAt || "",
          sessionId: sessionIdRef.current,
        }),
      });
      setCalState(res.state);
      setNotice(`Spostato «${ev.title}» al ${formatDateIt(targetDate)}.` + summarizeExport(res.exportResult));
    } catch (err: any) {
      setError(err?.message || String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleSaveSpaces = async () => {
    if (!calState?.writable) return;
    setBusy(true);
    setError("");
    try {
      const res = await apiJson("/api/calendar/spaces", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({spaces: spacesDraft}),
      });
      setCalState(res.state);
      setSpacesDraft(res.state.spaces);
      setNotice("Catalogo spazi e colori salvato in SharePoint.");
    } catch (err: any) {
      setError(err?.message || String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleAddSpaceRow = () => {
    const clean = newSpaceName.trim();
    if (!clean) return;
    const dup = findDuplicateSpace(clean, spacesDraft);
    if (dup) {
      setError(`Lo spazio «${clean}» è già presente nel catalogo come «${dup.name}».`);
      return;
    }
    setError("");
    const id = clean.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "") || `spazio_${Date.now()}`;
    setSpacesDraft(prev => [
      ...prev,
      {
        id,
        name: clean,
        color: newSpaceColor,
        textColor: contrastText(newSpaceColor),
        domain: newSpaceDomain,
        checkConflicts: true,
      },
    ]);
    setNewSpaceName("");
  };

  const resetImportModalState = () => {
    setImportFile(null);
    setImportPreview(null);
    setImportSelectedIds({});
    setImportDateFrom("");
    setImportDateTo("");
    setImportIncludeCancelled(false);
    setImportSearch("");
    setImportDragActive(false);
  };

  const handleSelectImportFile = async (file: File | null, mode: "auto" | "local" | "ai" = "auto") => {
    if (!file) return;
    setImportFile(file);
    setImportPreview(null);
    setImportSelectedIds({});
    setBusy(true);
    setError("");
    try {
      const buf = await file.arrayBuffer();
      const res = await apiJson(`/api/calendar/import?commit=0&mode=${encodeURIComponent(mode)}`, {
        method: "POST",
        headers: {
          "Content-Type": "application/octet-stream",
          "X-Calendar-Filename": encodeURIComponent(file.name),
        },
        body: buf,
      });
      const ir = res.importResult as CalendarImportResult;
      setImportPreview(ir);
      const initialSel: Record<string, boolean> = {};
      const items = ir.events && ir.events.length > 0 ? ir.events : ir.preview;
      items.forEach((ev, idx) => {
        const key = ev.id || `imp_${idx}`;
        initialSel[key] = ev.status !== "annullato";
      });
      setImportSelectedIds(initialSel);
      setImportIncludeCancelled(false);
      setImportDateFrom("");
      setImportDateTo("");
      setImportSearch("");
    } catch (err: any) {
      setError(err?.message || String(err));
    } finally {
      setBusy(false);
    }
  };

  const importCandidateEvents = React.useMemo(() => {
    if (!importPreview) return [] as Array<{key: string; event: CalendarEvent}>;
    if (importPreview.events && importPreview.events.length > 0) {
      return importPreview.events.map((ev, idx) => ({key: ev.id || `imp_${idx}`, event: ev}));
    }
    return (importPreview.preview || []).map((item, idx) => ({
      key: item.id || `imp_${idx}`,
      event: {
        id: item.id || `imp_${idx}`,
        title: item.title,
        description: item.description || "",
        startDate: item.startDate,
        endDate: item.endDate,
        startTime: item.startTime || "",
        endTime: item.endTime || "",
        openingTime: "",
        space: item.space || "",
        spaceColor: item.spaceColor || "#e2e8f0",
        backupSpace: "",
        category: item.category || "evento",
        domain: "manifestazioni",
        status: item.status || "confermato",
        organizer: item.organizer || "",
        ancRequested: Boolean(item.ancRequested),
        serviceNote: item.serviceNote || "",
        internalNotes: "",
        updatedAt: "",
      } as CalendarEvent,
    }));
  }, [importPreview]);

  const importCancelledCount = React.useMemo(
    () => importCandidateEvents.filter(x => x.event.status === "annullato").length,
    [importCandidateEvents]
  );

  const visibleImportEvents = React.useMemo(() => {
    const q = importSearch.trim().toLocaleLowerCase("it");
    return importCandidateEvents.filter(({event: ev}) => {
      if (!importIncludeCancelled && ev.status === "annullato") return false;
      if (importDateFrom && (ev.endDate || ev.startDate) < importDateFrom) return false;
      if (importDateTo && ev.startDate > importDateTo) return false;
      if (q) {
        const hay = `${ev.title} ${ev.description} ${ev.space} ${ev.organizer} ${ev.serviceNote}`.toLocaleLowerCase("it");
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [importCandidateEvents, importIncludeCancelled, importDateFrom, importDateTo, importSearch]);

  const selectedVisibleImportEvents = React.useMemo(
    () => visibleImportEvents.filter(({key}) => Boolean(importSelectedIds[key])),
    [visibleImportEvents, importSelectedIds]
  );

  const handleOpenImportedInModal = (ev: CalendarEvent) => {
    setImportModalOpen(false);
    setEditingAudit(null);
    const allSpaces = calState?.spaces || [];
    const evRooms = getEventRooms(ev);
    const knownRooms = evRooms.filter(r => allSpaces.some(s => s.name === r));
    const unknownRooms = evRooms.filter(r => !allSpaces.some(s => s.name === r));
    const knownSpace = unknownRooms.length === 0;
    const parsedOrg = parseOrganizerChoice(ev.organizer || "");
    setEventDraft({
      title: ev.title,
      description: ev.description || "",
      startDate: ev.startDate,
      endDate: ev.endDate || ev.startDate,
      startTime: ev.startTime || "",
      endTime: ev.endTime || "",
      openingTime: ev.openingTime || "",
      extended: Boolean(ev.extended),
      schedule: ev.schedule ? {
        weekday: {...(ev.schedule.weekday || {start: "", end: ""})},
        saturday: {...(ev.schedule.saturday || {start: "", end: ""})},
        holiday: {...(ev.schedule.holiday || {start: "", end: ""})},
        exceptions: ev.schedule.exceptions || "",
      } : emptySchedule(),
      space: ev.space || "",
      spaces: knownRooms,
      spaceColor: ev.spaceColor || "#e2e8f0",
      backupSpace: ev.backupSpace || "",
      category: ev.category || "evento",
      nature: ev.nature || "comunale",
      visibility: ev.visibility || "pubblico",
      tags: Array.isArray(ev.tags) ? [...ev.tags] : [],
      domain: ev.domain || "manifestazioni",
      status: ev.status || "confermato",
      organizer: ev.organizer || "",
      ancRequested: Boolean(ev.ancRequested || (ev.serviceNote && ev.serviceNote.toLowerCase().includes("anc"))),
      ancNotes: ev.ancNotes || "",
      ancNotified: false,
      ancNotifiedAt: "",
      serviceNote: ev.serviceNote || "",
      internalNotes: ev.internalNotes || "",
      repeatWeeks: 1,
    });
    setSpaceOtherMode(!knownSpace && unknownRooms.length > 0);
    setSpaceOtherText(!knownSpace ? unknownRooms[0] : "");
    setSpaceOtherColor(ev.spaceColor || "#94a3b8");
    setOrganizerMode(parsedOrg.mode);
    setOrganizerOtherText(parsedOrg.other);
    setFormValidationError("");
    setTagInput("");
    setEventModalOpen(true);
  };

  const handleCommitImport = async () => {
    if (!importFile || !calState?.writable || operatorBlocked || selectedVisibleImportEvents.length === 0) return;
    setBusy(true);
    setError("");
    try {
      const payloadEvents = selectedVisibleImportEvents.map(({event}) => event);
      const res = await apiJson("/api/calendar/import/commit", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({events: payloadEvents}),
      });
      setCalState(res.state);
      const ir = res.importResult as {importedCount: number; duplicateCount: number};
      if (ir.importedCount > 0 && payloadEvents.length > 0) {
        const firstParts = payloadEvents[0].startDate.split("-");
        if (firstParts.length === 3) {
          setCursorYear(Number(firstParts[0]));
          setCursorMonth(Number(firstParts[1]) - 1);
        }
      }
      const importedFileName = importFile.name;
      setImportModalOpen(false);
      resetImportModalState();
      setNotice(
        `Importati ${ir.importedCount} eventi da ${importedFileName}`
        + (ir.duplicateCount > 0 ? ` (${ir.duplicateCount} già presenti saltati)` : "")
        + "."
        + summarizeExport(res.exportResult)
      );
    } catch (err: any) {
      setError(err?.message || String(err));
    } finally {
      setBusy(false);
    }
  };

  const stepMonth = (delta: number) => {
    const next = new Date(cursorYear, cursorMonth + delta, 1);
    setCursorYear(next.getFullYear());
    setCursorMonth(next.getMonth());
  };

  const jumpToday = () => {
    const t = new Date();
    setCursorYear(t.getFullYear());
    setCursorMonth(t.getMonth());
    monthAutoScrolledRef.current = false;
    window.requestAnimationFrame(() => {
      const el = monthTodayCellRef.current;
      if (el) {
        el.scrollIntoView?.({behavior: "auto", block: "center"});
        el.focus?.({preventScroll: true});
        monthAutoScrolledRef.current = true;
      }
    });
  };

  const currentTodayIso = React.useMemo(() => getTodayIso(), []);
  const upcomingAlerts = React.useMemo(
    () => computeUpcomingCalendarAlerts(calState, currentTodayIso),
    [calState, currentTodayIso]
  );
  const draftEvents = upcomingAlerts.draftEvents;
  const pendingAncEvents = upcomingAlerts.pendingAncEvents;
  const incompleteEvents = upcomingAlerts.incompleteEvents;
  const upcomingConflicts = upcomingAlerts.conflicts;
  const upcomingDuplicateCount = upcomingAlerts.duplicateCount;

  const authorOptions = React.useMemo(() => {
    const names = new Set<string>();
    let hasUnknown = false;
    for (const ev of calState?.events || []) {
      const cre = ev.created_by?.full_name?.trim() || "";
      const upd = ev.updated_by?.full_name?.trim() || "";
      if (cre) names.add(cre);
      else hasUnknown = true;
      if (upd) names.add(upd);
    }
    return {
      authors: Array.from(names).sort((a, b) => a.localeCompare(b, "it")),
      hasUnknown,
    };
  }, [calState?.events]);

  const filteredEvents = React.useMemo(() => {
    const all = calState?.events || [];
    const q = search.trim().toLocaleLowerCase("it");
    return all.filter(ev => {
      if (activeCustomFilter && !matchesCustomQuickFilter(ev, activeCustomFilter, currentTodayIso)) {
        return false;
      }
      if (filterSpaceGroup && !matchesSpaceGroup(ev, filterSpaceGroup)) return false;
      if (filterSpace && !getEventRooms(ev).includes(filterSpace) && ev.backupSpace !== filterSpace) return false;
      if (filterCategory && ev.category !== filterCategory) return false;
      if (filterNature && (ev.nature || "comunale") !== filterNature) return false;
      if (filterVisibility && (ev.visibility || "pubblico") !== filterVisibility) return false;
      if (filterStatus && ev.status !== filterStatus) return false;
      if (filterAuthor === "__unknown__") {
        if (ev.created_by?.full_name?.trim()) return false;
      } else if (filterAuthor) {
        const cre = ev.created_by?.full_name?.trim() || "";
        const upd = ev.updated_by?.full_name?.trim() || "";
        if (cre !== filterAuthor && upd !== filterAuthor) return false;
      }
      if (onlyAnc && !ev.ancRequested && !ev.serviceNote.trim()) return false;
      if (onlyIncomplete) {
        const miss = Array.isArray(ev.missingFields) ? ev.missingFields : computeEventMissingFields(ev);
        if (miss.length === 0) return false;
      }
      if (q) {
        const hay = `${ev.title} ${ev.description} ${ev.space} ${ev.backupSpace} ${ev.organizer} ${ev.ancNotes || ""} ${ev.serviceNote} ${(ev.tags || []).join(" ")} ${ev.internalNotes} ${ev.created_by?.full_name || ""} ${ev.updated_by?.full_name || ""}`.toLocaleLowerCase("it");
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [activeCustomFilter, calState?.events, currentTodayIso, filterAuthor, filterCategory, filterNature, filterSpace, filterSpaceGroup, filterStatus, filterVisibility, onlyAnc, onlyIncomplete, search]);

  const conflictEventIds = React.useMemo(() => {
    const s = new Set<string>();
    upcomingConflicts.forEach(c => c.eventIds.forEach(id => s.add(id)));
    return s;
  }, [upcomingConflicts]);

  const monthCells = React.useMemo(() => buildMonthGrid(cursorYear, cursorMonth), [cursorYear, cursorMonth]);
  const monthDaysCount = React.useMemo(() => new Date(cursorYear, cursorMonth + 1, 0).getDate(), [cursorYear, cursorMonth]);
  const next30Days = React.useMemo(() => {
    const start = new Date();
    start.setHours(0, 0, 0, 0);
    return Array.from({length: 30}, (_, idx) => {
      const d = new Date(start.getFullYear(), start.getMonth(), start.getDate() + idx);
      return {
        dateObj: d,
        iso: isoDate(d.getFullYear(), d.getMonth(), d.getDate()),
        dayNum: d.getDate(),
        month: d.getMonth(),
        year: d.getFullYear(),
        wd: WEEKDAYS_SHORT[(d.getDay() + 6) % 7],
        isToday: idx === 0,
      };
    });
  }, []);
  const activeExtendedEvents = React.useMemo(() => {
    if (viewMode === "next30") {
      const first = next30Days[0].iso;
      const last = next30Days[next30Days.length - 1].iso;
      return filteredEvents.filter(ev => extendedOverlapsRange(ev, first, last));
    }
    if (viewMode === "table" || viewMode === "month") {
      const first = isoDate(cursorYear, cursorMonth, 1);
      const last = isoDate(cursorYear, cursorMonth, monthDaysCount);
      return filteredEvents.filter(ev => extendedOverlapsRange(ev, first, last));
    }
    return [];
  }, [cursorMonth, cursorYear, filteredEvents, monthDaysCount, next30Days, viewMode]);

  const listEvents = React.useMemo(() => {
    if (!listDateFrom && !listDateTo) return filteredEvents;
    return filteredEvents.filter(ev => {
      const evEnd = ev.endDate || ev.startDate;
      if (listDateFrom && evEnd < listDateFrom) return false;
      if (listDateTo && ev.startDate > listDateTo) return false;
      return true;
    });
  }, [filteredEvents, listDateFrom, listDateTo]);

  const customFilterExportEvents = React.useMemo(() => {
    if (!activeCustomFilter) return [];
    return viewMode === "list" ? listEvents : filteredEvents;
  }, [activeCustomFilter, filteredEvents, listEvents, viewMode]);

  const customFilterExportIds = React.useMemo(
    () => customFilterExportEvents.map(ev => ev.id),
    [customFilterExportEvents]
  );

  const todayStr = todayIso();

  React.useEffect(() => {
    if (viewMode !== "month") {
      monthAutoScrolledRef.current = false;
      return;
    }
    if (monthAutoScrolledRef.current) return;
    const el = monthTodayCellRef.current;
    if (el) {
      el.scrollIntoView?.({behavior: "auto", block: "center"});
      el.focus?.({preventScroll: true});
      monthAutoScrolledRef.current = true;
    }
  }, [viewMode, cursorYear, cursorMonth, calState?.events]);

  const next30VisibleIds = React.useMemo(() => {
    const seen = new Set<string>();
    const ids: string[] = [];
    for (const ev of activeExtendedEvents) {
      if (viewMode === "next30" && !seen.has(ev.id)) {
        seen.add(ev.id);
        ids.push(ev.id);
      }
    }
    for (const item of next30Days) {
      for (const ev of filteredEvents) {
        if (eventOccursOn(ev, item.iso) && !seen.has(ev.id)) {
          seen.add(ev.id);
          ids.push(ev.id);
        }
      }
    }
    return ids;
  }, [activeExtendedEvents, filteredEvents, next30Days, viewMode]);

  const tableVisibleIds = React.useMemo(() => {
    const seen = new Set<string>();
    const ids: string[] = [];
    for (const ev of activeExtendedEvents) {
      if (viewMode === "table" && !seen.has(ev.id)) {
        seen.add(ev.id);
        ids.push(ev.id);
      }
    }
    for (let i = 0; i < monthDaysCount; i += 1) {
      const dIso = isoDate(cursorYear, cursorMonth, i + 1);
      for (const ev of filteredEvents) {
        if (eventOccursOn(ev, dIso) && !seen.has(ev.id)) {
          seen.add(ev.id);
          ids.push(ev.id);
        }
      }
    }
    return ids;
  }, [activeExtendedEvents, cursorMonth, cursorYear, filteredEvents, monthDaysCount, viewMode]);

  const listVisibleIds = React.useMemo(() => listEvents.map(ev => ev.id), [listEvents]);

  if (loading && !calState) {
    return (
      <div className="roleWorkspace">
        <div className="roleHeader">
          <div>
            <div className="eyebrow">STRUMENTO / PIANIFICAZIONE CONDIVISA</div>
            <h1>Calendario</h1>
            <p>Caricamento della configurazione locale…</p>
          </div>
          <div className="roleHeaderActions">
            <button type="button" className="btn light small" onClick={onBack}>{backLabel}</button>
            {onTerminateSession && (
              <button type="button" className="btn danger small" onClick={onTerminateSession}>
                Termina e esci
              </button>
            )}
          </div>
        </div>
      </div>
    );
  }

  const configured = Boolean(calState?.configured && calState?.exists);
  const versionBlocked = Boolean(calState?.versionBlocked || calState?.versionPolicy?.blocked);
  const suspendedPaths = calState?.suspendedPaths || [];
  const writable = Boolean(calState?.writable) && !versionBlocked;
  const hasDesktopBridge = Boolean((window as any).pdfSuiteDesktop?.selectFolder);

  const renderEventTableRows = (
    dayIso: string,
    dayNum: number,
    monthIdx: number,
    yearNum: number,
    wdFull: string,
    isSunday: boolean,
    isTodayRow: boolean,
    dayEvents: CalendarEvent[]
  ) => {
    const monthShort = MONTHS_SHORT_IT[monthIdx] || "";
    if (dayEvents.length === 0) {
      return (
        <tr key={`${dayIso}-empty`} className={["calEmptyDayRow", isSunday ? "sunday" : "", isTodayRow ? "todayRow" : ""].filter(Boolean).join(" ")}>
          <td className="colSelect" />
          <td className="colDate">
            <div className="calDateCompact">
              <span className="calDateMonthSm">{monthShort} {yearNum}</span>
              <span className={`calDateWdSm ${isSunday ? "sun" : ""}`}>{wdFull}</span>
              <strong className={`calDateNumSm ${isSunday ? "sun" : ""}`}>{dayNum}</strong>
              {isTodayRow && <span className="calTodayPill">OGGI</span>}
            </div>
          </td>
          <td className="colTime" />
          <td className="colEvents">
            {writable && (
              <button type="button" className="calTableEmptyAdd" onClick={() => openNewEvent(dayIso)}>
                + Aggiungi evento
              </button>
            )}
          </td>
          <td className="colTags" />
          <td className="colAnc" />
          <td className="colNotes" />
        </tr>
      );
    }

    return dayEvents.map((ev, evIdx) => {
      const isHoliday = ev.category === "festivita";
      const isDraft = ev.status === "da_confermare";
      const isCancelled = ev.status === "annullato";
      const isChecked = Boolean(selectedListIds[ev.id]);
      const rowCls = [
        "calEventRow",
        isHoliday ? "holiday" : isDraft ? "draftRow" : isSunday ? "sunday" : "",
        isTodayRow ? "todayRow" : "",
        isCancelled ? "cancelled" : "",
        isChecked ? "selected" : "",
      ].filter(Boolean).join(" ");

      const mainTime = ev.extended
        ? (formatExtendedSchedule(ev.schedule) || "Continuativo")
        : (ev.startTime && ev.endTime
            ? `Dalle ${ev.startTime} alle ${ev.endTime}`
            : ev.startTime
              ? `Dalle ${ev.startTime}`
              : (ev.category === "festivita" || ev.category === "mostra" ? "Tutto il giorno" : "—"));

      const hasAnc = Boolean(ev.ancRequested || (ev.serviceNote && ev.serviceNote.toLowerCase().includes("anc")));
      const ancDetail = (ev.ancNotes || (ev.serviceNote && ev.serviceNote.toUpperCase() !== "ANC" ? ev.serviceNote : "")).trim();
      const extraNote = (ev.internalNotes || (!hasAnc ? ev.serviceNote : "") || "").trim();
      const evLock = getOtherEventLock(ev.id);

      return (
        <tr key={`${ev.id}-${dayIso}-${evIdx}`} className={rowCls} onClick={() => openEditEvent(ev)}>
          <td className="colSelect" onClick={e => e.stopPropagation()}>
            <input
              type="checkbox"
              checked={isChecked}
              aria-label={`Seleziona ${ev.title}`}
              onChange={e => {
                const checked = e.target.checked;
                setSelectedListIds(prev => ({...prev, [ev.id]: checked}));
              }}
            />
          </td>
          <td className="colDate">
            <div className="calDateBlock">
              <span className="calDateMonth">{monthShort} {yearNum}</span>
              <span className={`calDateWd ${isSunday || isHoliday ? "sun" : ""}`}>{wdFull}</span>
              <strong className={`calDateNum ${isSunday || isHoliday ? "sun" : ""}`}>{dayNum}</strong>
              {isTodayRow && evIdx === 0 && <span className="calTodayPill">OGGI</span>}
            </div>
          </td>
          <td className="colTime">
            <div className="calTimeMain">{mainTime}</div>
            {ev.openingTime && <div className="calTimeOpen">{ev.openingTime}</div>}
          </td>
          <td className="colEvents">
            <div className="calEvCell">
              <div className="calTableEvHead">
                {ev.extended && ev.startDate === dayIso && <span className="calOpenBadge">▶ APERTURA</span>}{" "}
                {ev.extended && ev.endDate === dayIso && ev.startDate !== dayIso && <span className="calCloseBadge">■ CHIUSURA</span>}{" "}
                {ev.category === "matrimonio" && <span className="calWeddingBadge">MATRIMONIO</span>}{" "}
                {ev.category === "condominiale" && <span className="calWeddingBadge">CONDOMINIALE</span>}{" "}
                {ev.category === "chiusura" && <span className="calCloseBadge">LOGISTICA</span>}{" "}
                <strong className="calEvTitleBig">{ev.title}</strong>
                {evLock && (
                  <span className="calLockBadge" title={`${evLock.holderName} sta modificando questo evento dalle ${evLock.startedHHMM || "--:--"}`}>
                    🔒 In modifica: {evLock.holderName}
                  </span>
                )}
              </div>
              {ev.startDate !== ev.endDate && (
                <div className="calEvSpanLine">
                  Dal {formatDateIt(ev.startDate)} al {formatDateIt(ev.endDate)}
                </div>
              )}
              {ev.description && <div className="calTableEvSub">{ev.description}</div>}
              {ev.organizer && <div className="calTableEvOrg">{ev.organizer}</div>}
              {(getEventRooms(ev).length > 0 || ev.backupSpace) && (
                <div className="calTableEvPlaceRow">
                  {getEventRooms(ev).map((spName, idxSp) => {
                    const bgSp = resolveSpaceColor(spName, calState?.spaces || [], idxSp === 0 ? (ev.spaceColor || "#e2e8f0") : "#e2e8f0");
                    return (
                      <span
                        key={spName}
                        className="calSpacePillBig"
                        style={{background: bgSp, color: contrastText(bgSp)}}
                      >
                        {spName}
                      </span>
                    );
                  })}
                  {ev.backupSpace && (
                    <span className="calBackupTag">Pioggia: {ev.backupSpace}</span>
                  )}
                </div>
              )}
            </div>
          </td>
          <td className="colTags">
            <div className="calTagCellList">
              <span className="calCatTag">{CATEGORY_SHORT_LABELS[ev.category] || ev.category}</span>
              {ev.nature && <span className="calSpanTag">{NATURE_SHORT_LABELS[ev.nature] || ev.nature}</span>}
              {ev.visibility === "privato" && <span className="calPrivTag">🔒 Privato</span>}
              {(ev.tags || []).map(tag => (
                <span key={tag} className="calHashTag">#{tag}</span>
              ))}
            </div>
          </td>
          <td className="colAnc">
            {hasAnc && (
              <div className="calAncCell">
                <div className="calAncTopRow">
                  <span className="calAncTag">ANC</span>
                  {ev.ancRequested && (
                    ev.ancNotified
                      ? <span className="calAncNotifOk" title={ev.ancNotifiedAt ? `Notificato il ${formatDateTimeIt(ev.ancNotifiedAt)}` : "Notificato ad ANC"}>✓ Notificato</span>
                      : <span className="calAncNotifWait">Da notificare</span>
                  )}
                </div>
                {ancDetail && <div className="calTableAnc">{ancDetail}</div>}
              </div>
            )}
          </td>
          <td className="colNotes">
            <div className="calNotesCell">
              {isDraft && <span className="calDraftBadge">DA CONFERMARE</span>}
              {((Array.isArray(ev.missingFields) ? ev.missingFields : computeEventMissingFields(ev)).length > 0) && (
                <span
                  className="calIncompleteBadge"
                  title={`Dati mancanti: ${(Array.isArray(ev.missingFields) ? ev.missingFields : computeEventMissingFields(ev)).join(", ")}`}
                >
                  ⚠ Dati mancanti
                </span>
              )}
              {extraNote && <div className="calNoteBody">{extraNote}</div>}
            </div>
          </td>
        </tr>
      );
    });
  };

  const renderBulkActionsBar = (visibleIds: string[]) => {
    if (visibleIds.length === 0) return null;
    const selectedVisibleIds = visibleIds.filter(id => Boolean(selectedListIds[id]));
    const allSelected = selectedVisibleIds.length === visibleIds.length;
    const selectedCount = selectedVisibleIds.length;
    return (
      <div className="calListBulkBar" role="region" aria-label="Azioni sugli eventi selezionati">
        <label className="calSelectAllLabel">
          <input
            type="checkbox"
            checked={allSelected}
            aria-label="Seleziona tutto"
            onChange={e => {
              const checked = e.target.checked;
              setSelectedListIds(prev => {
                const next = {...prev};
                visibleIds.forEach(id => { next[id] = checked; });
                return next;
              });
            }}
          />
          <span>Seleziona tutto</span>
        </label>
        <span className="calListSelCount">
          <strong>{selectedCount}</strong> {selectedCount === 1 ? "selezionato" : "selezionati"} su {visibleIds.length}
        </span>
        <div className="calListBulkActions">
          <select
            aria-label="Formato esportazione"
            value={selectedExportFormat}
            disabled={busy}
            onChange={e => setSelectedExportFormat(e.target.value as ListExportFormat)}
          >
            {LIST_EXPORT_FORMATS.map(fmt => (
              <option key={fmt.value} value={fmt.value}>{fmt.label}</option>
            ))}
          </select>
          <button
            type="button"
            className="btn light small"
            disabled={busy || selectedCount === 0}
            onClick={() => handleExportSelected(selectedVisibleIds)}
            title="Esporta esclusivamente gli eventi spuntati nel formato scelto"
          >
            ↓ Esporta selezionati
          </button>
          {writable && (
            <button
              type="button"
              className="btn danger small"
              disabled={busy || selectedCount === 0}
              onClick={() => handleDeleteSelected(selectedVisibleIds)}
              title="Elimina i file .json degli eventi selezionati e aggiorna tutti i report SharePoint"
            >
              🗑 Elimina selezionati
            </button>
          )}
        </div>
      </div>
    );
  };

  return (
    <div className="roleWorkspace calWorkspace">
      <div className="roleHeader">
        <div>
          <div className="eyebrow">STRUMENTO / CALENDARIO CONDIVISO SHAREPOINT</div>
          <h1>Calendario</h1>
          <p>
            Gestisci eventi, sale e presidi ANC nella cartella SharePoint condivisa. I file di esportazione (<strong>Excel</strong>,{" "}
            <strong>DOCX</strong>, <strong>PDF uso interno</strong>, <strong>PDF pubblico</strong>, <strong>PDF ANC</strong> e{" "}
            <strong>report sale</strong>) vengono generati al momento quando clicchi <strong>Scarica calendario</strong>.
          </p>
        </div>
        <div className="roleHeaderActions calHeaderActions">
          {configured && (
            <>
              <button
                type="button"
                className="btn primary small"
                disabled={!writable || busy}
                onClick={() => openNewEvent(todayIso())}
              >
                + Nuovo evento
              </button>
              <button
                type="button"
                className="btn light small"
                disabled={!writable || busy}
                onClick={() => {resetImportModalState(); setImportModalOpen(true);}}
                title="Importa calendari completi o singoli eventi da PDF, DOCX, Excel, ICS/ICAL/VCS, CSV, JSON o XML"
              >
                ⬆ Importa calendari
              </button>
              <button
                type="button"
                className="btn light small"
                disabled={busy}
                onClick={() => setDownloadModalOpen(true)}
                title="Genera e scarica localmente uno o più file del calendario e i report sale"
              >
                ↓ Scarica calendario
              </button>
              <button
                type="button"
                className="btn light small"
                onClick={() => {
                  if (calState) syncFormFromState(calState, true);
                  setSettingsNotice("");
                  setSettingsTab("general");
                  setSettingsOpen(true);
                }}
              >
                ⚙ Impostazioni
              </button>
            </>
          )}
          <button type="button" className="btn light small" onClick={onBack}>
            {backLabel}
          </button>
          {onTerminateSession && (
            <button type="button" className="btn danger small" onClick={onTerminateSession}>
              Termina e esci
            </button>
          )}
        </div>
      </div>

      {versionBlocked && (
        <div className="calBanner error" role="alert">
          <span>
            Versione app obsoleta (v{calState?.versionPolicy?.currentVersion}): richiesta almeno{" "}
            <strong>v{calState?.versionPolicy?.minRequiredVersion}</strong>. Modifiche e sincronizzazione SharePoint sono bloccate.
          </span>
        </div>
      )}
      {!versionBlocked && suspendedPaths.length > 0 && (
        <div className="calBanner warn" role="status">
          <span>
            ⚠ Sincronizzazione sospesa per uno o più percorsi non trovati ({suspendedPaths.join(", ")}). Aggiorna i percorsi dalle impostazioni.
          </span>
        </div>
      )}
      {error && (
        <div className="calBanner error" role="alert">
          <span>{error}</span>
          <button type="button" className="btn plain small" onClick={() => setError("")}>Chiudi</button>
        </div>
      )}
      <CalendarExportBanner
        summary={notice}
        files={showExportsInBanner ? exportedFiles : []}
        onClose={() => {
          setNoticeRaw("");
          setShowExportsInBanner(false);
        }}
      />
      {syncWarning && (
        <div className="calBanner warn" role="status">
          <span>⚠ {syncWarning}</span>
          <button type="button" className="btn plain small" onClick={() => setSyncWarning("")}>Chiudi</button>
        </div>
      )}

      {!configured ? (
        <section className="calSetupCard" aria-label="Configurazione cartella SharePoint Calendario">
          <div className="calSetupHead">
            <span className="calSetupPill">SICUREZZA PER GRUPPI SHAREPOINT</span>
            <h2>Collega la cartella SharePoint del tuo ufficio</h2>
            <p>
              Seleziona <strong>una sola cartella</strong> SharePoint sincronizzata sul tuo PC (con OneDrive).
              L'app manterrà lì i <strong>5 file sempre aggiornati</strong> (<code>{cfgPrefix}.xlsx</code>,{" "}
              <code>{cfgPrefix}.docx</code>, <code>{cfgPrefix}_uso_interno.pdf</code>,{" "}
              <code>{cfgPrefix}_pubblico.pdf</code> e <code>{cfgPrefix}_ANC.pdf</code>) e creerà automaticamente la sottocartella tecnica{" "}
              <code>_dati_calendario/</code> con un file JSON per ogni evento (senza conflitti tra colleghi).
            </p>
          </div>

          <form className="calSetupForm" onSubmit={handleSaveConfig}>
            <label className="calField">
              <span>Cartella SharePoint sincronizzata sul PC</span>
              <div className="calFolderRow">
                <input
                  value={folderInput}
                  onChange={e => setFolderInput(e.target.value)}
                  placeholder="Es. C:\Users\...\Comune di Salò\Calendario Eventi"
                  aria-label="Percorso cartella SharePoint Calendario"
                />
                {hasDesktopBridge && (
                  <button type="button" className="btn light" onClick={handleBrowseFolder}>
                    📁 Sfoglia cartella…
                  </button>
                )}
                <button type="submit" className="btn primary" disabled={busy || !folderInput.trim()}>
                  {busy ? "Collegamento…" : "Collega cartella"}
                </button>
              </div>
            </label>
          </form>

          <div className="calSetupHints">
            <div>
              <strong>Solo gruppi autorizzati</strong>
              <p>Nessun dato del calendario vive dentro l'app o su GitHub: vede e modifica solo chi ha accesso Microsoft 365 alla cartella SharePoint.</p>
            </div>
            <div>
              <strong>Sola lettura automatica</strong>
              <p>Se un collega ha permessi SharePoint in sola lettura, Assistente PA blocca automaticamente le modifiche e mostra il calendario in consultazione.</p>
            </div>
            <div>
              <strong>Popolamento immediato</strong>
              <p>Appena colleghi la cartella, usa «Importa calendari» per caricare interi calendari o singoli eventi da PDF, Word, Excel, ICS/ICAL/VCS, CSV, JSON o XML.</p>
            </div>
          </div>
        </section>
      ) : (
        <>

          <CalendarInteractiveAlerts
            alerts={upcomingAlerts}
            events={calState.events}
            writable={writable}
            busy={busy}
            onOpenEvent={openEditEvent}
            onMarkAncNotified={handleMarkAncNotified}
            onCleanupDuplicates={handleCleanupDuplicates}
            onDeleteEventById={handleDeleteEventById}
          />

          <section className="calToolbar">
            <div className="calViewTabs" role="tablist" aria-label="Modalità di visualizzazione calendario">
              <button type="button" role="tab" aria-selected={viewMode === "next30"} className={viewMode === "next30" ? "active" : ""} onClick={() => setViewMode("next30")}>
                Prossimi 30 giorni
              </button>
              <button type="button" role="tab" aria-selected={viewMode === "table"} className={viewMode === "table" ? "active" : ""} onClick={() => setViewMode("table")}>
                Tabella mese
              </button>
              <button type="button" role="tab" aria-selected={viewMode === "list"} className={viewMode === "list" ? "active" : ""} onClick={() => setViewMode("list")}>
                Elenco ({listEvents.length})
              </button>
              <button type="button" role="tab" aria-selected={viewMode === "month"} className={viewMode === "month" ? "active" : ""} onClick={() => setViewMode("month")}>
                Calendario
              </button>
            </div>

            {(viewMode === "table" || viewMode === "month") && (
              <div className="calMonthNav">
                <button type="button" className="btn light small" onClick={() => stepMonth(-1)} aria-label="Mese precedente">◀</button>
                <strong className="calMonthTitle">{MONTHS_IT[cursorMonth]} {cursorYear}</strong>
                <button type="button" className="btn light small" onClick={() => stepMonth(1)} aria-label="Mese successivo">▶</button>
                <button type="button" className="btn plain small" onClick={jumpToday}>Oggi</button>
              </div>
            )}

            <div className="calFilters">
              <input
                className="calSearchInput"
                value={search}
                onChange={e => setSearch(e.target.value)}
                placeholder="Cerca evento, sala, ANC…"
                aria-label="Cerca nel calendario"
              />
              <SpaceCombobox
                compact
                spaces={calState.spaces}
                value={filterSpace}
                onChange={v => {
                  setFilterSpace(v);
                  if (v) setFilterSpaceGroup("");
                }}
                placeholder="Filtra spazio (scrivi…)"
                emptyLabel="Tutti gli spazi"
                ariaLabel="Filtra per spazio"
              />
              <select value={filterCategory} onChange={e => setFilterCategory(e.target.value)} aria-label="Filtra per tipologia">
                <option value="">Tutte le tipologie</option>
                {(Object.keys(CATEGORY_LABELS) as CalendarCategory[]).map(cat => (
                  <option key={cat} value={cat}>{CATEGORY_LABELS[cat]}</option>
                ))}
              </select>
              <select value={filterNature} onChange={e => setFilterNature(e.target.value)} aria-label="Filtra per inquadramento">
                <option value="">Tutti gli inquadramenti</option>
                {(Object.keys(NATURE_LABELS) as CalendarNature[]).map(nat => (
                  <option key={nat} value={nat}>{NATURE_LABELS[nat]}</option>
                ))}
              </select>
              <select value={filterVisibility} onChange={e => setFilterVisibility(e.target.value)} aria-label="Filtra per visibilità">
                <option value="">Tutte le visibilità</option>
                <option value="pubblico">Aperti al pubblico</option>
                <option value="privato">Privati / Chiusi</option>
              </select>
              <select value={filterStatus} onChange={e => setFilterStatus(e.target.value)} aria-label="Filtra per stato">
                <option value="">Tutti gli stati</option>
                <option value="confermato">Confermati</option>
                <option value="da_confermare">Da confermare</option>
                <option value="annullato">Annullati</option>
              </select>
              <select
                aria-label="Filtra per autore"
                value={filterAuthor}
                onChange={e => setFilterAuthor(e.target.value)}
              >
                <option value="">Tutti gli autori</option>
                {authorOptions.authors.map(name => (
                  <option key={name} value={name}>{name}</option>
                ))}
                {authorOptions.hasUnknown && (
                  <option value="__unknown__">{UNKNOWN_AUTHOR_LABEL}</option>
                )}
              </select>
              <label className="calAncCheck">
                <input type="checkbox" checked={onlyAnc} onChange={e => setOnlyAnc(e.target.checked)}/>
                <span>Solo ANC</span>
              </label>
              <label className="calAncCheck">
                <input type="checkbox" checked={onlyIncomplete} onChange={e => setOnlyIncomplete(e.target.checked)}/>
                <span>Dati mancanti</span>
              </label>
            </div>

            <div className="calQuickSpaceBar" role="group" aria-label="Filtri rapidi per spazio">
              <span className="calQuickSpaceLabel">Filtri rapidi:</span>
              {QUICK_SPACE_FILTERS.map(preset => {
                const isActive = preset.id === ""
                  ? !activeCustomFilter && !filterSpaceGroup && !filterSpace
                  : !activeCustomFilter && filterSpaceGroup === preset.id;
                return (
                  <button
                    key={preset.id || "all"}
                    type="button"
                    aria-pressed={isActive}
                    className={`calQuickSpaceBtn ${isActive ? "active" : ""}`}
                    title={preset.title}
                    onClick={() => {
                      deactivateCustomFilter();
                      setFilterSpace("");
                      setFilterSpaceGroup(prev => (preset.id === "" ? "" : prev === preset.id ? "" : preset.id));
                    }}
                  >
                    {preset.color && <span className="calQuickSpaceDot" style={{background: preset.color}}/>}
                    <span>{preset.label}</span>
                  </button>
                );
              })}
            </div>

            <div className="calCustomQuickBar" role="group" aria-label="Filtri rapidi personalizzati">
              <span className="calQuickSpaceLabel">
                Filtri personalizzati ({customFilters.length}/{MAX_CUSTOM_QUICK_FILTERS}):
              </span>
              {customFilters.map(cf => {
                const isActive = activeCustomFilter?.id === cf.id;
                const isConfirmingDelete = confirmDeleteCustomFilterId === cf.id;
                return (
                  <div key={cf.id} className={`calCustomFilterChip ${isActive ? "active" : ""}`}>
                    <button
                      type="button"
                      aria-pressed={isActive}
                      className={`calCustomFilterMainBtn ${isActive ? "active" : ""}`}
                      title={summarizeCustomFilterCriteria(cf)}
                      onClick={() => activateCustomFilter(cf)}
                    >
                      <span>{cf.name}</span>
                    </button>
                    <button
                      type="button"
                      className="calCustomFilterIconBtn"
                      aria-label={`Modifica filtro ${cf.name}`}
                      title={`Modifica filtro ${cf.name}`}
                      onClick={() => {
                        setEditingCustomFilter(cf);
                        setCustomFilterModalOpen(true);
                      }}
                    >
                      ✎
                    </button>
                    {isConfirmingDelete ? (
                      <span className="calCustomFilterConfirm" role="group" aria-label={`Conferma eliminazione ${cf.name}`}>
                        <span>Eliminare?</span>
                        <button
                          type="button"
                          className="calCustomFilterConfirmBtn danger"
                          onClick={() => handleDeleteCustomFilter(cf.id)}
                        >
                          Conferma
                        </button>
                        <button
                          type="button"
                          className="calCustomFilterConfirmBtn"
                          onClick={() => setConfirmDeleteCustomFilterId(null)}
                        >
                          Annulla
                        </button>
                      </span>
                    ) : (
                      <button
                        type="button"
                        className="calCustomFilterIconBtn danger"
                        aria-label={`Elimina filtro ${cf.name}`}
                        title={`Elimina filtro ${cf.name}`}
                        onClick={() => setConfirmDeleteCustomFilterId(cf.id)}
                      >
                        🗑
                      </button>
                    )}
                  </div>
                );
              })}
              <button
                type="button"
                className="calQuickSpaceBtn calCustomAddBtn"
                disabled={customFilters.length >= MAX_CUSTOM_QUICK_FILTERS}
                title={
                  customFilters.length >= MAX_CUSTOM_QUICK_FILTERS
                    ? `Limite massimo di ${MAX_CUSTOM_QUICK_FILTERS} filtri personalizzati raggiunto`
                    : "Crea un nuovo filtro rapido personalizzato (salvato solo in locale)"
                }
                onClick={() => {
                  setEditingCustomFilter(null);
                  setCustomFilterModalOpen(true);
                }}
              >
                + Nuovo filtro rapido
              </button>
              {customFilters.length >= MAX_CUSTOM_QUICK_FILTERS && (
                <span className="calCustomFilterLimitMsg" role="status">
                  Limite massimo di {MAX_CUSTOM_QUICK_FILTERS} filtri personalizzati raggiunto
                </span>
              )}
            </div>

            {activeCustomFilter && (
              <div
                className="calCustomExportBar"
                role="region"
                aria-label={`Esportazione diretta filtro ${activeCustomFilter.name}`}
              >
                <div className="calCustomExportMeta">
                  <strong>{activeCustomFilter.name}</strong>
                  <span className="calCustomExportRange">
                    {describeCustomFilterDateRange(activeCustomFilter)}
                  </span>
                  <span className="calCustomExportCount">
                    {customFilterExportIds.length}{" "}
                    {customFilterExportIds.length === 1 ? "evento" : "eventi"}
                  </span>
                  <button
                    type="button"
                    className="btn plain small"
                    onClick={deactivateCustomFilter}
                  >
                    Disattiva filtro
                  </button>
                </div>
                <div className="calCustomExportButtons">
                  <span className="calQuickSpaceLabel">Scarica direttamente:</span>
                  {DIRECT_EXPORT_BUTTONS.map(fmt => (
                    <button
                      key={fmt.value}
                      type="button"
                      className="btn light small calCustomExportBtn"
                      disabled={busy || customFilterExportIds.length === 0}
                      title={
                        customFilterExportIds.length === 0
                          ? "Nessun evento corrisponde al filtro attivo"
                          : `Scarica in formato ${fmt.label} tutti gli eventi filtrati`
                      }
                      onClick={() =>
                        void handleExportSelected(
                          customFilterExportIds,
                          fmt.value,
                          activeCustomFilter.name
                        )
                      }
                    >
                      ↓ {fmt.label}
                    </button>
                  ))}
                </div>
                {customFilterExportIds.length === 0 && (
                  <div className="calCustomExportEmptyHint">
                    Nessun evento corrisponde al filtro attivo: download disabilitato.
                  </div>
                )}
              </div>
            )}
          </section>

          {activeExtendedEvents.length > 0 && (
            <section className="calExtendedStrip" aria-label="Eventi prolungati attivi nel periodo">
              <div className="calExtendedStripTitle">📌 Eventi prolungati / continuativi attivi</div>
              <div className="calExtendedStripList">
                {activeExtendedEvents.map(ev => {
                  const schedSummary = formatExtendedSchedule(ev.schedule);
                  const isChecked = Boolean(selectedListIds[ev.id]);
                  const evLock = getOtherEventLock(ev.id);
                  const cardBtn = (
                    <button
                      type="button"
                      className={`calExtendedCard ${ev.status === "da_confermare" ? "draft" : ""}`}
                      onClick={() => openEditEvent(ev)}
                    >
                      <div className="calExtendedCardTop">
                        <strong>{ev.title}</strong>
                        <span className="calSpanTag">
                          {formatDateIt(ev.startDate)} → {formatDateIt(ev.endDate)}
                        </span>
                        {getEventRooms(ev).map((spName, idxSp) => {
                          const bgSp = resolveSpaceColor(spName, calState?.spaces || [], idxSp === 0 ? (ev.spaceColor || "#e2e8f0") : "#e2e8f0");
                          return (
                            <span
                              key={spName}
                              className="calSpacePill"
                              style={{background: bgSp, color: contrastText(bgSp)}}
                            >
                              {spName}
                            </span>
                          );
                        })}
                        {evLock && (
                          <span className="calLockBadge" title={`${evLock.holderName} sta modificando questo evento dalle ${evLock.startedHHMM || "--:--"}`}>
                            🔒 In modifica: {evLock.holderName}
                          </span>
                        )}
                      </div>
                      {schedSummary && <span className="calExtendedSched">{schedSummary}</span>}
                    </button>
                  );
                  if (viewMode === "month") {
                    return <React.Fragment key={ev.id}>{cardBtn}</React.Fragment>;
                  }
                  return (
                    <div key={ev.id} className={`calExtendedItem ${isChecked ? "selected" : ""}`}>
                      <input
                        type="checkbox"
                        checked={isChecked}
                        aria-label={`Seleziona ${ev.title}`}
                        onChange={e => {
                          const checked = e.target.checked;
                          setSelectedListIds(prev => ({...prev, [ev.id]: checked}));
                        }}
                      />
                      {cardBtn}
                    </div>
                  );
                })}
              </div>
            </section>
          )}

          {viewMode === "next30" && (
            <>
              {renderBulkActionsBar(next30VisibleIds)}
              <section className="calTableWrap" aria-label="Tabella prossimi 30 giorni">
                <table className="calMonthTable">
                  <thead>
                    <tr className="calTablePeriodRow">
                      <th colSpan={7}>
                        PROSSIMI 30 GIORNI ({formatDateIt(next30Days[0].iso)} – {formatDateIt(next30Days[next30Days.length - 1].iso)})
                      </th>
                    </tr>
                    <tr className="calTableColsRow">
                      <th className="colSelect" aria-label="Selezione" />
                      <th className="colDate">Data</th>
                      <th className="colTime">Orario (dalle – alle)</th>
                      <th className="colEvents">Evento, descrizione e luogo</th>
                      <th className="colTags">Tag</th>
                      <th className="colAnc">ANC</th>
                      <th className="colNotes">Note</th>
                    </tr>
                  </thead>
                  <tbody>
                    {next30Days.map((item, idx) => {
                      const showMonthRow = idx === 0 || item.month !== next30Days[idx - 1].month;
                      const dayEvents = filteredEvents.filter(ev => eventOccursOn(ev, item.iso));
                      const wdFull = WEEKDAYS_FULL[(item.dateObj.getDay() + 6) % 7];
                      return (
                        <React.Fragment key={item.iso}>
                          {showMonthRow && (
                            <tr className="calMonthDividerRow">
                              <td colSpan={7}>{MONTHS_IT[item.month].toUpperCase()} {item.year}</td>
                            </tr>
                          )}
                          {renderEventTableRows(
                            item.iso,
                            item.dayNum,
                            item.month,
                            item.year,
                            wdFull,
                            item.dateObj.getDay() === 0,
                            item.isToday,
                            dayEvents
                          )}
                        </React.Fragment>
                      );
                    })}
                  </tbody>
                </table>
              </section>
            </>
          )}

          {viewMode === "month" && (
            <section className="calGridWrap" aria-label={`Calendario mensile ${MONTHS_IT[cursorMonth]} ${cursorYear}`}>
              <div className="calGridHead">
                {WEEKDAYS_SHORT.map(wd => <div key={wd}>{wd}</div>)}
              </div>
              <div className="calGridBody">
                {monthCells.map(cell => {
                  const dayEvents = filteredEvents.filter(ev => eventOccursOn(ev, cell.date));
                  const isToday = cell.date === todayStr;
                  const isHoliday = dayEvents.some(e => e.category === "festivita");
                  return (
                    <div
                      key={cell.date}
                      ref={isToday ? monthTodayCellRef : undefined}
                      tabIndex={isToday ? -1 : undefined}
                      data-today-cell={isToday ? "true" : undefined}
                      className={[
                        "calCell",
                        cell.inMonth ? "" : "muted",
                        cell.isSunday ? "sunday" : "",
                        isToday ? "today" : "",
                        isHoliday ? "holiday" : "",
                        dragOverDate === cell.date ? "dragOver" : "",
                      ].filter(Boolean).join(" ")}
                      onDragOver={e => {
                        if (!writable || !dragEventId) return;
                        e.preventDefault();
                        if (dragOverDate !== cell.date) setDragOverDate(cell.date);
                      }}
                      onDragLeave={() => {
                        if (dragOverDate === cell.date) setDragOverDate("");
                      }}
                      onDrop={e => {
                        e.preventDefault();
                        const droppedId = e.dataTransfer.getData("text/plain") || dragEventId;
                        setDragOverDate("");
                        setDragEventId(null);
                        if (droppedId) handleMoveEvent(droppedId, cell.date);
                      }}
                    >
                      <div className="calCellTop">
                        <span className="calCellNum">{cell.day}</span>
                        {writable && (
                          <button
                            type="button"
                            className="calCellAdd"
                            title={`Aggiungi evento il ${formatDateIt(cell.date)}`}
                            onClick={() => openNewEvent(cell.date)}
                          >
                            +
                          </button>
                        )}
                      </div>
                      <div className="calCellEvents">
                        {dayEvents.map(ev => {
                          const hasConflict = conflictEventIds.has(ev.id);
                          const isDraft = ev.status === "da_confermare";
                          const isCancelled = ev.status === "annullato";
                          const bg = ev.category === "chiusura" ? "#dc2626" : ev.category === "matrimonio" ? "#cbd5e1" : (ev.spaceColor || "#e2e8f0");
                          const fg = contrastText(bg);
                          return (
                            <button
                              key={`${ev.id}-${cell.date}`}
                              type="button"
                              draggable={writable}
                              onDragStart={e => {
                                setDragEventId(ev.id);
                                e.dataTransfer.setData("text/plain", ev.id);
                              }}
                              onDragEnd={() => {
                                setDragEventId(null);
                                setDragOverDate("");
                              }}
                              className={[
                                "calEvChip",
                                isDraft ? "draft" : "",
                                isCancelled ? "cancelled" : "",
                                hasConflict ? "conflict" : "",
                              ].filter(Boolean).join(" ")}
                              style={{borderLeftColor: bg}}
                              onClick={() => openEditEvent(ev)}
                              title={`${ev.title}${getEventRooms(ev).length > 0 ? ` · ${getEventRooms(ev).join(", ")}` : ""}${ev.serviceNote ? ` · ${ev.serviceNote}` : ""}`}
                            >
                              <span className="calEvChipTop">
                                {ev.extended && ev.startDate === cell.date && <b>▶</b>}
                                {ev.extended && ev.endDate === cell.date && ev.startDate !== cell.date && <b>■</b>}
                                {!ev.extended && ev.startTime && <b>{ev.startTime}</b>}
                                <span className="calEvChipTitle">
                                  {ev.extended ? `${ev.startDate === cell.date ? "Apertura: " : "Chiusura: "}${ev.title}` : ev.title}
                                </span>
                              </span>
                              <span className="calEvChipMeta">
                                {getEventRooms(ev).map((spName, idxSp) => {
                                  const bgSp = resolveSpaceColor(spName, calState?.spaces || [], idxSp === 0 ? bg : "#e2e8f0");
                                  return (
                                    <span key={spName} className="calSpaceDot" style={{background: bgSp, color: contrastText(bgSp)}}>
                                      {spName}
                                    </span>
                                  );
                                })}
                                {ev.serviceNote && <span className="calAncTag">{ev.serviceNote}</span>}
                                {hasConflict && <span className="calConflictTag">⚠</span>}
                                {(() => {
                                  const evLock = getOtherEventLock(ev.id);
                                  return evLock ? (
                                    <span className="calLockBadge" title={`${evLock.holderName} sta modificando questo evento dalle ${evLock.startedHHMM || "--:--"}`}>
                                      🔒 In modifica: {evLock.holderName}
                                    </span>
                                  ) : null;
                                })()}
                              </span>
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  );
                })}
              </div>
              {writable && (
                <p className="calDragHint">
                  Suggerimento: puoi trascinare un evento su un altro giorno per spostarlo mantenendo intatta la durata multi-giorno.
                </p>
              )}
            </section>
          )}

          {viewMode === "table" && (
            <>
              {renderBulkActionsBar(tableVisibleIds)}
              <section className="calTableWrap" aria-label={`Tabella mensile ${MONTHS_IT[cursorMonth]} ${cursorYear}`}>
                <table className="calMonthTable">
                  <thead>
                    <tr className="calTablePeriodRow">
                      <th colSpan={7}>{MONTHS_IT[cursorMonth].toUpperCase()} {cursorYear}</th>
                    </tr>
                    <tr className="calTableColsRow">
                      <th className="colSelect" aria-label="Selezione" />
                      <th className="colDate">Data</th>
                      <th className="colTime">Orario (dalle – alle)</th>
                      <th className="colEvents">Evento, descrizione e luogo</th>
                      <th className="colTags">Tag</th>
                      <th className="colAnc">ANC</th>
                      <th className="colNotes">Note</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Array.from({length: monthDaysCount}, (_, i) => {
                      const dayNum = i + 1;
                      const dObj = new Date(cursorYear, cursorMonth, dayNum);
                      const dIso = isoDate(cursorYear, cursorMonth, dayNum);
                      const wdFull = WEEKDAYS_FULL[(dObj.getDay() + 6) % 7];
                      const dayEvents = filteredEvents.filter(ev => eventOccursOn(ev, dIso));
                      return (
                        <React.Fragment key={dIso}>
                          {renderEventTableRows(
                            dIso,
                            dayNum,
                            cursorMonth,
                            cursorYear,
                            wdFull,
                            dObj.getDay() === 0,
                            dIso === todayStr,
                            dayEvents
                          )}
                        </React.Fragment>
                      );
                    })}
                  </tbody>
                </table>
              </section>
            </>
          )}

          {viewMode === "list" && (
            <section className="calListWrap" aria-label="Elenco eventi calendario">
              {(calState.events.length > 0 || listDateFrom || listDateTo) && (
                <div className="calListDateRangeBar" role="region" aria-label="Filtro intervallo date">
                  <span className="calQuickSpaceLabel">Intervallo date:</span>
                  <label className="calDateRangeField">
                    <span>Da data</span>
                    <input
                      type="date"
                      aria-label="Da data"
                      value={listDateFrom}
                      max={listDateTo || undefined}
                      onChange={e => setListDateFrom(e.target.value)}
                    />
                  </label>
                  <label className="calDateRangeField">
                    <span>A data</span>
                    <input
                      type="date"
                      aria-label="A data"
                      value={listDateTo}
                      min={listDateFrom || undefined}
                      onChange={e => setListDateTo(e.target.value)}
                    />
                  </label>
                  {(listDateFrom || listDateTo) && (
                    <button
                      type="button"
                      className="btn plain small"
                      onClick={() => {
                        setListDateFrom("");
                        setListDateTo("");
                      }}
                    >
                      Azzera date
                    </button>
                  )}
                </div>
              )}

              {renderBulkActionsBar(listVisibleIds)}

              {listEvents.length === 0 ? (
                <div className="calEmptyList">
                  <strong>Nessun evento trovato</strong>
                  <p>
                    {calState.events.length === 0
                      ? "Il calendario è ancora vuoto: aggiungi un evento oppure usa «Importa file» per caricare il calendario."
                      : "Prova a modificare o azzerare i filtri di ricerca."}
                  </p>
                </div>
              ) : (
                <div className="calListGrid">
                  {listEvents.map(ev => {
                    const isChecked = Boolean(selectedListIds[ev.id]);
                    const isTodayCard = ev.startDate <= todayStr && (ev.endDate || ev.startDate) >= todayStr;
                    return (
                      <div
                        key={ev.id}
                        className={`calListCard ${ev.status === "da_confermare" ? "draft" : ""} ${isChecked ? "selected" : ""} ${isTodayCard ? "todayCard" : ""}`}
                      >
                        <div className="calListCheckCol">
                          <input
                            type="checkbox"
                            checked={isChecked}
                            aria-label={`Seleziona ${ev.title}`}
                            onChange={e => {
                              const checked = e.target.checked;
                              setSelectedListIds(prev => ({...prev, [ev.id]: checked}));
                            }}
                          />
                        </div>
                        <button
                          type="button"
                          className="calListCardBody"
                          onClick={() => openEditEvent(ev)}
                        >
                          <div className="calListDate">
                            <strong>{formatDateIt(ev.startDate)}</strong>
                            {ev.endDate !== ev.startDate && <small>→ {formatDateIt(ev.endDate)}</small>}
                            {formatEventTime(ev) && <span>{formatEventTime(ev)}</span>}
                            {isTodayCard && <span className="calTodayPill">OGGI</span>}
                          </div>
                          <div className="calListMain">
                            <strong>{ev.title}</strong>
                            {ev.extended && formatExtendedSchedule(ev.schedule) && (
                              <p className="calExtendedSched">{formatExtendedSchedule(ev.schedule)}</p>
                            )}
                            {ev.description && <p>{ev.description}</p>}
                            <div className="calTableEvBadges">
                              {ev.extended && <span className="calOpenBadge">PROLUNGATO</span>}
                              {getEventRooms(ev).map((spName, idxSp) => {
                                const bgSp = resolveSpaceColor(spName, calState?.spaces || [], idxSp === 0 ? (ev.spaceColor || "#e2e8f0") : "#e2e8f0");
                                return (
                                  <span
                                    key={spName}
                                    className="calSpacePill"
                                    style={{background: bgSp, color: contrastText(bgSp)}}
                                  >
                                    {spName}
                                  </span>
                                );
                              })}
                              <span className="calCatTag">{CATEGORY_LABELS[ev.category] || ev.category}</span>
                              {ev.nature && <span className="calSpanTag">{NATURE_LABELS[ev.nature]}</span>}
                              {ev.visibility === "privato" && <span className="calSpanTag">🔒 Privato</span>}
                              {(ev.tags || []).map(tag => <span key={tag} className="calSpanTag">#{tag}</span>)}
                              {(ev.ancRequested || ev.serviceNote) && <span className="calAncTag">{ev.ancNotes ? `ANC: ${ev.ancNotes}` : (ev.serviceNote || "ANC")}</span>}
                              {(() => {
                                const evLock = getOtherEventLock(ev.id);
                                return evLock ? (
                                  <span className="calLockBadge" title={`${evLock.holderName} sta modificando questo evento dalle ${evLock.startedHHMM || "--:--"}`}>
                                    🔒 In modifica: {evLock.holderName}
                                  </span>
                                ) : null;
                              })()}
                              {ev.status === "da_confermare" && <span className="calDraftBadge">Da confermare</span>}
                            </div>
                            <div className="calListAuditMeta">
                              <span title={formatAuditDetail(ev.created_by) || undefined}>
                                Inserito da: <strong>{getCreatorLabel(ev)}</strong>
                              </span>
                              {hasDistinctUpdater(ev) && (
                                <span title={formatAuditDetail(ev.updated_by) || undefined}>
                                  · Modificato da: <strong>{getUpdaterLabel(ev)}</strong>
                                </span>
                              )}
                            </div>
                          </div>
                        </button>
                      </div>
                    );
                  })}
                </div>
              )}
            </section>
          )}
        </>
      )}

      {/* --- Modale Crea / Modifica Evento --- */}
      {eventModalOpen && (
        <div className="dialogBackdrop" onMouseDown={e => {if (e.target === e.currentTarget) closeEventModal();}}>
          <div className="dialog calModal" role="dialog" aria-modal="true" aria-labelledby="calEventDialogTitle">
            <div className="dialogTop">
              <div>
                <div className="eyebrow">{eventDraft.id ? "MODIFICA EVENTO" : "NUOVO EVENTO"}</div>
                <h2 id="calEventDialogTitle">{eventDraft.id ? eventDraft.title : "Aggiungi evento al calendario"}</h2>
              </div>
              <button type="button" className="squareBtn" onClick={closeEventModal}>✕</button>
            </div>

            <form className="calFormGrid" onSubmit={handleSaveEvent} noValidate>
              {activeModalLock && (
                <div className="calBanner error full" role="alert">
                  <span>
                    🔒 <strong>{activeModalLock.holderName}</strong> sta modificando questo evento dalle{" "}
                    <strong>{activeModalLock.startedHHMM || "--:--"}</strong>. Attendi che termini la modifica.
                  </span>
                </div>
              )}

              {modalLockInfoNote && !activeModalLock && (
                <div className="calBanner ok full" role="status">
                  <span>{modalLockInfoNote}</span>
                </div>
              )}

              {saveFailure && (
                <div className="calBanner error calSaveErrorBanner full" role="alert">
                  <div className="calSaveErrorTitle">⚠ {saveFailure.title}</div>
                  <div className="calSaveErrorBody">
                    <span>
                      <strong>Causa:</strong> {saveFailure.cause}
                    </span>
                    <span>
                      <strong>Come risolvere:</strong> {saveFailure.resolution}
                    </span>
                  </div>
                  <div className="calSaveErrorActions">
                    <button
                      type="button"
                      className="btn primary small"
                      disabled={busy}
                      onClick={() => void executeSaveEvent()}
                    >
                      ↻ Riprova salvataggio
                    </button>
                    {saveFailure.code === "EVENT_MODIFIED" && eventDraft.id && (
                      <button
                        type="button"
                        className="btn light small"
                        disabled={busy}
                        onClick={() => void handleReloadConflictedEvent()}
                      >
                        Ricarica versione aggiornata
                      </button>
                    )}
                    <button
                      type="button"
                      className="btn light small"
                      onClick={() => void handleCopySaveDiagnostic()}
                    >
                      {copiedSaveDiag ? "✓ Dettaglio copiato" : "Copia dettaglio tecnico"}
                    </button>
                  </div>
                </div>
              )}

              <fieldset className="calFormFieldset" disabled={!canEditEvent}>
              <div className={`calReqInfoBanner full ${eventDraft.status === "da_confermare" ? "draft" : ""}`}>
                {eventDraft.status === "da_confermare" ? (
                  <span>
                    <strong>Stato Da confermare:</strong> sono obbligatori solo <strong>Titolo</strong>, <strong>Date</strong>,{" "}
                    <strong>Spazio / Sala</strong> e <strong>Note interne ufficio</strong>.
                  </span>
                ) : eventDraft.status === "annullato" ? (
                  <span><strong>Stato Annullato:</strong> l'evento non comparirà negli export né nei conflitti.</span>
                ) : (
                  <span>
                    <strong>Stato Confermato:</strong> compila tutti i campi contrassegnati con <strong>*</strong> (Titolo, Date, Orari, Spazio, Tipologia, Inquadramento, Visibilità, Organizzatore).
                  </span>
                )}
              </div>

              {formValidationError && (
                <div className="calBanner error full" role="alert">
                  <span>{formValidationError}</span>
                  {eventDraft.status === "confermato" && canEditEvent && (
                    <button
                      type="button"
                      className="btn light small"
                      onClick={() => {
                        setEventDraft(p => ({...p, status: "da_confermare"}));
                        setFormValidationError("");
                      }}
                    >
                      Passa a «Da confermare»
                    </button>
                  )}
                </div>
              )}

              <label className="calField full">
                <span>Titolo evento *</span>
                <input
                  required
                  disabled={!writable}
                  value={eventDraft.title}
                  onChange={e => setEventDraft(p => ({...p, title: e.target.value}))}
                  placeholder="Es. Concerto di Natale / Mostra Isola del Garda / Matrimonio"
                />
              </label>

              <label className="calField">
                <span>Data inizio *</span>
                <input
                  type="date"
                  required
                  disabled={!writable}
                  value={eventDraft.startDate}
                  onChange={e => {
                    const v = e.target.value;
                    setEventDraft(p => ({...p, startDate: v, endDate: p.endDate < v ? v : p.endDate}));
                  }}
                />
              </label>
              <label className="calField">
                <span>Data fine *</span>
                <input
                  type="date"
                  required
                  disabled={!writable}
                  min={eventDraft.startDate}
                  value={eventDraft.endDate}
                  onChange={e => {
                    const v = e.target.value;
                    setEventDraft(p => ({...p, endDate: v, extended: v > p.startDate ? p.extended : false}));
                  }}
                />
              </label>

              {eventDraft.endDate > eventDraft.startDate && (
                <div className="calExtendedToggleBox full">
                  <label className="calAncCheck">
                    <input
                      type="checkbox"
                      disabled={!writable}
                      checked={eventDraft.extended}
                      onChange={e => setEventDraft(p => ({...p, extended: e.target.checked}))}
                    />
                    <span>Evento prolungato / continuativo (es. mercatini di Natale, pista di pattinaggio, mostre)</span>
                  </label>
                  <small>
                    Compare in una fascia dedicata in cima al mese (e come apertura/chiusura sui due giorni) con orari diversi tra feriali, sabato e festivi.
                  </small>
                </div>
              )}

              {eventDraft.extended && eventDraft.endDate > eventDraft.startDate ? (
                <div className="calScheduleBox full" aria-label="Orari evento prolungato">
                  <div className="calScheduleHead">
                    <strong>Orari di apertura (lascia vuoto se chiuso)</strong>
                  </div>
                  <div className="calScheduleRow">
                    <span>Lun – Ven</span>
                    <input
                      type="time"
                      aria-label="Orario inizio Lun-Ven"
                      disabled={!writable}
                      value={eventDraft.schedule.weekday.start}
                      onChange={e => setEventDraft(p => ({...p, schedule: {...p.schedule, weekday: {...p.schedule.weekday, start: e.target.value}}}))}
                    />
                    <span>–</span>
                    <input
                      type="time"
                      aria-label="Orario fine Lun-Ven"
                      disabled={!writable}
                      value={eventDraft.schedule.weekday.end}
                      onChange={e => setEventDraft(p => ({...p, schedule: {...p.schedule, weekday: {...p.schedule.weekday, end: e.target.value}}}))}
                    />
                  </div>
                  <div className="calScheduleRow">
                    <span>Sabato</span>
                    <input
                      type="time"
                      aria-label="Orario inizio Sabato"
                      disabled={!writable}
                      value={eventDraft.schedule.saturday.start}
                      onChange={e => setEventDraft(p => ({...p, schedule: {...p.schedule, saturday: {...p.schedule.saturday, start: e.target.value}}}))}
                    />
                    <span>–</span>
                    <input
                      type="time"
                      aria-label="Orario fine Sabato"
                      disabled={!writable}
                      value={eventDraft.schedule.saturday.end}
                      onChange={e => setEventDraft(p => ({...p, schedule: {...p.schedule, saturday: {...p.schedule.saturday, end: e.target.value}}}))}
                    />
                  </div>
                  <div className="calScheduleRow">
                    <span>Domenica e festivi</span>
                    <input
                      type="time"
                      aria-label="Orario inizio Domenica e festivi"
                      disabled={!writable}
                      value={eventDraft.schedule.holiday.start}
                      onChange={e => setEventDraft(p => ({...p, schedule: {...p.schedule, holiday: {...p.schedule.holiday, start: e.target.value}}}))}
                    />
                    <span>–</span>
                    <input
                      type="time"
                      aria-label="Orario fine Domenica e festivi"
                      disabled={!writable}
                      value={eventDraft.schedule.holiday.end}
                      onChange={e => setEventDraft(p => ({...p, schedule: {...p.schedule, holiday: {...p.schedule.holiday, end: e.target.value}}}))}
                    />
                  </div>
                  <label className="calField">
                    <span>Eccezioni / note orari (opzionale)</span>
                    <input
                      disabled={!writable}
                      value={eventDraft.schedule.exceptions}
                      onChange={e => setEventDraft(p => ({...p, schedule: {...p.schedule, exceptions: e.target.value}}))}
                      placeholder="Es. 25 dicembre chiuso · 31 dicembre aperto fino alle 01:00"
                    />
                  </label>
                </div>
              ) : (
                <>
                  <label className="calField">
                    <span>Ora inizio {eventDraft.status === "confermato" && eventDraft.category !== "festivita" ? "*" : ""}</span>
                    <input
                      type="time"
                      aria-label="Ora inizio"
                      disabled={!writable}
                      value={eventDraft.startTime}
                      onChange={e => setEventDraft(p => ({...p, startTime: e.target.value}))}
                    />
                  </label>
                  <label className="calField">
                    <span>Ora fine {eventDraft.status === "confermato" && eventDraft.category !== "festivita" ? "*" : ""}</span>
                    <input
                      type="time"
                      aria-label="Ora fine"
                      disabled={!writable}
                      value={eventDraft.endTime}
                      onChange={e => setEventDraft(p => ({...p, endTime: e.target.value}))}
                    />
                  </label>
                </>
              )}

              <div className="calField">
                <span>Spazi / Sale {eventDraft.status !== "annullato" ? "*" : ""} (selezione multipla o Altro)</span>
                <MultiSpaceCombobox
                  spaces={calState?.spaces || []}
                  selectedSpaces={eventDraft.spaces}
                  onChange={handleSpacesSelectInForm}
                  disabled={!writable}
                  placeholder="Inizia a scrivere per aggiungere spazi (es. Biblioteca, Sala…)"
                  ariaLabel="Spazio o sala evento"
                  allowOther
                  otherMode={spaceOtherMode}
                  otherText={spaceOtherText}
                  otherColor={spaceOtherColor}
                  onOtherModeChange={setSpaceOtherMode}
                  onOtherTextChange={setSpaceOtherText}
                  onOtherColorChange={setSpaceOtherColor}
                />
              </div>
              <div className="calField">
                <span>Piano B (riservata in caso di pioggia)</span>
                <SpaceCombobox
                  spaces={calState?.spaces || []}
                  value={eventDraft.backupSpace}
                  onChange={v => setEventDraft(p => ({...p, backupSpace: v}))}
                  disabled={!writable}
                  placeholder="Scrivi per cercare la sala di riserva…"
                  emptyLabel="Nessuna"
                  ariaLabel="Piano B sala di riserva"
                />
              </div>

              <label className="calField">
                <span>Tipologia {eventDraft.status === "confermato" ? "*" : ""} (cos'è)</span>
                <select
                  disabled={!writable}
                  value={eventDraft.category}
                  onChange={e => {
                    const cat = e.target.value as CalendarCategory;
                    const forcePrivate = cat === "matrimonio" || cat === "condominiale" || cat === "chiusura";
                    setEventDraft(p => ({
                      ...p,
                      category: cat,
                      nature: cat === "matrimonio" || cat === "condominiale" ? "terzi" : cat === "chiusura" ? "istituzionale" : p.nature,
                      visibility: forcePrivate ? "privato" : p.visibility,
                    }));
                  }}
                >
                  {(Object.keys(CATEGORY_LABELS) as CalendarCategory[]).map(cat => (
                    <option key={cat} value={cat}>{CATEGORY_LABELS[cat]}</option>
                  ))}
                </select>
              </label>
              <label className="calField">
                <span>Inquadramento amministrativo {eventDraft.status === "confermato" ? "*" : ""}</span>
                <select
                  disabled={!writable}
                  value={eventDraft.nature}
                  onChange={e => {
                    const nat = e.target.value as CalendarNature;
                    const forcePrivate = eventDraft.category === "matrimonio" || eventDraft.category === "condominiale" || eventDraft.category === "chiusura";
                    setEventDraft(p => ({
                      ...p,
                      nature: nat,
                      visibility: forcePrivate ? "privato" : nat === "istituzionale" ? "privato" : (nat === "comunale" || nat === "patrocinata" ? "pubblico" : p.visibility),
                    }));
                  }}
                >
                  {(Object.keys(NATURE_LABELS) as CalendarNature[]).map(nat => (
                    <option key={nat} value={nat}>{NATURE_LABELS[nat]}</option>
                  ))}
                </select>
              </label>

              <div className="calField">
                <span>Visibilità {eventDraft.status === "confermato" ? "*" : ""} (PDF pubblico vs uso interno)</span>
                <div className="calVisToggle" role="group" aria-label="Visibilità evento">
                  <button
                    type="button"
                    disabled={!writable || eventDraft.category === "matrimonio" || eventDraft.category === "condominiale" || eventDraft.category === "chiusura"}
                    className={eventDraft.visibility === "pubblico" ? "active public" : ""}
                    onClick={() => setEventDraft(p => ({...p, visibility: "pubblico"}))}
                  >
                    🌐 {VISIBILITY_LABELS.pubblico}
                  </button>
                  <button
                    type="button"
                    disabled={!writable}
                    className={eventDraft.visibility === "privato" ? "active private" : ""}
                    onClick={() => setEventDraft(p => ({...p, visibility: "privato"}))}
                  >
                    🔒 {VISIBILITY_LABELS.privato}
                  </button>
                </div>
              </div>
              <label className="calField">
                <span>Stato</span>
                <select
                  disabled={!writable}
                  value={eventDraft.status}
                  onChange={e => setEventDraft(p => ({...p, status: e.target.value as CalendarStatus}))}
                >
                  {(Object.keys(STATUS_LABELS) as CalendarStatus[]).map(st => (
                    <option key={st} value={st}>{STATUS_LABELS[st]}</option>
                  ))}
                </select>
              </label>

              <label className="calField">
                <span>Funzione collegata (ambito)</span>
                <select
                  disabled={!writable}
                  value={eventDraft.domain}
                  onChange={e => setEventDraft(p => ({...p, domain: e.target.value as CalendarDomain}))}
                >
                  {(Object.keys(DOMAIN_LABELS) as CalendarDomain[]).map(dom => (
                    <option key={dom} value={dom}>{DOMAIN_LABELS[dom]}</option>
                  ))}
                </select>
              </label>
              <label className="calField">
                <span>Apertura / Allestimento</span>
                <input
                  disabled={!writable}
                  value={eventDraft.openingTime}
                  onChange={e => setEventDraft(p => ({...p, openingTime: e.target.value}))}
                  placeholder="Es. Dalle 18:00 alle 22:00 apertura"
                />
              </label>

              <div className="calField full">
                <span>Organizzatore {eventDraft.status === "confermato" ? "*" : ""}</span>
                <div className="calOrganizerRow">
                  <select
                    aria-label="Organizzatore evento"
                    disabled={!writable}
                    value={organizerMode}
                    onChange={e => {
                      const val = e.target.value as OrganizerChoice;
                      setOrganizerMode(val);
                      if (val === "Comune" || val === "Fondazione") {
                        setEventDraft(p => ({...p, organizer: val}));
                      } else if (val === "") {
                        setEventDraft(p => ({...p, organizer: ""}));
                      } else {
                        setEventDraft(p => ({...p, organizer: organizerOtherText}));
                      }
                    }}
                  >
                    <option value="">Seleziona organizzatore…</option>
                    <option value="Comune">Comune</option>
                    <option value="Fondazione">Fondazione</option>
                    <option value="Altro">Altro (specifica)</option>
                  </select>
                  {organizerMode === "Altro" && (
                    <input
                      aria-label="Specifica altro organizzatore"
                      disabled={!writable}
                      value={organizerOtherText}
                      onChange={e => {
                        setOrganizerOtherText(e.target.value);
                        setEventDraft(p => ({...p, organizer: e.target.value}));
                      }}
                      placeholder="Specifica associazione, ente o privato (es. Comitato Centro Sociale, CPS, Banda di Salò)…"
                    />
                  )}
                </div>
              </div>

              <div className="calField full">
                <span>Tag opzionali (es. Sport, Cultura, rassegne, gruppi)</span>
                <div className="calTagRow">
                  {PRESET_TAGS.map(tag => {
                    const active = eventDraft.tags.some(t => t.toLowerCase() === tag.toLowerCase());
                    return (
                      <button
                        key={tag}
                        type="button"
                        disabled={!writable}
                        className={`calTagBtn ${active ? "active" : ""}`}
                        onClick={() => {
                          setEventDraft(p => ({
                            ...p,
                            tags: active
                              ? p.tags.filter(t => t.toLowerCase() !== tag.toLowerCase())
                              : [...p.tags, tag],
                          }));
                        }}
                      >
                        {active ? "✓ " : "+ "}{tag}
                      </button>
                    );
                  })}
                </div>
                {writable && (
                  <div className="calTagAddRow">
                    <input
                      value={tagInput}
                      onChange={e => setTagInput(e.target.value)}
                      placeholder="Aggiungi un tag personalizzato…"
                      onKeyDown={e => {
                        if (e.key === "Enter" && tagInput.trim()) {
                          e.preventDefault();
                          const clean = tagInput.trim();
                          if (!eventDraft.tags.some(t => t.toLowerCase() === clean.toLowerCase())) {
                            setEventDraft(p => ({...p, tags: [...p.tags, clean]}));
                          }
                          setTagInput("");
                        }
                      }}
                    />
                    <button
                      type="button"
                      className="btn light small"
                      disabled={!tagInput.trim()}
                      onClick={() => {
                        const clean = tagInput.trim();
                        if (clean && !eventDraft.tags.some(t => t.toLowerCase() === clean.toLowerCase())) {
                          setEventDraft(p => ({...p, tags: [...p.tags, clean]}));
                        }
                        setTagInput("");
                      }}
                    >
                      + Tag
                    </button>
                  </div>
                )}
                {eventDraft.tags.filter(t => !PRESET_TAGS.some(pt => pt.toLowerCase() === t.toLowerCase())).length > 0 && (
                  <div className="calTagRow">
                    {eventDraft.tags
                      .filter(t => !PRESET_TAGS.some(pt => pt.toLowerCase() === t.toLowerCase()))
                      .map(t => (
                        <button
                          key={t}
                          type="button"
                          disabled={!writable}
                          className="calTagBtn active"
                          onClick={() => setEventDraft(p => ({...p, tags: p.tags.filter(x => x !== t)}))}
                        >
                          {t} ✕
                        </button>
                      ))}
                  </div>
                )}
              </div>

              <div className="calAncBox full">
                <label className="calAncCheck">
                  <input
                    type="checkbox"
                    disabled={!writable}
                    checked={eventDraft.ancRequested}
                    onChange={e => setEventDraft(p => ({...p, ancRequested: e.target.checked, ancNotes: e.target.checked ? p.ancNotes : ""}))}
                  />
                  <span>Richiesta ANC (includi questo evento nel file dedicato per ANC)</span>
                </label>
                {eventDraft.ancRequested && (
                  <div className="calField">
                    <span>Note per ANC</span>
                    <input
                      disabled={!writable}
                      value={eventDraft.ancNotes}
                      aria-label="Note per ANC"
                      onChange={e => setEventDraft(p => ({...p, ancNotes: e.target.value}))}
                      placeholder="Es. Solo apertura ore 17:30 · Presidio uscita"
                    />
                    {writable && (
                      <div className="calQuickChips">
                        {ANC_QUICK_TAGS.map(chip => (
                          <button
                            key={chip}
                            type="button"
                            onClick={() => setEventDraft(p => ({...p, ancNotes: chip}))}
                          >
                            {chip}
                          </button>
                        ))}
                      </div>
                    )}
                    <label className="calAncCheck calAncNotifCheck">
                      <input
                        type="checkbox"
                        disabled={!writable}
                        checked={eventDraft.ancNotified}
                        onChange={e => setEventDraft(p => ({
                          ...p,
                          ancNotified: e.target.checked,
                          ancNotifiedAt: e.target.checked ? (p.ancNotifiedAt || new Date().toISOString().slice(0, 19)) : "",
                        }))}
                      />
                      <span>
                        Già notificato ad ANC
                        {eventDraft.ancNotified && eventDraft.ancNotifiedAt ? ` (${formatDateTimeIt(eventDraft.ancNotifiedAt)})` : ""}
                      </span>
                    </label>
                  </div>
                )}
              </div>

              <label className="calField full">
                <span>Descrizione / Dettagli</span>
                <textarea
                  rows={3}
                  disabled={!writable}
                  value={eventDraft.description}
                  onChange={e => setEventDraft(p => ({...p, description: e.target.value}))}
                  placeholder="Programma, relatori, punto di partenza…"
                />
              </label>

              <label className="calField full">
                <span>
                  Note interne ufficio {eventDraft.status === "da_confermare" ? "*" : ""} (escluse dal PDF pubblico)
                </span>
                <input
                  aria-label="Note interne ufficio"
                  disabled={!writable}
                  value={eventDraft.internalNotes}
                  onChange={e => setEventDraft(p => ({...p, internalNotes: e.target.value}))}
                  placeholder={eventDraft.status === "da_confermare" ? "Obbligatorio per bozze: indica cosa manca o chi deve confermare" : "Note riservate per gli uffici"}
                />
              </label>

              {!eventDraft.id && writable && (
                <label className="calField">
                  <span>Ripeti ogni settimana (n. date)</span>
                  <input
                    type="number"
                    min={1}
                    max={26}
                    value={eventDraft.repeatWeeks}
                    onChange={e => setEventDraft(p => ({...p, repeatWeeks: Number(e.target.value) || 1}))}
                  />
                </label>
              )}

              {eventDraft.id && (
                <div className="calEventAuditBox full" aria-label="Tracciamento autore evento">
                  <div className="calEventAuditRow">
                    <span>
                      Inserito da: <strong>{editingAudit?.created_by?.full_name?.trim() || UNKNOWN_AUTHOR_LABEL}</strong>
                    </span>
                    {formatAuditDetail(editingAudit?.created_by) && (
                      <small>{formatAuditDetail(editingAudit?.created_by)}</small>
                    )}
                  </div>
                  {editingAudit?.updated_by?.full_name?.trim() && (
                    <div className="calEventAuditRow">
                      <span>
                        Modificato da: <strong>{editingAudit.updated_by.full_name}</strong>
                      </span>
                      {formatAuditDetail(editingAudit.updated_by) && (
                        <small>{formatAuditDetail(editingAudit.updated_by)}</small>
                      )}
                    </div>
                  )}
                </div>
              )}

              </fieldset>

              <div className="dialogActions calModalActions full">
                {eventDraft.id && canEditEvent && (
                  <button type="button" className="btn danger small" disabled={busy} onClick={handleDeleteEvent}>
                    Elimina evento
                  </button>
                )}
                <div className="calModalRightActions">
                  <button type="button" className="btn light" onClick={closeEventModal}>Chiudi</button>
                  {canEditEvent && (
                    <button type="submit" className="btn primary" disabled={busy}>
                      {busy ? "Salvataggio…" : eventDraft.id ? "Salva modifiche" : "Aggiungi evento"}
                    </button>
                  )}
                </div>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* --- Modale Importazione Multi-formato --- */}
      {importModalOpen && (
        <div className="dialogBackdrop" onMouseDown={e => {if (e.target === e.currentTarget) setImportModalOpen(false);}}>
          <div className="dialog calModal" role="dialog" aria-modal="true" aria-labelledby="calImportDialogTitle">
            <div className="dialogTop">
              <div>
                <div className="eyebrow">IMPORTA CALENDARIO O SINGOLI EVENTI</div>
                <h2 id="calImportDialogTitle">Importa file nel calendario</h2>
              </div>
              <button type="button" className="squareBtn" onClick={() => setImportModalOpen(false)}>✕</button>
            </div>
            <p>
              Trascina qui o seleziona un intero calendario o un singolo invito nei formati{" "}
              <strong>PDF</strong>, <strong>PDF firmato (.pdf.p7m / .p7m)</strong>, <strong>Word (.docx)</strong>,{" "}
              <strong>Excel (.xlsx/.xlsm)</strong>, <strong>iCalendar (.ics/.ical/.vcs)</strong>, <strong>CSV/TSV</strong>,{" "}
              <strong>JSON</strong> o <strong>XML</strong>. Il sistema usa il motore locale offline quando la struttura è nota
              e passa automaticamente all'AI (con <strong>OCR locale prima dell'AI</strong> sui PDF scansionati) solo per documenti non strutturati.
            </p>
            <div
              className={`calImportDropzone ${importDragActive ? "dragOver" : ""}`}
              onDragOver={e => {
                e.preventDefault();
                if (!busy && !importDragActive) setImportDragActive(true);
              }}
              onDragLeave={() => setImportDragActive(false)}
              onDrop={e => {
                e.preventDefault();
                setImportDragActive(false);
                if (busy) return;
                const dropped = e.dataTransfer?.files?.[0] || null;
                if (dropped) void handleSelectImportFile(dropped, "auto");
              }}
            >
              <div className="calImportPicker">
                <input
                  ref={importInputRef}
                  type="file"
                  accept={IMPORT_FILE_ACCEPT}
                  style={{display: "none"}}
                  onChange={e => {
                    handleSelectImportFile(e.target.files?.[0] || null, "auto");
                    e.target.value = "";
                  }}
                />
                <button type="button" className="btn light" disabled={busy} onClick={() => importInputRef.current?.click()}>
                  📄 {importFile ? `Cambia file (${importFile.name})` : "Scegli o trascina qui un file calendario…"}
                </button>
                {importFile && importPreview && importPreview.engineUsed !== "ai" && (
                  <button
                    type="button"
                    className="btn light small"
                    disabled={busy}
                    onClick={() => handleSelectImportFile(importFile, "ai")}
                    title="Riesegui l'estrazione del documento con l'AI configurata nelle Impostazioni (su PDF esegue prima l'OCR locale)"
                  >
                    ✨ Riprova con AI
                  </button>
                )}
              </div>
              <small className="calImportDropHint">
                Supporta drag-and-drop per .docx, .pdf, .pdf.p7m/.p7m, .xlsx, .ics/.ical/.vcs, .json, .xml e .csv
              </small>
            </div>

            {importPreview && (
              <div className="calImportPreviewBox">
                <div className="calImportBadges">
                  <span className="calImportBadge">
                    {importPreview.detectedFormat || importPreview.sourceKind.toUpperCase()}
                  </span>
                  {importPreview.extractedFromP7m && (
                    <span className="calImportBadge p7m">🔏 Sbustato da .p7m</span>
                  )}
                  {importPreview.engineUsed === "ai" ? (
                    <span className="calImportBadge ai">
                      ✨ Estrazione AI
                      {importPreview.providerUsed || importPreview.modelUsed
                        ? ` · ${[importPreview.providerUsed, importPreview.modelUsed].filter(Boolean).join(" ")}`
                        : ""}
                    </span>
                  ) : (
                    <span className="calImportBadge">⚡ Motore locale</span>
                  )}
                  {importPreview.ocrUsed && (
                    <span className="calImportBadge ocr">🔍 OCR locale eseguito</span>
                  )}
                </div>

                {importPreview.aiReason && (
                  <p className="calImportReason">{importPreview.aiReason}</p>
                )}

                {importPreview.warnings && importPreview.warnings.length > 0 && (
                  <div className="calImportWarnings" role="status">
                    {importPreview.warnings.map((w, idx) => (
                      <div key={idx}>⚠ {w}</div>
                    ))}
                  </div>
                )}

                <div className="calImportStats">
                  <span>Eventi letti: <strong>{importPreview.parsedCount}</strong></span>
                  <span>Nuovi: <strong>{importPreview.newCount}</strong></span>
                  <span>Già presenti (saltati): <strong>{importPreview.duplicateCount}</strong></span>
                  <span>Selezionati: <strong>{selectedVisibleImportEvents.length}</strong></span>
                </div>

                {importCandidateEvents.length > 0 && (
                  <div className="calImportFilters">
                    <input
                      type="text"
                      value={importSearch}
                      onChange={e => setImportSearch(e.target.value)}
                      placeholder="Filtra anteprima…"
                      aria-label="Filtra eventi in anteprima importazione"
                    />
                    <label>
                      Da
                      <input
                        type="date"
                        value={importDateFrom}
                        onChange={e => setImportDateFrom(e.target.value)}
                        aria-label="Importa dalla data"
                      />
                    </label>
                    <label>
                      A
                      <input
                        type="date"
                        value={importDateTo}
                        onChange={e => setImportDateTo(e.target.value)}
                        aria-label="Importa fino alla data"
                      />
                    </label>
                    <button
                      type="button"
                      className="btn plain small"
                      onClick={() => setImportDateFrom(prev => (prev ? "" : todayIso()))}
                    >
                      {importDateFrom ? "Tutte le date" : "Da oggi"}
                    </button>
                    {importCancelledCount > 0 && (
                      <label>
                        <input
                          type="checkbox"
                          checked={importIncludeCancelled}
                          onChange={e => setImportIncludeCancelled(e.target.checked)}
                        />
                        Includi annullati ({importCancelledCount})
                      </label>
                    )}
                    <div className="calImportBulkBtns">
                      <button
                        type="button"
                        className="btn plain small"
                        onClick={() => {
                          setImportSelectedIds(prev => {
                            const next = {...prev};
                            visibleImportEvents.forEach(({key}) => { next[key] = true; });
                            return next;
                          });
                        }}
                      >
                        Seleziona visibili
                      </button>
                      <button
                        type="button"
                        className="btn plain small"
                        onClick={() => {
                          setImportSelectedIds(prev => {
                            const next = {...prev};
                            visibleImportEvents.forEach(({key}) => { next[key] = false; });
                            return next;
                          });
                        }}
                      >
                        Deseleziona
                      </button>
                    </div>
                  </div>
                )}

                {visibleImportEvents.length > 0 ? (
                  <div className="calImportList">
                    {visibleImportEvents.map(({key, event: item}) => (
                      <div key={key} className={`calImportRow ${item.status === "annullato" ? "cancelled" : ""}`}>
                        <input
                          type="checkbox"
                          checked={Boolean(importSelectedIds[key])}
                          aria-label={`Seleziona ${item.title}`}
                          onChange={e => {
                            const checked = e.target.checked;
                            setImportSelectedIds(prev => ({...prev, [key]: checked}));
                          }}
                        />
                        <span>
                          {formatDateIt(item.startDate)}
                          {item.endDate !== item.startDate ? ` → ${formatDateIt(item.endDate)}` : ""}
                          {item.startTime ? ` · ${item.startTime}${item.endTime ? `–${item.endTime}` : ""}` : ""}
                        </span>
                        <div className="calImportRowTitle">
                          <strong title={item.title}>{item.title}</strong>
                          {(item.organizer || item.ancRequested) && (
                            <span className="calImportRowMeta">
                              {[item.organizer, item.ancRequested ? "ANC" : ""].filter(Boolean).join(" · ")}
                            </span>
                          )}
                        </div>
                        <span>{item.space || "—"}</span>
                        <span>{STATUS_LABELS[item.status] || "Confermato"}</span>
                        <button
                          type="button"
                          className="btn plain small"
                          onClick={() => handleOpenImportedInModal(item)}
                          title="Apri questo evento nel modulo completo prima di salvarlo"
                        >
                          Apri nel modulo
                        </button>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="calImportReason">
                    {importCandidateEvents.length === 0
                      ? "Nessun nuovo evento da importare."
                      : "Nessun evento corrisponde ai filtri selezionati."}
                  </p>
                )}
              </div>
            )}

            <div className="dialogActions">
              <button type="button" className="btn light" onClick={() => setImportModalOpen(false)}>Annulla</button>
              <button
                type="button"
                className="btn primary"
                disabled={busy || !importPreview || selectedVisibleImportEvents.length === 0}
                onClick={handleCommitImport}
              >
                {busy
                  ? "Importazione…"
                  : `Importa ${selectedVisibleImportEvents.length} ${selectedVisibleImportEvents.length === 1 ? "evento" : "eventi"} in SharePoint`}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* --- Modale Time-Machine Backup & Ripristino (30 giorni in SharePoint) --- */}
      {backupModalOpen && (() => {
        const snapshots = calState?.trash || [];
        const activeSnap = snapshots.find(s => s.id === selectedBackupId) || snapshots[0];
        return (
          <div className="dialogBackdrop" onMouseDown={e => {if (e.target === e.currentTarget) setBackupModalOpen(false);}}>
            <div className="dialog calModal" role="dialog" aria-modal="true" aria-labelledby="calBackupDialogTitle">
              <div className="dialogTop">
                <div>
                  <div className="eyebrow">TIME MACHINE SHAREPOINT · RETENTION 30 GIORNI</div>
                  <h2 id="calBackupDialogTitle">Cronologia backup e ripristino</h2>
                </div>
                <button type="button" className="squareBtn" onClick={() => setBackupModalOpen(false)}>✕</button>
              </div>
              <p>
                I backup vengono salvati nella cartella SharePoint condivisa (<code>_dati_calendario/_backup_eventi/</code>) con data e ora esatta
                e vengono eliminati automaticamente dopo <strong>30 giorni</strong>.
              </p>

              {snapshots.length === 0 ? (
                <div className="calEmptyList">
                  <strong>Nessun backup disponibile</strong>
                  <p>I backup completi vengono creati automaticamente all&apos;avvio, alla chiusura dell&apos;applicazione e prima di «Elimina tutti», con conservazione di 30 giorni.</p>
                </div>
              ) : (
                <div className="calTimeMachineLayout">
                  <div className="calTmTimeline" role="listbox" aria-label="Elenco backup disponibili">
                    {snapshots.map(snap => {
                      const isSel = activeSnap?.id === snap.id;
                      const originLabel =
                        snap.origin === "startup"
                          ? "Avvio app"
                          : snap.origin === "shutdown"
                            ? "Chiusura app"
                            : snap.origin === "clear_all"
                              ? "Prima di Elimina tutti"
                              : "";
                      return (
                        <button
                          key={snap.id}
                          type="button"
                          role="option"
                          aria-selected={isSel}
                          className={`calTmItem ${isSel ? "active" : ""}`}
                          onClick={() => handleSelectBackupSnapshot(snap)}
                        >
                          <div className="calTmItemTop">
                            <strong>{formatDateTimeExactIt(snap.createdAt)}</strong>
                            <span className="calTmExpiryPill">
                              {snap.daysLeft === 0 ? "Scade oggi" : `${snap.daysLeft} gg`}
                            </span>
                          </div>
                          <div className="calTmItemMeta">
                            <span>{snap.eventCount} {snap.eventCount === 1 ? "evento" : "eventi"}{originLabel ? ` · ${originLabel}` : ""}</span>
                            {snap.years && snap.years.length > 0 && <span>Anni: {snap.years.join(", ")}</span>}
                          </div>
                        </button>
                      );
                    })}
                  </div>

                  {activeSnap && (
                    <div className="calTmDetail">
                      <div className="calTmDetailHead">
                        <div>
                          <strong>Snapshot del {formatDateTimeExactIt(activeSnap.createdAt)}</strong>
                          <small>
                            Scadenza automatica: {formatDateTimeIt(activeSnap.expiresAt)} · {activeSnap.eventCount} eventi
                          </small>
                        </div>
                        {writable && (
                          <div className="calConflictRowBtns">
                            <button
                              type="button"
                              className="btn primary small"
                              disabled={busy}
                              onClick={() => handleRestoreBackup(activeSnap)}
                            >
                              ↺ Ripristina questo backup
                            </button>
                            <button
                              type="button"
                              className="btn danger small"
                              disabled={busy}
                              onClick={() => handleDeleteBackup(activeSnap)}
                            >
                              🗑 Elimina definitivamente
                            </button>
                          </div>
                        )}
                      </div>

                      <div className="calTmEventList" aria-label="Anteprima eventi nel backup">
                        {backupPreviewLoading && backupPreviewEvents.length === 0 ? (
                          <p className="calImportReason">Caricamento anteprima eventi…</p>
                        ) : backupPreviewEvents.length === 0 ? (
                          <p className="calImportReason">Nessun dettaglio evento disponibile.</p>
                        ) : (
                          backupPreviewEvents.map(ev => (
                            <div key={ev.id} className="calTmEventRow">
                              <span>{formatDateIt(ev.startDate)}{ev.startTime ? ` · ${ev.startTime}` : ""}</span>
                              <strong>{ev.title}</strong>
                              <small>{ev.space || "—"}</small>
                            </div>
                          ))
                        )}
                      </div>
                    </div>
                  )}
                </div>
              )}

              <div className="dialogActions calModalActions">
                {writable && snapshots.length > 0 && (
                  <button type="button" className="btn danger small" disabled={busy} onClick={handleDeleteAllBackups}>
                    Elimina tutti i backup definitivamente
                  </button>
                )}
                <div className="calModalRightActions">
                  <button type="button" className="btn light" onClick={() => setBackupModalOpen(false)}>Chiudi</button>
                </div>
              </div>
            </div>
          </div>
        );
      })()}

      {/* --- Modale Impostazioni & Spazi --- */}
      {settingsOpen && (
        <div className="dialogBackdrop" onMouseDown={e => {if (e.target === e.currentTarget) setSettingsOpen(false);}}>
          <div className="dialog calModal" role="dialog" aria-modal="true" aria-labelledby="calSettingsDialogTitle">
            <div className="dialogTop">
              <div>
                <div className="eyebrow">CONFIGURAZIONE CALENDARIO</div>
                <h2 id="calSettingsDialogTitle">Cartella SharePoint, Export e Spazi</h2>
              </div>
              <button type="button" className="squareBtn" onClick={() => setSettingsOpen(false)}>✕</button>
            </div>

            <div className="calViewTabs">
              <button type="button" className={settingsTab === "general" ? "active" : ""} onClick={() => setSettingsTab("general")}>
                SharePoint ed Export
              </button>
              <button type="button" className={settingsTab === "spaces" ? "active" : ""} onClick={() => setSettingsTab("spaces")}>
                Spazi e colori ({spacesDraft.length})
              </button>
            </div>

            {settingsTab === "general" ? (() => {
              const lastBackupAt = calState?.lastBackupAt || calState?.trash?.[0]?.createdAt || "";
              const trashCount = (calState?.trash || []).length;
              return (
              <form className="calFormGrid" onSubmit={handleSaveConfig}>
                {calState?.config.rootDir && (
                  <div className="calSettingsStatusCard full" aria-label="Stato cartella SharePoint collegata">
                    <div className="calSettingsStatusTop">
                      <span className={`calPermPill ${writable ? "rw" : "ro"}`}>
                        {writable ? "✓ Modifica attiva" : "🔒 Sola lettura (SharePoint)"}
                      </span>
                      <span className="calMetaStamp">
                        Ultimo export: <strong>{formatDateTimeIt(calState.meta.lastExported)}</strong>
                      </span>
                    </div>
                    <div className="calSettingsPathRow">
                      <span className="calSettingsPathFull" title={calState.config.rootDir}>
                        📁 {calState.config.rootDir}
                      </span>
                      <div className="calSettingsStatusBtns">
                        <a
                          className="btn light small"
                          href={`file:///${calState.config.rootDir.replace(/\\/g, "/")}`}
                          onClick={e => {
                            if (hasDesktopBridge) {
                              e.preventDefault();
                              void handleOpenFolderInExplorer();
                            }
                          }}
                          title="Apri la cartella SharePoint dove sono salvati i file del calendario"
                        >
                          📂 Apri cartella
                        </a>
                        <button type="button" className="btn danger small" onClick={handleDisconnectFolder}>
                          Scollega cartella
                        </button>
                      </div>
                    </div>
                  </div>
                )}
                {settingsNotice && (
                  <div className="calBanner ok full" role="status">
                    <span>{settingsNotice}</span>
                    <button type="button" className="btn plain small" onClick={() => setSettingsNotice("")}>Chiudi</button>
                  </div>
                )}
                <label className="calField full">
                  <span>Cartella SharePoint sincronizzata</span>
                  <div className="calFolderRow">
                    <input value={folderInput} onChange={e => setFolderInput(e.target.value)}/>
                    {hasDesktopBridge && (
                      <button type="button" className="btn light small" onClick={handleBrowseFolder}>Sfoglia…</button>
                    )}
                  </div>
                  <small>Contiene i file del calendario e l&apos;export principale dei report sale (Centro Sociale e Sala Provveditori, finestra 6 mesi + sottocartelle YYYY/).</small>
                </label>
                <label className="calField full">
                  <span>Cartella opzionale Centro Sociale (sola lettura protetta)</span>
                  <div className="calFolderRow">
                    <input
                      aria-label="Cartella secondaria Centro Sociale"
                      value={cfgCentroSocialeSecondaryDir}
                      onChange={e => setCfgCentroSocialeSecondaryDir(e.target.value)}
                      placeholder="Opzionale: es. C:\Users\...\SharePoint Centro Sociale"
                    />
                    {hasDesktopBridge && (
                      <button
                        type="button"
                        className="btn light small"
                        onClick={() => handleBrowseTargetFolder(cfgCentroSocialeSecondaryDir, setCfgCentroSocialeSecondaryDir)}
                      >
                        Sfoglia…
                      </button>
                    )}
                    {cfgCentroSocialeSecondaryDir && (
                      <button
                        type="button"
                        className="btn plain small"
                        onClick={() => setCfgCentroSocialeSecondaryDir("")}
                      >
                        Rimuovi
                      </button>
                    )}
                  </div>
                  <small>Esporta solo il Centro Sociale (sezioni separate per sala) con sola lettura, protezione documenti e ripristino automatico su modifiche esterne.</small>
                </label>
                <label className="calField full">
                  <span>Cartella opzionale Biblioteca (sola lettura protetta)</span>
                  <div className="calFolderRow">
                    <input
                      aria-label="Cartella opzionale Biblioteca"
                      value={cfgBibliotecaSecondaryDir}
                      onChange={e => setCfgBibliotecaSecondaryDir(e.target.value)}
                      placeholder="Opzionale: es. C:\Users\...\SharePoint Biblioteca"
                    />
                    {hasDesktopBridge && (
                      <button
                        type="button"
                        className="btn light small"
                        onClick={() => handleBrowseTargetFolder(cfgBibliotecaSecondaryDir, setCfgBibliotecaSecondaryDir)}
                      >
                        Sfoglia…
                      </button>
                    )}
                    {cfgBibliotecaSecondaryDir && (
                      <button
                        type="button"
                        className="btn plain small"
                        onClick={() => setCfgBibliotecaSecondaryDir("")}
                      >
                        Rimuovi
                      </button>
                    )}
                  </div>
                  <small>Esporta solo gli spazi della Biblioteca (sezioni separate per sala) con sola lettura, protezione documenti e ripristino automatico su modifiche esterne.</small>
                </label>
                <label className="calField full">
                  <span>Cartella opzionale Sala Provveditori (sola lettura protetta)</span>
                  <div className="calFolderRow">
                    <input
                      aria-label="Cartella opzionale Sala Provveditori"
                      value={cfgSalaProvveditoriSecondaryDir}
                      onChange={e => setCfgSalaProvveditoriSecondaryDir(e.target.value)}
                      placeholder="Opzionale: es. C:\Users\...\SharePoint Sala Provveditori"
                    />
                    {hasDesktopBridge && (
                      <button
                        type="button"
                        className="btn light small"
                        onClick={() => handleBrowseTargetFolder(cfgSalaProvveditoriSecondaryDir, setCfgSalaProvveditoriSecondaryDir)}
                      >
                        Sfoglia…
                      </button>
                    )}
                    {cfgSalaProvveditoriSecondaryDir && (
                      <button
                        type="button"
                        className="btn plain small"
                        onClick={() => setCfgSalaProvveditoriSecondaryDir("")}
                      >
                        Rimuovi
                      </button>
                    )}
                  </div>
                  <small>Esporta solo la Sala Provveditori con sola lettura, protezione documenti e ripristino automatico su modifiche esterne.</small>
                </label>
                <label className="calField">
                  <span>Nome base file export</span>
                  <input value={cfgPrefix} onChange={e => setCfgPrefix(e.target.value)} placeholder="Calendario_Eventi"/>
                </label>
                <label className="calField">
                  <span>Ente (copertina)</span>
                  <input value={cfgEntity} onChange={e => setCfgEntity(e.target.value)}/>
                </label>
                <label className="calField">
                  <span>Titolo copertina</span>
                  <input value={cfgTitle} onChange={e => setCfgTitle(e.target.value)}/>
                </label>
                <label className="calField">
                  <span>Anni / Sottotitolo (vuoto = automatico)</span>
                  <input value={cfgSubtitle} onChange={e => setCfgSubtitle(e.target.value)} placeholder="Es. 2026 - 2027"/>
                </label>
                <label className="calField full">
                  <span>Avviso copertina bozza interna</span>
                  <input value={cfgBanner} onChange={e => setCfgBanner(e.target.value)}/>
                </label>
                <div className="calBanner ok full" role="status">
                  <span>
                    I file di esportazione (Excel, DOCX, PDF uso interno, PDF pubblico, PDF ANC e report sale) non vengono più generati automaticamente su SharePoint: vengono creati al momento quando clicchi <strong>Scarica calendario</strong>.
                  </span>
                </div>

                <section className="calSettingsSection full" aria-label="Sincronizzazione manuale SharePoint">
                  <div className="calSettingsSectionHead">
                    <strong>Sincronizzazione manuale</strong>
                    <small>Scegli se rigenerare i file di esportazione o rileggere subito gli eventi salvati dai colleghi.</small>
                  </div>
                  <div className="calSettingsActionGrid">
                    <div className="calSettingsActionCard">
                      <button
                        type="button"
                        className="btn light small"
                        disabled={!writable || busy}
                        onClick={handlePublishExports}
                      >
                        ↻ Aggiorna i file SharePoint
                      </button>
                      <small>Forza la rigenerazione e scrittura di tutti i file export (.docx, .pdf, .xlsx e report sale) sulle cartelle SharePoint configurate.</small>
                    </div>
                    <div className="calSettingsActionCard">
                      <button
                        type="button"
                        className="btn light small"
                        disabled={!configured || busy}
                        onClick={handleRefreshCalendarFromSharePoint}
                      >
                        🔄 Aggiorna calendario
                      </button>
                      <small>Forza la rilettura immediata dei file evt_*.json dalla cartella SharePoint condivisa per allineare le modifiche dei colleghi.</small>
                    </div>
                  </div>
                </section>

                <section className="calSettingsSection full" aria-label="Gestione backup ed eliminazione massiva">
                  <div className="calSettingsSectionHead">
                    <strong>Gestione Backup &amp; Eliminazione massiva</strong>
                    <small>
                      Backup automatico con timestamp creato all&apos;avvio dell&apos;app, alla chiusura e prima di «Elimina tutti» (retention 30 giorni).
                    </small>
                  </div>
                  <div className="calBackupSummaryRow">
                    <span className="calMetaStamp">
                      Ultimo backup: <strong>{formatDateTimeIt(lastBackupAt)}</strong>
                    </span>
                    <div className="calConflictRowBtns">
                      <button
                        type="button"
                        className="btn light small"
                        disabled={busy}
                        onClick={() => {
                          setSettingsOpen(false);
                          openBackupModal();
                        }}
                        title="Cronologia backup SharePoint (Time Machine · ripristino entro 30 giorni)"
                      >
                        🕒 Cronologia backup{trashCount > 0 ? ` (${trashCount})` : ""}
                      </button>
                      {writable && (
                        <button
                          type="button"
                          className="btn danger small"
                          disabled={busy || (calState?.events || []).length === 0}
                          onClick={handleClearAllEvents}
                          title="Salva un backup su SharePoint (ripristinabile entro 30 giorni) ed elimina tutti gli eventi attivi"
                        >
                          🗑 Elimina tutti
                        </button>
                      )}
                    </div>
                  </div>
                </section>

                <div className="dialogActions calModalActions full">
                  <div className="calConflictRowBtns">
                    {writable && (
                      <button type="button" className="btn light small" disabled={busy} onClick={handleNormalizeAllTexts}>
                        ✨ Regolarizza testi esistenti
                      </button>
                    )}
                  </div>
                  <div className="calModalRightActions">
                    <button type="button" className="btn light" onClick={() => setSettingsOpen(false)}>Chiudi</button>
                    <button type="submit" className="btn primary" disabled={busy}>Salva impostazioni</button>
                  </div>
                </div>
              </form>
              );
            })() : (
              <div className="calSpacesEditor">
                <div className="calSpacesList">
                  {spacesDraft.map((sp, idx) => (
                    <div key={`${sp.id}-${idx}`} className="calSpaceEditRow">
                      <input
                        type="color"
                        disabled={!writable}
                        value={sp.color}
                        onChange={e => {
                          const c = e.target.value;
                          setSpacesDraft(prev => prev.map((item, i) => i === idx ? {...item, color: c, textColor: contrastText(c)} : item));
                        }}
                      />
                      <input
                        disabled={!writable}
                        value={sp.name}
                        onChange={e => {
                          const v = e.target.value;
                          setSpacesDraft(prev => prev.map((item, i) => i === idx ? {...item, name: v} : item));
                        }}
                      />
                      <select
                        disabled={!writable}
                        value={sp.domain}
                        onChange={e => {
                          const d = e.target.value as CalendarDomain;
                          setSpacesDraft(prev => prev.map((item, i) => i === idx ? {...item, domain: d} : item));
                        }}
                      >
                        {(Object.keys(DOMAIN_LABELS) as CalendarDomain[]).map(dom => (
                          <option key={dom} value={dom}>{DOMAIN_LABELS[dom]}</option>
                        ))}
                      </select>
                      {writable && (
                        <button
                          type="button"
                          className="btn plain small"
                          onClick={() => setSpacesDraft(prev => prev.filter((_, i) => i !== idx))}
                          title="Rimuovi spazio"
                        >
                          ✕
                        </button>
                      )}
                    </div>
                  ))}
                </div>
                {writable && (
                  <div className="calSpaceAddRow">
                    <input type="color" value={newSpaceColor} onChange={e => setNewSpaceColor(e.target.value)}/>
                    <input
                      value={newSpaceName}
                      onChange={e => setNewSpaceName(e.target.value)}
                      placeholder="Nuovo spazio o palestra…"
                    />
                    <select value={newSpaceDomain} onChange={e => setNewSpaceDomain(e.target.value as CalendarDomain)}>
                      {(Object.keys(DOMAIN_LABELS) as CalendarDomain[]).map(dom => (
                        <option key={dom} value={dom}>{DOMAIN_LABELS[dom]}</option>
                      ))}
                    </select>
                    <button type="button" className="btn light small" onClick={handleAddSpaceRow}>+ Aggiungi</button>
                  </div>
                )}
                <div className="dialogActions">
                  <button type="button" className="btn light" onClick={() => setSettingsOpen(false)}>Chiudi</button>
                  {writable && (
                    <button type="button" className="btn primary" disabled={busy} onClick={handleSaveSpaces}>
                      Salva spazi
                    </button>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      <CalendarDownloadModal
        open={downloadModalOpen}
        onClose={() => setDownloadModalOpen(false)}
        onDownloadComplete={(payload: CalendarDownloadCompletePayload) => {
          recordExportedFiles(payload.summary, payload.files);
        }}
      />

      <CalendarCustomFilterModal
        open={customFilterModalOpen}
        editingFilter={editingCustomFilter}
        spaces={calState.spaces}
        events={calState.events}
        categoryLabels={CATEGORY_LABELS}
        natureLabels={NATURE_LABELS}
        visibilityLabels={VISIBILITY_LABELS}
        statusLabels={STATUS_LABELS}
        presetTags={PRESET_TAGS}
        authorOptions={authorOptions}
        unknownAuthorLabel={UNKNOWN_AUTHOR_LABEL}
        onSave={handleSaveCustomFilter}
        onClose={() => {
          setCustomFilterModalOpen(false);
          setEditingCustomFilter(null);
        }}
      />

      {operatorBlocked && (
        <OperatorProfileModal
          initialProfile={effectiveOperator}
          blocking={true}
          onSaved={profile => {
            setCalState(prev => (prev ? {...prev, operatorProfile: profile} : prev));
            onOperatorProfileSaved?.(profile);
            setNotice(`Profilo operatore configurato: ${profile.full_name}.`);
          }}
        />
      )}
    </div>
  );
}
