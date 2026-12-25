import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { renderApp } from "../../test/render";

describe("On-call Workspace", () => {
  it("filters escalated/auto-handled/suppressed decisions, resolves incidents, and saves pager notes", async () => {
    const { user } = renderApp("/on-call", "admin");

    expect(await screen.findByRole("heading", { name: "On-call" })).toBeVisible();
    expect(await screen.findByText("StalePrices on orders-sync (>14m price lag)")).toBeVisible();
    expect(screen.getByText("OrderQueueBacklog exceeded 1,200 messages")).toBeVisible();
    expect(screen.getByText("SyntheticProbeFlake in ap-southeast-1 POP")).toBeVisible();

    // Quick filter to Escalated
    const kpiGroup = screen.getByRole("group", { name: "Quick filter by on-call decision" });
    await user.click(within(kpiGroup).getByRole("button", { name: /Escalated/ }));
    expect(screen.getByText("StalePrices on orders-sync (>14m price lag)")).toBeVisible();
    expect(screen.queryByText("SyntheticProbeFlake in ap-southeast-1 POP")).not.toBeInTheDocument();

    // Acknowledge and add pager note on the first escalated incident
    const staleCard = screen.getByText("StalePrices on orders-sync (>14m price lag)").closest("article")!;
    await user.click(within(staleCard).getByRole("button", { name: "Acknowledge" }));
    await waitFor(() => expect(within(staleCard).getByText("Acknowledged")).toBeVisible());

    const noteInput = within(staleCard).getByLabelText(
      "Add pager note for StalePrices on orders-sync (>14m price lag)",
    );
    await user.type(noteInput, "Disabled verbose_sku_metadata flag; price lag dropping.");
    await user.click(within(staleCard).getByRole("button", { name: "Add note" }));
    expect(await within(staleCard).findByText("Disabled verbose_sku_metadata flag; price lag dropping.")).toBeVisible();

    // Resolve incident
    await user.click(within(staleCard).getByRole("button", { name: "Resolve" }));
    await waitFor(() => expect(within(staleCard).getByText("Resolved")).toBeVisible());
  });

  it("edits escalation criteria with live preview, version history, diff view, and one-click restore", async () => {
    const { user } = renderApp("/on-call?tab=criteria", "admin");

    expect(await screen.findByRole("heading", { name: "Escalation Criteria Editor" })).toBeVisible();
    expect(screen.getByText("Live Policy Preview")).toBeVisible();
    expect(screen.getByText("Version History")).toBeVisible();

    // Edit criteria and save v4
    const editor = screen.getByLabelText("Policy rules (YAML)");
    await user.type(editor, "\n# Added canary guard");
    await user.type(screen.getByLabelText("Version change summary"), "Add canary guard comment");
    await user.click(screen.getByRole("button", { name: "Save as v4" }));
    expect(await screen.findByText("Saved v4")).toBeVisible();

    // Open diff against v1
    const historyPanel = screen.getByRole("complementary", { name: "Version history" });
    const v1Row = within(historyPanel).getByText("Initial production escalation policy").closest("li")!;
    await user.click(within(v1Row).getByRole("button", { name: "Diff" }));
    expect(await screen.findByRole("region", { name: "Version diff view" })).toBeVisible();

    // One-click restore v1
    await user.click(within(v1Row).getByRole("button", { name: "Restore" }));
    expect(await screen.findByText("Restored v1 as v5")).toBeVisible();
  });

  it("configures on-call digest settings with live Slack preview and test send", async () => {
    const { user } = renderApp("/on-call?tab=digest", "admin");

    expect(await screen.findByRole("heading", { name: "On-call Digest Settings" })).toBeVisible();
    expect(screen.getByText("Slack Digest Preview")).toBeVisible();

    // Change Slack destination and toggle Open follow-up tasks
    await user.selectOptions(screen.getByLabelText("Slack destination channel"), "#sre-daily");
    await user.click(screen.getByLabelText(/Open follow-up tasks/));

    const preview = screen.getByRole("region", { name: "Slack digest preview" });
    expect(within(preview).getByText("#sre-daily")).toBeVisible();
    expect(within(preview).getByText("Open Follow-ups")).toBeVisible();

    await user.click(screen.getByRole("button", { name: "Save digest settings" }));
    expect(await screen.findByText("Digest settings saved.")).toBeVisible();

    await user.click(screen.getByRole("button", { name: "Send test digest" }));
    expect(await screen.findByText("Test digest sent to #sre-daily.")).toBeVisible();
  });
});
