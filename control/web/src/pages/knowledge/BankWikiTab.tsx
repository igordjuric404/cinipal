import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import { getWikiDocument, listWikiDocuments, type WikiDocument, type WikiDocumentDetail } from "./bankApi";
import { MarkdownView } from "./markdown";

export const KNOWLEDGE_WIKI_QUERY_KEY = ["knowledge", "bank-wiki"] as const;

export function BankWikiTab() {
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const listQuery = useQuery({
    queryKey: KNOWLEDGE_WIKI_QUERY_KEY,
    queryFn: listWikiDocuments,
  });

  const items = listQuery.data?.items ?? [];
  const selected = items.find((item) => item.id === selectedId) ?? items[0] ?? null;

  useEffect(() => {
    if (selected && selected.id !== selectedId) setSelectedId(selected.id);
  }, [selected, selectedId]);

  const detailQuery = useQuery({
    queryKey: [...KNOWLEDGE_WIKI_QUERY_KEY, selected?.id],
    queryFn: () => getWikiDocument(selected!.id),
    enabled: Boolean(selected?.id),
  });

  if (listQuery.isPending) return <Loading label="Loading wiki" />;
  if (listQuery.isError) return <ErrorNotice error={listQuery.error} onRetry={() => void listQuery.refetch()} />;

  if (items.length === 0) {
    return (
      <EmptyState title="No wiki pages yet">
        Service cards, runbooks and incident notes from the knowledge base appear here.
      </EmptyState>
    );
  }

  return (
    <section className="knowledge-section knowledge-bank-wiki" aria-label="Wiki">
      <p className="knowledge-lead">Read-only pages from the knowledge base. The wiki generator is not part of this view.</p>
      <div className="knowledge-bank-wiki-layout">
        <ul className="knowledge-bank-wiki-list">
          {items.map((item: WikiDocument) => (
            <li key={item.id}>
              <button
                type="button"
                className="knowledge-bank-wiki-item"
                aria-current={item.id === selected?.id ? "page" : undefined}
                onClick={() => setSelectedId(item.id)}
              >
                <strong>{item.title}</strong>
                <span className="muted">{item.path}</span>
              </button>
            </li>
          ))}
        </ul>
        <article className="knowledge-bank-wiki-doc" aria-label={`Wiki page for ${selected?.title ?? "wiki"}`}>
          {detailQuery.isPending && <Loading label="Loading wiki page" />}
          {detailQuery.isError && <ErrorNotice error={detailQuery.error} onRetry={() => void detailQuery.refetch()} />}
          {detailQuery.data && <WikiBody doc={detailQuery.data} />}
        </article>
      </div>
    </section>
  );
}

function WikiBody({ doc }: { doc: WikiDocumentDetail }) {
  return (
    <>
      <h2>{doc.title}</h2>
      <p className="muted">{doc.path}</p>
      <MarkdownView content={doc.content} />
    </>
  );
}
