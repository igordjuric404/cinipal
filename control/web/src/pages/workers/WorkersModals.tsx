import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import {
  bulkDeployWorkers,
  createWorker,
  runWorkspaceScan,
  type ScanCandidate,
  updateWorker,
  type WorkerDetail,
  type WorkerPlatform,
  type WorkerStatus,
} from "./api";

export const WORKERS_QUERY_KEY = ["workers", "list"] as const;

export const PLATFORM_LABEL: Record<WorkerPlatform, string> = {
  slack: "Slack",
  teams: "Microsoft Teams",
  web: "Shared Web",
};

interface ScanWizardModalProps {
  initialCandidates: ScanCandidate[];
  onClose: () => void;
}

export function ScanWizardModal({ initialCandidates, onClose }: ScanWizardModalProps) {
  const queryClient = useQueryClient();
  const [step, setStep] = useState<1 | 2 | 3>(1);
  const [platforms, setPlatforms] = useState<WorkerPlatform[]>(["slack", "teams"]);
  const [candidates, setCandidates] = useState<ScanCandidate[]>(initialCandidates);
  const [selected, setSelected] = useState<Record<string, boolean>>({});
  const [customNames, setCustomNames] = useState<Record<string, string>>({});
  const [customLimits, setCustomLimits] = useState<Record<string, number>>({});
  const [deployedCount, setDeployedCount] = useState(0);

  const scanMutation = useMutation({
    mutationFn: () => runWorkspaceScan(platforms),
    onSuccess: (res) => {
      setCandidates(res.candidates);
      const nextSelected: Record<string, boolean> = {};
      const nextNames: Record<string, string> = {};
      const nextLimits: Record<string, number> = {};
      for (const c of res.candidates) {
        if (!c.alreadyDeployed) {
          nextSelected[c.id] = c.confidence >= 85;
          nextNames[c.id] = c.recommendedName;
          nextLimits[c.id] = 150;
        }
      }
      setSelected(nextSelected);
      setCustomNames(nextNames);
      setCustomLimits(nextLimits);
      setStep(2);
    },
  });

  const deployMutation = useMutation({
    mutationFn: () => {
      const items = candidates
        .filter((c) => !c.alreadyDeployed && selected[c.id])
        .map((c) => ({
          candidateId: c.id,
          name: customNames[c.id] || c.recommendedName,
          runsLimit: customLimits[c.id] || 150,
        }));
      return bulkDeployWorkers(items);
    },
    onSuccess: (res) => {
      setDeployedCount(res.deployed.length);
      void queryClient.invalidateQueries({ queryKey: WORKERS_QUERY_KEY });
      setStep(3);
    },
  });

  const togglePlatform = (platform: WorkerPlatform) => {
    setPlatforms((prev) =>
      prev.includes(platform) ? prev.filter((item) => item !== platform) : [...prev, platform],
    );
  };

  const selectedCount = candidates.filter((c) => !c.alreadyDeployed && selected[c.id]).length;

  return (
    <div className="wrk-modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="scan-wizard-title">
      <div className="wrk-modal wrk-modal-wide">
        <div className="wrk-modal-head">
          <div>
            <h2 id="scan-wizard-title">Workspace Scan Wizard</h2>
            <p className="muted wrk-modal-sub">
              Step {step} of 3 ·{" "}
              {step === 1
                ? "Select workspaces to scan"
                : step === 2
                  ? "Review recommended workers"
                  : "Bulk deployment complete"}
            </p>
          </div>
          <button type="button" className="button" onClick={onClose}>
            Close
          </button>
        </div>

        <div className="wrk-wizard-steps" aria-label="Wizard progress">
          <span className={`wrk-step-pill ${step >= 1 ? "is-active" : ""}`}>1. Scan channels</span>
          <span className={`wrk-step-pill ${step >= 2 ? "is-active" : ""}`}>2. Recommend workers</span>
          <span className={`wrk-step-pill ${step >= 3 ? "is-active" : ""}`}>3. Bulk deploy</span>
        </div>

        {step === 1 && (
          <div className="wrk-modal-body">
            <p>
              Scan connected Slack and Microsoft Teams channels for alert frequency, incident threads, and recurring
              telemetry lookups to recommend autonomous SRE workers.
            </p>
            <div className="wrk-checkbox-grid">
              {(["slack", "teams"] as const).map((platform) => (
                <label key={platform} className="wrk-check-card">
                  <input
                    type="checkbox"
                    checked={platforms.includes(platform)}
                    onChange={() => togglePlatform(platform)}
                  />
                  <span>
                    <strong>{PLATFORM_LABEL[platform]}</strong>
                    <span className="muted">
                      {platform === "slack"
                        ? "Scan public & invited #inc-* and #alerts-* channels"
                        : "Scan Microsoft Teams SRE and Ops squad channels"}
                    </span>
                  </span>
                </label>
              ))}
            </div>
            {scanMutation.isError && (
              <p className="error-text" role="alert">
                {scanMutation.error.message}
              </p>
            )}
            <div className="wrk-modal-foot">
              <button type="button" className="button" onClick={onClose}>
                Cancel
              </button>
              <button
                type="button"
                className="button primary"
                disabled={platforms.length === 0 || scanMutation.isPending}
                onClick={() => scanMutation.mutate()}
              >
                {scanMutation.isPending ? "Scanning channels…" : "Scan channels"}
              </button>
            </div>
          </div>
        )}

        {step === 2 && (
          <div className="wrk-modal-body">
            <p className="muted">
              Found {candidates.filter((c) => !c.alreadyDeployed).length} new channels with high autonomous triage
              potential.
            </p>
            <ul className="wrk-scan-list">
              {candidates.map((candidate) => (
                <li
                  key={candidate.id}
                  className={`wrk-scan-row ${candidate.alreadyDeployed ? "is-deployed" : ""}`}
                >
                  <div className="wrk-scan-row-main">
                    <label className="wrk-scan-check">
                      <input
                        type="checkbox"
                        disabled={candidate.alreadyDeployed}
                        checked={candidate.alreadyDeployed ? false : Boolean(selected[candidate.id])}
                        onChange={(event) =>
                          setSelected((prev) => ({ ...prev, [candidate.id]: event.target.checked }))
                        }
                      />
                      <span className="wrk-platform-badge wrk-platform-${candidate.platform}">
                        {PLATFORM_LABEL[candidate.platform]}
                      </span>
                      <strong>{candidate.channelName}</strong>
                    </label>
                    <span className="wrk-confidence-pill">
                      {candidate.alreadyDeployed ? "Already deployed" : `${candidate.confidence}% match`}
                    </span>
                  </div>
                  <p className="muted wrk-scan-reason">{candidate.reason}</p>
                  <div className="wrk-scan-meta">
                    <span>{candidate.alertsPerWeek} alerts/wk</span>
                    <span>{candidate.incidentsLast30d} incidents (30d)</span>
                    <span>Services: {candidate.services.join(", ")}</span>
                  </div>
                  {!candidate.alreadyDeployed && selected[candidate.id] && (
                    <div className="wrk-scan-inputs">
                      <label>
                        Worker name
                        <input
                          type="text"
                          value={customNames[candidate.id] ?? candidate.recommendedName}
                          onChange={(event) =>
                            setCustomNames((prev) => ({ ...prev, [candidate.id]: event.target.value }))
                          }
                        />
                      </label>
                      <label>
                        Monthly run limit
                        <input
                          type="number"
                          min={10}
                          max={2000}
                          value={customLimits[candidate.id] ?? 150}
                          onChange={(event) =>
                            setCustomLimits((prev) => ({ ...prev, [candidate.id]: Number(event.target.value) }))
                          }
                        />
                      </label>
                    </div>
                  )}
                </li>
              ))}
            </ul>
            {deployMutation.isError && (
              <p className="error-text" role="alert">
                {deployMutation.error.message}
              </p>
            )}
            <div className="wrk-modal-foot">
              <button type="button" className="button" onClick={() => setStep(1)}>
                Back
              </button>
              <button
                type="button"
                className="button primary"
                disabled={selectedCount === 0 || deployMutation.isPending}
                onClick={() => deployMutation.mutate()}
              >
                {deployMutation.isPending
                  ? "Deploying workers…"
                  : `Bulk deploy ${selectedCount} worker${selectedCount === 1 ? "" : "s"}`}
              </button>
            </div>
          </div>
        )}

        {step === 3 && (
          <div className="wrk-modal-body">
            <div className="wrk-success-banner" role="status">
              <strong>
                Deployed {deployedCount} worker{deployedCount === 1 ? "" : "s"}
              </strong>
              <p className="muted">
                Your new workers are now listening to their channels and collecting baseline telemetry.
              </p>
            </div>
            <div className="wrk-modal-foot">
              <button type="button" className="button primary" onClick={onClose}>
                Done
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

interface DeployWorkerModalProps {
  onClose: () => void;
  onCreated?: (worker: WorkerDetail) => void;
}

export function DeployWorkerModal({ onClose, onCreated }: DeployWorkerModalProps) {
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [platform, setPlatform] = useState<WorkerPlatform>("slack");
  const [channelName, setChannelName] = useState("#inc-");
  const [servicesText, setServicesText] = useState("orders-sync, checkout-api");
  const [description, setDescription] = useState("");
  const [runsLimit, setRunsLimit] = useState(150);
  const [initialSchedule, setInitialSchedule] = useState("Every 30 min");

  const mutation = useMutation({
    mutationFn: () =>
      createWorker({
        name,
        platform,
        channelName,
        description,
        services: servicesText
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
        runsLimit,
        initialSchedule: initialSchedule || undefined,
      }),
    onSuccess: (worker) => {
      void queryClient.invalidateQueries({ queryKey: WORKERS_QUERY_KEY });
      onCreated?.(worker);
      onClose();
    },
  });

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    mutation.mutate();
  };

  return (
    <div className="wrk-modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="deploy-worker-title">
      <div className="wrk-modal">
        <div className="wrk-modal-head">
          <h2 id="deploy-worker-title">Deploy Worker</h2>
          <button type="button" className="button" onClick={onClose}>
            Close
          </button>
        </div>
        <form className="wrk-form" onSubmit={handleSubmit}>
          <label className="wrk-field">
            <span>Worker name</span>
            <input
              type="text"
              required
              placeholder="e.g. Search Latency Sentinel"
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          </label>
          <div className="wrk-field-row">
            <label className="wrk-field">
              <span>Platform</span>
              <select
                value={platform}
                onChange={(event) => {
                  const next = event.target.value as WorkerPlatform;
                  setPlatform(next);
                  if (next === "slack" && !channelName.startsWith("#")) setChannelName("#inc-");
                  if (next === "teams" && channelName.startsWith("#")) setChannelName("Teams · ");
                  if (next === "web" && channelName.startsWith("#")) setChannelName("Web · ");
                }}
              >
                <option value="slack">Slack</option>
                <option value="teams">Microsoft Teams</option>
                <option value="web">Shared Web Worker</option>
              </select>
            </label>
            <label className="wrk-field">
              <span>Channel / Room</span>
              <input
                type="text"
                required
                value={channelName}
                onChange={(event) => setChannelName(event.target.value)}
              />
            </label>
          </div>
          <label className="wrk-field">
            <span>Monitored services (comma-separated)</span>
            <input
              type="text"
              value={servicesText}
              onChange={(event) => setServicesText(event.target.value)}
            />
          </label>
          <label className="wrk-field">
            <span>Description & triage scope</span>
            <textarea
              rows={3}
              placeholder="Describe which alerts, SLOs, and runbooks this worker owns."
              value={description}
              onChange={(event) => setDescription(event.target.value)}
            />
          </label>
          <div className="wrk-field-row">
            <label className="wrk-field">
              <span>Monthly run limit</span>
              <input
                type="number"
                min={10}
                max={2000}
                value={runsLimit}
                onChange={(event) => setRunsLimit(Number(event.target.value))}
              />
            </label>
            <label className="wrk-field">
              <span>Initial schedule</span>
              <select value={initialSchedule} onChange={(event) => setInitialSchedule(event.target.value)}>
                <option value="Every 15 min">Every 15 min</option>
                <option value="Every 30 min">Every 30 min</option>
                <option value="Hourly">Hourly</option>
                <option value="Daily at 09:00 UTC">Daily at 09:00 UTC</option>
                <option value="">On-demand only</option>
              </select>
            </label>
          </div>
          {mutation.isError && (
            <p className="error-text" role="alert">
              {mutation.error.message}
            </p>
          )}
          <div className="wrk-modal-foot">
            <button type="button" className="button" onClick={onClose}>
              Cancel
            </button>
            <button type="submit" className="button primary" disabled={mutation.isPending}>
              {mutation.isPending ? "Deploying…" : "Deploy worker"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

interface EditWorkerModalProps {
  worker: WorkerDetail;
  onClose: () => void;
}

export function EditWorkerModal({ worker, onClose }: EditWorkerModalProps) {
  const queryClient = useQueryClient();
  const [name, setName] = useState(worker.name);
  const [channelName, setChannelName] = useState(worker.channelName);
  const [status, setStatus] = useState<WorkerStatus>(worker.status);
  const [description, setDescription] = useState(worker.description);
  const [servicesText, setServicesText] = useState(worker.services.join(", "));
  const [runsLimit, setRunsLimit] = useState(worker.usage.runsLimit);

  const mutation = useMutation({
    mutationFn: () =>
      updateWorker(worker.id, {
        name,
        channelName,
        status,
        description,
        services: servicesText
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
        runsLimit,
      }),
    onSuccess: (updated) => {
      queryClient.setQueryData(["workers", "detail", worker.id], updated);
      void queryClient.invalidateQueries({ queryKey: WORKERS_QUERY_KEY });
      onClose();
    },
  });

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    mutation.mutate();
  };

  return (
    <div className="wrk-modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="edit-worker-title">
      <div className="wrk-modal">
        <div className="wrk-modal-head">
          <h2 id="edit-worker-title">Edit Worker</h2>
          <button type="button" className="button" onClick={onClose}>
            Close
          </button>
        </div>
        <form className="wrk-form" onSubmit={handleSubmit}>
          <label className="wrk-field">
            <span>Worker name</span>
            <input type="text" required value={name} onChange={(event) => setName(event.target.value)} />
          </label>
          <div className="wrk-field-row">
            <label className="wrk-field">
              <span>Channel / Room</span>
              <input
                type="text"
                required
                value={channelName}
                onChange={(event) => setChannelName(event.target.value)}
              />
            </label>
            <label className="wrk-field">
              <span>Status category</span>
              <select value={status} onChange={(event) => setStatus(event.target.value as WorkerStatus)}>
                <option value="urgent">Urgent</option>
                <option value="attention">Attention</option>
                <option value="stable">Stable</option>
                <option value="catch_up">Catch-up</option>
              </select>
            </label>
          </div>
          <label className="wrk-field">
            <span>Services (comma-separated)</span>
            <input type="text" value={servicesText} onChange={(event) => setServicesText(event.target.value)} />
          </label>
          <label className="wrk-field">
            <span>Description</span>
            <textarea rows={3} value={description} onChange={(event) => setDescription(event.target.value)} />
          </label>
          <label className="wrk-field">
            <span>Monthly run limit</span>
            <input
              type="number"
              min={10}
              max={2000}
              value={runsLimit}
              onChange={(event) => setRunsLimit(Number(event.target.value))}
            />
          </label>
          {mutation.isError && (
            <p className="error-text" role="alert">
              {mutation.error.message}
            </p>
          )}
          <div className="wrk-modal-foot">
            <button type="button" className="button" onClick={onClose}>
              Cancel
            </button>
            <button type="submit" className="button primary" disabled={mutation.isPending}>
              {mutation.isPending ? "Saving…" : "Save changes"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
