import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useRef, useState } from "react";
import { useNavigate } from "react-router";
import { type Extraction, extractInvestigation, startInvestigation } from "../../api/investigations";
import { ErrorNotice } from "../../ui/states";
import { startInvestigationWithOptions } from "./parityApi";
import type { DepthMode, ParityStartInvestigation } from "./types";

const AVAILABLE_SKILLS = [
  { id: "lgtm-rca", label: "LGTM RCA" },
  { id: "k8s-pod-triage", label: "K8s Pod Triage" },
  { id: "deploy-diff-audit", label: "Deploy Diff Audit" },
  { id: "webhook-signature-audit", label: "Webhook Audit" },
  { id: "redis-lock-check", label: "Redis Lock Check" },
];

const TIMEZONES = [
  "UTC",
  "America/New_York",
  "America/Los_Angeles",
  "Europe/London",
  "Europe/Belgrade",
  "Asia/Tokyo",
];

const RECENT_ESCALATIONS = [
  {
    label: "OrderQueueBacklog · orders-sync",
    prompt: '[FIRING:1] Alertname: OrderQueueBacklog service=orders-sync environment=production last 15 min "consumer lag"',
  },
  {
    label: "StalePrices · northwind",
    prompt: '[FIRING:1] Alertname: StalePrices service=orders-sync environment=production last 30 min "price cache"',
  },
];

const SUGGESTED_PROMPTS = [
  {
    label: "Deploy #4182 regression",
    prompt: 'Check orders-sync error rate and Redis cache rebuilds after deploy #4182 in last 45 min "lock timeout"',
  },
  {
    label: "Payment webhook 5xx",
    prompt: 'Why are payment-webhook callbacks failing signature verification in production over the last 20 min?',
  },
];

