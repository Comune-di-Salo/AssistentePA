import * as React from "react";
import {
  formatPctIt,
  type CalendarStatsResult,
  type DimensionStatRow,
  type MonthlyPoint,
  type SpaceStatRow,
  type WeekdayStatRow,
} from "./calendarStats";

function EmptyChartBox({message}: {message: string}) {
  return (
    <div className="calStatsChartEmpty" role="status">
      <span>{message}</span>
    </div>
  );
}

/**
 * 1. Andamento mensile degli eventi (Barre o Linea con tooltip interattivo).
 */
export function MonthlyTrendChart({
  monthly,
  totalEvents,
}: {
  monthly: MonthlyPoint[];
  totalEvents: number;
}) {
  const [mode, setMode] = React.useState<"bar" | "line">("bar");
  const [hoveredIdx, setHoveredIdx] = React.useState<number | null>(null);

  const hasData = totalEvents > 0 && monthly.length > 0;
  const maxCount = Math.max(...monthly.map(m => m.count), 1);

  // Calcola tick interi puliti sull'asse Y
  const yStep = Math.max(1, Math.ceil(maxCount / 4));
  const yMax = yStep * 4;
  const yTicks = [0, yStep, yStep * 2, yStep * 3, yMax];

  const svgW = 760;
  const svgH = 240;
  const padL = 38;
  const padR = 16;
  const padT = 18;
  const padB = 42;
  const plotW = svgW - padL - padR;
  const plotH = svgH - padT - padB;

  const labelStep = monthly.length > 14 ? Math.ceil(monthly.length / 12) : 1;
  const hoveredPoint = hoveredIdx !== null ? monthly[hoveredIdx] || null : null;

  const pointCoords = monthly.map((m, idx) => {
    const stepW = plotW / Math.max(1, monthly.length);
    const cx = padL + stepW * idx + stepW * 0.5;
    const cy = padT + plotH - (m.count / yMax) * plotH;
    return {cx, cy, stepW};
  });

  const linePoints = pointCoords.map(p => `${p.cx.toFixed(1)},${p.cy.toFixed(1)}`).join(" ");
  const areaPoints =
    pointCoords.length > 0
      ? `${pointCoords[0].cx.toFixed(1)},${(padT + plotH).toFixed(1)} ${linePoints} ${pointCoords[pointCoords.length - 1].cx.toFixed(1)},${(padT + plotH).toFixed(1)}`
      : "";

  return (
    <section className="calStatsCard calStatsChartCard" aria-label="Andamento mensile degli eventi">
      <div className="calStatsCardHead">
        <div>
          <h3>Andamento mensile degli eventi</h3>
          <p>Distribuzione per mese utile per leggere la stagionalità e i mesi con presidio ANC.</p>
        </div>
        <div className="calStatsSegGroup" role="group" aria-label="Modalità grafico mensile">
          <button
            type="button"
            className={`calStatsSegBtn${mode === "bar" ? " active" : ""}`}
            aria-pressed={mode === "bar"}
            onClick={() => setMode("bar")}
          >
            Barre
          </button>
          <button
            type="button"
            className={`calStatsSegBtn${mode === "line" ? " active" : ""}`}
            aria-pressed={mode === "line"}
            onClick={() => setMode("line")}
          >
            Linea
          </button>
        </div>
      </div>

      {!hasData ? (
        <EmptyChartBox message="Nessun evento nel periodo filtrato per visualizzare l'andamento mensile." />
      ) : (
        <div className="calStatsSvgWrap">
          <svg
            viewBox={`0 0 ${svgW} ${svgH}`}
            className="calStatsSvg"
            role="img"
            aria-label={`Grafico andamento mensile su ${monthly.length} mesi`}
            onMouseLeave={() => setHoveredIdx(null)}
          >
            {yTicks.map(tick => {
              const ty = padT + plotH - (tick / yMax) * plotH;
              return (
                <g key={tick}>
                  <line
                    x1={padL}
                    x2={svgW - padR}
                    y1={ty}
                    y2={ty}
                    stroke="#e2ede8"
                    strokeDasharray={tick === 0 ? undefined : "3 3"}
                    strokeWidth="1"
                  />
                  <text
                    x={padL - 8}
                    y={ty + 4}
                    textAnchor="end"
                    fontSize="10.5"
                    fill="#5c766d"
                    fontWeight="700"
                  >
                    {tick}
                  </text>
                </g>
              );
            })}

            {mode === "line" && areaPoints && (
              <polygon points={areaPoints} fill="rgba(20, 123, 115, 0.14)" />
            )}

            {mode === "line" && pointCoords.length > 1 && (
              <polyline
                fill="none"
                stroke="#147b73"
                strokeWidth="2.6"
                strokeLinecap="round"
                strokeLinejoin="round"
                points={linePoints}
              />
            )}

            {monthly.map((m, idx) => {
              const {cx, cy, stepW} = pointCoords[idx];
              const barW = Math.min(34, Math.max(8, stepW * 0.56));
              const barH = (m.count / yMax) * plotH;
              const ancH = m.ancCount > 0 ? Math.max(3, (m.ancCount / yMax) * plotH) : 0;
              const isHovered = hoveredIdx === idx;
              const showLabel = idx % labelStep === 0 || idx === monthly.length - 1;

              return (
                <g
                  key={m.key}
                  className="calStatsInteractiveGroup"
                  tabIndex={0}
                  aria-label={`${m.label}: ${m.count} eventi (${formatPctIt(m.pct)}), ${m.ancCount} ANC`}
                  onMouseEnter={() => setHoveredIdx(idx)}
                  onFocus={() => setHoveredIdx(idx)}
                  onBlur={() => setHoveredIdx(null)}
                >
                  <rect
                    x={padL + stepW * idx}
                    y={padT}
                    width={stepW}
                    height={plotH}
                    fill={isHovered ? "rgba(20, 123, 115, 0.06)" : "transparent"}
                  />

                  {mode === "bar" ? (
                    <>
                      <rect
                        x={cx - barW * 0.5}
                        y={padT + plotH - barH}
                        width={barW}
                        height={Math.max(0, barH)}
                        rx={4}
                        fill={isHovered ? "#0e5d56" : "#147b73"}
                      />
                      {ancH > 0 && (
                        <rect
                          x={cx - barW * 0.5}
                          y={padT + plotH - Math.min(barH, ancH)}
                          width={barW}
                          height={Math.min(barH, ancH)}
                          rx={2}
                          fill="#1e3a8a"
                          opacity="0.88"
                        />
                      )}
                      {m.count > 0 && monthly.length <= 18 && (
                        <text
                          x={cx}
                          y={Math.max(12, padT + plotH - barH - 5)}
                          textAnchor="middle"
                          fontSize="10"
                          fontWeight="800"
                          fill="#1a372f"
                        >
                          {m.count}
                        </text>
                      )}
                    </>
                  ) : (
                    <>
                      <circle
                        cx={cx}
                        cy={cy}
                        r={isHovered ? 6 : 4.2}
                        fill={isHovered ? "#1e3a8a" : "#147b73"}
                        stroke="#ffffff"
                        strokeWidth="2"
                      />
                      {m.count > 0 && (isHovered || monthly.length <= 16) && (
                        <text
                          x={cx}
                          y={Math.max(12, cy - 8)}
                          textAnchor="middle"
                          fontSize="10"
                          fontWeight="800"
                          fill="#1a372f"
                        >
                          {m.count}
                        </text>
                      )}
                    </>
                  )}

                  {showLabel && (
                    <text
                      x={cx}
                      y={padT + plotH + 17}
                      textAnchor="middle"
                      fontSize="10"
                      fontWeight={isHovered ? "800" : "600"}
                      fill={isHovered ? "#0f5c4e" : "#567067"}
                    >
                      {m.shortLabel}
                    </text>
                  )}
                </g>
              );
            })}
          </svg>

          <div className="calStatsChartFoot">
            <div className="calStatsLegendInline">
              <span>
                <i className="calStatsSwatch" style={{background: "#147b73"}} /> Totale eventi
              </span>
              {mode === "bar" && (
                <span>
                  <i className="calStatsSwatch" style={{background: "#1e3a8a"}} /> Di cui con presidio ANC
                </span>
              )}
            </div>
            {hoveredPoint ? (
              <div className="calStatsHoverReadout" role="status">
                <strong>{hoveredPoint.label}</strong>: {hoveredPoint.count}{" "}
                {hoveredPoint.count === 1 ? "evento" : "eventi"} ({formatPctIt(hoveredPoint.pct)})
                {hoveredPoint.ancCount > 0 ? ` · ${hoveredPoint.ancCount} ANC` : ""}
              </div>
            ) : (
              <span className="calStatsHintSmall">Passa sul grafico per i dettagli mensili</span>
            )}
          </div>
        </div>
      )}
    </section>
  );
}

