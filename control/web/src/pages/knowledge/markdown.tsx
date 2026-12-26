import { Fragment, type ReactNode } from "react";
import type { DiffLine, ProposalDiff } from "./api";

function renderInline(text: string): ReactNode[] {
  const parts: ReactNode[] = [];
  const pattern = /(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\([^)]+\))/g;
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  let key = 0;

  while ((match = pattern.exec(text)) !== null) {
    if (match.index > lastIndex) {
      parts.push(text.slice(lastIndex, match.index));
    }
    const token = match[0];
    if (token.startsWith("**") && token.endsWith("**")) {
      parts.push(<strong key={key++}>{token.slice(2, -2)}</strong>);
    } else if (token.startsWith("`") && token.endsWith("`")) {
      parts.push(
        <code key={key++} className="knowledge-inline-code">
          {token.slice(1, -1)}
        </code>,
      );
    } else if (token.startsWith("[")) {
      const linkMatch = /^\[([^\]]+)\]\(([^)]+)\)$/.exec(token);
      if (linkMatch) {
        const href = linkMatch[2]!;
        const safeHref = href.startsWith("http://") || href.startsWith("https://") || href.startsWith("/") ? href : "#";
        parts.push(
          <a key={key++} href={safeHref} target={safeHref.startsWith("http") ? "_blank" : undefined} rel="noreferrer">
            {linkMatch[1]}
          </a>,
        );
      } else {
        parts.push(token);
      }
    }
    lastIndex = match.index + token.length;
  }

  if (lastIndex < text.length) {
    parts.push(text.slice(lastIndex));
  }
  return parts;
}

