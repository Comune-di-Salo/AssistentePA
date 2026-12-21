import {computeEventMissingFields, getTodayIso} from "./calendarAlerts";
import {
  getEventRooms,
  type CalendarCategory,
  CalendarEvent,
  CalendarNature,
  CalendarStatus,
  CalendarVisibility,
} from "./types";

export const MAX_CUSTOM_QUICK_FILTERS = 5;
export const CUSTOM_QUICK_FILTERS_STORAGE_KEY = "assistente_pa_calendar_custom_quick_filters_v1";
export const UNKNOWN_AUTHOR_TOKEN = "__unknown__";

export type CustomFilterDatePreset =
  | "all"
  | "from_today"
  | "until_today"
  | "next_30_days"
  | "current_year"
  | "custom";

export const DATE_PRESET_OPTIONS: Array<{value: CustomFilterDatePreset; label: string}> = [
  {value: "all", label: "Da sempre a sempre"},
  {value: "from_today", label: "Da oggi in poi"},
  {value: "until_today", label: "Fino ad oggi"},
  {value: "next_30_days", label: "Prossimi 30 giorni"},
  {value: "current_year", label: "Anno corrente"},
  {value: "custom", label: "Date personalizzate"},
];

export type CalendarCustomQuickFilter = {
  id: string;
  name: string;
  spaces: string[];
  categories: CalendarCategory[];
  natures: CalendarNature[];
  visibilities: CalendarVisibility[];
  statuses: CalendarStatus[];
  authors: string[];
  tags: string[];
  onlyAnc: boolean;
  onlyIncomplete: boolean;
  datePreset: CustomFilterDatePreset;
  dateFrom: string;
  dateTo: string;
  createdAt: string;
  updatedAt: string;
};

export type CalendarCustomQuickFilterDraft = Omit<
  CalendarCustomQuickFilter,
  "id" | "createdAt" | "updatedAt"
> & {
  id?: string;
};

const VALID_DATE_PRESETS = new Set<CustomFilterDatePreset>([
  "all",
  "from_today",
  "until_today",
  "next_30_days",
  "current_year",
  "custom",
]);

function cleanIsoDate(raw: unknown): string {
  const s = String(raw || "").trim();
  return /^\d{4}-\d{2}-\d{2}$/.test(s) ? s : "";
}

