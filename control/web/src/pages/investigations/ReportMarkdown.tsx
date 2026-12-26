import { type ReactNode, useEffect, useRef, useState } from "react";
import type { Report } from "../../api/investigations";
import type { CitationPreview } from "./types";

export type ReportCitation = Report["citations"][number];

export function citationLinkProps(citation: ReportCitation) {
  return {
    href: citation.investigation_id
      ? `/citations/${encodeURIComponent(citation.investigation_id)}/${encodeURIComponent(citation.id)}`
      : `/citations/${encodeURIComponent(citation.id)}`,
    target: "_blank" as const,
    rel: "noopener noreferrer" as const,
    title: citation.title,
  };
}

function MiniSparkline({ points, threshold }: { points: number[]; threshold?: number }) {
  if (points.length < 2) return null;
  const width = 220;
  const height = 56;
  const pad = 6;
  const maxVal = Math.max(...points, threshold ?? 0, 1);
  const minVal = Math.min(...points, 0);
  const span = Math.max(1, maxVal - minVal);
  const coords = points.map((v, idx) => {
    const x = pad + (idx / (points.length - 1)) * (width - pad * 2);
    const y = height - pad - ((v - minVal) / span) * (height - pad * 2);
    return { x, y };
  });
  const polyline = coords.map((c) => `${c.x.toFixed(1)},${c.y.toFixed(1)}`).join(" ");
  const thresholdY =
    threshold !== undefined ? height - pad - ((threshold - minVal) / span) * (height - pad * 2) : null;

  return (
    <svg className="inv-mini-sparkline" viewBox={`0 0 ${width} ${height}`} width={width} height={height} aria-hidden="true">
      {thresholdY !== null && (
        <line
          x1={pad}
          y1={thresholdY}
          x2={width - pad}
          y2={thresholdY}
          className="inv-spark-threshold"
          strokeDasharray="3 3"
        />
      )}
      <polyline fill="none" className="inv-spark-line" points={polyline} />
      {coords.length > 0 && (
        <circle cx={coords[coords.length - 1]!.x} cy={coords[coords.length - 1]!.y} r="3" className="inv-spark-dot" />
      )}
    </svg>
  );
}

function ReportChartBlock({ raw }: { raw: string }) {
  let title = "Metric trend";
  let unit = "";
  let threshold: number | undefined;
  let points: number[] = [];

  for (const line of raw.split("\n")) {
    const idx = line.indexOf(":");
    if (idx === -1) continue;
    const key = line.slice(0, idx).trim().toLowerCase();
    const val = line.slice(idx + 1).trim();
    if (key === "title") title = val;
    else if (key === "unit") unit = val;
    else if (key === "threshold") {
      const n = Number(val);
      if (!Number.isNaN(n)) threshold = n;
    } else if (key === "points") {
      points = val
        .split(",")
        .map((s) => Number(s.trim()))
        .filter((n) => !Number.isNaN(n));
    }
  }

  if (points.length < 2) {
    return (
      <pre className="inv-code-block">
        <code>{raw}</code>
      </pre>
    );
  }

  const latest = points[points.length - 1]!;
  const maxVal = Math.max(...points);

  return (
    <figure className="inv-inline-chart" aria-label={title}>
      <figcaption className="inv-inline-chart-header">
        <strong>{title}</strong>
        <span className="muted">
          Latest: {latest}
          {unit ? ` ${unit}` : ""} · Peak: {maxVal}
          {unit ? ` ${unit}` : ""}
          {threshold !== undefined ? ` · SLA: ${threshold}${unit ? ` ${unit}` : ""}` : ""}
        </span>
      </figcaption>
      <MiniSparkline points={points} threshold={threshold} />
    </figure>
  );
}

function InlineCitation({
  citation,
  preview,
}: {
  citation: ReportCitation;
  preview?: CitationPreview;
}) {
  const [open, setOpen] = useState(false);

  return (
    <span
      className="inv-citation-wrap"
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
      onFocus={() => setOpen(true)}
      onBlur={() => setOpen(false)}
    >
      <a className="inv-citation-inline" {...citationLinkProps(citation)}>
        [{citation.label}]
      </a>
      {open && preview && (
        <span className="inv-citation-popover" role="tooltip">
          <span className="inv-citation-popover-top">
            <span className="inv-badge">{preview.source}</span>
            <span className="inv-citation-popover-id">{preview.id}</span>
          </span>
          <strong className="inv-citation-popover-title">{preview.summary}</strong>
          <code className="inv-citation-popover-query">{preview.query}</code>
          {preview.series && preview.series.length > 1 && (
            <MiniSparkline points={preview.series.map((p) => p.value)} threshold={preview.threshold} />
          )}
          {preview.log_lines && preview.log_lines.length > 0 && (
            <span className="inv-citation-popover-log">
              {preview.log_lines.find((l) => l.level === "ERROR")?.message ?? preview.log_lines[0]!.message}
            </span>
          )}
          <span className="muted inv-citation-popover-hint">Click [{citation.label}] to open full citation ↗</span>
        </span>
      )}
    </span>
  );
}

