import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useEffect, useState } from "react";
import { useFormatTime } from "../../app/time";
import { ErrorNotice, Loading } from "../../ui/states";
import {
  type DigestSections,
  type DigestSettings,
  getDigestSettings,
  sendTestDigest,
  updateDigestSettings,
} from "./api";

const DIGEST_KEY = ["oncall", "digest"] as const;

const SLACK_CHANNELS = ["#oncall-handoff", "#sre-daily", "#incidents", "#platform-ops"];

const SECTION_OPTIONS: { key: keyof DigestSections; label: string; desc: string }[] = [
  {
    key: "escalatedSummary",
    label: "Escalated incidents summary",
    desc: "Active and resolved pages that required a human responder.",
  },
  {
    key: "autoHandledWins",
    label: "Auto-handled wins",
    desc: "Alerts mitigated autonomously by Cinipal without paging on-call.",
  },
  {
    key: "suppressedNoise",
    label: "Suppressed noise breakdown",
    desc: "Flaky probes and non-actionable alerts filtered out by policy.",
  },
  {
    key: "mttrMetrics",
    label: "MTTR & pager load metrics",
    desc: "Shift-over-shift MTTR trend and page reduction percentage.",
  },
  {
    key: "openFollowUps",
    label: "Open follow-up tasks",
    desc: "Unfinished runbook drafts and remediation tickets from the shift.",
  },
];

const CADENCE_LABELS: Record<DigestSettings["cadence"], string> = {
  daily: "Daily",
  shift_handoff: "Shift handoff (every 12h)",
  weekly: "Weekly summary",
};

