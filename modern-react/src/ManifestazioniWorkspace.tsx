import * as React from "react";
import {
  buildCalendarDashboardAlerts,
  computeUpcomingCalendarAlerts,
  getTodayIso,
} from "./calendarAlerts";
import {
  CalendarDashboardAlertCards,
  CalendarInteractiveAlerts,
} from "./CalendarAlertsPanel";
import { CalendarTool } from "./CalendarTool";
import { CalendarStatsTool } from "./CalendarStatsTool";
import { PRIORITY_META } from "./dashboardConfig";
import type { RoleActivityState } from "./RoleKeepAliveHost";
import type { CalendarStateResponse, OperatorProfile } from "./types";

const MANIF_GLYPHS: Record<string, string> = {
  calendar: "M4 6h16v14H4z M8 3v4 M16 3v4 M4 10h16 M9 15h6",
  chart: "M4 20h16 M7 16v-5 M12 16V7 M17 16v-8",
  spark: "M12 3l1.9 4.6L18.5 9.5l-4.6 1.9L12 16l-1.9-4.6L5.5 9.5l4.6-1.9z M19 15l.9 2.1L22 18l-2.1.9L19 21l-.9-2.1L16 18l2.1-.9z",
  lock: "M6 11h12v10H6z M8 11V7a4 4 0 0 1 8 0v4",
  refresh: "M20 11a8 8 0 1 0-2 6 M20 4v7h-7",
  right: "M9 18l6-6-6-6",
};

function ManifIcon({ name, size = 18 }: { name: string; size?: number }) {
  return (
    <svg
      aria-hidden="true"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={MANIF_GLYPHS[name] || MANIF_GLYPHS.calendar} />
    </svg>
  );
}

/**
 * Workspace della Funzione Manifestazioni con alert eventi condivisi,
 * griglia strumenti (Calendario e Statistiche attivi + 1 modulo in sviluppo) e keep-alive interno.
 */
