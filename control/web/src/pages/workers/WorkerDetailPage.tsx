import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { useFormatTime } from "../../app/time";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import {
  deleteWorker,
  getWorker,
  postWorkerChannelMessage,
  saveWorkerSchedule,
  type ScratchpadCitation,
  sendWorkerPrivateMessage,
  togglePinWorker,
  updateWorker,
  type WorkerDetail,
} from "./api";
import { SparklineCard } from "./SparklineCard";
import { STATUS_META } from "./WorkersConsolePage";
import { EditWorkerModal, PLATFORM_LABEL, WORKERS_QUERY_KEY } from "./WorkersModals";

type DetailTab = "overview" | "alerts" | "feed" | "chat" | "schedules";

const QUICK_PROMPTS = [
  "Summarize current root cause & confidence",
  "What is the safest rollback or mitigation?",
  "Compare current metrics against 7-day baseline",
];

export function WorkerDetailPage() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const formatTime = useFormatTime();

  const [tab, setTab] = useState<DetailTab>("overview");
  const [selectedCitation, setSelectedCitation] = useState<ScratchpadCitation | null>(null);
  const [notesDraft, setNotesDraft] = useState("");
  const [notesSaved, setNotesSaved] = useState(false);
  const [chatInput, setChatInput] = useState("");
  const [channelInput, setChannelInput] = useState("");
  const [alertFilter, setAlertFilter] = useState<"all" | "firing" | "acknowledged" | "resolved">("all");
  const [editOpen, setEditOpen] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);

  // Schedule form
  const [schedName, setSchedName] = useState("");
  const [schedCron, setSchedCron] = useState("*/30 * * * *");
  const [schedCadence, setSchedCadence] = useState("Every 30 min");
  const [schedPrompt, setSchedPrompt] = useState("");

  const detailKey = ["workers", "detail", id] as const;

  const query = useQuery({
    queryKey: detailKey,
    queryFn: () => getWorker(id),
    enabled: Boolean(id),
  });

  const worker = query.data;

  useEffect(() => {
    if (worker) {
      setNotesDraft(worker.scratchpad.notes);
    }
  }, [worker?.id, worker?.scratchpad.notes]);

  const syncWorker = (updated: WorkerDetail) => {
    queryClient.setQueryData(detailKey, updated);
    void queryClient.invalidateQueries({ queryKey: WORKERS_QUERY_KEY });
  };

  const pinMutation = useMutation({
    mutationFn: () => togglePinWorker(id),
    onSuccess: syncWorker,
  });

  const saveNotesMutation = useMutation({
    mutationFn: () => updateWorker(id, { scratchpadNotes: notesDraft }),
    onSuccess: (updated) => {
      syncWorker(updated);
      setNotesSaved(true);
      setTimeout(() => setNotesSaved(false), 2500);
    },
  });

  const chatMutation = useMutation({
    mutationFn: (text: string) => sendWorkerPrivateMessage(id, text),
    onSuccess: (updated) => {
      syncWorker(updated);
      setChatInput("");
    },
  });

  const channelMutation = useMutation({
    mutationFn: (text: string) => postWorkerChannelMessage(id, text),
    onSuccess: (updated) => {
      syncWorker(updated);
      setChannelInput("");
    },
  });

  const scheduleMutation = useMutation({
    mutationFn: (
      payload:
        | { action: "toggle"; scheduleId: string }
        | { action: "create"; schedule: { name: string; cron: string; cadenceLabel: string; prompt: string } },
    ) => saveWorkerSchedule(id, payload),
    onSuccess: (updated, vars) => {
      syncWorker(updated);
      if (vars.action === "create") {
        setSchedName("");
        setSchedPrompt("");
      }
    },
  });

  const deleteMutation = useMutation({
    mutationFn: () => deleteWorker(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: WORKERS_QUERY_KEY });
      void navigate("/workers", { replace: true });
    },
  });

  if (query.isPending) return <Loading label="Loading worker details" />;
  if (query.isError) return <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />;
  if (!worker) {
    return (
      <EmptyState title="Worker not found">
        <Link to="/workers">Back to Workers console</Link>
      </EmptyState>
    );
  }

  const pct = Math.min(100, Math.round((worker.usage.runsUsed / Math.max(1, worker.usage.runsLimit)) * 100));
  const filteredAlerts = worker.alerts.filter((a) => alertFilter === "all" || a.state === alertFilter);

  const handleChatSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (!chatInput.trim()) return;
    chatMutation.mutate(chatInput.trim());
  };

  const handleChannelSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (!channelInput.trim()) return;
    channelMutation.mutate(channelInput.trim());
  };

  const handleScheduleSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (!schedName.trim()) return;
    scheduleMutation.mutate({
      action: "create",
      schedule: {
        name: schedName,
        cron: schedCron,
        cadenceLabel: schedCadence,
        prompt: schedPrompt,
      },
    });
  };

  return (
    <div className="wrk-detail-page">
      <nav className="wrk-breadcrumb" aria-label="Breadcrumb">
        <Link to="/workers">Workers</Link>
        <span aria-hidden="true">/</span>
        <span>{worker.name}</span>
      </nav>

      <header className="wrk-detail-header">
        <div className="wrk-detail-title-block">
          <div className="wrk-detail-title-row">
            <button
              type="button"
              className={`wrk-pin-btn ${worker.pinned ? "is-pinned" : ""}`}
              aria-label={worker.pinned ? `Unpin ${worker.name}` : `Pin ${worker.name}`}
              aria-pressed={worker.pinned}
              onClick={() => pinMutation.mutate()}
            >
              {worker.pinned ? "★" : "☆"}
            </button>
            <h1>{worker.name}</h1>
            <span className={`wrk-status-badge wrk-status-${worker.status}`}>{STATUS_META[worker.status].label}</span>
          </div>
          <div className="wrk-card-channel-row">
            <span className={`wrk-platform-badge wrk-platform-${worker.platform}`}>
              {PLATFORM_LABEL[worker.platform]}
            </span>
            <span className="wrk-channel-name">{worker.channelName}</span>
            <span className="muted">·</span>
            <span className="muted">{worker.services.join(", ")}</span>
          </div>
          <p className="muted wrk-detail-desc">{worker.description}</p>
        </div>

        <div className="wrk-header-actions">
          <button type="button" className="button" onClick={() => setEditOpen(true)}>
            Edit worker
          </button>
          {!confirmDelete ? (
            <button type="button" className="button wrk-danger-btn" onClick={() => setConfirmDelete(true)}>
              Delete
            </button>
          ) : (
            <div className="wrk-delete-confirm" role="alertdialog" aria-label="Confirm worker deletion">
              <button
                type="button"
                className="button wrk-danger-solid"
                disabled={deleteMutation.isPending}
                onClick={() => deleteMutation.mutate()}
              >
                {deleteMutation.isPending ? "Deleting…" : "Confirm delete"}
              </button>
              <button type="button" className="button" onClick={() => setConfirmDelete(false)}>
                Cancel
              </button>
            </div>
          )}
        </div>
      </header>

      <section className="wrk-impact-grid" aria-label="Worker impact metrics">
        <div className="wrk-metric-card">
          <span className="muted wrk-metric-label">Avg MTTR</span>
          <strong className="wrk-metric-value">
            {worker.impact.mttrMinutes > 0 ? `${worker.impact.mttrMinutes}m` : "—"}
          </strong>
          <span className="wrk-metric-delta">
            {worker.impact.mttrDeltaPct !== 0 ? `${worker.impact.mttrDeltaPct}% vs 30d ago` : "Collecting baseline"}
          </span>
        </div>
        <div className="wrk-metric-card">
          <span className="muted wrk-metric-label">Alerts handled</span>
          <strong className="wrk-metric-value">{worker.impact.alertsHandled}</strong>
          <span className="muted wrk-metric-sub">{worker.impact.activeIncidents} active now</span>
        </div>
        <div className="wrk-metric-card">
          <span className="muted wrk-metric-label">Auto-resolved</span>
          <strong className="wrk-metric-value">{worker.impact.autoResolvedPct}%</strong>
          <span className="muted wrk-metric-sub">Without paging human</span>
        </div>
        <div className="wrk-metric-card">
          <span className="muted wrk-metric-label">Engineer time saved</span>
          <strong className="wrk-metric-value">{worker.impact.hoursSaved}h</strong>
          <span className="muted wrk-metric-sub">{worker.usage.periodLabel}</span>
        </div>
        <div className="wrk-metric-card">
          <span className="muted wrk-metric-label">Usage limit</span>
          <strong className="wrk-metric-value">
            {worker.usage.runsUsed}/{worker.usage.runsLimit}
          </strong>
          <div className="wrk-usage-bar">
            <div className={`wrk-usage-fill ${pct >= 80 ? "is-warn" : ""}`} style={{ width: `${pct}%` }} />
          </div>
        </div>
      </section>

      <div className="wrk-view-tabs" role="tablist" aria-label="Worker detail sections">
        {(
          [
            ["overview", "Scratchpad & Timeline"],
            ["alerts", `Alerts (${worker.alerts.length})`],
            ["feed", `Channel Feed (${worker.channelFeed.length})`],
            ["chat", `Private Chat (${worker.privateChat.length})`],
            ["schedules", `Schedules (${worker.schedules.length})`],
          ] as [DetailTab, string][]
        ).map(([key, label]) => (
          <button
            key={key}
            type="button"
            role="tab"
            className="wrk-view-tab"
            aria-selected={tab === key}
            onClick={() => setTab(key)}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === "overview" && (
        <div className="wrk-overview-layout">
          <section className="wrk-panel" aria-label="Live scratchpad">
            <div className="wrk-panel-head">
              <div>
                <h2>Live Scratchpad</h2>
                <p className="muted">Updated {formatTime(worker.scratchpad.updatedAt)}</p>
              </div>
              <span className="wrk-live-pill">Live</span>
            </div>

            <p className="wrk-scratchpad-summary">{worker.scratchpad.statusSummary}</p>

            {worker.scratchpad.sparklines.length > 0 && (
              <div className="wrk-spark-grid">
                {worker.scratchpad.sparklines.map((metric) => (
                  <SparklineCard key={metric.label} metric={metric} />
                ))}
              </div>
            )}

            <div className="wrk-hypotheses">
              <h3>Active hypotheses & citations</h3>
              {worker.scratchpad.hypotheses.length === 0 ? (
                <p className="muted">No active hypotheses yet.</p>
              ) : (
                <ul className="wrk-hyp-list">
                  {worker.scratchpad.hypotheses.map((hyp) => (
                    <li key={hyp.id} className={`wrk-hyp-card wrk-hyp-${hyp.status}`}>
                      <div className="wrk-hyp-head">
                        <strong>{hyp.title}</strong>
                        <span className="wrk-confidence-pill">
                          {hyp.confidence}% · {hyp.status.replace("_", " ")}
                        </span>
                      </div>
                      <p className="muted">{hyp.notes}</p>
                      <div className="wrk-citation-row">
                        {hyp.citations.map((cit) => (
                          <button
                            key={cit.id}
                            type="button"
                            className={`wrk-citation-chip ${selectedCitation?.id === cit.id ? "is-selected" : ""}`}
                            onClick={() => setSelectedCitation(selectedCitation?.id === cit.id ? null : cit)}
                          >
                            {cit.label}
                          </button>
                        ))}
                      </div>
                    </li>
                  ))}
                </ul>
              )}

              {selectedCitation && (
                <div className="wrk-citation-drawer" role="region" aria-label="Citation evidence">
                  <div className="wrk-citation-drawer-head">
                    <strong>{selectedCitation.title}</strong>
                    <button type="button" className="wrk-link-btn" onClick={() => setSelectedCitation(null)}>
                      Hide
                    </button>
                  </div>
                  <p className="muted">{selectedCitation.source}</p>
                  <pre className="wrk-citation-snippet">{selectedCitation.snippet}</pre>
                </div>
              )}
            </div>

            <div className="wrk-notes-editor">
              <label className="wrk-field">
                <span>Working notes</span>
                <textarea
                  rows={3}
                  value={notesDraft}
                  onChange={(event) => setNotesDraft(event.target.value)}
                />
              </label>
              <div className="wrk-notes-actions">
                <button
                  type="button"
                  className="button primary"
                  disabled={saveNotesMutation.isPending}
                  onClick={() => saveNotesMutation.mutate()}
                >
                  {saveNotesMutation.isPending ? "Saving…" : "Save scratchpad notes"}
                </button>
                {notesSaved && <span className="wrk-saved-hint">Saved</span>}
              </div>
            </div>
          </section>

          <section className="wrk-panel" aria-label="Incident timeline">
            <div className="wrk-panel-head">
              <h2>Incident Timeline</h2>
              <span className="muted">{worker.timeline.length} events</span>
            </div>
            {worker.timeline.length === 0 ? (
              <p className="muted">No timeline events recorded yet.</p>
            ) : (
              <ol className="wrk-timeline">
                {worker.timeline.map((event) => (
                  <li key={event.id} className={`wrk-timeline-item wrk-tl-${event.kind}`}>
                    <span className="wrk-timeline-dot" aria-hidden="true" />
                    <div className="wrk-timeline-body">
                      <div className="wrk-timeline-head">
                        <strong>{event.title}</strong>
                        <time className="muted" dateTime={event.timestamp}>
                          {formatTime(event.timestamp)}
                        </time>
                      </div>
                      <p className="muted">{event.detail}</p>
                      <div className="wrk-timeline-meta">
                        <span className="wrk-service-chip">{event.actor}</span>
                        {event.investigationId && (
                          <Link to={`/investigations/${event.investigationId}`}>
                            Open {event.investigationId}
                          </Link>
                        )}
                      </div>
                    </div>
                  </li>
                ))}
              </ol>
            )}
          </section>
        </div>
      )}

      {tab === "alerts" && (
        <section className="wrk-panel" aria-label="Alert history">
          <div className="wrk-panel-head">
            <h2>Alert History</h2>
            <div className="wrk-platform-filters" role="group" aria-label="Filter alerts by state">
              {(["all", "firing", "acknowledged", "resolved"] as const).map((state) => (
                <button
                  key={state}
                  type="button"
                  className={`wrk-filter-pill ${alertFilter === state ? "is-active" : ""}`}
                  aria-pressed={alertFilter === state}
                  onClick={() => setAlertFilter(state)}
                >
                  {state === "all" ? "All" : state[0]!.toUpperCase() + state.slice(1)}
                </button>
              ))}
            </div>
          </div>

          {filteredAlerts.length === 0 ? (
            <EmptyState title="No alerts in this view">This worker has no matching alerts.</EmptyState>
          ) : (
            <div className="wrk-table-wrap">
              <table className="wrk-table">
                <thead>
                  <tr>
                    <th>Alert</th>
                    <th>Severity</th>
                    <th>State</th>
                    <th>Service</th>
                    <th>Triggered</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredAlerts.map((alert) => (
                    <tr key={alert.id}>
                      <td>
                        <strong>{alert.name}</strong>
                        <p className="muted wrk-cell-sub">{alert.summary}</p>
                      </td>
                      <td>
                        <span className={`wrk-sev-pill wrk-sev-${alert.severity}`}>{alert.severity}</span>
                      </td>
                      <td>
                        <span className={`wrk-state-pill wrk-state-${alert.state}`}>{alert.state}</span>
                      </td>
                      <td>
                        <code>{alert.service}</code>
                      </td>
                      <td className="muted">{formatTime(alert.triggeredAt)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {tab === "feed" && (
        <section className="wrk-panel" aria-label="Mirrored channel activity feed">
          <div className="wrk-panel-head">
            <div>
              <h2>Mirrored Channel Feed</h2>
              <p className="muted">
                Live mirror of <strong>{worker.channelName}</strong> ({PLATFORM_LABEL[worker.platform]})
              </p>
            </div>
          </div>

          <ul className="wrk-feed-list">
            {worker.channelFeed.map((msg) => (
              <li key={msg.id} className={`wrk-feed-item ${msg.isBot ? "is-bot" : ""}`}>
                <span className="wrk-avatar" aria-hidden="true">
                  {msg.initials}
                </span>
                <div className="wrk-feed-body">
                  <div className="wrk-feed-head">
                    <strong>{msg.author}</strong>
                    {msg.isBot && <span className="wrk-bot-tag">APP</span>}
                    <time className="muted" dateTime={msg.timestamp}>
                      {formatTime(msg.timestamp)}
                    </time>
                  </div>
                  <p>{msg.text}</p>
                  {(msg.threadReplies || (msg.reactions && msg.reactions.length > 0)) && (
                    <div className="wrk-feed-meta">
                      {msg.reactions?.map((r) => (
                        <span key={r} className="wrk-reaction-pill">
                          :{r}:
                        </span>
                      ))}
                      {msg.threadReplies && <span className="muted">{msg.threadReplies} replies in thread</span>}
                    </div>
                  )}
                </div>
              </li>
            ))}
          </ul>

          <form className="wrk-inline-composer" onSubmit={handleChannelSubmit}>
            <input
              type="text"
              aria-label="Post to mirrored channel"
              placeholder={`Message ${worker.channelName}…`}
              value={channelInput}
              onChange={(event) => setChannelInput(event.target.value)}
            />
            <button type="submit" className="button primary" disabled={channelMutation.isPending}>
              {channelMutation.isPending ? "Posting…" : "Post to channel"}
            </button>
          </form>
        </section>
      )}

      {tab === "chat" && (
        <section className="wrk-panel" aria-label="Private chat with worker">
          <div className="wrk-panel-head">
            <div>
              <h2>Private Chat with {worker.name}</h2>
              <p className="muted">Messages here are private to you and do not post to {worker.channelName}.</p>
            </div>
          </div>

          <div className="wrk-chat-prompts">
            {QUICK_PROMPTS.map((prompt) => (
              <button
                key={prompt}
                type="button"
                className="wrk-filter-pill"
                onClick={() => chatMutation.mutate(prompt)}
                disabled={chatMutation.isPending}
              >
                {prompt}
              </button>
            ))}
          </div>

          <ul className="wrk-chat-thread">
            {worker.privateChat.map((msg) => (
              <li key={msg.id} className={`wrk-chat-bubble wrk-chat-${msg.role}`}>
                <div className="wrk-chat-meta">
                  <strong>{msg.role === "user" ? "You" : worker.name}</strong>
                  <time className="muted" dateTime={msg.timestamp}>
                    {formatTime(msg.timestamp)}
                  </time>
                </div>
                <p>{msg.text}</p>
                {msg.citations && msg.citations.length > 0 && (
                  <div className="wrk-citation-row">
                    {msg.citations.map((cit) => (
                      <span key={cit.id} className="wrk-service-chip">
                        {cit.label}
                      </span>
                    ))}
                  </div>
                )}
              </li>
            ))}
          </ul>

          <form className="wrk-inline-composer" onSubmit={handleChatSubmit}>
            <input
              type="text"
              aria-label="Ask this worker privately"
              placeholder={`Ask ${worker.name} about logs, metrics, or runbooks…`}
              value={chatInput}
              onChange={(event) => setChatInput(event.target.value)}
            />
            <button type="submit" className="button primary" disabled={chatMutation.isPending}>
              {chatMutation.isPending ? "Sending…" : "Send"}
            </button>
          </form>
        </section>
      )}

      {tab === "schedules" && (
        <section className="wrk-panel" aria-label="Worker schedules">
          <div className="wrk-panel-head">
            <h2>Scheduled Autonomous Checks</h2>
            <span className="muted">{worker.schedules.length} configured</span>
          </div>

          {worker.schedules.length === 0 ? (
            <p className="muted">No recurring schedules yet. Add one below.</p>
          ) : (
            <ul className="wrk-rules-list">
              {worker.schedules.map((sch) => (
                <li key={sch.id} className="wrk-rule-row">
                  <div className="wrk-rule-info">
                    <div className="wrk-rule-title-row">
                      <strong>{sch.name}</strong>
                      <code className="wrk-code-pill">{sch.cron}</code>
                      <span className="wrk-service-chip">{sch.cadenceLabel}</span>
                    </div>
                    <p className="muted">{sch.prompt}</p>
                    <p className="muted wrk-rule-meta">
                      Last run {formatTime(sch.lastRunAt)} · Next run {formatTime(sch.nextRunAt)}
                    </p>
                  </div>
                  <label className="wrk-switch">
                    <input
                      type="checkbox"
                      checked={sch.enabled}
                      onChange={() => scheduleMutation.mutate({ action: "toggle", scheduleId: sch.id })}
                    />
                    <span>{sch.enabled ? "Active" : "Paused"}</span>
                  </label>
                </li>
              ))}
            </ul>
          )}

          <form className="wrk-rule-form" onSubmit={handleScheduleSubmit}>
            <h3>Add schedule</h3>
            <div className="wrk-rule-form-grid">
              <label className="wrk-field">
                <span>Schedule name</span>
                <input
                  type="text"
                  required
                  placeholder="e.g. Pre-market Latency Sweep"
                  value={schedName}
                  onChange={(event) => setSchedName(event.target.value)}
                />
              </label>
              <label className="wrk-field">
                <span>Cron expression</span>
                <input
                  type="text"
                  required
                  value={schedCron}
                  onChange={(event) => setSchedCron(event.target.value)}
                />
              </label>
              <label className="wrk-field">
                <span>Cadence label</span>
                <input
                  type="text"
                  value={schedCadence}
                  onChange={(event) => setSchedCadence(event.target.value)}
                />
              </label>
            </div>
            <label className="wrk-field">
              <span>Check prompt</span>
              <textarea
                rows={2}
                placeholder="What should this worker verify on each run?"
                value={schedPrompt}
                onChange={(event) => setSchedPrompt(event.target.value)}
              />
            </label>
            <div>
              <button type="submit" className="button primary" disabled={scheduleMutation.isPending}>
                {scheduleMutation.isPending ? "Adding…" : "Add schedule"}
              </button>
            </div>
          </form>
        </section>
      )}

      {editOpen && <EditWorkerModal worker={worker} onClose={() => setEditOpen(false)} />}
    </div>
  );
}
