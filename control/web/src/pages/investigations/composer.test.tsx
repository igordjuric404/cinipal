import { screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import { ACCOUNTS } from "../../mocks/accounts";
import { db } from "../../mocks/db";
import { renderApp } from "../../test/render";
import { server } from "../../test/setup";

describe("Investigation composer (M04-12)", () => {
  it("extracts entities and an explicit time window from a pasted Grafana alert for confirmation", async () => {
    const { router, user } = renderApp("/investigations", "member");

    const input = await screen.findByLabelText("Question or pasted incident");
    await user.click(input);
    await user.paste(
      '[FIRING:1] Alertname: StalePrices service=orders-sync environment=production last 20 min "cache miss"',
    );
    await user.click(screen.getByRole("button", { name: "Extract & review" }));

    expect(await screen.findByRole("heading", { name: "Review extracted details" })).toBeVisible();
    expect(screen.getByLabelText("Service")).toHaveValue("orders-sync");
    expect(screen.getByLabelText("Environment")).toHaveValue("production");
    expect(screen.getByLabelText("Alert name")).toHaveValue("StalePrices");
    expect(screen.getByText("cache miss")).toBeVisible();
    expect(screen.getByText("Explicit")).toBeVisible();

    const beforeCount = db.investigations.length;
    await user.click(screen.getByRole("button", { name: "Confirm & start" }));

    await waitFor(() => expect(router.state.location.pathname).toMatch(/^\/investigations\/inv-/));
    expect(db.investigations).toHaveLength(beforeCount + 1);
    expect(db.investigations[0]).toMatchObject({
      source: "manual",
      service: "orders-sync",
      started_by: { id: ACCOUNTS.member.id },
    });
  });

  it("assigns an inferred default window when no time phrase is present and lets the user edit fields", async () => {
    const { router, user } = renderApp("/investigations", "member");

    const input = await screen.findByLabelText("Question or pasted incident");
    await user.type(input, "Why are payment callbacks failing?");
    await user.click(screen.getByRole("button", { name: "Extract & review" }));

    expect(await screen.findByText("Inferred")).toBeVisible();
    const serviceInput = screen.getByLabelText("Service");
    expect(serviceInput).toHaveValue("");
    await user.type(serviceInput, "payment-webhook");

    await user.click(screen.getByRole("button", { name: "Confirm & start" }));

    await waitFor(() => expect(router.state.location.pathname).toMatch(/^\/investigations\/inv-/));
    expect(db.investigations[0]).toMatchObject({
      title: "Why are payment callbacks failing?",
      source: "manual",
      service: "payment-webhook",
    });
  });

  it("rejects a window whose end is before start with 422 and displays the error", async () => {
    const { user } = renderApp("/investigations", "member");

    await user.type(await screen.findByLabelText("Question or pasted incident"), "Check orders-sync");
    await user.click(screen.getByRole("button", { name: "Extract & review" }));

    const startInput = await screen.findByLabelText("Window start");
    const endInput = screen.getByLabelText("Window end");

    await user.clear(startInput);
    await user.type(startInput, "2026-12-25T12:00:00.000Z");
    await user.clear(endInput);
    await user.type(endInput, "2026-12-25T11:00:00.000Z");

    const beforeCount = db.investigations.length;
    await user.click(screen.getByRole("button", { name: "Confirm & start" }));

    expect(await screen.findByText("The time window ends before it starts.")).toBeVisible();
    expect(db.investigations).toHaveLength(beforeCount);
  });

  it("starts only one investigation on rapid double-click of Confirm & start", async () => {
    const { router, user } = renderApp("/investigations", "member");

    await user.type(await screen.findByLabelText("Question or pasted incident"), "Slow orders-sync in staging");
    await user.click(screen.getByRole("button", { name: "Extract & review" }));

    const confirmBtn = await screen.findByRole("button", { name: "Confirm & start" });
    const beforeCount = db.investigations.length;
    await user.dblClick(confirmBtn);

    await waitFor(() => expect(router.state.location.pathname).toMatch(/^\/investigations\/inv-/));
    expect(db.investigations).toHaveLength(beforeCount + 1);
  });

  it("disables the composer when the user lacks investigations.run", async () => {
    server.use(
      http.get("/auth/me", () =>
        HttpResponse.json({
          user: { id: ACCOUNTS.member.id, email: ACCOUNTS.member.email },
          org_id: "00000000-0000-4000-8000-000000000001",
          role: "member",
          permissions: ["investigations.read_own"],
          expires_at: new Date(Date.now() + 30 * 60_000).toISOString(),
        }),
      ),
    );
    renderApp("/investigations", "member");

    const input = await screen.findByLabelText("Question or pasted incident");
    expect(input).toBeDisabled();
    expect(screen.getByRole("button", { name: "Extract & review" })).toBeDisabled();
    expect(screen.getByText("You do not have permission to start an investigation.")).toBeVisible();
  });
});
