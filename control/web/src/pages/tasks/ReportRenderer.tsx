import type { ReactNode } from "react";
import type { TaskReportFormat } from "./api";

function renderInlineMarkdown(text: string): ReactNode[] {
  const parts: ReactNode[] = [];
  const pattern = /(\*\*[^*]+\*\*|`[^`]+`)/g;
  let last = 0;
  let key = 0;
  let match: RegExpExecArray | null;
  while ((match = pattern.exec(text)) !== null) {
    if (match.index > last) parts.push(text.slice(last, match.index));
    const token = match[0];
    if (token.startsWith("**") && token.endsWith("**")) {
      parts.push(<strong key={key++}>{token.slice(2, -2)}</strong>);
    } else if (token.startsWith("`") && token.endsWith("`")) {
      parts.push(<code key={key++}>{token.slice(1, -1)}</code>);
    }
    last = match.index + token.length;
  }
  if (last < text.length) parts.push(text.slice(last));
  return parts;
}

function MarkdownReport({ content }: { content: string }) {
  const lines = content.replace(/\r\n/g, "\n").split("\n");
  const blocks: ReactNode[] = [];
  let i = 0;
  let k = 0;

  while (i < lines.length) {
    const line = lines[i]!;
    if (!line.trim()) {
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
        <pre key={k++}>
          <code>{codeLines.join("\n")}</code>
        </pre>,
      );
      continue;
    }
    const heading = /^(#{1,3})\s+(.*)$/.exec(line);
    if (heading) {
      const level = heading[1]!.length;
      const text = renderInlineMarkdown(heading[2]!);
      if (level === 1) blocks.push(<h1 key={k++}>{text}</h1>);
      else if (level === 2) blocks.push(<h2 key={k++}>{text}</h2>);
      else blocks.push(<h3 key={k++}>{text}</h3>);
      i += 1;
      continue;
    }
    if (line.startsWith("- ")) {
      const items: ReactNode[] = [];
      while (i < lines.length && lines[i]!.startsWith("- ")) {
        items.push(<li key={items.length}>{renderInlineMarkdown(lines[i]!.slice(2))}</li>);
        i += 1;
      }
      blocks.push(<ul key={k++}>{items}</ul>);
      continue;
    }
    blocks.push(<p key={k++}>{renderInlineMarkdown(line)}</p>);
    i += 1;
  }

  return <div className="task-report-box">{blocks}</div>;
}

function stripScripts(html: string): string {
  return html.replace(/<script[\s\S]*?>[\s\S]*?<\/script>/gi, "");
}

export function ReportRenderer({ format, content }: { format: TaskReportFormat; content: string }) {
  if (format === "html") {
    return (
      <div
        className="task-report-box"
        data-report-format="html"
        dangerouslySetInnerHTML={{ __html: stripScripts(content) }}
      />
    );
  }
  return <MarkdownReport content={content} />;
}
