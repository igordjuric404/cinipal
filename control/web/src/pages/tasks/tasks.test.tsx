import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { renderApp } from "../../test/render";

describe("Tasks and Published Apps pages", () => {
  it("lists scheduled/event tasks, runs a simulated run, toggles pause/resume, and filters by trigger", async () => {
    const { user } = renderApp("/tasks", "admin");

    expect(await screen.findByRole("heading", { name: "Tasks" })).toBeVisible();
    const digestCard = (await screen.findByText("Daily Commerce SLO & Price Freshness Digest")).closest("li")!;

    // Pause then resume
    await user.click(within(digestCard).getByRole("button", { name: "Pause" }));
    expect(await within(digestCard).findByRole("button", { name: "Resume" })).toBeVisible();
    await user.click(within(digestCard).getByRole("button", { name: "Resume" }));
    expect(await within(digestCard).findByRole("button", { name: "Pause" })).toBeVisible();

    // Run now shows simulated run banner
    await user.click(within(digestCard).getByRole("button", { name: "Run now" }));
    expect(await screen.findByText(/Simulated run completed for/)).toBeVisible();

    // Filter by webhook trigger
    await user.selectOptions(screen.getByLabelText("Trigger"), "webhook");
    const taskList = await screen.findByRole("list", { name: "Scheduled and event-triggered tasks" });
    await waitFor(() => {
      expect(within(taskList).getByText("Post-Deploy Canary Verification")).toBeVisible();
      expect(within(taskList).queryByText("Daily Commerce SLO & Price Freshness Digest")).not.toBeInTheDocument();
    });
  });

  it("shows task detail with expandable HTML/Markdown reports, output destinations, and tool permission overrides", async () => {
    const { user } = renderApp("/tasks/tsk-201", "admin");

    expect(await screen.findByRole("heading", { name: "Daily Commerce SLO & Price Freshness Digest" })).toBeVisible();
    // Latest HTML report is expanded by default
    expect(screen.getByText(/Commerce SLO Morning Digest — prod-eu-west-1/)).toBeVisible();

    // Expand the second (Markdown) run report
    const expandButtons = screen.getAllByRole("button", { name: "Expand report" });
    await user.click(expandButtons[0]!);
    expect(await screen.findByText(/Commerce SLO Digest — Previous Day/)).toBeVisible();

    // Trigger Run now on detail page
    await user.click(screen.getByRole("button", { name: "Run now" }));
    expect(await screen.findByText(/Manual Run Report — Daily Commerce SLO/)).toBeVisible();

    // Add a webhook output destination
    await user.selectOptions(screen.getByLabelText("New destination kind"), "webhook");
    await user.type(screen.getByLabelText("Add output destination"), "https://hooks.internal/slo-audit");
    await user.click(screen.getByRole("button", { name: "Add" }));
    expect(await screen.findByText("https://hooks.internal/slo-audit")).toBeVisible();

    // Update a per-task tool permission override
    const fixPermSelect = screen.getByLabelText("Permission override for Execute orders-sync remediation");
    await user.selectOptions(fixPermSelect, "require_approval");
    expect(await screen.findByText("Per-task tool permission overrides saved.")).toBeVisible();
  });

  it("renders Published Apps tab at /tasks?tab=apps with pin, publish/share, rollback, and starter templates", async () => {
    const { user } = renderApp("/tasks?tab=apps", "admin");

    expect(await screen.findByRole("tab", { name: "Published Apps", selected: true })).toBeVisible();
    expect(await screen.findByText("Commerce SLO Scorecard")).toBeVisible();

    // Rollback Commerce SLO Scorecard to v2
    const scorecard = screen.getByText("Commerce SLO Scorecard").closest("article")!;
    await user.click(within(scorecard).getByRole("button", { name: "Rollback to v2" }));
    expect(await screen.findByText(/Rolled back Commerce SLO Scorecard to v2/)).toBeVisible();

    // Publish draft app & see share link
    const workbench = screen.getByText("Webhook Key Rotation Workbench").closest("article")!;
    await user.click(within(workbench).getByRole("button", { name: "Publish & share" }));
    expect(await within(workbench).findByText("https://apps.cinipal.test/a/webhook-key-rotation-runbook")).toBeVisible();

    // Pin to top
    await user.click(within(workbench).getByRole("button", { name: "Pin to top" }));
    expect(await screen.findByText(/Webhook Key Rotation Workbench pinned to top/)).toBeVisible();

    // Create from starter template
    const templates = screen.getByRole("region", { name: "Starter templates" });
    await user.click(within(templates).getAllByRole("button", { name: "Use template" })[1]!);
    expect(await screen.findByText(/Created and published "Kafka Consumer Lag Explorer"/)).toBeVisible();
  });
});
