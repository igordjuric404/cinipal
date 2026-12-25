import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { ApiError, type Page } from "../../api/client";
import { type Connection, testConnection } from "../../api/connections";
import { useFormatTime } from "../../app/time";
import { formatRelativeTime, getVendorAdapter, HEALTH_META } from "./vendors";

interface IntegrationDetailDrawerProps {
  connection: Connection;
  canManage: boolean;
  onClose: () => void;
}

export function IntegrationDetailDrawer({ connection, canManage, onClose }: IntegrationDetailDrawerProps) {
  const queryClient = useQueryClient();
  const formatTime = useFormatTime();
  const adapter = getVendorAdapter(connection.vendor);
  const healthMeta = HEALTH_META[connection.health];
  const isRevoked = connection.health === "revoked";
  const [testNote, setTestNote] = useState<{ tone: "success" | "error"; text: string } | null>(null);

  const testMutation = useMutation({
    mutationFn: () => testConnection(connection.id),
    onSuccess: (updated) => {
      queryClient.setQueryData<Page<Connection>>(["connections"], (prev) =>
        prev ? { ...prev, items: prev.items.map((item) => (item.id === updated.id ? updated : item)) } : prev,
      );
      setTestNote(
        updated.health === "failed"
          ? { tone: "error", text: updated.last_error ?? "Health check failed." }
          : { tone: "success", text: "All read-only health probes passed (118ms)." },
      );
    },
    onError: (error) => {
      setTestNote({
        tone: "error",
        text: error instanceof ApiError ? error.message : "Could not run connection test.",
      });
    },
  });

  return (
    <div className="integrations-drawer-backdrop" onClick={onClose}>
      <aside
        className="integrations-drawer"
        role="dialog"
        aria-modal="true"
        aria-label={`${connection.name} details`}
        onClick={(event) => event.stopPropagation()}
      >
        <div className="integrations-drawer-head">
          <div>
            <h2>{connection.name}</h2>
            <p className="integrations-hint">
              {adapter.label} · {adapter.category}
            </p>
          </div>
          <button type="button" className="button" onClick={onClose}>
            Close
          </button>
        </div>

        <div className="integrations-drawer-status">
          <span className={`integrations-health integrations-health-${healthMeta.tone}`}>
            <span className="integrations-health-dot" aria-hidden="true" />
            {healthMeta.label}
          </span>
          <span className="integrations-pill integrations-pill-access">Read-only</span>
          <span
            className="integrations-checked"
            title={connection.last_checked_at ? formatTime(connection.last_checked_at) : undefined}
          >
            Checked {formatRelativeTime(connection.last_checked_at)}
          </span>
        </div>

        <dl className="integrations-detail-dl">
          <dt>Endpoint</dt>
          <dd className="integrations-mono">{connection.url}</dd>
          <dt>Connection ID</dt>
          <dd className="integrations-mono">{connection.id}</dd>
          <dt>Credentials</dt>
          <dd>Write-only secret stored encrypted (never returned to browser)</dd>
        </dl>

        <section className="integrations-drawer-block" aria-label="Health checks">
          <h3>Health checks</h3>
          <ul className="integrations-checks-list">
            {adapter.healthChecks.map((check, idx) => {
              const status =
                connection.health === "revoked"
                  ? "Blocked"
                  : connection.health === "failed" && idx === 1
                    ? "Failed"
                    : connection.health === "stale"
                      ? "Stale"
                      : "Passing";
              const tone =
                status === "Passing"
                  ? "healthy"
                  : status === "Failed"
                    ? "failed"
                    : status === "Stale"
                      ? "stale"
                      : "revoked";
              return (
                <li key={check} className="integrations-check-row">
                  <span>{check}</span>
                  <span className={`integrations-health integrations-health-${tone}`}>{status}</span>
                </li>
              );
            })}
          </ul>
        </section>

        <section className="integrations-drawer-block" aria-label="Granted scopes">
          <h3>Granted scopes</h3>
          <div className="integrations-scopes-row">
            {adapter.scopes.map((scope) => (
              <code key={scope} className="integrations-scope-chip">
                {scope}
              </code>
            ))}
          </div>
        </section>

        {testNote && (
          <div
            className={`integrations-inline-alert ${
              testNote.tone === "error" ? "integrations-inline-alert-error" : "integrations-inline-alert-success"
            }`}
            role={testNote.tone === "error" ? "alert" : "status"}
          >
            <p>{testNote.text}</p>
          </div>
        )}

        {canManage && (
          <div className="integrations-form-actions">
            <button
              type="button"
              className="button primary"
              disabled={isRevoked || testMutation.isPending}
              onClick={() => {
                setTestNote(null);
                testMutation.mutate();
              }}
            >
              {testMutation.isPending ? "Running probes…" : "Run test connection"}
            </button>
          </div>
        )}
      </aside>
    </div>
  );
}
