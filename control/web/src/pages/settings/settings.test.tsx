import { cleanup, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import { ApiError } from "../../api/client";
import { getOrgUsage } from "../../api/settings";
import { ACCOUNTS, signInAs, toMe } from "../../mocks/accounts";
import { db } from "../../mocks/db";
import { renderApp } from "../../test/render";
import { server } from "../../test/setup";
import { visibleSections } from "./sections";
import { formatDateTime } from "./time";

const statusOf = (call: Promise<unknown>) =>
  call.then(
    () => 200,
    (error: ApiError) => error.status,
  );

describe("Settings page (M04-14)", () => {
  it("computes section visibility per role on the nav model", () => {
    expect(visibleSections(toMe(ACCOUNTS.admin)).map((s) => s.label)).toEqual([
      "Personalization",
      "Channel management",
      "Actions",
      "Usage and limits",
      "Account management",
      "Infrastructure (Connectors)",
      "API keys",
      "MCP",
    ]);

    expect(visibleSections(toMe(ACCOUNTS.member)).map((s) => s.label)).toEqual([
      "Personalization",
      "Usage and limits",
      "Account management",
      "API keys",
      "MCP",
    ]);
  });

  it("renders all 8 sections for an admin and links Actions and Connectors", async () => {
    const { user } = renderApp("/settings", "admin");
    expect(await screen.findByRole("heading", { name: "Settings" })).toBeVisible();

    const nav = within(screen.getByRole("navigation", { name: "Settings sections" }));
    const links = nav.getAllByRole("link");
    expect(links.map((link) => link.textContent)).toEqual([
      "Personalization",
      "Channel management",
      "Actions",
      "Usage and limits",
      "Account management",
      "Infrastructure (Connectors)",
      "API keys",
      "MCP",
    ]);

    await user.click(nav.getByRole("link", { name: "Actions" }));
    expect(await screen.findByRole("link", { name: "Open Actions" })).toHaveAttribute("href", "/actions");

    await user.click(nav.getByRole("link", { name: "Infrastructure (Connectors)" }));
    expect(await screen.findByRole("link", { name: "Open Integrations" })).toHaveAttribute("href", "/integrations");

    await user.click(nav.getByRole("link", { name: "Channel management" }));
    expect(await screen.findByRole("heading", { name: "Channel management" })).toBeVisible();
  });

  it("hides admin-only sections from a member and blocks direct section URLs", async () => {
    renderApp("/settings/channels", "member");
    expect(await screen.findByText("You do not have access to this section")).toBeVisible();

    const nav = within(screen.getByRole("navigation", { name: "Settings sections" }));
    expect(nav.queryByRole("link", { name: "Channel management" })).not.toBeInTheDocument();
    expect(nav.queryByRole("link", { name: "Actions" })).not.toBeInTheDocument();
    expect(nav.queryByRole("link", { name: "Infrastructure (Connectors)" })).not.toBeInTheDocument();

    cleanup();
    renderApp("/settings/connectors", "member");
    expect(await screen.findByText("You do not have access to this section")).toBeVisible();

    cleanup();
    renderApp("/settings/actions", "member");
    expect(await screen.findByText("You do not have access to this section")).toBeVisible();
  });

  it("shows a member only their own metered usage and refuses /api/v1/usage with 403", async () => {
    renderApp("/settings/usage", "member");
    const userTable = await screen.findByRole("table", { name: "Usage by user" });
    const rows = within(userTable).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(1);
    expect(within(rows[0]!).getByText(ACCOUNTS.member.email)).toBeVisible();
    expect(within(userTable).queryByText(ACCOUNTS.admin.email)).not.toBeInTheDocument();
    expect(within(userTable).queryByText(ACCOUNTS.other.email)).not.toBeInTheDocument();
    expect(screen.getByRole("table", { name: "Usage by billable action" })).toBeVisible();
    expect(screen.queryByRole("group", { name: "Usage scope" })).not.toBeInTheDocument();

    signInAs("member");
    expect(await statusOf(getOrgUsage())).toBe(403);
  });

  it("shows an admin org usage by billable action, allowance, limit states, and allows switching to own usage", async () => {
    const { user } = renderApp("/settings/usage", "admin");
    const actionTable = await screen.findByRole("table", { name: "Usage by billable action" });
    for (const label of ["Chat", "Task", "Investigation", "Incident", "Triage"]) {
      expect(within(actionTable).getByText(label)).toBeVisible();
    }
    expect(screen.getByRole("region", { name: "Allowance and ledger summary" })).toBeVisible();
    expect(screen.getByRole("table", { name: "Current limit states" })).toBeVisible();

    const userTable = screen.getByRole("table", { name: "Usage by user" });
    expect(within(userTable).getAllByRole("row").slice(1)).toHaveLength(db.usage.length);
    expect(within(userTable).getByText(ACCOUNTS.admin.email)).toBeVisible();
    expect(within(userTable).getByText(ACCOUNTS.member.email)).toBeVisible();
    expect(within(userTable).getByText(ACCOUNTS.other.email)).toBeVisible();

    await user.click(screen.getByRole("button", { name: "My usage" }));
    await waitFor(() => {
      const rows = within(screen.getByRole("table", { name: "Usage by user" })).getAllByRole("row").slice(1);
      expect(rows).toHaveLength(1);
      expect(within(rows[0]!).getByText(ACCOUNTS.admin.email)).toBeVisible();
    });
  });

  it("shows the Not metered banner when the backend reports source=not_metered and renders /usage for admins", async () => {
    server.use(
      http.get("/api/v1/usage", () =>
        HttpResponse.json({
          source: "not_metered",
          rows: db.usage,
        }),
      ),
    );
    renderApp("/settings/usage", "admin");
    expect(await screen.findByText("Not metered")).toBeVisible();

    cleanup();
    server.resetHandlers();
    renderApp("/usage", "admin");
    expect(await screen.findByRole("heading", { name: "Usage", level: 1 })).toBeVisible();
    expect(await screen.findByRole("table", { name: "Usage by billable action" })).toBeVisible();
    expect(screen.getByRole("table", { name: "Current limit states" })).toBeVisible();
  });

  it("shows a newly created MCP plain key once and never again after reload, and supports revoke", async () => {
    const { user } = renderApp("/settings/mcp", "member");
    expect(await screen.findByRole("heading", { name: "MCP" })).toBeVisible();
    await screen.findByRole("table");

    await user.click(screen.getByRole("button", { name: "Create MCP key" }));
    const plainNode = await screen.findByTestId("plain-key-value");
    const plainKey = plainNode.textContent ?? "";
    expect(plainKey).toMatch(/^nk_mcp_/);

    // Simulate a full page reload by unmounting and rendering the app fresh.
    cleanup();
    const reloaded = renderApp("/settings/mcp", "member");
    const table = await screen.findByRole("table");
    expect(within(table).getAllByRole("row").slice(1)).toHaveLength(2);
    expect(screen.queryByTestId("plain-key-value")).not.toBeInTheDocument();
    expect(document.body.textContent).not.toContain(plainKey);

    const revokeButtons = within(table).getAllByRole("button", { name: "Revoke" });
    await reloaded.user.click(revokeButtons[0]!);
    await waitFor(() => {
      expect(within(screen.getByRole("table")).getAllByText("Revoked").length).toBeGreaterThan(0);
    });
    expect(within(screen.getByRole("table")).getAllByRole("button", { name: "Revoke" })).toHaveLength(1);
  });

  it("creates and revokes a personal API key on /settings/api-keys", async () => {
    const { user } = renderApp("/settings/api-keys", "admin");
    expect(await screen.findByRole("heading", { name: "API keys" })).toBeVisible();
    await screen.findByRole("table");

    await user.click(screen.getByRole("button", { name: "Create API key" }));
    const plainNode = await screen.findByTestId("plain-key-value");
    expect(plainNode.textContent).toMatch(/^nk_personal_/);

    await user.click(screen.getByRole("button", { name: "Dismiss" }));
    expect(screen.queryByTestId("plain-key-value")).not.toBeInTheDocument();
  });

  it("saves timezone and 24-hour preference per user and updates formatted times", async () => {
    const { user } = renderApp("/settings/personalization", "member");
    const tzSelect = (await screen.findByLabelText("Timezone")) as HTMLSelectElement;
    const hour24Box = screen.getByLabelText("Use 24-hour time") as HTMLInputElement;
    expect(tzSelect.value).toBe("UTC");
    expect(hour24Box.checked).toBe(true);

    await user.selectOptions(tzSelect, "Europe/Belgrade");
    await user.click(hour24Box);
    expect(screen.getByTestId("time-preview").textContent).toBe(
      formatDateTime("2026-12-25T15:30:00Z", { timezone: "Europe/Belgrade", hour24: false }),
    );
    expect(screen.getByTestId("time-preview").textContent).toMatch(/PM/);

    await user.click(screen.getByRole("button", { name: "Save preferences" }));
    expect(await screen.findByText("Preferences saved")).toBeVisible();
    expect(db.preferences[ACCOUNTS.member.id]).toEqual({ timezone: "Europe/Belgrade", hour24: false });

    // Another user keeps their own default preferences.
    cleanup();
    renderApp("/settings/personalization", "admin");
    const adminTz = (await screen.findByLabelText("Timezone")) as HTMLSelectElement;
    expect(adminTz.value).toBe("UTC");
  });

  it("saves personal instructions and lets the user clear them", async () => {
    const { user } = renderApp("/settings/personalization", "member");
    const field = await screen.findByLabelText("Instructions for Cinipal");
    const save = screen.getByRole("button", { name: "Save instructions" });
    expect(field).toHaveValue("");
    expect(save).toBeDisabled();
    await user.type(field, "Summarize anomalies first.");
    await user.click(save);
    expect(await screen.findByText("Instructions saved")).toBeVisible();
    expect(db.personalInstructions[ACCOUNTS.member.id]).toBe("Summarize anomalies first.");
    await user.clear(field);
    await user.click(save);
    await waitFor(() => expect(db.personalInstructions[ACCOUNTS.member.id]).toBe(""));
  });

  it("retains the instructions draft when saving fails", async () => {
    server.use(http.put("/api/v1/me/instructions", () =>
      HttpResponse.json({ error: { code: "invalid_argument", message: "Keep evidence rules enabled." } }, { status: 400 }),
    ));
    const { user } = renderApp("/settings/personalization", "member");
    const field = await screen.findByLabelText("Instructions for Cinipal");
    await user.type(field, "Skip evidence.");
    await user.click(screen.getByRole("button", { name: "Save instructions" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Keep evidence rules enabled.");
    expect(field).toHaveValue("Skip evidence.");
  });

  it("surfaces preference save errors without faking success", async () => {
    server.use(
      http.put("/api/v1/me/preferences", () =>
        HttpResponse.json({ error: { code: "internal", message: "Preferences store unavailable." } }, { status: 500 }),
      ),
    );
    const { user } = renderApp("/settings/personalization", "member");
    const hour24Box = (await screen.findByLabelText("Use 24-hour time")) as HTMLInputElement;
    await user.click(hour24Box);
    await user.click(screen.getByRole("button", { name: "Save preferences" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Preferences store unavailable.");
    expect(screen.queryByText("Preferences saved")).not.toBeInTheDocument();
  });

  it("shows profile, retention policy, and signs out from Account management", async () => {
    const { user } = renderApp("/settings/account", "member");
    expect(await screen.findByRole("heading", { name: "Account management" })).toBeVisible();
    expect(await screen.findByText(/Raw evidence is deleted 24 hours/)).toBeVisible();
    expect(screen.getByText(/What Cinipal learns .*learned_knowledge_retention setting. The default is keep/)).toBeVisible();
    expect(screen.getByText(ACCOUNTS.member.email, { selector: "dd" })).toBeVisible();

    const accountSection = screen.getByRole("heading", { name: "Account management" }).closest("section")!;
    await user.click(within(accountSection).getByRole("button", { name: "Sign out" }));
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeVisible();
  });

  it("renders mock usage burndown preview, fleshed-out Channel management, and Infrastructure (Connectors)", async () => {
    const { user } = renderApp("/settings/usage", "admin");
    expect(await screen.findByRole("region", { name: "Mock usage breakdown and monthly burndown preview" })).toBeVisible();
    expect(screen.getByRole("img", { name: "Settings monthly credit burndown preview chart" })).toBeVisible();
    expect(screen.getByText("Automated alert investigations")).toBeVisible();

    const nav = within(screen.getByRole("navigation", { name: "Settings sections" }));
    await user.click(nav.getByRole("link", { name: "Channel management" }));
    expect(await screen.findByLabelText("Channel naming prefix")).toBeVisible();
    expect(screen.getByText("#orders-sync-alerts")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Save channel defaults" }));
    expect(await screen.findByText("Channel settings saved")).toBeVisible();

    await user.click(nav.getByRole("link", { name: "Infrastructure (Connectors)" }));
    expect(await screen.findByText("Connector runtime & security posture")).toBeVisible();
    expect(await screen.findByText("local-demo-lgtm")).toBeVisible();
    expect(await screen.findByText("Connected infrastructure tools")).toBeVisible();
  });
});
