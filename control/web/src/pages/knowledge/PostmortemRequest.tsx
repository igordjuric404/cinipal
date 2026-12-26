import { useState } from "react";
import { can, useMe } from "../../auth/session";
import { ErrorNotice } from "../../ui/states";
import { editPostmortem, requestPostmortem, type PostmortemDraft } from "../../api/postmortems";

export function PostmortemRequest() {
  const me = useMe();
  const canWrite = can(me, "knowledge.write");
  const [description, setDescription] = useState("");
  const [channelUrl, setChannelUrl] = useState("");
  const [instruction, setInstruction] = useState("");
  const [draft, setDraft] = useState<PostmortemDraft | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  if (!canWrite) return null;

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      const created = await requestPostmortem({
        description: description.trim() || undefined,
        channel_url: channelUrl.trim() || undefined,
      });
      setDraft(created);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  const refine = async () => {
    if (!draft) return;
    setBusy(true);
    setError(null);
    try {
      setDraft(await editPostmortem(draft.id, instruction));
      setInstruction("");
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="knowledge-section" aria-label="Request a postmortem">
      <h2>Request a postmortem</h2>
      <p className="knowledge-lead">
        Draft from a description, a channel link, or both. The result stays a draft until someone approves it.
      </p>
      <label className="knowledge-filter">
        <span>Description</span>
        <textarea
          aria-label="Postmortem description"
          value={description}
          onChange={(event) => setDescription(event.target.value)}
        />
      </label>
      <label className="knowledge-filter">
        <span>Channel link</span>
        <input
          aria-label="Postmortem channel link"
          value={channelUrl}
          onChange={(event) => setChannelUrl(event.target.value)}
        />
      </label>
      <button type="button" onClick={() => void submit()} disabled={busy}>
        Create draft
      </button>
      {error ? <ErrorNotice error={error} /> : null}
      {draft ? (
        <div>
          <p>
            Draft {draft.id} is {draft.state}, version {draft.version}.
          </p>
          <pre>{draft.body}</pre>
          <label className="knowledge-filter">
            <span>Follow-up edit</span>
            <input
              aria-label="Postmortem edit instruction"
              value={instruction}
              onChange={(event) => setInstruction(event.target.value)}
            />
          </label>
          <button type="button" onClick={() => void refine()} disabled={busy || !instruction.trim()}>
            Save edit as draft
          </button>
        </div>
      ) : null}
    </section>
  );
}
