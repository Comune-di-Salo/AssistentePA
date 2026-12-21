import {getTodayIso} from "./calendarAlerts";
import {
  getEventRooms,
  type CalendarCategory,
  CalendarEvent,
  CalendarNature,
  CalendarSpace,
  CalendarStatus,
} from "./types";

export type StatsDatePreset =
  | "current_year"
  | "prev_year"
  | "last_6_months"
  | "next_6_months"
  | "all"
  | "custom";

export type StatsVisibilityOption = "pubblico" | "uso_interno" | "anc";

export type CalendarStatsFilters = {
  datePreset: StatsDatePreset;
  dateFrom: string;
  dateTo: string;
  spaces: string[];
  categories: CalendarCategory[];
  natures: CalendarNature[];
  visibilities: StatsVisibilityOption[];
  statuses: CalendarStatus[];
};

export type StatsReportSections = {
  kpi: boolean;
  monthly_charts: boolean;
  by_space: boolean;
  by_category: boolean;
  event_list: boolean;
};

export type StatsReportFormat = "pdf" | "docx" | "xlsx";

export type MonthlyPoint = {
  key: string;
  label: string;
  shortLabel: string;
  count: number;
  pct: number;
  ancCount: number;
};

export type SpaceStatRow = {
  name: string;
  color: string;
  count: number;
  pct: number;
  ancCount: number;
  confirmedCount: number;
};

export type CategoryStatRow = {
  key: string;
  label: string;
  shortLabel: string;
  color: string;
  count: number;
  pct: number;
  ancCount: number;
  confirmedCount: number;
};

export type DimensionStatRow = {
  key: string;
  label: string;
  color: string;
  count: number;
  pct: number;
  ancCount: number;
};

export type WeekdayStatRow = {
  index: number;
  label: string;
  shortLabel: string;
  count: number;
  pct: number;
  ancCount: number;
  isPeak: boolean;
};

export type CalendarStatsResult = {
  totalEvents: number;
  confirmedCount: number;
  pendingCount: number;
  cancelledCount: number;
  ancCount: number;
  ancPct: number;
  ancNotifiedCount: number;
  ancPendingCount: number;
  topSpace: {name: string; count: number; pct: number; color: string} | null;
  avgEventsPerMonth: number;
  occupiedDays: number;
  activeMonths: number;
  spanMonths: number;
  monthly: MonthlyPoint[];
  bySpace: SpaceStatRow[];
  byCategory: CategoryStatRow[];
  byNature: DimensionStatRow[];
  byVisibility: DimensionStatRow[];
  publicCount: number;
  internalCount: number;
  publicPct: number;
  internalPct: number;
  weekdays: WeekdayStatRow[];
};

export const MONTHS_FULL_IT = [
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
] as const;

export const MONTHS_SHORT_IT = [
  "Gen",
  "Feb",
  "Mar",
  "Apr",
  "Mag",
  "Giu",
  "Lug",
  "Ago",
  "Set",
  "Ott",
  "Nov",
  "Dic",
] as const;

export const WEEKDAYS_FULL_IT = [
  "Lunedì",
  "Martedì",
  "Mercoledì",
  "Giovedì",
  "Venerdì",
  "Sabato",
  "Domenica",
] as const;

export const WEEKDAYS_SHORT_IT = ["Lun", "Mar", "Mer", "Gio", "Ven", "Sab", "Dom"] as const;

export const STATS_DATE_PRESETS: Array<{value: StatsDatePreset; label: string}> = [
  {value: "current_year", label: "Anno corrente"},
  {value: "prev_year", label: "Anno precedente"},
  {value: "last_6_months", label: "Ultimi 6 mesi"},
  {value: "next_6_months", label: "Prossimi 6 mesi"},
  {value: "all", label: "Tutto lo storico"},
];