function addDaysIso(iso: string, deltaDays: number): string {
  const parts = iso.split("-").map(Number);
  if (parts.length !== 3 || parts.some(Number.isNaN)) return iso;
  const dt = new Date(parts[0], parts[1] - 1, parts[2] + deltaDays);
  const y = dt.getFullYear();
  const m = String(dt.getMonth() + 1).padStart(2, "0");
  const d = String(dt.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function formatDateItShort(iso: string): string {
  const parts = String(iso || "").split("-");
  if (parts.length !== 3) return iso;
  return `${parts[2]}/${parts[1]}/${parts[0]}`;
}

function uniqueStringList(raw: unknown): string[] {
  if (!Array.isArray(raw)) return [];
  const seen = new Set<string>();
  const out: string[] = [];
  for (const item of raw) {
    const clean = String(item ?? "").trim();
    if (!clean) continue;
    const key = clean.toLocaleLowerCase("it");
    if (seen.has(key)) continue;
    seen.add(key);
    out.push(clean);
  }
  return out;
}

export function createEmptyCustomFilterDraft(): CalendarCustomQuickFilterDraft {
  return {
    name: "",
    spaces: [],
    categories: [],
    natures: [],
    visibilities: [],
    statuses: [],
    authors: [],
    tags: [],
    onlyAnc: false,
    onlyIncomplete: false,
    datePreset: "all",
    dateFrom: "",
    dateTo: "",
  };
}

export function resolveCustomFilterDateRange(
  filter: Pick<CalendarCustomQuickFilter, "datePreset" | "dateFrom" | "dateTo">,
  todayIsoStr: string = getTodayIso()
): {from: string; to: string} {
  const today = cleanIsoDate(todayIsoStr) || getTodayIso();
  const year = today.slice(0, 4);
  switch (filter.datePreset) {
    case "all":
      return {from: "", to: ""};
    case "from_today":
      return {from: today, to: ""};
    case "until_today":
      return {from: "", to: today};
    case "next_30_days":
      return {from: today, to: addDaysIso(today, 29)};
    case "current_year":
      return {from: `${year}-01-01`, to: `${year}-12-31`};
    case "custom":
    default:
      return {
        from: cleanIsoDate(filter.dateFrom),
        to: cleanIsoDate(filter.dateTo),
      };
  }
}

export function describeCustomFilterDateRange(
  filter: Pick<CalendarCustomQuickFilter, "datePreset" | "dateFrom" | "dateTo">
): string {
  switch (filter.datePreset) {
    case "all":
      return "Da sempre a sempre";
    case "from_today":
      return "Da oggi in poi";
    case "until_today":
      return "Fino ad oggi";
    case "next_30_days":
      return "Prossimi 30 giorni";
    case "current_year":
      return "Anno corrente";
    case "custom": {
      const from = cleanIsoDate(filter.dateFrom);
      const to = cleanIsoDate(filter.dateTo);
      if (from && to) return `Dal ${formatDateItShort(from)} al ${formatDateItShort(to)}`;
      if (from) return `Dal ${formatDateItShort(from)} in poi`;
      if (to) return `Fino al ${formatDateItShort(to)}`;
      return "Da sempre a sempre";
    }
    default:
      return "Da sempre a sempre";
  }
}

export function matchesCustomQuickFilter(
  ev: CalendarEvent,
  filter: Pick<
    CalendarCustomQuickFilter,
    | "spaces"
    | "categories"
    | "natures"
    | "visibilities"
    | "statuses"
    | "authors"
    | "tags"
    | "onlyAnc"
    | "onlyIncomplete"
    | "datePreset"
    | "dateFrom"
    | "dateTo"
  >,
  todayIsoStr: string = getTodayIso()
): boolean {
  if (filter.spaces.length > 0) {
    const selectedSpaces = new Set(filter.spaces.map(s => s.trim().toLocaleLowerCase("it")).filter(Boolean));
    const evSpaces = getEventRooms(ev).map(s => s.trim().toLocaleLowerCase("it"));
    const evBackup = (ev.backupSpace || "").trim().toLocaleLowerCase("it");
    if (!evSpaces.some(s => selectedSpaces.has(s)) && !selectedSpaces.has(evBackup)) {
      return false;
    }
  }

  if (filter.categories.length > 0 && !filter.categories.includes(ev.category)) {
    return false;
  }

  if (filter.natures.length > 0) {
    const nat = (ev.nature || "comunale") as CalendarNature;
    if (!filter.natures.includes(nat)) return false;
  }

  if (filter.visibilities.length > 0) {
    const vis = (ev.visibility || "pubblico") as CalendarVisibility;
    if (!filter.visibilities.includes(vis)) return false;
  }

  if (filter.statuses.length > 0 && !filter.statuses.includes(ev.status)) {
    return false;
  }

  if (filter.authors.length > 0) {
    const cre = ev.created_by?.full_name?.trim() || "";
    const upd = ev.updated_by?.full_name?.trim() || "";
    const matchesUnknown = filter.authors.includes(UNKNOWN_AUTHOR_TOKEN) && !cre;
    const matchesNamed =
      (Boolean(cre) && filter.authors.includes(cre)) ||
      (Boolean(upd) && filter.authors.includes(upd));
    if (!matchesUnknown && !matchesNamed) return false;
  }

  if (filter.tags.length > 0) {
    const wantedTags = new Set(filter.tags.map(t => t.trim().toLocaleLowerCase("it")).filter(Boolean));
    const evTags = Array.isArray(ev.tags) ? ev.tags : [];
    const hasTag = evTags.some(t => wantedTags.has(String(t || "").trim().toLocaleLowerCase("it")));
    if (!hasTag) return false;
  }

  if (filter.onlyAnc && !ev.ancRequested && !(ev.serviceNote || "").trim()) {
    return false;
  }

  if (filter.onlyIncomplete) {
    const miss = Array.isArray(ev.missingFields) ? ev.missingFields : computeEventMissingFields(ev);
    if (miss.length === 0) return false;
  }

  const {from, to} = resolveCustomFilterDateRange(filter, todayIsoStr);
  if (from || to) {
    const evStart = String(ev.startDate || "").trim();
    const evEnd = String(ev.endDate || ev.startDate || "").trim();
    if (from && (!evEnd || evEnd < from)) return false;
    if (to && (!evStart || evStart > to)) return false;
  }

  return true;
}

export function validateCustomQuickFilterDraft(
  draft: Pick<CalendarCustomQuickFilterDraft, "name" | "datePreset" | "dateFrom" | "dateTo">
): string {
  if (!String(draft.name || "").trim()) {
    return "Inserisci un nome obbligatorio per il filtro rapido personalizzato.";
  }
  if (draft.datePreset === "custom") {
    const from = cleanIsoDate(draft.dateFrom);
    const to = cleanIsoDate(draft.dateTo);
    if (from && to && from > to) {
      return "La data di inizio non può essere successiva alla data di fine.";
    }
  }
  return "";
}

export function sanitizeCustomFilterFilenameSlug(name: string): string {
  const ascii = String(name || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[^a-zA-Z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "")
    .slice(0, 48)
    .replace(/^_+|_+$/g, "");
  return ascii || "filtro";
}

export function summarizeCustomFilterCriteria(
  filter: Pick<
    CalendarCustomQuickFilter,
    | "spaces"
    | "categories"
    | "natures"
    | "visibilities"
    | "statuses"
    | "authors"
    | "tags"
    | "onlyAnc"
    | "onlyIncomplete"
    | "datePreset"
    | "dateFrom"
    | "dateTo"
  >
): string {
  const parts: string[] = [];
  if (filter.spaces.length > 0) parts.push(`${filter.spaces.length} spazi`);
  if (filter.categories.length > 0) parts.push(`${filter.categories.length} tipologie`);
  if (filter.natures.length > 0) parts.push(`${filter.natures.length} inquadramenti`);
  if (filter.visibilities.length > 0) parts.push(`${filter.visibilities.length} visibilità`);
  if (filter.statuses.length > 0) parts.push(`${filter.statuses.length} stati`);
  if (filter.authors.length > 0) parts.push(`${filter.authors.length} autori`);
  if (filter.tags.length > 0) parts.push(`${filter.tags.length} tag`);
  if (filter.onlyAnc) parts.push("Solo ANC");
  if (filter.onlyIncomplete) parts.push("Dati mancanti");
  parts.push(describeCustomFilterDateRange(filter));
  return parts.join(" · ");
}

function normalizeStoredCustomFilter(raw: unknown): CalendarCustomQuickFilter | null {
  if (!raw || typeof raw !== "object") return null;
  const obj = raw as Record<string, unknown>;
  const id = String(obj.id || "").trim();
  const name = String(obj.name || "").trim();
  if (!id || !name) return null;
  const rawPreset = String(obj.datePreset || "all") as CustomFilterDatePreset;
  const datePreset: CustomFilterDatePreset = VALID_DATE_PRESETS.has(rawPreset) ? rawPreset : "all";
  return {
    id,
    name,
    spaces: uniqueStringList(obj.spaces),
    categories: uniqueStringList(obj.categories) as CalendarCategory[],
    natures: uniqueStringList(obj.natures) as CalendarNature[],
    visibilities: uniqueStringList(obj.visibilities) as CalendarVisibility[],
    statuses: uniqueStringList(obj.statuses) as CalendarStatus[],
    authors: uniqueStringList(obj.authors),
    tags: uniqueStringList(obj.tags),
    onlyAnc: Boolean(obj.onlyAnc),
    onlyIncomplete: Boolean(obj.onlyIncomplete),
    datePreset,
    dateFrom: cleanIsoDate(obj.dateFrom),
    dateTo: cleanIsoDate(obj.dateTo),
    createdAt: String(obj.createdAt || ""),
    updatedAt: String(obj.updatedAt || ""),
  };
}

export function loadCustomQuickFilters(): CalendarCustomQuickFilter[] {
  if (typeof window === "undefined" || !window.localStorage) return [];
  try {
    const raw = window.localStorage.getItem(CUSTOM_QUICK_FILTERS_STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed
      .map(normalizeStoredCustomFilter)
      .filter((item): item is CalendarCustomQuickFilter => Boolean(item))
      .slice(0, MAX_CUSTOM_QUICK_FILTERS);
  } catch {
    return [];
  }
}

export function saveCustomQuickFilters(filters: CalendarCustomQuickFilter[]): void {
  if (typeof window === "undefined" || !window.localStorage) return;
  try {
    const normalized = filters
      .map(normalizeStoredCustomFilter)
      .filter((item): item is CalendarCustomQuickFilter => Boolean(item))
      .slice(0, MAX_CUSTOM_QUICK_FILTERS);
    window.localStorage.setItem(CUSTOM_QUICK_FILTERS_STORAGE_KEY, JSON.stringify(normalized));
  } catch {
    // Ignore storage quota / privacy mode failures locally without blocking UI
  }
}
