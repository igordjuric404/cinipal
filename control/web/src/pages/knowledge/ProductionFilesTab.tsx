import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { api, ApiError, csrfToken } from "../../api/client";
import { can, useMe } from "../../auth/session";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";

const PATH = "/api/v1/knowledge/files";
const PAGE_SIZE = 50;

interface StoredFile {
  id: string;
  path: string;
  etag: string;
  content_url: string;
  size_bytes: number;
}

function fileUrl(path: string) {
  return `${PATH}/${path.split("/").map(encodeURIComponent).join("/")}`;
}

async function writeFile(path: string, file: File, current: StoredFile | null) {
  const response = await fetch(fileUrl(path), {
    method: "PUT",
    headers: {
      "Content-Type": "application/octet-stream",
      "X-CSRF-Token": csrfToken(),
      ...(current ? { "If-Match": current.etag } : { "If-None-Match": "*" }),
    },
    body: file,
  });
  if (!response.ok) {
    const body = await response.json();
    throw new ApiError(response.status, body.error.code, body.error.message);
  }
}

export function ProductionFilesTab() {
  const client = useQueryClient();
  const me = useMe();
  const canWrite = can(me, "knowledge.write");
  const [page, setPage] = useState(1);
  const [file, setFile] = useState<File | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const [path, setPath] = useState("");
  const [replacement, setReplacement] = useState<StoredFile | null>(null);
  const query = useQuery({
    queryKey: [PATH, page],
    queryFn: () => api.get<{ items: StoredFile[]; total: number }>(PATH, { page, per_page: PAGE_SIZE }),
  });
  const upload = useMutation({
    mutationFn: () => writeFile(replacement?.path ?? path.trim(), file!, replacement),
    onSuccess: () => {
      setPage(1);
      setPath("");
      setFile(null);
      if (fileInput.current) fileInput.current.value = "";
      setReplacement(null);
      void client.invalidateQueries({ queryKey: [PATH] });
    },
  });
  const remove = useMutation({
    mutationFn: (row: StoredFile) => fetch(fileUrl(row.path), {
      method: "DELETE", headers: { "X-CSRF-Token": csrfToken(), "If-Match": row.etag },
    }).then(async (response) => {
      if (!response.ok) {
        const body = await response.json();
        throw new ApiError(response.status, body.error.code, body.error.message);
      }
    }),
    onSuccess: () => {
      setPage(1);
      void client.invalidateQueries({ queryKey: [PATH] });
    },
  });

  return (
    <section aria-label="Knowledge files">
      {canWrite && (
        <form className="settings-card settings-form" onSubmit={(event) => { event.preventDefault(); upload.mutate(); }}>
          <h2>{replacement ? "Replace file" : "Upload a file"}</h2>
          <label className="settings-field">Storage path
            <input value={replacement?.path ?? path} disabled={Boolean(replacement)} placeholder="user_generated/notes.md"
              onChange={(event) => setPath(event.target.value)} required />
          </label>
          <label className="settings-field">File
            <input type="file" ref={fileInput}
              onChange={(event) => setFile(event.target.files?.[0] ?? null)} />
          </label>
          <div className="settings-actions">
            <button className="button primary" disabled={!file || (!path.trim() && !replacement) || upload.isPending}>
              {upload.isPending ? "Saving…" : replacement ? "Replace file" : "Upload"}
            </button>
            {replacement && <button type="button" className="button" onClick={() => setReplacement(null)}>Cancel</button>}
          </div>
          {upload.isError && <ErrorNotice error={upload.error} />}
        </form>
      )}
      {query.isPending && <Loading label="Loading knowledge files" />}
      {query.isError && <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />}
      {remove.isError && <ErrorNotice error={remove.error} />}
      {query.data?.total === 0 && <EmptyState title="No files uploaded" />}
      {query.data?.items.map((row) => (
        <div className="settings-binding-row" key={row.id}>
          <a href={row.content_url}>{row.path}</a>
          <span>{row.size_bytes.toLocaleString()} bytes</span>
          {canWrite && (
            <>
              <button type="button" className="button" onClick={() => setReplacement(row)}>Replace</button>
              <button type="button" className="button" disabled={remove.isPending} onClick={() => {
                if (window.confirm(`Delete ${row.path}?`)) remove.mutate(row);
              }}>Delete</button>
            </>
          )}
        </div>
      ))}
      {!!query.data && query.data.total > PAGE_SIZE && (
        <div className="settings-actions">
          <button className="button" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous page</button>
          <button className="button" disabled={page * PAGE_SIZE >= query.data.total} onClick={() => setPage(page + 1)}>Next page</button>
        </div>
      )}
    </section>
  );
}
