import { screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import { ACCOUNTS } from "../../mocks/accounts";
import { db } from "../../mocks/db";
import { renderApp } from "../../test/render";
import { server } from "../../test/setup";

describe("Chat and Deep Investigation (M04-12)", () => {
  it("opens chat from Investigations, escalates once on Deep Investigation, and links both ways", async () => {
    const { router, user } = renderApp("/investigations", "member");

    await user.click(await screen.findByRole("link", { name: "Open chat" }));
    expect(await screen.findByRole("heading", { name: "Chat" })).toBeVisible();

    const chatInput = screen.getByLabelText("Chat message");
    await user.type(chatInput, "orders-sync latency spiked after deploy");
    await user.click(screen.getByRole("button", { name: "Send" }));

    expect(await screen.findByText("orders-sync latency spiked after deploy")).toBeVisible();
    await waitFor(() => expect(router.state.location.pathname).toMatch(/^\/chat\/chat-/));

    const beforeCount = db.investigations.length;
    const deepBtn = screen.getByRole("button", { name: "Deep Investigation" });
    await user.click(deepBtn);

    const banner = await screen.findByRole("status");
    const invId = db.investigations[0]!.id;
    expect(banner).toHaveTextContent(invId);
    expect(db.investigations).toHaveLength(beforeCount + 1);
    expect(db.chats[0]?.escalated_investigation_id).toBe(invId);

    // Pressing Deep Investigation a second time must not create a second investigation.
    await user.click(deepBtn);
    expect(await screen.findByText("This chat is already escalated to an investigation.")).toBeVisible();
    expect(db.investigations).toHaveLength(beforeCount + 1);

    // Bidirectional link: open investigation and navigate back to chat.
    await user.click(screen.getByRole("link", { name: "Open investigation" }));
    await waitFor(() => expect(router.state.location.pathname).toBe(`/investigations/${invId}`));
    const backToChat = await screen.findByRole("link", { name: "← Back to chat" });
    expect(backToChat).toHaveAttribute("href", `/chat/${db.chats[0]!.id}`);
  });

  it("escalates on /rca and links to the existing investigation without creating another on repeat /rca", async () => {
    const { user } = renderApp("/chat", "member");

    const chatInput = await screen.findByLabelText("Chat message");
    await user.type(chatInput, "Seeing 500s on payment-webhook");
    await user.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByText("Seeing 500s on payment-webhook")).toBeVisible();

    const beforeCount = db.investigations.length;
    await user.type(chatInput, "/rca");
    await user.click(screen.getByRole("button", { name: "Send" }));

    const banner = await screen.findByRole("status");
    const invId = db.investigations[0]!.id;
    expect(banner).toHaveTextContent(invId);
    expect(db.investigations).toHaveLength(beforeCount + 1);
    expect(db.chats[0]?.escalated_investigation_id).toBe(invId);

    // Repeat /rca in the already escalated chat creates no new investigation.
    await user.type(chatInput, "/rca");
    await user.click(screen.getByRole("button", { name: "Send" }));

    expect(await screen.findByText("This chat is already escalated to an investigation.")).toBeVisible();
    expect(db.investigations).toHaveLength(beforeCount + 1);
  });

  it("disables chat and Deep Investigation when the user lacks investigations.run", async () => {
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
    renderApp("/chat", "member");

    expect(await screen.findByRole("heading", { name: "Chat" })).toBeVisible();
    expect(screen.getByRole("button", { name: "Deep Investigation" })).toBeDisabled();
    expect(screen.getByLabelText("Chat message")).toBeDisabled();
    expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
    expect(screen.getByText("You do not have permission to start a chat or Deep Investigation.")).toBeVisible();
  });
});
