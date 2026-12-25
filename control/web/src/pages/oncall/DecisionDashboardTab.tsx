import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useMemo, useState } from "react";
import { Link } from "react-router";
import { useFormatTime } from "../../app/time";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import {
  actOnIncident,
  addPagerNote,
  getOnCallDashboard,
  type OnCallDecision,
  type OnCallIncident,
  type OnCallStatus,
} from "./api";

export const ONCALL_DASHBOARD_KEY = ["oncall", "dashboard"] as const;

const DECISION_LABEL: Record<OnCallDecision, string> = {
  escalated: "Escalated",
  auto_handled: "Auto-handled",
  suppressed: "Suppressed",
};

const STATUS_LABEL: Record<OnCallStatus, string> = {
  open: "Open",
  acknowledged: "Acknowledged",
  resolved: "Resolved",
};

function IncidentCard({
  incident,
  onAction,
  onAddNote,
  acting,
}: {
  incident: OnCallIncident;
  onAction: (id: string, action: "acknowledge" | "resolve" | "reopen") => void;
  onAddNote: (id: string, text: string) => Promise<unknown>;
  acting: boolean;
}) {
  const formatTime = useFormatTime();
  const [notesOpen, setNotesOpen] = useState(incident.status !== "resolved" && incident.pagerNotes.length > 0);
  const [noteText, setNoteText] = useState("");

  const handleNoteSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!noteText.trim()) return;
    await onAddNote(incident.id, noteText.trim());
    setNoteText("");
    setNotesOpen(true);
  };

  return (
    <article className={`oc-card oc-card-${incident.decision}`}>
      <div className="oc-card-head">
        <div className="oc-card-badges">
          <span className={`oc-decision-pill oc-decision-${incident.decision}`}>
            {DECISION_LABEL[incident.decision]}
          </span>
          <span className={`oc-sev-pill oc-sev-${incident.severity}`}>{incident.severity}</span>
          <span className={`oc-status-pill oc-status-${incident.status}`}>{STATUS_LABEL[incident.status]}</span>
          <code className="oc-code-pill">{incident.service}</code>
          <span className="muted oc-source">{incident.source}</span>
        </div>
        <time className="muted oc-time" dateTime={incident.triggeredAt}>
          {formatTime(incident.triggeredAt)}
        </time>
      </div>

      <div className="oc-card-main">
        <h3 className="oc-card-title">{incident.title}</h3>
        <p className="oc-decision-reason">{incident.decisionReason}</p>
        <div className="oc-card-meta">
          <span className="muted">
            Responder: <strong>{incident.responder}</strong>
          </span>
          {incident.investigationId && (
            <Link to={`/investigations/${incident.investigationId}`}>
              View investigation {incident.investigationId}
            </Link>
          )}
        </div>
      </div>

      <div className="oc-card-actions">
        <div className="oc-action-group">
          {incident.status === "open" && (
            <button
              type="button"
              className="button"
              disabled={acting}
              onClick={() => onAction(incident.id, "acknowledge")}
            >
              Acknowledge
            </button>
          )}
          {incident.status !== "resolved" ? (
            <button
              type="button"
              className="button primary"
              disabled={acting}
              onClick={() => onAction(incident.id, "resolve")}
            >
              Resolve
            </button>
          ) : (
            <button
              type="button"
              className="button"
              disabled={acting}
              onClick={() => onAction(incident.id, "reopen")}
            >
              Reopen
            </button>
          )}
        </div>

        <button
          type="button"
          className="oc-notes-toggle"
          aria-expanded={notesOpen}
          onClick={() => setNotesOpen((v) => !v)}
        >
          Pager notes ({incident.pagerNotes.length})
        </button>
      </div>

      {notesOpen && (
        <div className="oc-notes-drawer" aria-label={`Pager notes for ${incident.title}`}>
          {incident.pagerNotes.length === 0 ? (
            <p className="muted oc-notes-empty">No pager notes yet. Add handoff context for the next responder.</p>
          ) : (
            <ul className="oc-notes-list">
              {incident.pagerNotes.map((note) => (
                <li key={note.id} className="oc-note-item">
                  <div className="oc-note-head">
                    <strong>{note.author}</strong>
                    <time className="muted" dateTime={note.createdAt}>
                      {formatTime(note.createdAt)}
                    </time>
                  </div>
                  <p>{note.text}</p>
                </li>
              ))}
            </ul>
          )}

          <form className="oc-note-form" onSubmit={(event) => void handleNoteSubmit(event)}>
            <input
              type="text"
              aria-label={`Add pager note for ${incident.title}`}
              placeholder="Add pager note or handoff update…"
              value={noteText}
              onChange={(event) => setNoteText(event.target.value)}
            />
            <button type="submit" className="button" disabled={acting}>
              Add note
            </button>
          </form>
        </div>
      )}
    </article>
  );
}

