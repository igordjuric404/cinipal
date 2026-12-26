import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
import { ApiError } from "../../api/client";
import { signInAs } from "../../mocks/accounts";
import { resetTools } from "../../mocks/handlers/tools";
import { renderApp } from "../../test/render";
import { setToolPermission } from "./api";

const group = (name: string) => within(screen.getByRole("group", { name: `Permission for ${name}` }));

describe("Tool permissions page (M03-10)", () => {
  beforeEach(resetTools);

  it("shows value, default and task override, and needs review plus name and reason for Always allow", async () => {
    renderApp("/tools", "admin");
    const table = await screen.findByRole("table", { name: "Tool permissions" });
    expect(within(table).getByText("C0INC42: Blocked")).toBeVisible();
    const always = () => group("restart_consumer").getByRole("button", { name: "Always allow" });
    expect(always()).toBeDisabled();
    expect(always()).toHaveAttribute("title", "An admin must review this action first");

    fireEvent.click(screen.getByRole("button", { name: "Mark restart_consumer as reviewed" }));
    await waitFor(() => expect(always()).toBeEnabled());
    fireEvent.click(always());
    const confirm = screen.getByRole("button", { name: "Confirm Always allow" });
    fireEvent.change(screen.getByRole("textbox", { name: "Tool name" }), { target: { value: "restart_consumer" } });
    expect(confirm).toBeDisabled();
    fireEvent.change(screen.getByRole("textbox", { name: "Reason" }), { target: { value: "safe to repeat" } });
    fireEvent.click(confirm);
    await waitFor(() => expect(always()).toHaveAttribute("aria-pressed", "true"));
    expect(screen.getByText("Reason: safe to repeat")).toBeVisible();
  });

  it("greys out every option for a member with the reason, and the API refuses a change", async () => {
    renderApp("/tools", "member");
    await screen.findByRole("table", { name: "Tool permissions" });
    for (const button of group("cinipal-logs").getAllByRole("button")) {
      expect(button).toBeDisabled();
      expect(button).toHaveAttribute("title", "Needs an admin role");
    }
    signInAs("member");
    await expect(setToolPermission("tool-cinipal-logs", { permission: "blocked" })).rejects.toThrow(ApiError);
  });
});
