import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import type { RouteObject } from "react-router";
import { App } from "./app/App";
import "./ui/styles.css";

async function start() {
  let extraRoutes: RouteObject[] = [];
  if (__MOCK_API__) {
    const mocks = await import("./mocks/browser");
    extraRoutes = await mocks.startMockApi();
  }
  createRoot(document.getElementById("root")!).render(
    <StrictMode>
      <App extraRoutes={extraRoutes} />
    </StrictMode>,
  );
}

void start();
