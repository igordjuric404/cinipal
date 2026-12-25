import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { type ActionPolicy, listPolicies, type PolicyMode, setPolicy } from "../../api/actions";
import type { Page } from "../../api/client";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import {
  type ActionsMatrixConfig,
  getActionsMatrix,
  type IntegrationToolPermission,
  type MatrixPermission,
  updateMatrixToolPermission,
  updateRunsAsIdentity,
} from "./opsApi";

const POLICY_OPTIONS: { value: PolicyMode; label: string }[] = [
  { value: "blocked", label: "Blocked" },
  { value: "needs_approval", label: "Needs approval" },
  { value: "always_allow", label: "Always allow" },
];

const MATRIX_CHOICES: { value: MatrixPermission; label: string }[] = [
  { value: "allow", label: "Allow" },
  { value: "require_approval", label: "Require approval" },
  { value: "deny", label: "Deny" },
];

export const POLICIES_QUERY_KEY = ["actions", "policies"] as const;
const MATRIX_QUERY_KEY = ["actions", "matrix"] as const;

export function PoliciesTab() {
  const client = useQueryClient();
  const [savedAction, setSavedAction] = useState<string | null>(null);
  const [pendingAction, setPendingAction] = useState<string | null>(null);
  const [savedIdentity, setSavedIdentity] = useState(false);
  const [savedToolId, setSavedToolId] = useState<string | null>(null);

  const query = useQuery({
    queryKey: POLICIES_QUERY_KEY,
    queryFn: listPolicies,
  });

  const matrixQuery = useQuery({
    queryKey: MATRIX_QUERY_KEY,
    queryFn: getActionsMatrix,
  });

  const update = useMutation({
    mutationFn: ({ action, policy }: { action: string; policy: PolicyMode }) => setPolicy(action, policy),
    onMutate: ({ action }) => {
      setPendingAction(action);
      setSavedAction(null);
    },
    onSuccess: (updated) => {
      client.setQueryData<Page<ActionPolicy>>(POLICIES_QUERY_KEY, (prev) =>
        prev
          ? { ...prev, items: prev.items.map((item) => (item.action === updated.action ? updated : item)) }
          : prev,
      );
      setSavedAction(updated.action);
    },
    onSettled: () => {
      setPendingAction(null);
    },
  });

  const identityMutation = useMutation({
    mutationFn: (identityId: string) => updateRunsAsIdentity(identityId),
    onMutate: () => setSavedIdentity(false),
    onSuccess: (res) => {
      client.setQueryData<ActionsMatrixConfig>(MATRIX_QUERY_KEY, (prev) =>
        prev ? { ...prev, runs_as_identity_id: res.runs_as_identity_id } : prev,
      );
      setSavedIdentity(true);
    },
  });

  const matrixToolMutation = useMutation({
    mutationFn: ({ toolId, permission }: { toolId: string; permission: MatrixPermission }) =>
      updateMatrixToolPermission(toolId, permission),
    onMutate: () => setSavedToolId(null),
    onSuccess: (updated: IntegrationToolPermission) => {
      client.setQueryData<ActionsMatrixConfig>(MATRIX_QUERY_KEY, (prev) =>
        prev ? { ...prev, tools: prev.tools.map((t) => (t.id === updated.id ? updated : t)) } : prev,
      );
      setSavedToolId(updated.id);
    },
  });

  const groupedTools = useMemo(() => {
    const groups = new Map<string, IntegrationToolPermission[]>();
    for (const tool of matrixQuery.data?.tools ?? []) {
      const list = groups.get(tool.integration) ?? [];
      list.push(tool);
      groups.set(tool.integration, list);
    }
    return [...groups.entries()];
  }, [matrixQuery.data?.tools]);

  const activeIdentity = useMemo(() => {
    const data = matrixQuery.data;
    if (!data) return null;
    return data.identities.find((id) => id.id === data.runs_as_identity_id) ?? data.identities[0] ?? null;
  }, [matrixQuery.data]);

  if (query.isPending) return <Loading label="Loading action policies" />;
  if (query.isError) return <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />;

  const policies = query.data.items;
  if (policies.length === 0) {
    return (
      <EmptyState title="No actions in the catalog">
        Actions from connected tools will appear here once they are registered.
      </EmptyState>
    );
  }

  return (
    <section className="actions-section" aria-label="Action policies">
      {matrixQuery.data && (
        <div className="actions-identity-card" role="region" aria-label="Execution identity">
          <div className="actions-identity-head">
            <div>
              <h2>Execution identity ("Runs as")</h2>
              <p className="actions-lead">
                Choose the principal used when approved remediation actions execute against infrastructure.
              </p>
            </div>
            <div className="actions-identity-control">
              <label htmlFor="runs-as-identity" className="actions-identity-label">
                Runs as
              </label>
              <select
                id="runs-as-identity"
                className="actions-select"
                aria-label="Runs as identity"
                value={matrixQuery.data.runs_as_identity_id}
                disabled={identityMutation.isPending}
                onChange={(event) => identityMutation.mutate(event.target.value)}
              >
                {matrixQuery.data.identities.map((identity) => (
                  <option key={identity.id} value={identity.id}>
                    {identity.label}
                  </option>
                ))}
              </select>
              {savedIdentity && (
                <span className="actions-save-note" role="status">
                  Identity updated
                </span>
              )}
            </div>
          </div>
          {activeIdentity && (
            <div className="actions-identity-meta">
              <p>{activeIdentity.description}</p>
              <span className="actions-perm">Scopes: {activeIdentity.scope_summary}</span>
            </div>
          )}
        </div>
      )}

      {matrixQuery.data && groupedTools.length > 0 && (
        <section className="actions-matrix-section" aria-label="Per-integration tool permissions matrix">
          <div>
            <h2>Per-integration tool permissions</h2>
            <p className="actions-lead">
              Fine-grained Allow / Require approval / Deny controls per integration. Guardrailed options explain why
              they are locked by org safety policy.
            </p>
          </div>
          {matrixToolMutation.isError && <ErrorNotice error={matrixToolMutation.error} />}
          <div className="actions-matrix-groups">
            {groupedTools.map(([integration, tools]) => (
              <div key={integration} className="actions-matrix-group">
                <div className="actions-matrix-group-head">
                  <h3>{integration}</h3>
                  <span className="muted">{tools.length} tools</span>
                </div>
                <div className="actions-matrix-list">
                  {tools.map((tool) => {
                    const disabledMap = new Map(tool.disabled_choices.map((d) => [d.choice, d.reason]));
                    return (
                      <div key={tool.id} className="actions-matrix-row">
                        <div className="actions-matrix-tool">
                          <div className="actions-matrix-tool-head">
                            <span className="actions-title">{tool.title}</span>
                            <span className={`actions-badge actions-badge-${tool.access}`}>
                              {tool.access === "read" ? "Read" : "Write"}
                            </span>
                          </div>
                          <code className="actions-code">{tool.tool}</code>
                          {tool.disabled_choices.length > 0 && (
                            <p className="actions-disabled-reason">
                              {tool.disabled_choices
                                .map((d) => {
                                  const label =
                                    MATRIX_CHOICES.find((c) => c.value === d.choice)?.label ?? d.choice;
                                  return `${label} disabled: ${d.reason}`;
                                })
                                .join(" · ")}
                            </p>
                          )}
                        </div>
                        <div className="actions-matrix-controls">
                          <div
                            className="actions-segmented"
                            role="group"
                            aria-label={`Permission for ${tool.title}`}
                          >
                            {MATRIX_CHOICES.map((choice) => {
                              const disabledReason = disabledMap.get(choice.value);
                              const isSelected = tool.permission === choice.value;
                              return (
                                <button
                                  key={choice.value}
                                  type="button"
                                  className={`actions-seg-btn actions-seg-${choice.value}`}
                                  aria-pressed={isSelected}
                                  disabled={Boolean(disabledReason) || matrixToolMutation.isPending}
                                  title={disabledReason ?? `Set ${tool.title} to ${choice.label}`}
                                  onClick={() => {
                                    if (!isSelected && !disabledReason) {
                                      matrixToolMutation.mutate({ toolId: tool.id, permission: choice.value });
                                    }
                                  }}
                                >
                                  {choice.label}
                                </button>
                              );
                            })}
                          </div>
                          {savedToolId === tool.id && (
                            <span className="actions-save-note" role="status">
                              Updated
                            </span>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      <div>
        <h2>Catalog action policies</h2>
        <p className="actions-lead">
          Choose whether each catalog action is blocked, requires approval, or runs automatically.
        </p>
      </div>
      {update.isError && <ErrorNotice error={update.error} />}
      <div className="actions-table-wrap">
        <table className="actions-table">
          <thead>
            <tr>
              <th scope="col">Action</th>
              <th scope="col">Connection</th>
              <th scope="col">Access</th>
              <th scope="col">Required permissions</th>
              <th scope="col">Policy</th>
            </tr>
          </thead>
          <tbody>
            {policies.map((row) => {
              const isSaving = update.isPending && pendingAction === row.action;
              return (
                <tr key={row.action}>
                  <td>
                    <div className="actions-name">
                      <span className="actions-title">{row.title}</span>
                      <code className="actions-code">{row.action}</code>
                    </div>
                  </td>
                  <td>{row.connection}</td>
                  <td>
                    <span className={`actions-badge actions-badge-${row.access}`}>
                      {row.access === "read" ? "Read" : "Write"}
                    </span>
                  </td>
                  <td>
                    {row.required_permissions.length > 0 ? (
                      <div className="actions-perms">
                        {row.required_permissions.map((perm) => (
                          <code key={perm} className="actions-perm">
                            {perm}
                          </code>
                        ))}
                      </div>
                    ) : (
                      <span className="muted">None</span>
                    )}
                  </td>
                  <td>
                    <div className="actions-policy-cell">
                      <select
                        className="actions-select"
                        aria-label={`Policy for ${row.title}`}
                        value={row.policy}
                        disabled={isSaving}
                        onChange={(event) => {
                          const next = event.target.value as PolicyMode;
                          if (next !== row.policy) update.mutate({ action: row.action, policy: next });
                        }}
                      >
                        {POLICY_OPTIONS.map((option) => (
                          <option key={option.value} value={option.value}>
                            {option.label}
                          </option>
                        ))}
                      </select>
                      {isSaving && (
                        <span className="actions-save-note" role="status">
                          Saving…
                        </span>
                      )}
                      {!isSaving && savedAction === row.action && (
                        <span className="actions-save-note" role="status">
                          Saved
                        </span>
                      )}
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
