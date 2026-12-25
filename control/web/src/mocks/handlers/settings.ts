import type { Preferences, Retention, Usage } from "../../api/settings";
import { db } from "../db";
import { route } from "../http";

const DEFAULTS: Preferences = { timezone: "UTC", hour24: true };

const RETENTION: Retention = {
  statement:
    "Raw evidence is deleted 24 hours after an investigation closes. Summaries and query details stay. " +
    "Memories stay until a person removes them.",
  session_state_retention_days: 7,
  learned_knowledge_retention: "keep",
};

export const handlers = [
  route("get", "/api/v1/me/preferences", {}, ({ me }) => db.preferences[me.id] ?? DEFAULTS),
  route("put", "/api/v1/me/preferences", {}, async ({ me, body }) => (db.preferences[me.id] = await body<Preferences>())),
  route("get", "/api/v1/usage/me", {}, ({ me }): Usage => ({
    source: "not_metered",
    rows: db.usage.filter((row) => row.user.id === me.id),
  })),
  // The Admin rule: no separate permission name exists for usage in M04-02.
  route("get", "/api/v1/usage", { permission: "events.read" }, (): Usage => ({ source: "not_metered", rows: db.usage })),
  route("get", "/api/v1/settings/retention", {}, () => RETENTION),
];
