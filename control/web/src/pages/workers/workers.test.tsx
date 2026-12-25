import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { renderApp } from "../../test/render";

describe("Workers Console and Per-Worker Detail", () => {
  it("lists Slack, Teams, and Web workers with live status filters, search, and pinning", async () => {
    const { user } = renderApp("/workers", "admin");

    expect(await screen.findByRole("heading", { name: "Workers" })).toBeVisible();
    expect(await screen.findByRole("link", { name: "Orders & Pricing Guard" })).toBeVisible();
    expect(screen.getByRole("link", { name: "Payments Webhook Sentinel" })).toBeVisible();
    expect(screen.getByRole("link", { name: "Checkout Edge Shared Worker" })).toBeVisible();
    expect(screen.getByRole("link", { name: "K8s Cluster Catch-up Bot" })).toBeVisible();

    // Filter by Urgent status tile
    const statusGroup = screen.getByRole("group", { name: "Filter by live status category" });
    await user.click(within(statusGroup).getByRole("button", { name: /Urgent/ }));
    expect(screen.getByRole("link", { name: "Orders & Pricing Guard" })).toBeVisible();
    expect(screen.queryByRole("link", { name: "Checkout Edge Shared Worker" })).not.toBeInTheDocument();

    // Clear filter and filter by Microsoft Teams
    await user.click(within(statusGroup).getByRole("button", { name: /All workers/ }));
    const platformGroup = screen.getByRole("group", { name: "Filter by channel platform" });
    await user.click(within(platformGroup).getByRole("button", { name: "Microsoft Teams" }));
    expect(screen.getByRole("link", { name: "Payments Webhook Sentinel" })).toBeVisible();
    expect(screen.queryByRole("link", { name: "Orders & Pricing Guard" })).not.toBeInTheDocument();

    // Toggle pin on Payments Webhook Sentinel
    const unpinBtn = screen.getByRole("button", { name: "Unpin Payments Webhook Sentinel" });
    await user.click(unpinBtn);
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Pin Payments Webhook Sentinel" })).toBeVisible(),
    );
  });

  it("supports Workspace Scan wizard bulk deploy, single worker deploy, and auto-deploy rules", async () => {
    const { user } = renderApp("/workers", "admin");
    await screen.findByRole("link", { name: "Orders & Pricing Guard" });

    // Workspace Scan Wizard
    await user.click(screen.getByRole("button", { name: "Scan workspace" }));
    const wizard = await screen.findByRole("dialog", { name: "Workspace Scan Wizard" });
    await user.click(within(wizard).getByRole("button", { name: "Scan channels" }));
    expect(await within(wizard).findByText("#alerts-search-prod")).toBeVisible();

    await user.click(within(wizard).getByRole("button", { name: /Bulk deploy/ }));
    expect(await within(wizard).findByText(/Deployed 2 workers/)).toBeVisible();
    await user.click(within(wizard).getByRole("button", { name: "Done" }));

    expect(await screen.findByRole("link", { name: "Search Index Triage Worker" })).toBeVisible();

    // Single worker deploy
    await user.click(screen.getByRole("button", { name: "+ Deploy worker" }));
    const deployDialog = await screen.findByRole("dialog", { name: "Deploy Worker" });
    await user.type(within(deployDialog).getByLabelText("Worker name"), "Billing Queue Watcher");
    await user.clear(within(deployDialog).getByLabelText("Channel / Room"));
    await user.type(within(deployDialog).getByLabelText("Channel / Room"), "#inc-billing-prod");
    await user.click(within(deployDialog).getByRole("button", { name: "Deploy worker" }));

    expect(await screen.findByRole("link", { name: "Billing Queue Watcher" })).toBeVisible();

    // Auto-deploy rules tab
    await user.click(screen.getByRole("tab", { name: /Auto-deploy rules/ }));
    expect(await screen.findByText("Production Incident Channels")).toBeVisible();
    await user.type(screen.getByLabelText("Rule name"), "EU Edge Alerts");
    await user.click(screen.getByRole("button", { name: "Create rule" }));
    expect(await screen.findByText("EU Edge Alerts")).toBeVisible();
  });

  it("renders per-worker detail with scratchpad citations, timeline, feed, private chat, schedules, edit and delete", async () => {
    const { user, router } = renderApp("/workers/wrk-orders-prod", "admin");

    expect(await screen.findByRole("heading", { name: "Orders & Pricing Guard" })).toBeVisible();
    expect(screen.getByText("Live Scratchpad")).toBeVisible();
    expect(screen.getByText("Incident Timeline")).toBeVisible();

    // Click citation chip to reveal evidence snippet
    await user.click(screen.getByRole("button", { name: "[1] Prometheus · redis_evicted_keys_total" }));
    const citationRegion = await screen.findByRole("region", { name: "Citation evidence" });
    expect(citationRegion).toBeVisible();
    expect(within(citationRegion).getByText(/redis_evicted_keys_total/)).toBeVisible();

    // Alerts tab
    await user.click(screen.getByRole("tab", { name: /Alerts/ }));
    expect(await screen.findByText("StalePrices")).toBeVisible();

    // Mirrored Channel Feed tab + post message
    await user.click(screen.getByRole("tab", { name: /Channel Feed/ }));
    await user.type(screen.getByLabelText("Post to mirrored channel"), "Approving payload flag rollback now.");
    await user.click(screen.getByRole("button", { name: "Post to channel" }));
    expect(await screen.findByText("Approving payload flag rollback now.")).toBeVisible();

    // Private chat tab + send message
    await user.click(screen.getByRole("tab", { name: /Private Chat/ }));
    await user.type(screen.getByLabelText("Ask this worker privately"), "Check cache TTL distribution");
    await user.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByText(/Checked orders-sync, price-cache, catalog-api/)).toBeVisible();

    // Schedules tab + add schedule
    await user.click(screen.getByRole("tab", { name: /Schedules/ }));
    await user.type(screen.getByLabelText("Schedule name"), "Nightly Redis Memory Audit");
    await user.click(screen.getByRole("button", { name: "Add schedule" }));
    expect(await screen.findByText("Nightly Redis Memory Audit")).toBeVisible();

    // Edit worker
    await user.click(screen.getByRole("button", { name: "Edit worker" }));
    const editDialog = await screen.findByRole("dialog", { name: "Edit Worker" });
    const nameInput = within(editDialog).getByLabelText("Worker name");
    await user.clear(nameInput);
    await user.type(nameInput, "Orders & Pricing Guard v2");
    await user.click(within(editDialog).getByRole("button", { name: "Save changes" }));
    expect(await screen.findByRole("heading", { name: "Orders & Pricing Guard v2" })).toBeVisible();

    // Delete worker
    await user.click(screen.getByRole("button", { name: "Delete" }));
    await user.click(screen.getByRole("button", { name: "Confirm delete" }));
    await waitFor(() => expect(router.state.location.pathname).toBe("/workers"));
  });
});
