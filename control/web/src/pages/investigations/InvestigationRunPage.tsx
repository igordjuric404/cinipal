import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router";
import { ApiError } from "../../api/client";
import {
  askFollowUp,
  getInvestigation,
  type InvestigationDetail,
  type InvestigationSource,
  type InvestigationStatus,
  reinvestigate,
  sendFeedback,
  steerInvestigation,
  type Theory,
} from "../../api/investigations";
import { can, useMe } from "../../auth/session";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import { ReportMarkdown } from "./ReportMarkdown";

const STATUS_LABEL: Record<InvestigationStatus, string> = {
  queued: "Queued",
  running: "Running",
  completed: "Completed",
  failed: "Failed",
  cancelled: "Cancelled",
};

const SOURCE_LABEL: Record<InvestigationSource, string> = {
  alert: "Alert",
  manual: "Manual",
  worker: "Worker",
  api: "API",
  slack: "Slack",
};

const THEORY_STATUS_LABEL: Record<Theory["status"], string> = {
  testing: "Testing",
  confirmed: "Confirmed",
  ruled_out: "Ruled out",
};

function formatAge(iso: string): string {
  const diffMs = Math.max(0, Date.now() - new Date(iso).getTime());
  const minutes = Math.floor(diffMs / 60_000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  return `${days}d ago`;
}

function formatExactTime(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? iso : date.toISOString().replace("T", " ").slice(0, 19) + " UTC";
}

function startedByLabel(row: InvestigationDetail): string {
  if (row.started_by) return row.started_by.email;
  if (row.source === "worker") return "Worker";
  return "—";
}

function ThumbIcon({ direction }: { direction: "up" | "down" }) {
  return (
    <svg
      width="15"
      height="15"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {direction === "up" ? (
        <path d="M7 10v12M15 5.88 14 10h5.83a2 2 0 0 1 1.92 2.56l-2.33 8A2 2 0 0 1 17.5 22H4a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2h2.76a2 2 0 0 0 1.79-1.11L12 2a3.13 3.13 0 0 1 3 3.88Z" />
      ) : (
        <path d="M17 14V2M9 18.12 10 14H4.17a2 2 0 0 1-1.92-2.56l2.33-8A2 2 0 0 1 6.5 2H20a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-2.76a2 2 0 0 0-1.79 1.11L12 22a3.13 3.13 0 0 1-3-3.88Z" />
      )}
    </svg>
  );
}

interface QueuedEntry {
  id: number;
  text: string;
}

export function InvestigationRunPage() {
  const { id } = useParams<{ id: string }>();
  const me = useMe();
  const canRun = can(me, "investigations.run");
  const client = useQueryClient();
  const navigate = useNavigate();
  const location = useLocation();
  const navState = location.state as { reinvestedFrom?: string; fromChatId?: string } | null;

  const [menuOpen, setMenuOpen] = useState(false);
  const [highlightedEvidenceId, setHighlightedEvidenceId] = useState<string | null>(null);
  const [steerText, setSteerText] = useState("");
  const [steers, setSteers] = useState<QueuedEntry[]>([]);
  const [followUpText, setFollowUpText] = useState("");
  const [followUps, setFollowUps] = useState<QueuedEntry[]>([]);
  const [feedbackComment, setFeedbackComment] = useState("");
  const [showCommentBox, setShowCommentBox] = useState(false);
  const [feedbackSavedNote, setFeedbackSavedNote] = useState<string | null>(null);

  const menuRef = useRef<HTMLDivElement>(null);

  const query = useQuery({
    queryKey: ["investigation", id],
    queryFn: () => getInvestigation(id!),
    enabled: Boolean(id),
  });

  useEffect(() => {
    setMenuOpen(false);
    setHighlightedEvidenceId(null);
    setSteerText("");
    setSteers([]);
    setFollowUpText("");
    setFollowUps([]);
    setFeedbackComment("");
    setShowCommentBox(false);
    setFeedbackSavedNote(null);
  }, [id]);

  useEffect(() => {
    if (query.data) {
      document.title = `${query.data.title} · Investigations · Cinipal`;
      return () => {
        document.title = "Investigations · Cinipal";
      };
    }
    return undefined;
  }, [query.data]);

  useEffect(() => {
    if (!menuOpen) return;
    const onPointerDown = (event: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) {
        setMenuOpen(false);
      }
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMenuOpen(false);
    };
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [menuOpen]);

  const feedbackMut = useMutation({
    mutationFn: ({ value, comment }: { value: "up" | "down"; comment?: string }) =>
      sendFeedback(id!, value, comment),
    onSuccess: (result, variables) => {
      client.setQueryData<InvestigationDetail | undefined>(["investigation", id], (prev) =>
        prev ? { ...prev, my_feedback: result.value } : prev,
      );
      if (variables.comment) {
        setFeedbackSavedNote("Feedback note saved.");
        setShowCommentBox(false);
      } else {
        setFeedbackSavedNote(result.value === "up" ? "Marked helpful." : "Marked not helpful.");
      }
    },
  });

  const reinvestigateMut = useMutation({
    mutationFn: () => reinvestigate(id!),
    onSuccess: (started) => {
      setMenuOpen(false);
      void client.invalidateQueries({ queryKey: ["investigations"] });
      void navigate(`/investigations/${started.id}`, { state: { reinvestedFrom: id } });
    },
  });

  const steerMut = useMutation({
    mutationFn: (message: string) => steerInvestigation(id!, message),
    onSuccess: (_res, message) => {
      setSteers((prev) => [...prev, { id: Date.now(), text: message }]);
      setSteerText("");
    },
  });

  const followUpMut = useMutation({
    mutationFn: (question: string) => askFollowUp(id!, question),
    onSuccess: (_res, question) => {
      setFollowUps((prev) => [...prev, { id: Date.now(), text: question }]);
      setFollowUpText("");
    },
  });

  if (query.isPending) return <Loading label="Loading investigation" />;

  if (query.isError) {
    if (query.error instanceof ApiError && query.error.status === 404) {
      return (
        <EmptyState title="Investigation not found">
          This investigation does not exist or you do not have access to it.{" "}
          <Link to="/investigations">Back to Investigations</Link>
        </EmptyState>
      );
    }
    return <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />;
  }

  const inv = query.data;
  const isRunning = inv.status === "running";

  const handleSteerSubmit = (event: FormEvent) => {
    event.preventDefault();
    const trimmed = steerText.trim();
    if (!trimmed || steerMut.isPending) return;
    steerMut.mutate(trimmed);
  };

  const handleFollowUpSubmit = (event: FormEvent) => {
    event.preventDefault();
    const trimmed = followUpText.trim();
    if (!trimmed || followUpMut.isPending) return;
    followUpMut.mutate(trimmed);
  };

  const handleFeedbackClick = (value: "up" | "down") => {
    setFeedbackSavedNote(null);
    feedbackMut.mutate({ value });
  };

  const handleFeedbackNoteSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (!inv.my_feedback || feedbackMut.isPending) return;
    const trimmed = feedbackComment.trim();
    if (!trimmed) return;
    feedbackMut.mutate({ value: inv.my_feedback, comment: trimmed });
  };

  return (
    <div className="inv-run">
      <div className="inv-run-nav">
        <Link to="/investigations" className="inv-back-link">
          ← Investigations
        </Link>
        {navState?.fromChatId && (
          <Link to={`/chat/${navState.fromChatId}`} className="inv-back-link">
            ← Back to chat
          </Link>
        )}
      </div>

      {navState?.reinvestedFrom && (
        <div className="inv-banner" role="status">
          <p>Started a new investigation from the previous run.</p>
        </div>
      )}

      <header className="inv-run-header">
        <div className="inv-run-title-row">
          <h1>{inv.title}</h1>
          <span className={`inv-badge status-${inv.status}`}>{STATUS_LABEL[inv.status]}</span>
        </div>
        <dl className="inv-meta">
          <div>
            <dt>Source</dt>
            <dd>
              <span className="inv-badge">{SOURCE_LABEL[inv.source]}</span>
            </dd>
          </div>
          {inv.service && (
            <div>
              <dt>Service</dt>
              <dd>{inv.service}</dd>
            </div>
          )}
          <div>
            <dt>Started by</dt>
            <dd>{startedByLabel(inv)}</dd>
          </div>
          <div>
            <dt>Started</dt>
            <dd>
              <time dateTime={inv.created_at} title={formatExactTime(inv.created_at)}>
                {formatAge(inv.created_at)}
              </time>
            </dd>
          </div>
          {inv.closed_at && (
            <div>
              <dt>Finished</dt>
              <dd>
                <time dateTime={inv.closed_at} title={formatExactTime(inv.closed_at)}>
                  {formatAge(inv.closed_at)}
                </time>
              </dd>
            </div>
          )}
        </dl>
      </header>

      <div className="inv-run-grid">
        <div className="inv-run-main">
          <section className="inv-panel" aria-labelledby="heading-report">
            <div className="inv-panel-header">
              <h2 id="heading-report">Report</h2>
              {canRun && (
                <div className="inv-report-actions">
                  <div className="inv-feedback-group" role="group" aria-label="Report feedback">
                    <button
                      type="button"
                      className="button inv-icon-btn"
                      aria-label="Thumbs up"
                      aria-pressed={inv.my_feedback === "up"}
                      disabled={feedbackMut.isPending}
                      onClick={() => handleFeedbackClick("up")}
                    >
                      <ThumbIcon direction="up" />
                    </button>
                    <button
                      type="button"
                      className="button inv-icon-btn"
                      aria-label="Thumbs down"
                      aria-pressed={inv.my_feedback === "down"}
                      disabled={feedbackMut.isPending}
                      onClick={() => handleFeedbackClick("down")}
                    >
                      <ThumbIcon direction="down" />
                    </button>
                  </div>

                  <div className="inv-menu-wrap" ref={menuRef}>
                    <button
                      type="button"
                      className="button inv-icon-btn"
                      aria-label="Report menu"
                      aria-haspopup="menu"
                      aria-expanded={menuOpen}
                      onClick={() => setMenuOpen((open) => !open)}
                    >
                      ⋯
                    </button>
                    {menuOpen && (
                      <div className="inv-menu" role="menu" aria-label="Report actions">
                        <button
                          type="button"
                          role="menuitem"
                          className="inv-menu-item inv-menu-default"
                          disabled={reinvestigateMut.isPending}
                          onClick={() => reinvestigateMut.mutate()}
                        >
                          <span>{reinvestigateMut.isPending ? "Starting…" : "Reinvestigate alert"}</span>
                          <span className="inv-menu-tag">Default</span>
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              )}
            </div>

            {reinvestigateMut.isError && (
              <div className="inv-error-gap">
                <ErrorNotice error={reinvestigateMut.error} />
              </div>
            )}

            {feedbackMut.isError && (
              <div className="inv-error-gap">
                <ErrorNotice error={feedbackMut.error} />
              </div>
            )}

            {canRun && (feedbackSavedNote || inv.my_feedback) && (
              <div className="inv-feedback-bar">
                {feedbackSavedNote && (
                  <p className="muted inv-feedback-status" role="status">
                    {feedbackSavedNote}
                  </p>
                )}
                {inv.my_feedback && !showCommentBox && (
                  <button
                    type="button"
                    className="inv-link-btn"
                    onClick={() => setShowCommentBox(true)}
                  >
                    Add feedback note
                  </button>
                )}
              </div>
            )}

            {canRun && showCommentBox && inv.my_feedback && (
              <form className="inv-inline-form inv-feedback-note-form" onSubmit={handleFeedbackNoteSubmit}>
                <label htmlFor="feedback-comment" className="sr-only">
                  Feedback note
                </label>
                <input
                  id="feedback-comment"
                  type="text"
                  className="inv-input"
                  value={feedbackComment}
                  onChange={(e) => setFeedbackComment(e.target.value)}
                  placeholder="Optional note on this report…"
                />
                <button type="submit" className="button" disabled={!feedbackComment.trim() || feedbackMut.isPending}>
                  Save note
                </button>
              </form>
            )}

            {inv.report ? (
              <ReportMarkdown report={inv.report} />
            ) : (
              <p className="muted">
                {inv.status === "running" || inv.status === "queued"
                  ? "Report will appear once the investigation finishes."
                  : inv.status === "failed"
                    ? "No report was generated because this investigation failed."
                    : "No report is available for this investigation."}
              </p>
            )}
          </section>

          {canRun && (
            <section className="inv-panel" aria-labelledby="heading-steer">
              <div className="inv-panel-header">
                <h2 id="heading-steer">Steer</h2>
                <span className="inv-panel-hint muted">
                  {isRunning ? "Running turn" : "Not running"}
                </span>
              </div>
              {isRunning ? (
                <>
                  <form className="inv-inline-form" onSubmit={handleSteerSubmit}>
                    <label htmlFor="steer-input" className="sr-only">
                      Steer message
                    </label>
                    <input
                      id="steer-input"
                      type="text"
                      className="inv-input"
                      value={steerText}
                      onChange={(e) => setSteerText(e.target.value)}
                      placeholder="Send guidance to the running investigation…"
                      disabled={steerMut.isPending}
                    />
                    <button
                      type="submit"
                      className="button primary"
                      disabled={!steerText.trim() || steerMut.isPending}
                    >
                      {steerMut.isPending ? "Sending…" : "Steer"}
                    </button>
                  </form>
                  {steerMut.isError && (
                    <div className="inv-form-feedback">
                      <ErrorNotice error={steerMut.error} />
                    </div>
                  )}
                  {steers.length > 0 && (
                    <ul className="inv-queued-list" aria-label="Queued steer messages">
                      {steers.map((entry) => (
                        <li key={entry.id} className="inv-queued-item" role="status">
                          <span>{entry.text}</span>
                          <span className="inv-badge">Queued</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </>
              ) : (
                <p className="muted">Steer is available while an investigation turn is running.</p>
              )}
            </section>
          )}

          {canRun && (
            <section className="inv-panel" aria-labelledby="heading-followup">
              <div className="inv-panel-header">
                <h2 id="heading-followup">@-mention</h2>
                <span className="inv-panel-hint muted">Ask Cinipal a follow-up</span>
              </div>
              <form className="inv-inline-form" onSubmit={handleFollowUpSubmit}>
                <label htmlFor="followup-input" className="sr-only">
                  Follow-up question
                </label>
                <input
                  id="followup-input"
                  type="text"
                  className="inv-input"
                  value={followUpText}
                  onChange={(e) => setFollowUpText(e.target.value)}
                  placeholder="Ask @Cinipal a follow-up question…"
                  disabled={followUpMut.isPending}
                />
                <button
                  type="submit"
                  className="button primary"
                  disabled={!followUpText.trim() || followUpMut.isPending}
                >
                  {followUpMut.isPending ? "Sending…" : "Ask"}
                </button>
              </form>
              {followUpMut.isError && (
                <div className="inv-form-feedback">
                  <ErrorNotice error={followUpMut.error} />
                </div>
              )}
              {followUps.length > 0 && (
                <ul className="inv-queued-list" aria-label="Follow-up questions">
                  {followUps.map((entry) => (
                    <li key={entry.id} className="inv-queued-item" role="status">
                      <span>{entry.text}</span>
                      <span className="inv-badge">Queued</span>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          )}
        </div>

        <aside className="inv-run-side">
          <section className="inv-panel" aria-labelledby="heading-theories">
            <div className="inv-panel-header">
              <h2 id="heading-theories">
                Theories <span className="inv-count">{inv.theories.length}</span>
              </h2>
            </div>
            {inv.theories.length === 0 ? (
              <p className="muted">No theories recorded yet.</p>
            ) : (
              <ul className="inv-theory-list">
                {inv.theories.map((theory) => (
                  <li key={theory.id} className="inv-theory-card">
                    <div className="inv-theory-top">
                      <span className={`inv-badge theory-${theory.status}`}>
                        {THEORY_STATUS_LABEL[theory.status]}
                      </span>
                    </div>
                    <p className="inv-theory-statement">{theory.statement}</p>
                    {theory.evidence_ids.length > 0 && (
                      <div className="inv-theory-refs">
                        {theory.evidence_ids.map((evId) => (
                          <button
                            key={evId}
                            type="button"
                            className={`inv-ev-chip${highlightedEvidenceId === evId ? " active" : ""}`}
                            onClick={() => {
                              setHighlightedEvidenceId((curr) => (curr === evId ? null : evId));
                              document.getElementById(`evidence-${evId}`)?.scrollIntoView({
                                behavior: "smooth",
                                block: "nearest",
                              });
                            }}
                          >
                            {evId}
                          </button>
                        ))}
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="inv-panel" aria-labelledby="heading-evidence">
            <div className="inv-panel-header">
              <h2 id="heading-evidence">
                Evidence trail <span className="inv-count">{inv.evidence.length}</span>
              </h2>
            </div>
            {inv.evidence.length === 0 ? (
              <p className="muted">No evidence collected yet.</p>
            ) : (
              <ol className="inv-evidence-list">
                {inv.evidence.map((ev) => (
                  <li
                    key={ev.id}
                    id={`evidence-${ev.id}`}
                    className={`inv-evidence-card${highlightedEvidenceId === ev.id ? " highlighted" : ""}`}
                  >
                    <div className="inv-evidence-top">
                      <span className="inv-badge">{ev.source}</span>
                      <span className="inv-evidence-id muted">{ev.id}</span>
                      <time
                        className="muted inv-evidence-time"
                        dateTime={ev.observed_at}
                        title={formatExactTime(ev.observed_at)}
                      >
                        {formatAge(ev.observed_at)}
                      </time>
                    </div>
                    <p className="inv-evidence-summary">{ev.summary}</p>
                    <pre className="inv-query">
                      <code>{ev.query}</code>
                    </pre>
                  </li>
                ))}
              </ol>
            )}
          </section>
        </aside>
      </div>
    </div>
  );
}
