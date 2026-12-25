import type { ApiKey, KeyKind } from "../../api/keys";
import { db, nextId } from "../db";
import { all, find, invalid, notFound, route } from "../http";

const OWN = { permission: "keys.manage_own" } as const;
const toKey = ({ owner: _owner, ...key }: (typeof db.keys)[number]): ApiKey => key;

export const handlers = [
  route("get", "/api/v1/keys", OWN, ({ me }) => all(db.keys.filter((key) => key.owner === me.id).map(toKey))),
  route("post", "/api/v1/keys", { ...OWN, status: 201 }, async ({ me, body }) => {
    const { kind } = await body<{ kind: KeyKind }>();
    if (kind !== "personal" && kind !== "mcp") throw invalid("Unknown key kind.");
    const plain = `nk_${kind}_${crypto.randomUUID().replaceAll("-", "")}`;
    const key = {
      id: nextId("key"),
      owner: me.id,
      kind,
      prefix: plain.slice(0, 8),
      created_at: new Date().toISOString(),
      last_used_at: null,
      revoked_at: null,
    };
    db.keys.push(key);
    return { ...toKey(key), plain_key: plain };
  }),
  route("post", "/api/v1/keys/:id/revoke", OWN, ({ me, params }) => {
    const key = find(db.keys, params.id, "key");
    if (key.owner !== me.id) throw notFound("key");
    key.revoked_at ??= new Date().toISOString();
    return toKey(key);
  }),
];
