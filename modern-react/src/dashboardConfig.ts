import type {
  AlertPriority,
  DashboardAlert,
  DashboardBlockSize,
  DashboardPreferences,
  DashboardSectionId,
} from "./types";

export const DASHBOARD_STORAGE_KEY = "assistente_pa_dashboard_prefs_v1";

export const DASHBOARD_SECTION_IDS: readonly DashboardSectionId[] = [
  "calendario",
  "trasparenza",
  "affidamenti5k",
  "spazi",
  "palestre",
  "manifestazioni",
];

export type DashboardSectionMeta = {
  id: DashboardSectionId;
  area: DashboardSectionId;
  title: string;
  subtitle: string;
  icon: string;
  accent: "indigo" | "teal" | "blue" | "emerald" | "amber" | "violet";
  locked?: boolean;
  notificationsLive?: boolean;
  openLabel: string;
};

export const DASHBOARD_SECTIONS: readonly DashboardSectionMeta[] = [
  {
    id: "calendario",
    area: "calendario",
    title: "Calendario ed Eventi",
    subtitle: "Programmazione eventi comunali, sale e coordinamento ANC",
    icon: "calendar",
    accent: "indigo",
    notificationsLive: true,
    openLabel: "Apri Calendario",
  },
  {
    id: "trasparenza",
    area: "trasparenza",
    title: "Trasparenza",
    subtitle: "Obblighi D.Lgs. 33/2013, pubblicazioni e verifiche atti",
    icon: "scale",
    accent: "teal",
    notificationsLive: false,
    openLabel: "Apri Trasparenza",
  },
  {
    id: "affidamenti5k",
    area: "affidamenti5k",
    title: "Affidamenti < 5k",
    subtitle: "Affidamenti diretti sotto soglia, CIG e verifiche",
    icon: "briefcase",
    accent: "blue",
    locked: true,
    openLabel: "Apri area",
  },
  {
    id: "spazi",
    area: "spazi",
    title: "Gestione spazi",
    subtitle: "Sale civiche, concessioni e disponibilità locali",
    icon: "building",
    accent: "emerald",
    locked: true,
    openLabel: "Apri area",
  },
  {
    id: "palestre",
    area: "palestre",
    title: "Gestione palestre",
    subtitle: "Impianti sportivi comunali, turni e associazioni",
    icon: "activity",
    accent: "amber",
    locked: true,
    openLabel: "Apri area",
  },
  {
    id: "manifestazioni",
    area: "manifestazioni",
    title: "Manifestazioni",
    subtitle: "Patrocini, autorizzazioni ed eventi sul territorio",
    icon: "calendar",
    accent: "violet",
    notificationsLive: false,
    openLabel: "Apri Manifestazioni",
  },
];

export const DASHBOARD_SECTION_MAP: Record<DashboardSectionId, DashboardSectionMeta> =
  DASHBOARD_SECTIONS.reduce((acc, sec) => {
    acc[sec.id] = sec;
    return acc;
  }, {} as Record<DashboardSectionId, DashboardSectionMeta>);

export const PRIORITY_META: Record<AlertPriority, { label: string; order: number }> = {
  critical: { label: "Critico", order: 0 },
  high: { label: "Alta", order: 1 },
  medium: { label: "Media", order: 2 },
  low: { label: "Bassa", order: 3 },
  info: { label: "Info", order: 4 },
};

export const SIZE_OPTIONS: ReadonlyArray<{ id: DashboardBlockSize; label: string }> = [
  { id: "compact", label: "Compatto" },
  { id: "normal", label: "Standard" },
  { id: "wide", label: "Ampio" },
];

export const PLACEHOLDER_DASHBOARD_ALERTS: readonly DashboardAlert[] = [];

const VALID_SECTION_SET = new Set<string>(DASHBOARD_SECTION_IDS);
const VALID_SIZE_SET = new Set<string>(["compact", "normal", "wide"]);

export function createDefaultDashboardPrefs(): DashboardPreferences {
  return {
    order: [...DASHBOARD_SECTION_IDS],
    hidden: [],
    sizes: {
      calendario: "normal",
      trasparenza: "normal",
      affidamenti5k: "normal",
      spazi: "normal",
      palestre: "normal",
      manifestazioni: "normal",
    },
  };
}