const INLINE_TOKEN = /(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*|\[([^\]]+)\])/g;

function renderInline(
  text: string,
  byLabel: Map<string, ReportCitation>,
  previews: Record<string, CitationPreview>,
  keyPrefix: string,
): ReactNode[] {
  const nodes: ReactNode[] = [];
  let lastIndex = 0;
  let tokenIndex = 0;

  for (const match of text.matchAll(INLINE_TOKEN)) {
    const start = match.index ?? 0;
    if (start > lastIndex) {
      nodes.push(text.slice(lastIndex, start));
    }

    const token = match[0];
    const key = `${keyPrefix}-${tokenIndex++}`;

    if (token.startsWith("**") && token.endsWith("**")) {
      nodes.push(<strong key={key}>{renderInline(token.slice(2, -2), byLabel, previews, `${key}-b`)}</strong>);
    } else if (token.startsWith("`") && token.endsWith("`")) {
      nodes.push(<code key={key}>{token.slice(1, -1)}</code>);
    } else if (token.startsWith("*") && token.endsWith("*")) {
      nodes.push(<em key={key}>{renderInline(token.slice(1, -1), byLabel, previews, `${key}-i`)}</em>);
    } else if (token.startsWith("[") && token.endsWith("]")) {
      const label = match[2] ?? "";
      const citation = byLabel.get(label);
      if (citation) {
        nodes.push(<InlineCitation key={key} citation={citation} preview={previews[citation.id]} />);
      } else {
        nodes.push(token);
      }
    } else {
      nodes.push(token);
    }

    lastIndex = start + token.length;
  }

  if (lastIndex < text.length) {
    nodes.push(text.slice(lastIndex));
  }

  return nodes;
}

function splitTableRow(line: string): string[] {
  return line
    .trim()
    .replace(/^\|/, "")
    .replace(/\|$/, "")
    .split("|")
    .map((cell) => cell.trim());
}

function isTableSeparator(line: string): boolean {
  const trimmed = line.trim();
  if (!trimmed.includes("|")) return false;
  return splitTableRow(trimmed).every((cell) => /^:?-{3,}:?$/.test(cell));
}

