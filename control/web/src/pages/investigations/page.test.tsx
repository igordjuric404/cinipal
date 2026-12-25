import { screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import { ACCOUNTS } from "../../mocks/accounts";
import { db } from "../../mocks/db";
import { renderApp } from "../../test/render";
import { server } from "../../test/setup";

describe("Investigations page", () => {
  it("shows a member only their own and Worker investigations without the All filter", async () => {
    renderApp("/investigations", "member");

    expect(await screen.findByRole("link", { name: "Stale prices for supplier northwind" })).toHaveAttribute(
      "href",
      "/investigations/inv-1006",
    );
    expect(screen.getByRole("link", { name: "Weekly check of payment callbacks" })).toHaveAttribute(
      "href",
      "/investigations/inv-1005",
    );
    expect(screen.queryByText("Order queue backlog keeps growing")).not.toBeInTheDocument();
    expect(screen.queryByText("Why did checkout slow down on Tuesday?")).not.toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "Investigation scope" })).not.toBeInTheDocument();
  });

  it("shows another member's investigation once the member has viewed it", async () => {
    db.views.add(`${ACCOUNTS.member.id}:inv-1004`);
    renderApp("/investigations", "member");

    expect(await screen.findByRole("link", { name: "Why did checkout slow down on Tuesday?" })).toHaveAttribute(
      "href",
      "/investigations/inv-1004",
    );
  });

  it("lets an admin page through all org investigations and switch to Mine", async () => {
    const { user } = renderApp("/investigations", "admin");

    expect(await screen.findByRole("link", { name: "Order queue backlog keeps growing" })).toBeVisible();
    expect(screen.getByText("Why did checkout slow down on Tuesday?")).toBeVisible();
    expect(screen.getByText("Showing 20 investigations")).toBeVisible();

    await user.click(screen.getByRole("button", { name: "Load more" }));
    expect(await screen.findByText("Showing 28 investigations")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Load more" })).not.toBeInTheDocument();

    const scopeGroup = screen.getByRole("group", { name: "Investigation scope" });
    await user.click(within(scopeGroup).getByRole("button", { name: "Mine" }));
    expect(await screen.findByText("Showing 10 investigations")).toBeVisible();
    expect(screen.queryByText("Why did checkout slow down on Tuesday?")).not.toBeInTheDocument();
  });

  it("starts a manual investigation from the Alerts tab and shows it in Investigations", async () => {
    const { user } = renderApp("/investigations", "member");

    await user.click(await screen.findByRole("tab", { name: "Alerts" }));
    const alertRow = (await screen.findByText("PaymentWebhookFailures")).closest("tr")!;
    expect(within(alertRow).getByText("Warning")).toBeVisible();
    expect(within(alertRow).getByText("Firing")).toBeVisible();

    await user.click(within(alertRow).getByRole("button", { name: "Start investigation" }));

    const statusBanner = await screen.findByRole("status");
    expect(statusBanner).toHaveTextContent("Started investigation PaymentWebhookFailures.");
    expect(await within(alertRow).findByRole("link", { name: "Open investigation" })).toBeVisible();

    await user.click(within(statusBanner).getByRole("button", { name: "View in Investigations" }));
    const newRow = (await screen.findByRole("link", { name: "PaymentWebhookFailures" })).closest("tr")!;
    expect(within(newRow).getByText("Queued")).toBeVisible();
    expect(within(newRow).getByText("Manual")).toBeVisible();
    expect(within(newRow).getByText(ACCOUNTS.member.email)).toBeVisible();
  });

  it("hides Start investigation on the Alerts tab without investigations.run", async () => {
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
    renderApp("/investigations?tab=alerts", "member");

    expect(await screen.findByText("PaymentWebhookFailures")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Start investigation" })).not.toBeInTheDocument();
  });

  it("renders empty and error states with retry", async () => {
    server.use(http.get("/api/v1/investigations", () => HttpResponse.json({ items: [], next_cursor: null })));
    renderApp("/investigations", "member");
    expect(await screen.findByText("No investigations yet")).toBeVisible();

    server.use(
      http.get("/api/v1/alerts", () => HttpResponse.json({ error: { code: "internal", message: "Alert store down" } }, { status: 500 })),
    );
    const { user } = renderApp("/investigations?tab=alerts", "member");
    const retry = await screen.findByRole("button", { name: "Try again" }, { timeout: 4000 });
    expect(screen.getByText("Alert store down")).toBeVisible();

    server.resetHandlers();
    await user.click(retry);
    expect(await screen.findByText("OrderQueueBacklog")).toBeVisible();
  });
});
