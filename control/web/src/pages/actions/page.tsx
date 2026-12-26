import { useSearchParams } from "react-router";
import type { PageModule } from "../../app/pages";
import { PageHeader } from "../../ui/PageHeader";
import { ActivityTab } from "./ActivityTab";
import { ApprovalsTab } from "./ApprovalsTab";
import { ProductionPolicies } from "./ProductionPolicies";
import { PoliciesTab } from "./PoliciesTab";
import "./actions.css";

type ActionsTab = "policies" | "activity" | "approvals";

function ActionsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const tab = searchParams.get("tab");
  const activeTab: ActionsTab = tab === "activity" || tab === "approvals" ? tab : "policies";

  const selectTab = (tab: ActionsTab) => {
    const next = new URLSearchParams(searchParams);
    if (tab === "policies") {
      next.delete("tab");
      next.delete("action");
      next.delete("integration");
      next.delete("connection");
      next.delete("status");
      next.delete("requester");
      next.delete("start");
      next.delete("end");
    } else {
      next.set("tab", tab);
    }
    setSearchParams(next, { replace: true });
  };

  return (
    <>
      <PageHeader title="Actions" />
      <div className="actions-tabs" role="tablist" aria-label="Actions sections">
        <button
          id="actions-tab-policies"
          type="button"
          role="tab"
          className="actions-tab"
          aria-selected={activeTab === "policies"}
          aria-controls="actions-panel-policies"
          onClick={() => selectTab("policies")}
        >
          Policies
        </button>
        <button
          id="actions-tab-activity"
          type="button"
          role="tab"
          className="actions-tab"
          aria-selected={activeTab === "activity"}
          aria-controls="actions-panel-activity"
          onClick={() => selectTab("activity")}
        >
          Activity
        </button>
        <button
          id="actions-tab-approvals"
          type="button"
          role="tab"
          className="actions-tab"
          aria-selected={activeTab === "approvals"}
          aria-controls="actions-panel-approvals"
          onClick={() => selectTab("approvals")}
        >
          Approvals
        </button>
      </div>

      {activeTab === "policies" ? (
        <div id="actions-panel-policies" role="tabpanel" aria-labelledby="actions-tab-policies">
          {__MOCK_API__ ? <PoliciesTab /> : <ProductionPolicies />}
        </div>
      ) : activeTab === "activity" ? (
        <div id="actions-panel-activity" role="tabpanel" aria-labelledby="actions-tab-activity">
          <ActivityTab />
        </div>
      ) : (
        <div id="actions-panel-approvals" role="tabpanel" aria-labelledby="actions-tab-approvals">
          <ApprovalsTab />
        </div>
      )}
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