export function DigestSettingsTab() {
  const queryClient = useQueryClient();
  const formatTime = useFormatTime();

  const [enabled, setEnabled] = useState(true);
  const [cadence, setCadence] = useState<DigestSettings["cadence"]>("shift_handoff");
  const [sendTimeUtc, setSendTimeUtc] = useState("08:00");
  const [timezone, setTimezone] = useState("Europe/Belgrade");
  const [slackChannel, setSlackChannel] = useState("#oncall-handoff");
  const [sections, setSections] = useState<DigestSections>({
    escalatedSummary: true,
    autoHandledWins: true,
    suppressedNoise: true,
    mttrMetrics: true,
    openFollowUps: false,
  });
  const [feedback, setFeedback] = useState<string | null>(null);

  const query = useQuery({
    queryKey: DIGEST_KEY,
    queryFn: getDigestSettings,
  });

  useEffect(() => {
    if (query.data) {
      setEnabled(query.data.enabled);
      setCadence(query.data.cadence);
      setSendTimeUtc(query.data.sendTimeUtc);
      setTimezone(query.data.timezone);
      setSlackChannel(query.data.slackChannel);
      setSections(query.data.sections);
    }
  }, [query.data]);

  const saveMutation = useMutation({
    mutationFn: () =>
      updateDigestSettings({
        enabled,
        cadence,
        sendTimeUtc,
        timezone,
        slackChannel,
        sections,
      }),
    onSuccess: (updated) => {
      queryClient.setQueryData(DIGEST_KEY, updated);
      setFeedback("Digest settings saved.");
    },
  });

  const testMutation = useMutation({
    mutationFn: sendTestDigest,
    onSuccess: (res) => {
      void queryClient.invalidateQueries({ queryKey: DIGEST_KEY });
      setFeedback(`Test digest sent to ${res.channel}.`);
    },
  });

  if (query.isPending) return <Loading label="Loading digest settings" />;
  if (query.isError) return <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />;

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    saveMutation.mutate();
  };

  const toggleSection = (key: keyof DigestSections) => {
    setSections((prev) => ({ ...prev, [key]: !prev[key] }));
    setFeedback(null);
  };

  return (
    <div className="oc-digest-layout">
      <section className="oc-panel" aria-label="On-call digest configuration">
        <div className="oc-panel-head">
          <div>
            <h2>On-call Digest Settings</h2>
            <p className="muted">Last sent {formatTime(query.data.lastSentAt)}</p>
          </div>
          {feedback && (
            <span className="oc-saved-badge" role="status">
              {feedback}
            </span>
          )}
        </div>

        <form className="oc-digest-form" onSubmit={handleSubmit}>
          <label className="oc-toggle-row">
            <input
              type="checkbox"
              checked={enabled}
              onChange={(event) => {
                setEnabled(event.target.checked);
                setFeedback(null);
              }}
            />
            <span>
              <strong>Enable automated on-call digest</strong>
              <span className="muted">Posts a shift summary to Slack on your chosen schedule.</span>
            </span>
          </label>

          <div className="oc-digest-grid">
            <label className="oc-field">
              <span>Schedule cadence</span>
              <select
                value={cadence}
                onChange={(event) => {
                  setCadence(event.target.value as DigestSettings["cadence"]);
                  setFeedback(null);
                }}
              >
                <option value="shift_handoff">Shift handoff (every 12h)</option>
                <option value="daily">Daily</option>
                <option value="weekly">Weekly</option>
              </select>
            </label>

            <label className="oc-field">
              <span>Send time (UTC)</span>
              <input
                type="time"
                value={sendTimeUtc}
                onChange={(event) => {
                  setSendTimeUtc(event.target.value);
                  setFeedback(null);
                }}
              />
            </label>

            <label className="oc-field">
              <span>Timezone</span>
              <select
                value={timezone}
                onChange={(event) => {
                  setTimezone(event.target.value);
                  setFeedback(null);
                }}
              >
                <option value="UTC">UTC</option>
                <option value="Europe/Belgrade">Europe/Belgrade</option>
                <option value="America/New_York">America/New_York</option>
                <option value="America/Los_Angeles">America/Los_Angeles</option>
              </select>
            </label>

            <label className="oc-field">
              <span>Slack destination channel</span>
              <select
                value={slackChannel}
                onChange={(event) => {
                  setSlackChannel(event.target.value);
                  setFeedback(null);
                }}
              >
                {SLACK_CHANNELS.map((channel) => (
                  <option key={channel} value={channel}>
                    {channel}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <fieldset className="oc-fieldset">
            <legend>Included digest sections</legend>
            <div className="oc-section-checks">
              {SECTION_OPTIONS.map((opt) => (
                <label key={opt.key} className="oc-toggle-row">
                  <input
                    type="checkbox"
                    checked={sections[opt.key]}
                    onChange={() => toggleSection(opt.key)}
                  />
                  <span>
                    <strong>{opt.label}</strong>
                    <span className="muted">{opt.desc}</span>
                  </span>
                </label>
              ))}
            </div>
          </fieldset>

          <div className="oc-action-group">
            <button type="submit" className="button primary" disabled={saveMutation.isPending}>
              {saveMutation.isPending ? "Saving…" : "Save digest settings"}
            </button>
            <button
              type="button"
              className="button"
              disabled={testMutation.isPending || !enabled}
              onClick={() => testMutation.mutate()}
            >
              {testMutation.isPending ? "Sending…" : "Send test digest"}
            </button>
          </div>
        </form>
      </section>

      <section className="oc-panel" aria-label="Slack digest preview">
        <div className="oc-panel-head">
          <h2>Slack Digest Preview</h2>
          <code className="oc-code-pill">{slackChannel}</code>
        </div>

        <div className={`oc-slack-preview ${!enabled ? "is-paused" : ""}`}>
          <div className="oc-slack-head">
            <span className="oc-slack-avatar" aria-hidden="true">
              CP
            </span>
            <div>
              <strong>Cinipal On-call</strong>{" "}
              <span className="oc-slack-app">APP</span>
              <p className="muted oc-slack-meta">
                {enabled
                  ? `${CADENCE_LABELS[cadence]} · ${sendTimeUtc} UTC (${timezone}) → ${slackChannel}`
                  : "Digest delivery is currently paused"}
              </p>
            </div>
          </div>

          <div className="oc-slack-body">
            <p className="oc-slack-title">On-call Shift Digest · Production SRE</p>

            {sections.escalatedSummary && (
              <div className="oc-slack-block">
                <strong>Escalated (2)</strong>
                <p>• StalePrices on orders-sync — Open · flag rollback awaiting approval</p>
                <p>• PaymentWebhookFailures on eu-central-1b — Acked · 5xx down to 0.3%</p>
              </div>
            )}

            {sections.autoHandledWins && (
              <div className="oc-slack-block">
                <strong>Auto-handled by Cinipal (2)</strong>
                <p>• OrderQueueBacklog — scaled consumers 8 → 12, drained in 14m</p>
                <p>• KubePodOOMKilled (analytics-worker) — summarized for morning catch-up</p>
              </div>
            )}

            {sections.suppressedNoise && (
              <div className="oc-slack-block">
                <strong>Suppressed Noise (2)</strong>
                <p>• Filtered SyntheticProbeFlake (1 POP) and DevBatchTimeout (staging)</p>
              </div>
            )}

            {sections.mttrMetrics && (
              <div className="oc-slack-block">
                <strong>Shift Metrics</strong>
                <p>• Avg MTTR: 12.6m (-36% vs 7d) · 67% of alerts handled without paging human</p>
              </div>
            )}

            {sections.openFollowUps && (
              <div className="oc-slack-block">
                <strong>Open Follow-ups</strong>
                <p>• Add secondary EIP to nat-0b9a2f before weekend peak</p>
                <p>• Raise analytics-worker memory limit 2Gi → 4Gi</p>
              </div>
            )}

            {!Object.values(sections).some(Boolean) && (
              <p className="muted">Select at least one section to populate the digest preview.</p>
            )}
          </div>
        </div>
      </section>
    </div>
  );
}
