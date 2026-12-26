import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useEffect, useState } from "react";
import { ErrorNotice, Loading } from "../../ui/states";
import {
  createCustomMcpServer,
  createWebhookEndpoint,
  getSlackBehavior,
  listCustomMcpServers,
  listWebhookEndpoints,
  rotateWebhookToken,
  saveSlackBehavior,
  type SlackBehaviorConfig,
  testCustomMcpServer,
  testWebhookEndpoint,
  toggleWebhookEndpoint,
  type WebhookEndpoint,
  type WebhookEndpointWithToken,
  type WebhookHealthCheckResult,
} from "./opsApi";
import { formatRelativeTime } from "./vendors";

type OpsSubTab = "mcp" | "webhooks" | "slack";

const CHANNEL_TYPE_LABELS: Record<SlackBehaviorConfig["channels"][number]["type"], string> = {
  incident_hub: "Incident hub",
  dedicated_incident: "Dedicated incident",
  service_triage: "Service triage",
  ask_only: "Ask-only Q&A",
};

function defaultSamplePayload(wh: WebhookEndpoint): string {
  if (wh.kind === "grafana") {
    return JSON.stringify(
      {
        alerts: [
          {
            fingerprint: "sample-fp-1",
            status: "firing",
            startsAt: "2026-12-25T10:00:00Z",
            labels: { alertname: "HighErrorRate", severity: "critical" },
            annotations: { summary: "Sample Grafana alert" },
          },
        ],
      },
      null,
      2,
    );
  }
  return JSON.stringify(
    {
      id: "sample-alert-1",
      time: "2026-12-25T10:00:00Z",
      action: "fire",
      labels: { alertname: "SampleAlert", service: "orders-sync" },
    },
    null,
    2,
  );
}

interface RevealedTokenBanner {
  name: string;
  endpointUrl: string;
  token: string;
  reason: "created" | "rotated";
}

