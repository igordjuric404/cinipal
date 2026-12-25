import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { createKey, type KeyKind, listKeys, revokeKey } from "../../api/keys";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import { useFormatTime } from "../../app/time";

interface KeysSectionProps {
  kind: KeyKind;
  title: string;
  lead: string;
  createLabel: string;
  emptyTitle: string;
  emptyBody: string;
}

interface RevealedKey {
  id: string;
  prefix: string;
  plain_key: string;
}

export function KeysSection({ kind, title, lead, createLabel, emptyTitle, emptyBody }: KeysSectionProps) {
  const client = useQueryClient();
  const formatTime = useFormatTime();
  // Held only in ephemeral component state so a reload or navigation never reveals plain_key again.
  const [revealed, setRevealed] = useState<RevealedKey | null>(null);
  const [copied, setCopied] = useState(false);

  const query = useQuery({
    queryKey: ["keys"],
    queryFn: listKeys,
  });

  const create = useMutation({
    mutationFn: () => createKey(kind),
    onSuccess: (created) => {
      setRevealed({ id: created.id, prefix: created.prefix, plain_key: created.plain_key });
      setCopied(false);
      void client.invalidateQueries({ queryKey: ["keys"] });
    },
  });

  const revoke = useMutation({
    mutationFn: (id: string) => revokeKey(id),
    onSuccess: (revoked) => {
      if (revealed?.id === revoked.id) setRevealed(null);
      void client.invalidateQueries({ queryKey: ["keys"] });
    },
  });

  const copyPlainKey = async () => {
    if (!revealed) return;
    try {
      await navigator.clipboard?.writeText(revealed.plain_key);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };

  const keys = (query.data?.items ?? []).filter((key) => key.kind === kind);

  return (
    <section className="settings-section" aria-labelledby={`settings-keys-${kind}-heading`}>
      <div className="settings-section-head">
        <div>
          <h2 id={`settings-keys-${kind}-heading`}>{title}</h2>
          <p className="settings-lead">{lead}</p>
        </div>
        <button
          type="button"
          className="button primary"
          onClick={() => create.mutate()}
          disabled={create.isPending}
        >
          {create.isPending ? "Creating…" : createLabel}
        </button>
      </div>

      {create.isError && <ErrorNotice error={create.error} />}
      {revoke.isError && <ErrorNotice error={revoke.error} />}

      {revealed && (
        <div className="settings-secret-banner" role="status" aria-live="polite">
          <p>
            <strong>Copy this key now.</strong> You will not be able to see it again after you leave or reload this
            page.
          </p>
          <div className="settings-secret-row">
            <code className="settings-secret-value" data-testid="plain-key-value">
              {revealed.plain_key}
            </code>
            <button type="button" className="button" onClick={() => void copyPlainKey()}>
              {copied ? "Copied" : "Copy key"}
            </button>
            <button type="button" className="button" onClick={() => setRevealed(null)}>
              Dismiss
            </button>
          </div>
        </div>
      )}

      {query.isPending && <Loading label={`Loading ${title.toLowerCase()}`} />}
      {query.isError && <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />}

      {query.data && keys.length === 0 && <EmptyState title={emptyTitle}>{emptyBody}</EmptyState>}

      {query.data && keys.length > 0 && (
        <div className="settings-table-wrap">
          <table className="settings-table">
            <thead>
              <tr>
                <th scope="col">Prefix</th>
                <th scope="col">Status</th>
                <th scope="col">Created</th>
                <th scope="col">Last used</th>
                <th scope="col">Action</th>
              </tr>
            </thead>
            <tbody>
              {keys.map((key) => {
                const isRevoked = key.revoked_at !== null;
                const revokingThis = revoke.isPending && revoke.variables === key.id;
                return (
                  <tr key={key.id}>
                    <td>
                      <code className="settings-code">{key.prefix}…</code>
                    </td>
                    <td>
                      <span
                        className={`settings-badge ${isRevoked ? "settings-badge-revoked" : "settings-badge-active"}`}
                      >
                        {isRevoked ? "Revoked" : "Active"}
                      </span>
                    </td>
                    <td className="settings-time">
                      <time dateTime={key.created_at}>{formatTime(key.created_at)}</time>
                    </td>
                    <td className="settings-time">
                      {key.last_used_at ? (
                        <time dateTime={key.last_used_at}>{formatTime(key.last_used_at)}</time>
                      ) : (
                        "Never"
                      )}
                    </td>
                    <td>
                      {isRevoked ? (
                        <span className="muted">Revoked</span>
                      ) : (
                        <button
                          type="button"
                          className="button"
                          disabled={revokingThis}
                          onClick={() => revoke.mutate(key.id)}
                        >
                          {revokingThis ? "Revoking…" : "Revoke"}
                        </button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
