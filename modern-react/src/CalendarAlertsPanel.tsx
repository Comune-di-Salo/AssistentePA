import "./dashboard.css";
import * as React from "react";
import { formatDateItShort, type UpcomingCalendarAlerts } from "./calendarAlerts";
import { PRIORITY_META } from "./dashboardConfig";
import { getEventRooms, type CalendarEvent, type DashboardAlert } from "./types";

const ALERT_GLYPHS: Record<string, string> = {
  calendar: "M4 6h16v14H4z M8 3v4 M16 3v4 M4 10h16 M9 15h6",
  warn: "M12 3l10 18H2L12 3z M12 9v5 M12 18h.01",
  clock: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z M12 7v5l3 2",
  info: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z M12 11v5 M12 8h.01",
  right: "M9 18l6-6-6-6",
  close: "M18 6L6 18 M6 6l12 12",
};

function AlertIcon({ name, size = 16 }: { name: string; size?: number }) {
  return (
    <svg
      aria-hidden="true"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={ALERT_GLYPHS[name] || ALERT_GLYPHS.info} />
    </svg>
  );
}

export type CalendarDashboardAlertCardsProps = {
  alerts: readonly DashboardAlert[];
  loading: boolean;
  configured: boolean;
  exists: boolean;
  onAlertAction: (alert: DashboardAlert) => void;
  onDismiss?: (id: string) => void;
  onOpenCalendar?: () => void;
  emptyMessage?: string;
  unconfiguredMessage?: string;
};

/**
 * Schede avvisi evento con badge di priorita condivise tra Dashboard Home e Manifestazioni.
 */
export function CalendarDashboardAlertCards({
  alerts,
  loading,
  configured,
  exists,
  onAlertAction,
  onDismiss,
  onOpenCalendar,
  emptyMessage = "Nessun avviso attivo per gli eventi futuri del calendario.",
  unconfiguredMessage = "Calendario SharePoint non ancora configurato: apri il Calendario per collegare la cartella condivisa e attivare le notifiche.",
}: CalendarDashboardAlertCardsProps) {
  if (loading) {
    return (
      <div className="dashSectionEmpty">
        <span>Caricamento avvisi dal calendario…</span>
      </div>
    );
  }
  if (!configured || !exists) {
    return (
      <div className="dashSectionEmpty">
        <span>{unconfiguredMessage}</span>
        {onOpenCalendar && (
          <button type="button" className="btn light small" onClick={onOpenCalendar}>
            Apri Calendario
          </button>
        )}
      </div>
    );
  }
  if (alerts.length === 0) {
    return (
      <div className="dashSectionEmpty">
        <span>{emptyMessage}</span>
      </div>
    );
  }

  return (
    <div className="dashAlertList">
      {alerts.map((alert) => (
        <article
          key={alert.id}
          className={`dashAlertCard priority-${alert.priority}`}
          data-alert-id={alert.id}
        >
          <div className="dashAlertIcon">
            <AlertIcon name={alert.icon} size={16} />
          </div>
          <div className="dashAlertBody">
            <div className="dashAlertTop">
              <strong>{alert.title}</strong>
              <span className={`dashPriorityBadge ${alert.priority}`}>
                {PRIORITY_META[alert.priority].label}
              </span>
            </div>
            <p className="dashAlertDesc">{alert.description}</p>
            {(alert.actionLabel || (alert.dismissible && onDismiss)) && (
              <div className="dashAlertFoot">
                {alert.actionLabel ? (
                  <button
                    type="button"
                    className="dashAlertAction"
                    onClick={() => onAlertAction(alert)}
                  >
                    {alert.actionLabel} <AlertIcon name="right" size={12} />
                  </button>
                ) : (
                  <span />
                )}
                {alert.dismissible && onDismiss && (
                  <button
                    type="button"
                    className="dashAlertDismiss"
                    aria-label={`Chiudi avviso ${alert.title}`}
                    title="Nascondi avviso"
                    onClick={() => onDismiss(alert.id)}
                  >
                    <AlertIcon name="close" size={13} />
                  </button>
                )}
              </div>
            )}
          </div>
        </article>
      ))}
    </div>
  );
}

