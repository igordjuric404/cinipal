import { Outlet } from "react-router";
import type { PageModule } from "../../app/pages";
import { WorkerDetailPage } from "./WorkerDetailPage";
import { WorkersConsolePage } from "./WorkersConsolePage";
import "./workers.css";

export const page: PageModule = {
  title: "Workers",
  path: "workers",
  navOrder: 18,
  element: <Outlet />,
  children: [
    { index: true, element: <WorkersConsolePage /> },
    { path: ":id", element: <WorkerDetailPage /> },
  ],
};
