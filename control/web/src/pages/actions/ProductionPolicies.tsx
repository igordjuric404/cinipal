import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../../api/client";
import { ErrorNotice, Loading } from "../../ui/states";

const SETTINGS = "/api/v1/actions/write-settings";
const TOOLS = "/api/v1/tools";

interface WriteSettings {
  write_access: boolean;
  allowed: boolean;
  blocked: boolean;
  alert_write_enabled: boolean;
}

interface Tool {
  id: string;
  name: string;
  kind: "read" | "write";
  permission: string;
  reviewed_at: string | null;
  options: { value: string; disabled_reason: string | null }[];
}

export function ProductionPolicies() {
  const client = useQueryClient();
  const [action, setAction] = useState("");
  const [connection, setConnection] = useState("");
  const [confirmation, setConfirmation] = useState<{ tool: Tool; permission: string } | null>(null);
  const [confirmedName, setConfirmedName] = useState("");
  const settings = useQuery({
    queryKey: [SETTINGS, action, connection],
    queryFn: () => api.get<WriteSettings>(SETTINGS, { action, alert_connection_id: connection || undefined }),
  });
  const tools = useQuery({
    queryKey: [TOOLS],
    queryFn: () => api.get<{ items: Tool[] }>(TOOLS),
  });
  const alerts = useQuery({
    queryKey: ["policy-alert-connections"],
    queryFn: () => api.get<{ items: { id: string; name: string }[] }>("/api/v1/alert-connections"),
  });
  const write = useMutation({
    mutationFn: ({ path, enabled }: { path: string; enabled: boolean }) => api.put(`${SETTINGS}/${path}`, { enabled }),
    onSuccess: () => void client.invalidateQueries({ queryKey: [SETTINGS] }),
  });
  const updateTool = useMutation({
    mutationFn: ({ tool, permission, name }: { tool: Tool; permission: string; name?: string }) =>
      api.put<Tool>(`${TOOLS}/${tool.id}/permission`, { permission, confirm_name: name ?? "" }),
    onSuccess: () => {
      setConfirmation(null);
      void client.invalidateQueries({ queryKey: [TOOLS] });
    },
  });
  const reviewTool = useMutation({
    mutationFn: (id: string) => api.post(`${TOOLS}/${id}/review`),
    onSuccess: () => void client.invalidateQueries({ queryKey: [TOOLS] }),
  });

  return (
    <div className="settings-section">
      <section className="settings-card">
        <h2>Write settings</h2>
        {settings.isPending && <Loading label="Loading write settings" />}
        {settings.isError && <ErrorNotice error={settings.error} />}
        {alerts.isError && <ErrorNotice error={alerts.error} />}
        {write.isError && <ErrorNotice error={write.error} />}
        {settings.data && (
          <label className="settings-checkbox">
            <input type="checkbox" checked={settings.data.write_access} disabled={write.isPending}
              onChange={(event) => write.mutate({ path: "org", enabled: event.target.checked })} />
            Enable organization write actions
          </label>
        )}
        <label className="settings-field">
          Action
          <select value={action} onChange={(event) => setAction(event.target.value)}>
            <option value="">Select an action</option>
            {Array.from(new Set(tools.data?.items.filter((tool) => tool.kind === "write").map((tool) => tool.name)))
              .map((name) => <option key={name} value={name}>{name}</option>)}
          </select>
        </label>
        {settings.data && action && (
          <>
            <label className="settings-checkbox"><input type="checkbox" checked={settings.data.allowed}
              disabled={write.isPending} onChange={(event) => write.mutate({
                path: `allowlist/${encodeURIComponent(action)}`, enabled: event.target.checked,
              })} /> Allow this action</label>
            <label className="settings-checkbox"><input type="checkbox" checked={settings.data.blocked}
              disabled={write.isPending} onChange={(event) => write.mutate({
                path: `guardrails/${encodeURIComponent(action)}`, enabled: event.target.checked,
              })} /> Block this action with a guardrail</label>
          </>
        )}
        <label className="settings-field">
          Alert connection
          <select value={connection} onChange={(event) => setConnection(event.target.value)}>
            <option value="">Select a connection</option>
            {alerts.data?.items.map((row) => <option key={row.id} value={row.id}>{row.name}</option>)}
          </select>
        </label>
        {settings.data && connection && (
          <label className="settings-checkbox"><input type="checkbox" checked={settings.data.alert_write_enabled}
            disabled={write.isPending} onChange={(event) => write.mutate({
              path: `alert-connections/${connection}`, enabled: event.target.checked,
            })} /> Allow write actions for this alert connection</label>
        )}
      </section>
      <section className="settings-card">
        <h2>Tool permissions</h2>
        {tools.isPending && <Loading label="Loading tool permissions" />}
        {tools.isError && <ErrorNotice error={tools.error} />}
        {updateTool.isError && <ErrorNotice error={updateTool.error} />}
        {reviewTool.isError && <ErrorNotice error={reviewTool.error} />}
        {tools.data?.items.map((tool) => (
          <div className="settings-binding-row" key={tool.id}>
            <label>{tool.name} <select value={tool.permission} disabled={updateTool.isPending}
              onChange={(event) => {
                const permission = event.target.value;
                if (tool.kind === "write" && permission === "always_allow") {
                  setConfirmedName("");
                  setConfirmation({ tool, permission });
                } else {
                  updateTool.mutate({ tool, permission });
                }
              }}>
              {tool.options.map((option) => (
                <option key={option.value} value={option.value} disabled={Boolean(option.disabled_reason)}>
                  {option.value.replaceAll("_", " ")}{option.disabled_reason ? ` · ${option.disabled_reason}` : ""}
                </option>
              ))}
            </select></label>
            {tool.kind === "write" && !tool.reviewed_at && (
              <button className="button" disabled={reviewTool.isPending} onClick={() => reviewTool.mutate(tool.id)}>
                Mark as reviewed
              </button>
            )}
          </div>
        ))}
        {confirmation && (
          <form onSubmit={(event) => {
            event.preventDefault();
            updateTool.mutate({ ...confirmation, name: confirmedName });
          }}>
            <label>Type {confirmation.tool.name} to confirm
              <input value={confirmedName} onChange={(event) => setConfirmedName(event.target.value)} />
            </label>
            <button type="submit" className="button" disabled={updateTool.isPending || confirmedName !== confirmation.tool.name}>
              Save permission
            </button>
            <button type="button" className="button" onClick={() => setConfirmation(null)}>Cancel</button>
          </form>
        )}
      </section>
    </div>
  );
}
