import { useEffect, useState } from "react";
import { useTimePreferences } from "../../app/time";
import type {
  ActionProposal,
  EnrichedInvestigation,
  EnrichedInvestigationDetail,
  EscalationDecision,
  PostmortemDraft,
  SubAgentActivity,
  TimelineEntry,
  TriageResult,
} from "./types";

const STREAMING_STEPS = [
  "Correlating Loki consumer heartbeat logs with Kafka group offsets…",
  "Querying Prometheus partition lag & consumer_rebalance_total…",
  "Cross-checking recent Kubernetes rollout events in prod-orders…",
  "Synthesizing remediation proposal and reversibility check…",
];

export function LiveStreamingPanel({
  isRunning,
  agents,
}: {
  isRunning: boolean;
  agents: SubAgentActivity[];
}) {
  const [tick, setTick] = useState(0);

  useEffect(() => {
    if (!isRunning) return;
    const timer = window.setInterval(() => {
      setTick((t) => t + 1);
    }, 2400);
    return () => window.clearInterval(timer);
  }, [isRunning]);

  const visibleStepCount = isRunning ? Math.min(STREAMING_STEPS.length, 2 + (tick % 3)) : STREAMING_STEPS.length;
  const progressPct = isRunning ? Math.min(92, 42 + (tick % 5) * 12) : 100;

  return (
    <section className="inv-panel inv-agents-panel" aria-labelledby="heading-agents">
      <div className="inv-panel-header">
        <div>
          <h2 id="heading-agents">
            Parallel Agent Activity <span className="inv-count">{agents.length}</span>
          </h2>
          <p className="muted inv-panel-hint">
            {isRunning
              ? "Sub-agents are investigating telemetry sources in parallel."
              : "All sub-agents finished collecting and verifying evidence."}
          </p>
        </div>
        {isRunning && (
          <span className="inv-live-pill" role="status">
            <span className="inv-live-dot" aria-hidden="true" />
            Live · {progressPct}%
          </span>
        )}
      </div>

      {isRunning && (
        <div className="inv-stream-box" aria-label="Live streaming progress">
          <div className="inv-progress-track">
            <div className="inv-progress-fill" style={{ width: `${progressPct}%` }} />
          </div>
          <ul className="inv-stream-log">
            {STREAMING_STEPS.slice(0, visibleStepCount).map((line, idx) => (
              <li key={idx} className={idx === visibleStepCount - 1 ? "active" : ""}>
                <span className="inv-stream-bullet" aria-hidden="true">
                  {idx === visibleStepCount - 1 ? "●" : "✓"}
                </span>
                <span>{line}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="inv-agent-grid">
        {agents.map((agent) => (
          <div key={agent.id} className={`inv-agent-card agent-${agent.status}`}>
            <div className="inv-agent-top">
              <strong>{agent.name}</strong>
              <span className={`inv-badge status-${agent.status === "running" ? "running" : agent.status === "completed" ? "completed" : "queued"}`}>
                {agent.status === "running" ? "Working" : agent.status === "completed" ? "Done" : "Queued"}
              </span>
            </div>
            <p className="inv-sub">{agent.role}</p>
            <p className="inv-agent-step">{agent.current_step}</p>
            <div className="inv-agent-foot muted">
              <span>{agent.findings_count} {agent.findings_count === 1 ? "finding" : "findings"}</span>
              <span>{agent.elapsed_seconds + (isRunning && agent.status === "running" ? tick * 2 : 0)}s</span>
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}

export function ActionApprovalCard({
  proposal,
  canRun,
  isPending,
  onDecide,
  onHighlightEvidence,
}: {
  proposal: ActionProposal;
  canRun: boolean;
  isPending: boolean;
  onDecide: (decision: "approve" | "reject" | "always_allow") => void;
  onHighlightEvidence: (evId: string) => void;
}) {
  const statusLabel: Record<ActionProposal["status"], string> = {
    pending: "Awaiting approval",
    approved: "Approved",
    rejected: "Rejected",
    always_allowed: "Always allowed",
  };

  return (
    <section className="inv-panel inv-approval-card" aria-label={`Action approval: ${proposal.title}`}>
      <div className="inv-panel-header">
        <div>
          <div className="inv-approval-title-row">
            <h2>Action approval: {proposal.title}</h2>
            <span className={`inv-badge risk-${proposal.risk}`}>Risk: {proposal.risk}</span>
          </div>
          <p className="muted inv-panel-hint">Target connection: {proposal.connection}</p>
        </div>
        <span className={`inv-badge approval-${proposal.status}`}>{statusLabel[proposal.status]}</span>
      </div>

      <dl className="inv-approval-dl">
        <div>
          <dt>Exact change</dt>
          <dd>
            <pre className="inv-query">
              <code>{proposal.exact_change}</code>
            </pre>
          </dd>
        </div>
        <div>
          <dt>Reason</dt>
          <dd>{proposal.reason}</dd>
        </div>
        <div>
          <dt>Evidence</dt>
          <dd className="inv-theory-refs">
            {proposal.evidence_ids.map((evId) => (
              <button
                key={evId}
                type="button"
                className="inv-ev-chip"
                onClick={() => onHighlightEvidence(evId)}
              >
                {evId}
              </button>
            ))}
          </dd>
        </div>
        <div>
          <dt>Reversibility</dt>
          <dd>{proposal.reversibility}</dd>
        </div>
      </dl>

      {proposal.status === "pending" && canRun ? (
        <div className="inv-approval-actions">
          <button
            type="button"
            className="button primary"
            disabled={isPending}
            onClick={() => onDecide("approve")}
          >
            Approve
          </button>
          <button
            type="button"
            className="button inv-btn-danger"
            disabled={isPending}
            onClick={() => onDecide("reject")}
          >
            Reject
          </button>
          <button
            type="button"
            className="button"
            disabled={isPending}
            onClick={() => onDecide("always_allow")}
          >
            Always allow
          </button>
        </div>
      ) : (
        proposal.decided_by && (
          <p className="muted inv-panel-hint" role="status">
            {statusLabel[proposal.status]} by {proposal.decided_by}.
          </p>
        )
      )}
    </section>
  );
}

export function TriageAndEscalationPanel({
  triage,
  escalation,
  canRun,
  continuing,
  feedbackPending,
  onContinue,
  onEscalationFeedback,
  onHighlightEvidence,
}: {
  triage?: TriageResult;
  escalation?: EscalationDecision;
  canRun: boolean;
  continuing: boolean;
  feedbackPending: boolean;
  onContinue: () => void;
  onEscalationFeedback: (value: "helpful" | "noisy") => void;
  onHighlightEvidence: (evId: string) => void;
}) {
  if (!triage && !escalation) return null;

  return (
    <div className="inv-triage-stack">
      {triage && (
        <section className="inv-banner inv-triage-banner" aria-label="Triage result">
          <div className="inv-triage-copy">
            <div className="inv-approval-title-row">
              <strong>Triage result</strong>
              <span className="inv-badge">{triage.verdict.replace("_", " ")}</span>
              <span className="muted inv-panel-hint">Completed in {triage.duration_seconds}s</span>
            </div>
            <p>{triage.summary}</p>
          </div>
          {canRun && (
            <button
              type="button"
              className="button primary"
              disabled={continuing || triage.continued}
              onClick={onContinue}
            >
              {triage.continued ? "Continued" : continuing ? "Continuing…" : "Continue Investigation"}
            </button>
          )}
        </section>
      )}

      {escalation && (
        <section className="inv-panel inv-escalation-card" aria-label="Escalation decision">
          <div className="inv-panel-header">
            <div className="inv-approval-title-row">
              <h2>Escalation decision</h2>
              <span className={`inv-badge escalation-${escalation.decision}`}>
                {escalation.decision === "escalate"
                  ? "Escalated"
                  : escalation.decision === "monitor"
                    ? "Monitoring"
                    : "Suppressed"}
              </span>
            </div>
            <span className="muted inv-panel-hint">
              {escalation.target_team} · decided in {escalation.latency_seconds}s
            </span>
          </div>
          <p className="inv-theory-statement">{escalation.reason}</p>
          <div className="inv-escalation-foot">
            <div className="inv-theory-refs">
              {escalation.cited_evidence_ids.map((evId) => (
                <button
                  key={evId}
                  type="button"
                  className="inv-ev-chip"
                  onClick={() => onHighlightEvidence(evId)}
                >
                  {evId}
                </button>
              ))}
            </div>
            {canRun && (
              <div className="inv-escalation-feedback" role="group" aria-label="Escalation feedback">
                <span className="muted inv-panel-hint">Was this escalation accurate?</span>
                <button
                  type="button"
                  className="button inv-sm-btn"
                  aria-pressed={escalation.feedback === "helpful"}
                  disabled={feedbackPending}
                  onClick={() => onEscalationFeedback("helpful")}
                >
                  Helpful
                </button>
                <button
                  type="button"
                  className="button inv-sm-btn"
                  aria-pressed={escalation.feedback === "noisy"}
                  disabled={feedbackPending}
                  onClick={() => onEscalationFeedback("noisy")}
                >
                  Noisy
                </button>
              </div>
            )}
          </div>
        </section>
      )}
    </div>
  );
}

export function UnifiedTimelinePanel({
  entries,
  onSelectEvidence,
}: {
  entries: TimelineEntry[];
  onSelectEvidence: (evId: string) => void;
}) {
  const { formatShortTime } = useTimePreferences();
  const [filter, setFilter] = useState<"all" | "evidence" | "action" | "event">("all");
  const visible = entries.filter((entry) => {
    if (filter === "all") return true;
    if (filter === "event") return entry.kind === "event" || entry.kind === "steer" || entry.kind === "agent";
    return entry.kind === filter;
  });

  return (
    <section className="inv-panel" aria-labelledby="heading-timeline">
      <div className="inv-panel-header">
        <h2 id="heading-timeline">
          Timeline + Evidence + Actions <span className="inv-count">{visible.length}</span>
        </h2>
        <div className="inv-scope" role="group" aria-label="Timeline filter">
          {(
            [
              ["all", "All"],
              ["evidence", "Evidence"],
              ["action", "Actions"],
              ["event", "Events"],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              aria-pressed={filter === key}
              onClick={() => setFilter(key)}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {visible.length === 0 ? (
        <p className="muted">No timeline entries match this filter.</p>
      ) : (
        <ol className="inv-timeline-list">
          {visible.map((entry) => (
            <li key={entry.id} className={`inv-timeline-item kind-${entry.kind}`}>
              <div className="inv-timeline-top">
                <span className="inv-badge">{entry.kind}</span>
                {entry.source && <span className="inv-sub">{entry.source}</span>}
                {entry.status && <span className="inv-badge">{entry.status}</span>}
                <time className="muted inv-evidence-time" dateTime={entry.timestamp}>
                  {formatShortTime(entry.timestamp)}
                </time>
              </div>
              <p className="inv-theory-statement">{entry.title}</p>
              <code className="inv-timeline-detail">{entry.detail}</code>
              {entry.kind === "evidence" && entry.ref_id && (
                <div>
                  <button
                    type="button"
                    className="inv-link-btn"
                    onClick={() => onSelectEvidence(entry.ref_id!)}
                  >
                    Highlight {entry.ref_id} in Evidence trail
                  </button>
                </div>
              )}
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

export function CompareRunsModal({
  current,
  candidates,
  onClose,
}: {
  current: EnrichedInvestigationDetail;
  candidates: EnrichedInvestigation[];
  onClose: () => void;
}) {
  const otherOptions = candidates.filter((c) => c.id !== current.id);
  const [selectedId, setSelectedId] = useState<string>(
    current.parent_investigation_id ?? otherOptions[0]?.id ?? "",
  );
  const compared = otherOptions.find((c) => c.id === selectedId) ?? otherOptions[0];

  return (
    <div className="inv-modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="compare-modal-title">
      <div className="inv-modal">
        <div className="inv-panel-header">
          <h2 id="compare-modal-title">Compare investigation runs</h2>
          <button type="button" className="button" onClick={onClose}>
            Close
          </button>
        </div>

        <div className="inv-field">
          <label htmlFor="compare-select">Compare against</label>
          <select
            id="compare-select"
            className="inv-select"
            value={compared?.id ?? ""}
            onChange={(e) => setSelectedId(e.target.value)}
          >
            {otherOptions.map((item) => (
              <option key={item.id} value={item.id}>
                {item.id} — {item.title} ({item.status})
              </option>
            ))}
          </select>
        </div>

        {compared ? (
          <div className="inv-compare-grid">
            <div className="inv-compare-col">
              <h3>Current run ({current.id})</h3>
              <dl className="inv-compare-dl">
                <div><dt>Title</dt><dd>{current.title}</dd></div>
                <div><dt>Status</dt><dd><span className={`inv-badge status-${current.status}`}>{current.status}</span></dd></div>
                <div><dt>Service</dt><dd>{current.service ?? "—"}</dd></div>
                <div><dt>Severity</dt><dd>{current.severity ?? "warning"}</dd></div>
                <div><dt>Mode</dt><dd>{current.depth_mode ?? "default"}</dd></div>
                <div><dt>Confidence</dt><dd>{current.confidence ?? 85}%</dd></div>
                <div><dt>Theories</dt><dd>{current.theories.length}</dd></div>
                <div><dt>Evidence items</dt><dd>{current.evidence.length}</dd></div>
              </dl>
            </div>
            <div className="inv-compare-col">
              <h3>Compared run ({compared.id})</h3>
              <dl className="inv-compare-dl">
                <div><dt>Title</dt><dd>{compared.title}</dd></div>
                <div><dt>Status</dt><dd><span className={`inv-badge status-${compared.status}`}>{compared.status}</span></dd></div>
                <div><dt>Service</dt><dd>{compared.service ?? "—"}</dd></div>
                <div><dt>Severity</dt><dd>{compared.severity ?? "warning"}</dd></div>
                <div><dt>Mode</dt><dd>{compared.depth_mode ?? "default"}</dd></div>
                <div><dt>Confidence</dt><dd>{compared.confidence ?? 85}%</dd></div>
                <div><dt>Delta</dt><dd>{(current.confidence ?? 85) - (compared.confidence ?? 85) >= 0 ? "+" : ""}{(current.confidence ?? 85) - (compared.confidence ?? 85)}% confidence</dd></div>
              </dl>
            </div>
          </div>
        ) : (
          <p className="muted">No other investigation runs available to compare.</p>
        )}
      </div>
    </div>
  );
}

export function PostmortemModal({
  draft,
  onClose,
}: {
  draft: PostmortemDraft;
  onClose: () => void;
}) {
  const [markdown, setMarkdown] = useState(draft.markdown);
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard?.writeText(markdown);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };

  const handleDownload = () => {
    const blob = new Blob([markdown], { type: "text/markdown;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${draft.title.toLowerCase().replace(/[^a-z0-9]+/g, "-")}.md`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  };

  return (
    <div className="inv-modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="pm-modal-title">
      <div className="inv-modal">
        <div className="inv-panel-header">
          <div>
            <h2 id="pm-modal-title">{draft.title}</h2>
            <p className="muted inv-panel-hint">Generated postmortem draft — edit before sharing.</p>
          </div>
          <button type="button" className="button" onClick={onClose}>
            Close
          </button>
        </div>

        <label htmlFor="pm-markdown" className="sr-only">
          Postmortem markdown
        </label>
        <textarea
          id="pm-markdown"
          className="inv-textarea inv-mono-input inv-pm-textarea"
          rows={14}
          value={markdown}
          onChange={(e) => setMarkdown(e.target.value)}
        />

        <div className="inv-composer-actions">
          <button type="button" className="button" onClick={() => void handleCopy()}>
            {copied ? "Copied markdown" : "Copy markdown"}
          </button>
          <button type="button" className="button primary" onClick={handleDownload}>
            Download .md
          </button>
        </div>
      </div>
    </div>
  );
}
