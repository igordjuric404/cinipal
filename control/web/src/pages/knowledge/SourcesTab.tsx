import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import type { Page } from "../../api/client";
import { can, useMe } from "../../auth/session";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import {
  type KnowledgeSourceDetail,
  listKnowledgeSourcesDetail,
  syncKnowledgeSource,
  updateKnowledgeSourceDetail,
} from "./api";

export const KNOWLEDGE_SOURCES_QUERY_KEY = ["knowledge", "sources"] as const;

function formatTimestamp(iso: string | null): string {
  if (!iso) return "Never";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

export function SourcesTab() {
  const me = useMe();
  const canManageSources = can(me, "connections.manage");
  const client = useQueryClient();
  const [pendingId, setPendingId] = useState<string | null>(null);
  const [syncingId, setSyncingId] = useState<string | null>(null);
  const [savedId, setSavedId] = useState<string | null>(null);
  const [expandedErrorId, setExpandedErrorId] = useState<string | null>(null);

  const query = useQuery({
    queryKey: KNOWLEDGE_SOURCES_QUERY_KEY,
    queryFn: listKnowledgeSourcesDetail,
  });

  const update = useMutation({
    mutationFn: ({ id, input }: { id: string; input: { enabled?: boolean; folder_filters?: string[] } }) =>
      updateKnowledgeSourceDetail(id, input),
    onMutate: ({ id }) => {
      setPendingId(id);
      setSavedId(null);
    },
    onSuccess: (updated) => {
      client.setQueryData<Page<KnowledgeSourceDetail>>(KNOWLEDGE_SOURCES_QUERY_KEY, (prev) =>
        prev ? { ...prev, items: prev.items.map((item) => (item.id === updated.id ? updated : item)) } : prev,
      );
      setSavedId(updated.id);
    },
    onSettled: () => {
      setPendingId(null);
    },
  });

  const sync = useMutation({
    mutationFn: (id: string) => syncKnowledgeSource(id),
    onMutate: (id) => {
      setSyncingId(id);
      setSavedId(null);
    },
    onSuccess: (updated) => {
      client.setQueryData<Page<KnowledgeSourceDetail>>(KNOWLEDGE_SOURCES_QUERY_KEY, (prev) =>
        prev ? { ...prev, items: prev.items.map((item) => (item.id === updated.id ? updated : item)) } : prev,
      );
      setSavedId(updated.id);
    },
    onSettled: () => {
      setSyncingId(null);
    },
  });

  const toggleFolder = (source: KnowledgeSourceDetail, folder: string) => {
    const next = source.folder_filters.includes(folder)
      ? source.folder_filters.filter((f) => f !== folder)
      : [...source.folder_filters, folder];
    update.mutate({ id: source.id, input: { folder_filters: next } });
  };

  if (query.isPending) return <Loading label="Loading external sources" />;
  if (query.isError) return <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />;

  const sources = query.data.items;
  if (sources.length === 0) {
    return (
      <EmptyState title="No external sources configured">
        Organization-wide external knowledge sources will appear here once connected.
      </EmptyState>
    );
  }

  return (
    <section className="knowledge-section" aria-label="External sources">
      <p className="knowledge-lead">
        {canManageSources
          ? "External sources are shared across the organization. Configure folder filters, trigger manual syncs, and inspect sync errors."
          : "External sources are shared across the organization. Only an organization admin can change this list."}
      </p>

      {(update.isError || sync.isError) && <ErrorNotice error={update.error ?? sync.error} />}

      <ul className="knowledge-source-list">
        {sources.map((source) => {
          const isSaving = update.isPending && pendingId === source.id;
          const isSyncing = sync.isPending && syncingId === source.id;
          const hasError = Boolean(source.sync_error);
          const showErrorDetails = hasError && (expandedErrorId === source.id || expandedErrorId === null);

          return (
            <li key={source.id} className="knowledge-source-card">
              <div className="knowledge-source-top">
                <div className="knowledge-doc-meta">
                  <div className="knowledge-doc-title-row">
                    <strong className="knowledge-file-title">{source.name}</strong>
                    <span className="knowledge-badge knowledge-badge-disabled">{source.provider}</span>
                    <span
                      className={`knowledge-badge ${source.enabled ? "knowledge-badge-enabled" : "knowledge-badge-disabled"}`}
                    >
                      {source.enabled ? "Enabled" : "Disabled"}
                    </span>
                    {source.sync_status === "error" && (
                      <span className="knowledge-badge knowledge-badge-rejected">Sync error</span>
                    )}
                    {source.sync_status === "synced" && (
                      <span className="knowledge-badge knowledge-badge-approved">Synced</span>
                    )}
                  </div>
                  <div className="knowledge-proposal-meta">
                    <span>Org-wide</span>
                    <span>{source.docs_indexed} docs indexed</span>
                    <span className="knowledge-time">
                      Last sync:{" "}
                      <time dateTime={source.last_synced_at ?? ""} title={source.last_synced_at ?? "Never"}>
                        {formatTimestamp(source.last_synced_at)}
                      </time>
                    </span>
                  </div>
                </div>

                {canManageSources && (
                  <div className="knowledge-source-control">
                    <button
                      type="button"
                      className="button"
                      disabled={isSyncing || isSaving}
                      onClick={() => sync.mutate(source.id)}
                    >
                      {isSyncing ? "Syncing…" : "Sync now"}
                    </button>
                    <button
                      type="button"
                      role="switch"
                      aria-checked={source.enabled}
                      aria-label={`${source.name} enabled`}
                      className={source.enabled ? "button" : "button primary"}
                      disabled={isSaving || isSyncing}
                      onClick={() => update.mutate({ id: source.id, input: { enabled: !source.enabled } })}
                    >
                      {source.enabled ? "Disable" : "Enable"}
                    </button>
                    {(isSaving || isSyncing) && (
                      <span className="knowledge-save-note" role="status">
                        {isSyncing ? "Syncing…" : "Saving…"}
                      </span>
                    )}
                    {!isSaving && !isSyncing && savedId === source.id && (
                      <span className="knowledge-save-note" role="status">
                        Saved
                      </span>
                    )}
                  </div>
                )}
              </div>

              <div className="knowledge-source-folders" aria-label={`${source.name} folder filters`}>
                <span className="knowledge-alert-link-label">Folder filter:</span>
                <div className="knowledge-rule-picker">
                  {source.available_folders.map((folder) => {
                    const selected = source.folder_filters.includes(folder);
                    return canManageSources ? (
                      <button
                        key={folder}
                        type="button"
                        className={`knowledge-rule-toggle ${selected ? "linked" : ""}`}
                        aria-pressed={selected}
                        aria-label={`${source.name} folder ${folder}`}
                        disabled={isSaving}
                        onClick={() => toggleFolder(source, folder)}
                      >
                        {selected ? "✓ " : "+ "}
                        {folder}
                      </button>
                    ) : (
                      selected && (
                        <span key={folder} className="knowledge-rule-chip">
                          {folder}
                        </span>
                      )
                    );
                  })}
                </div>
              </div>

              {source.sync_error && (
                <div className="knowledge-sync-error" role="region" aria-label={`${source.name} sync error details`}>
                  <div className="knowledge-sync-error-head">
                    <strong className="error-text">Sync error: {source.sync_error.code}</strong>
                    <button
                      type="button"
                      className="knowledge-file-link"
                      onClick={() => setExpandedErrorId(showErrorDetails ? "__none__" : source.id)}
                    >
                      {showErrorDetails ? "Hide details" : "Show details"}
                    </button>
                  </div>
                  {showErrorDetails && (
                    <div className="knowledge-sync-error-body">
                      <p>{source.sync_error.message}</p>
                      {source.sync_error.failed_path && (
                        <p className="muted">
                          Failing path: <code className="knowledge-code">{source.sync_error.failed_path}</code>
                        </p>
                      )}
                      <p className="muted">Occurred {formatTimestamp(source.sync_error.occurred_at)}</p>
                    </div>
                  )}
                </div>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