export function normalizeDashboardPrefs(raw: unknown): DashboardPreferences {
  const defaults = createDefaultDashboardPrefs();
  if (!raw || typeof raw !== "object") return defaults;
  const src = raw as Record<string, unknown>;

  const order: DashboardSectionId[] = [];
  const seenOrder = new Set<string>();
  if (Array.isArray(src.order)) {
    for (const item of src.order) {
      const id = String(item || "").trim();
      if (VALID_SECTION_SET.has(id) && !seenOrder.has(id)) {
        seenOrder.add(id);
        order.push(id as DashboardSectionId);
      }
    }
  }
  for (const id of DASHBOARD_SECTION_IDS) {
    if (!seenOrder.has(id)) {
      seenOrder.add(id);
      order.push(id);
    }
  }

  const hidden: DashboardSectionId[] = [];
  const seenHidden = new Set<string>();
  if (Array.isArray(src.hidden)) {
    for (const item of src.hidden) {
      const id = String(item || "").trim();
      if (VALID_SECTION_SET.has(id) && !seenHidden.has(id)) {
        seenHidden.add(id);
        hidden.push(id as DashboardSectionId);
      }
    }
  }

  const sizes = { ...defaults.sizes };
  const rawSizes = src.sizes;
  if (rawSizes && typeof rawSizes === "object" && !Array.isArray(rawSizes)) {
    const sizeObj = rawSizes as Record<string, unknown>;
    for (const id of DASHBOARD_SECTION_IDS) {
      const candidate = String(sizeObj[id] || "normal").trim().toLowerCase();
      sizes[id] = VALID_SIZE_SET.has(candidate)
        ? (candidate as DashboardBlockSize)
        : "normal";
    }
  }

  return { order, hidden, sizes };
}

export function readLocalDashboardPrefs(): DashboardPreferences {
  try {
    if (typeof window === "undefined" || !window.localStorage) {
      return createDefaultDashboardPrefs();
    }
    const raw = window.localStorage.getItem(DASHBOARD_STORAGE_KEY);
    if (!raw) return createDefaultDashboardPrefs();
    return normalizeDashboardPrefs(JSON.parse(raw));
  } catch {
    return createDefaultDashboardPrefs();
  }
}

export function writeLocalDashboardPrefs(prefs: DashboardPreferences): void {
  try {
    if (typeof window === "undefined" || !window.localStorage) return;
    window.localStorage.setItem(DASHBOARD_STORAGE_KEY, JSON.stringify(prefs));
  } catch {
    // Ignora errori quota o storage non disponibile
  }
}

export function moveDashboardSection(
  order: readonly DashboardSectionId[],
  id: DashboardSectionId,
  direction: "up" | "down"
): DashboardSectionId[] {
  const next = [...order];
  const idx = next.indexOf(id);
  if (idx === -1) return next;
  const targetIdx = direction === "up" ? idx - 1 : idx + 1;
  if (targetIdx < 0 || targetIdx >= next.length) return next;
  const [item] = next.splice(idx, 1);
  next.splice(targetIdx, 0, item);
  return next;
}

export function reorderDashboardSections(
  order: readonly DashboardSectionId[],
  draggedId: DashboardSectionId,
  targetId: DashboardSectionId
): DashboardSectionId[] {
  if (draggedId === targetId) return [...order];
  const next = [...order];
  const fromIdx = next.indexOf(draggedId);
  const toIdx = next.indexOf(targetId);
  if (fromIdx === -1 || toIdx === -1) return next;
  const [item] = next.splice(fromIdx, 1);
  next.splice(toIdx, 0, item);
  return next;
}

export function toggleDashboardSectionVisibility(
  prefs: DashboardPreferences,
  id: DashboardSectionId
): DashboardPreferences {
  const isHidden = prefs.hidden.includes(id);
  const hidden = isHidden
    ? prefs.hidden.filter((item) => item !== id)
    : [...prefs.hidden, id];
  return {
    ...prefs,
    hidden,
  };
}

export function setDashboardSectionSize(
  prefs: DashboardPreferences,
  id: DashboardSectionId,
  size: DashboardBlockSize
): DashboardPreferences {
  return {
    ...prefs,
    sizes: {
      ...prefs.sizes,
      [id]: size,
    },
  };
}
