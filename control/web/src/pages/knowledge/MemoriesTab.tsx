import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";
import type { Page } from "../../api/client";
import { can, useMe } from "../../auth/session";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import {
  decideMemory,
  downloadMemory,
  listMemories,
  type MemoryRow,
} from "./bankApi";

export const KNOWLEDGE_MEMORIES_QUERY_KEY = ["knowledge", "memories"] as const;

const STATUS_LABELS: Record<MemoryRow["status"], string> = {
  pending: "Pending",
  approved: "Approved",
  rejected: "Rejected",
};

export function MemoriesTab() {
  const me = useMe();
  const canWrite = can(me, "knowledge.write");
  const client = useQueryClient();
  const [pendingId, setPendingId] = useState<string | null>(null);

  const query = useQuery({
    queryKey: KNOWLEDGE_MEMORIES_QUERY_KEY,
    queryFn: listMemories,
  });

  const decide = useMutation({
    mutationFn: ({ id, action }: { id: string; action: "approve" | "reject" }) => decideMemory(id, action),
    onMutate: ({ id }) => setPendingId(id),
    onSuccess: (updated) => {
      client.setQueryData<Page<MemoryRow>>(KNOWLEDGE_MEMORIES_QUERY_KEY, (prev) =>
        prev ? { ...prev, items: prev.items.map((item) => (item.id === updated.id ? updated : item)) } : prev,
      );
    },
    onSettled: () => setPendingId(null),
  });

  if (query.isPending) return <Loading label="Loading memories" />;
  if (query.isError) return <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />;

  const items = query.data.items;
  if (items.length === 0) {
    return (
      <EmptyState title="No memories yet">
        Memories proposed during investigations appear here for review.
      </EmptyState>
    );
  }

  return (
    <section className="knowledge-section" aria-label="Memories">
      <p className="knowledge-lead">
        Approve, reject or download a memory. An approved memory keeps a link to the investigation that produced it.
      </p>
      {decide.isError && <ErrorNotice error={decide.error} />}
      <ul className="knowledge-proposal-list">
        {items.map((memory) => {
          const isSaving = decide.isPending && pendingId === memory.id;
          return (
            <li key={memory.id} className="knowledge-proposal-card">
              <div className="knowledge-proposal-top">
                <div>
                  <p className="knowledge-proposal-text">{memory.title}</p>
                  <p>{memory.text}</p>
                </div>
                <span className={`knowledge-badge knowledge-badge-${memory.status}`}>{STATUS_LABELS[memory.status]}</span>
              </div>
              <div className="knowledge-proposal-footer">
                <div className="knowledge-proposal-meta">
                  {memory.status === "approved" && memory.related_investigation && (
                    <span>
                      Related investigation:{" "}
                      <Link to={memory.related_investigation.href}>{memory.related_investigation.id}</Link>
                    </span>
                  )}
                </div>
                <div className="knowledge-proposal-actions">
                  {memory.status === "pending" && canWrite && (
                    <>
                      <button
                        type="button"
                        className="button primary"
                        disabled={isSaving}
                        onClick={() => decide.mutate({ id: memory.id, action: "approve" })}
                      >
                        {isSaving ? "Saving…" : "Approve"}
                      </button>
                      <button
                        type="button"
                        className="button"
                        disabled={isSaving}
                        onClick={() => decide.mutate({ id: memory.id, action: "reject" })}
                      >
                        Reject
                      </button>
                    </>
                  )}
                  <button
                    type="button"
                    className="button"
                    onClick={() => void downloadMemory(memory.id, memory.path)}
                  >
                    Download
                  </button>
                </div>
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
