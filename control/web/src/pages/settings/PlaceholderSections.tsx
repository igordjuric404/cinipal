import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useEffect, useState } from "react";
import { Link } from "react-router";
import { listConnections, testConnection } from "../../api/connections";
import { ErrorNotice, Loading } from "../../ui/states";
import {
  type ChannelManagementSettings,
  getChannelSettings,
  getConnectorGateway,
  saveChannelSettings,
  type SettingsChannelBinding,
} from "./opsApi";

const ROUTING_MODE_LABELS: Record<SettingsChannelBinding["routing_mode"], string> = {
  auto_investigate: "Auto-investigate",
  triage_only: "Triage only",
  ask_only: "Ask-only (@Cinipal)",
};

export function ChannelManagementSection() {
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<ChannelManagementSettings | null>(null);
  const [newChannel, setNewChannel] = useState("");
  const [newScope, setNewScope] = useState("");
  const [newMode, setNewMode] = useState<SettingsChannelBinding["routing_mode"]>("auto_investigate");
  const [savedNote, setSavedNote] = useState<string | null>(null);

  const query = useQuery({
    queryKey: ["settings", "channels"],
    queryFn: getChannelSettings,
  });

  useEffect(() => {
    if (query.data && !draft) setDraft(query.data);
  }, [query.data, draft]);

  const saveMutation = useMutation({
    mutationFn: (next: ChannelManagementSettings) => saveChannelSettings(next),
    onMutate: () => setSavedNote(null),
    onSuccess: (saved) => {
      setDraft(saved);
      setSavedNote("Channel settings saved");
      void queryClient.invalidateQueries({ queryKey: ["settings", "channels"] });
    },
  });

  const handleSave = (event: FormEvent) => {
    event.preventDefault();
    if (!draft) return;
    saveMutation.mutate(draft);
  };

  const handleAddBinding = (event: FormEvent) => {
    event.preventDefault();
    if (!draft || !newChannel.trim()) return;
    const channel = newChannel.trim().startsWith("#") ? newChannel.trim() : `#${newChannel.trim()}`;
    const next: ChannelManagementSettings = {
      ...draft,
      bindings: [
        ...draft.bindings,
        {
          id: `bind-${Date.now()}`,
          channel,
          service_scope: newScope.trim() || "All services",
          routing_mode: newMode,
          post_runbook_draft: newMode === "auto_investigate",
          enabled: true,
        },
      ],
    };
    setNewChannel("");
    setNewScope("");
    saveMutation.mutate(next);
  };

  const toggleBinding = (id: string) => {
    if (!draft) return;
    const next: ChannelManagementSettings = {
      ...draft,
      bindings: draft.bindings.map((b) => (b.id === id ? { ...b, enabled: !b.enabled } : b)),
    };
    saveMutation.mutate(next);
  };

  return (
    <section className="settings-section" aria-labelledby="settings-channels-heading">
      <div className="settings-section-head">
        <div>
          <h2 id="settings-channels-heading">Channel management</h2>
          <p className="settings-lead">
            Configure incident channel naming, auto-routing, and Slack workspace bindings.
          </p>
        </div>
        {draft && (
          <span className="settings-badge settings-badge-active">
            {draft.workspace_name} · {draft.socket_mode_status}
          </span>
        )}
      </div>

      {query.isPending || !draft ? (
        <Loading label="Loading channel settings" />
      ) : query.isError ? (
        <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />
      ) : (
        <>
          <form className="settings-card" onSubmit={handleSave}>
            <h3>Incident channel defaults</h3>
            <div className="settings-form-grid">
              <div className="settings-field">
                <label htmlFor="ch-prefix">Channel naming prefix</label>
                <input
                  id="ch-prefix"
                  className="settings-select settings-code"
                  value={draft.incident_prefix}
                  onChange={(e) => setDraft({ ...draft, incident_prefix: e.target.value })}
                />
                <span className="muted">
                  Example: <code>{draft.incident_prefix}0042-staleprices</code>
                </span>
              </div>
              <div className="settings-field">
                <label htmlFor="ch-hub">Default incident hub</label>
                <input
                  id="ch-hub"
                  className="settings-select settings-code"
                  value={draft.default_hub_channel}
                  onChange={(e) => setDraft({ ...draft, default_hub_channel: e.target.value })}
                />
              </div>
              <div className="settings-field">
                <label htmlFor="ch-archive">Auto-archive resolved channels (hours)</label>
                <input
                  id="ch-archive"
                  type="number"
                  min={1}
                  max={720}
                  className="settings-select"
                  value={draft.auto_archive_after_hours}
                  onChange={(e) => setDraft({ ...draft, auto_archive_after_hours: Number(e.target.value) || 48 })}
                />
              </div>
            </div>

            <label className="settings-checkbox">
              <input
                type="checkbox"
                checked={draft.invite_oncall_automatically}
                onChange={(e) => setDraft({ ...draft, invite_oncall_automatically: e.target.checked })}
              />
              <span>Automatically invite active on-call responder to newly opened incident channels</span>
            </label>

            <div className="settings-actions">
              <button type="submit" className="button primary" disabled={saveMutation.isPending}>
                {saveMutation.isPending ? "Saving…" : "Save channel defaults"}
              </button>
              {savedNote && (
                <span className="settings-saved" role="status">
                  {savedNote}
                </span>
              )}
            </div>
          </form>

          <div className="settings-card">
            <h3>Slack channel bindings</h3>
            <div className="settings-bindings-list">
              {draft.bindings.map((binding) => (
                <div key={binding.id} className="settings-binding-row">
                  <div>
                    <div className="settings-binding-head">
                      <strong className="settings-code">{binding.channel}</strong>
                      <span className="settings-badge settings-badge-active">
                        {ROUTING_MODE_LABELS[binding.routing_mode]}
                      </span>
                      {!binding.enabled && <span className="settings-badge settings-badge-revoked">Paused</span>}
                    </div>
                    <p className="muted">
                      Scope: {binding.service_scope} ·{" "}
                      {binding.post_runbook_draft ? "Posts runbook drafts" : "No runbook drafts"}
                    </p>
                  </div>
                  <button
                    type="button"
                    className="button"
                    disabled={saveMutation.isPending}
                    onClick={() => toggleBinding(binding.id)}
                  >
                    {binding.enabled ? "Pause" : "Resume"}
                  </button>
                </div>
              ))}
            </div>

            <form className="settings-inline-add" onSubmit={handleAddBinding}>
              <input
                aria-label="New Slack channel"
                className="settings-select settings-code"
                value={newChannel}
                onChange={(e) => setNewChannel(e.target.value)}
                placeholder="#checkout-alerts"
                required
              />
              <input
                aria-label="Service scope"
                className="settings-select"
                value={newScope}
                onChange={(e) => setNewScope(e.target.value)}
                placeholder="checkout-api"
              />
              <select
                aria-label="Routing mode"
                className="settings-select"
                value={newMode}
                onChange={(e) => setNewMode(e.target.value as SettingsChannelBinding["routing_mode"])}
              >
                <option value="auto_investigate">Auto-investigate</option>
                <option value="triage_only">Triage only</option>
                <option value="ask_only">Ask-only</option>
              </select>
              <button type="submit" className="button" disabled={saveMutation.isPending}>
                Add binding
              </button>
            </form>
          </div>
        </>
      )}
    </section>
  );
}