export function MarkdownView({ content, className }: { content: string; className?: string }) {
  const lines = content.replace(/\r\n/g, "\n").split("\n");
  const blocks: ReactNode[] = [];
  let i = 0;
  let blockKey = 0;

  while (i < lines.length) {
    const line = lines[i]!;

    if (line.trim() === "") {
      i += 1;
      continue;
    }

    if (line.startsWith("```")) {
      const codeLines: string[] = [];
      i += 1;
      while (i < lines.length && !lines[i]!.startsWith("```")) {
        codeLines.push(lines[i]!);
        i += 1;
      }
      if (i < lines.length) i += 1;
      blocks.push(
        <pre key={blockKey++} className="knowledge-md-pre">
          <code>{codeLines.join("\n")}</code>
        </pre>,
      );
      continue;
    }

    const headingMatch = /^(#{1,4})\s+(.*)$/.exec(line);
    if (headingMatch) {
      const level = headingMatch[1]!.length;
      const headingText = renderInline(headingMatch[2]!);
      if (level === 1) blocks.push(<h2 key={blockKey++} className="knowledge-md-h1">{headingText}</h2>);
      else if (level === 2) blocks.push(<h3 key={blockKey++} className="knowledge-md-h2">{headingText}</h3>);
      else blocks.push(<h4 key={blockKey++} className="knowledge-md-h3">{headingText}</h4>);
      i += 1;
      continue;
    }

    if (line.startsWith("> ")) {
      const quoteLines: string[] = [];
      while (i < lines.length && lines[i]!.startsWith("> ")) {
        quoteLines.push(lines[i]!.slice(2));
        i += 1;
      }
      blocks.push(
        <blockquote key={blockKey++} className="knowledge-md-quote">
          {quoteLines.map((qLine, idx) => (
            <p key={idx}>{renderInline(qLine)}</p>
          ))}
        </blockquote>,
      );
      continue;
    }

    if (/^[-*]\s+/.test(line)) {
      const items: string[] = [];
      while (i < lines.length && /^[-*]\s+/.test(lines[i]!)) {
        items.push(lines[i]!.replace(/^[-*]\s+/, ""));
        i += 1;
      }
      blocks.push(
        <ul key={blockKey++} className="knowledge-md-list">
          {items.map((item, idx) => (
            <li key={idx}>{renderInline(item)}</li>
          ))}
        </ul>,
      );
      continue;
    }

    if (line.includes("|") && i + 1 < lines.length && /^\s*\|?\s*:?-{3,}/.test(lines[i + 1]!)) {
      const splitRow = (row: string) =>
        row
          .replace(/^\s*\|/, "")
          .replace(/\|\s*$/, "")
          .split("|")
          .map((cell) => cell.trim());
      const headers = splitRow(line);
      i += 2;
      const rows: string[][] = [];
      while (i < lines.length && lines[i]!.includes("|") && lines[i]!.trim() !== "") {
        rows.push(splitRow(lines[i]!));
        i += 1;
      }
      blocks.push(
        <table key={blockKey++} className="knowledge-md-table">
          <thead>
            <tr>
              {headers.map((header, idx) => (
                <th key={idx}>{renderInline(header)}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, rowIdx) => (
              <tr key={rowIdx}>
                {row.map((cell, cellIdx) => (
                  <td key={cellIdx}>{renderInline(cell)}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>,
      );
      continue;
    }

    if (/^\d+\.\s+/.test(line)) {
      const items: string[] = [];
      while (i < lines.length && /^\d+\.\s+/.test(lines[i]!)) {
        items.push(lines[i]!.replace(/^\d+\.\s+/, ""));
        i += 1;
      }
      blocks.push(
        <ol key={blockKey++} className="knowledge-md-olist">
          {items.map((item, idx) => (
            <li key={idx}>{renderInline(item)}</li>
          ))}
        </ol>,
      );
      continue;
    }

    const paraLines: string[] = [];
    while (
      i < lines.length &&
      lines[i]!.trim() !== "" &&
      !lines[i]!.startsWith("```") &&
      !/^#{1,4}\s+/.test(lines[i]!) &&
      !lines[i]!.startsWith("> ") &&
      !/^[-*]\s+/.test(lines[i]!) &&
      !/^\d+\.\s+/.test(lines[i]!) &&
      !(lines[i]!.includes("|") && i + 1 < lines.length && /^\s*\|?\s*:?-{3,}/.test(lines[i + 1]!))
    ) {
      paraLines.push(lines[i]!);
      i += 1;
    }
    blocks.push(
      <p key={blockKey++} className="knowledge-md-p">
        {paraLines.map((pLine, idx) => (
          <Fragment key={idx}>
            {idx > 0 && " "}
            {renderInline(pLine)}
          </Fragment>
        ))}
      </p>,
    );
  }

  return <div className={className ? `knowledge-md ${className}` : "knowledge-md"}>{blocks}</div>;
}

interface SplitRow {
  left: DiffLine | null;
  right: DiffLine | null;
}

function toSplitRows(lines: DiffLine[]): SplitRow[] {
  const rows: SplitRow[] = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i]!;
    if (line.type === "context") {
      rows.push({ left: line, right: line });
      i += 1;
    } else if (line.type === "remove") {
      const removed: DiffLine[] = [];
      const added: DiffLine[] = [];
      while (i < lines.length && lines[i]!.type === "remove") {
        removed.push(lines[i]!);
        i += 1;
      }
      while (i < lines.length && lines[i]!.type === "add") {
        added.push(lines[i]!);
        i += 1;
      }
      const count = Math.max(removed.length, added.length);
      for (let j = 0; j < count; j += 1) {
        rows.push({ left: removed[j] ?? null, right: added[j] ?? null });
      }
    } else {
      rows.push({ left: null, right: line });
      i += 1;
    }
  }
  return rows;
}

export function DiffView({
  diff,
  mode,
  onModeChange,
}: {
  diff: ProposalDiff;
  mode: "unified" | "split";
  onModeChange?: (mode: "unified" | "split") => void;
}) {
  return (
    <div className="knowledge-diff">
      <div className="knowledge-diff-header">
        <div className="knowledge-diff-title">
          <code className="knowledge-code">{diff.target_path}</code>
          <span className="knowledge-diff-stats">
            <span className="knowledge-diff-stat-add">+{diff.additions}</span>
            <span className="knowledge-diff-stat-del">-{diff.deletions}</span>
          </span>
        </div>
        {onModeChange && (
          <div className="knowledge-segmented" role="group" aria-label="Diff view mode">
            <button
              type="button"
              className={`knowledge-seg-btn ${mode === "unified" ? "active" : ""}`}
              aria-pressed={mode === "unified"}
              onClick={() => onModeChange("unified")}
            >
              Unified
            </button>
            <button
              type="button"
              className={`knowledge-seg-btn ${mode === "split" ? "active" : ""}`}
              aria-pressed={mode === "split"}
              onClick={() => onModeChange("split")}
            >
              Side-by-side
            </button>
          </div>
        )}
      </div>

      {mode === "unified" ? (
        <div className="knowledge-diff-body" role="region" aria-label={`Unified diff for ${diff.target_path}`}>
          {diff.lines.map((line, index) => (
            <div key={index} className={`knowledge-diff-line knowledge-diff-${line.type}`}>
              <span className="knowledge-diff-ln">{line.old_line ?? ""}</span>
              <span className="knowledge-diff-ln">{line.new_line ?? ""}</span>
              <span className="knowledge-diff-sign">
                {line.type === "add" ? "+" : line.type === "remove" ? "-" : " "}
              </span>
              <span className="knowledge-diff-text">{line.text}</span>
            </div>
          ))}
        </div>
      ) : (
        <div className="knowledge-diff-split" role="region" aria-label={`Side-by-side diff for ${diff.target_path}`}>
          {toSplitRows(diff.lines).map((row, index) => (
            <div key={index} className="knowledge-diff-split-row">
              <div
                className={`knowledge-diff-split-cell ${
                  row.left ? `knowledge-diff-${row.left.type}` : "knowledge-diff-empty"
                }`}
              >
                <span className="knowledge-diff-ln">{row.left?.old_line ?? ""}</span>
                <span className="knowledge-diff-sign">{row.left?.type === "remove" ? "-" : " "}</span>
                <span className="knowledge-diff-text">{row.left?.text ?? ""}</span>
              </div>
              <div
                className={`knowledge-diff-split-cell ${
                  row.right ? `knowledge-diff-${row.right.type}` : "knowledge-diff-empty"
                }`}
              >
                <span className="knowledge-diff-ln">{row.right?.new_line ?? ""}</span>
                <span className="knowledge-diff-sign">{row.right?.type === "add" ? "+" : " "}</span>
                <span className="knowledge-diff-text">{row.right?.text ?? ""}</span>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
