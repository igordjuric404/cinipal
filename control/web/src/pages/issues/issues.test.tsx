import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { renderApp } from "../../test/render";

describe("Issues pages", () => {
  it("lists issues with linked investigation/alert counts and filters by severity, status, service, and text", async () => {
    const { user } = renderApp("/issues", "admin");

    expect(await screen.findByRole("heading", { name: "Issues" })).toBeVisible();
    expect(await screen.findByText(/Northwind supplier price cache goes cold/)).toBeVisible();
    expect(screen.getByText("2 investigations")).toBeVisible();
    expect(screen.getByText("4 alerts")).toBeVisible();

    await user.selectOptions(screen.getByLabelText("Severity"), "critical");
    expect(await screen.findByText(/Northwind supplier price cache goes cold/)).toBeVisible();
    expect(screen.queryByText(/Payment webhook HMAC rejections/)).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Clear filters" }));
    expect(await screen.findByText(/Payment webhook HMAC rejections/)).toBeVisible();

    await user.selectOptions(screen.getByLabelText("Status"), "monitoring");
    expect(await screen.findByText(/Payment webhook HMAC rejections/)).toBeVisible();
    expect(screen.queryByText(/Northwind supplier price cache goes cold/)).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Clear filters" }));
    await user.selectOptions(screen.getByLabelText("Service"), "kafka-orders");
    expect(await screen.findByText(/Kafka consumer rebalance storms/)).toBeVisible();

    await user.click(screen.getByRole("button", { name: "Clear filters" }));
    await user.type(screen.getByLabelText("Search"), "Envoy");
    expect(await screen.findByText(/Envoy upstream 504 timeouts/)).toBeVisible();
    expect(screen.queryByText(/Kafka consumer rebalance storms/)).not.toBeInTheDocument();
  });

  it("supports fix progress stepper, unified timeline filter + comments, issue chat, and scheduled follow-ups", async () => {
    const { user } = renderApp("/issues/iss-101", "admin");

    expect(await screen.findByRole("heading", { name: /ISS-101: Northwind supplier price cache/ })).toBeVisible();

    // Fix progress stepper advances status to Monitoring
    const stepper = screen.getByRole("group", { name: "Issue fix stages" });
    await user.click(within(stepper).getByRole("button", { name: /Monitoring/ }));
    expect(await within(stepper).findByRole("button", { name: /Monitoring/, current: "step" })).toBeVisible();

    // Filter unified timeline to PRs only, then back to All
    const timelineFilters = screen.getByRole("group", { name: "Filter timeline events" });
    await user.click(within(timelineFilters).getByRole("button", { name: "PRs" }));
    expect(screen.getByText(/PR #418: Add Helm post-upgrade hook/)).toBeVisible();
    expect(screen.queryByText(/StalePrices fired on orders-sync/)).not.toBeInTheDocument();
    await user.click(within(timelineFilters).getByRole("button", { name: "All" }));

    // Post timeline comment
    await user.type(screen.getByLabelText("Add timeline comment"), "Ready to promote v2.14.4 after peak window.");
    await user.click(screen.getByRole("button", { name: "Post comment" }));
    expect(await screen.findByText("Ready to promote v2.14.4 after peak window.")).toBeVisible();

    // Interactive issue chat
    await user.type(screen.getByLabelText("Ask Cinipal about this issue"), "Check post-deploy metrics");
    await user.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByText(/Current status for/)).toBeVisible();

    // Scheduled follow-ups: create, toggle, delete
    await user.type(screen.getByLabelText("Schedule follow-up check"), "Confirm Redis memory < 60%");
    await user.click(screen.getByRole("button", { name: "Add follow-up" }));
    expect(await screen.findByText("Confirm Redis memory < 60%")).toBeVisible();

    const followUpSection = screen.getByRole("region", { name: "Scheduled follow-ups" });
    const newItem = screen.getByText("Confirm Redis memory < 60%").closest("li")!;
    await user.click(within(newItem).getByRole("button", { name: "Pause" }));
    expect(await within(newItem).findByRole("button", { name: "Resume" })).toBeVisible();

    await user.click(within(newItem).getByRole("button", { name: "Delete" }));
    await waitFor(() => {
      expect(within(followUpSection).queryByText("Confirm Redis memory < 60%")).not.toBeInTheDocument();
    });
  });
});
