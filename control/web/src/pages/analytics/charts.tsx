import type { RefObject } from "react";
import type { AnalyticsBurndownPoint, AnalyticsHeatmapCell, AnalyticsTrendPoint } from "./api";

const DAY_LABELS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"] as const;

export function TrendChart({
  points,
  selectedDate,
  onSelectDate,
  svgRef,
}: {
  points: AnalyticsTrendPoint[];
  selectedDate: string | null;
  onSelectDate: (date: string) => void;
  svgRef: RefObject<SVGSVGElement | null>;
}) {
  const width = 760;
  const height = 240;
  const padLeft = 44;
  const padRight = 46;
  const padTop = 20;
  const padBottom = 34;
  const innerW = width - padLeft - padRight;
  const innerH = height - padTop - padBottom;

  const maxInv = Math.max(10, ...points.map((p) => p.investigations));
  const maxMttr = Math.max(15, ...points.map((p) => p.mttr_minutes));
  const stepX = points.length > 1 ? innerW / (points.length - 1) : innerW;
  const barWidth = Math.max(10, Math.min(28, (innerW / Math.max(points.length, 1)) * 0.45));

  const xOf = (idx: number) => padLeft + (points.length === 1 ? innerW / 2 : idx * stepX);
  const yInv = (val: number) => padTop + innerH - (val / maxInv) * innerH;
  const yMttr = (val: number) => padTop + innerH - (val / maxMttr) * innerH;

  const mttrPath = points
    .map((point, idx) => `${idx === 0 ? "M" : "L"} ${xOf(idx).toFixed(1)} ${yMttr(point.mttr_minutes).toFixed(1)}`)
    .join(" ");

  return (
    <div className="analytics-chart-wrap">
      <svg
        ref={svgRef}
        className="analytics-svg"
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label="Investigation volume and median MTTR trend chart"
      >
        {[0, 0.25, 0.5, 0.75, 1].map((ratio) => {
          const y = padTop + innerH * (1 - ratio);
          return (
            <g key={ratio}>
              <line x1={padLeft} y1={y} x2={width - padRight} y2={y} className="analytics-grid-line" />
              <text x={padLeft - 8} y={y + 4} textAnchor="end" className="analytics-axis-label">
                {Math.round(maxInv * ratio)}
              </text>
              <text x={width - padRight + 8} y={y + 4} textAnchor="start" className="analytics-axis-label">
                {`${Math.round(maxMttr * ratio)}m`}
              </text>
            </g>
          );
        })}

        {points.map((point, idx) => {
          const x = xOf(idx);
          const barH = Math.max(2, padTop + innerH - yInv(point.investigations));
          const autoH = Math.max(2, padTop + innerH - yInv(point.auto_resolved));
          const isSelected = selectedDate === point.date;
          return (
            <g
              key={point.date}
              className={`analytics-trend-group ${isSelected ? "is-selected" : ""}`}
              onClick={() => onSelectDate(point.date)}
              role="button"
              tabIndex={0}
              aria-label={`${point.label}: ${point.investigations} investigations, ${point.auto_resolved} auto-resolved, ${point.mttr_minutes}m MTTR`}
              onKeyDown={(event) => {
                if (event.key === "Enter" || event.key === " ") {
                  event.preventDefault();
                  onSelectDate(point.date);
                }
              }}
            >
              <rect
                x={x - barWidth / 2}
                y={yInv(point.investigations)}
                width={barWidth}
                height={barH}
                rx={3}
                className="analytics-bar-total"
              />
              <rect
                x={x - barWidth / 2}
                y={yInv(point.auto_resolved)}
                width={barWidth}
                height={autoH}
                rx={3}
                className="analytics-bar-auto"
              />
              {(idx % Math.max(1, Math.ceil(points.length / 7)) === 0 || idx === points.length - 1) && (
                <text x={x} y={height - 10} textAnchor="middle" className="analytics-axis-label">
                  {point.label}
                </text>
              )}
            </g>
          );
        })}

        <path d={mttrPath} className="analytics-mttr-line" />

        {points.map((point, idx) => {
          const isSelected = selectedDate === point.date;
          return (
            <circle
              key={`dot-${point.date}`}
              cx={xOf(idx)}
              cy={yMttr(point.mttr_minutes)}
              r={isSelected ? 5.5 : 3.5}
              className={`analytics-mttr-dot ${isSelected ? "is-selected" : ""}`}
              onClick={() => onSelectDate(point.date)}
            >
              <title>{`${point.label}: ${point.mttr_minutes}m MTTR · ${point.investigations} investigations`}</title>
            </circle>
          );
        })}
      </svg>

      <div className="analytics-legend">
        <span>
          <i className="analytics-swatch analytics-swatch-total" /> Total investigations
        </span>
        <span>
          <i className="analytics-swatch analytics-swatch-auto" /> Auto-resolved
        </span>
        <span>
          <i className="analytics-swatch analytics-swatch-mttr" /> Median MTTR (min)
        </span>
      </div>
    </div>
  );
}

