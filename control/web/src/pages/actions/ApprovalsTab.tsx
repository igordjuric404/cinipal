import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type ApprovalAction, type ApprovalRequest, decideApproval, listApprovals } from "../../api/approvals";
import { ApiError } from "../../api/client";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import "./actions.css";

const QUERY_KEY = ["approvals"] as const;

export function ApprovalsTab() {
  const client = useQueryClient();
  const query = useQuery({ queryKey: QUERY_KEY, queryFn: listApprovals });
  const decision = useMutation({
    mutationFn: ({ id, action }: { id: string; action: ApprovalAction }) => decideApproval(id, action),
    onSuccess: (_result, { id }) => {
      client.setQueryData<{ items: ApprovalRequest[] }>(QUERY_KEY, (data) =>
        data && { items: data.items.filter((item) => item.id !== id) },
      );
      return Promise.all([
        client.invalidateQueries({ queryKey: QUERY_KEY }),
        client.invalidateQueries({ queryKey: ["actions", "activity"] }),
      ]);
    },
    onError: (error) => {
      if (error instanceof ApiError && (error.status === 409 || error.status === 404)) {
        return client.invalidateQueries({ queryKey: QUERY_KEY });
      }
    },
  });

  if (query.isPending) return <Loading label="Loading approvals" />;
  if (query.isError) return <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />;

  return (
    <div className="actions-section">
      {decision.isError && <ErrorNotice error={decision.error} />}
      {decision.isSuccess && <p role="status">Request {decision.data.state}.</p>}
      {query.data.items.length === 0 && <EmptyState title="No pending approval requests" />}
      {query.data.items.map((request) => (
        <article className="actions-identity-card" key={request.id}>
          <h2><code>{request.action}</code></h2>
          <dl className="approval-details">
            {request.tool_id !== request.action && <><dt>Tool</dt><dd><code>{request.tool_id}</code></dd></>}
            <dt>Parameters</dt>
            <dd><code>{JSON.stringify(request.params)}</code></dd>
            <dt>Target</dt>
            <dd><code>{request.target}</code></dd>
            <dt>Reason</dt>
            <dd>{request.reason || "Not given"}</dd>
          </dl>
          <div className="actions-identity-control">
            <button
              type="button"
              className="button primary"
              disabled={decision.isPending}
              onClick={() => decision.mutate({ id: request.id, action: "approve" })}
            >
              Approve
            </button>
            <button
              type="button"
              className="button"
              disabled={decision.isPending}
              onClick={() => decision.mutate({ id: request.id, action: "reject" })}
            >
              Reject
            </button>
            <button
              type="button"
              className="button"
              disabled={decision.isPending}
              onClick={() => decision.mutate({ id: request.id, action: "dismiss" })}
            >
              Dismiss
            </button>
          </div>
        </article>
      ))}
    </div>
  );
}