/**
 * 2. Distribuzione per Spazio / Sala (barre orizzontali ordinate).
 */
export function SpaceDistributionChart({
  bySpace,
  totalEvents,
}: {
  bySpace: SpaceStatRow[];
  totalEvents: number;
}) {
  const [showAll, setShowAll] = React.useState(false);
  const [hoveredName, setHoveredName] = React.useState<string | null>(null);

  const hasData = totalEvents > 0 && bySpace.length > 0;
  const maxCount = Math.max(...bySpace.map(s => s.count), 1);
  const visibleRows = showAll ? bySpace : bySpace.slice(0, 10);
  const hoveredRow = hoveredName ? bySpace.find(s => s.name === hoveredName) || null : null;

  return (
    <section className="calStatsCard calStatsChartCard" aria-label="Distribuzione per Spazio o Sala">
      <div className="calStatsCardHead">
        <div>
          <h3>Distribuzione per Spazio / Sala</h3>
          <p>Classifica degli spazi ordinata per numero di eventi (inclusa Biblioteca Aula Corsi).</p>
        </div>
        {bySpace.length > 10 && (
          <button
            type="button"
            className="btn light small"
            onClick={() => setShowAll(prev => !prev)}
          >
            {showAll ? "Mostra top 10" : `Mostra tutti (${bySpace.length})`}
          </button>
        )}
      </div>

      {!hasData ? (
        <EmptyChartBox message="Nessuno spazio utilizzato per i filtri selezionati." />
      ) : (
        <div className="calStatsHorizList" onMouseLeave={() => setHoveredName(null)}>
          {visibleRows.map(sp => {
            const widthPct = Math.max(4, Math.round((sp.count / maxCount) * 100));
            const isHovered = hoveredName === sp.name;
            return (
              <div
                key={sp.name}
                className={`calStatsHorizRow${isHovered ? " hovered" : ""}`}
                tabIndex={0}
                onMouseEnter={() => setHoveredName(sp.name)}
                onFocus={() => setHoveredName(sp.name)}
                onBlur={() => setHoveredName(null)}
              >
                <div className="calStatsHorizLabel" title={sp.name}>
                  <span className="calStatsSwatch" style={{background: sp.color}} />
                  <span className="calStatsHorizName">{sp.name}</span>
                </div>
                <div className="calStatsHorizTrack" aria-hidden="true">
                  <div
                    className="calStatsHorizFill"
                    style={{
                      width: `${widthPct}%`,
                      background: sp.color || "#147b73",
                    }}
                  />
                </div>
                <div className="calStatsHorizVal">
                  <strong>{sp.count}</strong>
                  <span>{formatPctIt(sp.pct)}</span>
                </div>
              </div>
            );
          })}

          <div className="calStatsChartFoot">
            {hoveredRow ? (
              <div className="calStatsHoverReadout" role="status">
                <strong>{hoveredRow.name}</strong>: {hoveredRow.count} eventi (
                {formatPctIt(hoveredRow.pct)}) · Confermati: {hoveredRow.confirmedCount} · ANC:{" "}
                {hoveredRow.ancCount}
              </div>
            ) : (
              <span className="calStatsHintSmall">
                {bySpace.length} {bySpace.length === 1 ? "spazio attivo" : "spazi attivi"} nel periodo
              </span>
            )}
          </div>
        </div>
      )}
    </section>
  );
}

