import type { EnrichedInvestigation } from "./types";

export interface DayBucket {
  key: string; // YYYY-MM-DD
  label: string;
  total: number;
  critical: number;
  warning: number;
  info: number;
}

export function isoDayKey(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "unknown";
  return d.toISOString().slice(0, 10);
}

export function formatDayHeading(dayKey: string): string {
  const today = isoDayKey(new Date().toISOString());
  const yesterday = isoDayKey(new Date(Date.now() - 86_400_000).toISOString());
  if (dayKey === today) return "Today";
  if (dayKey === yesterday) return "Yesterday";
  const d = new Date(`${dayKey}T00:00:00Z`);
  if (Number.isNaN(d.getTime())) return dayKey;
  return d.toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });
}

export function buildDayBuckets(rows: EnrichedInvestigation[], maxBuckets = 14): DayBucket[] {
  const map = new Map<string, DayBucket>();
  for (const row of rows) {
    const key = isoDayKey(row.created_at);
    let bucket = map.get(key);
    if (!bucket) {
      const d = new Date(`${key}T00:00:00Z`);
      const label = Number.isNaN(d.getTime())
        ? key
        : d.toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" });
      bucket = { key, label, total: 0, critical: 0, warning: 0, info: 0 };
      map.set(key, bucket);
    }
    bucket.total += 1;
    if (row.severity === "critical") bucket.critical += 1;
    else if (row.severity === "info") bucket.info += 1;
    else bucket.warning += 1;
  }
  return [...map.values()].sort((a, b) => a.key.localeCompare(b.key)).slice(-maxBuckets);
}

function escapeCsv(value: string | number | null | undefined): string {
  const s = value == null ? "" : String(value);
  if (/[",\n\r]/.test(s)) {
    return `"${s.replace(/"/g, '""')}"`;
  }
  return s;
}

export function buildInvestigationsCsv(rows: EnrichedInvestigation[]): string {
  const headers = [
    "id",
    "title",
    "service",
    "status",
    "severity",
    "depth_mode",
    "source",
    "started_by",
    "created_at",
    "namespace",
    "cluster",
    "rule_id",
  ];
  const lines = [headers.join(",")];
  for (const row of rows) {
    lines.push(
      [
        row.id,
        row.title,
        row.service ?? "",
        row.status,
        row.severity ?? "",
        row.depth_mode ?? "default",
        row.source,
        row.started_by?.email ?? (row.source === "worker" ? "Worker" : ""),
        row.created_at,
        row.alert_labels?.namespace ?? "",
        row.alert_labels?.cluster ?? "",
        row.alert_labels?.rule_id ?? "",
      ]
        .map(escapeCsv)
        .join(","),
    );
  }
  return lines.join("\n");
}

export function downloadCsv(filename: string, csv: string): void {
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}

export function InvestigationsChart({
  rows,
  selectedDay,
  onSelectDay,
}: {
  rows: EnrichedInvestigation[];
  selectedDay: string | null;
  onSelectDay: (dayKey: string | null) => void;
}) {
  const buckets = buildDayBuckets(rows);
  if (buckets.length === 0) return null;
  const maxTotal = Math.max(1, ...buckets.map((b) => b.total));

  return (
    <section className="inv-panel inv-chart-panel" aria-label="Investigations over time">
      <div className="inv-panel-header">
        <div>
          <h2>Investigations over time</h2>
          <p className="muted inv-panel-hint">
            Click a bar to filter by day{selectedDay ? ` · Filtered to ${formatDayHeading(selectedDay)}` : ""}.
          </p>
        </div>
        {selectedDay && (
          <button type="button" className="button" onClick={() => onSelectDay(null)}>
            Clear day filter
          </button>
        )}
      </div>

      <div className="inv-bar-chart" role="group" aria-label="Daily investigation counts">
        {buckets.map((bucket) => {
          const heightPct = Math.max(16, Math.round((bucket.total / maxTotal) * 100));
          const active = selectedDay === bucket.key;
          return (
            <button
              key={bucket.key}
              type="button"
              className={`inv-bar-col${active ? " active" : ""}`}
              aria-pressed={active}
              aria-label={`${bucket.label}: ${bucket.total} ${bucket.total === 1 ? "investigation" : "investigations"}`}
              onClick={() => onSelectDay(active ? null : bucket.key)}
            >
              <span className="inv-bar-count">{bucket.total}</span>
              <span className="inv-bar-track">
                <span className="inv-bar-fill" style={{ height: `${heightPct}%` }}>
                  {bucket.critical > 0 && (
                    <span
                      className="inv-bar-seg seg-critical"
                      style={{ flex: bucket.critical }}
                      title={`${bucket.critical} critical`}
                    />
                  )}
                  {bucket.warning > 0 && (
                    <span
                      className="inv-bar-seg seg-warning"
                      style={{ flex: bucket.warning }}
                      title={`${bucket.warning} warning`}
                    />
                  )}
                  {bucket.info > 0 && (
                    <span
                      className="inv-bar-seg seg-info"
                      style={{ flex: bucket.info }}
                      title={`${bucket.info} info`}
                    />
                  )}
                </span>
              </span>
              <span className="inv-bar-label">{bucket.label}</span>
            </button>
          );
        })}
      </div>
    </section>
  );
}
