import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { renderApp } from "../../test/render";

describe("approval deep link", () => {
  it("lets a signed-in member approve the linked request", async () => {
    const { user } = renderApp("/approve/prop-1", "member");

    expect(await screen.findByRole("heading", { name: "restart_worker_pool" })).toBeVisible();
    expect(screen.getByText('{"pool":"orders-main"}')).toBeVisible();
    expect(screen.getByText("Workers are stalled.")).toBeVisible();

    await user.click(screen.getByRole("button", { name: "Approve" }));
    expect(await screen.findByText("Request approved.")).toBeVisible();
  });

  it("sends a signed-out visitor through sign-in with a return to the same deep link", async () => {
    const { router } = renderApp("/approve/prop-1");

    const link = await screen.findByRole("link", { name: "Continue with single sign-on" });
    expect(router.state.location.pathname).toBe("/sign-in");
    expect(link).toHaveAttribute("href", "/mock/identity-provider?return_to=%2Fapprove%2Fprop-1");
  });

  it("explains when the linked request is no longer pending", async () => {
    renderApp("/approve/not-there", "admin");

    expect(await screen.findByText("This approval request is not pending")).toBeVisible();
    expect(screen.getByRole("link", { name: "Open approvals" })).toHaveAttribute("href", "/actions?tab=approvals");
  });
});