/**
 * 3. Ripartizione per Tipologia / Inquadramento e Visibilità (Donut SVG + barra Visibilità/ANC).
 */
export function BreakdownDonutChart({
  stats,
}: {
  stats: CalendarStatsResult;
}) {
  const [tab, setTab] = React.useState<"category" | "nature" | "visibility">("category");
  const [hoveredKey, setHoveredKey] = React.useState<string | null>(null);

  const items: Array<{key: string; label: string; color: string; count: number; pct: number}> =
    React.useMemo(() => {
      if (tab === "category") {
        return stats.byCategory.map(c => ({
          key: c.key,
          label: c.label,
          color: c.color,
          count: c.count,
          pct: c.pct,
        }));
      }
      if (tab === "nature") {
        return stats.byNature.map((n: DimensionStatRow) => ({
          key: n.key,
          label: n.label,
          color: n.color,
          count: n.count,
          pct: n.pct,
        }));
      }
      return stats.byVisibility
        .filter(v => v.count > 0 || stats.totalEvents === 0)
        .map(v => ({
          key: v.key,
          label: v.label,
          color: v.color,
          count: v.count,
          pct: v.pct,
        }));
    }, [stats.byCategory, stats.byNature, stats.byVisibility, stats.totalEvents, tab]);

  const total = stats.totalEvents;
  const activeItem =
    (hoveredKey ? items.find(i => i.key === hoveredKey) : null) || items[0] || null;

  const radius = 58;
  const strokeW = 24;
  const circumference = 2 * Math.PI * radius;

  let cumulativeOffset = 0;
  const segments = items
    .filter(item => item.count > 0)
    .map(item => {
      const frac = total > 0 ? item.count / total : 0;
      const dashLen = frac * circumference;
      const dashOffset = -cumulativeOffset;
      cumulativeOffset += dashLen;
      return {...item, dashLen, dashOffset};
    });

  return (
    <section
      className="calStatsCard calStatsChartCard"
      aria-label="Ripartizione per Tipologia, Inquadramento e Visibilità"
    >
      <div className="calStatsCardHead">
        <div>
          <h3>Tipologia, Inquadramento e Visibilità</h3>
          <p>Passa sugli spicchi per leggere valori e percentuali sul totale filtrato.</p>
        </div>
        <div className="calStatsSegGroup" role="tablist" aria-label="Dimensione ripartizione">
          <button
            type="button"
            role="tab"
            aria-selected={tab === "category"}
            className={`calStatsSegBtn${tab === "category" ? " active" : ""}`}
            onClick={() => {
              setTab("category");
              setHoveredKey(null);
            }}
          >
            Tipologia
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "nature"}
            className={`calStatsSegBtn${tab === "nature" ? " active" : ""}`}
            onClick={() => {
              setTab("nature");
              setHoveredKey(null);
            }}
          >
            Inquadramento
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "visibility"}
            className={`calStatsSegBtn${tab === "visibility" ? " active" : ""}`}
            onClick={() => {
              setTab("visibility");
              setHoveredKey(null);
            }}
          >
            Visibilità
          </button>
        </div>
      </div>

      {total === 0 ? (
        <EmptyChartBox message="Nessun evento disponibile per calcolare la ripartizione." />
      ) : (
        <div className="calStatsDonutLayout">
          <div className="calStatsDonutRow">
            <div className="calStatsDonutBox" onMouseLeave={() => setHoveredKey(null)}>
              <svg viewBox="0 0 180 180" className="calStatsDonutSvg" role="img" aria-label="Grafico a ciambella">
                <circle
                  cx="90"
                  cy="90"
                  r={radius}
                  fill="none"
                  stroke="#eef5f2"
                  strokeWidth={strokeW}
                />
                <g transform="rotate(-90 90 90)">
                  {segments.map(seg => {
                    const isHovered = hoveredKey === seg.key;
                    return (
                      <circle
                        key={seg.key}
                        cx="90"
                        cy="90"
                        r={radius}
                        fill="none"
                        stroke={seg.color}
                        strokeWidth={isHovered ? strokeW + 5 : strokeW}
                        strokeDasharray={`${seg.dashLen} ${circumference}`}
                        strokeDashoffset={seg.dashOffset}
                        className="calStatsDonutSlice"
                        tabIndex={0}
                        aria-label={`${seg.label}: ${seg.count} eventi (${formatPctIt(seg.pct)})`}
                        onMouseEnter={() => setHoveredKey(seg.key)}
                        onFocus={() => setHoveredKey(seg.key)}
                        onBlur={() => setHoveredKey(null)}
                      />
                    );
                  })}
                </g>
                <text x="90" y="84" textAnchor="middle" fontSize="20" fontWeight="800" fill="#18382f">
                  {activeItem ? activeItem.count : total}
                </text>
                <text x="90" y="102" textAnchor="middle" fontSize="11" fontWeight="700" fill="#547066">
                  {activeItem ? formatPctIt(activeItem.pct) : "100%"}
                </text>
              </svg>
              {activeItem && (
                <div className="calStatsDonutCenterNote" title={activeItem.label}>
                  {activeItem.label}
                </div>
              )}
            </div>

            <div className="calStatsDonutLegend" onMouseLeave={() => setHoveredKey(null)}>
              {items.map(item => {
                const isHovered = hoveredKey === item.key;
                return (
                  <div
                    key={item.key}
                    className={`calStatsLegendRow${isHovered ? " hovered" : ""}`}
                    onMouseEnter={() => setHoveredKey(item.key)}
                  >
                    <span className="calStatsSwatch" style={{background: item.color}} />
                    <span className="calStatsLegendName">{item.label}</span>
                    <strong className="calStatsLegendCount">{item.count}</strong>
                    <span className="calStatsLegendPct">{formatPctIt(item.pct)}</span>
                  </div>
                );
              })}
            </div>
          </div>

          <div className="calStatsVisStrip" aria-label="Riepilogo Visibilità e Presidio ANC">
            <div className="calStatsVisHeader">
              <span>
                Pubblico: <strong>{stats.publicCount}</strong> ({formatPctIt(stats.publicPct)})
              </span>
              <span>
                Uso interno: <strong>{stats.internalCount}</strong> ({formatPctIt(stats.internalPct)})
              </span>
              <span className="calStatsAncPill">
                Presidio ANC: <strong>{stats.ancCount}</strong> ({formatPctIt(stats.ancPct)})
              </span>
            </div>
            <div className="calStatsStackedBar" role="img" aria-label={`Pubblico ${formatPctIt(stats.publicPct)}, Uso interno ${formatPctIt(stats.internalPct)}`}>
              {stats.publicCount > 0 && (
                <div
                  className="calStatsStackedSeg public"
                  style={{width: `${Math.max(4, stats.publicPct)}%`}}
                  title={`Pubblico: ${stats.publicCount} (${formatPctIt(stats.publicPct)})`}
                />
              )}
              {stats.internalCount > 0 && (
                <div
                  className="calStatsStackedSeg internal"
                  style={{width: `${Math.max(4, stats.internalPct)}%`}}
                  title={`Uso interno: ${stats.internalCount} (${formatPctIt(stats.internalPct)})`}
                />
              )}
            </div>
          </div>
        </div>
      )}
    </section>
  );
}

