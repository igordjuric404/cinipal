import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, Outlet, useParams } from "react-router";
import { ApiError } from "../../api/client";
import { getCitation } from "../../api/investigations";
import type { PageModule } from "../../app/pages";
import { useFormatTime, useTimePreferences } from "../../app/time";
import { PageHeader } from "../../ui/PageHeader";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import type { CitationLogLine, CitationSeriesPoint, EnrichedCitation } from "../investigations/types";
import "./citations.css";

function PrometheusSparkline({
  series,
  unit,
  threshold,
}: {
  series: CitationSeriesPoint[];
  unit?: string;
  threshold?: number;
}) {
  const { formatShortTime } = useTimePreferences();
  const width = 680;
  const height = 190;
  const padLeft = 42;
  const padRight = 18;
  const padTop = 16;
  const padBottom = 28;
  const values = series.map((p) => p.value);
  const maxVal = Math.max(...values, threshold ?? 0, 1);
  const minVal = Math.min(...values, 0);
  const span = Math.max(1, maxVal - minVal);
  const plotW = width - padLeft - padRight;
  const plotH = height - padTop - padBottom;

  const coords = series.map((pt, idx) => {
    const x = padLeft + (series.length > 1 ? (idx / (series.length - 1)) * plotW : plotW / 2);
    const y = padTop + plotH - ((pt.value - minVal) / span) * plotH;
    return { x, y, pt };
  });

  const linePoints = coords.map((c) => `${c.x.toFixed(1)},${c.y.toFixed(1)}`).join(" ");
  const areaPath =
    coords.length > 1
      ? `M ${coords[0]!.x.toFixed(1)} ${(padTop + plotH).toFixed(1)} ` +
        coords.map((c) => `L ${c.x.toFixed(1)} ${c.y.toFixed(1)}`).join(" ") +
        ` L ${coords[coords.length - 1]!.x.toFixed(1)} ${(padTop + plotH).toFixed(1)} Z`
      : "";

  const thresholdY =
    threshold !== undefined ? padTop + plotH - ((threshold - minVal) / span) * plotH : null;

  const latest = values[values.length - 1] ?? 0;
  const peak = Math.max(...values);

  return (
    <section className="cit-panel" aria-labelledby="heading-cit-chart">
      <div className="cit-panel-header">
        <h2 id="heading-cit-chart">Prometheus metric series</h2>
        <div className="cit-chart-stats muted">
          <span>
            Latest: <strong>{latest}{unit ? ` ${unit}` : ""}</strong>
          </span>
          <span>
            Peak: <strong>{peak}{unit ? ` ${unit}` : ""}</strong>
          </span>
          {threshold !== undefined && (
            <span className="cit-threshold-stat">
              SLA limit: {threshold}{unit ? ` ${unit}` : ""}
            </span>
          )}
        </div>
      </div>

      <svg
        className="cit-svg-chart"
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label={`Prometheus sparkline peaking at ${peak}${unit ? ` ${unit}` : ""}`}
      >
        <line x1={padLeft} y1={padTop} x2={padLeft} y2={padTop + plotH} className="cit-axis" />
        <line x1={padLeft} y1={padTop + plotH} x2={width - padRight} y2={padTop + plotH} className="cit-axis" />
        <text x={padLeft - 6} y={padTop + 4} textAnchor="end" className="cit-axis-label">
          {maxVal}
        </text>
        <text x={padLeft - 6} y={padTop + plotH} textAnchor="end" className="cit-axis-label">
          {minVal}
        </text>

        {thresholdY !== null && (
          <>
            <line
              x1={padLeft}
              y1={thresholdY}
              x2={width - padRight}
              y2={thresholdY}
              className="cit-threshold-line"
              strokeDasharray="5 4"
            />
            <text x={width - padRight} y={thresholdY - 5} textAnchor="end" className="cit-threshold-label">
              SLA {threshold}{unit ? ` ${unit}` : ""}
            </text>
          </>
        )}

        {areaPath && <path d={areaPath} className="cit-spark-area" />}
        <polyline fill="none" points={linePoints} className="cit-spark-line" />
        {coords.map((c, idx) => (
          <circle key={idx} cx={c.x} cy={c.y} r="3.5" className="cit-spark-dot">
            <title>
              {formatShortTime(c.pt.timestamp)}: {c.pt.value}
              {unit ? ` ${unit}` : ""}
            </title>
          </circle>
        ))}

        {coords.length > 0 && (
          <>
            <text x={padLeft} y={height - 6} textAnchor="start" className="cit-axis-label">
              {formatShortTime(coords[0]!.pt.timestamp)}
            </text>
            <text x={width - padRight} y={height - 6} textAnchor="end" className="cit-axis-label">
              {formatShortTime(coords[coords.length - 1]!.pt.timestamp)}
            </text>
          </>
        )}
      </svg>
    </section>
  );
}

