import type { Connection, NewConnection } from "../../api/connections";
import { ApiError } from "../../api/client";
import { type Account, ORG_ID } from "../accounts";
import { db, nextId } from "../db";
import { all, invalid, notFound, route } from "../http";

const BASE = "/api/v1/connections";
const ADMIN = { permission: "connections.manage" } as const;

type StoredConnection = Connection & { org_id?: string };

const rowOrg = (row: StoredConnection): string => row.org_id ?? ORG_ID;
const callerOrg = (me: Account & { org_id?: string }): string => me.org_id ?? ORG_ID;

/** Strip internal fields and ensure no credential can ever be returned to the UI. */
function toPublicConnection(row: StoredConnection): Connection {
  return {
    id: row.id,
    vendor: row.vendor,
    name: row.name,
    url: row.url,
    access: row.access,
    health: row.health,
    last_checked_at: row.last_checked_at,
    last_error: row.last_error,
  };
}

function checkName(name: string | undefined): string {
  const clean = name?.trim() ?? "";
  if (!clean) throw invalid("Enter a connection name.");
  return clean;
}

function checkUrl(url: string | undefined): string {
  const clean = url?.trim() ?? "";
  if (!clean) throw invalid("Enter a URL.");
  let parsed: URL;
  try {
    parsed = new URL(clean);
  } catch {
    throw invalid("Enter a valid http:// or https:// URL.");
  }
  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
    throw invalid("Enter a valid http:// or https:// URL.");
  }
  return clean;
}

/** A token that contains "bad" is refused, to build the failure states. Never echoes the token. */
function checkToken(token: string | undefined): void {
  if (!token?.trim()) throw invalid("Enter a token.");
  if (token.includes("bad")) throw invalid("Grafana refused the token (401).", 422);
}

function findInOrg(id: string | undefined, orgId: string): StoredConnection {
  const row = (db.connections as StoredConnection[]).find(
    (candidate) => candidate.id === id && rowOrg(candidate) === orgId,
  );
  if (!row) throw notFound("connection");
  return row;
}

function active(id: string | undefined, orgId: string): StoredConnection {
  const row = findInOrg(id, orgId);
  if (row.health === "revoked") throw new ApiError(409, "conflict", "This connection is revoked.");
  return row;
}

const healthy = () => ({ health: "healthy" as const, last_checked_at: new Date().toISOString(), last_error: null });

export const handlers = [
  route("get", BASE, {}, ({ me }) => {
    const orgId = callerOrg(me);
    const items = (db.connections as StoredConnection[])
      .filter((row) => rowOrg(row) === orgId)
      .map(toPublicConnection);
    return all(items);
  }),
  route("post", BASE, { ...ADMIN, status: 201 }, async ({ me, body }) => {
    const orgId = callerOrg(me);
    const { vendor, name, url, token } = await body<NewConnection>();
    const cleanName = checkName(name);
    const cleanUrl = checkUrl(url);
    checkToken(token);
    const duplicate = (db.connections as StoredConnection[]).some(
      (candidate) => rowOrg(candidate) === orgId && candidate.name.toLowerCase() === cleanName.toLowerCase(),
    );
    if (duplicate) throw new ApiError(409, "conflict", "A connection with that name already exists.");
    const row: StoredConnection = {
      id: nextId("conn"),
      org_id: orgId,
      vendor: vendor || "grafana",
      name: cleanName,
      url: cleanUrl,
      access: "read_only",
      ...healthy(),
    };
    db.connections.push(row);
    return toPublicConnection(row);
  }),
  route("post", `${BASE}/:id/test`, ADMIN, ({ me, params }) => {
    const row = active(params.id, callerOrg(me));
    Object.assign(row, row.health === "failed" ? { last_checked_at: new Date().toISOString() } : healthy());
    return toPublicConnection(row);
  }),
  route("post", `${BASE}/:id/rotate`, ADMIN, async ({ me, params, body }) => {
    const row = active(params.id, callerOrg(me));
    checkToken((await body<{ token: string }>()).token);
    Object.assign(row, healthy());
    return toPublicConnection(row);
  }),
  route("post", `${BASE}/:id/revoke`, ADMIN, ({ me, params }) => {
    const row = findInOrg(params.id, callerOrg(me));
    Object.assign(row, { health: "revoked", last_error: null });
    return toPublicConnection(row);
  }),
];
