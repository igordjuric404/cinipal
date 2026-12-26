import { ApiError } from "../../api/client";
import { db } from "../db";
import { all, route } from "../http";

const options = { permission: "actions.approve" } as const;

export const handlers = [
  route("get", "/api/v1/approvals", options, () => all(db.approvals)),
  route("get", "/api/v1/approvals/activity", options, () => all(db.activity)),
  ...(["approve", "reject", "dismiss"] as const).map((action) =>
    route("post", `/api/v1/approvals/:id/${action}`, options, ({ params }) => {
      const index = db.approvals.findIndex((item) => item.id === params.id);
      if (index < 0) throw new ApiError(409, "conflict", "This approval request has already been decided.");
      db.approvals.splice(index, 1);
      return { state: { approve: "approved", reject: "rejected", dismiss: "dismissed" }[action] };
    }),
  ),
];