export function OpsPanels() {
  const queryClient = useQueryClient();
  const [subTab, setSubTab] = useState<OpsSubTab>(__MOCK_API__ ? "mcp" : "webhooks");

  // Custom MCP state
  const [mcpName, setMcpName] = useState("");
  const [mcpUrl, setMcpUrl] = useState("");
  const [mcpTransport, setMcpTransport] = useState<"streamable_http" | "sse">("streamable_http");
  const [mcpAuth, setMcpAuth] = useState<"bearer" | "none" | "header">("bearer");
  const [mcpStatusNote, setMcpStatusNote] = useState<string | null>(null);

  // Webhook state
  const [whName, setWhName] = useState("");
  const [whSource, setWhSource] = useState<WebhookEndpoint["source"]>("grafana");
  const [whSeverity, setWhSeverity] = useState<WebhookEndpoint["min_severity"]>("warning");
  const [whAuto, setWhAuto] = useState(true);
  const [whNote, setWhNote] = useState<string | null>(null);
  const [revealedToken, setRevealedToken] = useState<RevealedTokenBanner | null>(null);
  const [tokenCopied, setTokenCopied] = useState(false);
  const [testingWhId, setTestingWhId] = useState<string | null>(null);
  const [testPayloadText, setTestPayloadText] = useState("");
  const [testResult, setTestResult] = useState<WebhookHealthCheckResult | null>(null);

  // Slack behavior state
  const [slackDraft, setSlackDraft] = useState<SlackBehaviorConfig | null>(null);
  const [slackSaved, setSlackSaved] = useState(false);

  const mcpQuery = useQuery({
    queryKey: ["integrations", "mcp-servers"],
    queryFn: listCustomMcpServers,
    enabled: __MOCK_API__,
  });

  const whQuery = useQuery({
    queryKey: ["integrations", "webhooks"],
    queryFn: listWebhookEndpoints,
  });

  const slackQuery = useQuery({
    queryKey: ["integrations", "slack-behavior"],
    queryFn: getSlackBehavior,
    enabled: __MOCK_API__,
  });

  useEffect(() => {
    if (slackQuery.data && !slackDraft) {
      setSlackDraft(slackQuery.data);
    }
  }, [slackQuery.data, slackDraft]);

  const addMcp = useMutation({
    mutationFn: () =>
      createCustomMcpServer({
        name: mcpName.trim(),
        url: mcpUrl.trim(),
        transport: mcpTransport,
        auth_mode: mcpAuth,
      }),
    onSuccess: (created) => {
      setMcpName("");
      setMcpUrl("");
      setMcpStatusNote(`Added custom MCP server ${created.name} (${created.tools_count} tools discovered).`);
      void queryClient.invalidateQueries({ queryKey: ["integrations", "mcp-servers"] });
    },
  });

  const testMcp = useMutation({
    mutationFn: (id: string) => testCustomMcpServer(id),
    onSuccess: (server) => {
      setMcpStatusNote(`MCP server ${server.name} responded healthy (${server.tools_count} tools).`);
      void queryClient.invalidateQueries({ queryKey: ["integrations", "mcp-servers"] });
    },
  });

  const addWebhook = useMutation({
    mutationFn: () =>
      createWebhookEndpoint({
        name: whName.trim(),
        source: whSource,
        auto_investigate: whAuto,
        min_severity: whSeverity,
      }),
    onSuccess: (created: WebhookEndpointWithToken) => {
      setWhName("");
      setWhNote(`Created webhook endpoint ${created.name}.`);
      setTokenCopied(false);
      setRevealedToken({
        name: created.name,
        endpointUrl: created.endpoint_url,
        token: created.token,
        reason: "created",
      });
      void queryClient.invalidateQueries({ queryKey: ["integrations", "webhooks"] });
    },
  });

  const rotateWebhook = useMutation({
    mutationFn: (id: string) => rotateWebhookToken(id),
    onSuccess: (rotated: WebhookEndpointWithToken) => {
      setWhNote(`Rotated token for ${rotated.name}. The previous token is now invalid.`);
      setTokenCopied(false);
      setRevealedToken({
        name: rotated.name,
        endpointUrl: rotated.endpoint_url,
        token: rotated.token,
        reason: "rotated",
      });
      void queryClient.invalidateQueries({ queryKey: ["integrations", "webhooks"] });
    },
  });

  const testWebhook = useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: string }) => testWebhookEndpoint(id, payload),
    onSuccess: (result) => {
      setTestResult(result);
      void queryClient.invalidateQueries({ queryKey: ["integrations", "webhooks"] });
    },
  });

  const toggleWebhook = useMutation({
    mutationFn: ({ id, enabled }: { id: string; enabled: boolean }) => toggleWebhookEndpoint(id, enabled),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["integrations", "webhooks"] });
    },
  });

  const saveSlack = useMutation({
    mutationFn: (next: SlackBehaviorConfig) => saveSlackBehavior(next),
    onMutate: () => setSlackSaved(false),
    onSuccess: (saved) => {
      setSlackDraft(saved);
      setSlackSaved(true);
      void queryClient.invalidateQueries({ queryKey: ["integrations", "slack-behavior"] });
    },
  });

  const handleMcpSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (!mcpName.trim() || !mcpUrl.trim()) return;
    addMcp.mutate();
  };

  const handleWebhookSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (!whName.trim()) return;
    addWebhook.mutate();
  };

  return (
    <section className="integrations-ops-section" aria-labelledby="ops-routing-heading">
      <div>
        <h2 id="ops-routing-heading">Custom MCP, Alert Webhooks &amp; Slack Channel Behavior</h2>
        <p className="integrations-lead">
          Register custom MCP tool servers, manage inbound alert webhook endpoints, and control how Cinipal behaves
          across Slack channel types.
        </p>
      </div>

      <div className="integrations-subtabs" role="tablist" aria-label="Integration routing tools">
        {__MOCK_API__ && <button
          type="button"
          role="tab"
          aria-selected={subTab === "mcp"}
          className="integrations-subtab"
          onClick={() => setSubTab("mcp")}
        >
          Custom MCP servers
        </button>}
        <button
          type="button"
          role="tab"
          aria-selected={subTab === "webhooks"}
          className="integrations-subtab"
          onClick={() => setSubTab("webhooks")}
        >
          Alert webhooks
        </button>
        {__MOCK_API__ && <button
          type="button"
          role="tab"
          aria-selected={subTab === "slack"}
          className="integrations-subtab"
          onClick={() => setSubTab("slack")}
        >
          Slack channel behavior
        </button>}
      </div>

      {subTab === "mcp" && (
        <div className="integrations-panel" role="tabpanel" aria-label="Custom MCP servers">
          {mcpStatusNote && (
            <div className="integrations-inline-alert integrations-inline-alert-success" role="status">
              <p>{mcpStatusNote}</p>
            </div>
          )}
          {mcpQuery.isPending ? (
            <Loading label="Loading custom MCP servers" />
          ) : mcpQuery.isError ? (
            <ErrorNotice error={mcpQuery.error} />
          ) : (
            <div className="integrations-ops-list">
              {mcpQuery.data.items.map((server) => (
                <div key={server.id} className="integrations-ops-row">
                  <div className="integrations-ops-info">
                    <div className="integrations-card-title-row">
                      <strong>{server.name}</strong>
                      <span className="integrations-pill integrations-pill-vendor">{server.transport}</span>
                      <span className="integrations-pill integrations-pill-access">{server.tools_count} tools</span>
                    </div>
                    <p className="integrations-url integrations-mono">{server.url}</p>
                    <span className="integrations-hint">
                      Auth: {server.auth_mode} · Checked {formatRelativeTime(server.last_checked_at)}
                    </span>
                  </div>
                  <button
                    type="button"
                    className="button"
                    disabled={testMcp.isPending}
                    onClick={() => testMcp.mutate(server.id)}
                  >
                    Test MCP
                  </button>
                </div>
              ))}
            </div>
          )}

          <form className="integrations-form integrations-inline-form" onSubmit={handleMcpSubmit}>
            <h3>Add custom MCP server</h3>
            <div className="integrations-field-grid">
              <div className="integrations-field">
                <label htmlFor="mcp-name">Server name</label>
                <input
                  id="mcp-name"
                  className="integrations-input"
                  value={mcpName}
                  onChange={(e) => setMcpName(e.target.value)}
                  placeholder="internal-inventory-mcp"
                  required
                />
              </div>
              <div className="integrations-field">
                <label htmlFor="mcp-url">Server URL</label>
                <input
                  id="mcp-url"
                  type="url"
                  className="integrations-input integrations-mono"
                  value={mcpUrl}
                  onChange={(e) => setMcpUrl(e.target.value)}
                  placeholder="https://mcp.internal.example/tools"
                  required
                />
              </div>
              <div className="integrations-field">
                <label htmlFor="mcp-transport">Transport</label>
                <select
                  id="mcp-transport"
                  className="integrations-input"
                  value={mcpTransport}
                  onChange={(e) => setMcpTransport(e.target.value as "streamable_http" | "sse")}
                >
                  <option value="streamable_http">Streamable HTTP</option>
                  <option value="sse">SSE</option>
                </select>
              </div>
              <div className="integrations-field">
                <label htmlFor="mcp-auth">Auth mode</label>
                <select
                  id="mcp-auth"
                  className="integrations-input"
                  value={mcpAuth}
                  onChange={(e) => setMcpAuth(e.target.value as "bearer" | "none" | "header")}
                >
                  <option value="bearer">Bearer token</option>
                  <option value="header">Custom header</option>
                  <option value="none">None (internal mTLS)</option>
                </select>
              </div>
            </div>
            {addMcp.isError && <ErrorNotice error={addMcp.error} />}
            <div className="integrations-form-actions">
              <button type="submit" className="button primary" disabled={addMcp.isPending}>
                {addMcp.isPending ? "Registering…" : "Register MCP server"}
              </button>
            </div>
          </form>
        </div>
      )}

      {subTab === "webhooks" && (
        <div className="integrations-panel" role="tabpanel" aria-label="Alert webhooks">
          {whNote && (
            <div className="integrations-inline-alert integrations-inline-alert-success" role="status">
              <p>{whNote}</p>
            </div>
          )}
          {revealedToken && (
            <div
              className="integrations-inline-alert integrations-inline-alert-success"
              role="region"
              aria-label="One-time webhook token"
            >
              <p>
                <strong>
                  {revealedToken.reason === "created" ? "Webhook created" : "Token rotated"}: {revealedToken.name}
                </strong>{" "}
                — Copy this token now. It is shown once and cannot be retrieved again.
              </p>
              <p className="integrations-url integrations-mono">Endpoint: {revealedToken.endpointUrl}</p>
              <p className="integrations-url integrations-mono">
                Token: <code data-testid="webhook-once-token">{revealedToken.token}</code>
              </p>
              <div className="integrations-form-actions">
                <button
                  type="button"
                  className="button"
                  onClick={() => {
                    void navigator.clipboard?.writeText(revealedToken.token);
                    setTokenCopied(true);
                  }}
                >
                  {tokenCopied ? "Copied" : "Copy token"}
                </button>
                <button type="button" className="button" onClick={() => setRevealedToken(null)}>
                  Dismiss token
                </button>
              </div>
            </div>
          )}
          {whQuery.isPending ? (
            <Loading label="Loading webhook endpoints" />
          ) : whQuery.isError ? (
            <ErrorNotice error={whQuery.error} />
          ) : (
            <div className="integrations-ops-list">
              {whQuery.data.items.map((wh) => (
                <div key={wh.id} className="integrations-ops-row">
                  <div className="integrations-ops-info">
                    <div className="integrations-card-title-row">
                      <strong>{wh.name}</strong>
                      <span className="integrations-pill integrations-pill-vendor">{wh.source}</span>
                      <span className="integrations-pill integrations-pill-access">Min: {wh.min_severity}</span>
                      <span className="integrations-pill integrations-pill-access">
                        {wh.health_status === "healthy"
                          ? "Healthy"
                          : wh.health_status === "unhealthy"
                            ? "Unhealthy"
                            : "Untested"}
                      </span>
                      <span className="integrations-hint">{wh.deliveries_24h} events / 24h</span>
                    </div>
                    <p className="integrations-url integrations-mono">{wh.endpoint_url}</p>
                    <span className="integrations-hint">
                      Token: <code>{wh.token_prefix ? `${wh.token_prefix}…` : "—"}</code>
                      {wh.token_created_at ? ` · Created ${formatRelativeTime(wh.token_created_at)}` : ""} ·{" "}
                      {wh.auto_investigate ? "Auto-investigate ON" : "Triage only"}
                    </span>
                    {wh.health_status === "unhealthy" && wh.last_health_errors.length > 0 && (
                      <span className="integrations-hint">Last check: {wh.last_health_errors.join("; ")}</span>
                    )}
                    {testingWhId === wh.id && (
                      <div className="integrations-form integrations-inline-form">
                        <label htmlFor={`wh-test-payload-${wh.id}`}>Sample JSON payload</label>
                        <textarea
                          id={`wh-test-payload-${wh.id}`}
                          className="integrations-input integrations-mono"
                          rows={6}
                          value={testPayloadText}
                          onChange={(e) => setTestPayloadText(e.target.value)}
                        />
                        <div className="integrations-form-actions">
                          <button
                            type="button"
                            className="button primary"
                            disabled={testWebhook.isPending}
                            onClick={() => testWebhook.mutate({ id: wh.id, payload: testPayloadText })}
                          >
                            {testWebhook.isPending ? "Checking…" : "Run health check"}
                          </button>
                          <button
                            type="button"
                            className="button"
                            onClick={() => {
                              setTestingWhId(null);
                              setTestResult(null);
                            }}
                          >
                            Close
                          </button>
                        </div>
                        {testWebhook.isError && <ErrorNotice error={testWebhook.error} />}
                        {testResult && (
                          <div
                            className={`integrations-inline-alert ${
                              testResult.ok
                                ? "integrations-inline-alert-success"
                                : "integrations-inline-alert-error"
                            }`}
                            role={testResult.ok ? "status" : "alert"}
                          >
                            {testResult.ok ? (
                              <p>
                                Health check passed — normalized {testResult.alerts.length} alert(s) (id:{" "}
                                <code>{testResult.alerts[0]?.id}</code>, action:{" "}
                                <code>{testResult.alerts[0]?.action}</code>).
                              </p>
                            ) : (
                              <div>
                                <p>Health check failed:</p>
                                <ul>
                                  {testResult.errors.map((err, idx) => (
                                    <li key={idx}>{err}</li>
                                  ))}
                                </ul>
                              </div>
                            )}
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                  <div className="integrations-form-actions">
                    <button
                      type="button"
                      className="button"
                      onClick={() => {
                        setTestingWhId(wh.id);
                        setTestPayloadText(defaultSamplePayload(wh));
                        setTestResult(null);
                      }}
                    >
                      Test
                    </button>
                    <button
                      type="button"
                      className="button"
                      disabled={rotateWebhook.isPending}
                      onClick={() => rotateWebhook.mutate(wh.id)}
                    >
                      Rotate token
                    </button>
                    <button
                      type="button"
                      className="button"
                      onClick={() => toggleWebhook.mutate({ id: wh.id, enabled: !wh.enabled })}
                    >
                      {wh.enabled ? "Disable" : "Enable"}
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}

          <form className="integrations-form integrations-inline-form" onSubmit={handleWebhookSubmit}>
            <h3>Add alert/incident webhook endpoint</h3>
            <div className="integrations-field-grid">
              <div className="integrations-field">
                <label htmlFor="wh-name">Endpoint name</label>
                <input
                  id="wh-name"
                  className="integrations-input"
                  value={whName}
                  onChange={(e) => setWhName(e.target.value)}
                  placeholder="Opsgenie Production Alerts"
                  required
                />
              </div>
              <div className="integrations-field">
                <label htmlFor="wh-source">Alert source</label>
                <select
                  id="wh-source"
                  className="integrations-input"
                  value={whSource}
                  onChange={(e) => setWhSource(e.target.value as WebhookEndpoint["source"])}
                >
                  <option value="grafana">Grafana</option>
                  <option value="pagerduty">PagerDuty</option>
                  <option value="datadog">Datadog</option>
                  <option value="opsgenie">Opsgenie</option>
                  <option value="sentry">Sentry</option>
                  <option value="cloudwatch">CloudWatch</option>
                  <option value="custom">Custom JSON</option>
                  <option value="incident_channel">Incident channel auto-join</option>
                </select>
              </div>
              <div className="integrations-field">
                <label htmlFor="wh-severity">Minimum severity</label>
                <select
                  id="wh-severity"
                  className="integrations-input"
                  value={whSeverity}
                  onChange={(e) => setWhSeverity(e.target.value as WebhookEndpoint["min_severity"])}
                >
                  <option value="critical">Critical</option>
                  <option value="warning">Warning</option>
                  <option value="info">Info</option>
                </select>
              </div>
            </div>
            <label className="integrations-check-label">
              <input type="checkbox" checked={whAuto} onChange={(e) => setWhAuto(e.target.checked)} />
              <span>Automatically start an investigation when matching alerts fire</span>
            </label>
            {addWebhook.isError && <ErrorNotice error={addWebhook.error} />}
            <div className="integrations-form-actions">
              <button type="submit" className="button primary" disabled={addWebhook.isPending}>
                {addWebhook.isPending ? "Creating…" : "Create webhook"}
              </button>
            </div>
          </form>
        </div>
      )}

      {subTab === "slack" && (
        <div className="integrations-panel" role="tabpanel" aria-label="Slack channel behavior">
          {slackQuery.isPending || !slackDraft ? (
            <Loading label="Loading Slack behavior settings" />
          ) : slackQuery.isError ? (
            <ErrorNotice error={slackQuery.error} />
          ) : (
            <form
              className="integrations-form"
              onSubmit={(event) => {
                event.preventDefault();
                saveSlack.mutate(slackDraft);
              }}
            >
              <div className="integrations-field-grid">
                <div className="integrations-field">
                  <label htmlFor="slack-prefix">Incident channel prefix</label>
                  <input
                    id="slack-prefix"
                    className="integrations-input integrations-mono"
                    value={slackDraft.channel_prefix}
                    onChange={(e) => setSlackDraft({ ...slackDraft, channel_prefix: e.target.value })}
                  />
                </div>
                <div className="integrations-field">
                  <label htmlFor="slack-reply-mode">Reply behavior</label>
                  <select
                    id="slack-reply-mode"
                    className="integrations-input"
                    value={slackDraft.reply_mode}
                    onChange={(e) =>
                      setSlackDraft({
                        ...slackDraft,
                        reply_mode: e.target.value as SlackBehaviorConfig["reply_mode"],
                      })
                    }
                  >
                    <option value="thread_only">Keep investigation updates inside thread</option>
                    <option value="channel_summary">Post RCA summary to main channel</option>
                  </select>
                </div>
                <div className="integrations-field">
                  <label htmlFor="slack-archive">Auto-archive resolved channels (hours)</label>
                  <input
                    id="slack-archive"
                    type="number"
                    min={1}
                    max={720}
                    className="integrations-input"
                    value={slackDraft.auto_archive_hours}
                    onChange={(e) =>
                      setSlackDraft({ ...slackDraft, auto_archive_hours: Number(e.target.value) || 48 })
                    }
                  />
                </div>
              </div>

              <div className="integrations-toggles">
                <label className="integrations-check-label">
                  <input
                    type="checkbox"
                    checked={slackDraft.auto_create_incident_channel}
                    onChange={(e) =>
                      setSlackDraft({ ...slackDraft, auto_create_incident_channel: e.target.checked })
                    }
                  />
                  <span>Auto-create dedicated incident channel on critical alerts</span>
                </label>
                <label className="integrations-check-label">
                  <input
                    type="checkbox"
                    checked={slackDraft.auto_invite_oncall}
                    onChange={(e) => setSlackDraft({ ...slackDraft, auto_invite_oncall: e.target.checked })}
                  />
                  <span>Auto-invite primary on-call responder from PagerDuty / Opsgenie</span>
                </label>
              </div>

              <div className="integrations-ops-list">
                <div className="integrations-card-title-row">
                  <h3>Channel types &amp; routing rules</h3>
                  <button
                    type="button"
                    className="button"
                    onClick={() => {
                      setWhSource("incident_channel");
                      setSubTab("webhooks");
                    }}
                  >
                    Create webhook
                  </button>
                </div>
                {slackDraft.channels.map((rule) => (
                  <div key={rule.id} className="integrations-ops-row">
                    <div className="integrations-ops-info">
                      <div className="integrations-card-title-row">
                        <strong>{rule.channel}</strong>
                        <span className="integrations-pill integrations-pill-vendor">
                          {CHANNEL_TYPE_LABELS[rule.type]}
                        </span>
                      </div>
                      <span className="integrations-hint">
                        {rule.auto_investigate ? "Auto-investigate alerts" : "@Cinipal mention only"} ·{" "}
                        {rule.post_runbook_draft ? "Posts runbook draft after verify" : "No runbook drafts"}
                      </span>
                    </div>
                  </div>
                ))}
              </div>

              <div className="integrations-form-actions">
                <button type="submit" className="button primary" disabled={saveSlack.isPending}>
                  {saveSlack.isPending ? "Saving…" : "Save Slack behavior"}
                </button>
                {slackSaved && (
                  <span className="integrations-hint" role="status">
                    Slack channel behavior saved
                  </span>
                )}
              </div>
            </form>
          )}
        </div>
      )}
    </section>
  );
}