export function ActionsSettingsSection() {
  return (
    <section className="settings-section" aria-labelledby="settings-actions-heading">
      <div className="settings-section-head">
        <div>
          <h2 id="settings-actions-heading">Actions</h2>
          <p className="settings-lead">
            Manage action approval policies (always allow, needs approval, blocked) and review action activity.
          </p>
        </div>
      </div>
      <div className="settings-card">
        <p>Action policies and approval activity live on the Actions screen.</p>
        <div className="settings-actions">
          <Link to="/actions" className="button primary">
            Open Actions
          </Link>
        </div>
      </div>
    </section>
  );
}

export function ConnectorsSection() {
  const queryClient = useQueryClient();
  const [testedId, setTestedId] = useState<string | null>(null);

  const gatewayQuery = useQuery({
    queryKey: ["settings", "connectors", "gateway"],
    queryFn: getConnectorGateway,
  });

  const connQuery = useQuery({
    queryKey: ["connections"],
    queryFn: listConnections,
  });

  const testMutation = useMutation({
    mutationFn: (id: string) => testConnection(id),
    onSuccess: (updated) => {
      setTestedId(updated.id);
      void queryClient.invalidateQueries({ queryKey: ["connections"] });
    },
  });

  return (
    <section className="settings-section" aria-labelledby="settings-connectors-heading">
      <div className="settings-section-head">
        <div>
          <h2 id="settings-connectors-heading">Infrastructure (Connectors)</h2>
          <p className="settings-lead">
            Manage connector credentials, gateway tunnels, health checks, and read/write guardrails for connected
            infrastructure.
          </p>
        </div>
        <Link to="/integrations" className="button">
          Open Integrations
        </Link>
      </div>

      {gatewayQuery.isPending ? (
        <Loading label="Loading connector gateway" />
      ) : gatewayQuery.isError ? (
        <ErrorNotice error={gatewayQuery.error} />
      ) : (
        <div className="settings-card">
          <h3>Connector runtime &amp; security posture</h3>
          <dl className="settings-dl">
            <dt>Gateway version</dt>
            <dd className="settings-code">{gatewayQuery.data.gateway_version}</dd>
            <dt>Egress policy</dt>
            <dd>{gatewayQuery.data.egress_mode}</dd>
            <dt>Credential vault</dt>
            <dd>{gatewayQuery.data.credential_vault}</dd>
            <dt>Rotation cadence</dt>
            <dd>Every {gatewayQuery.data.rotation_cadence_days} days</dd>
          </dl>

          <div className="settings-bindings-list">
            <h4>Active connector tunnels</h4>
            {gatewayQuery.data.active_tunnels.map((tunnel) => (
              <div key={tunnel.id} className="settings-binding-row">
                <div>
                  <strong className="settings-code">{tunnel.name}</strong>
                  <p className="muted">
                    Region: {tunnel.region} · RTT {tunnel.latency_ms}ms
                  </p>
                </div>
                <span
                  className={`settings-badge ${
                    tunnel.status === "online" ? "settings-badge-active" : "settings-badge-stub"
                  }`}
                >
                  {tunnel.status}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="settings-card">
        <h3>Connected infrastructure tools</h3>
        {connQuery.isPending ? (
          <Loading label="Loading connectors" />
        ) : connQuery.isError ? (
          <ErrorNotice error={connQuery.error} />
        ) : (
          <div className="settings-bindings-list">
            {connQuery.data.items.map((conn) => (
              <div key={conn.id} className="settings-binding-row">
                <div>
                  <div className="settings-binding-head">
                    <strong>{conn.name}</strong>
                    <span className="settings-code muted">{conn.url}</span>
                    <span
                      className={`settings-badge ${
                        conn.health === "healthy"
                          ? "settings-badge-active"
                          : conn.health === "revoked"
                            ? "settings-badge-revoked"
                            : "settings-badge-stub"
                      }`}
                    >
                      {conn.health}
                    </span>
                  </div>
                  <p className="muted">
                    Access: Read-only {testedId === conn.id ? "· Health check refreshed" : ""}
                  </p>
                </div>
                <button
                  type="button"
                  className="button"
                  disabled={conn.health === "revoked" || testMutation.isPending}
                  onClick={() => testMutation.mutate(conn.id)}
                >
                  Run health check
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}