export function ReportMarkdown({
  report,
  citationPreviews = {},
  onAskAboutSelection,
}: {
  report: Report;
  citationPreviews?: Record<string, CitationPreview>;
  onAskAboutSelection?: (selectedText: string) => void;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [selectedQuote, setSelectedQuote] = useState<string | null>(null);

  useEffect(() => {
    const onSelectionChange = () => {
      const sel = window.getSelection();
      if (!sel || sel.isCollapsed) {
        setSelectedQuote(null);
        return;
      }
      const text = sel.toString().trim();
      if (text.length < 3 || !containerRef.current) {
        setSelectedQuote(null);
        return;
      }
      const anchor = sel.anchorNode;
      if (anchor && containerRef.current.contains(anchor)) {
        setSelectedQuote(text.slice(0, 240));
      } else {
        setSelectedQuote(null);
      }
    };
    document.addEventListener("selectionchange", onSelectionChange);
    return () => document.removeEventListener("selectionchange", onSelectionChange);
  }, []);

  const handleMouseUp = () => {
    if (!onAskAboutSelection) return;
    const sel = window.getSelection();
    const text = sel?.toString().trim() ?? "";
    if (text.length >= 3 && containerRef.current && sel?.anchorNode && containerRef.current.contains(sel.anchorNode)) {
      setSelectedQuote(text.slice(0, 240));
    }
  };

  const byLabel = new Map<string, ReportCitation>(report.citations.map((c) => [c.label, c]));
  const lines = report.markdown.replace(/\r\n/g, "\n").split("\n");
  const blocks: ReactNode[] = [];

  let i = 0;
  let blockIndex = 0;

  while (i < lines.length) {
    const line = lines[i]!;
    const trimmed = line.trim();

    if (!trimmed) {
      i += 1;
      continue;
    }

    if (trimmed.startsWith("```")) {
      const lang = trimmed.slice(3).trim().toLowerCase();
      const codeLines: string[] = [];
      i += 1;
      while (i < lines.length && !lines[i]!.trim().startsWith("```")) {
        codeLines.push(lines[i]!);
        i += 1;
      }
      if (i < lines.length) i += 1;
      if (lang === "chart") {
        blocks.push(<ReportChartBlock key={`b-${blockIndex++}`} raw={codeLines.join("\n")} />);
      } else {
        blocks.push(
          <pre key={`b-${blockIndex++}`} className="inv-code-block">
            <code>{codeLines.join("\n")}</code>
          </pre>,
        );
      }
      continue;
    }

    if (trimmed.includes("|") && i + 1 < lines.length && isTableSeparator(lines[i + 1]!)) {
      const headers = splitTableRow(trimmed);
      i += 2;
      const bodyRows: string[][] = [];
      while (i < lines.length && lines[i]!.trim().includes("|")) {
        bodyRows.push(splitTableRow(lines[i]!));
        i += 1;
      }
      blocks.push(
        <div key={`b-${blockIndex++}`} className="inv-md-table-wrap">
          <table className="inv-md-table">
            <thead>
              <tr>
                {headers.map((h, hIdx) => (
                  <th key={hIdx} scope="col">
                    {renderInline(h, byLabel, citationPreviews, `th-${blockIndex}-${hIdx}`)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {bodyRows.map((cells, rIdx) => (
                <tr key={rIdx}>
                  {headers.map((_, cIdx) => (
                    <td key={cIdx}>
                      {renderInline(cells[cIdx] ?? "", byLabel, citationPreviews, `td-${blockIndex}-${rIdx}-${cIdx}`)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      );
      continue;
    }

    const headingMatch = /^(#{1,3})\s+(.+)$/.exec(trimmed);
    if (headingMatch) {
      const level = headingMatch[1]!.length;
      const content = renderInline(headingMatch[2]!.trim(), byLabel, citationPreviews, `h-${blockIndex}`);
      if (level === 1) blocks.push(<h2 key={`b-${blockIndex++}`}>{content}</h2>);
      else if (level === 2) blocks.push(<h3 key={`b-${blockIndex++}`}>{content}</h3>);
      else blocks.push(<h4 key={`b-${blockIndex++}`}>{content}</h4>);
      i += 1;
      continue;
    }

    if (/^[-*]\s+/.test(trimmed)) {
      const items: ReactNode[] = [];
      let itemIndex = 0;
      while (i < lines.length && /^[-*]\s+/.test(lines[i]!.trim())) {
        const itemText = lines[i]!.trim().replace(/^[-*]\s+/, "");
        items.push(
          <li key={`li-${itemIndex++}`}>
            {renderInline(itemText, byLabel, citationPreviews, `ul-${blockIndex}-${itemIndex}`)}
          </li>,
        );
        i += 1;
      }
      blocks.push(
        <ul key={`b-${blockIndex++}`} className="inv-report-list">
          {items}
        </ul>,
      );
      continue;
    }

    if (/^\d+\.\s+/.test(trimmed)) {
      const items: ReactNode[] = [];
      let itemIndex = 0;
      while (i < lines.length && /^\d+\.\s+/.test(lines[i]!.trim())) {
        const itemText = lines[i]!.trim().replace(/^\d+\.\s+/, "");
        items.push(
          <li key={`li-${itemIndex++}`}>
            {renderInline(itemText, byLabel, citationPreviews, `ol-${blockIndex}-${itemIndex}`)}
          </li>,
        );
        i += 1;
      }
      blocks.push(
        <ol key={`b-${blockIndex++}`} className="inv-report-list">
          {items}
        </ol>,
      );
      continue;
    }

    const paraLines: string[] = [];
    while (
      i < lines.length &&
      lines[i]!.trim() !== "" &&
      !lines[i]!.trim().startsWith("```") &&
      !/^#{1,3}\s+/.test(lines[i]!.trim()) &&
      !/^[-*]\s+/.test(lines[i]!.trim()) &&
      !/^\d+\.\s+/.test(lines[i]!.trim()) &&
      !(lines[i]!.trim().includes("|") && i + 1 < lines.length && isTableSeparator(lines[i + 1]!))
    ) {
      paraLines.push(lines[i]!.trim());
      i += 1;
    }
    blocks.push(
      <p key={`b-${blockIndex++}`}>{renderInline(paraLines.join(" "), byLabel, citationPreviews, `p-${blockIndex}`)}</p>,
    );
  }

  return (
    <div ref={containerRef} className="inv-report-body" onMouseUp={handleMouseUp}>
      {onAskAboutSelection && selectedQuote && (
        <div className="inv-selection-popover" role="region" aria-label="Selection actions">
          <span className="inv-selection-quote">“{selectedQuote.slice(0, 72)}{selectedQuote.length > 72 ? "…" : ""}”</span>
          <button
            type="button"
            className="button primary inv-selection-btn"
            onClick={() => {
              onAskAboutSelection(selectedQuote);
              setSelectedQuote(null);
            }}
          >
            Ask about selection
          </button>
        </div>
      )}

      {blocks}

      {report.citations.length > 0 && (
        <div className="inv-citations-list">
          <h4>Citations</h4>
          <ol>
            {report.citations.map((citation) => (
              <li key={citation.id}>
                <a className="inv-citation-item" {...citationLinkProps(citation)}>
                  <span className="inv-citation-num">[{citation.label}]</span>
                  <span>{citation.title}</span>
                  <span className="inv-external-hint" aria-hidden="true">
                    ↗
                  </span>
                </a>
              </li>
            ))}
          </ol>
        </div>
      )}
    </div>
  );
}
