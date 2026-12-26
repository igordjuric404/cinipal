import { invalid, route } from "../http";

const drafts = new Map<string, {
  id: string;
  state: string;
  kind: string;
  body: string;
  version: number;
  versions: { version: number; body: string }[];
}>();

export const handlers = [
  route("post", "/api/v1/postmortems", { permission: "knowledge.write", status: 200 }, async ({ body }) => {
    const payload = await body<{ description?: string; channel_url?: string }>();
    const description = (payload.description || "").trim();
    const channelUrl = (payload.channel_url || "").trim();
    if (!description && !channelUrl) throw invalid("description or channel_url is required");
    const id = `pm-${drafts.size + 1}`;
    const text = `# Postmortem\n\n## Summary\n${description || channelUrl}\n`;
    const draft = {
      id,
      state: "proposed",
      kind: "postmortem",
      body: text,
      version: 1,
      versions: [{ version: 1, body: text }],
    };
    drafts.set(id, draft);
    return draft;
  }),
  route("get", "/api/v1/postmortems/:id", { permission: "knowledge.read" }, ({ params }) => {
    const draft = drafts.get(params.id);
    if (!draft) throw invalid("Postmortem draft not found", 404);
    return draft;
  }),
  route("post", "/api/v1/postmortems/:id/edit", { permission: "knowledge.write" }, async ({ params, body }) => {
    const draft = drafts.get(params.id);
    if (!draft) throw invalid("Postmortem draft not found", 404);
    const payload = await body<{ instruction?: string }>();
    const instruction = (payload.instruction || "").trim();
    if (!instruction) throw invalid("instruction is required");
    const version = draft.version + 1;
    const next = `${draft.body}\n\n## Follow-up\n${instruction}\n`;
    const updated = {
      ...draft,
      body: next,
      version,
      versions: [...draft.versions, { version, body: next }],
      state: "proposed",
    };
    drafts.set(params.id, updated);
    return updated;
  }),
];
