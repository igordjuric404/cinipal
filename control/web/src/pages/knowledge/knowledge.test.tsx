import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import { ApiError } from "../../api/client";
import { listKnowledgeFiles, setKnowledgeSource } from "../../api/knowledge";
import { ACCOUNTS, signInAs, toMe } from "../../mocks/accounts";
import { db } from "../../mocks/db";
import { renderApp } from "../../test/render";
import { server } from "../../test/setup";
import { knowledgeRights } from "./page";

const statusOf = (call: Promise<unknown>) =>
  call.then(
    () => 200,
    (error: ApiError) => error.status,
  );

describe("knowledgeRights (M04-08)", () => {
  it("returns write for a Member, admin for an Admin, and none without permissions", () => {
    expect(knowledgeRights(toMe(ACCOUNTS.member))).toBe("write");
    expect(knowledgeRights(toMe(ACCOUNTS.admin))).toBe("admin");
    expect(knowledgeRights({ role: null, permissions: [] })).toBe("none");
    expect(knowledgeRights({ role: null, permissions: ["knowledge.read"] })).toBe("read");
  });
});

describe("Knowledge page (M04-08 + Wave 1C parity)", () => {
  it("is accessible to a Member with Write rights and opens on the Wiki tab", async () => {
    renderApp("/knowledge", "member");
    expect(await screen.findByRole("heading", { name: "Knowledge" })).toBeVisible();
    expect(screen.getByText("Knowledge rights: Write")).toBeVisible();

    const tabs = screen.getAllByRole("tab");
    expect(tabs.map((tab) => tab.textContent)).toEqual([
      "Wiki",
      "Memories",
      "Uploaded docs",
      "Skills",
      "Files",
      "Guidance",
      "Proposals",
      "World Model",
      "Sources",
    ]);
    expect(tabs[0]).toHaveAttribute("aria-selected", "true");
    expect(await screen.findByLabelText("Wiki")).toBeVisible();
    expect((await screen.findAllByLabelText("1 pending")).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByRole("heading", { name: "Request a postmortem" })).toBeVisible();

    const nav = within(screen.getByRole("navigation", { name: "Main" }));
    expect(nav.getByRole("link", { name: "Knowledge" })).toBeVisible();
  });

  it("shows Admin rights to an Admin", async () => {
    renderApp("/knowledge", "admin");
    expect(await screen.findByRole("heading", { name: "Knowledge" })).toBeVisible();
    expect(screen.getByText("Knowledge rights: Admin")).toBeVisible();
  });

  it("hides Knowledge and blocks /knowledge when the user lacks knowledge.read", async () => {
    server.use(
      http.get("/auth/me", () =>
        HttpResponse.json({
          ...toMe(ACCOUNTS.member),
          role: null,
          permissions: [],
        }),
      ),
    );
    renderApp("/knowledge", "member");
    expect(await screen.findByText("You do not have access to this page")).toBeVisible();
    const nav = within(screen.getByRole("navigation", { name: "Main" }));
    expect(nav.queryByRole("link", { name: "Knowledge" })).not.toBeInTheDocument();
  });

  it("lists knowledge files, filters via folder tree/kind/search, edits markdown, creates, uploads .md, and links alert rules", async () => {
    const { user } = renderApp("/knowledge?tab=files", "member");
    const table = await screen.findByRole("table");
    expect(within(table).getAllByRole("row").slice(1)).toHaveLength(db.files.length);

    // Filter by folder tree
    const tree = screen.getByLabelText("Folder tree");
    await user.click(within(tree).getByRole("button", { name: /runbooks\// }));
    await waitFor(() => {
      const rows = within(screen.getByRole("table")).getAllByRole("row").slice(1);
      expect(rows).toHaveLength(2);
    });
    await user.click(screen.getByRole("button", { name: "Clear filters" }));

    // Filter by kind and search
    await user.selectOptions(screen.getByLabelText("Filter by kind"), "runbook");
    await waitFor(() => {
      const rows = within(screen.getByRole("table")).getAllByRole("row").slice(1);
      expect(rows).toHaveLength(2);
    });

    await user.type(screen.getByLabelText("Search knowledge files"), "signing");
    await waitFor(() => {
      const rows = within(screen.getByRole("table")).getAllByRole("row").slice(1);
      expect(rows).toHaveLength(1);
      expect(within(rows[0]!).getByText("runbooks/webhook-signing-key.md")).toBeVisible();
    });

    await user.clear(screen.getByLabelText("Search knowledge files"));
    await user.type(screen.getByLabelText("Search knowledge files"), "no-such-file");
    expect(await screen.findByText("No matching knowledge files")).toBeVisible();

    await user.click(screen.getByRole("button", { name: "Clear filters" }));
    await waitFor(() => {
      const rows = within(screen.getByRole("table")).getAllByRole("row").slice(1);
      expect(rows).toHaveLength(db.files.length);
    });

    // Click document to open Markdown viewer, link alert rule, and edit in-place
    await user.click(screen.getByRole("button", { name: "Stale prices on orders-sync" }));
    const docPanel = await screen.findByLabelText("Document viewer and editor");
    expect(within(docPanel).getByText(/Check recent deploys/)).toBeVisible();

    const backlogRuleBtn = within(docPanel).getByRole("button", { name: /\+ OrderQueueBacklog/ });
    await user.click(backlogRuleBtn);
    await waitFor(() =>
      expect(within(docPanel).getByRole("button", { name: /✓ OrderQueueBacklog/ })).toHaveAttribute(
        "aria-pressed",
        "true",
      ),
    );

    await user.click(within(docPanel).getByRole("button", { name: "Edit document" }));
    const mdArea = within(docPanel).getByLabelText("Edit document markdown");
    await user.clear(mdArea);
    await user.type(mdArea, "# Updated Runbook\n\nVerify cache warm-up job first.");
    await user.click(within(docPanel).getByRole("button", { name: "Save changes" }));
    expect(await within(docPanel).findByText("Verify cache warm-up job first.")).toBeVisible();

    // Create new document
    await user.click(screen.getByRole("button", { name: "New document" }));
    await user.type(screen.getByLabelText("Document title"), "Queue backlog recovery");
    const pathInput = screen.getByLabelText("Document path");
    await user.clear(pathInput);
    await user.type(pathInput, "runbooks/queue-backlog.md");
    await user.click(screen.getByRole("button", { name: "Create document" }));
    expect(await screen.findByText("Created runbooks/queue-backlog.md")).toBeVisible();

    // Upload a .md file
    const uploadInput = screen.getByLabelText("Upload markdown file");
    const mdFile = new File(["# Uploaded Guide\n\nCheck Redis latency."], "redis-guide.md", {
      type: "text/markdown",
    });
    await user.upload(uploadInput, mdFile);
    expect(await screen.findByText("Created runbooks/redis-guide.md")).toBeVisible();
  });

  it("supports Cinipal.md editing, AI-suggested inline diffs, and Dashboard guidance", async () => {
    const { user } = renderApp("/knowledge?tab=guidance", "member");
    expect(await screen.findByRole("heading", { name: "Cinipal.md" })).toBeVisible();
    expect(screen.getByText("Prioritize cache warm-up check after orders-sync deploys")).toBeVisible();

    // Accept an AI-suggested inline diff
    const acceptButtons = screen.getAllByRole("button", { name: "Accept diff" });
    await user.click(acceptButtons[0]!);
    await waitFor(() =>
      expect(
        screen.getAllByText(/On StalePrices alerts within 30m of a deploy|inspect.*cache warm-up logs/).length,
      ).toBeGreaterThan(0),
    );

    // Edit Cinipal.md directly
    await user.click(screen.getByRole("button", { name: "Edit Cinipal.md" }));
    const textarea = screen.getByLabelText("Edit Cinipal.md content");
    await user.type(textarea, "\n- Always attach Grafana snapshot links.");
    await user.click(screen.getByRole("button", { name: "Save Cinipal.md" }));
    expect(await screen.findByText("Saved Cinipal.md")).toBeVisible();

    // Add a Grafana/Datadog dashboard -> generated summary -> edit
    await user.click(screen.getByRole("button", { name: "Add dashboard" }));
    await user.type(screen.getByLabelText("Dashboard name"), "Checkout API Latency");
    await user.selectOptions(screen.getByLabelText("Dashboard provider"), "datadog");
    await user.type(screen.getByLabelText("Dashboard URL"), "https://app.datadoghq.com/dashboard/chk-1");
    await user.click(screen.getByRole("button", { name: "Add & generate summary" }));

    expect(await screen.findByText("Checkout API Latency")).toBeVisible();
    expect(screen.getByText(/Auto-generated Datadog guidance/)).toBeVisible();

    const editSummaryButtons = screen.getAllByRole("button", { name: "Edit summary" });
    await user.click(editSummaryButtons[0]!);
    const summaryInput = screen.getByLabelText("Edit summary for Checkout API Latency");
    await user.clear(summaryInput);
    await user.type(summaryInput, "Check p99 checkout latency and Redis hit ratio first.");
    await user.click(screen.getByRole("button", { name: "Save summary" }));
    expect(
      await screen.findByText("Check p99 checkout latency and Redis hit ratio first.", { selector: "p" }),
    ).toBeVisible();
  });

  it("shows unified and side-by-side diffs on proposals and lets a Member approve (REQ-KNW-094)", async () => {
    const { user } = renderApp("/knowledge?tab=proposals", "member");
    expect(await screen.findByText(db.proposals[0]!.text)).toBeVisible();
    expect(screen.getByRole("link", { name: "inv-1006" })).toHaveAttribute("href", "/investigations/inv-1006");
    expect(screen.getByLabelText("Unified diff for runbooks/stale-prices.md")).toBeVisible();

    // Switch to Side-by-side diff
    const splitButtons = screen.getAllByRole("button", { name: "Side-by-side" });
    await user.click(splitButtons[0]!);
    expect(screen.getByLabelText("Side-by-side diff for runbooks/stale-prices.md")).toBeVisible();

    await user.click(screen.getByRole("button", { name: "Approve" }));

    await waitFor(() => {
      expect(db.proposals[0]?.status).toBe("approved");
      expect(db.proposals[0]?.reviewed_by).toEqual({
        id: ACCOUNTS.member.id,
        email: ACCOUNTS.member.email,
      });
    });

    const panel = within(screen.getByRole("tabpanel"));
    expect(await panel.findByText(ACCOUNTS.member.email)).toBeVisible();
    expect(panel.getByText(ACCOUNTS.member.id)).toBeVisible();
    expect(panel.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
  });

  it("lets a Member reject a memory proposal and surfaces review errors without faking success", async () => {
    server.use(
      http.post("/api/v1/knowledge/proposals/:id/:decision", () =>
        HttpResponse.json({ error: { code: "internal", message: "Review failed." } }, { status: 500 }),
      ),
    );
    const { user } = renderApp("/knowledge?tab=proposals", "member");
    await screen.findByText(db.proposals[0]!.text);

    await user.click(screen.getByRole("button", { name: "Reject" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Review failed.");
    expect(db.proposals[0]?.status).toBe("pending");

    server.resetHandlers();
    await user.click(screen.getByRole("button", { name: "Reject" }));
    await waitFor(() => expect(db.proposals[0]?.status).toBe("rejected"));
    expect(db.proposals[0]?.reviewed_by?.id).toBe(ACCOUNTS.member.id);
  });

  it("renders Production World Model Wiki with topology map, Auto-created chip, comments, and Quote in comment", async () => {
    const { user } = renderApp("/knowledge?tab=world", "member");
    expect(await screen.findByText("Service Dependency Topology Map")).toBeVisible();
    expect(screen.getByText("+1 added")).toBeVisible();
    expect(screen.getByText("~4 updated")).toBeVisible();
    expect(screen.getAllByText("Auto-created").length).toBeGreaterThanOrEqual(2);

    // Click another service node in the SVG topology map
    await user.click(screen.getByRole("button", { name: "Inspect service payment-webhook" }));
    const wikiArticle = await screen.findByLabelText("Wiki page for payment-webhook");
    expect(within(wikiArticle).getAllByRole("heading", { name: "payment-webhook" })[0]).toBeVisible();

    // Simulate inline text selection -> "Quote in comment"
    const docBody = within(wikiArticle).getByText(/Verifies HMAC-SHA256 signatures/);
    const origGetSelection = window.getSelection;
    window.getSelection = () =>
      ({
        isCollapsed: false,
        anchorNode: docBody,
        focusNode: docBody,
        toString: () => "Verifies HMAC-SHA256 signatures using the active signing key",
        removeAllRanges: () => {},
      }) as unknown as Selection;
    try {
      fireEvent.mouseUp(docBody);
      const quoteBtn = await screen.findByRole("button", { name: "Quote in comment" });
      await user.click(quoteBtn);
    } finally {
      window.getSelection = origGetSelection;
    }

    expect(await screen.findByLabelText("Wiki page comments")).toBeVisible();
    expect(screen.getByText("Verifies HMAC-SHA256 signatures using the active signing key")).toBeVisible();
    await user.type(screen.getByLabelText("Wiki comment body"), "Key rotation now runs via Vault agent.");
    await user.click(screen.getByRole("button", { name: "Post comment" }));
    expect(await screen.findByText("Key rotation now runs via Vault agent.")).toBeVisible();
  });

  it("renders the Skills page with the + Add menu, description limit, and invocation counts", async () => {
    const { user } = renderApp("/knowledge/skills", "member");
    expect(await screen.findByRole("heading", { name: "Skills (3)" })).toBeVisible();
    expect(screen.getByText("price-cache-staleness-triage")).toBeVisible();
    expect(screen.getByText("34")).toBeVisible();

    await user.click(screen.getByRole("button", { name: "+ Add" }));
    const menu = screen.getByRole("menu", { name: "Add skill" });
    expect(within(menu).getByRole("menuitem", { name: "Import from template" })).toBeVisible();
    expect(within(menu).getByRole("menuitem", { name: "Import from GitHub" })).toBeVisible();
    expect(within(menu).getByRole("menuitem", { name: "New Skill" })).toBeVisible();

    await user.click(within(menu).getByRole("menuitem", { name: "Import from template" }));
    await user.click(screen.getByRole("button", { name: "Import deployment-monitoring" }));
    expect(await screen.findByText('Imported template "deployment-monitoring"')).toBeVisible();

    await user.click(screen.getByRole("button", { name: "+ Add" }));
    await user.click(screen.getByRole("menuitem", { name: "New Skill" }));
    expect(screen.getByText(/Describe when to use it, not what it contains/)).toBeVisible();
    const description = screen.getByLabelText("Skill description");
    await user.click(description);
    await user.paste("x".repeat(1024));
    expect(description).toHaveValue("x".repeat(1024));
    await user.paste("y");
    expect(description).toHaveValue("x".repeat(1024));
    expect(screen.getByText("Descriptions are limited to 1024 characters")).toBeVisible();

    await user.type(screen.getByLabelText("Skill name"), "envoy-503-triage");
    await user.clear(description);
    await user.type(description, "When Envoy returns 503.");
    await user.click(screen.getByRole("button", { name: "Save skill" }));
    expect(await screen.findByText('Saved skill "envoy-503-triage"')).toBeVisible();

    await user.click(screen.getByRole("button", { name: "+ Add" }));
    await user.click(screen.getByRole("menuitem", { name: "New Skill" }));
    await user.type(screen.getByLabelText("Skill name"), "price-cache-staleness-triage");
    await user.type(screen.getByLabelText("Skill description"), "When prices go stale.");
    await user.click(screen.getByRole("button", { name: "Save skill" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "the skill name price-cache-staleness-triage is already taken",
    );
  });

  it("lets an Admin toggle org-wide external sources, filter folders, sync now, and view sync error details", async () => {
    const { user } = renderApp("/knowledge?tab=sources", "admin");
    const notionSwitch = await screen.findByRole("switch", { name: "Notion enabled" });
    expect(notionSwitch).toHaveAttribute("aria-checked", "false");
    expect(screen.getByText("GitHub")).toBeVisible();
    expect(screen.getByText(/NOTION_403_FORBIDDEN/)).toBeVisible();

    await user.click(notionSwitch);
    await waitFor(() => expect(notionSwitch).toHaveAttribute("aria-checked", "true"));
    expect(await screen.findByText("Saved")).toBeVisible();
    expect(db.sources.find((source) => source.id === "src-2")?.enabled).toBe(true);

    // Toggle a folder filter and run manual Sync now
    const folderBtn = screen.getByRole("button", { name: "GitHub folder deploy/" });
    await user.click(folderBtn);
    await waitFor(() => expect(folderBtn).toHaveAttribute("aria-pressed", "true"));

    const syncButtons = screen.getAllByRole("button", { name: "Sync now" });
    await user.click(syncButtons[1]!);
    await waitFor(() => expect(screen.queryByText(/NOTION_403_FORBIDDEN/)).not.toBeInTheDocument());

    server.use(
      http.put("/api/v1/knowledge/sources/:id", () =>
        HttpResponse.json({ error: { code: "internal", message: "Could not save source." } }, { status: 500 }),
      ),
    );
    await user.click(notionSwitch);
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not save source.");
    expect(notionSwitch).toHaveAttribute("aria-checked", "true");
  });

  it("shows external sources read-only to a Member and returns 403 on write", async () => {
    renderApp("/knowledge?tab=sources", "member");
    expect(await screen.findByText("Confluence")).toBeVisible();
    expect(screen.getByText("Notion")).toBeVisible();
    expect(screen.getByText("GitHub")).toBeVisible();
    expect(screen.getByText(/Only an organization admin can change this list/)).toBeVisible();
    expect(screen.queryByRole("switch")).not.toBeInTheDocument();

    signInAs("member");
    expect(await statusOf(listKnowledgeFiles())).toBe(200);
    expect(await statusOf(setKnowledgeSource("src-2", true))).toBe(403);
  });

  it("shows error notice with retry and empty state on the Files tab", async () => {
    server.use(
      http.get("/api/v1/knowledge/files", () =>
        HttpResponse.json({ error: { code: "internal", message: "Knowledge store unavailable." } }, { status: 500 }),
      ),
    );
    const { user } = renderApp("/knowledge?tab=files", "member");
    const retry = await screen.findByRole("button", { name: "Try again" }, { timeout: 4000 });
    expect(screen.getByRole("alert")).toHaveTextContent("Knowledge store unavailable.");

    server.use(http.get("/api/v1/knowledge/files", () => HttpResponse.json({ items: [], next_cursor: null })));
    await user.click(retry);
    expect(await screen.findByText("No knowledge files yet")).toBeVisible();
  });

  it("creates a postmortem draft from a description and keeps it proposed after an edit", async () => {
    const { user } = renderApp("/knowledge", "member");
    expect(await screen.findByRole("heading", { name: "Request a postmortem" })).toBeVisible();
    await user.type(screen.getByLabelText("Postmortem description"), "Checkout showed stale prices.");
    await user.click(screen.getByRole("button", { name: "Create draft" }));
    expect(await screen.findByText(/is proposed, version 1/)).toBeVisible();
    await user.type(screen.getByLabelText("Postmortem edit instruction"), "Explain the Timeline");
    await user.click(screen.getByRole("button", { name: "Save edit as draft" }));
    expect(await screen.findByText(/is proposed, version 2/)).toBeVisible();
  });

  it("lets a Member approve a pending memory and shows the related investigation link", async () => {
    const { user } = renderApp("/knowledge?tab=memories", "member");
    expect(await screen.findByLabelText("Memories")).toBeVisible();
    expect(await screen.findByRole("link", { name: "inv-1002" })).toHaveAttribute("href", "/investigations/inv-1002");
    await user.click(screen.getAllByRole("button", { name: "Approve" })[0]!);
    await waitFor(() => expect(db.proposals[0]?.status).toBe("approved"));
    expect(await screen.findByRole("link", { name: "inv-1006" })).toHaveAttribute("href", "/investigations/inv-1006");
  });
});