export function ManifestazioniWorkspace({
  isActive = true,
  isBeta = false,
  operatorProfile = null,
  onOperatorProfileSaved,
  onBackHome,
  onActivityChange,
}: {
  isActive?: boolean;
  isBeta?: boolean;
  operatorProfile?: OperatorProfile | null;
  onOperatorProfileSaved?: (profile: OperatorProfile) => void;
  onBackHome: () => void;
  onActivityChange?: (activity: RoleActivityState) => void;
}) {
  const [activeSubTool, setActiveSubTool] = React.useState<"main" | "calendar" | "stats">("main");
  const [mountedCalendar, setMountedCalendar] = React.useState(false);
  const [mountedStats, setMountedStats] = React.useState(false);
  const [calState, setCalState] = React.useState<CalendarStateResponse | null>(null);
  const [calLoading, setCalLoading] = React.useState(true);
  const [dismissedIds, setDismissedIds] = React.useState<string[]>([]);
  const [focusEventRequest, setFocusEventRequest] = React.useState<{
    eventId: string;
    seq: number;
  } | null>(null);
  const [calendarBusy, setCalendarBusy] = React.useState<RoleActivityState>({
    active: false,
    label: "",
  });
  const [statsBusy, setStatsBusy] = React.useState<RoleActivityState>({
    active: false,
    label: "",
  });

  const loadCalendarState = React.useCallback(async () => {
    try {
      if (typeof fetch !== "function") return;
      const res = await fetch("/api/calendar/state");
      if (!res.ok) return;
      const data = (await res.json()) as CalendarStateResponse;
      if (data && typeof data === "object") {
        setCalState(data);
      }
    } catch {
      // Offline o endpoint non disponibile in test
    } finally {
      setCalLoading(false);
    }
  }, []);

  React.useEffect(() => {
    void loadCalendarState();
  }, [loadCalendarState]);

  React.useEffect(() => {
    if (!isActive || activeSubTool !== "main") return;
    const onFocus = () => {
      void loadCalendarState();
    };
    window.addEventListener("focus", onFocus);
    return () => window.removeEventListener("focus", onFocus);
  }, [activeSubTool, isActive, loadCalendarState]);

  React.useEffect(() => {
    if (calendarBusy.active) {
      onActivityChange?.(calendarBusy);
    } else if (statsBusy.active) {
      onActivityChange?.(statsBusy);
    } else {
      onActivityChange?.({ active: false, label: "" });
    }
  }, [calendarBusy, statsBusy, onActivityChange]);

  const handleCalendarBusyChange = React.useCallback((working: boolean, label: string) => {
    setCalendarBusy((prev) => {
      const nextLabel = working ? label || "Elaborazione Calendario in corso…" : "";
      if (prev.active === working && prev.label === nextLabel) return prev;
      return { active: working, label: nextLabel };
    });
  }, []);

  const handleStatsBusyChange = React.useCallback((working: boolean, label: string) => {
    setStatsBusy((prev) => {
      const nextLabel = working ? label || "Elaborazione Statistiche in corso…" : "";
      if (prev.active === working && prev.label === nextLabel) return prev;
      return { active: working, label: nextLabel };
    });
  }, []);

  const openInternalCalendar = React.useCallback((eventId?: string) => {
    setMountedCalendar(true);
    setActiveSubTool("calendar");
    if (eventId) {
      setFocusEventRequest((prev) => ({
        eventId,
        seq: (prev?.seq || 0) + 1,
      }));
    }
  }, []);

  const openInternalStats = React.useCallback(() => {
    setMountedStats(true);
    setActiveSubTool("stats");
  }, []);

  const handleStatsDataRefreshed = React.useCallback(
    (snapshot: Partial<CalendarStateResponse>) => {
      setCalState((prev) => (prev ? { ...prev, ...snapshot } : (snapshot as CalendarStateResponse)));
    },
    [],
  );

  const todayIso = getTodayIso();
  const priorityAlerts = React.useMemo(() => {
    const dismissed = new Set(dismissedIds);
    return buildCalendarDashboardAlerts(calState, todayIso)
      .filter((alert) => !dismissed.has(alert.id))
      .sort((a, b) => PRIORITY_META[a.priority].order - PRIORITY_META[b.priority].order);
  }, [calState, dismissedIds, todayIso]);

  const upcomingAlerts = React.useMemo(
    () => computeUpcomingCalendarAlerts(calState, todayIso),
    [calState, todayIso],
  );

  const urgentAlertsCount = React.useMemo(
    () => priorityAlerts.filter((a) => a.priority === "critical" || a.priority === "high").length,
    [priorityAlerts],
  );

  const isCalConfigured = Boolean(calState?.configured && calState?.exists);

  return (
    <div className="roleKeepAliveGroup">
      <div
        className="roleWorkspace manifWorkspace"
        hidden={activeSubTool !== "main"}
        aria-hidden={activeSubTool !== "main"}
        style={activeSubTool === "main" ? undefined : { display: "none" }}
      >
        <div className="roleHeader">
          <div>
            <div className="eyebrow">FUNZIONE UFFICIO / EVENTI E CULTURA</div>
            <h1>Manifestazioni</h1>
            <p>
              Monitoraggio avvisi sugli eventi, accesso al calendario condiviso e strumenti operativi
              per manifestazioni sul territorio.
            </p>
          </div>
          <div className="roleHeaderActions">
            <button type="button" className="btn light small" onClick={onBackHome}>
              ← Home
            </button>
          </div>
        </div>

        <section
          className="manifAlertsSection"
          aria-label="Sistema di alert sugli eventi"
        >
          <div className="manifAlertsHead">
            <div className="manifAlertsTitle">
              <span className="eyebrow">MONITORAGGIO EVENTI</span>
              <h2>Avvisi e notifiche eventi</h2>
            </div>
            <div className="manifAlertsActions">
              {isCalConfigured && (
                <div className="dashSummaryPills" aria-label="Riepilogo avvisi Manifestazioni">
                  <span className="dashSummaryPill">
                    <strong>{priorityAlerts.length}</strong> avvisi
                  </span>
                  {urgentAlertsCount > 0 && (
                    <span className="dashSummaryPill urgent">
                      <strong>{urgentAlertsCount}</strong> prioritari
                    </span>
                  )}
                </div>
              )}
              {dismissedIds.length > 0 && (
                <button
                  type="button"
                  className="btn light small"
                  onClick={() => setDismissedIds([])}
                >
                  <ManifIcon name="refresh" size={14} /> Ripristina avvisi ({dismissedIds.length})
                </button>
              )}
              <button
                type="button"
                className="btn light small"
                onClick={() => {
                  setCalLoading(true);
                  void loadCalendarState();
                }}
              >
                <ManifIcon name="refresh" size={14} /> Aggiorna
              </button>
            </div>
          </div>

          <div className="manifAlertsStack">
            <CalendarDashboardAlertCards
              alerts={priorityAlerts}
              loading={calLoading && !calState}
              configured={Boolean(calState?.configured)}
              exists={Boolean(calState?.exists)}
              onAlertAction={() => openInternalCalendar()}
              onDismiss={(id) => setDismissedIds((prev) => [...prev, id])}
              onOpenCalendar={() => openInternalCalendar()}
            />

            {isCalConfigured && (
              <CalendarInteractiveAlerts
                alerts={upcomingAlerts}
                events={calState?.events || []}
                onOpenEvent={(ev) => openInternalCalendar(ev.id)}
                ariaLabel="Dettaglio avvisi ed eventi in scadenza"
              />
            )}
          </div>
        </section>

        <section
          className="manifToolsSection"
          aria-label="Strumenti della funzione Manifestazioni"
        >
          <div className="manifToolsHead">
            <span className="eyebrow">STRUMENTI DI MANIFESTAZIONI</span>
            <h2>Accesso rapido ai moduli</h2>
          </div>

          <div className="manifToolsGrid">
            <button
              type="button"
              className="manifToolCard active"
              onClick={() => openInternalCalendar()}
            >
              <div className="manifToolTop">
                <span className="manifToolIcon active">
                  <ManifIcon name="calendar" size={22} />
                </span>
                <span className="manifToolBadge active">Attivo</span>
              </div>
              <strong>Calendario</strong>
              <p>
                Consulta, pianifica, importa ed esporta il calendario condiviso degli eventi,
                sale e notifiche ANC all&apos;interno di Manifestazioni.
              </p>
              <span className="manifToolCta">
                Apri Calendario <ManifIcon name="right" size={14} />
              </span>
            </button>

            <button
              type="button"
              className="manifToolCard active"
              onClick={openInternalStats}
            >
              <div className="manifToolTop">
                <span className="manifToolIcon active">
                  <ManifIcon name="chart" size={22} />
                </span>
                <span className="manifToolBadge active">Attivo</span>
              </div>
              <strong>Statistiche</strong>
              <p>
                Analisi interattiva su eventi, presidio ANC, utilizzo delle sale, andamento mensile
                e generazione di report personalizzati in PDF, DOCX ed Excel.
              </p>
              <span className="manifToolCta">
                Apri Statistiche <ManifIcon name="right" size={14} />
              </span>
            </button>

            <button
              type="button"
              className="manifToolCard locked"
              disabled
              aria-disabled="true"
            >
              <div className="manifToolTop">
                <span className="manifToolIcon locked">
                  <ManifIcon name="spark" size={22} />
                </span>
                <span className="manifToolBadge locked">
                  <ManifIcon name="lock" size={11} /> In sviluppo — Sezione bloccata
                </span>
              </div>
              <strong>Organizza e gestisci un evento</strong>
              <p>
                Fascicolo guidato per patrocini, autorizzazioni, occupazione suolo, comunicazioni
                di servizio e scadenziario operativo dell&apos;evento.
              </p>
              <span className="manifToolCta locked">Disponibile nei prossimi aggiornamenti</span>
            </button>
          </div>
        </section>
      </div>

      {mountedCalendar && (
        <div
          className="roleSubToolPane"
          data-role-subtool="calendar"
          hidden={activeSubTool !== "calendar"}
          aria-hidden={activeSubTool !== "calendar"}
          style={activeSubTool === "calendar" ? undefined : { display: "none" }}
        >
          <CalendarTool
            onBack={() => setActiveSubTool("main")}
            backLabel="← Torna a Manifestazioni"
            isBeta={isBeta}
            isActive={isActive && activeSubTool === "calendar"}
            operatorProfile={operatorProfile}
            onOperatorProfileSaved={onOperatorProfileSaved}
            onStateChange={setCalState}
            onBusyChange={handleCalendarBusyChange}
            focusEventRequest={focusEventRequest}
          />
        </div>
      )}

      {mountedStats && (
        <div
          className="roleSubToolPane"
          data-role-subtool="stats"
          hidden={activeSubTool !== "stats"}
          aria-hidden={activeSubTool !== "stats"}
          style={activeSubTool === "stats" ? undefined : { display: "none" }}
        >
          <CalendarStatsTool
            calState={calState}
            loading={calLoading}
            onBack={() => setActiveSubTool("main")}
            backLabel="← Torna a Manifestazioni"
            onOpenCalendar={() => openInternalCalendar()}
            onDataRefreshed={handleStatsDataRefreshed}
            onBusyChange={handleStatsBusyChange}
          />
        </div>
      )}
    </div>
  );
}
