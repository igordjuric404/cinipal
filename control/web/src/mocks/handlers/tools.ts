import type { ToolPermissionRow, ToolPermissionValue } from "../../pages/tools/api";
import type { Account } from "../accounts";
import { all, invalid, notFound, route } from "../http";

const VALUES: ToolPermissionValue[] = ["blocked", "needs_approval", "always_allow"];

type Stored = Omit<ToolPermissionRow, "options">;

const tool = (name: string, kind: "read" | "write", permission: ToolPermissionValue): Stored => ({
  id: `tool-${name}`,
  name,
  kind,
  permission,
  default_permission: permission,
  task_overrides: [],
  set_by: null,
  set_at: null,
  reason: "",
  reviewed_by: null,
  reviewed_at: null,
});

const seed = (): Stored[] => [
  tool("cinipal-logs", "read", "always_allow"),
  { ...tool("restart_consumer", "write", "needs_approval"), task_overrides: [{ task_id: "C0INC42", permission: "blocked" }] },
];

let rows = seed();

export const resetTools = () => {
  rows = seed();
};

function disabledReason(row: Stored, value: ToolPermissionValue, me: Account): string | null {
  if (!me.permissions.includes("actions.policy")) return "Needs an admin role";
  if (row.kind === "read" && value === "needs_approval") {
    return "Built-in reads cannot ask for approval: use Always allow or Blocked";
  }
  if (row.kind === "write" && value === "always_allow" && !row.reviewed_at) {
    return "An admin must review this action first";
  }
  return null;
}

const view = (row: Stored, me: Account): ToolPermissionRow => ({
  ...row,
  options: VALUES.map((value) => ({ value, disabled_reason: disabledReason(row, value, me) })),
});

const byId = (id: string) => {
  const row = rows.find((candidate) => candidate.id === id);
  if (!row) throw notFound("tool");
  return row;
};

export const handlers = [
  route("get", "/api/v1/tools", { permission: "investigations.read_own" }, ({ me }) =>
    all(rows.map((row) => view(row, me))),
  ),
  route("put", "/api/v1/tools/:id/permission", { permission: "actions.policy" }, async ({ me, params, body }) => {
    const row = byId(params.id);
    const change = await body<{ permission: ToolPermissionValue; confirm_name?: string; reason?: string }>();
    const refused = disabledReason(row, change.permission, me);
    if (refused) throw invalid(refused);
    if (change.permission === "always_allow" && (change.confirm_name !== row.name || !change.reason?.trim())) {
      throw invalid("Type the tool name and give a reason.");
    }
    Object.assign(row, { permission: change.permission, reason: change.reason ?? "", set_by: me.id });
    return view(row, me);
  }),
  route("post", "/api/v1/tools/:id/review", { permission: "actions.policy" }, ({ me, params }) => {
    const row = byId(params.id);
    Object.assign(row, { reviewed_by: me.id, reviewed_at: "2026-01-01T00:00:00Z" });
    return view(row, me);
  }),
];
