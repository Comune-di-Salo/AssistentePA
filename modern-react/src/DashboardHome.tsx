import "./dashboard.css";
import * as React from "react";
import { buildCalendarDashboardAlerts } from "./calendarAlerts";
import {
  DASHBOARD_SECTION_MAP,
  PRIORITY_META,
  SIZE_OPTIONS,
  createDefaultDashboardPrefs,
  moveDashboardSection,
  normalizeDashboardPrefs,
  readLocalDashboardPrefs,
  reorderDashboardSections,
  setDashboardSectionSize,
  toggleDashboardSectionVisibility,
  writeLocalDashboardPrefs,
} from "./dashboardConfig";
import type {
  CalendarStateResponse,
  DashboardAlert,
  DashboardBlockSize,
  DashboardPreferences,
  DashboardSectionId,
  OfficeRole,
} from "./types";

export type DashboardHomeProps = {
  isBeta: boolean;
  appVersion: string;
  onEnterRole: (role: OfficeRole) => void;
  onOpenCalendar: () => void;
  onOpenHelp: () => void;
};

const DASH_GLYPHS: Record<string, string> = {
  calendar: "M4 6h16v14H4z M8 3v4 M16 3v4 M4 10h16 M9 15h6",
  scale: "M12 3v18 M5 7h14 M3 14l2-7 2 7a2 2 0 0 1-4 0z M17 14l2-7 2 7a2 2 0 0 1-4 0z M8 21h8",
  briefcase: "M3 7h18v12H3z M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2 M3 12h18",
  building: "M4 21V5a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v16 M9 21v-4h6v4 M8 8h2 M14 8h2 M8 12h2 M14 12h2",
  activity: "M4 12h3l2.5-6 4 12 2.5-6H20",
  warn: "M12 3l10 18H2L12 3z M12 9v5 M12 18h.01",
  shield: "M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z M9 12l2 2 4-4",
  file: "M7 3h7l5 5v13H7z M14 3v5h5 M10 13h6 M10 17h4",
  clock: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z M12 7v5l3 2",
  info: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z M12 11v5 M12 8h.01",
  sliders: "M4 6h16 M4 12h16 M4 18h16 M9 4v4 M15 10v4 M10 16v4",
  up: "M18 15l-6-6-6 6",
  down: "M6 9l6 6 6-6",
  right: "M9 18l6-6-6-6",
  close: "M18 6L6 18 M6 6l12 12",
  lock: "M6 11h12v10H6z M8 11V7a4 4 0 0 1 8 0v4",
  check: "M5 12l4 4 10-10",
  refresh: "M20 11a8 8 0 1 0-2 6 M20 4v7h-7",
  eyeOff: "M3 3l18 18 M10.6 10.6a2 2 0 0 0 2.8 2.8 M9.9 5.1A10.4 10.4 0 0 1 12 5c6 0 10 7 10 7a16.8 16.8 0 0 1-3.2 4.1 M6.6 6.6A17 17 0 0 0 2 12s4 7 10 7a10.4 10.4 0 0 0 4.4-.9",
};

function DashIcon({ name, size = 16 }: { name: string; size?: number }) {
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
      <path d={DASH_GLYPHS[name] || DASH_GLYPHS.info} />
    </svg>
  );
}

