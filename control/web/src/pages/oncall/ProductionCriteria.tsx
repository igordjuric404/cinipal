import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../../api/client";
import { useFormatTime } from "../../app/time";
import { ErrorNotice, Loading } from "../../ui/states";

const PATH = "/api/v1/investigations/escalation-criteria";

interface Criteria {
  id: string;
  text: string;
  created_at: string;
}

export function ProductionCriteria() {
  const client = useQueryClient();
  const time = useFormatTime();
  const [draft, setDraft] = useState<string | null>(null);
  const revisions = useQuery({ queryKey: [PATH], queryFn: () => api.get<{ items: Criteria[] }>(PATH) });
  const save = useMutation({
    mutationFn: (value: { text: string } | { id: string }) =>
      "id" in value ? api.post<Criteria>(`${PATH}/${value.id}/restore`) : api.post<Criteria>(PATH, value),
    onSuccess: (row) => {
      setDraft(null);
      client.setQueryData<{ items: Criteria[] }>([PATH], (previous) => ({ items: [row, ...(previous?.items ?? [])] }));
    },
  });
  if (revisions.isPending) return <Loading label="Loading escalation criteria" />;
  if (revisions.isError) return <ErrorNotice error={revisions.error} />;
  const [active, ...history] = revisions.data.items;
  const text = draft ?? active?.text ?? "";
  return (
    <section className="oc-panel">
      <h2>Escalation criteria</h2>
      <form onSubmit={(event) => { event.preventDefault(); save.mutate({ text }); }}>
        <label className="oc-field">Criteria used by the investigation agent
          <textarea className="oc-code-editor" rows={12} maxLength={40_000}
            value={text} onChange={(event) => setDraft(event.target.value)} />
        </label>
        <button className="button primary" type="submit" disabled={save.isPending || text === (active?.text ?? "")}>
          Save criteria
        </button>
      </form>
      {save.isError && <ErrorNotice error={save.error} />}
      {history.length > 0 && <h3>Previous versions</h3>}
      {history.map((row) => (
        <details key={row.id}>
          <summary>{time(row.created_at)}</summary>
          <pre>{row.text}</pre>
          <button className="button" disabled={save.isPending} onClick={() => save.mutate({ id: row.id })}>
            Restore this version
          </button>
        </details>
      ))}
    </section>
  );
}
