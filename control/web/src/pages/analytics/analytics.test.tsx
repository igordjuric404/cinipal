import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { renderApp } from "../../test/render";

describe("Analytics Dashboard (/analytics)", () => {
  it("renders KPI cards, trend chart, 7x24 heatmap, origin breakdown, adoption panels, feedback, and usage burndown", async () => {
    renderApp("/analytics", "admin");
    expect(await screen.findByRole("heading", { name: "Analytics" })).toBeVisible();

    const kpis = await screen.findByRole("region", { name: "Key performance indicators" });
    expect(within(kpis).getByText("Median MTTR")).toBeVisible();
    expect(within(kpis).getByText("Investigations")).toBeVisible();
    expect(within(kpis).getByText("Auto-resolved")).toBeVisible();
    expect(within(kpis).getByText("Feedback accuracy")).toBeVisible();

    expect(screen.getByRole("img", { name: "Investigation volume and median MTTR trend chart" })).toBeVisible();
    expect(screen.getByRole("region", { name: "7 by 24 investigation activity heatmap" })).toBeVisible();
    expect(screen.getByRole("heading", { name: "Origin breakdown" })).toBeVisible();
    expect(screen.getByRole("heading", { name: "Service adoption" })).toBeVisible();
    expect(screen.getByRole("heading", { name: "Team adoption" })).toBeVisible();
    expect(screen.getByRole("heading", { name: "Feedback analytics" })).toBeVisible();
    expect(screen.getByRole("heading", { name: "Usage breakdown & monthly burndown" })).toBeVisible();
    expect(screen.getByRole("img", { name: "Monthly credit burndown chart" })).toBeVisible();
  });

  it("persists date range presets (7d, 30d, 90d, custom) in the URL and reloads metrics", async () => {
    const { router, user } = renderApp("/analytics", "admin");
    await screen.findByRole("region", { name: "Key performance indicators" });

    const rangeGroup = screen.getByRole("group", { name: "Date range" });
    await user.click(within(rangeGroup).getByRole("button", { name: "7d" }));
    await waitFor(() => expect(router.state.location.search).toContain("range=7d"));
    expect(await screen.findByText("64")).toBeVisible();

    await user.click(within(rangeGroup).getByRole("button", { name: "90d" }));
    await waitFor(() => expect(router.state.location.search).toContain("range=90d"));
    expect(await screen.findByText("612")).toBeVisible();

    await user.click(within(rangeGroup).getByRole("button", { name: "Custom" }));
    await waitFor(() => expect(router.state.location.search).toContain("range=custom"));
    const customGroup = screen.getByRole("group", { name: "Custom date range" });
    expect(customGroup).toBeVisible();

    const kpisRegionBefore = await screen.findByRole("region", { name: "Key performance indicators" });
    const kpisBefore = kpisRegionBefore.textContent;
    const fromInput = within(customGroup).getByLabelText("From");
    await user.clear(fromInput);
    await user.type(fromInput, "2026-12-20");
    await waitFor(() => expect(router.state.location.search).toContain("from=2026-12-20"));
    await waitFor(() =>
      expect(screen.getByRole("region", { name: "Key performance indicators" }).textContent).not.toBe(kpisBefore),
    );
    const trendChart = await screen.findByRole("img", { name: "Investigation volume and median MTTR trend chart" });
    expect(trendChart.textContent).toContain("Dec 20");
    expect(trendChart.textContent).not.toContain("Dec 16");
  });

  it("supports click-to-drill-down from origin, service, and team panels and clears filter", async () => {
    const { user } = renderApp("/analytics", "admin");
    await screen.findByRole("heading", { name: "Origin breakdown" });

    await user.click(screen.getByRole("button", { name: /Alert/i }));
    expect(await screen.findByRole("heading", { name: /Origin: Alert/ })).toBeVisible();

    await user.click(screen.getByRole("button", { name: "Clear drill-down" }));
    expect(await screen.findByRole("heading", { name: /All highlights/ })).toBeVisible();

    await user.click(screen.getByRole("button", { name: "payment-webhook" }));
    expect(await screen.findByRole("heading", { name: /Service: payment-webhook/ })).toBeVisible();
  });

  it("triggers working CSV and PNG exports", async () => {
    const origCreate = URL.createObjectURL;
    const origRevoke = URL.revokeObjectURL;
    URL.createObjectURL = vi.fn(() => "blob:mock-export");
    URL.revokeObjectURL = vi.fn();

    try {
      const { user } = renderApp("/analytics", "admin");
      await screen.findByRole("region", { name: "Key performance indicators" });

      await user.click(screen.getByRole("button", { name: "Export CSV" }));
      expect(await screen.findByRole("status")).toHaveTextContent(/Exported cinipal-analytics-30d-.*\.csv/);

      await user.click(screen.getByRole("button", { name: "Export PNG" }));
      expect(await screen.findByRole("status")).toHaveTextContent(/Exported cinipal-analytics-30d-.*\.png/);
    } finally {
      URL.createObjectURL = origCreate;
      URL.revokeObjectURL = origRevoke;
    }
  });
});
