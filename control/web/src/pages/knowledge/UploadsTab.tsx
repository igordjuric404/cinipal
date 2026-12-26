import { useQuery } from "@tanstack/react-query";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import { listUploads } from "./bankApi";

export const KNOWLEDGE_UPLOADS_QUERY_KEY = ["knowledge", "uploads"] as const;

export function UploadsTab() {
  const query = useQuery({
    queryKey: KNOWLEDGE_UPLOADS_QUERY_KEY,
    queryFn: listUploads,
  });

  if (query.isPending) return <Loading label="Loading uploaded docs" />;
  if (query.isError) return <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />;

  const items = query.data.items;
  if (items.length === 0) {
    return (
      <EmptyState title="No uploaded docs yet">
        Documents uploaded to the knowledge store appear here.
      </EmptyState>
    );
  }

  return (
    <section className="knowledge-section" aria-label="Uploaded docs">
      <table className="knowledge-table">
        <thead>
          <tr>
            <th>Title</th>
            <th>Path</th>
            <th>Updated</th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <tr key={item.id}>
              <td>{item.title}</td>
              <td>
                <code>{item.path}</code>
              </td>
              <td>{item.updated_at ?? "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
