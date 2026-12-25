import { useQuery } from "@tanstack/react-query";
import { useMemo } from "react";
import { useSearchParams } from "react-router";
import { type KnowledgeFile, listKnowledgeFiles } from "../../api/knowledge";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";

export const KNOWLEDGE_FILES_QUERY_KEY = ["knowledge", "files"] as const;

type FileKind = KnowledgeFile["kind"];

const ALL_KINDS: FileKind[] = ["service", "runbook", "incident"];

const KIND_LABELS: Record<FileKind, string> = {
  service: "Service",
  runbook: "Runbook",
  incident: "Incident",
};

function formatDate(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return new Intl.DateTimeFormat(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  }).format(date);
}

export function FilesTab() {
  const [searchParams, setSearchParams] = useSearchParams();
  const rawKind = searchParams.get("kind") ?? "";
  const kindFilter = (ALL_KINDS as string[]).includes(rawKind) ? (rawKind as FileKind) : "";
  const searchFilter = searchParams.get("q") ?? "";

  const query = useQuery({
    queryKey: KNOWLEDGE_FILES_QUERY_KEY,
    queryFn: listKnowledgeFiles,
  });

  const filteredFiles = useMemo(() => {
    const items = query.data?.items ?? [];
    const term = searchFilter.trim().toLowerCase();
    return items.filter((file) => {
      if (kindFilter && file.kind !== kindFilter) return false;
      if (term && !file.title.toLowerCase().includes(term) && !file.path.toLowerCase().includes(term)) return false;
      return true;
    });
  }, [query.data, kindFilter, searchFilter]);

  const setFilter = (key: "kind" | "q", value: string) => {
    const next = new URLSearchParams(searchParams);
    if (value) next.set(key, value);
    else next.delete(key);
    setSearchParams(next, { replace: true });
  };

  const clearFilters = () => {
    const next = new URLSearchParams(searchParams);
    next.delete("kind");
    next.delete("q");
    setSearchParams(next, { replace: true });
  };

  if (query.isPending) return <Loading label="Loading knowledge files" />;
  if (query.isError) return <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />;

  const allFiles = query.data.items;
  if (allFiles.length === 0) {
    return (
      <EmptyState title="No knowledge files yet">
        Service cards, runbooks, and incident notes for your organization will appear here.
      </EmptyState>
    );
  }

  const hasFilters = Boolean(kindFilter || searchFilter.trim());

  return (
    <section className="knowledge-section" aria-label="Knowledge files">
      <p className="knowledge-lead">
        Organization service cards, runbooks, and incident notes. Every Member and Admin can browse and edit org
        knowledge.
      </p>

      <div className="knowledge-filters" role="search" aria-label="Filter knowledge files">
        <label className="knowledge-filter">
          <span>Kind</span>
          <select
            className="knowledge-select"
            aria-label="Filter by kind"
            value={kindFilter}
            onChange={(event) => setFilter("kind", event.target.value)}
          >
            <option value="">All kinds</option>
            {ALL_KINDS.map((kind) => (
              <option key={kind} value={kind}>
                {KIND_LABELS[kind]}
              </option>
            ))}
          </select>
        </label>

        <label className="knowledge-filter">
          <span>Search</span>
          <input
            type="search"
            className="knowledge-input"
            aria-label="Search knowledge files"
            placeholder="Filter by title or path"
            value={searchFilter}
            onChange={(event) => setFilter("q", event.target.value)}
          />
        </label>

        {hasFilters && (
          <button type="button" className="button" onClick={clearFilters}>
            Clear filters
          </button>
        )}
      </div>

      {filteredFiles.length === 0 ? (
        <EmptyState title="No matching knowledge files">No files match the current filter.</EmptyState>
      ) : (
        <div className="knowledge-table-wrap">
          <table className="knowledge-table">
            <thead>
              <tr>
                <th scope="col">Document</th>
                <th scope="col">Kind</th>
                <th scope="col">Updated by</th>
                <th scope="col">Updated</th>
              </tr>
            </thead>
            <tbody>
              {filteredFiles.map((file) => (
                <tr key={file.id}>
                  <td>
                    <div className="knowledge-file-name">
                      <span className="knowledge-file-title">{file.title}</span>
                      <code className="knowledge-code">{file.path}</code>
                    </div>
                  </td>
                  <td>
                    <span className={`knowledge-badge knowledge-badge-${file.kind}`}>{KIND_LABELS[file.kind]}</span>
                  </td>
                  <td>{file.updated_by}</td>
                  <td className="knowledge-time">
                    <time dateTime={file.updated_at} title={file.updated_at}>
                      {formatDate(file.updated_at)}
                    </time>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