export function DecisionDashboardTab() {
  const queryClient = useQueryClient();
  const [decisionFilter, setDecisionFilter] = useState<OnCallDecision | "all">("all");
  const [statusFilter, setStatusFilter] = useState<OnCallStatus | "all">("all");
  const [search, setSearch] = useState("");

  const query = useQuery({
    queryKey: ONCALL_DASHBOARD_KEY,
    queryFn: getOnCallDashboard,
  });

  const actionMutation = useMutation({
    mutationFn: ({ id, action }: { id: string; action: "acknowledge" | "resolve" | "reopen" }) =>
      actOnIncident(id, action),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ONCALL_DASHBOARD_KEY });
    },
  });

  const noteMutation = useMutation({
    mutationFn: ({ id, text }: { id: string; text: string }) => addPagerNote(id, text),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ONCALL_DASHBOARD_KEY });
    },
  });

  const incidents = query.data?.items ?? [];

  const filtered = useMemo(() => {
    const term = search.trim().toLowerCase();
    return incidents.filter((item) => {
      if (decisionFilter !== "all" && item.decision !== decisionFilter) return false;
      if (statusFilter !== "all" && item.status !== statusFilter) return false;
      if (!term) return true;
      return (
        item.title.toLowerCase().includes(term) ||
        item.service.toLowerCase().includes(term) ||
        item.decisionReason.toLowerCase().includes(term) ||
        item.responder.toLowerCase().includes(term)
      );
    });
  }, [incidents, decisionFilter, statusFilter, search]);

  if (query.isPending) return <Loading label="Loading on-call decisions" />;
  if (query.isError) return <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />;

  const { counts } = query.data;

  return (
    <div className="oc-dashboard">
      <div className="oc-kpi-strip" role="group" aria-label="Quick filter by on-call decision">
        <button
          type="button"
          className={`oc-kpi-card ${decisionFilter === "all" ? "is-selected" : ""}`}
          aria-pressed={decisionFilter === "all"}
          onClick={() => setDecisionFilter("all")}
        >
          <span className="oc-kpi-label">All decisions</span>
          <strong className="oc-kpi-value">{counts.all}</strong>
          <span className="muted oc-kpi-sub">{counts.open} active</span>
        </button>
        <button
          type="button"
          className={`oc-kpi-card oc-kpi-escalated ${decisionFilter === "escalated" ? "is-selected" : ""}`}
          aria-pressed={decisionFilter === "escalated"}
          onClick={() => setDecisionFilter(decisionFilter === "escalated" ? "all" : "escalated")}
        >
          <span className="oc-kpi-label">Escalated</span>
          <strong className="oc-kpi-value">{counts.escalated}</strong>
          <span className="muted oc-kpi-sub">Paged human responder</span>
        </button>
        <button
          type="button"
          className={`oc-kpi-card oc-kpi-auto ${decisionFilter === "auto_handled" ? "is-selected" : ""}`}
          aria-pressed={decisionFilter === "auto_handled"}
          onClick={() => setDecisionFilter(decisionFilter === "auto_handled" ? "all" : "auto_handled")}
        >
          <span className="oc-kpi-label">Auto-handled</span>
          <strong className="oc-kpi-value">{counts.auto_handled}</strong>
          <span className="muted oc-kpi-sub">Mitigated by Cinipal</span>
        </button>
        <button
          type="button"
          className={`oc-kpi-card oc-kpi-suppressed ${decisionFilter === "suppressed" ? "is-selected" : ""}`}
          aria-pressed={decisionFilter === "suppressed"}
          onClick={() => setDecisionFilter(decisionFilter === "suppressed" ? "all" : "suppressed")}
        >
          <span className="oc-kpi-label">Suppressed</span>
          <strong className="oc-kpi-value">{counts.suppressed}</strong>
          <span className="muted oc-kpi-sub">Filtered noise</span>
        </button>
      </div>

      <div className="oc-toolbar">
        <input
          type="search"
          className="oc-search-input"
          aria-label="Search on-call incidents"
          placeholder="Search incidents, services, or decision rationale…"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
        <div className="oc-filter-group" role="group" aria-label="Filter by incident status">
          {(["all", "open", "acknowledged", "resolved"] as const).map((status) => (
            <button
              key={status}
              type="button"
              className={`oc-filter-pill ${statusFilter === status ? "is-active" : ""}`}
              aria-pressed={statusFilter === status}
              onClick={() => setStatusFilter(status)}
            >
              {status === "all" ? "All statuses" : STATUS_LABEL[status]}
            </button>
          ))}
        </div>
      </div>

      {filtered.length === 0 ? (
        <EmptyState title="No matching on-call decisions">
          Adjust the decision or status filter to inspect other alerts.
        </EmptyState>
      ) : (
        <div className="oc-list">
          {filtered.map((incident) => (
            <IncidentCard
              key={incident.id}
              incident={incident}
              acting={actionMutation.isPending || noteMutation.isPending}
              onAction={(id, action) => actionMutation.mutate({ id, action })}
              onAddNote={(id, text) => noteMutation.mutateAsync({ id, text })}
            />
          ))}
        </div>
      )}
    </div>
  );
}
