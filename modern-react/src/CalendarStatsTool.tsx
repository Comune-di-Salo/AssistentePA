import * as React from "react";
import {getTodayIso} from "./calendarAlerts";
import {CalendarExportBanner, type CalendarExportedFile} from "./CalendarExportBanner";
import {
  BreakdownDonutChart,
  MonthlyTrendChart,
  SpaceDistributionChart,
  WeekdayUsageChart,
} from "./CalendarStatsCharts";
import {
  buildAvailableSpaces,
  computeCalendarStats,
  createDefaultReportSections,
  createDefaultStatsFilters,
  describeStatsFilters,
  filterCalendarStatsEvents,
  formatPctIt,
  resolveStatsDateRange,
  STATS_CATEGORY_LABELS,
  STATS_DATE_PRESETS,
  STATS_NATURE_LABELS,
  STATS_STATUS_LABELS,
  STATS_VISIBILITY_OPTIONS,
  type CalendarStatsFilters,
  type StatsDatePreset,
  type StatsReportFormat,
  type StatsReportSections,
  type StatsVisibilityOption,
} from "./calendarStats";
import {parentDirOf, saveBlobWithFeedback} from "./fileSave";
import type {
  CalendarCategory,
  CalendarEvent,
  CalendarNature,
  CalendarSpace,
  CalendarStateResponse,
  CalendarStatus,
} from "./types";

type PopoverKey = "spaces" | "categories" | "natures" | "visibilities" | "statuses" | null;
type SortColumn = "name" | "count" | "pct" | "ancCount" | "confirmedCount";
type SortDir = "asc" | "desc";

function toggleListValue<T>(list: T[], val: T): T[] {
  return list.includes(val) ? list.filter(x => x !== val) : [...list, val];
}

function spaceGroupMatch(spaceName: string, group: "centro_sociale" | "biblioteca" | "sala_provveditori"): boolean {
  const low = spaceName.toLocaleLowerCase("it");
  if (group === "centro_sociale") return low.includes("centro sociale");
  if (group === "biblioteca") return low.includes("biblioteca");
  return low.includes("sala provveditori") || low.includes("sala dei provveditori");
}

function parseDownloadFilename(contentDisposition: string | null, fallback: string): string {
  const cd = String(contentDisposition || "");
  const utfMatch = /filename\*=UTF-8''([^;]+)/i.exec(cd);
  if (utfMatch?.[1]) {
    try {
      return decodeURIComponent(utfMatch[1].trim());
    } catch {
      return utfMatch[1].trim();
    }
  }
  const plainMatch = /filename="?([^";]+)"?/i.exec(cd);
  return plainMatch?.[1]?.trim() || fallback;
}

/**
 * Dashboard interattiva Statistiche (sola lettura) dentro la Funzione Manifestazioni.
 */
