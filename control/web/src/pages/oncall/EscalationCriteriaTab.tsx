import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useEffect, useMemo, useState } from "react";
import { useFormatTime } from "../../app/time";
import { ErrorNotice, Loading } from "../../ui/states";
import {
  getEscalationCriteria,
  restoreEscalationCriteria,
  saveEscalationCriteria,
} from "./api";

const CRITERIA_KEY = ["oncall", "escalation-criteria"] as const;

interface SampleAlert {
  id: string;
  name: string;
  service: string;
  severity: "critical" | "warning" | "info";
  errorRatePct: number;
  p99Ms: number;
  webhook5xxPct: number;
}

const SAMPLE_ALERTS: SampleAlert[] = [
  {
    id: "sim-1",
    name: "StalePrices (customer impact)",
    service: "orders-sync",
    severity: "critical",
    errorRatePct: 4.1,
    p99Ms: 1650,
    webhook5xxPct: 0,
  },
  {
    id: "sim-2",
    name: "PaymentWebhookFailures",
    service: "payment-webhook",
    severity: "warning",
    errorRatePct: 1.9,
    p99Ms: 820,
    webhook5xxPct: 2.2,
  },
  {
    id: "sim-3",
    name: "OrderQueueBacklog",
    service: "orders-sync",
    severity: "warning",
    errorRatePct: 0.4,
    p99Ms: 410,
    webhook5xxPct: 0,
  },
  {
    id: "sim-4",
    name: "SyntheticProbeFlake (1 POP)",
    service: "checkout-api",
    severity: "info",
    errorRatePct: 0.05,
    p99Ms: 210,
    webhook5xxPct: 0,
  },
];

function evaluateDraft(
  draft: string,
  alert: SampleAlert,
): { outcome: "escalated" | "auto_handled" | "suppressed"; reason: string } {
  const errMatch = draft.match(/error_rate_pct\s*>\s*([0-9.]+)/);
  const errThreshold = errMatch ? Number(errMatch[1]) : 5.0;
  const p99Match = draft.match(/p99_ms\s*>\s*([0-9.]+)/);
  const p99Threshold = p99Match ? Number(p99Match[1]) : 2000;
  const webhookMatch = draft.match(/payment_webhook_5xx_pct\s*>\s*([0-9.]+)/);
  const webhookThreshold = webhookMatch ? Number(webhookMatch[1]) : null;

  if (alert.severity === "critical" && draft.includes("severity == critical")) {
    return { outcome: "escalated", reason: "Matched critical severity escalation rule" };
  }
  if (alert.errorRatePct > errThreshold) {
    return { outcome: "escalated", reason: `Error rate ${alert.errorRatePct}% > ${errThreshold}% threshold` };
  }
  if (alert.p99Ms > p99Threshold && draft.includes(alert.service)) {
    return { outcome: "escalated", reason: `${alert.service} p99 ${alert.p99Ms}ms > ${p99Threshold}ms` };
  }
  if (webhookThreshold !== null && alert.webhook5xxPct > webhookThreshold) {
    return {
      outcome: "escalated",
      reason: `Payment webhook 5xx ${alert.webhook5xxPct}% > ${webhookThreshold}%`,
    };
  }
  if (alert.severity === "info" && draft.includes("suppress:")) {
    return { outcome: "suppressed", reason: "Matched info noise suppression rule" };
  }
  if (draft.includes("auto_handle:") && draft.includes(alert.name.split(" ")[0] ?? "")) {
    return { outcome: "auto_handled", reason: "Matched autonomous runbook rule" };
  }
  return { outcome: "auto_handled", reason: "Default autonomous triage (no escalation rule tripped)" };
}

interface DiffLine {
  kind: "same" | "add" | "del";
  text: string;
}

function computeLineDiff(oldText: string, newText: string): DiffLine[] {
  const oldLines = oldText.split("\n");
  const newLines = newText.split("\n");
  const oldSet = new Set(oldLines);
  const newSet = new Set(newLines);
  const result: DiffLine[] = [];

  for (const line of oldLines) {
    if (!newSet.has(line)) {
      result.push({ kind: "del", text: line });
    }
  }
  for (const line of newLines) {
    if (oldSet.has(line)) {
      result.push({ kind: "same", text: line });
    } else {
      result.push({ kind: "add", text: line });
    }
  }
  return result;
}

