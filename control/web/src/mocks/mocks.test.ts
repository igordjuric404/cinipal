import { describe, expect, it } from "vitest";
import * as actions from "../api/actions";
import * as chats from "../api/chats";
import { ApiError } from "../api/client";
import * as connections from "../api/connections";
import * as investigations from "../api/investigations";
import * as keys from "../api/keys";
import * as knowledge from "../api/knowledge";
import * as settings from "../api/settings";
import { ACCOUNTS, signInAs } from "./accounts";

const status = (call: Promise<unknown>) =>
  call.then(
    () => 200,
    (error: ApiError) => error.status,
  );

describe("rules every route shares", () => {
  it("needs a session", async () => {
    expect(await status(investigations.listAlerts())).toBe(401);
  });

  it("needs the CSRF token for a change", async () => {
    signInAs("admin");
    document.cookie = "cinipal_csrf=; path=/; max-age=0";
    expect(await status(keys.createKey("personal"))).toBe(403);
  });

  it("shows the error and empty states on request", async () => {
    signInAs("admin");
    window.history.replaceState(null, "", "/?mock=empty");
    expect((await investigations.listAlerts()).items).toEqual([]);
    window.history.replaceState(null, "", "/?mock=error");
    expect(await status(investigations.listAlerts())).toBe(500);
  });
});

describe("investigations", () => {
  it("pages through every row once for an admin and refuses that list to a member", async () => {
    signInAs("admin");
    const first = await investigations.listInvestigations({ scope: "all" });
    const second = await investigations.listInvestigations({ scope: "all", cursor: first.next_cursor! });
    const ids = [...first.items, ...second.items].map((row) => row.id);
    expect(ids).toHaveLength(28);
    expect(new Set(ids).size).toBe(28);
    expect(second.next_cursor).toBeNull();
    signInAs("member");
    expect(await status(investigations.listInvestigations({ scope: "all" }))).toBe(403);
  });

  it("shows a member only their own and Worker investigations", async () => {
    signInAs("member");
    const { items } = await investigations.listInvestigations({ scope: "mine", limit: 100 });
    expect(items.every((row) => row.source === "worker" || row.started_by?.id === ACCOUNTS.member.id)).toBe(true);
    expect(await status(investigations.getInvestigation("inv-1004"))).toBe(404);
    expect(await status(investigations.getCitation("cit-1"))).toBe(200);
  });

  it("starts from an alert, steers only a running turn and stores feedback", async () => {
    signInAs("admin");
    const started = await investigations.startInvestigation({ alert_id: "alert-2" });
    expect(started).toMatchObject({ source: "manual", started_by: { id: ACCOUNTS.admin.id }, alert_id: "alert-2" });
    expect(started).not.toHaveProperty("theories");
    expect(await status(investigations.steerInvestigation("inv-1007", "check the consumer"))).toBe(200);
    expect(await status(investigations.steerInvestigation("inv-1006", "check"))).toBe(409);
    await investigations.sendFeedback("inv-1006", "down");
    expect((await investigations.getInvestigation("inv-1006")).my_feedback).toBe("down");
  });

  it("extracts a window and refuses one that ends before it starts", async () => {
    signInAs("member");
    const extraction = await investigations.extractInvestigation('StalePrices on orders-sync, last 20 min: "cache miss"');
    expect(extraction).toMatchObject({ service: "orders-sync", alert_name: "StalePrices", error_strings: ["cache miss"] });
    expect(extraction.window.source).toBe("explicit");
    const { start, end } = extraction.window;
    const bad = { ...extraction, window: { ...extraction.window, start: end, end: start } };
    expect(await status(investigations.startInvestigation({ question: "x", extraction: bad }))).toBe(422);
  });

  it("escalates a chat once", async () => {
    signInAs("member");
    const chat = await chats.createChat();
    const first = await chats.escalateChat(chat.id, "Slow orders");
    const second = await chats.escalateChat(chat.id, "Slow orders");
    expect(second.id).toBe(first.id);
    expect((await chats.getChat(chat.id)).escalated_investigation_id).toBe(first.id);
  });
});

describe("admin screens", () => {
  it("refuses a member", async () => {
    signInAs("member");
    const calls = [
      actions.listPolicies(),
      actions.listActivity(),
      connections.testConnection("conn-1"),
      settings.getOrgUsage(),
      knowledge.setKnowledgeSource("src-2", true),
    ];
    expect(await Promise.all(calls.map(status))).toEqual([403, 403, 403, 403, 403]);
  });

  it("changes a policy and filters the activity", async () => {
    signInAs("admin");
    await actions.setPolicy("disable_flag", "needs_approval");
    const { items } = await actions.listPolicies();
    expect(items.find((row) => row.action === "disable_flag")?.policy).toBe("needs_approval");
    expect((await actions.listActivity({ status: "blocked" })).items).toHaveLength(1);
  });

  it("never returns a token and keeps a connection working after a bad rotation", async () => {
    signInAs("admin");
    const made = await connections.createConnection({ vendor: "grafana", name: "Two", url: "http://g.test", token: "planted-secret" });
    expect(await status(connections.rotateConnection(made.id, "bad-token"))).toBe(422);
    const list = await connections.listConnections();
    expect(list.items.find((row) => row.id === made.id)?.health).toBe("healthy");
    expect(JSON.stringify([made, list])).not.toContain("planted-secret");
    await connections.revokeConnection(made.id);
    expect(await status(connections.testConnection(made.id))).toBe(409);
  });
});

describe("personal screens", () => {
  it("shows a new key once and only to its owner", async () => {
    signInAs("member");
    const { plain_key, ...key } = await keys.createKey("mcp");
    expect(plain_key).toMatch(/^nk_mcp_/);
    const list = await keys.listKeys();
    expect(list.items.map((row) => row.id)).toEqual(["key-2", key.id]);
    expect(JSON.stringify(list)).not.toContain(plain_key);
    expect((await keys.revokeKey(key.id)).revoked_at).not.toBeNull();
    expect(await status(keys.revokeKey("key-1"))).toBe(404);
  });

  it("keeps preferences per person and shows only own usage", async () => {
    signInAs("member");
    await settings.savePreferences({ timezone: "Europe/Belgrade", hour24: false });
    expect((await settings.getPreferences()).timezone).toBe("Europe/Belgrade");
    const usage = await settings.getMyUsage();
    expect(usage.source).toBe("metered");
    expect(usage.by_action?.reduce((sum, r) => sum + r.units, 0)).toBe(usage.totals?.units);
    expect(usage.rows.map((row) => row.user.id)).toEqual([ACCOUNTS.member.id]);
    signInAs("admin");
    expect((await settings.getPreferences()).timezone).toBe("UTC");
    expect((await settings.getRetention()).statement).toContain("24 hours");
  });

  it("records who reviewed a memory proposal", async () => {
    signInAs("member");
    const reviewed = await knowledge.reviewMemoryProposal("mem-1", "approve");
    expect(reviewed).toMatchObject({ status: "approved", reviewed_by: { id: ACCOUNTS.member.id } });
  });
});
