import { person } from "../accounts";
import { db } from "../db";
import { all, find, notFound, route } from "../http";

const BASE = "/api/v1/knowledge";

export const handlers = [
  route("get", `${BASE}/files`, { permission: "knowledge.read" }, () => all(db.files)),
  route("get", `${BASE}/proposals`, { permission: "knowledge.read" }, () => all(db.proposals)),
  route("post", `${BASE}/proposals/:id/:decision`, { permission: "knowledge.write" }, ({ me, params }) => {
    if (params.decision !== "approve" && params.decision !== "reject") throw notFound("page");
    const row = find(db.proposals, params.id, "proposal");
    return Object.assign(row, {
      status: params.decision === "approve" ? "approved" : "rejected",
      reviewed_by: person(me),
    });
  }),
  route("get", `${BASE}/sources`, { permission: "knowledge.read" }, () => all(db.sources)),
  route("put", `${BASE}/sources/:id`, { permission: "connections.manage" }, async ({ params, body }) =>
    Object.assign(find(db.sources, params.id, "source"), { enabled: (await body<{ enabled: boolean }>()).enabled }),
  ),
];
