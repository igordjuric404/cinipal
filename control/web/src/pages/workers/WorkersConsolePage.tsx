import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useMemo, useState } from "react";
import { Link } from "react-router";
import { PageHeader } from "../../ui/PageHeader";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import {
  type AutoDeployRule,
  listWorkers,
  saveAutoDeployRule,
  togglePinWorker,
  type WorkerDetail,
  type WorkerPlatform,
  type WorkerStatus,
} from "./api";
import { DeployWorkerModal, PLATFORM_LABEL, ScanWizardModal, WORKERS_QUERY_KEY } from "./WorkersModals";

export const STATUS_META: Record<WorkerStatus, { label: string; hint: string }> = {
  urgent: { label: "Urgent", hint: "Active critical incident or proposal awaiting action" },
  attention: { label: "Attention", hint: "Elevated errors or mitigation being monitored" },
  stable: { label: "Stable", hint: "All monitored SLOs within budget" },
  catch_up: { label: "Catch-up", hint: "Overnight findings summarized for async review" },
};

const STATUS_ORDER: WorkerStatus[] = ["urgent", "attention", "stable", "catch_up"];

function usagePct(worker: WorkerDetail): number {
  return Math.min(100, Math.round((worker.usage.runsUsed / Math.max(1, worker.usage.runsLimit)) * 100));
}

