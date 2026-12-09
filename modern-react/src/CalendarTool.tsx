import * as React from "react";
import type {
  CalendarCategory,
  CalendarDomain,
  CalendarEvent,
  CalendarExtendedSchedule,
  CalendarNature,
  CalendarSpace,
  CalendarStateResponse,
  CalendarStatus,
  CalendarVisibility,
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
  const sp = (ev.space || "").toLocaleLowerCase("it");
  const bk = (ev.backupSpace || "").toLocaleLowerCase("it");
  if (group === "centro_sociale") {
    return sp.includes("centro sociale") || bk.includes("centro sociale");
  }
  if (group === "biblioteca") {
    return sp.includes("biblioteca") || bk.includes("biblioteca");
  }
  if (group === "sala_provveditori") {
    return (
      sp.includes("sala provveditori") ||
      sp.includes("sala dei provveditori") ||
      bk.includes("sala provveditori") ||
      bk.includes("sala dei provveditori")
    );
  }
  return true;
}

type OrganizerChoice = "" | "Comune" | "Fondazione" | "Altro";

function parseOrganizerChoice(org: string): {mode: OrganizerChoice; other: string} {
  const clean = (org || "").trim();
  if (!clean) return {mode: "", other: ""};
  if (clean.toLowerCase() === "comune") return {mode: "Comune", other: ""};
  if (clean.toLowerCase() === "fondazione") return {mode: "Fondazione", other: ""};
  return {mode: "Altro", other: clean};
}

