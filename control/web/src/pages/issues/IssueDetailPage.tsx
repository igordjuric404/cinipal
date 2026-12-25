import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { Link, useParams } from "react-router";
import { useFormatTime } from "../../app/time";
import { PageHeader } from "../../ui/PageHeader";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import {
  addIssueComment,
  createIssueFollowUp,
  deleteIssueFollowUp,
  getIssue,
  ISSUE_STATUS_ORDER,
  type IssueSeverity,
  type IssueStatus,
  sendIssueChatMessage,
  type TimelineEventKind,
  toggleIssueFollowUp,
  updateIssueStatus,
} from "./api";

const SEVERITY_LABEL: Record<IssueSeverity, string> = {
  critical: "Critical",
  high: "High",
  medium: "Medium",
  low: "Low",
};

const STATUS_LABEL: Record<IssueStatus, string> = {
  open: "Open",
  investigating: "Investigating",
  fixing: "Fixing",
  monitoring: "Monitoring",
  resolved: "Resolved",
};

const KIND_LABEL: Record<TimelineEventKind, string> = {
  alert: "Alert",
  investigation: "Investigation",
  pr: "PR",
  deploy: "Deploy",
  comment: "Comment",
};

const QUICK_PROMPTS = [
  "Summarize fix status",
  "Check post-deploy metrics",
  "Draft customer update",
];