export type CalendarInteractiveAlertsProps = {
  alerts: UpcomingCalendarAlerts;
  events: readonly CalendarEvent[];
  writable?: boolean;
  busy?: boolean;
  onOpenEvent?: (ev: CalendarEvent) => void;
  onMarkAncNotified?: (id: string, title: string, notified: boolean) => void;
  onCleanupDuplicates?: () => void;
  onDeleteEventById?: (id: string, title: string) => void;
  ariaLabel?: string;
};

/**
 * Barra interattiva con pillole espandibili (bozze, ANC, dati mancanti) e barra conflitti sale.
 */
export function CalendarInteractiveAlerts({
  alerts,
  events,
  writable = false,
  busy = false,
  onOpenEvent,
  onMarkAncNotified,
  onCleanupDuplicates,
  onDeleteEventById,
  ariaLabel = "Avvertimenti e promemoria calendario",
}: CalendarInteractiveAlertsProps) {
  const [alertPanel, setAlertPanel] = React.useState<"" | "drafts" | "anc" | "incomplete">("");
  const [conflictsOpen, setConflictsOpen] = React.useState(false);

  const { draftEvents, pendingAncEvents, incompleteEvents, conflicts: upcomingConflicts, duplicateCount: upcomingDuplicateCount } = alerts;

  const eventsById = React.useMemo(
    () => new Map<string, CalendarEvent>(events.map((ev) => [ev.id, ev])),
    [events],
  );

  const hasPills = draftEvents.length > 0 || pendingAncEvents.length > 0 || incompleteEvents.length > 0;
  const hasConflicts = upcomingConflicts.length > 0 || upcomingDuplicateCount > 0;

  if (!hasPills && !hasConflicts) return null;

  return (
    <>
      {hasPills && (
        <section className="calAlertsWrap" aria-label={ariaLabel}>
          <div className="calAlertsRow">
            {draftEvents.length > 0 && (
              <button
                type="button"
                className={`calAlertPill draft ${alertPanel === "drafts" ? "open" : ""}`}
                onClick={() => setAlertPanel((p) => (p === "drafts" ? "" : "drafts"))}
              >
                <span>⏳ <strong>{draftEvents.length}</strong> {draftEvents.length === 1 ? "evento da confermare" : "eventi da confermare"}</span>
                <small>{alertPanel === "drafts" ? "▲" : "▼"}</small>
              </button>
            )}
            {pendingAncEvents.length > 0 && (
              <button
                type="button"
                className={`calAlertPill anc ${alertPanel === "anc" ? "open" : ""}`}
                onClick={() => setAlertPanel((p) => (p === "anc" ? "" : "anc"))}
              >
                <span>📣 <strong>{pendingAncEvents.length}</strong> {pendingAncEvents.length === 1 ? "evento ANC da notificare" : "eventi ANC da notificare"}</span>
                <small>{alertPanel === "anc" ? "▲" : "▼"}</small>
              </button>
            )}
            {incompleteEvents.length > 0 && (
              <button
                type="button"
                className={`calAlertPill incomplete ${alertPanel === "incomplete" ? "open" : ""}`}
                onClick={() => setAlertPanel((p) => (p === "incomplete" ? "" : "incomplete"))}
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
                {draftEvents.map((ev) => (
                  <li key={ev.id}>
                    <div className="calAlertItemMain">
                      <span className="calAlertDate">{formatDateItShort(ev.startDate)}</span>
                      <strong>{ev.title}</strong>
                      {getEventRooms(ev).length > 0 && <span className="calAlertSub">· {getEventRooms(ev).join(", ")}</span>}
                      {ev.internalNotes && <span className="calAlertNote">({ev.internalNotes})</span>}
                    </div>
                    {onOpenEvent && (
                      <button type="button" className="btn light small" onClick={() => onOpenEvent(ev)}>
                        Apri / Conferma
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {alertPanel === "anc" && pendingAncEvents.length > 0 && (
            <div className="calAlertDrawer">
              <div className="calAlertDrawerTitle">Richieste ANC ancora da notificare ({pendingAncEvents.length})</div>
              <ul className="calAlertList">
                {pendingAncEvents.map((ev) => (
                  <li key={ev.id}>
                    <div className="calAlertItemMain">
                      <span className="calAlertDate">{formatDateItShort(ev.startDate)}</span>
                      <strong>{ev.title}</strong>
                      {getEventRooms(ev).length > 0 && <span className="calAlertSub">· {getEventRooms(ev).join(", ")}</span>}
                      {ev.ancNotes && <span className="calAlertAncNote">ANC: {ev.ancNotes}</span>}
                    </div>
                    <div className="calConflictRowBtns">
                      {writable && onMarkAncNotified && (
                        <button
                          type="button"
                          className="btn primary small"
                          disabled={busy}
                          onClick={() => onMarkAncNotified(ev.id, ev.title, true)}
                        >
                          ✓ Notificato ad ANC
                        </button>
                      )}
                      {onOpenEvent && (
                        <button type="button" className="btn light small" onClick={() => onOpenEvent(ev)}>
                          Apri
                        </button>
                      )}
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
                {incompleteEvents.map(({ event: ev, missing }) => (
                  <li key={ev.id}>
                    <div className="calAlertItemMain">
                      <span className="calAlertDate">{formatDateItShort(ev.startDate)}</span>
                      <strong>{ev.title}</strong>
                      <span className="calAlertMissing">Manca: {missing.join(", ")}</span>
                    </div>
                    {onOpenEvent && (
                      <button type="button" className="btn light small" onClick={() => onOpenEvent(ev)}>
                        Completa
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </section>
      )}

      {hasConflicts && (
        <section className="calConflictBar" role="status">
          <div className="calConflictHead">
            <strong>
              ⚠ {upcomingConflicts.length} {upcomingConflicts.length === 1 ? "sovrapposizione sala rilevata" : "sovrapposizioni sale rilevate"}
              {upcomingDuplicateCount > 0 ? ` · ${upcomingDuplicateCount} ${upcomingDuplicateCount === 1 ? "doppione" : "doppioni"}` : ""}
            </strong>
            <div className="calConflictHeadActions">
              {writable && upcomingDuplicateCount > 0 && onCleanupDuplicates && (
                <button
                  type="button"
                  className="btn primary small"
                  disabled={busy}
                  onClick={onCleanupDuplicates}
                >
                  ✨ Pulisci doppioni ({upcomingDuplicateCount})
                </button>
              )}
              {upcomingConflicts.length > 0 && (
                <button type="button" className="btn plain small" onClick={() => setConflictsOpen((v) => !v)}>
                  {conflictsOpen ? "Nascondi dettagli" : "Mostra dettagli"}
                </button>
              )}
            </div>
          </div>
          {conflictsOpen && upcomingConflicts.length > 0 && (
            <ul className="calConflictList">
              {upcomingConflicts.map((c, idx) => (
                <li key={`${c.date}-${idx}`} className={c.severity}>
                  <span>{c.message}</span>
                  <div className="calConflictRowBtns">
                    {onOpenEvent && (
                      <button
                        type="button"
                        className="btn plain small"
                        onClick={() => {
                          const target = eventsById.get(c.eventIds[0]);
                          if (target) onOpenEvent(target);
                        }}
                      >
                        Apri 1°
                      </button>
                    )}
                    {onOpenEvent && c.eventIds[1] && (
                      <button
                        type="button"
                        className="btn plain small"
                        onClick={() => {
                          const target = eventsById.get(c.eventIds[1]);
                          if (target) onOpenEvent(target);
                        }}
                      >
                        Apri 2°
                      </button>
                    )}
                    {writable && c.isDuplicate && c.eventIds[1] && onDeleteEventById && (
                      <button
                        type="button"
                        className="btn danger small"
                        disabled={busy}
                        onClick={() => onDeleteEventById(c.eventIds[1], c.titles[1] || c.titles[0])}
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
    </>
  );
}
