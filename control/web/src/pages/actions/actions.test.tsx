import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import {
  ACTIVITY_STATUSES,
  ACTIVITY_STATUS_LABELS,
  type ActionActivity,
  type ActionPolicy,
  exportActivityCsv,
  listActivity,
  listPolicies,
} from "../../api/actions";
import { ApiError } from "../../api/client";
import { ACCOUNTS, signInAs } from "../../mocks/accounts";
import { db } from "../../mocks/db";
import { renderApp } from "../../test/render";
import { server } from "../../test/setup";

const statusOf = (call: Promise<unknown>) =>
  call.then(
    () => 200,
    (error: ApiError) => error.status,
  );

describe("Actions page (M04-13)", () => {
  it("shows the Actions tabs to an admin and blocks a member from the page, nav and policy API", async () => {
    renderApp("/actions", "admin");
    expect(await screen.findByRole("heading", { name: "Actions" })).toBeVisible();
    const tabs = screen.getAllByRole("tab");
    expect(tabs.map((tab) => tab.textContent)).toEqual(["Policies", "Activity", "Approvals"]);
    expect(tabs[0]).toHaveAttribute("aria-selected", "true");
    expect(tabs[1]).toHaveAttribute("aria-selected", "false");

    const nav = within(screen.getByRole("navigation", { name: "Main" }));
    expect(nav.getByRole("link", { name: "Actions" })).toBeVisible();

    signInAs("member");
    expect(await statusOf(listPolicies())).toBe(403);
    expect(await statusOf(listActivity())).toBe(403);
  });

  it("hides Actions from a member and blocks /actions", async () => {
    renderApp("/actions", "member");
    expect(await screen.findByText("You do not have access to this page")).toBeVisible();
    const nav = within(screen.getByRole("navigation", { name: "Main" }));
    expect(nav.queryByRole("link", { name: "Actions" })).not.toBeInTheDocument();
  });

  it.each([
    ["admin", "/actions", "Approve", "approved"],
    ["member", "/investigations", "Reject", "rejected"],
    ["member", "/investigations", "Dismiss", "dismissed"],
  ] as const)("lets a signed-in %s decide a request from %s", async (role, path, label, state) => {
    const { user } = renderApp(path, role);
    await user.click(await screen.findByRole("tab", { name: "Approvals" }));
    expect(await screen.findByRole("heading", { name: "restart_worker_pool" })).toBeVisible();
    expect(screen.getByText('{"pool":"orders-main"}')).toBeVisible();
    expect(screen.getByText("orders-sync")).toBeVisible();
    expect(screen.getByText("Workers are stalled.")).toBeVisible();
    await user.click(screen.getByRole("button", { name: label }));
    expect(await screen.findByText(`Request ${state}.`)).toBeVisible();
    expect(await screen.findByText("No pending approval requests")).toBeVisible();
  });

  it("shows an approval error without removing the pending request", async () => {
    server.use(
      http.post("/api/v1/approvals/:id/approve", () =>
        HttpResponse.json({ error: { code: "permission_denied", message: "Blocked by policy." } }, { status: 403 }),
      ),
    );
    const { user } = renderApp("/actions?tab=approvals", "admin");
    await user.click(await screen.findByRole("button", { name: "Approve" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Blocked by policy.");
    expect(screen.getByRole("button", { name: "Reject" })).toBeEnabled();
  });

  it("lists every action from the catalog and no hard-coded entries outside it", async () => {
    renderApp("/actions", "admin");
    const table = await screen.findByRole("table");
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(db.policies.length);

    const renderedCodes = rows.map((row) => row.querySelector("code.actions-code")?.textContent);
    expect(renderedCodes).toEqual(db.policies.map((policy) => policy.action));

    for (const policy of db.policies) {
      const select = screen.getByLabelText(`Policy for ${policy.title}`) as HTMLSelectElement;
      expect(select.value).toBe(policy.policy);
    }
  });

  it("renders only actions returned by the catalog API when overridden", async () => {
    const customCatalog: ActionPolicy[] = [
      {
        action: "flush_dns_cache",
        title: "Flush DNS cache",
        connection: "edge-proxy",
        access: "write",
        policy: "blocked",
        required_permissions: ["actions.policy"],
      },
    ];
    server.use(
      http.get("/api/v1/actions/policies", () => HttpResponse.json({ items: customCatalog, next_cursor: null })),
    );

    renderApp("/actions", "admin");
    const table = await screen.findByRole("table");
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(1);
    expect(within(rows[0]!).getByText("Flush DNS cache")).toBeVisible();
    expect(within(rows[0]!).getByText("flush_dns_cache")).toBeVisible();
    expect(within(rows[0]!).getByText("edge-proxy")).toBeVisible();
    expect(within(rows[0]!).getByText("actions.policy")).toBeVisible();
    expect(screen.queryByText("rebuild_price_cache")).not.toBeInTheDocument();
  });

  it("edits an action policy and surfaces save errors without faking success", async () => {
    const { user } = renderApp("/actions", "admin");
    const select = (await screen.findByLabelText("Policy for Turn off a feature flag")) as HTMLSelectElement;
    expect(select.value).toBe("blocked");

    await user.selectOptions(select, "needs_approval");
    await waitFor(() => expect(select.value).toBe("needs_approval"));
    expect(await screen.findByText("Saved")).toBeVisible();
    expect(db.policies.find((row) => row.action === "disable_flag")?.policy).toBe("needs_approval");

    server.use(
      http.put("/api/v1/actions/policies/:action", () =>
        HttpResponse.json({ error: { code: "internal", message: "Policy store unavailable." } }, { status: 500 }),
      ),
    );
    await user.selectOptions(select, "always_allow");
    expect(await screen.findByRole("alert")).toHaveTextContent("Policy store unavailable.");
    expect(select.value).toBe("needs_approval");
  });

  it("switches to the Activity tab and shows the six columns and seven spec statuses", async () => {
    const { user } = renderApp("/actions", "admin");
    await screen.findByRole("table");
    await user.click(screen.getByRole("tab", { name: "Activity" }));

    const table = await screen.findByRole("table");
    const headers = within(table)
      .getAllByRole("columnheader")
      .map((th) => th.textContent);
    expect(headers).toEqual(["Time (UTC)", "Integration", "Action", "Investigation", "Requested by", "Status"]);

    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(db.activity.length);

    const statusSelect = screen.getByLabelText("Filter by status") as HTMLSelectElement;
    const statusOptions = Array.from(statusSelect.options)
      .slice(1)
      .map((opt) => opt.textContent);
    expect(statusOptions).toEqual(ACTIVITY_STATUSES.map((s) => ACTIVITY_STATUS_LABELS[s]));
    expect(statusOptions).toEqual([
      "Needs approval",
      "Running",
      "Executed",
      "Failed",
      "Blocked",
      "Dismissed",
      "Expired",
    ]);

    expect(within(table).getAllByText(ACCOUNTS.admin.email).length).toBeGreaterThan(0);
    expect(within(table).getAllByRole("link", { name: "inv-1007" })[0]).toHaveAttribute("href", "/investigations/inv-1007");
  });

  it("dismisses an approval from Activity and removes the decision control", async () => {
    const { user } = renderApp("/actions?tab=activity", "admin");
    const dismiss = await screen.findByRole("button", { name: "Dismiss" });
    const row = dismiss.closest("tr")!;
    await user.click(dismiss);
    expect(await within(row).findByText("Dismissed")).toBeVisible();
    expect(within(row).queryByRole("button", { name: "Dismiss" })).not.toBeInTheDocument();
  });

  it("filters Activity by status, requester, integration and action, enforces 90-day range, and exports matching CSV", async () => {
    const { user } = renderApp("/actions?tab=activity", "admin");
    await screen.findByRole("table");

    await user.selectOptions(screen.getByLabelText("Filter by status"), "blocked");
    await waitFor(() => {
      const rows = within(screen.getByRole("table")).getAllByRole("row").slice(1);
      expect(rows).toHaveLength(1);
      expect(within(rows[0]!).getByText("Blocked")).toBeVisible();
    });

    await user.selectOptions(screen.getByLabelText("Filter by integration"), "payment-webhook");
    expect(await screen.findByText("No matching action activity")).toBeVisible();

    await user.click(screen.getByRole("button", { name: "Clear filters" }));
    await waitFor(() => {
      const rows = within(screen.getByRole("table")).getAllByRole("row").slice(1);
      expect(rows).toHaveLength(db.activity.length);
    });

    await user.selectOptions(screen.getByLabelText("Filter by requester"), ACCOUNTS.admin.email);
    await waitFor(() => {
      const rows = within(screen.getByRole("table")).getAllByRole("row").slice(1);
      expect(rows).toHaveLength(2);
    });

    // CSV export returns the exact same rows as the filtered tab, with Approver and Outcome.
    signInAs("admin");
    const filteredTab = await listActivity({ requester: ACCOUNTS.admin.email });
    const csv = await exportActivityCsv({ requester: ACCOUNTS.admin.email });
    const csvLines = csv.trim().split(/\r?\n/);
    expect(csvLines[0]).toBe("Time (UTC),Integration,Action,Investigation,Requested by,Status,Approver,Outcome");
    expect(csvLines.slice(1)).toHaveLength(filteredTab.items.length);
    expect(csv).toContain(`${ACCOUNTS.admin.email},applied`);

    // Range over 90 days is refused with 400.
    expect(await statusOf(listActivity({ start: "2026-01-01", end: "2026-05-01" }))).toBe(400);
    expect(await statusOf(exportActivityCsv({ start: "2026-01-01", end: "2026-05-01" }))).toBe(400);

    // Date range > 90 days surfaces the 400 error in the Activity tab UI.
    fireEvent.change(screen.getByLabelText("Start date"), { target: { value: "2026-01-01" } });
    fireEvent.change(screen.getByLabelText("End date"), { target: { value: "2026-05-01" } });
    expect(await screen.findByRole("alert")).toHaveTextContent(/90 days/);

    // Member is refused CSV export with 403.
    signInAs("member");
    expect(await statusOf(exportActivityCsv())).toBe(403);
  });

  it("never leaks raw tool arguments or planted secrets in Activity responses or DOM", async () => {
    const secret = "planted-secret-value-9f8e7d";
    const poisoned = {
      ...db.activity[0]!,
      raw_args: { token: secret, command: "restart --password=" + secret },
      secret,
    } as ActionActivity & Record<string, unknown>;
    db.activity[0] = poisoned;

    signInAs("admin");
    const response = await listActivity();
    expect(JSON.stringify(response)).not.toContain(secret);
    expect(JSON.stringify(response)).not.toContain("raw_args");

    renderApp("/actions?tab=activity", "admin");
    await screen.findByRole("table");
    expect(document.body.textContent).not.toContain(secret);
  });

  it("shows error notice with retry and empty states", async () => {
    server.use(
      http.get("/api/v1/actions/policies", () =>
        HttpResponse.json({ error: { code: "internal", message: "Backend down." } }, { status: 500 }),
      ),
    );
    const { user } = renderApp("/actions", "admin");
    const retry = await screen.findByRole("button", { name: "Try again" }, { timeout: 4000 });
    expect(screen.getByRole("alert")).toHaveTextContent("Backend down.");

    server.use(http.get("/api/v1/actions/policies", () => HttpResponse.json({ items: [], next_cursor: null })));
    await user.click(retry);
    expect(await screen.findByText("No actions in the catalog")).toBeVisible();
  });

  it("renders per-integration tool permissions matrix with disabled reasons, Runs as identity selector, and expandable activity audit trail", async () => {
    const { user } = renderApp("/actions", "admin");
    await screen.findByRole("table");

    const identitySelect = (await screen.findByLabelText("Runs as identity")) as HTMLSelectElement;
    expect(identitySelect.value).toBe("svc-cinipal-ro");
    await user.selectOptions(identitySelect, "delegated-approver");
    expect(await screen.findByText("Identity updated")).toBeVisible();

    const matrix = screen.getByRole("region", { name: "Per-integration tool permissions matrix" });
    const deployGroup = within(matrix).getByRole("group", { name: "Permission for Restart deployment" });
    const allowBtn = within(deployGroup).getByRole("button", { name: "Allow" });
    expect(allowBtn).toBeDisabled();
    expect(allowBtn).toHaveAttribute("title", expect.stringMatching(/M03 write-gate/));

    const denyBtn = within(deployGroup).getByRole("button", { name: "Deny" });
    await user.click(denyBtn);
    await waitFor(() => expect(denyBtn).toHaveAttribute("aria-pressed", "true"));

    await user.click(screen.getByRole("tab", { name: "Activity" }));
    await screen.findByRole("table");

    await user.click(screen.getByRole("button", { name: "Inspect audit for prop-5" }));
    const auditPanel = await screen.findByRole("region", { name: "Audit trail for prop-5" });
    expect(within(auditPanel).getByText("Redacted arguments")).toBeVisible();
    expect(within(auditPanel).getByText("Audit trail")).toBeVisible();
    expect(within(auditPanel).getByText(/northwind/)).toBeVisible();
  });
});
