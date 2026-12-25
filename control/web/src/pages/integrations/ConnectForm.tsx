import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useEffect, useState } from "react";
import { ApiError } from "../../api/client";
import type { Connection } from "../../api/connections";
import { createCatalogConnection } from "./opsApi";
import type { VendorAdapter } from "./vendors";

interface ConnectFormProps {
  adapter: VendorAdapter;
  onSuccess: (connection: Connection) => void;
  onCancel: () => void;
}

export function ConnectForm({ adapter, onSuccess, onCancel }: ConnectFormProps) {
  const queryClient = useQueryClient();
  const [name, setName] = useState(adapter.defaultName);
  const [url, setUrl] = useState(adapter.urlPlaceholder);
  const [token, setToken] = useState("");
  const [validationError, setValidationError] = useState<string | null>(null);

  useEffect(() => {
    setName(adapter.defaultName);
    setUrl(adapter.urlPlaceholder);
    setToken("");
    setValidationError(null);
  }, [adapter.id, adapter.defaultName, adapter.urlPlaceholder]);

  const mutation = useMutation({
    mutationFn: () =>
      createCatalogConnection({
        vendor: adapter.id,
        name: name.trim(),
        url: url.trim(),
        token,
      }),
    onSuccess: (created) => {
      setToken("");
      setValidationError(null);
      void queryClient.invalidateQueries({ queryKey: ["connections"] });
      onSuccess(created);
    },
  });

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    const cleanName = name.trim();
    const cleanUrl = url.trim();
    if (!cleanName) {
      setValidationError("Enter a connection name.");
      return;
    }
    if (!cleanUrl) {
      setValidationError("Enter a URL.");
      return;
    }
    if (!token.trim()) {
      setValidationError("Enter a token.");
      return;
    }
    setValidationError(null);
    mutation.mutate();
  };

  const errorMessage =
    validationError ??
    (mutation.isError
      ? mutation.error instanceof ApiError
        ? mutation.error.message
        : "Could not verify the connection."
      : null);

  return (
    <section className="integrations-panel" aria-labelledby="connect-form-heading">
      <div className="integrations-panel-head">
        <div>
          <h2 id="connect-form-heading">Connect {adapter.label}</h2>
          <p className="integrations-lead">{adapter.description}</p>
        </div>
        <span className="integrations-pill integrations-pill-access">Read-only by default</span>
      </div>

      <div className="integrations-scopes-row" aria-label="Requested scopes">
        <span className="integrations-hint">Requested scopes:</span>
        {adapter.scopes.map((scope) => (
          <code key={scope} className="integrations-scope-chip">
            {scope}
          </code>
        ))}
      </div>

      <form className="integrations-form" onSubmit={handleSubmit} noValidate>
        <div className="integrations-field-grid">
          <div className="integrations-field">
            <label htmlFor="connect-name">Connection name</label>
            <input
              id="connect-name"
              type="text"
              className="integrations-input"
              value={name}
              onChange={(event) => setName(event.target.value)}
              placeholder={adapter.defaultName}
              disabled={mutation.isPending}
              required
            />
          </div>

          <div className="integrations-field">
            <label htmlFor="connect-url">{adapter.label} URL</label>
            <input
              id="connect-url"
              type="url"
              className="integrations-input integrations-mono"
              value={url}
              onChange={(event) => setUrl(event.target.value)}
              placeholder={adapter.urlPlaceholder}
              disabled={mutation.isPending}
              required
            />
            <span className="integrations-hint">{adapter.urlHint}</span>
          </div>
        </div>

        <div className="integrations-field">
          <label htmlFor="connect-token">{adapter.tokenLabel}</label>
          <input
            id="connect-token"
            type="password"
            className="integrations-input integrations-mono"
            value={token}
            onChange={(event) => setToken(event.target.value)}
            autoComplete="off"
            placeholder={adapter.tokenPlaceholder}
            disabled={mutation.isPending}
            required
          />
          <span className="integrations-hint">{adapter.tokenHint}</span>
        </div>

        {errorMessage && (
          <div className="integrations-inline-alert integrations-inline-alert-error" role="alert">
            <p>{errorMessage}</p>
            {mutation.isError && (
              <p className="integrations-hint">Existing working connections were left unchanged.</p>
            )}
          </div>
        )}

        <div className="integrations-form-actions">
          <button type="submit" className="button primary" disabled={mutation.isPending}>
            {mutation.isPending ? "Verifying…" : "Connect and verify"}
          </button>
          <button type="button" className="button" onClick={onCancel} disabled={mutation.isPending}>
            Cancel
          </button>
        </div>
      </form>
    </section>
  );
}