/**
 * 4. Mappa / Classifica di utilizzo per giorno della settimana (Lunedì–Domenica).
 */
export function WeekdayUsageChart({
  weekdays,
  totalEvents,
}: {
  weekdays: WeekdayStatRow[];
  totalEvents: number;
}) {
  const [hoveredDay, setHoveredDay] = React.useState<WeekdayStatRow | null>(null);
  const maxCount = Math.max(...weekdays.map(w => w.count), 1);
  const peakDays = weekdays.filter(w => w.isPeak);
  const peakLabel =
    peakDays.length > 0 ? peakDays.map(w => w.label).join(", ") : "Nessun picco";

  return (
    <section
      className="calStatsCard calStatsChartCard"
      aria-label="Utilizzo per giorno della settimana"
    >
      <div className="calStatsCardHead">
        <div>
          <h3>Utilizzo per giorno della settimana (Lunedì–Domenica)</h3>
          <p>Evidenzia i picchi organizzativi settimanali e la distribuzione degli eventi ANC.</p>
        </div>
        {totalEvents > 0 && peakDays.length > 0 && (
          <span className="calStatsPeakBadge">
            Picco: <strong>{peakLabel}</strong> ({peakDays[0].count})
          </span>
        )}
      </div>

      {totalEvents === 0 ? (
        <EmptyChartBox message="Nessun evento nel periodo per calcolare i picchi settimanali." />
      ) : (
        <>
          <div className="calStatsWeekGrid" onMouseLeave={() => setHoveredDay(null)}>
            {weekdays.map(wd => {
              const intensity = wd.count > 0 ? 0.18 + 0.72 * (wd.count / maxCount) : 0.04;
              const barPct = wd.count > 0 ? Math.max(8, Math.round((wd.count / maxCount) * 100)) : 0;
              return (
                <div
                  key={wd.index}
                  className={`calStatsWeekCell${wd.isPeak ? " peak" : ""}`}
                  style={{
                    background:
                      wd.count > 0
                        ? `rgba(20, 123, 115, ${intensity.toFixed(2)})`
                        : "#f6faf8",
                    color: intensity > 0.55 ? "#ffffff" : "#18382f",
                  }}
                  tabIndex={0}
                  onMouseEnter={() => setHoveredDay(wd)}
                  onFocus={() => setHoveredDay(wd)}
                  onBlur={() => setHoveredDay(null)}
                >
                  <div className="calStatsWeekTop">
                    <span className="calStatsWeekShort">{wd.shortLabel}</span>
                    {wd.isPeak && <span className="calStatsWeekPeakTag">Picco</span>}
                  </div>
                  <strong className="calStatsWeekCount">{wd.count}</strong>
                  <span className="calStatsWeekPct">{formatPctIt(wd.pct)}</span>
                  <div className="calStatsWeekMiniTrack" aria-hidden="true">
                    <div className="calStatsWeekMiniFill" style={{width: `${barPct}%`}} />
                  </div>
                  <small className="calStatsWeekAnc">ANC: {wd.ancCount}</small>
                </div>
              );
            })}
          </div>

          <div className="calStatsChartFoot">
            {hoveredDay ? (
              <div className="calStatsHoverReadout" role="status">
                <strong>{hoveredDay.label}</strong>: {hoveredDay.count} eventi (
                {formatPctIt(hoveredDay.pct)}) · Con presidio ANC: {hoveredDay.ancCount}
              </div>
            ) : (
              <span className="calStatsHintSmall">
                Calcolato sul giorno di inizio di ciascun evento filtrato
              </span>
            )}
          </div>
        </>
      )}
    </section>
  );
}
