import { screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
import { renderApp } from "../../test/render";

describe("Home page (Wave 1A)", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  it("renders prompt composer with Default/Lightning depth mode, categorized suggestions, escalations, and guided setup", async () => {
    const { user } = renderApp("/", "admin");

    expect(await screen.findByRole("heading", { name: "What would you like to investigate?" })).toBeVisible();

    const defaultBtn = screen.getByRole("button", { name: "Default" });
    const lightningBtn = screen.getByRole("button", { name: "Lightning" });
    expect(defaultBtn).toHaveAttribute("aria-pressed", "true");
    expect(lightningBtn).toHaveAttribute("aria-pressed", "false");

    await user.click(lightningBtn);
    expect(lightningBtn).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText("Fast single-pass triage")).toBeVisible();

    // Switch suggestion category to Logs and click a suggestion to populate composer.
    await user.click(screen.getByRole("tab", { name: "Logs" }));
    await user.click(screen.getByRole("button", { name: /Consumer silence in Loki/ }));
    const input = screen.getByLabelText("Investigation prompt") as HTMLTextAreaElement;
    expect(input.value).toContain("@orders-sync");

    // Recent escalations and active investigations are shown.
    expect(await screen.findByText("OrderQueueBacklog")).toBeVisible();
    const activeSection = screen.getByRole("region", { name: "Active investigations" });
    expect(await within(activeSection).findByText("Order queue backlog keeps growing")).toBeVisible();
  });

  it("saves organization name and dismisses guided setup card", async () => {
    const { user } = renderApp("/", "admin");

    expect(await screen.findByRole("heading", { name: "Guided setup" })).toBeVisible();
    const orgInput = screen.getByLabelText("Organization name");
    await user.clear(orgInput);
    await user.type(orgInput, "Northwind Ops");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Saved")).toBeVisible();
    expect(screen.getAllByText("Northwind Ops").length).toBeGreaterThan(0);

    await user.click(screen.getByRole("button", { name: "Dismiss" }));
    await waitFor(() => {
      expect(screen.queryByRole("heading", { name: "Guided setup" })).not.toBeInTheDocument();
    });
  });

  it("routes composer submission into Chat with the prompt", async () => {
    const { router, user } = renderApp("/", "member");

    const input = await screen.findByLabelText("Investigation prompt");
    await user.type(input, "Check payment-webhook error rate");
    await user.click(screen.getByRole("button", { name: "Ask Cinipal" }));

    await waitFor(() => expect(router.state.location.pathname).toMatch(/^\/chat/));
  });
});
