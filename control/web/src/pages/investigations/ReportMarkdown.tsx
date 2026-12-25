import type { ReactNode } from "react";
import type { Report } from "../../api/investigations";

export type ReportCitation = Report["citations"][number];

export function citationLinkProps(citation: ReportCitation) {
  return {
    href: `/citations/${encodeURIComponent(citation.id)}`,
    target: "_blank" as const,
    rel: "noopener noreferrer" as const,
    title: citation.title,
  };
}

const INLINE_TOKEN = /(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*|\[([^\]]+)\])/g;

function renderInline(text: string, byLabel: Map<string, ReportCitation>, keyPrefix: string): ReactNode[] {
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
          <a key={key} className="inv-citation-inline" {...citationLinkProps(citation)}>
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

export function ReportMarkdown({ report }: { report: Report }) {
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
      const codeLines: string[] = [];
      i += 1;
      while (i < lines.length && !lines[i]!.trim().startsWith("```")) {
        codeLines.push(lines[i]!);
        i += 1;
      }
      if (i < lines.length) i += 1;
      blocks.push(
        <pre key={`b-${blockIndex++}`} className="inv-code-block">
          <code>{codeLines.join("\n")}</code>
        </pre>,
      );
      continue;
    }

    const headingMatch = /^(#{1,3})\s+(.+)$/.exec(trimmed);
    if (headingMatch) {
      const level = headingMatch[1]!.length;
      const content = renderInline(headingMatch[2]!.trim(), byLabel, `h-${blockIndex}`);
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
        items.push(<li key={`li-${itemIndex++}`}>{renderInline(itemText, byLabel, `ul-${blockIndex}-${itemIndex}`)}</li>);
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
        items.push(<li key={`li-${itemIndex++}`}>{renderInline(itemText, byLabel, `ol-${blockIndex}-${itemIndex}`)}</li>);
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
      !/^\d+\.\s+/.test(lines[i]!.trim())
    ) {
      paraLines.push(lines[i]!.trim());
      i += 1;
    }
    blocks.push(
      <p key={`b-${blockIndex++}`}>{renderInline(paraLines.join(" "), byLabel, `p-${blockIndex}`)}</p>,
    );
  }

  return (
    <div className="inv-report-body">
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
