import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useRef, useState } from "react";
import { Link, useNavigate } from "react-router";
import { listConnections } from "../../api/connections";
import { listAlerts, listInvestigations, startInvestigation } from "../../api/investigations";
import type { PageModule } from "../../app/pages";
import { useFormatTime } from "../../app/time";
import {
  getOrgName,
  isSetupDismissed,
  setOrgName,
  setSetupDismissed,
  useWorkspaceSubscription,
} from "../../app/workspaceStore";
import { can, useMe } from "../../auth/session";
import { ErrorNotice, Loading } from "../../ui/states";
import "./home.css";

type DepthMode = "default" | "lightning";
type SuggestionCategory = "Metrics" | "Logs" | "Deployments" | "Alerts";

const SUGGESTION_CATEGORIES: SuggestionCategory[] = ["Metrics", "Logs", "Deployments", "Alerts"];

const PROMPT_SUGGESTIONS: Record<SuggestionCategory, { title: string; prompt: string }[]> = {
  Metrics: [
    {
      title: "Order queue backlog growth",
      prompt: "Why is the @orders-sync queue backlog rising over the last 30 minutes? Show queue depth and consumer throughput.",
    },
    {
      title: "Price cache staleness",
      prompt: "/metrics Check price_age_seconds by supplier for @orders-sync and highlight any supplier over the 15m SLO.",
    },
    {
      title: "Payment webhook latency",
      prompt: "Compare p95 latency and error rate on @payment-webhook over the last 2 hours vs yesterday.",
    },
  ],
  Logs: [
    {
      title: "Consumer silence in Loki",
      prompt: "/logs Search @orders-sync logs for consumer stalls, timeouts, or DB pool exhaustion in the last 15 minutes.",
    },
    {
      title: "Signature verification failures",
      prompt: "Find all HTTP 401/500 signature check failures on @payment-webhook and group by error reason.",
    },
    {
      title: "Cache rebuild errors",
      prompt: "Show errors mentioning 'price cache' or 'northwind' in @orders-sync logs since the last restart.",
    },
  ],
  Deployments: [
    {
      title: "Correlate latest deploy",
      prompt: "/deploy What changed in the last production deploy of @orders-sync, and did error rates change right after?",
    },
    {
      title: "Config & feature flag diffs",
      prompt: "Check recent feature flag or environment variable changes affecting @orders-sync and @payment-webhook.",
    },
    {
      title: "Rollback readiness check",
      prompt: "Summarize the blast radius of rolling back @orders-sync to the previous release.",
    },
  ],
  Alerts: [
    {
      title: "Triage OrderQueueBacklog",
      prompt: "Triage the firing OrderQueueBacklog alert on @orders-sync and list the top 2 hypotheses with evidence.",
    },
    {
      title: "Triage PaymentWebhookFailures",
      prompt: "Investigate PaymentWebhookFailures on @payment-webhook and check if the signing key rotated recently.",
    },
    {
      title: "Alert noise summary",
      prompt: "Summarize which alerts fired in the last 24 hours, their root causes, and any repeat patterns.",
    },
  ],
};

