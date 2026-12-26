import { lazy } from "react";
import { Outlet } from "react-router";
import type { PageModule } from "../../app/pages";
import "./analytics.css";

const AnalyticsDashboard = lazy(() => import("./AnalyticsDashboard"));
const AnalyticsSessionsPage = lazy(() => import("./SessionsListPage").then((module) => ({ default: module.AnalyticsSessionsPage })));
const AnalyticsFeedbackPage = lazy(() => import("./FeedbackPage").then((module) => ({ default: module.AnalyticsFeedbackPage })));

export const page: PageModule = {
  title: "Analytics",
  path: "analytics",
  navOrder: 35,
  permission: "analytics.read",
  element: <Outlet />,
  children: [
    { index: true, element: <AnalyticsDashboard /> },
    { path: "sessions", element: <AnalyticsSessionsPage /> },
    { path: "feedback", element: <AnalyticsFeedbackPage /> },
  ],
};