export function DashboardHome({
  isBeta,
  appVersion,
  onEnterRole,
  onOpenCalendar,
  onOpenHelp,
}: DashboardHomeProps) {
  const [prefs, setPrefs] = React.useState<DashboardPreferences>(() => readLocalDashboardPrefs());
  const [customizing, setCustomizing] = React.useState(false);
  const [dismissedIds, setDismissedIds] = React.useState<string[]>([]);
  const [calendarState, setCalendarState] = React.useState<CalendarStateResponse | null>(null);
  const [calendarLoading, setCalendarLoading] = React.useState(true);
  const [draggedId, setDraggedId] = React.useState<DashboardSectionId | null>(null);
  const [dragOverId, setDragOverId] = React.useState<DashboardSectionId | null>(null);

  const loadCalendarAlerts = React.useCallback(async () => {
    try {
      if (typeof fetch !== "function") return;
      const res = await fetch("/api/calendar/state");
      if (!res.ok) return;
      const data = (await res.json()) as CalendarStateResponse;
      if (data && typeof data === "object") {
        setCalendarState(data);
      }
    } catch {
      // Offline o endpoint non disponibile in test
    } finally {
      setCalendarLoading(false);
    }
  }, []);

  React.useEffect(() => {
    void loadCalendarAlerts();
    const onFocus = () => {
      void loadCalendarAlerts();
    };
    window.addEventListener("focus", onFocus);
    return () => window.removeEventListener("focus", onFocus);
  }, [loadCalendarAlerts]);

  React.useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        if (typeof fetch !== "function") return;
        const res = await fetch("/api/config/dashboard");
        if (!res.ok || cancelled) return;
        const raw = await res.json();
        if (cancelled) return;
        if (raw && typeof raw === "object" && Array.isArray((raw as Record<string, unknown>).order)) {
          const normalized = normalizeDashboardPrefs(raw);
          setPrefs(normalized);
          writeLocalDashboardPrefs(normalized);
        }
      } catch {
        // Offline o endpoint non disponibile in test: mantiene preferenze locali
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const updatePrefs = React.useCallback((next: DashboardPreferences, isReset = false) => {
    const normalized = normalizeDashboardPrefs(next);
    setPrefs(normalized);
    writeLocalDashboardPrefs(normalized);
    try {
      if (typeof fetch === "function") {
        void fetch("/api/config/dashboard", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(isReset ? { reset: true } : normalized),
        }).catch(() => {});
      }
    } catch {
      // Ignora errori rete in modalità locale
    }
  }, []);

  const openSection = React.useCallback(
    (sectionId: DashboardSectionId) => {
      if (sectionId === "calendario") {
        onOpenCalendar();
        return;
      }
      onEnterRole(sectionId);
    },
    [onEnterRole, onOpenCalendar]
  );

  const handleAlertAction = React.useCallback(
    (alert: DashboardAlert) => {
      if (alert.actionTarget === "calendar" || alert.area === "calendario") {
        onOpenCalendar();
        return;
      }
      if (alert.actionTarget?.startsWith("role:")) {
        onEnterRole(alert.actionTarget.slice(5) as OfficeRole);
        return;
      }
      if (alert.area === "trasparenza" || alert.area === "affidamenti5k" || alert.area === "spazi" || alert.area === "palestre" || alert.area === "manifestazioni") {
        onEnterRole(alert.area);
      }
    },
    [onEnterRole, onOpenCalendar]
  );

  const visibleSectionIds = React.useMemo(
    () => prefs.order.filter((id) => !prefs.hidden.includes(id)),
    [prefs.order, prefs.hidden]
  );

  const alertsBySection = React.useMemo(() => {
    const dismissedSet = new Set(dismissedIds);
    const map: Record<DashboardSectionId, DashboardAlert[]> = {
      calendario: [],
      trasparenza: [],
      affidamenti5k: [],
      spazi: [],
      palestre: [],
      manifestazioni: [],
    };
    const calendarAlerts = buildCalendarDashboardAlerts(calendarState);
    for (const alert of calendarAlerts) {
      if (!dismissedSet.has(alert.id)) {
        map.calendario.push(alert);
      }
    }
    map.calendario.sort((a, b) => PRIORITY_META[a.priority].order - PRIORITY_META[b.priority].order);
    return map;
  }, [calendarState, dismissedIds]);

  const summary = React.useMemo(() => {
    let totalAlerts = 0;
    let urgentAlerts = 0;
    for (const id of visibleSectionIds) {
      const items = alertsBySection[id];
      totalAlerts += items.length;
      urgentAlerts += items.filter((a) => a.priority === "critical" || a.priority === "high").length;
    }
    return { totalAlerts, urgentAlerts };
  }, [alertsBySection, visibleSectionIds]);

  const handleSizeChange = (id: DashboardSectionId, size: DashboardBlockSize) => {
    updatePrefs(setDashboardSectionSize(prefs, id, size));
  };

  const handleMove = (id: DashboardSectionId, direction: "up" | "down") => {
    updatePrefs({
      ...prefs,
      order: moveDashboardSection(prefs.order, id, direction),
    });
  };

  const handleToggleVisibility = (id: DashboardSectionId) => {
    updatePrefs(toggleDashboardSectionVisibility(prefs, id));
  };

  const handleReset = () => {
    updatePrefs(createDefaultDashboardPrefs(), true);
    setDismissedIds([]);
  };

  return (
    <div className="home-screen dashScreen">
      {isBeta && (
        <div className="betaNotice homeBetaCompact" role="note">
          <DashIcon name="warn" size={15} />
          <span>
            <strong>Versione Beta ({`v${appVersion}`})</strong> — Controlla sempre i PDF esportati e conserva gli originali.
          </span>
        </div>
      )}

      <header className="dashHeader">
        <div className="dashHeaderTitle">
          <span className="eyebrow">PANORAMICA OPERATIVA</span>
          <h1>Dashboard</h1>
          <p>
            Riepilogo per macro-funzione e Calendario. Tutte le Funzioni e gli Strumenti restano sempre accessibili dalla barra laterale.
          </p>
        </div>
        <div className="dashHeaderActions">
          <div className="dashSummaryPills" aria-label="Riepilogo avvisi">
            <span className="dashSummaryPill">
              <strong>{visibleSectionIds.length}</strong> / {prefs.order.length} aree visibili
            </span>
            <span className="dashSummaryPill">
              <strong>{summary.totalAlerts}</strong> avvisi
            </span>
            {summary.urgentAlerts > 0 && (
              <span className="dashSummaryPill urgent">
                <strong>{summary.urgentAlerts}</strong> prioritari
              </span>
            )}
          </div>
          {dismissedIds.length > 0 && (
            <button
              type="button"
              className="btn light small"
              onClick={() => setDismissedIds([])}
            >
              <DashIcon name="refresh" size={14} /> Ripristina avvisi ({dismissedIds.length})
            </button>
          )}
          <button
            type="button"
            className={`btn ${customizing ? "primary" : "light"} small`}
            aria-expanded={customizing}
            onClick={() => setCustomizing((prev) => !prev)}
          >
            <DashIcon name="sliders" size={15} /> {customizing ? "Chiudi personalizzazione" : "Personalizza vista"}
          </button>
        </div>
      </header>

      {customizing && (
        <section className="dashCustomizePanel" aria-label="Personalizza la Dashboard">
          <div className="dashCustomizeHead">
            <div>
              <strong>Personalizza sezioni, ordine e dimensioni</strong>
              <span>Puoi riordinare con le frecce o trascinando i riquadri, mostrare/nascondere aree e scegliere la larghezza di ogni blocco.</span>
            </div>
            <button type="button" className="btn light small" onClick={handleReset}>
              <DashIcon name="refresh" size={14} /> Ripristina predefiniti
            </button>
          </div>
          <div className="dashCustomizeList">
            {prefs.order.map((secId, index) => {
              const sec = DASHBOARD_SECTION_MAP[secId];
              const isVisible = !prefs.hidden.includes(secId);
              const size = prefs.sizes[secId] || "normal";
              return (
                <div key={secId} className={`dashCustomizeRow ${isVisible ? "" : "isHidden"}`}>
                  <label className="dashVisibilityToggle">
                    <input
                      type="checkbox"
                      checked={isVisible}
                      aria-label={`Mostra sezione ${sec.title}`}
                      onChange={() => handleToggleVisibility(secId)}
                    />
                    <span className={`dashMiniIcon accent-${sec.accent}`}>
                      <DashIcon name={sec.icon} size={14} />
                    </span>
                    <strong>{sec.title}</strong>
                    {sec.locked && <span className="dashDevTag">In sviluppo</span>}
                  </label>
                  <div className="dashCustomizeControls">
                    <div className="dashOrderBtns" role="group" aria-label={`Ordine ${sec.title}`}>
                      <button
                        type="button"
                        className="dashIconBtn"
                        aria-label={`Sposta su ${sec.title}`}
                        title="Sposta prima"
                        disabled={index === 0}
                        onClick={() => handleMove(secId, "up")}
                      >
                        <DashIcon name="up" size={14} />
                      </button>
                      <button
                        type="button"
                        className="dashIconBtn"
                        aria-label={`Sposta giù ${sec.title}`}
                        title="Sposta dopo"
                        disabled={index === prefs.order.length - 1}
                        onClick={() => handleMove(secId, "down")}
                      >
                        <DashIcon name="down" size={14} />
                      </button>
                    </div>
                    <div className="dashSizeGroup" role="group" aria-label={`Dimensione ${sec.title}`}>
                      {SIZE_OPTIONS.map((opt) => (
                        <button
                          key={opt.id}
                          type="button"
                          className={`dashSizeBtn ${size === opt.id ? "active" : ""}`}
                          aria-pressed={size === opt.id}
                          aria-label={`Dimensione ${opt.label} per ${sec.title}`}
                          onClick={() => handleSizeChange(secId, opt.id)}
                        >
                          {opt.label}
                        </button>
                      ))}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      )}

      {visibleSectionIds.length === 0 ? (
        <div className="dashEmpty">
          <DashIcon name="eyeOff" size={26} />
          <strong>Tutte le sezioni della Dashboard sono nascoste</strong>
          <p>Ripristina la vista predefinita o riattiva almeno una macro-funzione dal pannello di personalizzazione.</p>
          <button
            type="button"
            className="btn primary small"
            onClick={() => updatePrefs({ ...prefs, hidden: [] })}
          >
            Mostra tutte le sezioni
          </button>
        </div>
      ) : (
        <div className="dashGrid">
          {visibleSectionIds.map((secId) => {
            const sec = DASHBOARD_SECTION_MAP[secId];
            const size = prefs.sizes[secId] || "normal";
            const sectionAlerts = alertsBySection[secId];
            const isDragging = draggedId === secId;
            const isDragOver = dragOverId === secId && draggedId !== secId;
            return (
              <section
                key={secId}
                className={[
                  "dashSection",
                  `size-${size}`,
                  `accent-${sec.accent}`,
                  isDragging ? "isDragging" : "",
                  isDragOver ? "dragOver" : "",
                ]
                  .filter(Boolean)
                  .join(" ")}
                data-section-id={secId}
                data-size={size}
                aria-labelledby={`dash-sec-title-${secId}`}
                draggable={customizing}
                onDragStart={(e) => {
                  if (!customizing) return;
                  setDraggedId(secId);
                  e.dataTransfer.effectAllowed = "move";
                  e.dataTransfer.setData("text/plain", secId);
                }}
                onDragOver={(e) => {
                  if (!customizing || !draggedId) return;
                  e.preventDefault();
                  e.dataTransfer.dropEffect = "move";
                  if (dragOverId !== secId) setDragOverId(secId);
                }}
                onDragLeave={() => {
                  if (dragOverId === secId) setDragOverId(null);
                }}
                onDrop={(e) => {
                  if (!customizing) return;
                  e.preventDefault();
                  const sourceId = (draggedId || e.dataTransfer.getData("text/plain")) as DashboardSectionId;
                  if (sourceId && sourceId !== secId && sourceId in DASHBOARD_SECTION_MAP) {
                    updatePrefs({
                      ...prefs,
                      order: reorderDashboardSections(prefs.order, sourceId, secId),
                    });
                  }
                  setDraggedId(null);
                  setDragOverId(null);
                }}
                onDragEnd={() => {
                  setDraggedId(null);
                  setDragOverId(null);
                }}
              >
                <div className="dashSectionHead">
                  <div className="dashSectionIdentity">
                    <span className={`dashSectionIcon accent-${sec.accent}`}>
                      <DashIcon name={sec.icon} size={19} />
                    </span>
                    <div className="dashSectionTitleWrap">
                      <div className="dashSectionTitleRow">
                        <h2 id={`dash-sec-title-${secId}`}>{sec.title}</h2>
                        {!sec.notificationsLive && (
                          <span className="dashSectionBadge">
                            <DashIcon name="lock" size={11} /> In sviluppo · Bloccata
                          </span>
                        )}
                        {sec.notificationsLive && (
                          <span className="dashCountBadge">{sectionAlerts.length}</span>
                        )}
                      </div>
                      <p className="dashSectionSubtitle">{sec.subtitle}</p>
                    </div>
                  </div>
                  <div className="dashSectionActions">
                    {customizing && (
                      <div className="dashQuickCustomize">
                        <button
                          type="button"
                          className="dashIconBtn"
                          title={`Nascondi ${sec.title}`}
                          aria-label={`Nascondi sezione ${sec.title}`}
                          onClick={() => handleToggleVisibility(secId)}
                        >
                          <DashIcon name="eyeOff" size={13} />
                        </button>
                      </div>
                    )}
                    <button
                      type="button"
                      className="dashOpenBtn"
                      onClick={() => openSection(secId)}
                    >
                      {sec.openLabel} <DashIcon name="right" size={14} />
                    </button>
                  </div>
                </div>

                {!sec.notificationsLive ? (
                  <div className="dashSectionLocked" role="note">
                    <DashIcon name="lock" size={16} />
                    <div>
                      <strong>In sviluppo — Sezione bloccata</strong>
                      <p>
                        {sec.locked
                          ? "Questa funzione è attualmente in sviluppo e bloccata."
                          : "Le notifiche automatiche in Home per questa funzione sono in sviluppo e bloccate."}
                      </p>
                    </div>
                  </div>
                ) : calendarLoading && !calendarState ? (
                  <div className="dashSectionEmpty">
                    <span>Caricamento avvisi dal calendario…</span>
                  </div>
                ) : !calendarState?.configured || !calendarState?.exists ? (
                  <div className="dashSectionEmpty">
                    <span>
                      Calendario SharePoint non ancora configurato: apri il Calendario per collegare la cartella condivisa e attivare le notifiche.
                    </span>
                  </div>
                ) : sectionAlerts.length === 0 ? (
                  <div className="dashSectionEmpty">
                    <span>Nessun avviso attivo per gli eventi futuri del calendario.</span>
                  </div>
                ) : (
                  <div className="dashAlertList">
                    {sectionAlerts.map((alert) => (
                      <article
                        key={alert.id}
                        className={`dashAlertCard priority-${alert.priority}`}
                        data-alert-id={alert.id}
                      >
                        <div className="dashAlertIcon">
                          <DashIcon name={alert.icon} size={16} />
                        </div>
                        <div className="dashAlertBody">
                          <div className="dashAlertTop">
                            <strong>{alert.title}</strong>
                            <span className={`dashPriorityBadge ${alert.priority}`}>
                              {PRIORITY_META[alert.priority].label}
                            </span>
                          </div>
                          <p className="dashAlertDesc">{alert.description}</p>
                          {(alert.actionLabel || alert.dismissible) && (
                            <div className="dashAlertFoot">
                              {alert.actionLabel ? (
                                <button
                                  type="button"
                                  className="dashAlertAction"
                                  onClick={() => handleAlertAction(alert)}
                                >
                                  {alert.actionLabel} <DashIcon name="right" size={12} />
                                </button>
                              ) : (
                                <span />
                              )}
                              {alert.dismissible && (
                                <button
                                  type="button"
                                  className="dashAlertDismiss"
                                  aria-label={`Chiudi avviso ${alert.title}`}
                                  title="Nascondi avviso"
                                  onClick={() => setDismissedIds((prev) => [...prev, alert.id])}
                                >
                                  <DashIcon name="close" size={13} />
                                </button>
                              )}
                            </div>
                          )}
                        </div>
                      </article>
                    ))}
                  </div>
                )}
              </section>
            );
          })}
        </div>
      )}

      <div className="homeTrust">
        <span><DashIcon name="lock" size={16} /> Elaborazione PDF e Rizzo PII sul tuo computer</span>
        <span><DashIcon name="check" size={16} /> Preferenze Dashboard salvate in locale</span>
        <button type="button" onClick={onOpenHelp}>Guida rapida <DashIcon name="right" size={15} /></button>
      </div>
    </div>
  );
}