export function IssueDetailPage() {
  const { id = "" } = useParams();
  const queryClient = useQueryClient();
  const formatTime = useFormatTime();

  const [timelineFilter, setTimelineFilter] = useState<TimelineEventKind | "all">("all");
  const [commentText, setCommentText] = useState("");
  const [chatText, setChatText] = useState("");
  const [followUpTitle, setFollowUpTitle] = useState("");
  const [followUpCadence, setFollowUpCadence] = useState("Every 4 hours");
  const [followUpDestination, setFollowUpDestination] = useState("Slack #commerce-oncall");

  const queryKey = ["issues", "detail", id];

  const issueQuery = useQuery({
    queryKey,
    queryFn: () => getIssue(id),
    enabled: Boolean(id),
  });

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey });
    void queryClient.invalidateQueries({ queryKey: ["issues", "list"] });
    void queryClient.invalidateQueries({ queryKey: ["issues", "all-summary"] });
  };

  const statusMutation = useMutation({
    mutationFn: (nextStatus: IssueStatus) => updateIssueStatus(id, nextStatus),
    onSuccess: (updated) => {
      queryClient.setQueryData(queryKey, updated);
      void queryClient.invalidateQueries({ queryKey: ["issues", "list"] });
      void queryClient.invalidateQueries({ queryKey: ["issues", "all-summary"] });
    },
  });

  const commentMutation = useMutation({
    mutationFn: (body: string) => addIssueComment(id, body),
    onSuccess: () => {
      setCommentText("");
      invalidate();
    },
  });

  const chatMutation = useMutation({
    mutationFn: (content: string) => sendIssueChatMessage(id, content),
    onSuccess: () => {
      setChatText("");
      invalidate();
    },
  });

  const createFollowUpMutation = useMutation({
    mutationFn: (input: { title: string; cadence: string; destination: string }) => createIssueFollowUp(id, input),
    onSuccess: () => {
      setFollowUpTitle("");
      invalidate();
    },
  });

  const toggleFollowUpMutation = useMutation({
    mutationFn: ({ followUpId, enabled }: { followUpId: string; enabled: boolean }) =>
      toggleIssueFollowUp(id, followUpId, enabled),
    onSuccess: invalidate,
  });

  const deleteFollowUpMutation = useMutation({
    mutationFn: (followUpId: string) => deleteIssueFollowUp(id, followUpId),
    onSuccess: invalidate,
  });

  const filteredTimeline = useMemo(() => {
    const events = issueQuery.data?.timeline ?? [];
    const sorted = [...events].sort((a, b) => Date.parse(b.timestamp) - Date.parse(a.timestamp));
    if (timelineFilter === "all") return sorted;
    return sorted.filter((event) => event.kind === timelineFilter);
  }, [issueQuery.data?.timeline, timelineFilter]);

  if (issueQuery.isPending) return <Loading label="Loading issue" />;
  if (issueQuery.isError) {
    return <ErrorNotice error={issueQuery.error} onRetry={() => void issueQuery.refetch()} />;
  }

  const issue = issueQuery.data;
  const currentStageIndex = ISSUE_STATUS_ORDER.indexOf(issue.status);

  const handleCommentSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!commentText.trim()) return;
    commentMutation.mutate(commentText.trim());
  };

  const handleChatSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!chatText.trim()) return;
    chatMutation.mutate(chatText.trim());
  };

  const handleFollowUpSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!followUpTitle.trim()) return;
    createFollowUpMutation.mutate({
      title: followUpTitle.trim(),
      cadence: followUpCadence.trim() || "Every 4 hours",
      destination: followUpDestination.trim() || "Slack #incidents",
    });
  };

  return (
    <div className="issue-detail">
      <div>
        <Link to="/issues" className="issue-back-link">
          ← Back to Issues
        </Link>
      </div>

      <PageHeader
        title={`${issue.key}: ${issue.title}`}
        actions={
          <div className="issue-counts">
            <span className={`issue-pill issue-sev-${issue.severity}`}>{SEVERITY_LABEL[issue.severity]}</span>
            <span className={`issue-pill issue-status-${issue.status}`}>{STATUS_LABEL[issue.status]}</span>
            <span className="issue-service-pill">{issue.service}</span>
          </div>
        }
      />

      <p className="issue-summary">{issue.summary}</p>

      <section className="issue-stepper-card" aria-label="Fix progress stepper">
        <div className="issue-panel-header">
          <h2>Fix progress</h2>
          <span className="muted" style={{ fontSize: 13 }}>
            Click a stage to update issue status
          </span>
        </div>
        <div className="issue-stepper" role="group" aria-label="Issue fix stages">
          {ISSUE_STATUS_ORDER.map((stage, index) => {
            const isDone = index < currentStageIndex;
            const isCurrent = index === currentStageIndex;
            const stamp = issue.stage_timestamps[stage];
            return (
              <button
                key={stage}
                type="button"
                aria-current={isCurrent ? "step" : undefined}
                disabled={statusMutation.isPending}
                className={`issue-step-btn ${isDone ? "is-done" : ""} ${isCurrent ? "is-current" : ""}`}
                onClick={() => statusMutation.mutate(stage)}
              >
                <span className="issue-step-head">
                  <span className="issue-step-index">{isDone ? "✓" : index + 1}</span>
                  <span>{STATUS_LABEL[stage]}</span>
                </span>
                <span className="issue-step-time">{stamp ? formatTime(stamp) : "Not reached"}</span>
              </button>
            );
          })}
        </div>
      </section>

      <div className="issue-detail-grid">
        <section className="issue-panel" aria-label="Unified issue timeline">
          <div className="issue-panel-header">
            <h2>Unified timeline</h2>
            <div className="issue-filter-chips" role="group" aria-label="Filter timeline events">
              {(["all", "alert", "investigation", "pr", "deploy", "comment"] as const).map((kind) => (
                <button
                  key={kind}
                  type="button"
                  className="issue-chip"
                  aria-pressed={timelineFilter === kind}
                  onClick={() => setTimelineFilter(kind)}
                >
                  {kind === "all" ? "All" : `${KIND_LABEL[kind]}s`}
                </button>
              ))}
            </div>
          </div>

          {filteredTimeline.length === 0 ? (
            <EmptyState title="No timeline events for this filter">
              Switch back to All to inspect every alert, investigation, PR, deploy, and comment.
            </EmptyState>
          ) : (
            <ul className="issue-timeline">
              {filteredTimeline.map((event) => (
                <li key={event.id} className={`issue-timeline-item kind-${event.kind}`}>
                  <div className="issue-timeline-head">
                    <div className="issue-timeline-title">
                      <span className="issue-kind-tag">{KIND_LABEL[event.kind]}</span>
                      <span>{event.title}</span>
                    </div>
                    <time dateTime={event.timestamp} className="muted" style={{ fontSize: 12 }}>
                      {formatTime(event.timestamp)}
                    </time>
                  </div>
                  <p className="issue-timeline-body">{event.body}</p>
                  <div className="issue-timeline-meta">
                    <span>By {event.actor}</span>
                    {event.meta?.investigation_id && (
                      <Link to={`/investigations/${event.meta.investigation_id}`}>
                        Open {event.meta.investigation_id}
                      </Link>
                    )}
                    {event.meta?.pr_url && (
                      <a href={event.meta.pr_url} target="_blank" rel="noreferrer">
                        {event.meta.pr_repo}#{event.meta.pr_number} ({event.meta.pr_state} · {event.meta.diff_stats})
                      </a>
                    )}
                    {event.meta?.deploy_env && (
                      <span>
                        {event.meta.deploy_env} · <code>{event.meta.deploy_sha}</code> ({event.meta.deploy_state})
                      </span>
                    )}
                    {event.meta?.alert_state && <span>Alert state: {event.meta.alert_state}</span>}
                  </div>
                </li>
              ))}
            </ul>
          )}

          <form className="issue-comment-form" onSubmit={handleCommentSubmit}>
            <label htmlFor="issue-comment-input" style={{ fontSize: 13, fontWeight: 600 }}>
              Add timeline comment
            </label>
            <textarea
              id="issue-comment-input"
              className="issues-textarea"
              placeholder="Share rollout notes, mitigation findings, or handoff context…"
              value={commentText}
              onChange={(e) => setCommentText(e.target.value)}
            />
            <div className="issue-form-actions">
              <button type="submit" className="button primary" disabled={commentMutation.isPending || !commentText.trim()}>
                {commentMutation.isPending ? "Posting…" : "Post comment"}
              </button>
            </div>
          </form>
        </section>

        <div className="issue-detail-side">
          <section className="issue-panel" aria-label="Issue chat">
            <div className="issue-panel-header">
              <h2>Issue chat</h2>
              <span className="muted" style={{ fontSize: 12 }}>
                Scoped to {issue.key}
              </span>
            </div>

            <div className="issue-quick-prompts">
              {QUICK_PROMPTS.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  className="issue-chip"
                  disabled={chatMutation.isPending}
                  onClick={() => chatMutation.mutate(prompt)}
                >
                  {prompt}
                </button>
              ))}
            </div>

            {issue.chat.length === 0 ? (
              <p className="muted" style={{ fontSize: 13 }}>
                Ask Cinipal about root cause, deploy safety, or stakeholder updates for {issue.key}.
              </p>
            ) : (
              <ul className="issue-chat-list" aria-label="Issue chat messages">
                {issue.chat.map((msg) => (
                  <li key={msg.id} className={`issue-chat-msg is-${msg.role}`}>
                    <div className="issue-chat-msg-head">
                      <strong>{msg.author}</strong>
                      <time dateTime={msg.created_at}>{formatTime(msg.created_at)}</time>
                    </div>
                    <p>{msg.content}</p>
                    {msg.references && msg.references.length > 0 && (
                      <div className="issue-chat-refs">
                        {msg.references.map((ref) => (
                          <span key={ref} className="issue-chat-ref">
                            {ref}
                          </span>
                        ))}
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            )}

            <form className="issue-chat-composer" onSubmit={handleChatSubmit}>
              <input
                aria-label="Ask Cinipal about this issue"
                className="issues-input"
                placeholder={`Ask Cinipal about ${issue.key}…`}
                value={chatText}
                onChange={(e) => setChatText(e.target.value)}
              />
              <button type="submit" className="button primary" disabled={chatMutation.isPending || !chatText.trim()}>
                {chatMutation.isPending ? "Sending…" : "Send"}
              </button>
            </form>
          </section>

          <section className="issue-panel" aria-label="Scheduled follow-ups">
            <div className="issue-panel-header">
              <h2>Scheduled follow-ups</h2>
              <span className="issue-count-chip">{issue.follow_ups.length}</span>
            </div>

            {issue.follow_ups.length === 0 ? (
              <p className="muted" style={{ fontSize: 13 }}>
                No scheduled verification checks yet. Add one below to monitor recovery automatically.
              </p>
            ) : (
              <ul className="issue-followup-list">
                {issue.follow_ups.map((fu) => (
                  <li key={fu.id} className={`issue-followup-item ${fu.enabled ? "" : "is-paused"}`}>
                    <div className="issue-followup-top">
                      <div>
                        <p className="issue-followup-title">{fu.title}</p>
                        <p className="muted" style={{ fontSize: 12 }}>
                          {fu.cadence} · {fu.destination} · {fu.enabled ? "Active" : "Paused"}
                        </p>
                      </div>
                      <div className="issue-followup-actions">
                        <button
                          type="button"
                          className="button small"
                          disabled={toggleFollowUpMutation.isPending}
                          onClick={() => toggleFollowUpMutation.mutate({ followUpId: fu.id, enabled: !fu.enabled })}
                        >
                          {fu.enabled ? "Pause" : "Resume"}
                        </button>
                        <button
                          type="button"
                          className="button small danger"
                          disabled={deleteFollowUpMutation.isPending}
                          onClick={() => deleteFollowUpMutation.mutate(fu.id)}
                        >
                          Delete
                        </button>
                      </div>
                    </div>
                    {fu.last_result && (
                      <p className="muted" style={{ fontSize: 12 }}>
                        Last check: {fu.last_result}
                      </p>
                    )}
                  </li>
                ))}
              </ul>
            )}

            <form className="issue-followup-form" onSubmit={handleFollowUpSubmit}>
              <label htmlFor="followup-title" style={{ fontSize: 13, fontWeight: 600 }}>
                Schedule follow-up check
              </label>
              <input
                id="followup-title"
                className="issues-input"
                placeholder="e.g. Confirm p99 latency stays below 250ms"
                value={followUpTitle}
                onChange={(e) => setFollowUpTitle(e.target.value)}
              />
              <div className="issue-form-row">
                <input
                  aria-label="Follow-up cadence"
                  className="issues-input"
                  placeholder="Cadence (e.g. Every 4 hours)"
                  value={followUpCadence}
                  onChange={(e) => setFollowUpCadence(e.target.value)}
                />
                <input
                  aria-label="Follow-up destination"
                  className="issues-input"
                  placeholder="Destination (e.g. Slack #oncall)"
                  value={followUpDestination}
                  onChange={(e) => setFollowUpDestination(e.target.value)}
                />
              </div>
              <div className="issue-form-actions">
                <button
                  type="submit"
                  className="button primary"
                  disabled={createFollowUpMutation.isPending || !followUpTitle.trim()}
                >
                  {createFollowUpMutation.isPending ? "Scheduling…" : "Add follow-up"}
                </button>
              </div>
            </form>
          </section>

          <section className="issue-panel" aria-label="Linked investigations and alerts">
            <h2>Linked investigations ({issue.linked_investigations.length})</h2>
            <ul className="issue-linked-list">
              {issue.linked_investigations.map((inv) => (
                <li key={inv.id} className="issue-linked-row">
                  <Link to={`/investigations/${inv.id}`}>{inv.title}</Link>
                  <span className="issue-kind-tag">{inv.status}</span>
                </li>
              ))}
            </ul>
            <h2 style={{ marginTop: 6 }}>Linked alerts ({issue.linked_alerts.length})</h2>
            <ul className="issue-linked-list">
              {issue.linked_alerts.map((alert) => (
                <li key={alert.id} className="issue-linked-row">
                  <span>{alert.name}</span>
                  <span className={`issue-pill issue-sev-${alert.severity}`}>{alert.state}</span>
                </li>
              ))}
            </ul>
          </section>
        </div>
      </div>
    </div>
  );
}