export function CalendarStatsTool({
  calState,
  loading = false,
  onBack,
  backLabel = "← Torna a Manifestazioni",
  onTerminateSession,
  onOpenCalendar,
  onDataRefreshed,
  onBusyChange,
}: {
  calState: CalendarStateResponse | null;
  loading?: boolean;
  onBack: () => void;
  backLabel?: string;
  onTerminateSession?: () => void;
  onOpenCalendar?: () => void;
  onDataRefreshed?: (snapshot: Partial<CalendarStateResponse>) => void;
  onBusyChange?: (working: boolean, label: string) => void;
}) {
  const [localSnapshot, setLocalSnapshot] = React.useState<Partial<CalendarStateResponse> | null>(null);
  const [filters, setFilters] = React.useState<CalendarStatsFilters>(() => createDefaultStatsFilters());
  const [openPopover, setOpenPopover] = React.useState<PopoverKey>(null);
  const [spaceQuery, setSpaceQuery] = React.useState("");

  const [tableMode, setTableMode] = React.useState<"space" | "category">("space");
  const [sortCol, setSortCol] = React.useState<SortColumn>("count");
  const [sortDir, setSortDir] = React.useState<SortDir>("desc");

  const [reportTitle, setReportTitle] = React.useState("");
  const [titleTouched, setTitleTouched] = React.useState(false);
  const [reportSections, setReportSections] = React.useState<StatsReportSections>(() =>
    createDefaultReportSections()
  );
  const [reportFormat, setReportFormat] = React.useState<StatsReportFormat>("pdf");

  const [refreshing, setRefreshing] = React.useState(false);
  const [generating, setGenerating] = React.useState(false);
  const [error, setError] = React.useState("");
  const [bannerSummary, setBannerSummary] = React.useState("");
  const [exportedFiles, setExportedFiles] = React.useState<CalendarExportedFile[]>([]);

  const filterBarRef = React.useRef<HTMLDivElement | null>(null);

  React.useEffect(() => {
    const onPointerDown = (ev: MouseEvent) => {
      if (!openPopover) return;
      if (filterBarRef.current && !filterBarRef.current.contains(ev.target as Node)) {
        setOpenPopover(null);
      }
    };
    const onKeyDown = (ev: KeyboardEvent) => {
      if (ev.key === "Escape" && openPopover) {
        setOpenPopover(null);
      }
    };
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [openPopover]);

  const effectiveState = localSnapshot
    ? {...calState, ...localSnapshot}
    : calState;

  React.useEffect(() => {
    setLocalSnapshot(null);
  }, [calState]);

  const isConfigured = Boolean(effectiveState?.configured);
  const exists = Boolean(effectiveState?.exists);
  const allEvents: CalendarEvent[] = React.useMemo(
    () => (Array.isArray(effectiveState?.events) ? effectiveState.events : []),
    [effectiveState?.events]
  );
  const rawSpaces: CalendarSpace[] = React.useMemo(
    () => (Array.isArray(effectiveState?.spaces) ? effectiveState.spaces : []),
    [effectiveState?.spaces]
  );

  const availableSpaces = React.useMemo(
    () => buildAvailableSpaces(rawSpaces, allEvents),
    [rawSpaces, allEvents]
  );

  const todayIso = getTodayIso();
  const resolvedRange = React.useMemo(
    () => resolveStatsDateRange(filters.datePreset, filters.dateFrom, filters.dateTo, todayIso),
    [filters.datePreset, filters.dateFrom, filters.dateTo, todayIso]
  );

  const filteredEvents = React.useMemo(
    () => filterCalendarStatsEvents(allEvents, filters, todayIso),
    [allEvents, filters, todayIso]
  );

  const stats = React.useMemo(
    () => computeCalendarStats(filteredEvents, availableSpaces, resolvedRange),
    [filteredEvents, availableSpaces, resolvedRange]
  );

  const filterDesc = React.useMemo(
    () => describeStatsFilters(filters, resolvedRange),
    [filters, resolvedRange]
  );

  React.useEffect(() => {
    if (!titleTouched) {
      setReportTitle(`Report Statistiche Calendario — ${filterDesc.periodLabel}`);
    }
  }, [filterDesc.periodLabel, titleTouched]);

  const handleRefreshData = React.useCallback(async () => {
    setRefreshing(true);
    setError("");
    onBusyChange?.(true, "Aggiornamento statistiche calendario…");
    try {
      const res = await fetch("/api/calendar/stats/data");
      if (!res.ok) {
        const errBody = await res.json().catch(() => ({error: "Impossibile leggere i dati del calendario"}));
        throw new Error(errBody.error || "Impossibile leggere i dati del calendario");
      }
      const data = (await res.json()) as Partial<CalendarStateResponse>;
      setLocalSnapshot(data);
      onDataRefreshed?.(data);
    } catch (err: any) {
      setError(err?.message || String(err));
    } finally {
      setRefreshing(false);
      onBusyChange?.(false, "");
    }
  }, [onBusyChange, onDataRefreshed]);

  const selectDatePreset = (preset: StatsDatePreset) => {
    setFilters(prev => ({
      ...prev,
      datePreset: preset,
      dateFrom: preset === "custom" ? prev.dateFrom : "",
      dateTo: preset === "custom" ? prev.dateTo : "",
    }));
  };

  const resetAllFilters = () => {
    setFilters(createDefaultStatsFilters());
    setSpaceQuery("");
    setOpenPopover(null);
  };

  const toggleSpaceGroup = (group: "centro_sociale" | "biblioteca" | "sala_provveditori") => {
    const matching = availableSpaces
      .filter(s => spaceGroupMatch(s.name, group))
      .map(s => s.name);
    if (matching.length === 0) return;
    setFilters(prev => {
      const currentSet = new Set(prev.spaces);
      const allSelected = matching.every(m => currentSet.has(m));
      const next = allSelected
        ? prev.spaces.filter(s => !matching.includes(s))
        : Array.from(new Set([...prev.spaces, ...matching]));
      return {...prev, spaces: next};
    });
  };

  const visibleSpaceOptions = React.useMemo(() => {
    const q = spaceQuery.trim().toLocaleLowerCase("it");
    if (!q) return availableSpaces;
    return availableSpaces.filter(s => s.name.toLocaleLowerCase("it").includes(q));
  }, [availableSpaces, spaceQuery]);

  const activeTableRows = React.useMemo(() => {
    const base =
      tableMode === "space"
        ? stats.bySpace.map(r => ({
            key: r.name,
            name: r.name,
            color: r.color,
            count: r.count,
            pct: r.pct,
            ancCount: r.ancCount,
            confirmedCount: r.confirmedCount,
          }))
        : stats.byCategory.map(r => ({
            key: r.key,
            name: r.label,
            color: r.color,
            count: r.count,
            pct: r.pct,
            ancCount: r.ancCount,
            confirmedCount: r.confirmedCount,
          }));

    const factor = sortDir === "asc" ? 1 : -1;
    return [...base].sort((a, b) => {
      if (sortCol === "name") {
        return a.name.localeCompare(b.name, "it") * factor;
      }
      const diff = (a[sortCol] - b[sortCol]) * factor;
      return diff !== 0 ? diff : a.name.localeCompare(b.name, "it");
    });
  }, [sortCol, sortDir, stats.byCategory, stats.bySpace, tableMode]);

  const handleSortClick = (col: SortColumn) => {
    if (sortCol === col) {
      setSortDir(prev => (prev === "asc" ? "desc" : "asc"));
    } else {
      setSortCol(col);
      setSortDir(col === "name" ? "asc" : "desc");
    }
  };

  const selectedSectionsCount = Object.values(reportSections).filter(Boolean).length;

  const handleGenerateReport = async () => {
    if (selectedSectionsCount === 0) {
      setError("Seleziona almeno una sezione da includere nel report.");
      return;
    }
    setGenerating(true);
    setError("");
    onBusyChange?.(true, `Generazione report ${reportFormat.toUpperCase()}…`);
    try {
      const res = await fetch("/api/calendar/stats/report", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
          title: reportTitle.trim() || `Report Statistiche Calendario — ${filterDesc.periodLabel}`,
          format: reportFormat,
          sections: reportSections,
          eventIds: filteredEvents.map(e => e.id),
          filterSummary: {
            periodLabel: filterDesc.periodLabel,
            criteriaText: filterDesc.criteriaText,
            dateFrom: resolvedRange.from,
            dateTo: resolvedRange.to,
          },
        }),
      });
      if (!res.ok) {
        const errBody = await res.json().catch(() => ({error: "Generazione report non riuscita"}));
        throw new Error(errBody.error || "Generazione report non riuscita");
      }
      const blob = await res.blob();
      const prefix = effectiveState?.config?.filePrefix || "Calendario_Eventi";
      const fallbackName = `${prefix}_statistiche.${reportFormat}`;
      const filename = parseDownloadFilename(
        res.headers.get("Content-Disposition"),
        fallbackName
      );
      const saveRes = await saveBlobWithFeedback(blob, filename, {
        title: "Salva report statistiche calendario",
      });
      if (saveRes.status === "cancelled") {
        setBannerSummary(saveRes.notice);
        return;
      }
      const folderPath = saveRes.path ? parentDirOf(saveRes.path) : "";
      setBannerSummary(
        `Report ${reportFormat.toUpperCase()} generato (${filteredEvents.length} ${
          filteredEvents.length === 1 ? "evento" : "eventi"
        }).`
      );
      setExportedFiles(prev => [
        {
          id: `${filename}-${Date.now()}`,
          filename,
          path: saveRes.path,
          folderPath,
          savedAt: Date.now(),
        },
        ...prev.filter(item => item.filename !== filename),
      ]);
    } catch (err: any) {
      setError(err?.message || String(err));
    } finally {
      setGenerating(false);
      onBusyChange?.(false, "");
    }
  };

  const activeChips: Array<{id: string; label: string; onRemove: () => void}> = [];
  for (const sp of filters.spaces) {
    activeChips.push({
      id: `sp:${sp}`,
      label: `Spazio: ${sp}`,
      onRemove: () => setFilters(p => ({...p, spaces: p.spaces.filter(x => x !== sp)})),
    });
  }
  for (const cat of filters.categories) {
    activeChips.push({
      id: `cat:${cat}`,
      label: `Tipologia: ${STATS_CATEGORY_LABELS[cat] || cat}`,
      onRemove: () => setFilters(p => ({...p, categories: p.categories.filter(x => x !== cat)})),
    });
  }
  for (const nat of filters.natures) {
    activeChips.push({
      id: `nat:${nat}`,
      label: `Inquadramento: ${STATS_NATURE_LABELS[nat] || nat}`,
      onRemove: () => setFilters(p => ({...p, natures: p.natures.filter(x => x !== nat)})),
    });
  }
  for (const vis of filters.visibilities) {
    const lbl = STATS_VISIBILITY_OPTIONS.find(o => o.value === vis)?.label || vis;
    activeChips.push({
      id: `vis:${vis}`,
      label: `Visibilità: ${lbl}`,
      onRemove: () => setFilters(p => ({...p, visibilities: p.visibilities.filter(x => x !== vis)})),
    });
  }
  for (const st of filters.statuses) {
    activeChips.push({
      id: `st:${st}`,
      label: `Stato: ${STATS_STATUS_LABELS[st] || st}`,
      onRemove: () => setFilters(p => ({...p, statuses: p.statuses.filter(x => x !== st)})),
    });
  }

  return (
    <div className="roleWorkspace calStatsWorkspace">
      <div className="roleHeader">
        <div>
          <div className="eyebrow">MANIFESTAZIONI / ANALISI CALENDARIO (SOLA LETTURA)</div>
          <div className="calStatsTitleRow">
            <h1>Statistiche</h1>
            <span className="calStatsReadOnlyPill" title="Nessuna modifica viene scritta sui file del calendario">
              Sola lettura
            </span>
          </div>
          <p>
            Analisi interattiva su eventi, presidio ANC, utilizzo delle sale e stagionalità, con
            esportazione di report personalizzati in PDF (A4 verticale), DOCX ed Excel.
          </p>
        </div>
        <div className="roleHeaderActions">
          {onOpenCalendar && (
            <button type="button" className="btn light small" onClick={onOpenCalendar}>
              Apri Calendario
            </button>
          )}
          <button
            type="button"
            className="btn primary small"
            onClick={() => void handleRefreshData()}
            disabled={refreshing}
          >
            {refreshing ? "Aggiornamento…" : "Aggiorna dati"}
          </button>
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

      {error && (
        <div className="calBanner error" role="alert">
          <span>{error}</span>
          <button type="button" className="btn plain small" onClick={() => setError("")}>
            Chiudi
          </button>
        </div>
      )}

      {(bannerSummary || exportedFiles.length > 0) && (
        <CalendarExportBanner
          summary={bannerSummary}
          files={exportedFiles}
          onClose={() => {
            setBannerSummary("");
            setExportedFiles([]);
          }}
        />
      )}

      {loading && !effectiveState ? (
        <div className="calStatsCard calStatsEmptySetup" role="status">
          <strong>Caricamento dati calendario in sola lettura…</strong>
        </div>
      ) : !isConfigured || !exists ? (
        <div className="calStatsCard calStatsEmptySetup" role="status">
          <strong>Cartella calendario non configurata o non raggiungibile</strong>
          <p>
            Configura o verifica la cartella SharePoint nel modulo Calendario per visualizzare le
            statistiche e generare i report.
          </p>
          {onOpenCalendar && (
            <button type="button" className="btn primary" onClick={onOpenCalendar}>
              Vai alle impostazioni del Calendario
            </button>
          )}
        </div>
      ) : (
        <>
          {/* 1. Barra filtri interattivi */}
          <section
            ref={filterBarRef}
            className="calStatsCard calStatsFilterBar"
            aria-label="Filtri interattivi statistiche calendario"
          >
            <div className="calStatsFilterTop">
              <div className="calStatsPresetRow" role="group" aria-label="Preset intervallo date">
                {STATS_DATE_PRESETS.map(preset => (
                  <button
                    key={preset.value}
                    type="button"
                    className={`calStatsPresetBtn${
                      filters.datePreset === preset.value ? " active" : ""
                    }`}
                    aria-pressed={filters.datePreset === preset.value}
                    onClick={() => selectDatePreset(preset.value)}
                  >
                    {preset.label}
                  </button>
                ))}
              </div>

              <div className="calStatsDateInputs">
                <label className="calStatsDateField">
                  <span>Data inizio</span>
                  <input
                    type="date"
                    aria-label="Data inizio"
                    value={filters.datePreset === "custom" ? filters.dateFrom : resolvedRange.from}
                    onChange={e => {
                      const val = e.target.value;
                      setFilters(prev => ({
                        ...prev,
                        datePreset: "custom",
                        dateFrom: val,
                        dateTo: prev.datePreset === "custom" ? prev.dateTo : resolvedRange.to,
                      }));
                    }}
                  />
                </label>
                <label className="calStatsDateField">
                  <span>Data fine</span>
                  <input
                    type="date"
                    aria-label="Data fine"
                    value={filters.datePreset === "custom" ? filters.dateTo : resolvedRange.to}
                    onChange={e => {
                      const val = e.target.value;
                      setFilters(prev => ({
                        ...prev,
                        datePreset: "custom",
                        dateFrom: prev.datePreset === "custom" ? prev.dateFrom : resolvedRange.from,
                        dateTo: val,
                      }));
                    }}
                  />
                </label>
              </div>
            </div>

            <div className="calStatsMultiRow">
              {/* Multi-select Spazi / Sale */}
              <div className="calStatsDropdownWrap">
                <button
                  type="button"
                  className={`calStatsDropdownBtn${filters.spaces.length > 0 ? " hasSelection" : ""}`}
                  aria-expanded={openPopover === "spaces"}
                  onClick={() => setOpenPopover(p => (p === "spaces" ? null : "spaces"))}
                >
                  <span>Spazi / Sale</span>
                  {filters.spaces.length > 0 && (
                    <span className="calStatsCountBadge">{filters.spaces.length}</span>
                  )}
                </button>
                {openPopover === "spaces" && (
                  <div className="calStatsPopover calStatsPopoverWide" role="dialog" aria-label="Filtro Spazi e Sale">
                    <div className="calStatsPopoverHead">
                      <input
                        type="search"
                        placeholder="Cerca sala o spazio…"
                        aria-label="Cerca spazio o sala"
                        value={spaceQuery}
                        onChange={e => setSpaceQuery(e.target.value)}
                      />
                      <div className="calStatsGroupQuickRow">
                        <button type="button" className="btn light small" onClick={() => toggleSpaceGroup("centro_sociale")}>
                          Centro Sociale
                        </button>
                        <button type="button" className="btn light small" onClick={() => toggleSpaceGroup("biblioteca")}>
                          Biblioteca
                        </button>
                        <button type="button" className="btn light small" onClick={() => toggleSpaceGroup("sala_provveditori")}>
                          Sala Provveditori
                        </button>
                      </div>
                    </div>
                    <div className="calStatsPopoverList">
                      {visibleSpaceOptions.map(sp => {
                        const checked = filters.spaces.includes(sp.name);
                        return (
                          <label key={sp.name} className="calStatsCheckRow">
                            <input
                              type="checkbox"
                              checked={checked}
                              onChange={() =>
                                setFilters(p => ({...p, spaces: toggleListValue(p.spaces, sp.name)}))
                              }
                            />
                            <span className="calStatsSwatch" style={{background: sp.color}} />
                            <span>{sp.name}</span>
                          </label>
                        );
                      })}
                    </div>
                  </div>
                )}
              </div>

              {/* Multi-select Tipologie */}
              <div className="calStatsDropdownWrap">
                <button
                  type="button"
                  className={`calStatsDropdownBtn${filters.categories.length > 0 ? " hasSelection" : ""}`}
                  aria-expanded={openPopover === "categories"}
                  onClick={() => setOpenPopover(p => (p === "categories" ? null : "categories"))}
                >
                  <span>Tipologie</span>
                  {filters.categories.length > 0 && (
                    <span className="calStatsCountBadge">{filters.categories.length}</span>
                  )}
                </button>
                {openPopover === "categories" && (
                  <div className="calStatsPopover" role="dialog" aria-label="Filtro Tipologie">
                    <div className="calStatsPopoverList">
                      {(Object.keys(STATS_CATEGORY_LABELS) as CalendarCategory[]).map(cat => (
                        <label key={cat} className="calStatsCheckRow">
                          <input
                            type="checkbox"
                            checked={filters.categories.includes(cat)}
                            onChange={() =>
                              setFilters(p => ({
                                ...p,
                                categories: toggleListValue(p.categories, cat),
                              }))
                            }
                          />
                          <span>{STATS_CATEGORY_LABELS[cat]}</span>
                        </label>
                      ))}
                    </div>
                  </div>
                )}
              </div>

              {/* Multi-select Inquadramenti */}
              <div className="calStatsDropdownWrap">
                <button
                  type="button"
                  className={`calStatsDropdownBtn${filters.natures.length > 0 ? " hasSelection" : ""}`}
                  aria-expanded={openPopover === "natures"}
                  onClick={() => setOpenPopover(p => (p === "natures" ? null : "natures"))}
                >
                  <span>Inquadramenti</span>
                  {filters.natures.length > 0 && (
                    <span className="calStatsCountBadge">{filters.natures.length}</span>
                  )}
                </button>
                {openPopover === "natures" && (
                  <div className="calStatsPopover" role="dialog" aria-label="Filtro Inquadramenti">
                    <div className="calStatsPopoverList">
                      {(Object.keys(STATS_NATURE_LABELS) as CalendarNature[]).map(nat => (
                        <label key={nat} className="calStatsCheckRow">
                          <input
                            type="checkbox"
                            checked={filters.natures.includes(nat)}
                            onChange={() =>
                              setFilters(p => ({
                                ...p,
                                natures: toggleListValue(p.natures, nat),
                              }))
                            }
                          />
                          <span>{STATS_NATURE_LABELS[nat]}</span>
                        </label>
                      ))}
                    </div>
                  </div>
                )}
              </div>

              {/* Multi-select Visibilità */}
              <div className="calStatsDropdownWrap">
                <button
                  type="button"
                  className={`calStatsDropdownBtn${filters.visibilities.length > 0 ? " hasSelection" : ""}`}
                  aria-expanded={openPopover === "visibilities"}
                  onClick={() => setOpenPopover(p => (p === "visibilities" ? null : "visibilities"))}
                >
                  <span>Visibilità</span>
                  {filters.visibilities.length > 0 && (
                    <span className="calStatsCountBadge">{filters.visibilities.length}</span>
                  )}
                </button>
                {openPopover === "visibilities" && (
                  <div className="calStatsPopover" role="dialog" aria-label="Filtro Visibilità">
                    <div className="calStatsPopoverList">
                      {STATS_VISIBILITY_OPTIONS.map(opt => (
                        <label key={opt.value} className="calStatsCheckRow">
                          <input
                            type="checkbox"
                            checked={filters.visibilities.includes(opt.value)}
                            onChange={() =>
                              setFilters(p => ({
                                ...p,
                                visibilities: toggleListValue<StatsVisibilityOption>(
                                  p.visibilities,
                                  opt.value
                                ),
                              }))
                            }
                          />
                          <span>{opt.label}</span>
                        </label>
                      ))}
                    </div>
                  </div>
                )}
              </div>

              {/* Multi-select Stato evento */}
              <div className="calStatsDropdownWrap">
                <button
                  type="button"
                  className={`calStatsDropdownBtn${filters.statuses.length > 0 ? " hasSelection" : ""}`}
                  aria-expanded={openPopover === "statuses"}
                  onClick={() => setOpenPopover(p => (p === "statuses" ? null : "statuses"))}
                >
                  <span>Stato evento</span>
                  {filters.statuses.length > 0 && (
                    <span className="calStatsCountBadge">{filters.statuses.length}</span>
                  )}
                </button>
                {openPopover === "statuses" && (
                  <div className="calStatsPopover" role="dialog" aria-label="Filtro Stato evento">
                    <div className="calStatsPopoverList">
                      {(Object.keys(STATS_STATUS_LABELS) as CalendarStatus[]).map(st => (
                        <label key={st} className="calStatsCheckRow">
                          <input
                            type="checkbox"
                            checked={filters.statuses.includes(st)}
                            onChange={() =>
                              setFilters(p => ({
                                ...p,
                                statuses: toggleListValue(p.statuses, st),
                              }))
                            }
                          />
                          <span>{STATS_STATUS_LABELS[st]}</span>
                        </label>
                      ))}
                    </div>
                  </div>
                )}
              </div>

              <div className="calStatsFilterActionsRight">
                <span className="calStatsMatchCounter" role="status">
                  <strong>{filteredEvents.length}</strong>{" "}
                  {filteredEvents.length === 1 ? "evento filtrato" : "eventi filtrati"} su{" "}
                  {allEvents.length}
                </span>
                <button type="button" className="btn light small" onClick={resetAllFilters}>
                  Reimposta filtri
                </button>
              </div>
            </div>

            {activeChips.length > 0 && (
              <div className="calStatsChipsRow" aria-label="Filtri attivi">
                {activeChips.map(chip => (
                  <span key={chip.id} className="calStatsChip">
                    <span>{chip.label}</span>
                    <button
                      type="button"
                      aria-label={`Rimuovi ${chip.label}`}
                      onClick={chip.onRemove}
                    >
                      ×
                    </button>
                  </span>
                ))}
              </div>
            )}
          </section>

          {/* 2. KPI sintetici (4 card numeriche compatte) */}
          <section className="calStatsKpiGrid" aria-label="Indicatori chiave calendario">
            <article className="calStatsKpiCard">
              <span className="calStatsKpiLabel">Totale eventi</span>
              <strong className="calStatsKpiValue">{stats.totalEvents}</strong>
              <small className="calStatsKpiSub">
                {stats.confirmedCount} confermati · {stats.pendingCount} da confermare
                {stats.cancelledCount > 0 ? ` · ${stats.cancelledCount} annullati` : ""}
              </small>
            </article>

            <article className="calStatsKpiCard">
              <span className="calStatsKpiLabel">Eventi con presidio ANC</span>
              <div className="calStatsKpiValueRow">
                <strong className="calStatsKpiValue">{stats.ancCount}</strong>
                <span className="calStatsKpiBadge">{formatPctIt(stats.ancPct)}</span>
              </div>
              <small className="calStatsKpiSub">
                {stats.ancNotifiedCount} notificati · {stats.ancPendingCount} da notificare
              </small>
            </article>

            <article className="calStatsKpiCard">
              <span className="calStatsKpiLabel">Spazio più utilizzato</span>
              <strong
                className="calStatsKpiValue calStatsKpiTextVal"
                title={stats.topSpace?.name || "Nessuno spazio"}
              >
                {stats.topSpace ? stats.topSpace.name : "Nessuno spazio"}
              </strong>
              <small className="calStatsKpiSub">
                {stats.topSpace
                  ? `${stats.topSpace.count} ${stats.topSpace.count === 1 ? "evento" : "eventi"} (${formatPctIt(stats.topSpace.pct)})`
                  : "0 eventi nel periodo"}
              </small>
            </article>

            <article className="calStatsKpiCard">
              <span className="calStatsKpiLabel">Media eventi / mese</span>
              <strong className="calStatsKpiValue">
                {stats.avgEventsPerMonth.toFixed(1).replace(".", ",")}
              </strong>
              <small className="calStatsKpiSub">
                {stats.occupiedDays} giorni occupati · {stats.activeMonths}{" "}
                {stats.activeMonths === 1 ? "mese attivo" : "mesi attivi"}
              </small>
            </article>
          </section>

          {filteredEvents.length === 0 && (
            <div className="calStatsCard calStatsZeroBanner" role="status">
              <div>
                <strong>Nessun evento corrisponde ai filtri impostati</strong>
                <p>
                  {allEvents.length === 0
                    ? "Non risultano ancora eventi salvati nel database del calendario."
                    : `Sono presenti ${allEvents.length} eventi complessivi in archivio, ma nessuno rientra nei criteri selezionati.`}
                </p>
              </div>
              {allEvents.length > 0 && (
                <div className="calStatsZeroActions">
                  <button
                    type="button"
                    className="btn primary small"
                    onClick={() => selectDatePreset("all")}
                  >
                    Mostra tutto lo storico
                  </button>
                  <button type="button" className="btn light small" onClick={resetAllFilters}>
                    Reimposta filtri
                  </button>
                </div>
              )}
            </div>
          )}

          {/* 3. Grafici interattivi */}
          <MonthlyTrendChart monthly={stats.monthly} totalEvents={stats.totalEvents} />

          <div className="calStatsTwoCols">
            <SpaceDistributionChart bySpace={stats.bySpace} totalEvents={stats.totalEvents} />
            <BreakdownDonutChart stats={stats} />
          </div>

          <WeekdayUsageChart weekdays={stats.weekdays} totalEvents={stats.totalEvents} />

          {/* 4A. Tabella riepilogativa dettagliata e ordinabile */}
          <section
            className="calStatsCard calStatsTableCard"
            aria-label="Tabella riepilogativa dettagliata"
          >
            <div className="calStatsCardHead">
              <div>
                <h3>Tabella riepilogativa dettagliata</h3>
                <p>
                  Aggregazioni ordinate per{" "}
                  {tableMode === "space" ? "Spazio / Sala" : "Tipologia evento"} con quota sul
                  totale ed eventi ANC.
                </p>
              </div>
              <div className="calStatsSegGroup" role="group" aria-label="Raggruppamento tabella">
                <button
                  type="button"
                  className={`calStatsSegBtn${tableMode === "space" ? " active" : ""}`}
                  aria-pressed={tableMode === "space"}
                  onClick={() => setTableMode("space")}
                >
                  Per Spazio / Sala
                </button>
                <button
                  type="button"
                  className={`calStatsSegBtn${tableMode === "category" ? " active" : ""}`}
                  aria-pressed={tableMode === "category"}
                  onClick={() => setTableMode("category")}
                >
                  Per Tipologia
                </button>
              </div>
            </div>

            {activeTableRows.length === 0 ? (
              <div className="calStatsChartEmpty" role="status">
                Nessuna riga da visualizzare con i filtri attuali.
              </div>
            ) : (
              <div className="calStatsTableWrap">
                <table className="calStatsTable">
                  <thead>
                    <tr>
                      <th
                        aria-sort={
                          sortCol === "name" ? (sortDir === "asc" ? "ascending" : "descending") : "none"
                        }
                      >
                        <button type="button" className="calStatsSortBtn" onClick={() => handleSortClick("name")}>
                          {tableMode === "space" ? "Spazio / Sala" : "Tipologia"}
                          {sortCol === "name" ? (sortDir === "asc" ? " ↑" : " ↓") : ""}
                        </button>
                      </th>
                      <th
                        className="num"
                        aria-sort={
                          sortCol === "count" ? (sortDir === "asc" ? "ascending" : "descending") : "none"
                        }
                      >
                        <button type="button" className="calStatsSortBtn" onClick={() => handleSortClick("count")}>
                          N° eventi{sortCol === "count" ? (sortDir === "asc" ? " ↑" : " ↓") : ""}
                        </button>
                      </th>
                      <th
                        className="num"
                        aria-sort={
                          sortCol === "pct" ? (sortDir === "asc" ? "ascending" : "descending") : "none"
                        }
                      >
                        <button type="button" className="calStatsSortBtn" onClick={() => handleSortClick("pct")}>
                          % sul totale{sortCol === "pct" ? (sortDir === "asc" ? " ↑" : " ↓") : ""}
                        </button>
                      </th>
                      <th
                        className="num"
                        aria-sort={
                          sortCol === "ancCount" ? (sortDir === "asc" ? "ascending" : "descending") : "none"
                        }
                      >
                        <button type="button" className="calStatsSortBtn" onClick={() => handleSortClick("ancCount")}>
                          Eventi ANC{sortCol === "ancCount" ? (sortDir === "asc" ? " ↑" : " ↓") : ""}
                        </button>
                      </th>
                      <th
                        className="num"
                        aria-sort={
                          sortCol === "confirmedCount"
                            ? sortDir === "asc"
                              ? "ascending"
                              : "descending"
                            : "none"
                        }
                      >
                        <button
                          type="button"
                          className="calStatsSortBtn"
                          onClick={() => handleSortClick("confirmedCount")}
                        >
                          Confermati
                          {sortCol === "confirmedCount" ? (sortDir === "asc" ? " ↑" : " ↓") : ""}
                        </button>
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {activeTableRows.map(row => (
                      <tr key={row.key}>
                        <td>
                          <div className="calStatsTableLabel">
                            <span className="calStatsSwatch" style={{background: row.color}} />
                            <span>{row.name}</span>
                          </div>
                        </td>
                        <td className="num">
                          <strong>{row.count}</strong>
                        </td>
                        <td className="num">
                          <div className="calStatsPctCell">
                            <span>{formatPctIt(row.pct)}</span>
                            <div className="calStatsMiniBar" aria-hidden="true">
                              <div style={{width: `${Math.min(100, row.pct)}%`}} />
                            </div>
                          </div>
                        </td>
                        <td className="num">{row.ancCount}</td>
                        <td className="num">{row.confirmedCount}</td>
                      </tr>
                    ))}
                  </tbody>
                  <tfoot>
                    <tr>
                      <td>
                        <strong>Totale ({activeTableRows.length} voci)</strong>
                      </td>
                      <td className="num">
                        <strong>{stats.totalEvents}</strong>
                      </td>
                      <td className="num">
                        <strong>{stats.totalEvents > 0 ? "100,0%" : "0,0%"}</strong>
                      </td>
                      <td className="num">
                        <strong>{stats.ancCount}</strong>
                      </td>
                      <td className="num">
                        <strong>{stats.confirmedCount}</strong>
                      </td>
                    </tr>
                  </tfoot>
                </table>
              </div>
            )}
          </section>

          {/* 4B. Generazione Report personalizzati */}
          <section
            className="calStatsCard calStatsReportCard"
            aria-label="Genera report personalizzato"
          >
            <div className="calStatsCardHead">
              <div>
                <h3>Genera report personalizzato</h3>
                <p>
                  Esporta le statistiche e gli eventi attualmente filtrati ({filteredEvents.length}{" "}
                  {filteredEvents.length === 1 ? "evento" : "eventi"}) senza alterare i dati del
                  calendario.
                </p>
              </div>
            </div>

            <div className="calStatsReportGrid">
              <div className="calStatsReportCol">
                <label className="calStatsField">
                  <span>Titolo personalizzato del report</span>
                  <input
                    type="text"
                    aria-label="Titolo del report"
                    value={reportTitle}
                    onChange={e => {
                      setTitleTouched(true);
                      setReportTitle(e.target.value);
                    }}
                    placeholder="Es. Report Statistiche Manifestazioni 2026"
                  />
                </label>

                <div className="calStatsField">
                  <span>Formato di esportazione</span>
                  <div className="calStatsFormatRow" role="radiogroup" aria-label="Formato di esportazione report">
                    {(
                      [
                        {value: "pdf", label: "PDF (A4 verticale)"},
                        {value: "docx", label: "Word (DOCX)"},
                        {value: "xlsx", label: "Excel (XLSX)"},
                      ] as Array<{value: StatsReportFormat; label: string}>
                    ).map(opt => (
                      <label
                        key={opt.value}
                        className={`calStatsFormatOpt${reportFormat === opt.value ? " active" : ""}`}
                      >
                        <input
                          type="radio"
                          name="calStatsReportFormat"
                          value={opt.value}
                          checked={reportFormat === opt.value}
                          onChange={() => setReportFormat(opt.value)}
                        />
                        <span>{opt.label}</span>
                      </label>
                    ))}
                  </div>
                </div>
              </div>

              <div className="calStatsReportCol">
                <div className="calStatsField">
                  <span>Sezioni da includere nel report</span>
                  <div className="calStatsSectionsChecks">
                    {(
                      [
                        {key: "kpi", label: "KPI sintetici"},
                        {key: "monthly_charts", label: "Distribuzioni mensili e giorni della settimana"},
                        {key: "by_space", label: "Tabella riepilogativa per spazio / sala"},
                        {key: "by_category", label: "Tabella per tipologia, inquadramento e visibilità"},
                        {key: "event_list", label: "Elenco dettagliato degli eventi filtrati"},
                      ] as Array<{key: keyof StatsReportSections; label: string}>
                    ).map(sec => (
                      <label key={sec.key} className="calStatsCheckRow">
                        <input
                          type="checkbox"
                          checked={reportSections[sec.key]}
                          onChange={() =>
                            setReportSections(prev => ({
                              ...prev,
                              [sec.key]: !prev[sec.key],
                            }))
                          }
                        />
                        <span>{sec.label}</span>
                      </label>
                    ))}
                  </div>
                </div>
              </div>
            </div>

            <div className="calStatsReportFooter">
              <small>
                Periodo incluso: <strong>{filterDesc.periodLabel}</strong>
                {filterDesc.criteriaText ? ` · ${filterDesc.criteriaText}` : ""}
              </small>
              <button
                type="button"
                className="btn primary"
                disabled={generating || selectedSectionsCount === 0}
                onClick={() => void handleGenerateReport()}
              >
                {generating ? "Generazione report…" : `Genera report ${reportFormat.toUpperCase()}`}
              </button>
            </div>
          </section>
        </>
      )}
    </div>
  );
}
