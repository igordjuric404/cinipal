import { Outlet } from "react-router";
import type { PageModule } from "../../app/pages";
import { IssueDetailPage } from "./IssueDetailPage";
import { IssuesListPage } from "./IssuesListPage";
import "./issues.css";

export const page: PageModule = {
  title: "Issues",
  path: "issues",
  navOrder: null,
  element: <Outlet />,
  children: [
    { index: true, element: <IssuesListPage /> },
    { path: ":id", element: <IssueDetailPage /> },
  ],
};