export function Composer({ canRun }: { canRun: boolean }) {
  const client = useQueryClient();
  const navigate = useNavigate();
  const [text, setText] = useState("");
  const [draft, setDraft] = useState<Extraction | null>(null);
  const [newErrorString, setNewErrorString] = useState("");
  const [depthMode, setDepthMode] = useState<DepthMode>("default");
  const [referenceTime, setReferenceTime] = useState("");
  const [timezone, setTimezone] = useState("UTC");
  const [attachedSkills, setAttachedSkills] = useState<string[]>(["lgtm-rca"]);
  const startingRef = useRef(false);

  const toggleSkill = (skillId: string) => {
    setAttachedSkills((prev) =>
      prev.includes(skillId) ? prev.filter((id) => id !== skillId) : [...prev, skillId],
    );
  };

  const extract = useMutation({
    mutationFn: (raw: string) => extractInvestigation(raw),
    onSuccess: (result) => {
      if (referenceTime) {
        const refMs = Date.parse(referenceTime);
        if (!Number.isNaN(refMs)) {
          setDraft({
            ...result,
            window: {
              start: new Date(refMs - 60 * 60_000).toISOString(),
              end: new Date(refMs).toISOString(),
              source: "explicit",
            },
          });
        } else {
          setDraft(result);
        }
      } else {
        setDraft(result);
      }
      setNewErrorString("");
      start.reset();
    },
  });

  const start = useMutation({
    mutationFn: (body: ParityStartInvestigation) => startInvestigationWithOptions(body),
    onSuccess: (started) => {
      void client.invalidateQueries({ queryKey: ["investigations"] });
      void client.invalidateQueries({ queryKey: ["investigations-count"] });
      setText("");
      setDraft(null);
      navigate(`/investigations/${started.id}`);
    },
    onSettled: () => {
      startingRef.current = false;
    },
  });

  const startProduction = useMutation({
    mutationFn: (question: string) => startInvestigation({ question }),
    onSuccess: (started) => {
      void client.invalidateQueries({ queryKey: ["investigations"] });
      navigate(`/investigations/${started.id}`);
    },
  });

  const handleExtract = (event: FormEvent) => {
    event.preventDefault();
    if (!canRun || extract.isPending || !text.trim()) return;
    extract.mutate(text.trim());
  };

  const handleConfirm = (event: FormEvent) => {
    event.preventDefault();
    if (!canRun || !draft || startingRef.current || start.isPending) return;
    startingRef.current = true;
    const normalized: Extraction = {
      service: draft.service?.trim() || null,
      environment: draft.environment?.trim() || null,
      alert_name: draft.alert_name?.trim() || null,
      error_strings: draft.error_strings.map((item) => item.trim()).filter(Boolean),
      window: {
        start: draft.window.start.trim(),
        end: draft.window.end.trim(),
        source: draft.window.source,
      },
    };
    start.mutate({
      question: text.trim(),
      extraction: normalized,
      depth_mode: depthMode,
      skills: attachedSkills,
      reference_time: referenceTime || null,
      timezone,
    });
  };

  const addErrorString = () => {
    const clean = newErrorString.trim();
    if (!clean || !draft) return;
    if (!draft.error_strings.includes(clean)) {
      setDraft({ ...draft, error_strings: [...draft.error_strings, clean] });
    }
    setNewErrorString("");
  };

  const removeErrorString = (index: number) => {
    if (!draft) return;
    setDraft({
      ...draft,
      error_strings: draft.error_strings.filter((_, i) => i !== index),
    });
  };

  if (!__MOCK_API__) {
    return (
      <section className="inv-panel inv-composer" aria-labelledby="composer-heading">
        <h2 id="composer-heading">Start an investigation</h2>
        <form className="inv-composer-form" onSubmit={(event) => {
          event.preventDefault();
          if (canRun && text.trim() && !startProduction.isPending) startProduction.mutate(text.trim());
        }}>
          <label htmlFor="composer-input" className="sr-only">Question or pasted alert</label>
          <textarea id="composer-input" className="inv-textarea" rows={3} value={text}
            placeholder="Describe a symptom or paste an alert" maxLength={10000}
            disabled={!canRun || startProduction.isPending} onChange={(event) => setText(event.target.value)} />
          {startProduction.isError && <ErrorNotice error={startProduction.error} />}
          <button type="submit" className="button primary" disabled={!canRun || !text.trim() || startProduction.isPending}>
            {startProduction.isPending ? "Starting…" : "Start investigation"}
          </button>
        </form>
      </section>
    );
  }

  if (draft) {
    return (
      <section className="inv-panel inv-composer" aria-labelledby="composer-confirm-heading">
        <div className="inv-panel-header">
          <div>
            <h2 id="composer-confirm-heading">Review extracted details</h2>
            <p className="muted inv-panel-hint">
              Check or edit the entities and time window before starting ({depthMode === "lightning" ? "Lightning" : "Default"} mode · {timezone}).
            </p>
          </div>
          <button
            type="button"
            className="button"
            disabled={start.isPending}
            onClick={() => {
              setDraft(null);
              start.reset();
            }}
          >
            Edit prompt
          </button>
        </div>

        <p className="inv-composer-prompt">{text.trim()}</p>

        <form className="inv-composer-confirm" onSubmit={handleConfirm} noValidate>
          <div className="inv-composer-grid">
            <div className="inv-field">
              <label htmlFor="composer-service">Service</label>
              <input
                id="composer-service"
                type="text"
                className="inv-input"
                value={draft.service ?? ""}
                placeholder="None detected"
                disabled={!canRun || start.isPending}
                onChange={(event) => setDraft({ ...draft, service: event.target.value || null })}
              />
            </div>

            <div className="inv-field">
              <label htmlFor="composer-environment">Environment</label>
              <input
                id="composer-environment"
                type="text"
                className="inv-input"
                value={draft.environment ?? ""}
                placeholder="None detected"
                disabled={!canRun || start.isPending}
                onChange={(event) => setDraft({ ...draft, environment: event.target.value || null })}
              />
            </div>

            <div className="inv-field">
              <label htmlFor="composer-alert">Alert name</label>
              <input
                id="composer-alert"
                type="text"
                className="inv-input"
                value={draft.alert_name ?? ""}
                placeholder="None detected"
                disabled={!canRun || start.isPending}
                onChange={(event) => setDraft({ ...draft, alert_name: event.target.value || null })}
              />
            </div>
          </div>

          <div className="inv-field">
            <label htmlFor="composer-error-input">Error strings</label>
            {draft.error_strings.length > 0 && (
              <ul className="inv-chip-list" aria-label="Extracted error strings">
                {draft.error_strings.map((err, index) => (
                  <li key={`${err}-${index}`} className="inv-chip">
                    <code>{err}</code>
                    <button
                      type="button"
                      className="inv-chip-remove"
                      aria-label={`Remove ${err}`}
                      disabled={!canRun || start.isPending}
                      onClick={() => removeErrorString(index)}
                    >
                      ×
                    </button>
                  </li>
                ))}
              </ul>
            )}
            <div className="inv-inline-form">
              <input
                id="composer-error-input"
                type="text"
                className="inv-input"
                value={newErrorString}
                placeholder="Add an error string"
                disabled={!canRun || start.isPending}
                onChange={(event) => setNewErrorString(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter") {
                    event.preventDefault();
                    addErrorString();
                  }
                }}
              />
              <button
                type="button"
                className="button"
                disabled={!canRun || start.isPending || !newErrorString.trim()}
                onClick={addErrorString}
              >
                Add
              </button>
            </div>
          </div>

          <div className="inv-window-section">
            <div className="inv-panel-header">
              <span className="inv-field-label">Time window ({timezone})</span>
              <span className={`inv-badge window-${draft.window.source}`}>
                {draft.window.source === "explicit" ? "Explicit" : "Inferred"}
              </span>
            </div>
            <div className="inv-composer-window-grid">
              <div className="inv-field">
                <label htmlFor="composer-window-start">Window start</label>
                <input
                  id="composer-window-start"
                  type="text"
                  className="inv-input inv-mono-input"
                  value={draft.window.start}
                  disabled={!canRun || start.isPending}
                  onChange={(event) =>
                    setDraft({
                      ...draft,
                      window: { ...draft.window, start: event.target.value, source: "explicit" },
                    })
                  }
                />
              </div>
              <div className="inv-field">
                <label htmlFor="composer-window-end">Window end</label>
                <input
                  id="composer-window-end"
                  type="text"
                  className="inv-input inv-mono-input"
                  value={draft.window.end}
                  disabled={!canRun || start.isPending}
                  onChange={(event) =>
                    setDraft({
                      ...draft,
                      window: { ...draft.window, end: event.target.value, source: "explicit" },
                    })
                  }
                />
              </div>
            </div>
          </div>

          {start.isError && <ErrorNotice error={start.error} />}

          <div className="inv-composer-actions">
            <button
              type="button"
              className="button"
              disabled={start.isPending}
              onClick={() => {
                setDraft(null);
                start.reset();
              }}
            >
              Back
            </button>
            <button type="submit" className="button primary" disabled={!canRun || start.isPending}>
              {start.isPending ? "Starting…" : "Confirm & start"}
            </button>
          </div>
        </form>
      </section>
    );
  }

  return (
    <section className="inv-panel inv-composer" aria-labelledby="composer-heading">
      <div className="inv-panel-header">
        <div>
          <h2 id="composer-heading">Start an investigation</h2>
          <p className="muted inv-panel-hint">
            Ask a question or paste a Grafana alert to extract entities and a time window.
          </p>
        </div>

        <div className="inv-scope inv-depth-toggle" role="group" aria-label="Depth mode">
          <button
            type="button"
            aria-pressed={depthMode === "default"}
            disabled={!canRun || extract.isPending}
            onClick={() => setDepthMode("default")}
          >
            Default
          </button>
          <button
            type="button"
            aria-pressed={depthMode === "lightning"}
            disabled={!canRun || extract.isPending}
            onClick={() => setDepthMode("lightning")}
          >
            Lightning
          </button>
        </div>
      </div>

      <form className="inv-composer-form" onSubmit={handleExtract} noValidate>
        <label htmlFor="composer-input" className="sr-only">
          Question or pasted incident
        </label>
        <textarea
          id="composer-input"
          className="inv-textarea"
          rows={3}
          value={text}
          placeholder='Ask a question or paste an alert, e.g. StalePrices on orders-sync, last 20 min: "cache miss"'
          disabled={!canRun || extract.isPending}
          onChange={(event) => setText(event.target.value)}
        />

        <div className="inv-composer-options-row">
          <div className="inv-field inv-ref-time-field">
            <label htmlFor="composer-ref-time">Reference time</label>
            <input
              id="composer-ref-time"
              type="datetime-local"
              className="inv-input inv-mono-input"
              value={referenceTime}
              disabled={!canRun || extract.isPending}
              onChange={(event) => setReferenceTime(event.target.value)}
            />
          </div>

          <div className="inv-field inv-tz-field">
            <label htmlFor="composer-timezone">Timezone</label>
            <select
              id="composer-timezone"
              className="inv-select"
              value={timezone}
              disabled={!canRun || extract.isPending}
              onChange={(event) => setTimezone(event.target.value)}
            >
              {TIMEZONES.map((tz) => (
                <option key={tz} value={tz}>
                  {tz}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="inv-field">
          <span className="inv-field-label">Attached skills</span>
          <div className="inv-chip-list" role="group" aria-label="Skill attachments">
            {AVAILABLE_SKILLS.map((skill) => {
              const selected = attachedSkills.includes(skill.id);
              return (
                <button
                  key={skill.id}
                  type="button"
                  className={`inv-skill-chip${selected ? " active" : ""}`}
                  aria-pressed={selected}
                  disabled={!canRun || extract.isPending}
                  onClick={() => toggleSkill(skill.id)}
                >
                  <span>{selected ? "✓" : "+"}</span>
                  <span>{skill.label}</span>
                </button>
              );
            })}
          </div>
        </div>

        <div className="inv-quickfill-grid">
          <div className="inv-quickfill-group">
            <span className="inv-field-label">Recent escalations</span>
            <div className="inv-chip-list">
              {RECENT_ESCALATIONS.map((item) => (
                <button
                  key={item.label}
                  type="button"
                  className="inv-quickfill-btn"
                  disabled={!canRun || extract.isPending}
                  onClick={() => setText(item.prompt)}
                >
                  {item.label}
                </button>
              ))}
            </div>
          </div>

          <div className="inv-quickfill-group">
            <span className="inv-field-label">Suggested prompts</span>
            <div className="inv-chip-list">
              {SUGGESTED_PROMPTS.map((item) => (
                <button
                  key={item.label}
                  type="button"
                  className="inv-quickfill-btn"
                  disabled={!canRun || extract.isPending}
                  onClick={() => setText(item.prompt)}
                >
                  {item.label}
                </button>
              ))}
            </div>
          </div>
        </div>

        {!canRun && (
          <p className="muted inv-panel-hint">You do not have permission to start an investigation.</p>
        )}

        {extract.isError && <ErrorNotice error={extract.error} />}

        <div className="inv-composer-actions">
          <button
            type="submit"
            className="button primary"
            disabled={!canRun || extract.isPending || !text.trim()}
          >
            {extract.isPending ? "Extracting…" : "Extract & review"}
          </button>
        </div>
      </form>
    </section>
  );
}
