import type { PageModule } from "../../app/pages";
import { PageHeader } from "../../ui/PageHeader";
import { EmptyState } from "../../ui/states";

function IntegrationsPage() {
  return (
    <>
      <PageHeader title="Integrations" />
      <EmptyState title="This page is not ready yet">Connected tools and their health will be shown here.</EmptyState>
    </>
  );
}

export const page: PageModule = {
  title: "Integrations",
  path: "integrations",
  navOrder: 30,
  element: <IntegrationsPage />,
};
