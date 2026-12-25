import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { type ActionPolicy, listPolicies, type PolicyMode, setPolicy } from "../../api/actions";
import type { Page } from "../../api/client";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";

const POLICY_OPTIONS: { value: PolicyMode; label: string }[] = [
  { value: "blocked", label: "Blocked" },
  { value: "needs_approval", label: "Needs approval" },
  { value: "always_allow", label: "Always allow" },
];

export const POLICIES_QUERY_KEY = ["actions", "policies"] as const;

export function PoliciesTab() {
  const client = useQueryClient();
  const [savedAction, setSavedAction] = useState<string | null>(null);
  const [pendingAction, setPendingAction] = useState<string | null>(null);

  const query = useQuery({
    queryKey: POLICIES_QUERY_KEY,
    queryFn: listPolicies,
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
      <p className="actions-lead">
        Choose whether each catalog action is blocked, requires approval, or runs automatically.
      </p>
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
