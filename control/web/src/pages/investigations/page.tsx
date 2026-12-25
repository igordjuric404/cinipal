import type { PageModule } from "../../app/pages";
import { PageHeader } from "../../ui/PageHeader";
import { EmptyState } from "../../ui/states";

function InvestigationsPage() {
  return (
    <>
      <PageHeader title="Investigations" />
      <EmptyState title="This page is not ready yet">Investigations and alerts will be listed here.</EmptyState>
    </>
  );
}

export const page: PageModule = {
  title: "Investigations",
  path: "investigations",
  navOrder: 10,
  element: <InvestigationsPage />,
};