export const STATS_CATEGORY_LABELS: Record<CalendarCategory, string> = {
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

export const STATS_CATEGORY_SHORT_LABELS: Record<CalendarCategory, string> = {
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

export const STATS_NATURE_LABELS: Record<CalendarNature, string> = {
  comunale: "Iniziativa comunale",
  patrocinata: "Iniziativa patrocinata",
  terzi: "Terzi / Concessione spazio",
  istituzionale: "Uso interno / Istituzionale",
};

export const STATS_VISIBILITY_OPTIONS: Array<{value: StatsVisibilityOption; label: string}> = [
  {value: "pubblico", label: "Pubblico"},
  {value: "uso_interno", label: "Uso interno"},
  {value: "anc", label: "ANC"},
];

export const STATS_STATUS_LABELS: Record<CalendarStatus, string> = {
  confermato: "Confermato",
  da_confermare: "Da confermare",
  annullato: "Annullato",
};

const CATEGORY_PALETTE: Record<string, string> = {
  evento: "#0f766e",
  incontro: "#0284c7",
  corso: "#9333ea",
  mostra: "#d97706",
  assemblea: "#2563eb",
  matrimonio: "#ec4899",
  condominiale: "#64748b",
  chiusura: "#dc2626",
  festivita: "#eab308",
};

const NATURE_PALETTE: Record<string, string> = {
  comunale: "#147b73",
  patrocinata: "#2563eb",
  terzi: "#d97706",
  istituzionale: "#64748b",
};

const VISIBILITY_PALETTE: Record<string, string> = {
  pubblico: "#147b73",
  uso_interno: "#475569",
  anc: "#1e3a8a",
};

export function createDefaultStatsFilters(): CalendarStatsFilters {
  return {
    datePreset: "current_year",
    dateFrom: "",
    dateTo: "",
    spaces: [],
    categories: [],
    natures: [],
    visibilities: [],
    statuses: [],
  };
}

export function createDefaultReportSections(): StatsReportSections {
  return {
    kpi: true,
    monthly_charts: true,
    by_space: true,
    by_category: true,
    event_list: true,
  };
}

export function isEventAnc(ev: Pick<CalendarEvent, "ancRequested" | "serviceNote">): boolean {
  return Boolean(ev.ancRequested || String(ev.serviceNote || "").toLowerCase().includes("anc"));
}

export function safePct(part: number, total: number): number {
  if (!total || total <= 0 || !Number.isFinite(part)) return 0;
  return Math.round((part / total) * 1000) / 10;
}

export function formatPctIt(pct: number): string {
  const safe = Number.isFinite(pct) ? pct : 0;
  return `${safe.toFixed(1).replace(".", ",")}%`;
}

function cleanIsoDate(raw: unknown): string {
  const s = String(raw || "").trim().slice(0, 10);
  return /^\d{4}-\d{2}-\d{2}$/.test(s) ? s : "";
}

function parseIsoParts(iso: string): {y: number; m: number; d: number} | null {
  const clean = cleanIsoDate(iso);
  if (!clean) return null;
  const [y, m, d] = clean.split("-").map(Number);
  if (!y || !m || !d) return null;
  return {y, m, d};
}

function formatIsoParts(y: number, m: number, d: number): string {
  return `${String(y).padStart(4, "0")}-${String(m).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
}

function addMonthsClamped(iso: string, deltaMonths: number): string {
  const parts = parseIsoParts(iso);
  if (!parts) return iso;
  const zeroMonth = parts.m - 1 + deltaMonths;
  const targetYear = parts.y + Math.floor(zeroMonth / 12);
  const targetMonthZero = ((zeroMonth % 12) + 12) % 12;
  const maxDayInMonth = new Date(Date.UTC(targetYear, targetMonthZero + 1, 0)).getUTCDate();
  const clampedDay = Math.min(parts.d, maxDayInMonth);
  return formatIsoParts(targetYear, targetMonthZero + 1, clampedDay);
}

export function formatDateItShort(iso: string): string {
  const clean = cleanIsoDate(iso);
  if (!clean) return iso;
  return `${clean.slice(8, 10)}/${clean.slice(5, 7)}/${clean.slice(0, 4)}`;
}

export function resolveStatsDateRange(
  preset: StatsDatePreset,
  dateFrom: string,
  dateTo: string,
  todayIsoStr: string = getTodayIso()
): {from: string; to: string} {
  const today = cleanIsoDate(todayIsoStr) || getTodayIso();
  const yearNum = Number(today.slice(0, 4)) || new Date().getFullYear();

  switch (preset) {
    case "current_year":
      return {from: `${yearNum}-01-01`, to: `${yearNum}-12-31`};
    case "prev_year":
      return {from: `${yearNum - 1}-01-01`, to: `${yearNum - 1}-12-31`};
    case "last_6_months":
      return {from: addMonthsClamped(today, -6), to: today};
    case "next_6_months":
      return {from: today, to: addMonthsClamped(today, 6)};
    case "all":
      return {from: "", to: ""};
    case "custom":
    default: {
      const f = cleanIsoDate(dateFrom);
      const t = cleanIsoDate(dateTo);
      if (f && t && f > t) return {from: t, to: f};
      return {from: f, to: t};
    }
  }
}

export function buildAvailableSpaces(
  spaces: CalendarSpace[],
  events: CalendarEvent[]
): CalendarSpace[] {
  const out: CalendarSpace[] = [];
  const seen = new Set<string>();

  const pushSpace = (sp: CalendarSpace) => {
    const cleanName = String(sp.name || "").trim();
    if (!cleanName) return;
    const key = cleanName.toLocaleLowerCase("it");
    if (seen.has(key)) return;
    seen.add(key);
    out.push({
      ...sp,
      name: cleanName,
      color: sp.color || "#cbd5e1",
      textColor: sp.textColor || "#0f172a",
    });
  };

  for (const sp of spaces || []) {
    pushSpace(sp);
  }

  // Assicura sempre la presenza degli spazi Biblioteca ufficiali
  const requiredBibRooms: CalendarSpace[] = [
    {id: "biblioteca_aula_corsi", name: "Biblioteca Aula Corsi", color: "#a21caf", textColor: "#ffffff", domain: "spazi", checkConflicts: true},
    {id: "biblioteca_esterno", name: "Biblioteca Esterno", color: "#9333ea", textColor: "#ffffff", domain: "spazi", checkConflicts: true},
    {id: "biblioteca_aula_studio", name: "Biblioteca Aula Studio", color: "#7e22ce", textColor: "#ffffff", domain: "spazi", checkConflicts: true},
    {id: "biblioteca_corridoio_primo_piano", name: "Biblioteca Corridoio Primo Piano", color: "#86198f", textColor: "#ffffff", domain: "spazi", checkConflicts: true},
    {id: "biblioteca_stanza_26", name: "Biblioteca Stanza 26", color: "#6b21a8", textColor: "#ffffff", domain: "spazi", checkConflicts: true},
  ];
  for (const bibRoom of requiredBibRooms) {
    const bibKey = bibRoom.name.toLocaleLowerCase("it");
    if (!seen.has(bibKey)) {
      const lastBibIdx = out.reduce(
        (acc, item, idx) => (item.name.toLocaleLowerCase("it").startsWith("biblioteca") ? idx : acc),
        -1
      );
      if (lastBibIdx >= 0) {
        out.splice(lastBibIdx + 1, 0, bibRoom);
        seen.add(bibKey);
      } else {
        pushSpace(bibRoom);
      }
    }
  }

  for (const ev of events || []) {
    for (const evSpace of getEventRooms(ev)) {
      pushSpace({
        id: evSpace.toLocaleLowerCase("it").replace(/[^a-z0-9]+/g, "_"),
        name: evSpace,
        color: ev.spaceColor || "#cbd5e1",
        textColor: "#0f172a",
        domain: ev.domain || "spazi",
        checkConflicts: true,
      });
    }
  }

  return out;
}

export function filterCalendarStatsEvents(
  events: CalendarEvent[],
  filters: CalendarStatsFilters,
  todayIsoStr: string = getTodayIso()
): CalendarEvent[] {
  const {from, to} = resolveStatsDateRange(
    filters.datePreset,
    filters.dateFrom,
    filters.dateTo,
    todayIsoStr
  );
  const selectedSpaces = new Set(
    filters.spaces.map(s => s.trim().toLocaleLowerCase("it")).filter(Boolean)
  );
  const selectedCategories = new Set(filters.categories);
  const selectedNatures = new Set(filters.natures);
  const selectedVis = new Set(filters.visibilities);
  const selectedStatuses = new Set(filters.statuses);

  return (events || []).filter(ev => {
    const evStart = cleanIsoDate(ev.startDate);
    const evEnd = cleanIsoDate(ev.endDate) || evStart;
    if (from && (!evEnd || evEnd < from)) return false;
    if (to && (!evStart || evStart > to)) return false;

    if (selectedSpaces.size > 0) {
      const evSpaces = getEventRooms(ev).map(s => s.toLocaleLowerCase("it"));
      if (!evSpaces.some(s => selectedSpaces.has(s))) return false;
    }

    if (selectedCategories.size > 0 && !selectedCategories.has(ev.category)) {
      return false;
    }

    if (selectedNatures.size > 0) {
      const nat = (ev.nature || "comunale") as CalendarNature;
      if (!selectedNatures.has(nat)) return false;
    }

    if (selectedVis.size > 0) {
      const vis = (ev.visibility || "pubblico") === "privato" ? "uso_interno" : "pubblico";
      const matchesVisFacet =
        (selectedVis.has("pubblico") && vis === "pubblico") ||
        (selectedVis.has("uso_interno") && vis === "uso_interno") ||
        (selectedVis.has("anc") && isEventAnc(ev));
      if (!matchesVisFacet) return false;
    }

    if (selectedStatuses.size > 0 && !selectedStatuses.has(ev.status)) {
      return false;
    }

    return true;
  });
}

function monthDiffInclusive(fromYm: string, toYm: string): number {
  const y1 = Number(fromYm.slice(0, 4));
  const m1 = Number(fromYm.slice(5, 7));
  const y2 = Number(toYm.slice(0, 4));
  const m2 = Number(toYm.slice(5, 7));
  if (!y1 || !m1 || !y2 || !m2) return 1;
  return Math.max(1, (y2 - y1) * 12 + (m2 - m1) + 1);
}

function iterMonthKeys(fromYm: string, toYm: string, maxMonths = 36): string[] {
  let y = Number(fromYm.slice(0, 4));
  let m = Number(fromYm.slice(5, 7));
  const endY = Number(toYm.slice(0, 4));
  const endM = Number(toYm.slice(5, 7));
  if (!y || !m || !endY || !endM) return [];
  const out: string[] = [];
  while ((y < endY || (y === endY && m <= endM)) && out.length < maxMonths) {
    out.push(`${String(y).padStart(4, "0")}-${String(m).padStart(2, "0")}`);
    m += 1;
    if (m > 12) {
      m = 1;
      y += 1;
    }
  }
  return out;
}

function addDaysIsoUtc(iso: string, days: number): string {
  const parts = parseIsoParts(iso);
  if (!parts) return iso;
  const dt = new Date(Date.UTC(parts.y, parts.m - 1, parts.d + days));
  return formatIsoParts(dt.getUTCFullYear(), dt.getUTCMonth() + 1, dt.getUTCDate());
}

function weekdayMondayZero(iso: string): number | null {
  const parts = parseIsoParts(iso);
  if (!parts) return null;
  const jsDay = new Date(Date.UTC(parts.y, parts.m - 1, parts.d)).getUTCDay();
  return (jsDay + 6) % 7;
}

export function computeCalendarStats(
  filteredEvents: CalendarEvent[],
  allSpaces: CalendarSpace[],
  resolvedRange: {from: string; to: string}
): CalendarStatsResult {
  const totalEvents = filteredEvents.length;
  let confirmedCount = 0;
  let pendingCount = 0;
  let cancelledCount = 0;
  let ancCount = 0;
  let ancNotifiedCount = 0;
  let publicCount = 0;
  let internalCount = 0;

  const spaceColorMap = new Map<string, string>();
  for (const sp of allSpaces || []) {
    const key = String(sp.name || "").trim().toLocaleLowerCase("it");
    if (key) spaceColorMap.set(key, sp.color || "#cbd5e1");
  }

  const occupiedDateSet = new Set<string>();
  const monthBuckets = new Map<string, {count: number; ancCount: number}>();
  const weekdayBuckets = Array.from({length: 7}, () => ({count: 0, ancCount: 0}));
  const spaceMap = new Map<string, {name: string; color: string; count: number; ancCount: number; confirmedCount: number}>();
  const catMap = new Map<string, {count: number; ancCount: number; confirmedCount: number}>();
  const natMap = new Map<string, {count: number; ancCount: number}>();

  let minStartYm = "";
  let maxStartYm = "";

  const clampFrom = cleanIsoDate(resolvedRange.from);
  const clampTo = cleanIsoDate(resolvedRange.to);

  for (const ev of filteredEvents) {
    if (ev.status === "confermato") confirmedCount += 1;
    else if (ev.status === "da_confermare") pendingCount += 1;
    else if (ev.status === "annullato") cancelledCount += 1;

    const anc = isEventAnc(ev);
    if (anc) {
      ancCount += 1;
      if (ev.ancNotified) ancNotifiedCount += 1;
    }

    if ((ev.visibility || "pubblico") === "privato") {
      internalCount += 1;
    } else {
      publicCount += 1;
    }

    const sd = cleanIsoDate(ev.startDate);
    const ed = cleanIsoDate(ev.endDate) || sd;
    if (sd) {
      const ym = sd.slice(0, 7);
      if (!minStartYm || ym < minStartYm) minStartYm = ym;
      if (!maxStartYm || ym > maxStartYm) maxStartYm = ym;

      const mEntry = monthBuckets.get(ym) || {count: 0, ancCount: 0};
      mEntry.count += 1;
      if (anc) mEntry.ancCount += 1;
      monthBuckets.set(ym, mEntry);

      const wd = weekdayMondayZero(sd);
      if (wd !== null) {
        weekdayBuckets[wd].count += 1;
        if (anc) weekdayBuckets[wd].ancCount += 1;
      }

      const effStart = clampFrom && clampFrom > sd ? clampFrom : sd;
      const effEnd = clampTo && clampTo < ed ? clampTo : ed;
      if (effStart && effEnd && effStart <= effEnd) {
        let cur = effStart;
        for (let step = 0; step < 366 && cur <= effEnd; step += 1) {
          occupiedDateSet.add(cur);
          cur = addDaysIsoUtc(cur, 1);
        }
      }
    }

    const evSpaces = getEventRooms(ev);
    const spList = evSpaces.length > 0 ? evSpaces : ["(Non specificato)"];
    for (let idxSp = 0; idxSp < spList.length; idxSp += 1) {
      const spName = spList[idxSp];
      const spKey = spName.toLocaleLowerCase("it");
      const spEntry = spaceMap.get(spKey) || {
        name: spName,
        color: spaceColorMap.get(spKey) || (idxSp === 0 ? ev.spaceColor : "") || "#94a3b8",
        count: 0,
        ancCount: 0,
        confirmedCount: 0,
      };
      spEntry.count += 1;
      if (anc) spEntry.ancCount += 1;
      if (ev.status === "confermato") spEntry.confirmedCount += 1;
      spaceMap.set(spKey, spEntry);
    }

    const catKey = ev.category || "evento";
    const cEntry = catMap.get(catKey) || {count: 0, ancCount: 0, confirmedCount: 0};
    cEntry.count += 1;
    if (anc) cEntry.ancCount += 1;
    if (ev.status === "confermato") cEntry.confirmedCount += 1;
    catMap.set(catKey, cEntry);

    const natKey = ev.nature || "comunale";
    const nEntry = natMap.get(natKey) || {count: 0, ancCount: 0};
    nEntry.count += 1;
    if (anc) nEntry.ancCount += 1;
    natMap.set(natKey, nEntry);
  }

  const bySpace: SpaceStatRow[] = Array.from(spaceMap.values())
    .map(row => ({
      ...row,
      pct: safePct(row.count, totalEvents),
    }))
    .sort((a, b) => b.count - a.count || a.name.localeCompare(b.name, "it"));

  const topSpace = bySpace[0]
    ? {
        name: bySpace[0].name,
        count: bySpace[0].count,
        pct: bySpace[0].pct,
        color: bySpace[0].color,
      }
    : null;

  let spanMonths = 1;
  let monthKeys: string[] = [];
  if (clampFrom && clampTo && clampFrom <= clampTo) {
    const fYm = clampFrom.slice(0, 7);
    const tYm = clampTo.slice(0, 7);
    spanMonths = monthDiffInclusive(fYm, tYm);
    monthKeys =
      spanMonths <= 36
        ? iterMonthKeys(fYm, tYm, 36)
        : Array.from(monthBuckets.keys()).sort();
  } else if (minStartYm && maxStartYm) {
    spanMonths = monthDiffInclusive(minStartYm, maxStartYm);
    monthKeys =
      spanMonths <= 36
        ? iterMonthKeys(minStartYm, maxStartYm, 36)
        : Array.from(monthBuckets.keys()).sort();
  }

  const monthly: MonthlyPoint[] = monthKeys.map(key => {
    const mm = Number(key.slice(5, 7)) || 1;
    const yy = key.slice(0, 4);
    const b = monthBuckets.get(key) || {count: 0, ancCount: 0};
    return {
      key,
      label: `${MONTHS_FULL_IT[mm - 1] || key} ${yy}`,
      shortLabel: `${MONTHS_SHORT_IT[mm - 1] || key} ${yy.slice(2)}`,
      count: b.count,
      pct: safePct(b.count, totalEvents),
      ancCount: b.ancCount,
    };
  });

  const byCategory: CategoryStatRow[] = Array.from(catMap.entries())
    .map(([key, v]) => ({
      key,
      label: STATS_CATEGORY_LABELS[key as CalendarCategory] || key,
      shortLabel: STATS_CATEGORY_SHORT_LABELS[key as CalendarCategory] || key,
      color: CATEGORY_PALETTE[key] || "#0f766e",
      count: v.count,
      pct: safePct(v.count, totalEvents),
      ancCount: v.ancCount,
      confirmedCount: v.confirmedCount,
    }))
    .sort((a, b) => b.count - a.count || a.label.localeCompare(b.label, "it"));

  const byNature: DimensionStatRow[] = Array.from(natMap.entries())
    .map(([key, v]) => ({
      key,
      label: STATS_NATURE_LABELS[key as CalendarNature] || key,
      color: NATURE_PALETTE[key] || "#64748b",
      count: v.count,
      pct: safePct(v.count, totalEvents),
      ancCount: v.ancCount,
    }))
    .sort((a, b) => b.count - a.count || a.label.localeCompare(b.label, "it"));

  const byVisibility: DimensionStatRow[] = [
    {
      key: "pubblico",
      label: "Pubblico (Aperto al pubblico)",
      color: VISIBILITY_PALETTE.pubblico,
      count: publicCount,
      pct: safePct(publicCount, totalEvents),
      ancCount: filteredEvents.filter(
        e => (e.visibility || "pubblico") !== "privato" && isEventAnc(e)
      ).length,
    },
    {
      key: "uso_interno",
      label: "Uso interno (Privato / Chiuso)",
      color: VISIBILITY_PALETTE.uso_interno,
      count: internalCount,
      pct: safePct(internalCount, totalEvents),
      ancCount: filteredEvents.filter(
        e => e.visibility === "privato" && isEventAnc(e)
      ).length,
    },
  ];

  const maxWd = Math.max(...weekdayBuckets.map(w => w.count), 0);
  const weekdays: WeekdayStatRow[] = weekdayBuckets.map((w, idx) => ({
    index: idx,
    label: WEEKDAYS_FULL_IT[idx],
    shortLabel: WEEKDAYS_SHORT_IT[idx],
    count: w.count,
    pct: safePct(w.count, totalEvents),
    ancCount: w.ancCount,
    isPeak: maxWd > 0 && w.count === maxWd,
  }));

  const activeMonths = Array.from(monthBuckets.values()).filter(v => v.count > 0).length;
  const avgEventsPerMonth =
    totalEvents > 0 ? Math.round((totalEvents / Math.max(1, spanMonths)) * 10) / 10 : 0;

  return {
    totalEvents,
    confirmedCount,
    pendingCount,
    cancelledCount,
    ancCount,
    ancPct: safePct(ancCount, totalEvents),
    ancNotifiedCount,
    ancPendingCount: Math.max(0, ancCount - ancNotifiedCount),
    topSpace,
    avgEventsPerMonth,
    occupiedDays: occupiedDateSet.size,
    activeMonths,
    spanMonths,
    monthly,
    bySpace,
    byCategory,
    byNature,
    byVisibility,
    publicCount,
    internalCount,
    publicPct: safePct(publicCount, totalEvents),
    internalPct: safePct(internalCount, totalEvents),
    weekdays,
  };
}

export function describeStatsFilters(
  filters: CalendarStatsFilters,
  resolvedRange: {from: string; to: string}
): {periodLabel: string; criteriaText: string; activeFilterCount: number} {
  let periodLabel = "Tutto lo storico";
  if (filters.datePreset === "current_year") {
    periodLabel = `Anno corrente (${resolvedRange.from.slice(0, 4)})`;
  } else if (filters.datePreset === "prev_year") {
    periodLabel = `Anno precedente (${resolvedRange.from.slice(0, 4)})`;
  } else if (filters.datePreset === "last_6_months") {
    periodLabel = `Ultimi 6 mesi (${formatDateItShort(resolvedRange.from)} – ${formatDateItShort(resolvedRange.to)})`;
  } else if (filters.datePreset === "next_6_months") {
    periodLabel = `Prossimi 6 mesi (${formatDateItShort(resolvedRange.from)} – ${formatDateItShort(resolvedRange.to)})`;
  } else if (filters.datePreset === "custom") {
    if (resolvedRange.from && resolvedRange.to) {
      periodLabel = `Dal ${formatDateItShort(resolvedRange.from)} al ${formatDateItShort(resolvedRange.to)}`;
    } else if (resolvedRange.from) {
      periodLabel = `Dal ${formatDateItShort(resolvedRange.from)}`;
    } else if (resolvedRange.to) {
      periodLabel = `Fino al ${formatDateItShort(resolvedRange.to)}`;
    }
  }

  const parts: string[] = [];
  if (filters.spaces.length > 0) parts.push(`Spazi: ${filters.spaces.join(", ")}`);
  if (filters.categories.length > 0) {
    parts.push(
      `Tipologie: ${filters.categories.map(c => STATS_CATEGORY_SHORT_LABELS[c] || c).join(", ")}`
    );
  }
  if (filters.natures.length > 0) {
    parts.push(`Inquadramenti: ${filters.natures.map(n => STATS_NATURE_LABELS[n] || n).join(", ")}`);
  }
  if (filters.visibilities.length > 0) {
    const visLbls = filters.visibilities.map(
      v => STATS_VISIBILITY_OPTIONS.find(o => o.value === v)?.label || v
    );
    parts.push(`Visibilità: ${visLbls.join(", ")}`);
  }
  if (filters.statuses.length > 0) {
    parts.push(`Stati: ${filters.statuses.map(s => STATS_STATUS_LABELS[s] || s).join(", ")}`);
  }

  const activeFilterCount =
    filters.spaces.length +
    filters.categories.length +
    filters.natures.length +
    filters.visibilities.length +
    filters.statuses.length;

  return {
    periodLabel,
    criteriaText: parts.join(" · "),
    activeFilterCount,
  };
}
