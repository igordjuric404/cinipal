import { cleanup, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { ACCOUNTS } from "../../mocks/accounts";
import { db } from "../../mocks/db";
import { renderApp } from "../../test/render";
import { server } from "../../test/setup";

describe("Chat and Deep Investigation (M04-12 + Wave 1A)", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  it("opens chat from Investigations, escalates once on Deep Investigation, and links both ways", async () => {
    const { router, user } = renderApp("/investigations", "member");

    await user.click(await screen.findByRole("link", { name: "Open chat" }));
    expect(await screen.findByRole("heading", { name: "Chat" })).toBeVisible();

    const chatInput = screen.getByLabelText("Chat message");
    await user.type(chatInput, "orders-sync latency spiked after deploy");
    await user.click(screen.getByRole("button", { name: "Send" }));

    const conversation = screen.getByRole("region", { name: "Chat conversation" });
    expect(await within(conversation).findByText("orders-sync latency spiked after deploy")).toBeVisible();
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
    const conversation = screen.getByRole("region", { name: "Chat conversation" });
    expect(await within(conversation).findByText("Seeing 500s on payment-webhook")).toBeVisible();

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

  it("renders rich responses with Markdown tables, sparklines, citations, auto-naming, inline rename, owner toggle, and persists across reload", async () => {
    const { router, user } = renderApp("/chat", "member");

    const chatInput = await screen.findByLabelText("Chat message");
    await user.type(chatInput, "/metrics Check @orders-sync queue backlog");
    await user.click(screen.getByRole("button", { name: "Send" }));

    // Rich response includes a table, sparklines, citations, and action buttons
    expect(await screen.findByRole("table")).toBeVisible();
    expect(screen.getByLabelText("Inline metric sparklines")).toBeVisible();
    expect(screen.getAllByRole("link", { name: /\[1\]/ }).length).toBeGreaterThan(0);

    // Auto-named title from first message
    expect(screen.getByRole("heading", { name: /Check orders-sync queue backlog/i })).toBeVisible();

    // Create task and Save to knowledge actions work and link to /tasks and /knowledge
    await user.click(screen.getByRole("button", { name: "Create task" }));
    expect(await screen.findByRole("button", { name: "Task created ✓" })).toBeDisabled();
    expect(screen.getByRole("link", { name: "Open task →" })).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Save to knowledge" }));
    expect(await screen.findByRole("button", { name: "Saved to knowledge ✓" })).toBeDisabled();
    expect(screen.getByRole("link", { name: "Open in Knowledge →" })).toBeVisible();

    // Inline rename + owner toggle
    await user.click(screen.getByRole("button", { name: "Rename" }));
    const titleInput = screen.getByLabelText("Chat title");
    await user.clear(titleInput);
    await user.type(titleInput, "Queue backlog triage{Enter}");
    expect(await screen.findByRole("heading", { name: "Queue backlog triage" })).toBeVisible();

    await user.click(screen.getByRole("button", { name: "Organization" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Organization" })).toHaveAttribute("aria-pressed", "true"));

    // Simulate reload: thread & messages persist from MSW store
    const chatUrl = router.state.location.pathname;
    cleanup();
    renderApp(chatUrl, "member");
    expect(await screen.findByRole("heading", { name: "Queue backlog triage" })).toBeVisible();
    expect(await screen.findByRole("table")).toBeVisible();
  });

  it("shows / skills and @ mention autocomplete menus and inserts selected tokens", async () => {
    const { user } = renderApp("/chat", "member");

    const chatInput = (await screen.findByLabelText("Chat message")) as HTMLInputElement;
    await user.type(chatInput, "/me");
    const skillsMenu = await screen.findByRole("listbox", { name: "Skills menu" });
    await user.click(within(skillsMenu).getByRole("option", { name: /\/metrics/ }));
    expect(chatInput.value).toBe("/metrics ");

    await user.type(chatInput, "@orders");
    const mentionsMenu = await screen.findByRole("listbox", { name: "Mentions menu" });
    await user.click(within(mentionsMenu).getByRole("option", { name: /@orders-sync/ }));
    expect(chatInput.value).toBe("/metrics @orders-sync ");
  });

  it("renders interactive Mermaid diagrams and inline HTML reports in Chat", async () => {
    const { user } = renderApp("/chat", "admin");

    const chatInput = await screen.findByLabelText("Chat message");
    await user.type(chatInput, "Show architecture diagram and HTML report for orders-sync");
    await user.click(screen.getByRole("button", { name: "Send" }));

    expect(await screen.findByLabelText("Interactive diagram")).toBeVisible();
    expect(screen.getByLabelText("Inline HTML report")).toBeVisible();
    expect(screen.getByText("Production Health Snapshot")).toBeVisible();

    await user.click(screen.getByRole("button", { name: /Inspect node Checkout API/ }));
    expect(screen.getByText(/gateway → webhook/i)).toBeVisible();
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
