import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "react-router";
import type { PageModule } from "../../app/pages";
import { PageHeader } from "../../ui/PageHeader";
import { getOnCallDashboard } from "./api";
import { DecisionDashboardTab, ONCALL_DASHBOARD_KEY } from "./DecisionDashboardTab";
import { DigestSettingsTab } from "./DigestSettingsTab";
import { ProductionCriteria } from "./ProductionCriteria";
import { EscalationCriteriaTab } from "./EscalationCriteriaTab";
import "./oncall.css";

type OnCallTab = "dashboard" | "criteria" | "digest";

function parseTab(raw: string | null): OnCallTab {
  if (raw === "criteria" || raw === "digest") return raw;
  return "dashboard";
}

function OnCallPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const activeTab = parseTab(searchParams.get("tab"));

  const dashboardQuery = useQuery({
    queryKey: ONCALL_DASHBOARD_KEY,
    queryFn: getOnCallDashboard,
  });

  const selectTab = (tab: OnCallTab) => {
    const next = new URLSearchParams(searchParams);
    if (tab === "dashboard") {
      next.delete("tab");
    } else {
      next.set("tab", tab);
    }
    setSearchParams(next, { replace: true });
  };

  const rotation = dashboardQuery.data?.rotation;

  return (
    <div className="oc-page">
      <PageHeader
        title="On-call"
        actions={
          rotation ? (
            <div className="oc-rotation-pill" aria-label="Active on-call rotation">
              <span className="oc-rotation-dot" aria-hidden="true" />
              <span>
                Primary: <strong>{rotation.primary}</strong>
              </span>
              <span className="muted">· {rotation.provider}</span>
            </div>
          ) : undefined
        }
      />

      <div className="oc-tabs" role="tablist" aria-label="On-call workspace sections">
        <button
          id="oc-tab-dashboard"
          type="button"
          role="tab"
          className="oc-tab"
          aria-selected={activeTab === "dashboard"}
          aria-controls="oc-panel-dashboard"
          onClick={() => selectTab("dashboard")}
        >
          Decision Dashboard
        </button>
        <button
          id="oc-tab-criteria"
          type="button"
          role="tab"
          className="oc-tab"
          aria-selected={activeTab === "criteria"}
          aria-controls="oc-panel-criteria"
          onClick={() => selectTab("criteria")}
        >
          Escalation Criteria
        </button>
        <button
          id="oc-tab-digest"
          type="button"
          role="tab"
          className="oc-tab"
          aria-selected={activeTab === "digest"}
          aria-controls="oc-panel-digest"
          onClick={() => selectTab("digest")}
        >
          Digest Settings
        </button>
      </div>

      {activeTab === "dashboard" && (
        <div id="oc-panel-dashboard" role="tabpanel" aria-labelledby="oc-tab-dashboard">
          <DecisionDashboardTab />
        </div>
      )}
      {activeTab === "criteria" && (
        <div id="oc-panel-criteria" role="tabpanel" aria-labelledby="oc-tab-criteria">
          <EscalationCriteriaTab />
        </div>
      )}
      {activeTab === "digest" && (
        <div id="oc-panel-digest" role="tabpanel" aria-labelledby="oc-tab-digest">
          <DigestSettingsTab />
        </div>
      )}
    </div>
  );
}

export const page: PageModule = {
  title: "On-call",
  path: "on-call",
  navOrder: 17,
  permission: __MOCK_API__ ? undefined : "actions.policy",
  element: __MOCK_API__ ? <OnCallPage /> : <div className="oc-page"><PageHeader title="On-call" /><ProductionCriteria /></div>,
};
