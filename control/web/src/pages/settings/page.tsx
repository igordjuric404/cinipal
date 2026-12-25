import type { PageModule } from "../../app/pages";
import { PageHeader } from "../../ui/PageHeader";
import { EmptyState } from "../../ui/states";

function SettingsPage() {
  return (
    <>
      <PageHeader title="Settings" />
      <EmptyState title="This page is not ready yet">Your preferences, API keys and usage will be shown here.</EmptyState>
    </>
  );
}

export const page: PageModule = {
  title: "Settings",
  path: "settings",
  navOrder: 40,
  element: <SettingsPage />,
};
