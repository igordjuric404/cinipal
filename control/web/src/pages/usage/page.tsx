import { lazy } from "react";
import { Link } from "react-router";
import type { PageModule } from "../../app/pages";
import { PageHeader } from "../../ui/PageHeader";
import "../settings/settings.css";

const UsageSection = lazy(() => import("../settings/UsageSection").then((module) => ({ default: module.UsageSection })));

function UsagePage() {
  return (
    <div className="usage-page">
      <PageHeader
        title="Usage"
        actions={
          <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
            <Link to="/analytics" className="button">
              Analytics
            </Link>
            <Link to="/settings/usage" className="button">
              Settings → Usage
            </Link>
          </div>
        }
      />
      <UsageSection standalone />
    </div>
  );
}

export const page: PageModule = {
  title: "Usage",
  path: "usage",
  navOrder: 36,
  permission: "analytics.read",
  element: <UsagePage />,
};
