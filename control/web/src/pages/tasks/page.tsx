import { Outlet, useSearchParams } from "react-router";
import type { PageModule } from "../../app/pages";
import { PageHeader } from "../../ui/PageHeader";
import { PublishedAppsTab } from "./PublishedAppsTab";
import { TaskDetailPage } from "./TaskDetailPage";
import { TasksTab } from "./TasksTab";
import "./tasks.css";

type TasksViewTab = "tasks" | "apps";

function parseTab(raw: string | null): TasksViewTab {
  return raw === "apps" ? "apps" : "tasks";
}

function TasksHomePage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const activeTab = parseTab(searchParams.get("tab"));

  const selectTab = (tab: TasksViewTab) => {
    const next = new URLSearchParams(searchParams);
    if (tab === "tasks") {
      next.delete("tab");
    } else {
      next.set("tab", "apps");
    }
    setSearchParams(next, { replace: true });
  };

  return (
    <div className="tasks-page">
      <PageHeader title="Tasks" />

      <div className="tasks-tabs" role="tablist" aria-label="Tasks and Published Apps">
        <button
          id="tasks-tab-tasks"
          type="button"
          role="tab"
          className="tasks-tab"
          aria-selected={activeTab === "tasks"}
          aria-controls="tasks-panel-tasks"
          onClick={() => selectTab("tasks")}
        >
          Tasks
        </button>
        <button
          id="tasks-tab-apps"
          type="button"
          role="tab"
          className="tasks-tab"
          aria-selected={activeTab === "apps"}
          aria-controls="tasks-panel-apps"
          onClick={() => selectTab("apps")}
        >
          Published Apps
        </button>
      </div>

      {activeTab === "tasks" ? (
        <div id="tasks-panel-tasks" role="tabpanel" aria-labelledby="tasks-tab-tasks">
          <TasksTab />
        </div>
      ) : (
        <div id="tasks-panel-apps" role="tabpanel" aria-labelledby="tasks-tab-apps">
          <PublishedAppsTab />
        </div>
      )}
    </div>
  );
}

export const page: PageModule = {
  title: "Tasks",
  path: "tasks",
  navOrder: null,
  element: <Outlet />,
  children: [
    { index: true, element: <TasksHomePage /> },
    { path: ":id", element: <TaskDetailPage /> },
  ],
};
