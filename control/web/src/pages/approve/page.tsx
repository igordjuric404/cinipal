import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "react-router";
import { type ApprovalAction, decideApproval, listApprovals } from "../../api/approvals";
import type { PageModule } from "../../app/pages";
import { PageHeader } from "../../ui/PageHeader";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import "../actions/actions.css";

const QUERY_KEY = ["approvals"] as const;

function ApprovalDeepLinkPage() {
  const { id = "" } = useParams();
  const client = useQueryClient();
  const query = useQuery({ queryKey: QUERY_KEY, queryFn: listApprovals });
  const decision = useMutation({
    mutationFn: (action: ApprovalAction) => decideApproval(id, action),
    onSuccess: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: QUERY_KEY }),
        client.invalidateQueries({ queryKey: ["actions", "activity"] }),
      ]),
  });

  if (query.isPending) return <Loading label="Loading approval request" />;
  if (query.isError) return <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />;

  const request = query.data.items.find((item) => item.id === id);
  if (!request && !decision.isSuccess) {
    return (
      <EmptyState title="This approval request is not pending">
        It may already have been decided or expired. <Link to="/actions?tab=approvals">Open approvals</Link>
      </EmptyState>
    );
  }

  if (decision.isSuccess) {
    return (
      <>
        <PageHeader title="Approval request" />
        <section className="actions-section">
          <p role="status">Request {decision.data.state}.</p>
          <Link to="/actions?tab=approvals">Open approvals</Link>
        </section>
      </>
    );
  }

  return (
    <>
      <PageHeader title="Approval request" />
      <div className="actions-section">
        {decision.isError && <ErrorNotice error={decision.error} />}
        {request && (
          <article className="actions-identity-card">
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
                onClick={() => decision.mutate("approve")}
              >
                Approve
              </button>
              <button
                type="button"
                className="button"
                disabled={decision.isPending}
                onClick={() => decision.mutate("reject")}
              >
                Reject
              </button>
              <button
                type="button"
                className="button"
                disabled={decision.isPending}
                onClick={() => decision.mutate("dismiss")}
              >
                Dismiss
              </button>
            </div>
          </article>
        )}
      </div>
    </>
  );
}

export const page: PageModule = {
  title: "Approval request",
  path: "approve/:id",
  navOrder: null,
  permission: "actions.approve",
  element: <ApprovalDeepLinkPage />,
};
