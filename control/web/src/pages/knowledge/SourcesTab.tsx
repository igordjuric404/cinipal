import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import type { Page } from "../../api/client";
import { type KnowledgeSource, listKnowledgeSources, setKnowledgeSource } from "../../api/knowledge";
import { can, useMe } from "../../auth/session";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";

export const KNOWLEDGE_SOURCES_QUERY_KEY = ["knowledge", "sources"] as const;

export function SourcesTab() {
  const me = useMe();
  const canManageSources = can(me, "connections.manage");
  const client = useQueryClient();
  const [pendingId, setPendingId] = useState<string | null>(null);
  const [savedId, setSavedId] = useState<string | null>(null);

  const query = useQuery({
    queryKey: KNOWLEDGE_SOURCES_QUERY_KEY,
    queryFn: listKnowledgeSources,
  });

  const update = useMutation({
    mutationFn: ({ id, enabled }: { id: string; enabled: boolean }) => setKnowledgeSource(id, enabled),
    onMutate: ({ id }) => {
      setPendingId(id);
      setSavedId(null);
    },
    onSuccess: (updated) => {
      client.setQueryData<Page<KnowledgeSource>>(KNOWLEDGE_SOURCES_QUERY_KEY, (prev) =>
        prev ? { ...prev, items: prev.items.map((item) => (item.id === updated.id ? updated : item)) } : prev,
      );
      setSavedId(updated.id);
    },
    onSettled: () => {
      setPendingId(null);
    },
  });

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
          ? "External sources are shared across the organization. Choose which sources investigations may read."
          : "External sources are shared across the organization. Only an organization admin can change this list."}
      </p>

      {update.isError && <ErrorNotice error={update.error} />}

      <div className="knowledge-table-wrap">
        <table className="knowledge-table">
          <thead>
            <tr>
              <th scope="col">Source</th>
              <th scope="col">Scope</th>
              <th scope="col">Status</th>
              {canManageSources && <th scope="col">Manage</th>}
            </tr>
          </thead>
          <tbody>
            {sources.map((source) => {
              const isSaving = update.isPending && pendingId === source.id;
              return (
                <tr key={source.id}>
                  <td>
                    <span className="knowledge-file-title">{source.name}</span>
                  </td>
                  <td>
                    <span className="muted">Org-wide</span>
                  </td>
                  <td>
                    <span
                      className={`knowledge-badge ${source.enabled ? "knowledge-badge-enabled" : "knowledge-badge-disabled"}`}
                    >
                      {source.enabled ? "Enabled" : "Disabled"}
                    </span>
                  </td>
                  {canManageSources && (
                    <td>
                      <div className="knowledge-source-control">
                        <button
                          type="button"
                          role="switch"
                          aria-checked={source.enabled}
                          aria-label={`${source.name} enabled`}
                          className={source.enabled ? "button" : "button primary"}
                          disabled={isSaving}
                          onClick={() => update.mutate({ id: source.id, enabled: !source.enabled })}
                        >
                          {source.enabled ? "Disable" : "Enable"}
                        </button>
                        {isSaving && (
                          <span className="knowledge-save-note" role="status">
                            Saving…
                          </span>
                        )}
                        {!isSaving && savedId === source.id && (
                          <span className="knowledge-save-note" role="status">
                            Saved
                          </span>
                        )}
                      </div>
                    </td>
                  )}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