export function ActivityHeatmap({
  cells,
  selectedDay,
  onSelectDay,
}: {
  cells: AnalyticsHeatmapCell[];
  selectedDay: number | null;
  onSelectDay: (day: number, hour: number) => void;
}) {
  const maxCount = Math.max(1, ...cells.map((c) => c.count));
  const cellMap = new Map<string, number>();
  for (const cell of cells) {
    cellMap.set(`${cell.day}-${cell.hour}`, cell.count);
  }

  const levelOf = (count: number) => {
    if (count === 0) return 0;
    const ratio = count / maxCount;
    if (ratio < 0.25) return 1;
    if (ratio < 0.5) return 2;
    if (ratio < 0.75) return 3;
    return 4;
  };

  return (
    <div className="analytics-heatmap-wrap" role="region" aria-label="7 by 24 investigation activity heatmap">
      <div className="analytics-heatmap-hours" aria-hidden="true">
        <span />
        {Array.from({ length: 24 }, (_, hour) => (
          <span key={hour} className="analytics-heatmap-hour">
            {hour % 4 === 0 ? `${String(hour).padStart(2, "0")}` : ""}
          </span>
        ))}
      </div>
      <div className="analytics-heatmap-grid">
        {DAY_LABELS.map((dayLabel, dayIdx) => (
          <div
            key={dayLabel}
            className={`analytics-heatmap-row ${selectedDay === dayIdx ? "is-selected-row" : ""}`}
          >
            <button
              type="button"
              className="analytics-heatmap-day"
              onClick={() => onSelectDay(dayIdx, 12)}
              title={`Filter drill-down to ${dayLabel}`}
            >
              {dayLabel}
            </button>
            {Array.from({ length: 24 }, (_, hour) => {
              const count = cellMap.get(`${dayIdx}-${hour}`) ?? 0;
              const lvl = levelOf(count);
              return (
                <button
                  key={`${dayIdx}-${hour}`}
                  type="button"
                  className={`analytics-heatmap-cell analytics-heat-${lvl}`}
                  aria-label={`${dayLabel} ${String(hour).padStart(2, "0")}:00 UTC — ${count} investigations`}
                  title={`${dayLabel} ${String(hour).padStart(2, "0")}:00 UTC: ${count} investigations`}
                  onClick={() => onSelectDay(dayIdx, hour)}
                />
              );
            })}
          </div>
        ))}
      </div>
      <div className="analytics-heatmap-scale" aria-hidden="true">
        <span className="muted">Less</span>
        {[0, 1, 2, 3, 4].map((lvl) => (
          <span key={lvl} className={`analytics-heatmap-cell analytics-heat-${lvl}`} />
        ))}
        <span className="muted">More (UTC hours)</span>
      </div>
    </div>
  );
}

export function BurndownChart({
  points,
  allowance,
}: {
  points: AnalyticsBurndownPoint[];
  allowance: number;
}) {
  const width = 460;
  const height = 180;
  const padLeft = 48;
  const padRight = 18;
  const padTop = 16;
  const padBottom = 28;
  const innerW = width - padLeft - padRight;
  const innerH = height - padTop - padBottom;

  const xOf = (idx: number) => padLeft + (points.length > 1 ? (idx / (points.length - 1)) * innerW : innerW / 2);
  const yOf = (credits: number) => padTop + innerH - (Math.max(0, credits) / Math.max(1, allowance)) * innerH;

  const idealPath = points
    .map((p, idx) => `${idx === 0 ? "M" : "L"} ${xOf(idx).toFixed(1)} ${yOf(p.ideal_credits).toFixed(1)}`)
    .join(" ");

  const actualPoints = points.filter((p) => p.projected_credits === null || p.day === 21);
  const actualPath = actualPoints
    .map((p) => {
      const idx = points.indexOf(p);
      return `${idx === 0 ? "M" : "L"} ${xOf(idx).toFixed(1)} ${yOf(p.remaining_credits).toFixed(1)}`;
    })
    .join(" ");

  const projectedPoints = points.filter((p) => p.projected_credits !== null);
  const projectedPath = projectedPoints
    .map((p, i) => {
      const idx = points.indexOf(p);
      return `${i === 0 ? "M" : "L"} ${xOf(idx).toFixed(1)} ${yOf(p.projected_credits ?? 0).toFixed(1)}`;
    })
    .join(" ");

  return (
    <div className="analytics-chart-wrap">
      <svg
        className="analytics-svg"
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label="Monthly credit burndown chart"
      >
        {[0, 0.5, 1].map((ratio) => {
          const y = padTop + innerH * (1 - ratio);
          return (
            <g key={ratio}>
              <line x1={padLeft} y1={y} x2={width - padRight} y2={y} className="analytics-grid-line" />
              <text x={padLeft - 6} y={y + 4} textAnchor="end" className="analytics-axis-label">
                {`${Math.round((allowance * ratio) / 1000)}k`}
              </text>
            </g>
          );
        })}

        <path d={idealPath} className="analytics-burndown-ideal" />
        <path d={actualPath} className="analytics-burndown-actual" />
        {projectedPath && <path d={projectedPath} className="analytics-burndown-projected" />}

        {points.map((point, idx) => (
          <text key={point.day} x={xOf(idx)} y={height - 8} textAnchor="middle" className="analytics-axis-label">
            {idx % 2 === 0 || idx === points.length - 1 ? point.label : ""}
          </text>
        ))}
      </svg>
      <div className="analytics-legend">
        <span>
          <i className="analytics-swatch analytics-swatch-auto" /> Remaining credits
        </span>
        <span>
          <i className="analytics-swatch analytics-swatch-ideal" /> Target pace
        </span>
        <span>
          <i className="analytics-swatch analytics-swatch-mttr" /> Projected EOM
        </span>
      </div>
    </div>
  );
}