function WorkerCard({
  worker,
  onTogglePin,
  pinning,
}: {
  worker: WorkerDetail;
  onTogglePin: (id: string) => void;
  pinning: boolean;
}) {
  const pct = usagePct(worker);
  const nearLimit = pct >= 80;

  return (
    <article className={`wrk-card wrk-card-${worker.status}`}>
      <div className="wrk-card-top">
        <div className="wrk-card-title-row">
          <button
            type="button"
            className={`wrk-pin-btn ${worker.pinned ? "is-pinned" : ""}`}
            aria-label={worker.pinned ? `Unpin ${worker.name}` : `Pin ${worker.name}`}
            aria-pressed={worker.pinned}
            disabled={pinning}
            onClick={() => onTogglePin(worker.id)}
          >
            {worker.pinned ? "★" : "☆"}
          </button>
          <Link to={`/workers/${worker.id}`} className="wrk-card-name">
            {worker.name}
          </Link>
          <span className={`wrk-status-badge wrk-status-${worker.status}`}>{STATUS_META[worker.status].label}</span>
        </div>
        <div className="wrk-card-channel-row">
          <span className={`wrk-platform-badge wrk-platform-${worker.platform}`}>
            {PLATFORM_LABEL[worker.platform]}
          </span>
          <span className="wrk-channel-name">{worker.channelName}</span>
        </div>
      </div>

      <p className="muted wrk-card-desc">{worker.description}</p>

      <div className="wrk-service-chips" aria-label="Services">
        {worker.services.map((service) => (
          <span key={service} className="wrk-service-chip">
            {service}
          </span>
        ))}
      </div>

      <div className="wrk-card-section">
        <p className="wrk-mini-label">Recent investigations</p>
        {worker.recentInvestigations.length === 0 ? (
          <p className="muted wrk-mini-empty">No investigations triggered yet.</p>
        ) : (
          <ul className="wrk-inv-list">
            {worker.recentInvestigations.slice(0, 2).map((inv) => (
              <li key={inv.id} className="wrk-inv-row">
                <span className={`wrk-inv-dot wrk-inv-${inv.status}`} aria-hidden="true" />
                <Link to={`/workers/${worker.id}`} className="wrk-inv-title">
                  {inv.title}
                </Link>
                <span className="muted wrk-inv-status">{inv.status}</span>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="wrk-card-footer">
        <div className="wrk-participants" aria-label="Participants">
          {worker.participants.map((person) => (
            <span key={person.id} className="wrk-avatar" title={`${person.name} · ${person.role}`}>
              {person.initials}
            </span>
          ))}
          <span className="muted wrk-participants-count">{worker.participants.length} participants</span>
        </div>

        <div className="wrk-usage-box">
          <div className="wrk-usage-head">
            <span className="muted">Usage limit</span>
            <span className={nearLimit ? "wrk-usage-warn" : ""}>
              {worker.usage.runsUsed}/{worker.usage.runsLimit} runs ({pct}%)
            </span>
          </div>
          <div className="wrk-usage-bar" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
            <div
              className={`wrk-usage-fill ${nearLimit ? "is-warn" : ""}`}
              style={{ width: `${pct}%` }}
            />
          </div>
        </div>
      </div>
    </article>
  );
}

function AutoDeployRulesPanel({ rules }: { rules: AutoDeployRule[] }) {
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [platform, setPlatform] = useState<WorkerPlatform | "all">("slack");
  const [channelPattern, setChannelPattern] = useState("#alerts-*");
  const [minAlerts, setMinAlerts] = useState(5);
  const [defaultRunsLimit, setDefaultRunsLimit] = useState(150);

  const mutation = useMutation({
    mutationFn: saveAutoDeployRule,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: WORKERS_QUERY_KEY });
    },
  });

  const handleCreate = (event: FormEvent) => {
    event.preventDefault();
    mutation.mutate(
      {
        name,
        platform,
        channelPattern,
        minAlertsPerWeek: minAlerts,
        defaultRunsLimit,
        enabled: true,
      },
      {
        onSuccess: () => {
          setName("");
          setChannelPattern("#alerts-*");
        },
      },
    );
  };

  return (
    <section className="wrk-rules-panel" aria-label="Auto-deploy rules">
      <div className="wrk-rules-head">
        <div>
          <h2>Auto-deploy rules</h2>
          <p className="muted">
            Automatically deploy SRE workers when new Slack or Microsoft Teams channels match a naming pattern and alert
            threshold.
          </p>
        </div>
      </div>

      <ul className="wrk-rules-list">
        {rules.map((rule) => (
          <li key={rule.id} className="wrk-rule-row">
            <div className="wrk-rule-info">
              <div className="wrk-rule-title-row">
                <strong>{rule.name}</strong>
                <span className="wrk-service-chip">{rule.platform === "all" ? "All platforms" : PLATFORM_LABEL[rule.platform]}</span>
                <code className="wrk-code-pill">{rule.channelPattern}</code>
              </div>
              <p className="muted wrk-rule-meta">
                Trigger when ≥ {rule.minAlertsPerWeek} alerts/week · Default limit {rule.defaultRunsLimit} runs/mo ·{" "}
                {rule.matchedChannels} matched channels
              </p>
            </div>
            <label className="wrk-switch">
              <input
                type="checkbox"
                checked={rule.enabled}
                onChange={() => mutation.mutate({ id: rule.id, enabled: !rule.enabled })}
              />
              <span>{rule.enabled ? "Enabled" : "Paused"}</span>
            </label>
          </li>
        ))}
      </ul>

      <form className="wrk-rule-form" onSubmit={handleCreate}>
        <h3>Add auto-deploy rule</h3>
        <div className="wrk-rule-form-grid">
          <label className="wrk-field">
            <span>Rule name</span>
            <input
              type="text"
              required
              placeholder="e.g. EU Payment Alerts"
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          </label>
          <label className="wrk-field">
            <span>Platform</span>
            <select
              value={platform}
              onChange={(event) => setPlatform(event.target.value as WorkerPlatform | "all")}
            >
              <option value="all">All platforms</option>
              <option value="slack">Slack</option>
              <option value="teams">Microsoft Teams</option>
              <option value="web">Shared Web</option>
            </select>
          </label>
          <label className="wrk-field">
            <span>Channel pattern</span>
            <input
              type="text"
              required
              value={channelPattern}
              onChange={(event) => setChannelPattern(event.target.value)}
            />
          </label>
          <label className="wrk-field">
            <span>Min alerts / wk</span>
            <input
              type="number"
              min={1}
              max={100}
              value={minAlerts}
              onChange={(event) => setMinAlerts(Number(event.target.value))}
            />
          </label>
          <label className="wrk-field">
            <span>Default run limit</span>
            <input
              type="number"
              min={10}
              max={2000}
              value={defaultRunsLimit}
              onChange={(event) => setDefaultRunsLimit(Number(event.target.value))}
            />
          </label>
        </div>
        {mutation.isError && (
          <p className="error-text" role="alert">
            {mutation.error.message}
          </p>
        )}
        <div>
          <button type="submit" className="button primary" disabled={mutation.isPending}>
            {mutation.isPending ? "Saving rule…" : "Create rule"}
          </button>
        </div>
      </form>
    </section>
  );
}

export function WorkersConsolePage() {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<WorkerStatus | "all">("all");
  const [platformFilter, setPlatformFilter] = useState<WorkerPlatform | "all">("all");
  const [pinnedOnly, setPinnedOnly] = useState(false);
  const [activeView, setActiveView] = useState<"console" | "rules">("console");
  const [scanOpen, setScanOpen] = useState(false);
  const [deployOpen, setDeployOpen] = useState(false);

  const query = useQuery({
    queryKey: WORKERS_QUERY_KEY,
    queryFn: listWorkers,
  });

  const pinMutation = useMutation({
    mutationFn: togglePinWorker,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: WORKERS_QUERY_KEY });
    },
  });

  const workers = query.data?.items ?? [];

  const countsByStatus = useMemo(() => {
    const counts: Record<WorkerStatus, number> = { urgent: 0, attention: 0, stable: 0, catch_up: 0 };
    for (const worker of workers) {
      counts[worker.status] += 1;
    }
    return counts;
  }, [workers]);

  const filteredWorkers = useMemo(() => {
    const term = search.trim().toLowerCase();
    return workers.filter((worker) => {
      if (statusFilter !== "all" && worker.status !== statusFilter) return false;
      if (platformFilter !== "all" && worker.platform !== platformFilter) return false;
      if (pinnedOnly && !worker.pinned) return false;
      if (!term) return true;
      return (
        worker.name.toLowerCase().includes(term) ||
        worker.channelName.toLowerCase().includes(term) ||
        worker.description.toLowerCase().includes(term) ||
        worker.services.some((s) => s.toLowerCase().includes(term))
      );
    });
  }, [workers, search, statusFilter, platformFilter, pinnedOnly]);

  const pinnedWorkers = useMemo(() => filteredWorkers.filter((w) => w.pinned), [filteredWorkers]);
  const otherWorkers = useMemo(() => filteredWorkers.filter((w) => !w.pinned), [filteredWorkers]);

  return (
    <div className="wrk-page">
      <PageHeader
        title="Workers"
        actions={
          <div className="wrk-header-actions">
            <button type="button" className="button" onClick={() => setScanOpen(true)}>
              Scan workspace
            </button>
            <button type="button" className="button primary" onClick={() => setDeployOpen(true)}>
              + Deploy worker
            </button>
          </div>
        }
      />

      <div className="wrk-view-tabs" role="tablist" aria-label="Workers sections">
        <button
          type="button"
          role="tab"
          className="wrk-view-tab"
          aria-selected={activeView === "console"}
          onClick={() => setActiveView("console")}
        >
          All Workers ({workers.length})
        </button>
        <button
          type="button"
          role="tab"
          className="wrk-view-tab"
          aria-selected={activeView === "rules"}
          onClick={() => setActiveView("rules")}
        >
          Auto-deploy rules ({query.data?.autoDeployRules.length ?? 0})
        </button>
      </div>

      {query.isPending && <Loading label="Loading workers" />}
      {query.isError && <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />}

      {query.isSuccess && activeView === "rules" && (
        <AutoDeployRulesPanel rules={query.data.autoDeployRules} />
      )}

      {query.isSuccess && activeView === "console" && (
        <>
          <div className="wrk-status-strip" role="group" aria-label="Filter by live status category">
            <button
              type="button"
              className={`wrk-status-tile ${statusFilter === "all" ? "is-selected" : ""}`}
              aria-pressed={statusFilter === "all"}
              onClick={() => setStatusFilter("all")}
            >
              <span className="wrk-tile-label">All workers</span>
              <strong className="wrk-tile-count">{workers.length}</strong>
            </button>
            {STATUS_ORDER.map((status) => (
              <button
                key={status}
                type="button"
                className={`wrk-status-tile wrk-tile-${status} ${statusFilter === status ? "is-selected" : ""}`}
                aria-pressed={statusFilter === status}
                onClick={() => setStatusFilter(statusFilter === status ? "all" : status)}
              >
                <span className="wrk-tile-label">{STATUS_META[status].label}</span>
                <strong className="wrk-tile-count">{countsByStatus[status]}</strong>
              </button>
            ))}
          </div>

          <div className="wrk-toolbar">
            <input
              type="search"
              className="wrk-search-input"
              aria-label="Search workers"
              placeholder="Search workers, channels, or services…"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
            <div className="wrk-platform-filters" role="group" aria-label="Filter by channel platform">
              {(["all", "slack", "teams", "web"] as const).map((plat) => (
                <button
                  key={plat}
                  type="button"
                  className={`wrk-filter-pill ${platformFilter === plat ? "is-active" : ""}`}
                  aria-pressed={platformFilter === plat}
                  onClick={() => setPlatformFilter(plat)}
                >
                  {plat === "all" ? "All channels" : PLATFORM_LABEL[plat]}
                </button>
              ))}
            </div>
            <button
              type="button"
              className={`wrk-filter-pill ${pinnedOnly ? "is-active" : ""}`}
              aria-pressed={pinnedOnly}
              onClick={() => setPinnedOnly((v) => !v)}
            >
              ★ Pinned only
            </button>
          </div>

          {filteredWorkers.length === 0 ? (
            <EmptyState title="No matching workers">
              Try adjusting your search or status filter, or run a Workspace Scan to deploy new workers.
            </EmptyState>
          ) : (
            <div className="wrk-sections">
              {pinnedWorkers.length > 0 && (
                <section className="wrk-group" aria-label="Pinned favorites">
                  <h2 className="wrk-group-title">Pinned favorites</h2>
                  <div className="wrk-grid">
                    {pinnedWorkers.map((worker) => (
                      <WorkerCard
                        key={worker.id}
                        worker={worker}
                        pinning={pinMutation.isPending}
                        onTogglePin={(id) => pinMutation.mutate(id)}
                      />
                    ))}
                  </div>
                </section>
              )}

              {otherWorkers.length > 0 && (
                <section className="wrk-group" aria-label="Workspace workers">
                  {pinnedWorkers.length > 0 && <h2 className="wrk-group-title">All other workers</h2>}
                  <div className="wrk-grid">
                    {otherWorkers.map((worker) => (
                      <WorkerCard
                        key={worker.id}
                        worker={worker}
                        pinning={pinMutation.isPending}
                        onTogglePin={(id) => pinMutation.mutate(id)}
                      />
                    ))}
                  </div>
                </section>
              )}
            </div>
          )}
        </>
      )}

      {scanOpen && query.isSuccess && (
        <ScanWizardModal initialCandidates={query.data.scanCandidates} onClose={() => setScanOpen(false)} />
      )}
      {deployOpen && <DeployWorkerModal onClose={() => setDeployOpen(false)} />}
    </div>
  );
}
