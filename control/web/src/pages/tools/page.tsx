import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import type { PageModule } from "../../app/pages";
import type { Page } from "../../api/client";
import { useSession } from "../../auth/session";
import { PageHeader } from "../../ui/PageHeader";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import { listTools, reviewTool, setToolPermission, type ToolPermissionRow, type ToolPermissionValue } from "./api";
import "../actions/actions.css";

const LABELS: Record<ToolPermissionValue, string> = {
  blocked: "Blocked",
  needs_approval: "Needs approval",
  always_allow: "Always allow",
};
const TONES: Record<ToolPermissionValue, string> = {
  blocked: "deny",
  needs_approval: "require_approval",
  always_allow: "allow",
};
const QUERY_KEY = ["tools"] as const;

type Change = { permission: ToolPermissionValue; confirm_name?: string; reason?: string } | "review";

function ToolRow({ tool, isAdmin }: { tool: ToolPermissionRow; isAdmin: boolean }) {
  const client = useQueryClient();
  const [confirming, setConfirming] = useState(false);
  const [confirmName, setConfirmName] = useState("");
  const [reason, setReason] = useState("");

  const change = useMutation({
    mutationFn: (body: Change) => (body === "review" ? reviewTool(tool.id) : setToolPermission(tool.id, body)),
    onSuccess: (updated) => {
      client.setQueryData<Page<ToolPermissionRow>>(QUERY_KEY, (prev) =>
        prev ? { ...prev, items: prev.items.map((item) => (item.id === updated.id ? updated : item)) } : prev,
      );
      setConfirming(false);
      setConfirmName("");
      setReason("");
    },
  });

  const choose = (permission: ToolPermissionValue) => {
    setConfirming(permission === "always_allow" && tool.permission !== permission);
    if (permission !== "always_allow" && permission !== tool.permission) change.mutate({ permission });
  };

  const confirm = (event: FormEvent) => {
    event.preventDefault();
    change.mutate({ permission: "always_allow", confirm_name: confirmName, reason });
  };

  return (
    <tr>
      <th scope="row">
        {tool.name}
        <p className="muted">{tool.kind === "read" ? "Read" : "Write"}</p>
      </th>
      <td>
        <div className="actions-segmented" role="group" aria-label={`Permission for ${tool.name}`}>
          {tool.options.map(({ value, disabled_reason }) => (
            <span key={value} title={disabled_reason ?? undefined}>
              <button
                type="button"
                className={`actions-seg-btn actions-seg-${TONES[value]}`}
                aria-pressed={tool.permission === value}
                disabled={disabled_reason !== null || change.isPending}
                title={disabled_reason ?? undefined}
                onClick={() => choose(value)}
              >
                {LABELS[value]}
              </button>
            </span>
          ))}
        </div>
        {confirming && (
          <form onSubmit={confirm} aria-label={`Confirm Always allow for ${tool.name}`}>
            <p>Cinipal will run this tool without asking. Type {tool.name} and give a reason.</p>
            <input aria-label="Tool name" value={confirmName} onChange={(e) => setConfirmName(e.target.value)} />
            <input aria-label="Reason" value={reason} onChange={(e) => setReason(e.target.value)} />
            <button
              type="submit"
              className="button primary"
              disabled={confirmName.trim() !== tool.name || !reason.trim() || change.isPending}
            >
              Confirm Always allow
            </button>
            <button type="button" className="button" onClick={() => setConfirming(false)}>
              Cancel
            </button>
          </form>
        )}
        {tool.kind === "write" &&
          (tool.reviewed_at ? (
            <p className="muted">Reviewed</p>
          ) : (
            isAdmin && (
              <button type="button" className="button" disabled={change.isPending} onClick={() => change.mutate("review")}>
                Mark {tool.name} as reviewed
              </button>
            )
          ))}
        {tool.permission === "always_allow" && tool.reason && <p className="muted">Reason: {tool.reason}</p>}
        {change.isError && <ErrorNotice error={change.error} />}
      </td>
      <td>{LABELS[tool.default_permission]}</td>
      <td>
        {tool.task_overrides.length === 0
          ? "None"
          : tool.task_overrides.map((o) => (
              <p key={o.task_id}>
                {o.task_id}: {LABELS[o.permission]}
              </p>
            ))}
      </td>
    </tr>
  );
}

function ToolsPage() {
  const { data: me } = useSession();
  const query = useQuery({ queryKey: QUERY_KEY, queryFn: listTools });
  const isAdmin = me?.permissions.includes("actions.policy") ?? false;

  return (
    <>
      <PageHeader title="Tool permissions" />
      {query.isPending ? (
        <Loading label="Loading tools" />
      ) : query.isError ? (
        <ErrorNotice error={query.error} />
      ) : query.data.items.length === 0 ? (
        <EmptyState title="No tools yet">Tools appear here once a connection provides them.</EmptyState>
      ) : (
        <div className="actions-table-wrap">
          <table className="actions-table" aria-label="Tool permissions">
            <thead>
              <tr>
                <th scope="col">Tool</th>
                <th scope="col">Permission</th>
                <th scope="col">Organization default</th>
                <th scope="col">Task overrides</th>
              </tr>
            </thead>
            <tbody>
              {query.data.items.map((tool) => (
                <ToolRow key={tool.id} tool={tool} isAdmin={isAdmin} />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

export const page: PageModule = {
  title: "Tool permissions",
  path: "tools",
  navOrder: 25,
  element: <ToolsPage />,
};
