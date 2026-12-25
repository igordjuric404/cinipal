import type { Connection, NewConnection } from "../../api/connections";
import { ApiError } from "../../api/client";
import { db, nextId } from "../db";
import { all, find, invalid, route } from "../http";

const BASE = "/api/v1/connections";
const ADMIN = { permission: "connections.manage" } as const;

/** A token that contains "bad" is refused, to build the failure states. */
function checkToken(token: string | undefined): void {
  if (!token?.trim()) throw invalid("Enter a token.");
  if (token.includes("bad")) throw invalid("Grafana refused the token (401).", 422);
}

function active(id: string | undefined): Connection {
  const row = find(db.connections, id, "connection");
  if (row.health === "revoked") throw new ApiError(409, "conflict", "This connection is revoked.");
  return row;
}

const healthy = () => ({ health: "healthy" as const, last_checked_at: new Date().toISOString(), last_error: null });

export const handlers = [
  route("get", BASE, {}, () => all(db.connections)),
  route("post", BASE, { ...ADMIN, status: 201 }, async ({ body }) => {
    const { vendor, name, url, token } = await body<NewConnection>();
    checkToken(token);
    const row: Connection = { id: nextId("conn"), vendor, name, url, access: "read_only", ...healthy() };
    db.connections.push(row);
    return row;
  }),
  route("post", `${BASE}/:id/test`, ADMIN, ({ params }) => {
    const row = active(params.id);
    return Object.assign(row, row.health === "failed" ? { last_checked_at: new Date().toISOString() } : healthy());
  }),
  route("post", `${BASE}/:id/rotate`, ADMIN, async ({ params, body }) => {
    const row = active(params.id);
    checkToken((await body<{ token: string }>()).token);
    return Object.assign(row, healthy());
  }),
  route("post", `${BASE}/:id/revoke`, ADMIN, ({ params }) =>
    Object.assign(find(db.connections, params.id, "connection"), { health: "revoked", last_error: null }),
  ),
];
