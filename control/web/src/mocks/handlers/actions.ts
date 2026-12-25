import type { PolicyMode } from "../../api/actions";
import { db } from "../db";
import { all, invalid, notFound, route } from "../http";

const ADMIN = { permission: "actions.policy" } as const;
const MODES: PolicyMode[] = ["blocked", "needs_approval", "always_allow"];

export const handlers = [
  route("get", "/api/v1/actions/policies", ADMIN, () => all(db.policies)),
  route("put", "/api/v1/actions/policies/:action", ADMIN, async ({ params, body }) => {
    const row = db.policies.find((policy) => policy.action === params.action);
    if (!row) throw notFound("action");
    const { policy } = await body<{ policy: PolicyMode }>();
    if (!MODES.includes(policy)) throw invalid("Unknown policy.");
    row.policy = policy;
    return row;
  }),
  route("get", "/api/v1/actions/activity", ADMIN, ({ query }) =>
    all(
      db.activity.filter((row) =>
        (["action", "connection", "status"] as const).every((key) => !query.get(key) || row[key] === query.get(key)),
      ),
    ),
  ),
];
