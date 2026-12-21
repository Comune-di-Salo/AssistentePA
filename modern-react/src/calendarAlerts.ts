import {
  getEventRooms,
  type CalendarConflict,
  type CalendarEvent,
  type CalendarStateResponse,
  type DashboardAlert,
} from "./types";

export function getTodayIso(now: Date = new Date()): string {
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

export function isUpcomingCalendarEvent(
  ev: Pick<CalendarEvent, "startDate" | "endDate">,
  todayIso: string = getTodayIso()
): boolean {
  const endIso = String(ev.endDate || ev.startDate || "").trim();
  return Boolean(endIso) && endIso >= todayIso;
}

export function isUpcomingCalendarConflict(
  conflict: CalendarConflict,
  eventsById?: ReadonlyMap<string, CalendarEvent>,
  todayIso: string = getTodayIso()
): boolean {
  const conflictDate = String(conflict.date || "").trim();
  if (conflictDate) {
    return conflictDate >= todayIso;
  }
  if (!eventsById || !Array.isArray(conflict.eventIds)) return false;
  return conflict.eventIds.some((id) => {
    const ev = eventsById.get(id);
    return ev ? isUpcomingCalendarEvent(ev, todayIso) : false;
  });
}

export function computeEventMissingFields(
  ev: Pick<
    CalendarEvent,
    | "title"
    | "startDate"
    | "endDate"
    | "startTime"
    | "endTime"
    | "extended"
    | "schedule"
    | "space"
    | "category"
    | "nature"
    | "visibility"
    | "organizer"
    | "status"
    | "internalNotes"
  >
): string[] {
  if (ev.status === "annullato") return [];
  const missing: string[] = [];
  if (!ev.title?.trim()) missing.push("Titolo evento");
  if (!ev.startDate?.trim()) missing.push("Data inizio");
  if (!ev.endDate?.trim()) missing.push("Data fine");
  if (getEventRooms(ev).length === 0) missing.push("Spazio / Sala");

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

export type UpcomingCalendarAlerts = {
  upcomingEvents: CalendarEvent[];
  draftEvents: CalendarEvent[];
  pendingAncEvents: CalendarEvent[];
  incompleteEvents: Array<{ event: CalendarEvent; missing: string[] }>;
  conflicts: CalendarConflict[];
  duplicateCount: number;
};

export function computeUpcomingCalendarAlerts(
  state: CalendarStateResponse | null | undefined,
  todayIso: string = getTodayIso()
): UpcomingCalendarAlerts {
  const allEvents = state?.events || [];
  const upcomingEvents = allEvents.filter((ev) => isUpcomingCalendarEvent(ev, todayIso));
  const eventsById = new Map<string, CalendarEvent>(allEvents.map((ev) => [ev.id, ev]));

  const draftEvents = upcomingEvents.filter((ev) => ev.status === "da_confermare");
  const pendingAncEvents = upcomingEvents.filter(
    (ev) => ev.status !== "annullato" && Boolean(ev.ancRequested) && !ev.ancNotified
  );
  const incompleteEvents = upcomingEvents
    .filter((ev) => ev.status !== "annullato")
    .map((ev) => ({
      event: ev,
      missing: Array.isArray(ev.missingFields) ? ev.missingFields : computeEventMissingFields(ev),
    }))
    .filter((item) => item.missing.length > 0);

  const rawConflicts = state?.conflicts || [];
  const conflicts = rawConflicts.filter((c) =>
    isUpcomingCalendarConflict(c, eventsById, todayIso)
  );
  const duplicateCount =
    rawConflicts.length > 0
      ? conflicts.filter((c) => Boolean(c.isDuplicate)).length
      : state?.duplicateCount || 0;

  return {
    upcomingEvents,
    draftEvents,
    pendingAncEvents,
    incompleteEvents,
    conflicts,
    duplicateCount,
  };
}

export function formatDateItShort(iso: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso || "").trim());
  if (!m) return iso || "—";
  return `${m[3]}/${m[2]}/${m[1]}`;
}

function summarizeLines(items: string[], maxItems = 3): string {
  if (items.length === 0) return "";
  const shown = items.slice(0, maxItems).join(" · ");
  const extra = items.length - maxItems;
  return extra > 0 ? `${shown} (+ altri ${extra})` : shown;
}

export function buildCalendarDashboardAlerts(
  state: CalendarStateResponse | null | undefined,
  todayIso: string = getTodayIso()
): DashboardAlert[] {
  if (!state || !state.configured || !state.exists) return [];
  const { draftEvents, pendingAncEvents, incompleteEvents, conflicts } =
    computeUpcomingCalendarAlerts(state, todayIso);

  const alerts: DashboardAlert[] = [];

  if (conflicts.length > 0) {
    const preview = summarizeLines(
      conflicts.map((c) => `${formatDateItShort(c.date)} — ${c.space || c.titles.join(" / ")}`)
    );
    alerts.push({
      id: "cal-live-conflicts",
      area: "calendario",
      icon: "warn",
      title:
        conflicts.length === 1
          ? "1 sovrapposizione sala rilevata"
          : `${conflicts.length} sovrapposizioni sale rilevate`,
      priority: "critical",
      description: `Eventi futuri con sovrapposizioni o possibili doppioni: ${preview}.`,
      actionLabel: "Apri Calendario",
      actionTarget: "calendar",
      dismissible: true,
    });
  }

  if (draftEvents.length > 0) {
    const preview = summarizeLines(
      draftEvents.map((ev) => `${formatDateItShort(ev.startDate)} — ${ev.title}`)
    );
    alerts.push({
      id: "cal-live-drafts",
      area: "calendario",
      icon: "clock",
      title:
        draftEvents.length === 1
          ? "1 evento da confermare"
          : `${draftEvents.length} eventi da confermare`,
      priority: "high",
      description: `Eventi futuri ancora in stato «Da confermare»: ${preview}.`,
      actionLabel: "Apri Calendario",
      actionTarget: "calendar",
      dismissible: true,
    });
  }

  if (pendingAncEvents.length > 0) {
    const preview = summarizeLines(
      pendingAncEvents.map((ev) => `${formatDateItShort(ev.startDate)} — ${ev.title}`)
    );
    alerts.push({
      id: "cal-live-anc",
      area: "calendario",
      icon: "calendar",
      title:
        pendingAncEvents.length === 1
          ? "1 evento ANC da notificare"
          : `${pendingAncEvents.length} eventi ANC da notificare`,
      priority: "high",
      description: `Richieste ANC su eventi futuri ancora da segnalare: ${preview}.`,
      actionLabel: "Apri Calendario",
      actionTarget: "calendar",
      dismissible: true,
    });
  }

  if (incompleteEvents.length > 0) {
    const preview = summarizeLines(
      incompleteEvents.map(
        ({ event: ev, missing }) =>
          `${formatDateItShort(ev.startDate)} — ${ev.title} (${missing.slice(0, 2).join(", ")})`
      )
    );
    alerts.push({
      id: "cal-live-incomplete",
      area: "calendario",
      icon: "warn",
      title:
        incompleteEvents.length === 1
          ? "1 evento con dati mancanti"
          : `${incompleteEvents.length} eventi con dati mancanti`,
      priority: "medium",
      description: `Eventi futuri con campi obbligatori da completare: ${preview}.`,
      actionLabel: "Apri Calendario",
      actionTarget: "calendar",
      dismissible: true,
    });
  }

  return alerts;
}
