import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router";
import type { Page } from "../../api/client";
import { can, useMe } from "../../auth/session";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import {
  listMemoryProposalsWithDiff,
  type MemoryProposalWithDiff,
  reviewMemoryProposalWithDiff,
} from "./api";
import { DiffView } from "./markdown";

export const KNOWLEDGE_PROPOSALS_QUERY_KEY = ["knowledge", "proposals"] as const;

type ProposalStatus = MemoryProposalWithDiff["status"];

const ALL_STATUSES: ProposalStatus[] = ["pending", "approved", "rejected"];

const STATUS_LABELS: Record<ProposalStatus, string> = {
  pending: "Pending",
  approved: "Approved",
  rejected: "Rejected",
};

function formatTimestamp(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

export function ProposalsTab() {
  const me = useMe();
  const canWrite = can(me, "knowledge.write");
  const client = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();
  const rawStatus = searchParams.get("status") ?? "";
  const statusFilter = (ALL_STATUSES as string[]).includes(rawStatus) ? (rawStatus as ProposalStatus) : "";
  const [pendingId, setPendingId] = useState<string | null>(null);
  const [diffMode, setDiffMode] = useState<"unified" | "split">("unified");

  const query = useQuery({
    queryKey: KNOWLEDGE_PROPOSALS_QUERY_KEY,
    queryFn: listMemoryProposalsWithDiff,
  });

  const review = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: "approve" | "reject" }) =>
      reviewMemoryProposalWithDiff(id, decision),
    onMutate: ({ id }) => {
      setPendingId(id);
    },
    onSuccess: (updated) => {
      client.setQueryData<Page<MemoryProposalWithDiff>>(KNOWLEDGE_PROPOSALS_QUERY_KEY, (prev) =>
        prev ? { ...prev, items: prev.items.map((item) => (item.id === updated.id ? updated : item)) } : prev,
      );
    },
    onSettled: () => {
      setPendingId(null);
    },
  });

  const filteredProposals = useMemo(() => {
    const items = query.data?.items ?? [];
    if (!statusFilter) return items;
    return items.filter((proposal) => proposal.status === statusFilter);
  }, [query.data, statusFilter]);

  const setStatusFilter = (value: string) => {
    const next = new URLSearchParams(searchParams);
    if (value) next.set("status", value);
    else next.delete("status");
    setSearchParams(next, { replace: true });
  };

  if (query.isPending) return <Loading label="Loading memory proposals" />;
  if (query.isError) return <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />;

  const allProposals = query.data.items;
  if (allProposals.length === 0) {
    return (
      <EmptyState title="No memory proposals yet">
        Learned findings proposed after investigations will appear here for review.
      </EmptyState>
    );
  }

  return (
    <section className="knowledge-section" aria-label="Memory proposals">
      <p className="knowledge-lead">
        Review findings learned during investigations with unified or side-by-side diffs before approving or rejecting.
      </p>

      <div className="knowledge-filters" role="search" aria-label="Filter memory proposals">
        <label className="knowledge-filter">
          <span>Status</span>
          <select
            className="knowledge-select"
            aria-label="Filter by proposal status"
            value={statusFilter}
            onChange={(event) => setStatusFilter(event.target.value)}
          >
            <option value="">All statuses</option>
            {ALL_STATUSES.map((status) => (
              <option key={status} value={status}>
                {STATUS_LABELS[status]}
              </option>
            ))}
          </select>
        </label>

        {statusFilter && (
          <button type="button" className="button" onClick={() => setStatusFilter("")}>
            Clear filters
          </button>
        )}
      </div>

      {review.isError && <ErrorNotice error={review.error} />}

      {filteredProposals.length === 0 ? (
        <EmptyState title="No matching memory proposals">No proposals match the selected status.</EmptyState>
      ) : (
        <ul className="knowledge-proposal-list">
          {filteredProposals.map((proposal) => {
            const isSaving = review.isPending && pendingId === proposal.id;
            return (
              <li key={proposal.id} className="knowledge-proposal-card">
                <div className="knowledge-proposal-top">
                  <p className="knowledge-proposal-text">{proposal.text}</p>
                  <span className={`knowledge-badge knowledge-badge-${proposal.status}`}>
                    {STATUS_LABELS[proposal.status]}
                  </span>
                </div>

                {proposal.diff && <DiffView diff={proposal.diff} mode={diffMode} onModeChange={setDiffMode} />}

                <div className="knowledge-proposal-footer">
                  <div className="knowledge-proposal-meta">
                    <span>
                      Investigation:{" "}
                      <Link to={`/investigations/${proposal.investigation_id}`}>{proposal.investigation_id}</Link>
                    </span>
                    <span className="knowledge-time">
                      Proposed{" "}
                      <time dateTime={proposal.created_at} title={proposal.created_at}>
                        {formatTimestamp(proposal.created_at)}
                      </time>
                    </span>
                    {proposal.reviewed_by && (
                      <span>
                        Reviewed by{" "}
                        <strong title={proposal.reviewed_by.id}>{proposal.reviewed_by.email}</strong> (
                        <code className="knowledge-code">{proposal.reviewed_by.id}</code>)
                      </span>
                    )}
                  </div>

                  {proposal.status === "pending" && canWrite && (
                    <div className="knowledge-proposal-actions">
                      <button
                        type="button"
                        className="button primary"
                        disabled={isSaving}
                        onClick={() => review.mutate({ id: proposal.id, decision: "approve" })}
                      >
                        {isSaving ? "Saving…" : "Approve"}
                      </button>
                      <button
                        type="button"
                        className="button"
                        disabled={isSaving}
                        onClick={() => review.mutate({ id: proposal.id, decision: "reject" })}
                      >
                        Reject
                      </button>
                    </div>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