export function EscalationCriteriaTab() {
  const queryClient = useQueryClient();
  const formatTime = useFormatTime();

  const [draft, setDraft] = useState("");
  const [summary, setSummary] = useState("");
  const [compareVersion, setCompareVersion] = useState<number | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const query = useQuery({
    queryKey: CRITERIA_KEY,
    queryFn: getEscalationCriteria,
  });

  useEffect(() => {
    if (query.data) {
      setDraft(query.data.content);
    }
  }, [query.data?.currentVersion]);

  const saveMutation = useMutation({
    mutationFn: () => saveEscalationCriteria(draft, summary),
    onSuccess: (updated) => {
      queryClient.setQueryData(CRITERIA_KEY, updated);
      setSummary("");
      setStatusMsg(`Saved v${updated.currentVersion}`);
    },
  });

  const restoreMutation = useMutation({
    mutationFn: (version: number) => restoreEscalationCriteria(version),
    onSuccess: (updated, restoredFrom) => {
      queryClient.setQueryData(CRITERIA_KEY, updated);
      setDraft(updated.content);
      setCompareVersion(null);
      setStatusMsg(`Restored v${restoredFrom} as v${updated.currentVersion}`);
    },
  });

  const previewResults = useMemo(
    () => SAMPLE_ALERTS.map((alert) => ({ alert, ...evaluateDraft(draft, alert) })),
    [draft],
  );

  if (query.isPending) return <Loading label="Loading escalation criteria" />;
  if (query.isError) return <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />;

  const { versions, currentVersion } = query.data;
  const comparedEntry = compareVersion ? versions.find((v) => v.version === compareVersion) ?? null : null;
  const diffLines = comparedEntry ? computeLineDiff(comparedEntry.content, draft) : [];
  const isDirty = draft.trim() !== query.data.content.trim();

  const handleSave = (event: FormEvent) => {
    event.preventDefault();
    saveMutation.mutate();
  };

  return (
    <div className="oc-criteria-layout">
      <div className="oc-criteria-main">
        <section className="oc-panel" aria-label="Escalation criteria editor">
          <div className="oc-panel-head">
            <div>
              <h2>Escalation Criteria Editor</h2>
              <p className="muted">
                Active version: <strong>v{currentVersion}</strong> {isDirty ? "· Unsaved edits" : "· Up to date"}
              </p>
            </div>
            {statusMsg && (
              <span className="oc-saved-badge" role="status">
                {statusMsg}
              </span>
            )}
          </div>

          <form className="oc-editor-form" onSubmit={handleSave}>
            <label className="oc-field">
              <span>Policy rules (YAML)</span>
              <textarea
                className="oc-code-editor"
                rows={15}
                value={draft}
                onChange={(event) => {
                  setDraft(event.target.value);
                  setStatusMsg(null);
                }}
              />
            </label>
            <div className="oc-save-bar">
              <input
                type="text"
                aria-label="Version change summary"
                placeholder="Describe what changed in this version…"
                value={summary}
                onChange={(event) => setSummary(event.target.value)}
              />
              <button type="submit" className="button primary" disabled={saveMutation.isPending || !isDirty}>
                {saveMutation.isPending ? "Saving…" : `Save as v${currentVersion + 1}`}
              </button>
            </div>
            {saveMutation.isError && (
              <p className="error-text" role="alert">
                {saveMutation.error.message}
              </p>
            )}
          </form>
        </section>

        <section className="oc-panel" aria-label="Live escalation preview">
          <div className="oc-panel-head">
            <div>
              <h2>Live Policy Preview</h2>
              <p className="muted">Evaluates sample incoming alerts against your current editor draft in real time.</p>
            </div>
          </div>

          <ul className="oc-preview-list">
            {previewResults.map(({ alert, outcome, reason }) => (
              <li key={alert.id} className="oc-preview-row">
                <div>
                  <strong>{alert.name}</strong>
                  <p className="muted oc-preview-reason">
                    <code>{alert.service}</code> · {reason}
                  </p>
                </div>
                <span className={`oc-decision-pill oc-decision-${outcome}`}>
                  {outcome === "escalated" ? "ESCALATE" : outcome === "auto_handled" ? "AUTO-HANDLE" : "SUPPRESS"}
                </span>
              </li>
            ))}
          </ul>
        </section>

        {comparedEntry && (
          <section className="oc-panel" aria-label="Version diff view">
            <div className="oc-panel-head">
              <div>
                <h2>
                  Diff: v{comparedEntry.version} → Current draft
                </h2>
                <p className="muted">{comparedEntry.summary}</p>
              </div>
              <div className="oc-action-group">
                <button
                  type="button"
                  className="button primary"
                  disabled={restoreMutation.isPending}
                  onClick={() => restoreMutation.mutate(comparedEntry.version)}
                >
                  Restore v{comparedEntry.version}
                </button>
                <button type="button" className="button" onClick={() => setCompareVersion(null)}>
                  Close diff
                </button>
              </div>
            </div>

            <pre className="oc-diff-box" aria-label="Unified diff output">
              {diffLines.map((line, idx) => (
                <div key={idx} className={`oc-diff-line oc-diff-${line.kind}`}>
                  <span className="oc-diff-sign">
                    {line.kind === "add" ? "+" : line.kind === "del" ? "-" : " "}
                  </span>
                  <span>{line.text || " "}</span>
                </div>
              ))}
            </pre>
          </section>
        )}
      </div>

      <aside className="oc-panel" aria-label="Version history">
        <div className="oc-panel-head">
          <h2>Version History</h2>
          <span className="muted">{versions.length} versions</span>
        </div>

        <ul className="oc-version-list">
          {versions.map((ver) => {
            const isCurrent = ver.version === currentVersion;
            const isComparing = ver.version === compareVersion;
            return (
              <li key={ver.version} className={`oc-version-item ${isCurrent ? "is-current" : ""}`}>
                <div className="oc-version-head">
                  <strong>
                    v{ver.version} {isCurrent ? "(Active)" : ""}
                  </strong>
                  <time className="muted" dateTime={ver.createdAt}>
                    {formatTime(ver.createdAt)}
                  </time>
                </div>
                <p className="oc-version-summary">{ver.summary}</p>
                <p className="muted oc-version-author">{ver.author}</p>
                <div className="oc-version-actions">
                  <button
                    type="button"
                    className="button"
                    onClick={() => setCompareVersion(isComparing ? null : ver.version)}
                  >
                    {isComparing ? "Hide diff" : "Diff"}
                  </button>
                  {!isCurrent && (
                    <button
                      type="button"
                      className="button"
                      disabled={restoreMutation.isPending}
                      onClick={() => restoreMutation.mutate(ver.version)}
                    >
                      Restore
                    </button>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      </aside>
    </div>
  );
}