function LokiLogsViewer({ lines }: { lines: CitationLogLine[] }) {
  const { formatShortTime } = useTimePreferences();
  const [levelFilter, setLevelFilter] = useState<"ALL" | "ERROR" | "WARN" | "INFO">("ALL");
  const visible = lines.filter((line) => levelFilter === "ALL" || line.level === levelFilter);

  return (
    <section className="cit-panel" aria-labelledby="heading-cit-logs">
      <div className="cit-panel-header">
        <h2 id="heading-cit-logs">
          Loki log lines <span className="cit-count">{visible.length}</span>
        </h2>
        <div className="cit-level-filter" role="group" aria-label="Filter log level">
          {(["ALL", "ERROR", "WARN", "INFO"] as const).map((lvl) => (
            <button
              key={lvl}
              type="button"
              className="button cit-sm-btn"
              aria-pressed={levelFilter === lvl}
              onClick={() => setLevelFilter(lvl)}
            >
              {lvl}
            </button>
          ))}
        </div>
      </div>

      <ol className="cit-log-list">
        {visible.map((line, idx) => (
          <li key={idx} className={`cit-log-row level-${line.level.toLowerCase()}`}>
            <time className="cit-log-time" dateTime={line.timestamp}>
              {formatShortTime(line.timestamp)}
            </time>
            <span className={`cit-log-level level-${line.level.toLowerCase()}`}>{line.level}</span>
            <span className="cit-log-pod">{line.pod}</span>
            <code className="cit-log-msg">{line.message}</code>
          </li>
        ))}
      </ol>
    </section>
  );
}

function CitationPage() {
  const { id, investigationId } = useParams<{ id: string; investigationId: string }>();
  const formatTime = useFormatTime();
  const [copied, setCopied] = useState(false);

  const query = useQuery({
    queryKey: ["citation", investigationId, id],
    queryFn: () => getCitation(id!, investigationId) as Promise<EnrichedCitation>,
    enabled: Boolean(id),
  });

  useEffect(() => {
    setCopied(false);
  }, [id]);

  useEffect(() => {
    if (query.data) {
      document.title = `Citation ${query.data.id} · Cinipal`;
      return () => {
        document.title = "Cinipal";
      };
    }
    return undefined;
  }, [query.data]);

  if (query.isPending) return <Loading label="Loading citation" />;

  if (query.isError) {
    if (query.error instanceof ApiError && query.error.status === 404) {
      return (
        <EmptyState title="Citation not found">
          This citation does not exist or you do not have access to it.{" "}
          <Link to="/investigations">Back to Investigations</Link>
        </EmptyState>
      );
    }
    return <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />;
  }

  const citation = query.data;

  const copyQuery = async () => {
    try {
      await navigator.clipboard?.writeText(citation.query);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };

  return (
    <div className="cit-page">
      <div>
        <Link to={`/investigations/${citation.investigation_id}`} className="cit-back-link">
          ← Back to investigation
        </Link>
      </div>

      <PageHeader
        title={citation.summary}
        actions={
          <div className="cit-header-actions">
            <span className="cit-badge">{citation.source}</span>
            {citation.external_url && (
              <a
                href={citation.external_url}
                target="_blank"
                rel="noopener noreferrer"
                className="button"
              >
                Open in {citation.source === "prometheus" ? "Prometheus" : "Loki"} Explore ↗
              </a>
            )}
          </div>
        }
      />

      {citation.series && citation.series.length > 0 && (
        <PrometheusSparkline
          series={citation.series}
          unit={citation.unit}
          threshold={citation.threshold}
        />
      )}

      {citation.log_lines && citation.log_lines.length > 0 && (
        <LokiLogsViewer lines={citation.log_lines} />
      )}

      <section className="cit-panel" aria-labelledby="heading-cit-query">
        <div className="cit-panel-header">
          <h2 id="heading-cit-query">Stored query</h2>
          <button type="button" className="button" onClick={() => void copyQuery()}>
            {copied ? "Copied" : "Copy query"}
          </button>
        </div>
        <pre className="cit-query">
          <code>{citation.query}</code>
        </pre>
      </section>

      <section className="cit-panel" aria-labelledby="heading-cit-meta">
        <h2 id="heading-cit-meta">Evidence metadata</h2>
        <dl className="cit-meta">
          <div>
            <dt>Result hash</dt>
            <dd>
              <code className="cit-mono">{citation.result_hash}</code>
            </dd>
          </div>
          <div>
            <dt>Source</dt>
            <dd>{citation.source}</dd>
          </div>
          {citation.service && (
            <div>
              <dt>Service</dt>
              <dd>{citation.service}</dd>
            </div>
          )}
          <div>
            <dt>Time range</dt>
            <dd>
              <time dateTime={citation.range_start}>{formatTime(citation.range_start)}</time>
              {" — "}
              <time dateTime={citation.range_end}>{formatTime(citation.range_end)}</time>
            </dd>
          </div>
          <div>
            <dt>Citation ID</dt>
            <dd>
              <code className="cit-mono">{citation.id}</code>
            </dd>
          </div>
          <div>
            <dt>Investigation</dt>
            <dd>
              <Link to={`/investigations/${citation.investigation_id}`}>{citation.investigation_id}</Link>
            </dd>
          </div>
        </dl>
      </section>
    </div>
  );
}

export const page: PageModule = {
  title: "Citation",
  path: "citations",
  navOrder: null,
  element: <Outlet />,
  children: [
    { path: ":investigationId/:id", element: <CitationPage /> },
    ...(__MOCK_API__ ? [{ path: ":id", element: <CitationPage /> }] : []),
  ],
};
