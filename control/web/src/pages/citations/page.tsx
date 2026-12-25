import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, Outlet, useParams } from "react-router";
import { ApiError } from "../../api/client";
import { getCitation } from "../../api/investigations";
import type { PageModule } from "../../app/pages";
import { PageHeader } from "../../ui/PageHeader";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import "./citations.css";

function formatUtc(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? iso : date.toISOString().replace("T", " ").slice(0, 19) + " UTC";
}

function CitationPage() {
  const { id } = useParams<{ id: string }>();
  const [copied, setCopied] = useState(false);

  const query = useQuery({
    queryKey: ["citation", id],
    queryFn: () => getCitation(id!),
    enabled: Boolean(id),
  });

  useEffect(() => {
    setCopied(false);
  }, [id]);

  useEffect(() => {
    if (query.data) {
      document.title = `Citation ${query.data.id} · Cinipal`;
      return () => {
        document.title = "Cinipal";
      };
    }
    return undefined;
  }, [query.data]);

  if (query.isPending) return <Loading label="Loading citation" />;

  if (query.isError) {
    if (query.error instanceof ApiError && query.error.status === 404) {
      return (
        <EmptyState title="Citation not found">
          This citation does not exist or you do not have access to it.{" "}
          <Link to="/investigations">Back to Investigations</Link>
        </EmptyState>
      );
    }
    return <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />;
  }

  const citation = query.data;

  const copyQuery = async () => {
    try {
      await navigator.clipboard?.writeText(citation.query);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };

  return (
    <div className="cit-page">
      <div>
        <Link to={`/investigations/${citation.investigation_id}`} className="cit-back-link">
          ← Back to investigation
        </Link>
      </div>

      <PageHeader
        title={citation.summary}
        actions={<span className="cit-badge">{citation.source}</span>}
      />

      <section className="cit-panel" aria-labelledby="heading-cit-query">
        <div className="cit-panel-header">
          <h2 id="heading-cit-query">Stored query</h2>
          <button type="button" className="button" onClick={() => void copyQuery()}>
            {copied ? "Copied" : "Copy query"}
          </button>
        </div>
        <pre className="cit-query">
          <code>{citation.query}</code>
        </pre>
      </section>

      <section className="cit-panel" aria-labelledby="heading-cit-meta">
        <h2 id="heading-cit-meta">Evidence metadata</h2>
        <dl className="cit-meta">
          <div>
            <dt>Result hash</dt>
            <dd>
              <code className="cit-mono">{citation.result_hash}</code>
            </dd>
          </div>
          <div>
            <dt>Source</dt>
            <dd>{citation.source}</dd>
          </div>
          <div>
            <dt>Time range</dt>
            <dd>
              <time dateTime={citation.range_start}>{formatUtc(citation.range_start)}</time>
              {" — "}
              <time dateTime={citation.range_end}>{formatUtc(citation.range_end)}</time>
            </dd>
          </div>
          <div>
            <dt>Citation ID</dt>
            <dd>
              <code className="cit-mono">{citation.id}</code>
            </dd>
          </div>
          <div>
            <dt>Investigation</dt>
            <dd>
              <Link to={`/investigations/${citation.investigation_id}`}>{citation.investigation_id}</Link>
            </dd>
          </div>
        </dl>
      </section>
    </div>
  );
}

export const page: PageModule = {
  title: "Citation",
  path: "citations",
  navOrder: null,
  element: <Outlet />,
  children: [{ path: ":id", element: <CitationPage /> }],
};
