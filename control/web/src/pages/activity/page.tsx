import { useQuery } from "@tanstack/react-query";
import type { PageModule } from "../../app/pages";
import { ACTIVITY_STATUS_LABELS, listOwnActivity } from "../../api/actions";
import { PageHeader } from "../../ui/PageHeader";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import "../actions/actions.css";

function OwnActivityPage() {
  const query = useQuery({ queryKey: ["approvals", "activity"], queryFn: () => listOwnActivity() });

  if (query.isPending) return <Loading label="Loading activity" />;
  if (query.isError) return <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />;

  const items = query.data;
  return (
    <>
      <PageHeader title="Activity" />
      {items.length === 0 ? (
        <EmptyState title="No requests yet">Requests you made or could approve appear here.</EmptyState>
      ) : (
        <table className="actions-table">
          <thead>
            <tr>
              <th>Action</th>
              <th>Requested by</th>
              <th>Status</th>
              <th>Id</th>
            </tr>
          </thead>
          <tbody>
            {items.map((row) => (
              <tr key={row.id}>
                <td>{row.action}</td>
                <td>{row.requested_by}</td>
                <td>{ACTIVITY_STATUS_LABELS[row.status]}</td>
                <td>
                  <code>{row.id}</code>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}

export const page: PageModule = {
  title: "Activity",
  path: "activity",
  navOrder: 21,
  permission: "actions.approve",
  element: <OwnActivityPage />,
};
