import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { ApiError, type Page } from "../../api/client";
import {
  type Connection,
  revokeConnection,
  rotateConnection,
  testConnection,
} from "../../api/connections";
import { useFormatTime } from "../../app/time";
import { formatRelativeTime, getVendorAdapter, HEALTH_META } from "./vendors";

interface ConnectionCardProps {
  connection: Connection;
  canManage: boolean;
  onInspect?: (connection: Connection) => void;
}

interface CardFeedback {
  tone: "success" | "error";
  message: string;
}

export function ConnectionCard({ connection, canManage, onInspect }: ConnectionCardProps) {
  const queryClient = useQueryClient();
  const formatTime = useFormatTime();
  const adapter = getVendorAdapter(connection.vendor);
  const healthMeta = HEALTH_META[connection.health];
  const isRevoked = connection.health === "revoked";

  const [showRotate, setShowRotate] = useState(false);
  const [newToken, setNewToken] = useState("");
  const [rotateError, setRotateError] = useState<string | null>(null);
  const [showRevokeConfirm, setShowRevokeConfirm] = useState(false);
  const [feedback, setFeedback] = useState<CardFeedback | null>(null);

  const updateCachedConnection = (updated: Connection) => {
    queryClient.setQueryData<Page<Connection>>(["connections"], (prev) => {
      if (!prev) return prev;
      return {
        ...prev,
        items: prev.items.map((item) => (item.id === updated.id ? updated : item)),
      };
    });
  };

  const testMutation = useMutation({
    mutationFn: () => testConnection(connection.id),
    onSuccess: (updated) => {
      updateCachedConnection(updated);
      if (updated.health === "failed") {
        setFeedback({
          tone: "error",
          message: updated.last_error
            ? `Read-only test failed: ${updated.last_error}`
            : "Read-only test failed.",
        });
      } else {
        setFeedback({
          tone: "success",
          message: "Read-only test passed. Connection is healthy.",
        });
      }
    },
    onError: (error) => {
      setFeedback({
        tone: "error",
        message: error instanceof ApiError ? error.message : "Could not run the test query.",
      });
    },
  });

  const rotateMutation = useMutation({
    mutationFn: (tokenValue: string) => rotateConnection(connection.id, tokenValue),
    onSuccess: (updated) => {
      setNewToken("");
      setRotateError(null);
      setShowRotate(false);
      updateCachedConnection(updated);
      setFeedback({
        tone: "success",
        message: "Credential rotated and verified. Saved token is not shown.",
      });
    },
    onError: (error) => {
      const message = error instanceof ApiError ? error.message : "Credential rotation failed.";
      setRotateError(`${message} Existing connection remains intact.`);
    },
  });

  const revokeMutation = useMutation({
    mutationFn: () => revokeConnection(connection.id),
    onSuccess: (updated) => {
      setShowRevokeConfirm(false);
      setShowRotate(false);
      setNewToken("");
      setRotateError(null);
      updateCachedConnection(updated);
      setFeedback({
        tone: "success",
        message: "Connection revoked. Queries using this connection are now blocked.",
      });
    },
    onError: (error) => {
      setFeedback({
        tone: "error",
        message: error instanceof ApiError ? error.message : "Could not revoke the connection.",
      });
    },
  });

  const busy = testMutation.isPending || rotateMutation.isPending || revokeMutation.isPending;

  const handleRotateSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (!newToken.trim()) {
      setRotateError("Enter a new token.");
      return;
    }
    setRotateError(null);
    rotateMutation.mutate(newToken);
  };

  return (
    <article
      className={`integrations-card integrations-card-${healthMeta.tone}`}
      aria-label={`${connection.name} connection`}
    >
      <div className="integrations-card-top">
        <div className="integrations-card-identity">
          <div className="integrations-card-title-row">
            <h3>{connection.name}</h3>
            <span className="integrations-pill integrations-pill-vendor">{adapter.label}</span>
            <span className="integrations-pill integrations-pill-access">Read-only</span>
          </div>
          <p className="integrations-url integrations-mono">{connection.url}</p>
        </div>

        <div className="integrations-card-status">
          <span className={`integrations-health integrations-health-${healthMeta.tone}`}>
            <span className="integrations-health-dot" aria-hidden="true" />
            {healthMeta.label}
          </span>
          <span
            className="integrations-checked"
            title={connection.last_checked_at ? formatTime(connection.last_checked_at) : undefined}
          >
            Checked {formatRelativeTime(connection.last_checked_at)}
          </span>
        </div>
      </div>

      {connection.health === "failed" && (
        <p className="integrations-state-note integrations-state-error" role="status">
          {connection.last_error ?? healthMeta.summary}
        </p>
      )}
      {connection.health === "stale" && (
        <p className="integrations-state-note">{healthMeta.summary}</p>
      )}
      {connection.health === "revoked" && (
        <p className="integrations-state-note">{healthMeta.summary}</p>
      )}

      {feedback && (
        <div
          className={`integrations-inline-alert ${
            feedback.tone === "error"
              ? "integrations-inline-alert-error"
              : "integrations-inline-alert-success"
          }`}
          role={feedback.tone === "error" ? "alert" : "status"}
        >
          <p>{feedback.message}</p>
        </div>
      )}

      {(canManage || onInspect) && (
        <div className="integrations-card-actions">
          {onInspect && (
            <button
              type="button"
              className="button"
              onClick={() => onInspect(connection)}
            >
              Details
            </button>
          )}
          {canManage && (
            <>
              <button
                type="button"
                className="button"
                onClick={() => {
                  setFeedback(null);
                  testMutation.mutate();
                }}
                disabled={isRevoked || busy}
                title={isRevoked ? "Revoked connections cannot run queries" : adapter.testSummary}
              >
                {testMutation.isPending ? "Testing…" : "Test"}
              </button>

              <button
                type="button"
                className="button"
                onClick={() => {
                  setShowRevokeConfirm(false);
                  setRotateError(null);
                  setShowRotate((open) => !open);
                }}
                disabled={isRevoked || busy}
              >
                Rotate token
              </button>

              {!isRevoked && (
                <button
                  type="button"
                  className="button integrations-button-danger"
                  onClick={() => {
                    setShowRotate(false);
                    setRotateError(null);
                    setShowRevokeConfirm((open) => !open);
                  }}
                  disabled={busy}
                >
                  Revoke
                </button>
              )}
            </>
          )}
        </div>
      )}

      {canManage && showRotate && !isRevoked && (
        <form className="integrations-subpanel" onSubmit={handleRotateSubmit} noValidate>
          <div className="integrations-field">
            <label htmlFor={`rotate-token-${connection.id}`}>New token for {connection.name}</label>
            <input
              id={`rotate-token-${connection.id}`}
              type="password"
              className="integrations-input integrations-mono"
              value={newToken}
              onChange={(event) => setNewToken(event.target.value)}
              autoComplete="off"
              placeholder="glsa_••••••••••••"
              disabled={rotateMutation.isPending}
              required
            />
            <span className="integrations-hint">
              Verified with a read-only check before replacing the active credential.
            </span>
          </div>

          {rotateError && (
            <div className="integrations-inline-alert integrations-inline-alert-error" role="alert">
              <p>{rotateError}</p>
            </div>
          )}

          <div className="integrations-form-actions">
            <button type="submit" className="button primary" disabled={rotateMutation.isPending}>
              {rotateMutation.isPending ? "Rotating…" : "Rotate and verify"}
            </button>
            <button
              type="button"
              className="button"
              onClick={() => {
                setShowRotate(false);
                setNewToken("");
                setRotateError(null);
              }}
              disabled={rotateMutation.isPending}
            >
              Cancel
            </button>
          </div>
        </form>
      )}

      {canManage && showRevokeConfirm && !isRevoked && (
        <div className="integrations-subpanel integrations-subpanel-danger" role="region" aria-label={`Confirm revoke ${connection.name}`}>
          <p>
            Revoke credentials for <strong>{connection.name}</strong>? Active queries will stop working immediately.
          </p>
          <div className="integrations-form-actions">
            <button
              type="button"
              className="button integrations-button-danger-solid"
              onClick={() => revokeMutation.mutate()}
              disabled={revokeMutation.isPending}
            >
              {revokeMutation.isPending ? "Revoking…" : "Confirm revoke"}
            </button>
            <button
              type="button"
              className="button"
              onClick={() => setShowRevokeConfirm(false)}
              disabled={revokeMutation.isPending}
            >
              Cancel
            </button>
          </div>
        </div>
      )}
    </article>
  );
}
