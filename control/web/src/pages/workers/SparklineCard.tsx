import type { WorkerSparkline } from "./api";

export function SparklineCard({ metric }: { metric: WorkerSparkline }) {
  const width = 180;
  const height = 42;
  const pad = 4;
  const min = Math.min(...metric.points);
  const max = Math.max(...metric.points);
  const span = max - min || 1;
  const coords = metric.points.map((value, idx) => {
    const x = pad + (idx / Math.max(1, metric.points.length - 1)) * (width - pad * 2);
    const y = height - pad - ((value - min) / span) * (height - pad * 2);
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  });
  const polyline = coords.join(" ");
  const last = coords[coords.length - 1]?.split(",") ?? ["0", "0"];

  return (
    <div className={`wrk-spark-card wrk-spark-${metric.status}`}>
      <div className="wrk-spark-head">
        <span className="wrk-spark-label">{metric.label}</span>
        <span className={`wrk-spark-status wrk-spark-status-${metric.status}`}>
          {metric.status === "critical" ? "Critical" : metric.status === "warn" ? "Elevated" : "Healthy"}
        </span>
      </div>
      <div className="wrk-spark-values">
        <strong className="wrk-spark-current">{metric.current}</strong>
        <span className="muted wrk-spark-baseline">baseline {metric.baseline}</span>
      </div>
      <svg
        className="wrk-spark-svg"
        viewBox={`0 0 ${width} ${height}`}
        width="100%"
        height={height}
        role="img"
        aria-label={`${metric.label} trend ending at ${metric.current}`}
      >
        <polyline fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" points={polyline} />
        <circle cx={last[0]} cy={last[1]} r="3" fill="currentColor" />
      </svg>
    </div>
  );
}
