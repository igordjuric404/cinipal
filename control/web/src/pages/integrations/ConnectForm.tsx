import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useEffect, useState } from "react";
import { api, ApiError } from "../../api/client";
import { createPluginConnection, type Connection } from "../../api/connections";
import { useMe } from "../../auth/session";
import { createCatalogConnection } from "./opsApi";
import type { VendorAdapter } from "./vendors";

interface ConnectFormProps {
  adapter: VendorAdapter;
  onSuccess: (connection: Connection) => void;
  onCancel: () => void;
}

export function ConnectForm({ adapter, onSuccess, onCancel }: ConnectFormProps) {
  const queryClient = useQueryClient();
  const me = useMe();
  const aws = !__MOCK_API__ && adapter.id === "aws";
  const mcp = !__MOCK_API__ && adapter.id === "mcp";
  const [roleArn, setRoleArn] = useState("");
  const [region, setRegion] = useState("");
  const [environment, setEnvironment] = useState("");
  const [approveHost, setApproveHost] = useState(false);
  const [name, setName] = useState(adapter.defaultName);
  const [url, setUrl] = useState(adapter.urlPlaceholder);
  const [token, setToken] = useState("");
  const [validationError, setValidationError] = useState<string | null>(null);

  useEffect(() => {
    setName(adapter.defaultName);
    setUrl(adapter.urlPlaceholder);
    setToken("");
    setRoleArn("");
    setRegion("");
    setEnvironment("");
    setApproveHost(false);
    setValidationError(null);
  }, [adapter.id, adapter.defaultName, adapter.urlPlaceholder]);

  const mutation = useMutation({
    mutationFn: async () => {
      const cleanName = name.trim();
      const cleanUrl = url.trim();
      if (__MOCK_API__) return createCatalogConnection({ vendor: adapter.id, name: cleanName, url: cleanUrl, token });
      if (aws) {
        return createPluginConnection({
          plugin: adapter.id, name: cleanName,
          config: { account_id: roleArn.split(":")[4] ?? "", read_role_arn: roleArn.trim(), region: region.trim(),
            environment: environment.trim(), external_id: `cinipal:${me.org_id}` },
        });
      }
      if (mcp && approveHost) {
        await api.post("/api/v1/connections/mcp-allowlist", { host: new URL(cleanUrl).hostname });
      }
      return createPluginConnection({
        plugin: adapter.id, name: cleanName,
        config: mcp ? { url: cleanUrl, transport: "streamable_http", auth_type: token.trim() ? "bearer" : "none" }
          : { base_url: cleanUrl },
        credentials: token.trim() ? { read: token } : undefined,
      });
    },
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
    if (aws && (!roleArn.trim() || !region.trim() || !environment.trim())) {
      setValidationError("Enter an IAM read role, region, and environment.");
      return;
    }
    if (!aws && !cleanUrl) {
      setValidationError("Enter a URL.");
      return;
    }
    if (__MOCK_API__ && !token.trim()) {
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

          {!aws && <div className="integrations-field">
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
          </div>}
        </div>
        {aws && (
          <div className="integrations-field">
            <label>IAM read role ARN <input value={roleArn} onChange={(event) => setRoleArn(event.target.value)} /></label>
            <label>AWS region <input value={region} onChange={(event) => setRegion(event.target.value)} /></label>
            <label>Environment <input value={environment} onChange={(event) => setEnvironment(event.target.value)} /></label>
            <p>External ID <code>cinipal:{me.org_id}</code></p>
          </div>
        )}
        {mcp && (
          <label><input type="checkbox" checked={approveHost} onChange={(event) => setApproveHost(event.target.checked)} />
            Add this host to the organization MCP allowlist
          </label>
        )}

        {!aws && <div className="integrations-field">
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
        </div>}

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
