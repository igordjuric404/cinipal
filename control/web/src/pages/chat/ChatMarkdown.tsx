import type { ReactNode } from "react";
import type { ChatCitation, SparklineMetric } from "./types";

const INLINE_TOKEN = /(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*|\[([^\]]+)\])/g;

function renderInline(text: string, byLabel: Map<string, ChatCitation>, keyPrefix: string): ReactNode[] {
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
      nodes.push(<strong key={key}>{renderInline(token.slice(2, -2), byLabel, `${key}-b`)}</strong>);
    } else if (token.startsWith("`") && token.endsWith("`")) {
      nodes.push(<code key={key}>{token.slice(1, -1)}</code>);
    } else if (token.startsWith("*") && token.endsWith("*")) {
      nodes.push(<em key={key}>{renderInline(token.slice(1, -1), byLabel, `${key}-i`)}</em>);
    } else if (token.startsWith("[") && token.endsWith("]")) {
      const label = match[2] ?? "";
      const citation = byLabel.get(label);
      if (citation) {
        nodes.push(
          <a
            key={key}
            className="chat-citation-inline"
            href={`/citations/${encodeURIComponent(citation.id)}`}
            target="_blank"
            rel="noopener noreferrer"
            title={citation.title}
          >
            [{citation.label}]
          </a>,
        );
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

function parseTableRow(line: string): string[] {
  return line
    .trim()
    .replace(/^\|/, "")
    .replace(/\|$/, "")
    .split("|")
    .map((cell) => cell.trim());
}

function isTableSeparator(line: string): boolean {
  const cells = parseTableRow(line);
  return cells.length >= 2 && cells.every((cell) => /^:?-{3,}:?$/.test(cell));
}

function SparklineCard({ metric }: { metric: SparklineMetric }) {
  const width = 180;
  const height = 42;
  const pad = 4;
  const min = Math.min(...metric.points);
  const max = Math.max(...metric.points);
  const range = max - min || 1;
  const coords = metric.points.map((value, index) => {
    const x = pad + (index / Math.max(metric.points.length - 1, 1)) * (width - pad * 2);
    const y = height - pad - ((value - min) / range) * (height - pad * 2);
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  });
  const polyline = coords.join(" ");
  const area = `${pad},${height - pad} ${polyline} ${width - pad},${height - pad}`;

  return (
    <div className={`chat-spark-card chat-spark-${metric.status}`}>
      <div className="chat-spark-head">
        <span className="chat-spark-label">{metric.label}</span>
        <span className="chat-spark-current">{metric.current}</span>
      </div>
      <svg
        className="chat-spark-svg"
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label={`${metric.label} trend, current ${metric.current}, baseline ${metric.baseline}`}
      >
        <polygon className="chat-spark-area" points={area} />
        <polyline className="chat-spark-line" points={polyline} fill="none" strokeWidth="2" />
      </svg>
      <div className="chat-spark-foot">
        <span className="muted">Baseline: {metric.baseline}</span>
        <span className={`chat-spark-status chat-spark-status-${metric.status}`}>{metric.status}</span>
      </div>
    </div>
  );
}

export function ChatMarkdown({
  text,
  citations = [],
  sparklines = [],
}: {
  text: string;
  citations?: ChatCitation[];
  sparklines?: SparklineMetric[];
}) {
  const byLabel = new Map<string, ChatCitation>(citations.map((c) => [c.label, c]));
  const lines = text.replace(/\r\n/g, "\n").split("\n");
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
      const codeLines: string[] = [];
      i += 1;
      while (i < lines.length && !lines[i]!.trim().startsWith("```")) {
        codeLines.push(lines[i]!);
        i += 1;
      }
      if (i < lines.length) i += 1;
      blocks.push(
        <pre key={`b-${blockIndex++}`} className="chat-code-block">
          <code>{codeLines.join("\n")}</code>
        </pre>,
      );
      continue;
    }

    // Markdown table: header row followed by separator row
    if (trimmed.includes("|") && i + 1 < lines.length && isTableSeparator(lines[i + 1]!)) {
      const headers = parseTableRow(trimmed);
      i += 2;
      const rows: string[][] = [];
      while (i < lines.length && lines[i]!.trim().includes("|") && lines[i]!.trim() !== "") {
        rows.push(parseTableRow(lines[i]!));
        i += 1;
      }
      const key = `b-${blockIndex++}`;
      blocks.push(
        <div key={key} className="chat-table-wrap">
          <table className="chat-md-table">
            <thead>
              <tr>
                {headers.map((header, idx) => (
                  <th key={`${key}-h-${idx}`}>{renderInline(header, byLabel, `${key}-h-${idx}`)}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, rIdx) => (
                <tr key={`${key}-r-${rIdx}`}>
                  {headers.map((_, cIdx) => (
                    <td key={`${key}-c-${rIdx}-${cIdx}`}>
                      {renderInline(row[cIdx] ?? "", byLabel, `${key}-c-${rIdx}-${cIdx}`)}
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
      const content = renderInline(headingMatch[2]!.trim(), byLabel, `h-${blockIndex}`);
      if (level === 1) blocks.push(<h3 key={`b-${blockIndex++}`}>{content}</h3>);
      else if (level === 2) blocks.push(<h4 key={`b-${blockIndex++}`}>{content}</h4>);
      else blocks.push(<h5 key={`b-${blockIndex++}`}>{content}</h5>);
      i += 1;
      continue;
    }

    if (/^[-*]\s+/.test(trimmed)) {
      const items: ReactNode[] = [];
      let itemIndex = 0;
      while (i < lines.length && /^[-*]\s+/.test(lines[i]!.trim())) {
        const itemText = lines[i]!.trim().replace(/^[-*]\s+/, "");
        items.push(<li key={`li-${itemIndex++}`}>{renderInline(itemText, byLabel, `ul-${blockIndex}-${itemIndex}`)}</li>);
        i += 1;
      }
      blocks.push(
        <ul key={`b-${blockIndex++}`} className="chat-md-list">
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
        items.push(<li key={`li-${itemIndex++}`}>{renderInline(itemText, byLabel, `ol-${blockIndex}-${itemIndex}`)}</li>);
        i += 1;
      }
      blocks.push(
        <ol key={`b-${blockIndex++}`} className="chat-md-list">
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
      <p key={`b-${blockIndex++}`} className="chat-text">
        {renderInline(paraLines.join(" "), byLabel, `p-${blockIndex}`)}
      </p>,
    );
  }

  return (
    <div className="chat-md">
      {blocks}
      {sparklines.length > 0 && (
        <div className="chat-spark-grid" aria-label="Inline metric sparklines">
          {sparklines.map((metric) => (
            <SparklineCard key={metric.label} metric={metric} />
          ))}
        </div>
      )}
      {citations.length > 0 && (
        <div className="chat-citations">
          {citations.map((citation) => (
            <a
              key={citation.id}
              className="chat-citation-chip"
              href={`/citations/${encodeURIComponent(citation.id)}`}
              target="_blank"
              rel="noopener noreferrer"
            >
              <span>[{citation.label}]</span>
              <span>{citation.title}</span>
              <span aria-hidden="true">↗</span>
            </a>
          ))}
        </div>
      )}
    </div>
  );
}
