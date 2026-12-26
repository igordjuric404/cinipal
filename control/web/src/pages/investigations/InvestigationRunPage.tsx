import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router";
import { ApiError } from "../../api/client";
import {
  getInvestigation,
  getInvestigationMilestones,
  type InvestigationSource,
  type InvestigationStatus,
  listInvestigations,
  reinvestigate,
  reviewSpend,
  sendFeedback,
  steerInvestigation,
  type Theory,
} from "../../api/investigations";
import { useFormatTime } from "../../app/time";
import { can, useMe } from "../../auth/session";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import {
  continueTriageInvestigation,
  decideActionProposal,
  generatePostmortemDraft,
  postFollowUp,
  sendEscalationFeedback,
  trackInvestigationIssue,
  unlinkInvestigationIssue,
} from "./parityApi";
import { ReportMarkdown } from "./ReportMarkdown";
import {
  ActionApprovalCard,
  CompareRunsModal,
  LiveStreamingPanel,
  PostmortemModal,
  TriageAndEscalationPanel,
  UnifiedTimelinePanel,
} from "./RunWidgets";
import type {
  EnrichedInvestigation,
  EnrichedInvestigationDetail,
  FollowUpItem,
  PostmortemDraft,
  SteerItem,
} from "./types";

const STATUS_LABEL: Record<InvestigationStatus, string> = {
  queued: "Queued",
  running: "Running",
  paused_spend: "Awaiting spend review",
  stopping: "Stopping",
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

const TEAMMATES = [
  { handle: "Cinipal", label: "@Cinipal (SRE Agent)" },
  { handle: "admin@example.test", label: "@admin@example.test" },
  { handle: "member@example.test", label: "@member@example.test" },
  { handle: "orders-oncall", label: "@orders-oncall" },
];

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

function startedByLabel(row: EnrichedInvestigationDetail): string {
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

interface LocalSteerEntry {
  id: string;
  text: string;
  status: "queued" | "applied";
}

interface LocalFollowUpEntry {
  item: FollowUpItem;
  status: "queued" | "answered" | "failed";
}

export function InvestigationRunPage() {
  const { id } = useParams<{ id: string }>();
  const formatExactTime = useFormatTime();
  const me = useMe();
  const canRun = can(me, "investigations.run");
  const canReadAll = can(me, "investigations.read_all");
  const canReviewSpend = can(me, "limits.manage");
  const client = useQueryClient();
  const navigate = useNavigate();
  const location = useLocation();
  const navState = location.state as { reinvestedFrom?: string; fromChatId?: string } | null;

  const [menuOpen, setMenuOpen] = useState(false);
  const [highlightedEvidenceId, setHighlightedEvidenceId] = useState<string | null>(null);
  const [steerText, setSteerText] = useState("");
  const [localSteers, setLocalSteers] = useState<LocalSteerEntry[]>([]);
  const [followUpText, setFollowUpText] = useState("");
  const [selectionQuote, setSelectionQuote] = useState<string | null>(null);
  const [localFollowUps, setLocalFollowUps] = useState<LocalFollowUpEntry[]>([]);
  const [feedbackComment, setFeedbackComment] = useState("");
  const [showCommentBox, setShowCommentBox] = useState(false);
  const [feedbackSavedNote, setFeedbackSavedNote] = useState<string | null>(null);
  const [shareCopied, setShareCopied] = useState(false);
  const [compareOpen, setCompareOpen] = useState(false);
  const [postmortemDraft, setPostmortemDraft] = useState<PostmortemDraft | null>(null);

  const menuRef = useRef<HTMLDivElement>(null);
  const followUpInputRef = useRef<HTMLInputElement>(null);
  const followUpRequest = useRef<{ investigation: string; question: string; key: string } | null>(null);

  const query = useQuery({
    queryKey: ["investigation", id],
    queryFn: () => getInvestigation(id!) as Promise<EnrichedInvestigationDetail>,
    enabled: Boolean(id),
    refetchInterval: (query) => !__MOCK_API__ && (
      query.state.data?.status === "queued" || query.state.data?.status === "running"
      || query.state.data?.status === "stopping" || query.state.data?.status === "paused_spend"
      || query.state.data?.followups?.some((item) => item.state === "queued")
    ) ? 3000 : false,
  });

  const spendDecision = useMutation({
    mutationFn: (approve: boolean) => reviewSpend(id!, approve),
    onSuccess: () => void client.invalidateQueries({ queryKey: ["investigation", id] }),
  });

  const milestonesQuery = useQuery({
    queryKey: ["investigation-milestones", id],
    queryFn: () => getInvestigationMilestones(id!),
    enabled: Boolean(id && query.data),
    retry: false,
  });

  const compareListQuery = useQuery({
    queryKey: ["investigations-compare", canReadAll ? "all" : "mine"],
    queryFn: () => listInvestigations({ scope: canReadAll ? "all" : "mine", limit: 20 }),
    enabled: compareOpen,
  });

  useEffect(() => {
    setMenuOpen(false);
    setHighlightedEvidenceId(null);
    setSteerText("");
    setLocalSteers([]);
    setFollowUpText("");
    setSelectionQuote(null);
    setLocalFollowUps([]);
    setFeedbackComment("");
    setShowCommentBox(false);
    setFeedbackSavedNote(null);
    setShareCopied(false);
    setCompareOpen(false);
    setPostmortemDraft(null);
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

  const highlightEvidence = (evId: string) => {
    setHighlightedEvidenceId((curr) => (curr === evId ? null : evId));
    document.getElementById(`evidence-${evId}`)?.scrollIntoView({
      behavior: "smooth",
      block: "nearest",
    });
  };

  const feedbackMut = useMutation({
    mutationFn: ({ value, comment }: { value: "up" | "down"; comment?: string }) =>
      sendFeedback(id!, value, comment),
    onSuccess: (result, variables) => {
      client.setQueryData<EnrichedInvestigationDetail | undefined>(["investigation", id], (prev) =>
        prev
          ? {
              ...prev,
              my_feedback: result.value,
              my_feedback_note: variables.comment !== undefined ? variables.comment : prev.my_feedback_note,
            }
          : prev,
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
      const entryId = `local-steer-${Date.now()}`;
      setLocalSteers((prev) => [...prev, { id: entryId, text: message, status: "queued" }]);
      setSteerText("");
      window.setTimeout(() => {
        setLocalSteers((prev) =>
          prev.map((item) => (item.id === entryId ? { ...item, status: "applied" } : item)),
        );
      }, 700);
    },
  });

  const followUpMut = useMutation({
    mutationFn: (payload: { question: string; selection_quote?: string | null; request_key?: string }) =>
      postFollowUp(id!, __MOCK_API__ ? {
        ...payload,
        asked_by: me?.user.email ?? "member@example.test",
      } : {
        question: payload.selection_quote ? `${payload.question}\n\n${payload.selection_quote}` : payload.question,
        request_key: payload.request_key,
      }),
    onSuccess: (created) => {
      setFollowUpText("");
      followUpRequest.current = null;
      setSelectionQuote(null);
      if (!__MOCK_API__) {
        void client.invalidateQueries({ queryKey: ["investigation", id] });
        return;
      }
      setLocalFollowUps((prev) => [...prev, { item: created, status: "queued" }]);
      window.setTimeout(() => {
        setLocalFollowUps((prev) =>
          prev.map((entry) => (entry.item.id === created.id ? { ...entry, status: "answered" } : entry)),
        );
        client.setQueryData<EnrichedInvestigationDetail | undefined>(["investigation", id], (prev) => {
          if (!prev) return prev;
          const existing = prev.followups ?? [];
          if (existing.some((f) => f.id === created.id)) return prev;
          return { ...prev, followups: [...existing, created] };
        });
      }, 350);
    },
  });

  const actionDecisionMut = useMutation({
    mutationFn: ({
      proposalId,
      decision,
    }: {
      proposalId: string;
      decision: "approve" | "reject" | "always_allow";
    }) => decideActionProposal(id!, proposalId, decision),
    onSuccess: (updated) => {
      client.setQueryData<EnrichedInvestigationDetail | undefined>(["investigation", id], (prev) =>
        prev
          ? {
              ...prev,
              action_proposals: (prev.action_proposals ?? []).map((p) => (p.id === updated.id ? updated : p)),
              timeline: (prev.timeline ?? []).map((t) =>
                t.ref_id === updated.id ? { ...t, status: updated.status } : t,
              ),
            }
          : prev,
      );
    },
  });

  const continueTriageMut = useMutation({
    mutationFn: () => continueTriageInvestigation(id!),
    onSuccess: ({ triage, investigation }) => {
      client.setQueryData<EnrichedInvestigationDetail | undefined>(["investigation", id], (prev) =>
        prev ? { ...prev, triage } : prev,
      );
      void client.invalidateQueries({ queryKey: ["investigations"] });
      void navigate(`/investigations/${investigation.id}`, { state: { reinvestedFrom: id } });
    },
  });

  const escalationFeedbackMut = useMutation({
    mutationFn: (value: "helpful" | "noisy") => sendEscalationFeedback(id!, value),
    onSuccess: (updated) => {
      client.setQueryData<EnrichedInvestigationDetail | undefined>(["investigation", id], (prev) =>
        prev ? { ...prev, escalation: updated } : prev,
      );
    },
  });

  const issueMut = useMutation({
    mutationFn: () => trackInvestigationIssue(id!),
    onSuccess: (issue) => {
      client.setQueryData<EnrichedInvestigationDetail | undefined>(["investigation", id], (prev) =>
        prev ? { ...prev, tracked_issue: issue } : prev,
      );
      void client.invalidateQueries({ queryKey: ["issues"] });
    },
  });

  const unlinkIssueMut = useMutation({
    mutationFn: () => unlinkInvestigationIssue(id!),
    onSuccess: () => {
      client.setQueryData<EnrichedInvestigationDetail | undefined>(["investigation", id], (prev) =>
        prev ? { ...prev, tracked_issue: null } : prev,
      );
      void client.invalidateQueries({ queryKey: ["issues"] });
    },
  });

  const postmortemMut = useMutation({
    mutationFn: () => generatePostmortemDraft(id!),
    onSuccess: (draft) => {
      setMenuOpen(false);
      setPostmortemDraft(draft);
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
  const parentId = milestonesQuery.data?.parent_id ?? inv.parent_id;
  const reinvestigationOf = milestonesQuery.data?.reinvestigation_of ?? inv.reinvestigation_of;
  const isRunning = inv.status === "running";
  const canAsk = canRun && (__MOCK_API__ || inv.followups_available === true);

  const persistedFollowUps = (inv.followups ?? []).filter(
    (f) => !localFollowUps.some((local) => local.item.id === f.id),
  );
  const allFollowUps: LocalFollowUpEntry[] = [
    ...persistedFollowUps.map((item) => ({ item, status: item.state ?? (item.answer ? "answered" as const : "queued" as const) })),
    ...localFollowUps,
  ];

  const persistedSteers: LocalSteerEntry[] = (inv.steers ?? [])
    .filter((s: SteerItem) => !localSteers.some((l) => l.text === s.message))
    .map((s) => ({ id: s.id, text: s.message, status: s.status }));
  const allSteers = [...persistedSteers, ...localSteers];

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
    const question = selectionQuote ? `${trimmed}\n\n${selectionQuote}` : trimmed;
    const previous = followUpRequest.current;
    const key = __MOCK_API__ ? undefined : previous?.investigation === id && previous?.question === question
      ? previous.key : crypto.randomUUID();
    if (key && id) followUpRequest.current = { investigation: id, question, key };
    followUpMut.mutate({ question: trimmed, selection_quote: selectionQuote, request_key: key });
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

  const handleAskAboutSelection = (quote: string) => {
    setSelectionQuote(quote);
    setFollowUpText((curr) => (curr.trim() ? curr : `Can you explain this part of the RCA?`));
    followUpInputRef.current?.focus();
    followUpInputRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
  };

  const handleShare = async () => {
    try {
      await navigator.clipboard?.writeText(window.location.href);
      setShareCopied(true);
      window.setTimeout(() => setShareCopied(false), 2500);
    } catch {
      setShareCopied(false);
    }
  };

  const handleSendInNewSession = () => {
    void navigate("/chat", {
      state: {
        seedPrompt: `Follow up on investigation ${inv.id} (${inv.title}) for ${inv.service ?? "orders-sync"}`,
        fromInvestigationId: inv.id,
      },
    });
  };

  const insertMention = (handle: string) => {
    setFollowUpText((prev) => {
      const sep = prev.length > 0 && !prev.endsWith(" ") ? " " : "";
      return `${prev}${sep}@${handle} `;
    });
    followUpInputRef.current?.focus();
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
        <div className="inv-run-header-top">
          <div className="inv-run-title-row">
            <h1>{inv.title}</h1>
            <span className={`inv-badge status-${inv.status}`}>{STATUS_LABEL[inv.status]}</span>
            {inv.status === "paused_spend" && (
              <div aria-label="Spend review">
                <p>This run needs administrator approval to continue.</p>
                {canReviewSpend && !spendDecision.isSuccess && (
                  <>
                    <button className="button primary" disabled={spendDecision.isPending}
                      onClick={() => spendDecision.mutate(true)}>Approve and continue</button>
                    <button className="button" disabled={spendDecision.isPending}
                      onClick={() => spendDecision.mutate(false)}>Reject and stop</button>
                  </>
                )}
                {spendDecision.isSuccess && <p role="status">Decision submitted.</p>}
                {spendDecision.isError && <ErrorNotice error={spendDecision.error} />}
              </div>
            )}
            {inv.confidence !== undefined && (
              <span
                className={`inv-badge confidence-${inv.confidence >= 85 ? "high" : inv.confidence >= 60 ? "med" : "low"}`}
              >
                {inv.confidence}% confidence
              </span>
            )}
            {inv.depth_mode && (
              <span className={`inv-badge mode-${inv.depth_mode}`}>
                {inv.depth_mode === "lightning" ? "Lightning" : "Default"}
              </span>
            )}
          </div>

          <div className="inv-header-actions">
            <button type="button" className="button" onClick={() => setCompareOpen(true)}>
              Compare runs
            </button>
            {__MOCK_API__ && canRun && (
              <button
                type="button"
                className="button"
                disabled={postmortemMut.isPending}
                onClick={() => postmortemMut.mutate()}
              >
                {postmortemMut.isPending ? "Generating…" : "Postmortem draft"}
              </button>
            )}
            {__MOCK_API__ && canRun &&
              (inv.tracked_issue ? (
                <>
                  {inv.tracked_issue.url.startsWith("/") ? (
                    <Link to={inv.tracked_issue.url} className="button">
                      Tracked: {inv.tracked_issue.key}
                    </Link>
                  ) : (
                    <a
                      href={inv.tracked_issue.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="button"
                    >
                      Tracked: {inv.tracked_issue.key} ↗
                    </a>
                  )}
                  <button
                    type="button"
                    className="button"
                    disabled={unlinkIssueMut.isPending}
                    onClick={() => unlinkIssueMut.mutate()}
                  >
                    {unlinkIssueMut.isPending ? "Unlinking…" : "Unlink"}
                  </button>
                </>
              ) : (
                <button
                  type="button"
                  className="button"
                  disabled={issueMut.isPending}
                  onClick={() => issueMut.mutate()}
                >
                  {issueMut.isPending ? "Tracking…" : "Track as issue"}
                </button>
              ))}
            <button type="button" className="button" onClick={() => void handleShare()}>
              {shareCopied ? "Link copied" : "Share"}
            </button>
            {__MOCK_API__ && <button type="button" className="button" onClick={handleSendInNewSession}>
              Send in new session
            </button>}
          </div>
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
          {parentId && (
            <div>
              <dt>Parent investigation</dt>
              <dd>
                <Link to={`/investigations/${parentId}`}>{parentId}</Link>
              </dd>
            </div>
          )}
          {reinvestigationOf && (
            <div>
              <dt>Reinvestigation of</dt>
              <dd>
                <Link to={`/investigations/${reinvestigationOf}`}>{reinvestigationOf}</Link>
              </dd>
            </div>
          )}
        </dl>
      </header>

      <TriageAndEscalationPanel
        triage={inv.triage}
        escalation={inv.escalation}
        canRun={canRun}
        continuing={continueTriageMut.isPending}
        feedbackPending={escalationFeedbackMut.isPending}
        onContinue={() => continueTriageMut.mutate()}
        onEscalationFeedback={(val) => escalationFeedbackMut.mutate(val)}
        onHighlightEvidence={highlightEvidence}
      />

      {inv.agents && inv.agents.length > 0 && (
        <LiveStreamingPanel isRunning={isRunning} agents={inv.agents} />
      )}

      <div className="inv-run-grid">
        <div className="inv-run-main">
          {(inv.action_proposals ?? []).map((proposal) => (
            <ActionApprovalCard
              key={proposal.id}
              proposal={proposal}
              canRun={canRun}
              isPending={actionDecisionMut.isPending}
              onDecide={(decision) => actionDecisionMut.mutate({ proposalId: proposal.id, decision })}
              onHighlightEvidence={highlightEvidence}
            />
          ))}

          <section className="inv-panel" aria-labelledby="heading-report">
            <div className="inv-panel-header">
              <div className="inv-approval-title-row">
                <h2 id="heading-report">Report</h2>
                {inv.report && inv.confidence !== undefined && (
                  <span className="inv-sub">RCA confidence {inv.confidence}%</span>
                )}
              </div>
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

                  {__MOCK_API__ && <div className="inv-menu-wrap" ref={menuRef}>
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
                        <button
                          type="button"
                          role="menuitem"
                          className="inv-menu-item"
                          onClick={() => {
                            setMenuOpen(false);
                            setCompareOpen(true);
                          }}
                        >
                          <span>Compare runs</span>
                        </button>
                        <button
                          type="button"
                          role="menuitem"
                          className="inv-menu-item"
                          disabled={postmortemMut.isPending}
                          onClick={() => postmortemMut.mutate()}
                        >
                          <span>Generate postmortem draft</span>
                        </button>
                      </div>
                    )}
                  </div>}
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
                    onClick={() => {
                      setFeedbackComment(inv.my_feedback_note ?? "");
                      setShowCommentBox(true);
                    }}
                  >
                    {inv.my_feedback_note ? "Edit feedback note" : "Add feedback note"}
                  </button>
                )}
              </div>
            )}

            {inv.my_feedback_note && !showCommentBox && (
              <div className="inv-saved-note" aria-label="Saved feedback note">
                <span className="inv-field-label">Saved feedback note</span>
                <p>{inv.my_feedback_note}</p>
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
              <ReportMarkdown
                report={inv.report}
                citationPreviews={inv.citation_previews}
                onAskAboutSelection={canAsk ? handleAskAboutSelection : undefined}
              />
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

          {inv.timeline && inv.timeline.length > 0 && (
            <UnifiedTimelinePanel entries={inv.timeline} onSelectEvidence={highlightEvidence} />
          )}

          {__MOCK_API__ && canRun && (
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
                  {allSteers.length > 0 && (
                    <ul className="inv-queued-list" aria-label="Queued steer messages">
                      {allSteers.map((entry) => (
                        <li key={entry.id} className="inv-queued-item" role="status">
                          <span>{entry.text}</span>
                          <span className={`inv-badge ${entry.status === "applied" ? "status-completed" : ""}`}>
                            {entry.status === "applied" ? "Applied" : "Queued"}
                          </span>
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

          {(canAsk || allFollowUps.length > 0) && (
            <section className="inv-panel" aria-labelledby="heading-followup">
              <div className="inv-panel-header">
                <h2 id="heading-followup">{__MOCK_API__ ? "@-mention" : "Follow-ups"}</h2>
                {__MOCK_API__ && <span className="inv-panel-hint muted">Ask Cinipal or tag teammates</span>}
              </div>

              {selectionQuote && (
                <div className="inv-quote-chip">
                  <span>Asking about: “{selectionQuote}”</span>
                  <button
                    type="button"
                    className="inv-chip-remove"
                    aria-label="Clear selection quote"
                    onClick={() => setSelectionQuote(null)}
                  >
                    ×
                  </button>
                </div>
              )}

              {__MOCK_API__ && canAsk && <div className="inv-mention-bar" aria-label="Teammate mentions">
                {TEAMMATES.map((tm) => (
                  <button
                    key={tm.handle}
                    type="button"
                    className="inv-quickfill-btn"
                    onClick={() => insertMention(tm.handle)}
                  >
                    {tm.label}
                  </button>
                ))}
              </div>}

              {canAsk && <form className="inv-inline-form" onSubmit={handleFollowUpSubmit}>
                <label htmlFor="followup-input" className="sr-only">
                  Follow-up question
                </label>
                <input
                  ref={followUpInputRef}
                  id="followup-input"
                  type="text"
                  className="inv-input"
                  value={followUpText}
                  onChange={(e) => setFollowUpText(e.target.value)}
                  placeholder={__MOCK_API__ ? "Ask @Cinipal a follow-up question or @mention a teammate…" : "Ask a follow-up question…"}
                  disabled={followUpMut.isPending}
                />
                <button
                  type="submit"
                  className="button primary"
                  disabled={!followUpText.trim() || followUpMut.isPending}
                >
                  {followUpMut.isPending ? "Sending…" : "Ask"}
                </button>
              </form>}
              {followUpMut.isError && (
                <div className="inv-form-feedback">
                  <ErrorNotice error={followUpMut.error} />
                </div>
              )}
              {allFollowUps.length > 0 && (
                <ul className="inv-followup-thread" aria-label="Follow-up questions">
                  {allFollowUps.map(({ item, status }) => (
                    <li key={item.id} className="inv-followup-card" role="status">
                      <div className="inv-followup-q">
                        <div>
                          {item.selection_quote && (
                            <p className="inv-sub">Re: “{item.selection_quote}”</p>
                          )}
                          <strong>{item.transcript_expired_at ? "Transcript expired" : item.question}</strong>
                          <div className="inv-followup-meta muted">
                            <span>Asked by {item.asked_by}</span>
                            {item.mentions?.map((m) => (
                              <span key={m} className="inv-mention-tag">
                                @{m}
                              </span>
                            ))}
                          </div>
                        </div>
                        <span className={`inv-badge ${status === "answered" ? "status-completed" : ""}`}>
                          {status === "answered" ? "Answered" : status === "failed" ? "No answer" : "Queued"}
                        </span>
                      </div>
                      {status === "answered" && (
                        <p className="inv-followup-a">{item.answer}</p>
                      )}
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
                            onClick={() => highlightEvidence(evId)}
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

      {compareOpen && (
        <CompareRunsModal
          current={inv}
          candidates={(compareListQuery.data?.items ?? []) as EnrichedInvestigation[]}
          onClose={() => setCompareOpen(false)}
        />
      )}

      {postmortemDraft && (
        <PostmortemModal draft={postmortemDraft} onClose={() => setPostmortemDraft(null)} />
      )}
    </div>
  );
}