function HomePage() {
  useWorkspaceSubscription();
  const me = useMe();
  const canRun = can(me, "investigations.run");
  const navigate = useNavigate();
  const client = useQueryClient();
  const formatTime = useFormatTime();

  const [prompt, setPrompt] = useState("");
  const [depth, setDepth] = useState<DepthMode>("default");
  const [category, setCategory] = useState<SuggestionCategory>("Metrics");
  const [orgInput, setOrgInput] = useState(() => getOrgName());
  const [orgSaved, setOrgSaved] = useState(false);
  const [dismissed, setDismissed] = useState(() => isSetupDismissed());
  const composerRef = useRef<HTMLTextAreaElement>(null);

  const investigationsQuery = useQuery({
    queryKey: ["investigations", "home"],
    queryFn: () => listInvestigations({ scope: "mine", limit: 6 }),
  });

  const alertsQuery = useQuery({
    queryKey: ["alerts", "home"],
    queryFn: listAlerts,
  });

  const connectionsQuery = useQuery({
    queryKey: ["connections", "home"],
    queryFn: listConnections,
    retry: false,
  });

  const startInvMutation = useMutation({
    mutationFn: (body: { question?: string; alert_id?: string }) => startInvestigation(body),
    onSuccess: (created) => {
      void client.invalidateQueries({ queryKey: ["investigations"] });
      void client.invalidateQueries({ queryKey: ["alerts"] });
      navigate(`/investigations/${created.id}`);
    },
  });

  const handleComposerSubmit = (event: FormEvent) => {
    event.preventDefault();
    const trimmed = prompt.trim();
    if (!trimmed || !canRun) return;
    if (__MOCK_API__) navigate("/chat", { state: { initialPrompt: trimmed, depth } });
    else if (!startInvMutation.isPending) startInvMutation.mutate({ question: trimmed });
  };

  const handleDeepInvestigate = () => {
    const trimmed = prompt.trim();
    if (!trimmed || !canRun || startInvMutation.isPending) return;
    startInvMutation.mutate({ question: trimmed });
  };

  const handleSaveOrg = (event: FormEvent) => {
    event.preventDefault();
    setOrgName(orgInput);
    setOrgSaved(true);
  };

  const handleDismissSetup = () => {
    setSetupDismissed(true);
    setDismissed(true);
  };

  const activeInvestigations = (investigationsQuery.data?.items ?? []).slice(0, 4);
  const recentEscalations = alertsQuery.data?.items ?? [];
  const connections = connectionsQuery.data?.items ?? [];
  const healthyConnections = connections.filter((c) => c.health === "healthy").length;

  return (
    <div className="home-page">
      <section className="home-hero" aria-labelledby="home-hero-heading">
        <div className="home-hero-head">
          <h1 id="home-hero-heading">What would you like to investigate?</h1>
          <p className="muted">
            Ask across metrics, logs, deployments, and alerts — or launch a full Deep Investigation.
          </p>
        </div>

        <form className="home-composer" onSubmit={handleComposerSubmit}>
          <label htmlFor="home-prompt-input" className="sr-only">
            Investigation prompt
          </label>
          <textarea
            ref={composerRef}
            id="home-prompt-input"
            className="home-composer-input"
            rows={3}
            value={prompt}
            disabled={!canRun}
            placeholder="Describe a symptom, paste an alert, or type /metrics, /logs, or @orders-sync…"
            onChange={(event) => setPrompt(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey) {
                handleComposerSubmit(event);
              }
            }}
          />

          <div className="home-composer-bar">
            <div className="home-depth-toggle" role="group" aria-label="Depth mode">
              <button
                type="button"
                className={`home-depth-btn ${depth === "default" ? "active" : ""}`}
                aria-pressed={depth === "default"}
                onClick={() => setDepth("default")}
              >
                Default
              </button>
              <button
                type="button"
                className={`home-depth-btn ${depth === "lightning" ? "active" : ""}`}
                aria-pressed={depth === "lightning"}
                onClick={() => setDepth("lightning")}
              >
                Lightning
              </button>
              <span className="home-depth-hint muted">
                {depth === "lightning"
                  ? "Fast single-pass triage"
                  : "Deep multi-source correlation"}
              </span>
            </div>

            <div className="home-composer-actions">
              <button
                type="button"
                className="button"
                disabled={!canRun || !prompt.trim() || startInvMutation.isPending}
                onClick={handleDeepInvestigate}
              >
                {startInvMutation.isPending ? "Starting…" : "Deep Investigation"}
              </button>
              <button type="submit" className="button primary" disabled={!canRun || !prompt.trim()}>
                {__MOCK_API__ ? "Ask Cinipal" : "Start investigation"}
              </button>
            </div>
          </div>
        </form>

        {startInvMutation.isError && <ErrorNotice error={startInvMutation.error} />}

        <div className="home-suggestions" aria-label="Prompt suggestions">
          <div className="home-suggestion-tabs" role="tablist" aria-label="Suggestion categories">
            {SUGGESTION_CATEGORIES.map((cat) => (
              <button
                key={cat}
                type="button"
                role="tab"
                aria-selected={category === cat}
                className={`home-cat-tab ${category === cat ? "active" : ""}`}
                onClick={() => setCategory(cat)}
              >
                {cat}
              </button>
            ))}
          </div>

          <div className="home-suggestion-grid">
            {PROMPT_SUGGESTIONS[category].map((item) => (
              <button
                key={item.title}
                type="button"
                className="home-suggestion-card"
                onClick={() => {
                  setPrompt(item.prompt);
                  composerRef.current?.focus();
                }}
              >
                <span className="home-suggestion-title">{item.title}</span>
                <span className="home-suggestion-prompt">{item.prompt}</span>
              </button>
            ))}
          </div>
        </div>
      </section>

      {!dismissed && (
        <section className="home-setup-card" aria-labelledby="home-setup-heading">
          <div className="home-setup-head">
            <div>
              <h2 id="home-setup-heading">Guided setup</h2>
              <p className="muted home-setup-sub">
                Finish configuring your workspace so Cinipal can correlate telemetry and escalate alerts.
              </p>
            </div>
            <button type="button" className="button home-dismiss-btn" onClick={handleDismissSetup}>
              Dismiss
            </button>
          </div>

          <div className="home-setup-steps">
            <form className="home-setup-step" onSubmit={handleSaveOrg}>
              <div className="home-step-header">
                <span className="home-step-num">1</span>
                <div>
                  <p className="home-step-title">Set organization name</p>
                  <p className="muted home-step-desc">Shown across the workspace sidebar and shared threads.</p>
                </div>
              </div>
              <div className="home-step-controls">
                <label htmlFor="setup-org-name" className="sr-only">
                  Organization name
                </label>
                <input
                  id="setup-org-name"
                  type="text"
                  className="home-input"
                  value={orgInput}
                  onChange={(event) => {
                    setOrgSaved(false);
                    setOrgInput(event.target.value);
                  }}
                  placeholder="Acme SRE"
                />
                <button type="submit" className="button primary">
                  Save
                </button>
                {orgSaved && (
                  <span className="home-saved-badge" role="status">
                    Saved
                  </span>
                )}
              </div>
            </form>

            <div className="home-setup-step">
              <div className="home-step-header">
                <span className="home-step-num">2</span>
                <div>
                  <p className="home-step-title">Connect first integration</p>
                  <p className="muted home-step-desc">
                    {connections.length > 0
                      ? `${connections.length} configured (${healthyConnections} healthy).`
                      : "Connect Grafana, GitHub, or Sentry for read-only telemetry."}
                  </p>
                </div>
              </div>
              <div className="home-step-controls">
                <Link to="/integrations" className="button">
                  {connections.length > 0 ? "Manage integrations" : "Connect integration"}
                </Link>
              </div>
            </div>
          </div>
        </section>
      )}

      <div className="home-panels">
        <section className="home-panel" aria-labelledby="home-escalations-heading">
          <div className="home-panel-head">
            <h2 id="home-escalations-heading">Recent escalations</h2>
            <Link to="/investigations" className="home-panel-link">
              View all
            </Link>
          </div>

          {alertsQuery.isPending ? (
            <Loading label="Loading escalations" />
          ) : alertsQuery.isError ? (
            <ErrorNotice error={alertsQuery.error} onRetry={() => void alertsQuery.refetch()} />
          ) : recentEscalations.length === 0 ? (
            <p className="muted">No recent alert escalations.</p>
          ) : (
            <ul className="home-card-list">
              {recentEscalations.map((alert) => (
                <li key={alert.id} className="home-item-card">
                  <div className="home-item-top">
                    <span className={`home-pill home-pill-${alert.severity}`}>{alert.severity}</span>
                    <span className={`home-pill home-pill-${alert.state}`}>{alert.state}</span>
                    <span className="home-service-tag">{alert.service}</span>
                  </div>
                  <p className="home-item-title">{alert.name}</p>
                  <div className="home-item-foot">
                    <time dateTime={alert.started_at} className="muted">
                      {formatTime(alert.started_at)}
                    </time>
                    {alert.investigation_id ? (
                      <Link to={`/investigations/${alert.investigation_id}`} className="home-item-action">
                        Open investigation →
                      </Link>
                    ) : (
                      <button
                        type="button"
                        className="home-item-action-btn"
                        disabled={!canRun || startInvMutation.isPending}
                        onClick={() => startInvMutation.mutate({ alert_id: alert.id })}
                      >
                        Investigate →
                      </button>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="home-panel" aria-labelledby="home-active-heading">
          <div className="home-panel-head">
            <h2 id="home-active-heading">Active investigations</h2>
            <Link to="/investigations" className="home-panel-link">
              All investigations
            </Link>
          </div>

          {investigationsQuery.isPending ? (
            <Loading label="Loading investigations" />
          ) : investigationsQuery.isError ? (
            <ErrorNotice error={investigationsQuery.error} onRetry={() => void investigationsQuery.refetch()} />
          ) : activeInvestigations.length === 0 ? (
            <p className="muted">No investigations yet. Use the prompt above to start one.</p>
          ) : (
            <ul className="home-card-list">
              {activeInvestigations.map((inv) => (
                <li key={inv.id} className="home-item-card">
                  <div className="home-item-top">
                    <span className={`home-pill home-pill-${inv.status}`}>{inv.status}</span>
                    {inv.service && <span className="home-service-tag">{inv.service}</span>}
                    <span className="muted home-source-label">{inv.source}</span>
                  </div>
                  <Link to={`/investigations/${inv.id}`} className="home-item-title-link">
                    {inv.title}
                  </Link>
                  <div className="home-item-foot">
                    <time dateTime={inv.created_at} className="muted">
                      {formatTime(inv.created_at)}
                    </time>
                    <Link to={`/investigations/${inv.id}`} className="home-item-action">
                      Inspect →
                    </Link>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
}

export const page: PageModule = {
  title: "Home",
  path: "",
  navOrder: 0,
  element: <HomePage />,
};
