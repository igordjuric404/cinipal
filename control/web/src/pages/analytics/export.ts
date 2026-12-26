import type { AnalyticsOverview, AnalyticsSummary } from "./api";

function csvEscape(value: string | number): string {
  const str = String(value);
  if (/[",\n]/.test(str)) return `"${str.replace(/"/g, '""')}"`;
  return str;
}

export function buildAnalyticsCsv(data: AnalyticsOverview): string {
  const lines: string[] = [];
  lines.push(["Section", "Metric", "Value", "Detail"].map(csvEscape).join(","));

  for (const kpi of data.kpis) {
    lines.push(["KPI", kpi.label, kpi.value, `${kpi.delta} (${kpi.comparison_label})`].map(csvEscape).join(","));
  }

  for (const point of data.trend) {
    lines.push(
      ["Trend", point.date, point.investigations, `auto_resolved=${point.auto_resolved}; mttr_min=${point.mttr_minutes}`]
        .map(csvEscape)
        .join(","),
    );
  }

  for (const origin of data.origins) {
    lines.push(
      [
        "Origin",
        origin.origin,
        origin.count,
        `share=${origin.share_pct}%; mttr_min=${origin.avg_mttr_minutes}; auto=${origin.auto_resolved_pct}%`,
      ]
        .map(csvEscape)
        .join(","),
    );
  }

  for (const svc of data.services) {
    lines.push(
      [
        "Service",
        svc.service,
        svc.investigations,
        `auto=${svc.auto_resolved_pct}%; mttr_min=${svc.mttr_minutes}; ${svc.trend_delta}`,
      ]
        .map(csvEscape)
        .join(","),
    );
  }

  for (const team of data.teams) {
    lines.push(
      [
        "Team",
        team.team,
        team.investigations,
        `active=${team.active_users}/${team.total_users}; slack_adoption=${team.slack_adoption_pct}%`,
      ]
        .map(csvEscape)
        .join(","),
    );
  }

  for (const cat of data.usage.categories) {
    lines.push(
      ["Usage", cat.category, cat.credits, `tokens_k=${cat.tokens_k}; share=${cat.share_pct}%`].map(csvEscape).join(","),
    );
  }

  return `${lines.join("\n")}\n`;
}

export function triggerBlobDownload(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function exportAnalyticsCsv(data: AnalyticsOverview): string {
  const csv = buildAnalyticsCsv(data);
  const filename = `cinipal-analytics-${data.range}-${data.from}_to_${data.to}.csv`;
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
  triggerBlobDownload(blob, filename);
  return filename;
}

export function exportAnalyticsSummaryCsv({ metrics, window }: AnalyticsSummary): string {
  const lines = [["Metric", "Current", "Previous"]];
  for (const [label, pair] of Object.entries(metrics)) {
    if (typeof pair.current === "number" && typeof pair.previous === "number") {
      lines.push([label, String(pair.current), String(pair.previous)]);
    }
  }
  for (const origin of Object.keys(metrics.by_origin.current) as (keyof typeof metrics.by_origin.current)[]) {
    lines.push([`origin:${origin}`, String(metrics.by_origin.current[origin]), String(metrics.by_origin.previous[origin])]);
  }
  const filename = `cinipal-analytics-${window.start.slice(0, 10)}_to_${window.end.slice(0, 10)}.csv`;
  triggerBlobDownload(new Blob([lines.map((row) => row.map(csvEscape).join(",")).join("\n") + "\n"],
    { type: "text/csv;charset=utf-8" }), filename);
  return filename;
}

export async function exportAnalyticsPng(data: AnalyticsOverview, svgElement: SVGSVGElement | null): Promise<string> {
  const filename = `cinipal-analytics-${data.range}-${data.from}_to_${data.to}.png`;
  const canvas = document.createElement("canvas");
  canvas.width = 1120;
  canvas.height = 540;
  const ctx = canvas.getContext?.("2d");

  if (!ctx) {
    // Graceful fallback in non-canvas environments (e.g., jsdom tests).
    const fallback = new Blob(["PNG_EXPORT_FALLBACK"], { type: "image/png" });
    triggerBlobDownload(fallback, filename);
    return filename;
  }

  ctx.fillStyle = "#ffffff";
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  ctx.fillStyle = "#17201d";
  ctx.font = "600 22px system-ui, -apple-system, sans-serif";
  ctx.fillText(`Cinipal Analytics (${data.from} to ${data.to})`, 32, 42);

  // KPI strip
  data.kpis.forEach((kpi, idx) => {
    const x = 32 + idx * 268;
    ctx.fillStyle = "#f4f6f5";
    ctx.fillRect(x, 64, 252, 84);
    ctx.strokeStyle = "#d9dfdc";
    ctx.strokeRect(x, 64, 252, 84);
    ctx.fillStyle = "#5a6662";
    ctx.font = "500 13px system-ui, sans-serif";
    ctx.fillText(kpi.label, x + 14, 90);
    ctx.fillStyle = "#17201d";
    ctx.font = "700 24px system-ui, sans-serif";
    ctx.fillText(kpi.value, x + 14, 122);
    ctx.fillStyle = "#146c5c";
    ctx.font = "600 12px system-ui, sans-serif";
    ctx.fillText(`${kpi.delta} ${kpi.comparison_label}`, x + 14, 140);
  });

  if (svgElement) {
    try {
      const serialized = new XMLSerializer().serializeToString(svgElement);
      const svgBlob = new Blob([serialized], { type: "image/svg+xml;charset=utf-8" });
      const svgUrl = URL.createObjectURL(svgBlob);
      await new Promise<void>((resolve) => {
        const img = new Image();
        img.onload = () => {
          ctx.drawImage(img, 32, 174, 1056, 330);
          URL.revokeObjectURL(svgUrl);
          resolve();
        };
        img.onerror = () => {
          URL.revokeObjectURL(svgUrl);
          resolve();
        };
        img.src = svgUrl;
      });
    } catch {
      // Continue with canvas summary even if SVG rasterization is unavailable.
    }
  }

  const blob = await new Promise<Blob | null>((resolve) => {
    if (typeof canvas.toBlob === "function") {
      canvas.toBlob((b) => resolve(b), "image/png");
    } else {
      resolve(null);
    }
  });
  triggerBlobDownload(blob ?? new Blob(["PNG_EXPORT"], { type: "image/png" }), filename);
  return filename;
}