function computeEventMissingFields(ev: Pick<CalendarEvent, "title" | "startDate" | "endDate" | "startTime" | "endTime" | "extended" | "schedule" | "space" | "category" | "nature" | "visibility" | "organizer" | "status" | "internalNotes">): string[] {
  if (ev.status === "annullato") return [];
  const missing: string[] = [];
  if (!ev.title?.trim()) missing.push("Titolo evento");
  if (!ev.startDate?.trim()) missing.push("Data inizio");
  if (!ev.endDate?.trim()) missing.push("Data fine");
  if (!ev.space?.trim()) missing.push("Spazio / Sala");

  if (ev.status === "da_confermare") {
    if (!ev.internalNotes?.trim()) missing.push("Note interne ufficio");
    return missing;
  }

  const isHoliday = ev.category === "festivita";
  if (ev.extended) {
    const s = ev.schedule;
    const hasSlot = Boolean(s?.weekday?.start || s?.saturday?.start || s?.holiday?.start);
    if (!hasSlot) missing.push("Orari evento prolungato");
  } else if (!isHoliday) {
    if (!ev.startTime?.trim()) missing.push("Ora inizio");
    if (!ev.endTime?.trim()) missing.push("Ora fine");
  }
  if (!ev.category) missing.push("Tipologia");
  if (!ev.nature) missing.push("Inquadramento amministrativo");
  if (!ev.visibility) missing.push("Visibilità");
  if (!ev.organizer?.trim()) missing.push("Organizzatore");
  return missing;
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

type ImportPreviewItem = {
  startDate: string;
  endDate: string;
  startTime: string;
  title: string;
  space: string;
  spaceColor: string;
  category: CalendarCategory;
  status: CalendarStatus;
  serviceNote: string;
};

type ImportPreviewResult = {
  sourceKind: string;
  parsedCount: number;
  newCount: number;
  duplicateCount: number;
  importedCount: number;
  preview: ImportPreviewItem[];
};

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
  otherSaveToCatalog = true,
  onOtherModeChange,
  onOtherTextChange,
  onOtherColorChange,
  onOtherSaveToCatalogChange,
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
  otherSaveToCatalog?: boolean;
  onOtherModeChange?: (active: boolean) => void;
  onOtherTextChange?: (text: string) => void;
  onOtherColorChange?: (color: string) => void;
  onOtherSaveToCatalogChange?: (save: boolean) => void;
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
                <label className="calAncCheck">
                  <input
                    type="checkbox"
                    checked={otherSaveToCatalog}
                    onChange={e => onOtherSaveToCatalogChange?.(e.target.checked)}
                  />
                  <span>Salva nel catalogo spazi condiviso</span>
                </label>
                {otherSaveToCatalog && (
                  <input
                    type="color"
                    value={otherColor}
                    title="Colore del nuovo spazio"
                    onChange={e => onOtherColorChange?.(e.target.value)}
                  />
                )}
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

async function apiJson(url: string, options?: RequestInit) {
  const res = await fetch(url, options);
  const body = await res.json().catch(() => ({error: "Risposta non valida dal server locale"}));
  if (!res.ok) throw new Error(body.error || "Errore durante l'operazione sul calendario");
  return body;
}

export function CalendarTool({
  onBack,
  backLabel = "← Home",
  isBeta = false,
}: {
  onBack: () => void;
  backLabel?: string;
  isBeta?: boolean;
}) {
  const now = React.useMemo(() => new Date(), []);
  const [calState, setCalState] = React.useState<CalendarStateResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState("");
  const [notice, setNotice] = React.useState("");

  // Navigazione mese & vista
  const [viewMode, setViewMode] = React.useState<ViewMode>("next30");
  const [cursorYear, setCursorYear] = React.useState(now.getFullYear());
  const [cursorMonth, setCursorMonth] = React.useState(now.getMonth());
  const [monthInitialized, setMonthInitialized] = React.useState(false);

  // Filtri
  const [search, setSearch] = React.useState("");
  const [filterSpace, setFilterSpace] = React.useState("");
  const [filterSpaceGroup, setFilterSpaceGroup] = React.useState<SpaceGroupFilter>("");
  const [filterCategory, setFilterCategory] = React.useState("");
  const [filterNature, setFilterNature] = React.useState("");
  const [filterVisibility, setFilterVisibility] = React.useState("");
  const [filterStatus, setFilterStatus] = React.useState("");
  const [onlyAnc, setOnlyAnc] = React.useState(false);
  const [onlyIncomplete, setOnlyIncomplete] = React.useState(false);
  const [conflictsOpen, setConflictsOpen] = React.useState(false);
  const [alertPanel, setAlertPanel] = React.useState<"" | "drafts" | "anc" | "incomplete">("");
  const [tagInput, setTagInput] = React.useState("");

  // Setup / Impostazioni
  const [folderInput, setFolderInput] = React.useState("");
  const [settingsOpen, setSettingsOpen] = React.useState(false);
  const [settingsTab, setSettingsTab] = React.useState<"general" | "spaces">("general");
  const [cfgPrefix, setCfgPrefix] = React.useState("Calendario_Eventi");
  const [cfgAutoExport, setCfgAutoExport] = React.useState(true);
  const [cfgEntity, setCfgEntity] = React.useState("Città di Salò");
  const [cfgTitle, setCfgTitle] = React.useState("CALENDARIO EVENTI");
  const [cfgSubtitle, setCfgSubtitle] = React.useState("");
  const [cfgBanner, setCfgBanner] = React.useState("BOZZA INTERNA UFFICIO – non divulgare");

  // Gestione spazi
  const [spacesDraft, setSpacesDraft] = React.useState<CalendarSpace[]>([]);
  const [newSpaceName, setNewSpaceName] = React.useState("");
  const [newSpaceColor, setNewSpaceColor] = React.useState("#00e600");
  const [newSpaceDomain, setNewSpaceDomain] = React.useState<CalendarDomain>("spazi");

  // Modale Evento
  const [eventModalOpen, setEventModalOpen] = React.useState(false);
  const [eventDraft, setEventDraft] = React.useState<EventDraft>(() => makeEmptyDraft(todayIso(), []));
  const [spaceOtherMode, setSpaceOtherMode] = React.useState(false);
  const [spaceOtherText, setSpaceOtherText] = React.useState("");
  const [spaceOtherColor, setSpaceOtherColor] = React.useState("#94a3b8");
  const [spaceOtherSave, setSpaceOtherSave] = React.useState(true);
  const [organizerMode, setOrganizerMode] = React.useState<OrganizerChoice>("");
  const [organizerOtherText, setOrganizerOtherText] = React.useState("");
  const [formValidationError, setFormValidationError] = React.useState("");
  const [dragEventId, setDragEventId] = React.useState<string | null>(null);
  const [dragOverDate, setDragOverDate] = React.useState<string>("");

  // Modale Importazione PDF/DOCX
  const [importModalOpen, setImportModalOpen] = React.useState(false);
  const [importFile, setImportFile] = React.useState<File | null>(null);
  const [importPreview, setImportPreview] = React.useState<ImportPreviewResult | null>(null);
  const importInputRef = React.useRef<HTMLInputElement | null>(null);

  const syncFormFromState = React.useCallback((st: CalendarStateResponse) => {
    setFolderInput(st.config.rootDir || "");
    setCfgPrefix(st.config.filePrefix || "Calendario_Eventi");
    setCfgAutoExport(Boolean(st.config.autoExport));
    setCfgEntity(st.config.entityName || "Città di Salò");
    setCfgTitle(st.config.docTitle || "CALENDARIO EVENTI");
    setCfgSubtitle(st.config.docSubtitle || "");
    setCfgBanner(st.config.docBanner ?? "BOZZA INTERNA UFFICIO – non divulgare");
    setSpacesDraft(st.spaces || []);
  }, []);

  const loadState = React.useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      const data = (await apiJson("/api/calendar/state")) as CalendarStateResponse;
      setCalState(data);
      syncFormFromState(data);
      if (!monthInitialized && data.events && data.events.length > 0) {
        const curYm = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
        const hasCurrent = data.events.some(e => e.startDate.startsWith(curYm));
        if (!hasCurrent) {
          const first = data.events[0].startDate.split("-");
          if (first.length === 3) {
            setCursorYear(Number(first[0]));
            setCursorMonth(Number(first[1]) - 1);
          }
        }
        setMonthInitialized(true);
      }
      setError("");
    } catch (err: any) {
      setError(err?.message || String(err));
    } finally {
      setLoading(false);
    }
  }, [monthInitialized, now, syncFormFromState]);

  React.useEffect(() => {
    loadState(false);
  }, [loadState]);

  const summarizeExport = (exportResult: any): string => {
    if (!exportResult) return "";
    const written = exportResult.written || [];
    const locked = exportResult.locked || [];
    if (locked.length > 0) {
      const lockedNames = locked.map((x: any) => x.filename).join(", ");
      return ` File aggiornati: ${written.length}. Attenzione — file aperti da chiudere: ${lockedNames}.`;
    }
    if (written.length > 0) {
      return ` Aggiornati su SharePoint: ${written.join(", ")}.`;
    }
    return "";
  };

  const handleBrowseFolder = async () => {
    const bridge = (window as any).pdfSuiteDesktop;
    if (bridge?.selectFolder) {
      const res = await bridge.selectFolder(folderInput || "");
      if (!res?.cancelled && res?.path) {
        setFolderInput(res.path);
        setError("");
      }
      return;
    }
    setNotice("In modalità browser incolla il percorso locale della cartella SharePoint sincronizzata (es. C:\\Users\\...\\Comune di Salò\\Calendario).");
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
        }),
      })) as CalendarStateResponse;
      setCalState(next);
      syncFormFromState(next);
      setSettingsOpen(false);
      setNotice(
        next.writable
          ? `Cartella collegata. Dati JSON in _dati_calendario/ e 5 file export pronti in ${next.config.rootDir}.`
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
      syncFormFromState(next);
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
    try {
      const res = await apiJson("/api/calendar/export", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({}),
      });
      setCalState(res.state);
      const locked = res.exportResult?.locked || [];
      if (locked.length > 0) {
        setError(`Alcuni file sono aperti altrove e non sono stati sovrascritti: ${locked.map((x: any) => `${x.filename} (${x.reason})`).join("; ")}`);
      } else {
        setNotice(`Aggiornati in SharePoint: ${(res.exportResult?.written || []).join(", ")}.`);
      }
    } catch (err: any) {
      setError(err?.message || String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleDownloadFile = async (format: "docx" | "xlsx" | "pdf", mode: "internal" | "public" | "anc" = "internal") => {
    setBusy(true);
    setError("");
    try {
      const res = await fetch(`/api/calendar/download?format=${format}&mode=${mode}`);
      if (!res.ok) {
        const errBody = await res.json().catch(() => ({error: "Download non riuscito"}));
        throw new Error(errBody.error || "Download non riuscito");
      }
      const blob = await res.blob();
      const prefix = calState?.config.filePrefix || "Calendario_Eventi";
      const suffix =
        mode === "anc"
          ? "_ANC"
          : mode === "public"
            ? "_pubblico"
            : format === "pdf"
              ? "_uso_interno"
              : "";
      const filename = `${prefix}${suffix}.${format}`;
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 30000);
      setNotice(`Scaricato ${filename}.`);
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

  const openNewEvent = (dateStr?: string) => {
    if (!calState?.writable) return;
    const baseDate = dateStr || isoDate(cursorYear, cursorMonth, 1);
    setEventDraft(makeEmptyDraft(baseDate, calState.spaces));
    setSpaceOtherMode(false);
    setSpaceOtherText("");
    setSpaceOtherColor("#94a3b8");
    setSpaceOtherSave(true);
    setOrganizerMode("");
    setOrganizerOtherText("");
    setFormValidationError("");
    setTagInput("");
    setEventModalOpen(true);
  };

  const openEditEvent = (ev: CalendarEvent) => {
    const knownSpace = !ev.space || (calState?.spaces || []).some(s => s.name === ev.space);
    const parsedOrg = parseOrganizerChoice(ev.organizer || "");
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
    setSpaceOtherMode(!knownSpace && Boolean(ev.space));
    setSpaceOtherText(!knownSpace ? ev.space : "");
    setSpaceOtherColor(ev.spaceColor || "#94a3b8");
    setSpaceOtherSave(false);
    setOrganizerMode(parsedOrg.mode);
    setOrganizerOtherText(parsedOrg.other);
    setFormValidationError("");
    setEventModalOpen(true);
  };

  const handleSpaceSelectInForm = (spaceName: string) => {
    const match = (calState?.spaces || []).find(s => s.name === spaceName);
    setEventDraft(prev => ({
      ...prev,
      space: spaceName,
      spaceColor: match?.color || "#e2e8f0",
      domain: match?.domain || prev.domain,
    }));
  };

  const handleSaveEvent = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!calState?.writable) return;

    let finalSpace = eventDraft.space;
    let finalSpaceColor = eventDraft.spaceColor;
    let newSpacePayload: {name: string; color: string; domain: CalendarDomain} | undefined;

    if (spaceOtherMode) {
      const cleanOther = spaceOtherText.trim();
      if (!cleanOther) {
        setFormValidationError("Hai scelto «Altro» per lo spazio: specifica il nome dello spazio.");
        return;
      }
      const dup = findDuplicateSpace(cleanOther, calState.spaces);
      if (dup) {
        setFormValidationError(`Lo spazio «${cleanOther}» esiste già nell'elenco come «${dup.name}». Seleziona quello esistente.`);
        return;
      }
      finalSpace = cleanOther;
      finalSpaceColor = spaceOtherColor;
      if (spaceOtherSave) {
        newSpacePayload = {
          name: cleanOther,
          color: spaceOtherColor,
          domain: eventDraft.domain,
        };
      }
    }

    const finalOrganizer =
      organizerMode === "Comune"
        ? "Comune"
        : organizerMode === "Fondazione"
          ? "Fondazione"
          : organizerMode === "Altro"
            ? organizerOtherText.trim()
            : "";

    if (organizerMode === "Altro" && !finalOrganizer && eventDraft.status === "confermato") {
      setFormValidationError("Hai scelto «Altro» come organizzatore: specifica chi organizza l'evento.");
      return;
    }

    const finalEndDate = eventDraft.endDate && eventDraft.endDate >= eventDraft.startDate ? eventDraft.endDate : eventDraft.startDate;
    const candidateEvent = {
      ...eventDraft,
      space: finalSpace,
      spaceColor: finalSpaceColor,
      organizer: finalOrganizer,
      endDate: finalEndDate,
    };

    const missing = computeEventMissingFields(candidateEvent);
    if (missing.length > 0) {
      const stLbl = (STATUS_LABELS[eventDraft.status] || eventDraft.status).toLowerCase();
      setFormValidationError(`Compila i campi obbligatori per un evento ${stLbl}: ${missing.join(", ")}.`);
      return;
    }

    setFormValidationError("");
    setBusy(true);
    setError("");
    try {
      const payload: any = {
        event: candidateEvent,
        repeatWeeks: eventDraft.id ? 1 : Math.max(1, Number(eventDraft.repeatWeeks) || 1),
        validateRequired: true,
      };
      if (newSpacePayload) payload.newSpace = newSpacePayload;
      const res = await apiJson("/api/calendar/events", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify(payload),
      });
      setCalState(res.state);
      setSpacesDraft(res.state.spaces);
      setEventModalOpen(false);
      const savedCount = (res.saved || []).length;
      setNotice(
        (eventDraft.id
          ? `Evento «${eventDraft.title}» aggiornato.`
          : savedCount > 1
            ? `Creati ${savedCount} eventi ricorrenti «${eventDraft.title}».`
            : `Evento «${eventDraft.title}» aggiunto al calendario.`)
        + summarizeExport(res.exportResult)
      );
    } catch (err: any) {
      setFormValidationError(err?.message || String(err));
    } finally {
      setBusy(false);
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
        body: JSON.stringify({id: eventId, notified}),
      });
      setCalState(res.state);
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
        body: JSON.stringify({id: eventId}),
      });
      setCalState(res.state);
      setEventModalOpen(false);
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
    if (!window.confirm("Vuoi svuotare TUTTI gli eventi dal calendario condiviso su SharePoint? Gli spazi/colori resteranno salvati. L'operazione non è annullabile.")) return;
    setBusy(true);
    setError("");
    try {
      const res = await apiJson("/api/calendar/events/clear", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({}),
      });
      setCalState(res.state);
      setSettingsOpen(false);
      setNotice(`Calendario svuotato (${res.removedCount || 0} eventi rimossi).` + summarizeExport(res.exportResult));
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
        body: JSON.stringify({id: eventId, startDate: targetDate}),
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

  const handleSelectImportFile = async (file: File | null) => {
    if (!file) return;
    setImportFile(file);
    setImportPreview(null);
    setBusy(true);
    setError("");
    try {
      const buf = await file.arrayBuffer();
      const res = await apiJson("/api/calendar/import?commit=0", {
        method: "POST",
        headers: {
          "Content-Type": "application/octet-stream",
          "X-Calendar-Filename": encodeURIComponent(file.name),
        },
        body: buf,
      });
      setImportPreview(res.importResult);
    } catch (err: any) {
      setError(err?.message || String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleCommitImport = async () => {
    if (!importFile || !calState?.writable) return;
    setBusy(true);
    setError("");
    try {
      const buf = await importFile.arrayBuffer();
      const res = await apiJson("/api/calendar/import?commit=1", {
        method: "POST",
        headers: {
          "Content-Type": "application/octet-stream",
          "X-Calendar-Filename": encodeURIComponent(importFile.name),
        },
        body: buf,
      });
      setCalState(res.state);
      const ir = res.importResult as ImportPreviewResult;
      if (ir.importedCount > 0 && res.state.events.length > 0) {
        const firstParts = res.state.events[0].startDate.split("-");
        if (firstParts.length === 3) {
          setCursorYear(Number(firstParts[0]));
          setCursorMonth(Number(firstParts[1]) - 1);
        }
      }
      setImportModalOpen(false);
      setImportFile(null);
      setImportPreview(null);
      setNotice(
        `Importati ${ir.importedCount} eventi da ${importFile.name}`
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
  };

  const draftEvents = React.useMemo(() => {
    return (calState?.events || []).filter(ev => ev.status === "da_confermare");
  }, [calState?.events]);

  const pendingAncEvents = React.useMemo(() => {
    return (calState?.events || []).filter(ev => ev.status !== "annullato" && ev.ancRequested && !ev.ancNotified);
  }, [calState?.events]);

  const incompleteEvents = React.useMemo(() => {
    return (calState?.events || [])
      .filter(ev => ev.status !== "annullato")
      .map(ev => ({
        event: ev,
        missing: Array.isArray(ev.missingFields) ? ev.missingFields : computeEventMissingFields(ev),
      }))
      .filter(item => item.missing.length > 0);
  }, [calState?.events]);

  const filteredEvents = React.useMemo(() => {
    const all = calState?.events || [];
    const q = search.trim().toLocaleLowerCase("it");
    return all.filter(ev => {
      if (filterSpaceGroup && !matchesSpaceGroup(ev, filterSpaceGroup)) return false;
      if (filterSpace && ev.space !== filterSpace && ev.backupSpace !== filterSpace) return false;
      if (filterCategory && ev.category !== filterCategory) return false;
      if (filterNature && (ev.nature || "comunale") !== filterNature) return false;
      if (filterVisibility && (ev.visibility || "pubblico") !== filterVisibility) return false;
      if (filterStatus && ev.status !== filterStatus) return false;
      if (onlyAnc && !ev.ancRequested && !ev.serviceNote.trim()) return false;
      if (onlyIncomplete) {
        const miss = Array.isArray(ev.missingFields) ? ev.missingFields : computeEventMissingFields(ev);
        if (miss.length === 0) return false;
      }
      if (q) {
        const hay = `${ev.title} ${ev.description} ${ev.space} ${ev.backupSpace} ${ev.organizer} ${ev.ancNotes || ""} ${ev.serviceNote} ${(ev.tags || []).join(" ")} ${ev.internalNotes}`.toLocaleLowerCase("it");
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [calState?.events, filterCategory, filterNature, filterSpace, filterSpaceGroup, filterStatus, filterVisibility, onlyAnc, onlyIncomplete, search]);

  const conflictEventIds = React.useMemo(() => {
    const s = new Set<string>();
    (calState?.conflicts || []).forEach(c => c.eventIds.forEach(id => s.add(id)));
    return s;
  }, [calState?.conflicts]);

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
          </div>
        </div>
      </div>
    );
  }

  const configured = Boolean(calState?.configured && calState?.exists);
  const writable = Boolean(calState?.writable);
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
      const rowCls = [
        "calEventRow",
        isHoliday ? "holiday" : isDraft ? "draftRow" : isSunday ? "sunday" : "",
        isTodayRow ? "todayRow" : "",
        isCancelled ? "cancelled" : "",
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

      return (
        <tr key={`${ev.id}-${dayIso}-${evIdx}`} className={rowCls} onClick={() => openEditEvent(ev)}>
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
              </div>
              {ev.startDate !== ev.endDate && (
                <div className="calEvSpanLine">
                  Dal {formatDateIt(ev.startDate)} al {formatDateIt(ev.endDate)}
                </div>
              )}
              {ev.description && <div className="calTableEvSub">{ev.description}</div>}
              {ev.organizer && <div className="calTableEvOrg">{ev.organizer}</div>}
              {(ev.space || ev.backupSpace) && (
                <div className="calTableEvPlaceRow">
                  {ev.space && (
                    <span
                      className="calSpacePillBig"
                      style={{background: ev.spaceColor || "#e2e8f0", color: contrastText(ev.spaceColor || "#e2e8f0")}}
                    >
                      {ev.space}
                    </span>
                  )}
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

  return (
    <div className="roleWorkspace calWorkspace">
      <div className="roleHeader">
        <div>
          <div className="eyebrow">STRUMENTO / CALENDARIO CONDIVISO SHAREPOINT</div>
          <h1>Calendario</h1>
          <p>
            Gestisci eventi, sale e presidi ANC nella cartella SharePoint del tuo gruppo e mantieni sempre aggiornati i{" "}
            <strong>5 file export</strong> (<strong>Excel</strong>, <strong>DOCX</strong>, <strong>PDF uso interno</strong>,{" "}
            <strong>PDF pubblico</strong> e <strong>PDF ANC</strong>).
          </p>
        </div>
        <div className="roleHeaderActions">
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
                onClick={handlePublishExports}
                title="Rigenera subito i 5 file (Excel, DOCX, PDF interno, PDF pubblico, PDF ANC) nella cartella SharePoint"
              >
                ↻ Aggiorna i 5 file SharePoint
              </button>
              <button
                type="button"
                className="btn light small"
                disabled={!writable || busy}
                onClick={() => {setImportFile(null); setImportPreview(null); setImportModalOpen(true);}}
              >
                ⬆ Importa PDF / DOCX
              </button>
              <button
                type="button"
                className="btn light small"
                disabled={busy}
                onClick={() => loadState(true)}
                title="Ricarica gli eventi dalla cartella SharePoint"
              >
                Ricarica
              </button>
              <button
                type="button"
                className="btn light small"
                onClick={() => {setSettingsTab("general"); setSettingsOpen(true);}}
              >
                ⚙ Impostazioni
              </button>
              {/* BETA-ONLY: NON portare mai l'opzione di cancellazione massiva nel canale Stabile (main)! */}
              {isBeta && (
                <button
                  type="button"
                  className="btn danger small"
                  disabled={!writable || busy || calState.events.length === 0}
                  onClick={handleClearAllEvents}
                  title="Solo versione Beta: elimina in un colpo solo tutti gli eventi dal calendario"
                >
                  🗑 Elimina tutti gli eventi (BETA)
                </button>
              )}
            </>
          )}
          <button type="button" className="btn light small" onClick={onBack}>
            {backLabel}
          </button>
        </div>
      </div>

      {error && (
        <div className="calBanner error" role="alert">
          <span>{error}</span>
          <button type="button" className="btn plain small" onClick={() => setError("")}>Chiudi</button>
        </div>
      )}
      {notice && (
        <div className="calBanner ok" role="status">
          <span>{notice}</span>
          <button type="button" className="btn plain small" onClick={() => setNotice("")}>Chiudi</button>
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
              <p>Appena colleghi la cartella, usa «Importa PDF / DOCX» per caricare automaticamente gli eventi del calendario 2026–2027 già esistenti.</p>
            </div>
          </div>
        </section>
      ) : (
        <>
          <section className="calStatusStrip" aria-label="Stato cartella SharePoint">
            <div className="calStatusLeft">
              <span className={`calPermPill ${writable ? "rw" : "ro"}`}>
                {writable ? "✓ Modifica attiva" : "🔒 Sola lettura (SharePoint)"}
              </span>
              <span className="calPathText" title={calState.config.rootDir}>
                📁 {calState.config.rootDir}
              </span>
              {hasDesktopBridge && (
                <button type="button" className="btn plain small" onClick={handleOpenFolderInExplorer}>
                  Apri cartella
                </button>
              )}
            </div>
            <div className="calStatusRight">
              <span className="calMetaStamp">
                Ultimo export: <strong>{formatDateTimeIt(calState.meta.lastExported)}</strong>
              </span>
              <div className="calDownloadGroup" aria-label="Scarica copia locale">
                <button type="button" className="btn light small" disabled={busy} onClick={() => handleDownloadFile("docx", "internal")}>
                  ↓ DOCX
                </button>
                <button type="button" className="btn light small" disabled={busy} onClick={() => handleDownloadFile("xlsx", "internal")}>
                  ↓ Excel
                </button>
                <button type="button" className="btn light small" disabled={busy} onClick={() => handleDownloadFile("pdf", "internal")}>
                  ↓ PDF uso interno
                </button>
                <button
                  type="button"
                  className="btn light small"
                  disabled={busy}
                  onClick={() => handleDownloadFile("pdf", "public")}
                  title="PDF pulito con i soli eventi confermati e aperti al pubblico"
                >
                  ↓ PDF pubblico
                </button>
                <button
                  type="button"
                  className="btn light small calAncDlBtn"
                  disabled={busy}
                  onClick={() => handleDownloadFile("pdf", "anc")}
                  title="Genera il PDF filtrato con le sole richieste ANC"
                >
                  ↓ File ANC (PDF)
                </button>
                <button
                  type="button"
                  className="btn light small calAncDlBtn"
                  disabled={busy}
                  onClick={() => handleDownloadFile("xlsx", "anc")}
                  title="Genera il foglio Excel filtrato con le sole richieste ANC"
                >
                  ↓ ANC (Excel)
                </button>
              </div>
            </div>
          </section>

          {(draftEvents.length > 0 || pendingAncEvents.length > 0 || incompleteEvents.length > 0) && (
            <section className="calAlertsWrap" aria-label="Avvertimenti e promemoria calendario">
              <div className="calAlertsRow">
                {draftEvents.length > 0 && (
                  <button
                    type="button"
                    className={`calAlertPill draft ${alertPanel === "drafts" ? "open" : ""}`}
                    onClick={() => setAlertPanel(p => p === "drafts" ? "" : "drafts")}
                  >
                    <span>⏳ <strong>{draftEvents.length}</strong> {draftEvents.length === 1 ? "evento da confermare" : "eventi da confermare"}</span>
                    <small>{alertPanel === "drafts" ? "▲" : "▼"}</small>
                  </button>
                )}
                {pendingAncEvents.length > 0 && (
                  <button
                    type="button"
                    className={`calAlertPill anc ${alertPanel === "anc" ? "open" : ""}`}
                    onClick={() => setAlertPanel(p => p === "anc" ? "" : "anc")}
                  >
                    <span>📣 <strong>{pendingAncEvents.length}</strong> {pendingAncEvents.length === 1 ? "evento ANC da notificare" : "eventi ANC da notificare"}</span>
                    <small>{alertPanel === "anc" ? "▲" : "▼"}</small>
                  </button>
                )}
                {incompleteEvents.length > 0 && (
                  <button
                    type="button"
                    className={`calAlertPill incomplete ${alertPanel === "incomplete" ? "open" : ""}`}
                    onClick={() => setAlertPanel(p => p === "incomplete" ? "" : "incomplete")}
                  >
                    <span>⚠ <strong>{incompleteEvents.length}</strong> {incompleteEvents.length === 1 ? "evento con dati mancanti" : "eventi con dati mancanti"}</span>
                    <small>{alertPanel === "incomplete" ? "▲" : "▼"}</small>
                  </button>
                )}
              </div>

              {alertPanel === "drafts" && draftEvents.length > 0 && (
                <div className="calAlertDrawer">
                  <div className="calAlertDrawerTitle">Eventi ancora da confermare ({draftEvents.length})</div>
                  <ul className="calAlertList">
                    {draftEvents.map(ev => (
                      <li key={ev.id}>
                        <div className="calAlertItemMain">
                          <span className="calAlertDate">{formatDateIt(ev.startDate)}</span>
                          <strong>{ev.title}</strong>
                          {ev.space && <span className="calAlertSub">· {ev.space}</span>}
                          {ev.internalNotes && <span className="calAlertNote">({ev.internalNotes})</span>}
                        </div>
                        <button type="button" className="btn light small" onClick={() => openEditEvent(ev)}>
                          Apri / Conferma
                        </button>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {alertPanel === "anc" && pendingAncEvents.length > 0 && (
                <div className="calAlertDrawer">
                  <div className="calAlertDrawerTitle">Richieste ANC ancora da notificare ({pendingAncEvents.length})</div>
                  <ul className="calAlertList">
                    {pendingAncEvents.map(ev => (
                      <li key={ev.id}>
                        <div className="calAlertItemMain">
                          <span className="calAlertDate">{formatDateIt(ev.startDate)}</span>
                          <strong>{ev.title}</strong>
                          {ev.space && <span className="calAlertSub">· {ev.space}</span>}
                          {ev.ancNotes && <span className="calAlertAncNote">ANC: {ev.ancNotes}</span>}
                        </div>
                        <div className="calConflictRowBtns">
                          {writable && (
                            <button
                              type="button"
                              className="btn primary small"
                              disabled={busy}
                              onClick={() => handleMarkAncNotified(ev.id, ev.title, true)}
                            >
                              ✓ Notificato ad ANC
                            </button>
                          )}
                          <button type="button" className="btn light small" onClick={() => openEditEvent(ev)}>
                            Apri
                          </button>
                        </div>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {alertPanel === "incomplete" && incompleteEvents.length > 0 && (
                <div className="calAlertDrawer">
                  <div className="calAlertDrawerTitle">Eventi con campi obbligatori mancanti ({incompleteEvents.length})</div>
                  <ul className="calAlertList">
                    {incompleteEvents.map(({event: ev, missing}) => (
                      <li key={ev.id}>
                        <div className="calAlertItemMain">
                          <span className="calAlertDate">{formatDateIt(ev.startDate)}</span>
                          <strong>{ev.title}</strong>
                          <span className="calAlertMissing">Manca: {missing.join(", ")}</span>
                        </div>
                        <button type="button" className="btn light small" onClick={() => openEditEvent(ev)}>
                          Completa
                        </button>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </section>
          )}

          {(calState.conflicts.length > 0 || (calState.duplicateCount || 0) > 0) && (
            <section className="calConflictBar" role="status">
              <div className="calConflictHead">
                <strong>
                  ⚠ {calState.conflicts.length} {calState.conflicts.length === 1 ? "sovrapposizione sala rilevata" : "sovrapposizioni sale rilevate"}
                  {(calState.duplicateCount || 0) > 0 ? ` · ${calState.duplicateCount} ${calState.duplicateCount === 1 ? "doppione" : "doppioni"}` : ""}
                </strong>
                <div className="calConflictHeadActions">
                  {writable && (calState.duplicateCount || 0) > 0 && (
                    <button
                      type="button"
                      className="btn primary small"
                      disabled={busy}
                      onClick={handleCleanupDuplicates}
                    >
                      ✨ Pulisci doppioni ({calState.duplicateCount})
                    </button>
                  )}
                  {calState.conflicts.length > 0 && (
                    <button type="button" className="btn plain small" onClick={() => setConflictsOpen(v => !v)}>
                      {conflictsOpen ? "Nascondi dettagli" : "Mostra dettagli"}
                    </button>
                  )}
                </div>
              </div>
              {conflictsOpen && calState.conflicts.length > 0 && (
                <ul className="calConflictList">
                  {calState.conflicts.map((c, idx) => (
                    <li key={`${c.date}-${idx}`} className={c.severity}>
                      <span>{c.message}</span>
                      <div className="calConflictRowBtns">
                        <button
                          type="button"
                          className="btn plain small"
                          onClick={() => {
                            const target = calState.events.find(e => e.id === c.eventIds[0]);
                            if (target) openEditEvent(target);
                          }}
                        >
                          Apri 1°
                        </button>
                        {c.eventIds[1] && (
                          <button
                            type="button"
                            className="btn plain small"
                            onClick={() => {
                              const target = calState.events.find(e => e.id === c.eventIds[1]);
                              if (target) openEditEvent(target);
                            }}
                          >
                            Apri 2°
                          </button>
                        )}
                        {writable && c.isDuplicate && c.eventIds[1] && (
                          <button
                            type="button"
                            className="btn danger small"
                            disabled={busy}
                            onClick={() => handleDeleteEventById(c.eventIds[1], c.titles[1] || c.titles[0])}
                          >
                            Elimina doppione
                          </button>
                        )}
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          )}

          <section className="calToolbar">
            <div className="calViewTabs" role="tablist" aria-label="Modalità di visualizzazione calendario">
              <button type="button" role="tab" aria-selected={viewMode === "next30"} className={viewMode === "next30" ? "active" : ""} onClick={() => setViewMode("next30")}>
                Prossimi 30 giorni
              </button>
              <button type="button" role="tab" aria-selected={viewMode === "table"} className={viewMode === "table" ? "active" : ""} onClick={() => setViewMode("table")}>
                Tabella mese
              </button>
              <button type="button" role="tab" aria-selected={viewMode === "list"} className={viewMode === "list" ? "active" : ""} onClick={() => setViewMode("list")}>
                Elenco ({filteredEvents.length})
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
                  ? !filterSpaceGroup && !filterSpace
                  : filterSpaceGroup === preset.id;
                return (
                  <button
                    key={preset.id || "all"}
                    type="button"
                    aria-pressed={isActive}
                    className={`calQuickSpaceBtn ${isActive ? "active" : ""}`}
                    title={preset.title}
                    onClick={() => {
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
          </section>

          {activeExtendedEvents.length > 0 && (
            <section className="calExtendedStrip" aria-label="Eventi prolungati attivi nel periodo">
              <div className="calExtendedStripTitle">📌 Eventi prolungati / continuativi attivi</div>
              <div className="calExtendedStripList">
                {activeExtendedEvents.map(ev => {
                  const schedSummary = formatExtendedSchedule(ev.schedule);
                  return (
                    <button
                      key={ev.id}
                      type="button"
                      className={`calExtendedCard ${ev.status === "da_confermare" ? "draft" : ""}`}
                      onClick={() => openEditEvent(ev)}
                    >
                      <div className="calExtendedCardTop">
                        <strong>{ev.title}</strong>
                        <span className="calSpanTag">
                          {formatDateIt(ev.startDate)} → {formatDateIt(ev.endDate)}
                        </span>
                        {ev.space && (
                          <span
                            className="calSpacePill"
                            style={{background: ev.spaceColor || "#e2e8f0", color: contrastText(ev.spaceColor || "#e2e8f0")}}
                          >
                            {ev.space}
                          </span>
                        )}
                      </div>
                      {schedSummary && <span className="calExtendedSched">{schedSummary}</span>}
                    </button>
                  );
                })}
              </div>
            </section>
          )}

          {viewMode === "next30" && (
            <section className="calTableWrap" aria-label="Tabella prossimi 30 giorni">
              <table className="calMonthTable">
                <thead>
                  <tr className="calTablePeriodRow">
                    <th colSpan={6}>
                      PROSSIMI 30 GIORNI ({formatDateIt(next30Days[0].iso)} – {formatDateIt(next30Days[next30Days.length - 1].iso)})
                    </th>
                  </tr>
                  <tr className="calTableColsRow">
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
                            <td colSpan={6}>{MONTHS_IT[item.month].toUpperCase()} {item.year}</td>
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
          )}

          {viewMode === "month" && (
            <section className="calGridWrap" aria-label={`Calendario mensile ${MONTHS_IT[cursorMonth]} ${cursorYear}`}>
              <div className="calGridHead">
                {WEEKDAYS_SHORT.map(wd => <div key={wd}>{wd}</div>)}
              </div>
              <div className="calGridBody">
                {monthCells.map(cell => {
                  const dayEvents = filteredEvents.filter(ev => eventOccursOn(ev, cell.date));
                  const isToday = cell.date === todayIso();
                  const isHoliday = dayEvents.some(e => e.category === "festivita");
                  return (
                    <div
                      key={cell.date}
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
                              title={`${ev.title}${ev.space ? ` · ${ev.space}` : ""}${ev.serviceNote ? ` · ${ev.serviceNote}` : ""}`}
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
                                {ev.space && (
                                  <span className="calSpaceDot" style={{background: bg, color: fg}}>
                                    {ev.space}
                                  </span>
                                )}
                                {ev.serviceNote && <span className="calAncTag">{ev.serviceNote}</span>}
                                {hasConflict && <span className="calConflictTag">⚠</span>}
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
            <section className="calTableWrap" aria-label={`Tabella mensile ${MONTHS_IT[cursorMonth]} ${cursorYear}`}>
              <table className="calMonthTable">
                <thead>
                  <tr className="calTablePeriodRow">
                    <th colSpan={6}>{MONTHS_IT[cursorMonth].toUpperCase()} {cursorYear}</th>
                  </tr>
                  <tr className="calTableColsRow">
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
                          dIso === todayIso(),
                          dayEvents
                        )}
                      </React.Fragment>
                    );
                  })}
                </tbody>
              </table>
            </section>
          )}

          {viewMode === "list" && (
            <section className="calListWrap" aria-label="Elenco eventi calendario">
              {filteredEvents.length === 0 ? (
                <div className="calEmptyList">
                  <strong>Nessun evento trovato</strong>
                  <p>
                    {calState.events.length === 0
                      ? "Il calendario è ancora vuoto: aggiungi un evento oppure usa «Importa PDF / DOCX» per caricare il calendario 2026–2027."
                      : "Prova a modificare o azzerare i filtri di ricerca."}
                  </p>
                </div>
              ) : (
                <div className="calListGrid">
                  {filteredEvents.map(ev => (
                    <button
                      key={ev.id}
                      type="button"
                      className={`calListCard ${ev.status === "da_confermare" ? "draft" : ""}`}
                      onClick={() => openEditEvent(ev)}
                    >
                      <div className="calListDate">
                        <strong>{formatDateIt(ev.startDate)}</strong>
                        {ev.endDate !== ev.startDate && <small>→ {formatDateIt(ev.endDate)}</small>}
                        {formatEventTime(ev) && <span>{formatEventTime(ev)}</span>}
                      </div>
                      <div className="calListMain">
                        <strong>{ev.title}</strong>
                        {ev.extended && formatExtendedSchedule(ev.schedule) && (
                          <p className="calExtendedSched">{formatExtendedSchedule(ev.schedule)}</p>
                        )}
                        {ev.description && <p>{ev.description}</p>}
                        <div className="calTableEvBadges">
                          {ev.extended && <span className="calOpenBadge">PROLUNGATO</span>}
                          {ev.space && (
                            <span
                              className="calSpacePill"
                              style={{background: ev.spaceColor || "#e2e8f0", color: contrastText(ev.spaceColor || "#e2e8f0")}}
                            >
                              {ev.space}
                            </span>
                          )}
                          <span className="calCatTag">{CATEGORY_LABELS[ev.category] || ev.category}</span>
                          {ev.nature && <span className="calSpanTag">{NATURE_LABELS[ev.nature]}</span>}
                          {ev.visibility === "privato" && <span className="calSpanTag">🔒 Privato</span>}
                          {(ev.tags || []).map(tag => <span key={tag} className="calSpanTag">#{tag}</span>)}
                          {(ev.ancRequested || ev.serviceNote) && <span className="calAncTag">{ev.ancNotes ? `ANC: ${ev.ancNotes}` : (ev.serviceNote || "ANC")}</span>}
                          {ev.status === "da_confermare" && <span className="calDraftBadge">Da confermare</span>}
                        </div>
                      </div>
                    </button>
                  ))}
                </div>
              )}
            </section>
          )}
        </>
      )}

      {/* --- Modale Crea / Modifica Evento --- */}
      {eventModalOpen && (
        <div className="dialogBackdrop" onMouseDown={e => {if (e.target === e.currentTarget) setEventModalOpen(false);}}>
          <div className="dialog calModal" role="dialog" aria-modal="true" aria-labelledby="calEventDialogTitle">
            <div className="dialogTop">
              <div>
                <div className="eyebrow">{eventDraft.id ? "MODIFICA EVENTO" : "NUOVO EVENTO"}</div>
                <h2 id="calEventDialogTitle">{eventDraft.id ? eventDraft.title : "Aggiungi evento al calendario"}</h2>
              </div>
              <button type="button" className="squareBtn" onClick={() => setEventModalOpen(false)}>✕</button>
            </div>

            <form className="calFormGrid" onSubmit={handleSaveEvent} noValidate>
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
                  {eventDraft.status === "confermato" && writable && (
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
                <span>Spazio / Sala {eventDraft.status !== "annullato" ? "*" : ""} (scrivi o scegli Altro)</span>
                <SpaceCombobox
                  spaces={calState?.spaces || []}
                  value={eventDraft.space}
                  onChange={handleSpaceSelectInForm}
                  disabled={!writable}
                  placeholder="Inizia a scrivere (es. Biblioteca, Centro Sociale, Sala…)"
                  emptyLabel="(Nessuno spazio specifico)"
                  ariaLabel="Spazio o sala evento"
                  allowOther
                  otherMode={spaceOtherMode}
                  otherText={spaceOtherText}
                  otherColor={spaceOtherColor}
                  otherSaveToCatalog={spaceOtherSave}
                  onOtherModeChange={setSpaceOtherMode}
                  onOtherTextChange={setSpaceOtherText}
                  onOtherColorChange={setSpaceOtherColor}
                  onOtherSaveToCatalogChange={setSpaceOtherSave}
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

              <div className="dialogActions calModalActions full">
                {eventDraft.id && writable && (
                  <button type="button" className="btn danger small" disabled={busy} onClick={handleDeleteEvent}>
                    Elimina evento
                  </button>
                )}
                <div className="calModalRightActions">
                  <button type="button" className="btn light" onClick={() => setEventModalOpen(false)}>Chiudi</button>
                  {writable && (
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

      {/* --- Modale Importazione PDF / DOCX --- */}
      {importModalOpen && (
        <div className="dialogBackdrop" onMouseDown={e => {if (e.target === e.currentTarget) setImportModalOpen(false);}}>
          <div className="dialog calModal" role="dialog" aria-modal="true" aria-labelledby="calImportDialogTitle">
            <div className="dialogTop">
              <div>
                <div className="eyebrow">POPOLAMENTO INIZIALE</div>
                <h2 id="calImportDialogTitle">Importa eventi da PDF o DOCX</h2>
              </div>
              <button type="button" className="squareBtn" onClick={() => setImportModalOpen(false)}>✕</button>
            </div>
            <p>
              Carica il file <strong>.pdf</strong> o <strong>.docx</strong> del calendario eventi attuale: il sistema
              riconosce automaticamente mesi, date, sale (e colori), matrimoni, testo rosso (<em>da confermare</em>),
              eventi multi-giorno e colonna <strong>ANC</strong>, saltando eventuali duplicati già presenti.
            </p>
            <div className="calImportPicker">
              <input
                ref={importInputRef}
                type="file"
                accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                style={{display: "none"}}
                onChange={e => {
                  handleSelectImportFile(e.target.files?.[0] || null);
                  e.target.value = "";
                }}
              />
              <button type="button" className="btn light" disabled={busy} onClick={() => importInputRef.current?.click()}>
                📄 {importFile ? `Cambia file (${importFile.name})` : "Scegli file PDF o DOCX…"}
              </button>
            </div>

            {importPreview && (
              <div className="calImportPreviewBox">
                <div className="calImportStats">
                  <span>Eventi letti: <strong>{importPreview.parsedCount}</strong></span>
                  <span>Nuovi da importare: <strong>{importPreview.newCount}</strong></span>
                  <span>Già presenti (saltati): <strong>{importPreview.duplicateCount}</strong></span>
                </div>
                {importPreview.preview.length > 0 && (
                  <div className="calImportList">
                    {importPreview.preview.map((item, idx) => (
                      <div key={idx} className="calImportRow">
                        <span>{formatDateIt(item.startDate)}{item.endDate !== item.startDate ? ` → ${formatDateIt(item.endDate)}` : ""}</span>
                        <strong>{item.title}</strong>
                        <span>{item.space || "—"}</span>
                        <span>{item.status === "da_confermare" ? "Da confermare" : "Confermato"}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            <div className="dialogActions">
              <button type="button" className="btn light" onClick={() => setImportModalOpen(false)}>Annulla</button>
              <button
                type="button"
                className="btn primary"
                disabled={busy || !importPreview || importPreview.newCount === 0}
                onClick={handleCommitImport}
              >
                {busy ? "Importazione…" : `Importa ${importPreview?.newCount || 0} eventi in SharePoint`}
              </button>
            </div>
          </div>
        </div>
      )}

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

            {settingsTab === "general" ? (
              <form className="calFormGrid" onSubmit={handleSaveConfig}>
                <label className="calField full">
                  <span>Cartella SharePoint sincronizzata</span>
                  <div className="calFolderRow">
                    <input value={folderInput} onChange={e => setFolderInput(e.target.value)}/>
                    {hasDesktopBridge && (
                      <button type="button" className="btn light small" onClick={handleBrowseFolder}>Sfoglia…</button>
                    )}
                  </div>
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
                <label className="checkOption full">
                  <input type="checkbox" checked={cfgAutoExport} onChange={e => setCfgAutoExport(e.target.checked)}/>
                  Aggiorna automaticamente i 5 file (Excel, DOCX, PDF uso interno, PDF pubblico, PDF ANC) in SharePoint dopo ogni modifica
                </label>
                <div className="dialogActions calModalActions full">
                  <div className="calConflictRowBtns">
                    <button type="button" className="btn danger small" onClick={handleDisconnectFolder}>
                      Scollega cartella
                    </button>
                    {writable && (
                      <>
                        <button type="button" className="btn light small" disabled={busy} onClick={handleNormalizeAllTexts}>
                          ✨ Regolarizza testi esistenti
                        </button>
                        {isBeta && (
                          <button type="button" className="btn danger small" disabled={busy} onClick={handleClearAllEvents}>
                            Svuota calendario (BETA)
                          </button>
                        )}
                      </>
                    )}
                  </div>
                  <div className="calModalRightActions">
                    <button type="button" className="btn light" onClick={() => setSettingsOpen(false)}>Chiudi</button>
                    <button type="submit" className="btn primary" disabled={busy}>Salva impostazioni</button>
                  </div>
                </div>
              </form>
            ) : (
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
    </div>
  );
}
