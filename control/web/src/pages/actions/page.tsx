import type { PageModule } from "../../app/pages";
import { PageHeader } from "../../ui/PageHeader";
import { EmptyState } from "../../ui/states";

function ActionsPage() {
  return (
    <>
      <PageHeader title="Actions" />
      <EmptyState title="This page is not ready yet">Action policies and the action history will be shown here.</EmptyState>
    </>
  );
}

export const page: PageModule = {
  title: "Actions",
  path: "actions",
  navOrder: 20,
  permission: "actions.policy",
  element: <ActionsPage />,
};
