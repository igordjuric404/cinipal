import { screen, waitFor, within } from "@testing-library/react";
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

describe("Knowledge page (M04-08)", () => {
  it("is accessible to a Member with Write rights and shows all three tabs", async () => {
    renderApp("/knowledge", "member");
    expect(await screen.findByRole("heading", { name: "Knowledge" })).toBeVisible();
    expect(screen.getByText("Knowledge rights: Write")).toBeVisible();

    const tabs = screen.getAllByRole("tab");
    expect(tabs.map((tab) => tab.textContent)).toEqual(["Files", "Proposals", "Sources"]);
    expect(tabs[0]).toHaveAttribute("aria-selected", "true");
    expect(await screen.findByLabelText("1 pending")).toBeVisible();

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

  it("lists knowledge files and filters by kind and search query", async () => {
    const { user } = renderApp("/knowledge", "member");
    const table = await screen.findByRole("table");
    expect(within(table).getAllByRole("row").slice(1)).toHaveLength(db.files.length);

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
  });

  it("lets a Member approve a memory proposal and records their user id (REQ-KNW-094)", async () => {
    const { user } = renderApp("/knowledge?tab=proposals", "member");
    expect(await screen.findByText(db.proposals[0]!.text)).toBeVisible();
    expect(screen.getByRole("link", { name: "inv-1006" })).toHaveAttribute("href", "/investigations/inv-1006");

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

  it("lets an Admin toggle org-wide external sources and refuses a Member with 403", async () => {
    const { user } = renderApp("/knowledge?tab=sources", "admin");
    const notionSwitch = await screen.findByRole("switch", { name: "Notion enabled" });
    expect(notionSwitch).toHaveAttribute("aria-checked", "false");

    await user.click(notionSwitch);
    await waitFor(() => expect(notionSwitch).toHaveAttribute("aria-checked", "true"));
    expect(await screen.findByText("Saved")).toBeVisible();
    expect(db.sources.find((source) => source.id === "src-2")?.enabled).toBe(true);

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
    const { user } = renderApp("/knowledge", "member");
    const retry = await screen.findByRole("button", { name: "Try again" }, { timeout: 4000 });
    expect(screen.getByRole("alert")).toHaveTextContent("Knowledge store unavailable.");

    server.use(http.get("/api/v1/knowledge/files", () => HttpResponse.json({ items: [], next_cursor: null })));
    await user.click(retry);
    expect(await screen.findByText("No knowledge files yet")).toBeVisible();
  });
});
