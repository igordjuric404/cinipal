import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useRef, useState } from "react";
import { can, useMe } from "../../auth/session";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import {
  addWikiComment,
  getWorldModelWiki,
  regenerateWorldModelWiki,
  type WikiServicePage,
  type WorldModelWiki,
} from "./api";
import { MarkdownView } from "./markdown";

export const WIKI_QUERY_KEY = ["knowledge", "wiki"] as const;

function formatTimestamp(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

const NODE_W = 136;
const NODE_H = 44;

export function WikiTab() {
  const me = useMe();
  const canWrite = can(me, "knowledge.write");
  const client = useQueryClient();

  const [selectedPageId, setSelectedPageId] = useState<string>("svc-orders");
  const [subTab, setSubTab] = useState<"doc" | "comments">("doc");
  const [selectedQuote, setSelectedQuote] = useState<string>("");
  const [commentQuote, setCommentQuote] = useState<string>("");
  const [commentBody, setCommentBody] = useState<string>("");
  const docContainerRef = useRef<HTMLDivElement | null>(null);
  const commentInputRef = useRef<HTMLTextAreaElement | null>(null);

  const query = useQuery({
    queryKey: WIKI_QUERY_KEY,
    queryFn: getWorldModelWiki,
  });

  const regenerateMutation = useMutation({
    mutationFn: regenerateWorldModelWiki,
    onSuccess: (updated) => {
      client.setQueryData<WorldModelWiki>(WIKI_QUERY_KEY, updated);
    },
  });

  const commentMutation = useMutation({
    mutationFn: ({ pageId, body, quote }: { pageId: string; body: string; quote: string | null }) =>
      addWikiComment(pageId, { body, quote }),
    onSuccess: (created, variables) => {
      client.setQueryData<WorldModelWiki>(WIKI_QUERY_KEY, (prev) => {
        if (!prev) return prev;
        return {
          ...prev,
          pages: prev.pages.map((page) =>
            page.id === variables.pageId ? { ...page, comments: [...page.comments, created] } : page,
          ),
        };
      });
      setCommentBody("");
      setCommentQuote("");
      setSelectedQuote("");
    },
  });

  const wiki = query.data;

  const activePage: WikiServicePage | null = useMemo(() => {
    if (!wiki || wiki.pages.length === 0) return null;
    return wiki.pages.find((p) => p.id === selectedPageId) ?? wiki.pages[0]!;
  }, [wiki, selectedPageId]);

  const nodeMap = useMemo(() => {
    const map = new Map<string, WorldModelWiki["nodes"][number]>();
    for (const node of wiki?.nodes ?? []) {
      map.set(node.id, node);
    }
    return map;
  }, [wiki]);

  const selectService = (idOrService: string) => {
    if (!wiki) return;
    const match = wiki.pages.find((p) => p.id === idOrService || p.service === idOrService);
    if (match) {
      setSelectedPageId(match.id);
      setSelectedQuote("");
    }
  };

  const captureSelection = () => {
    const selection = window.getSelection();
    if (!selection || selection.isCollapsed) {
      setSelectedQuote("");
      return;
    }
    const text = selection.toString().trim();
    if (!text) {
      setSelectedQuote("");
      return;
    }
    const container = docContainerRef.current;
    if (
      container &&
      selection.anchorNode &&
      !container.contains(selection.anchorNode) &&
      selection.focusNode &&
      !container.contains(selection.focusNode)
    ) {
      return;
    }
    setSelectedQuote(text.slice(0, 280));
  };

  const quoteInComment = (quoteText: string) => {
    setCommentQuote(quoteText);
    setSelectedQuote("");
    setSubTab("comments");
    window.getSelection()?.removeAllRanges();
    setTimeout(() => commentInputRef.current?.focus(), 0);
  };

  if (query.isPending) return <Loading label="Loading Production World Model" />;
  if (query.isError) return <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />;

  if (!wiki || !activePage) {
    return (
      <EmptyState title="No world model pages generated yet">
        Run a world model regeneration to discover services and dependencies from telemetry and repos.
      </EmptyState>
    );
  }

  const { regeneration } = wiki;

  return (
    <section className="knowledge-section" aria-label="Production World Model Wiki">
      <div className="knowledge-regen-bar" aria-label="Regeneration summary">
        <div className="knowledge-regen-meta">
          <div className="knowledge-doc-title-row">
            <strong>Production World Model</strong>
            <span className="knowledge-badge knowledge-badge-auto">Auto-created</span>
          </div>
          <span className="muted">
            Last run{" "}
            <time dateTime={regeneration.last_run_at} title={regeneration.last_run_at}>
              {formatTimestamp(regeneration.last_run_at)}
            </time>{" "}
            ({regeneration.duration_seconds}s)
          </span>
        </div>

        <div className="knowledge-regen-stats">
          <span className="knowledge-stat-chip knowledge-stat-add">+{regeneration.pages_added} added</span>
          <span className="knowledge-stat-chip knowledge-stat-upd">~{regeneration.pages_updated} updated</span>
          <span className="knowledge-stat-chip knowledge-stat-rem">-{regeneration.pages_removed} removed</span>
          {canWrite && (
            <button
              type="button"
              className="button"
              disabled={regenerateMutation.isPending}
              onClick={() => regenerateMutation.mutate()}
            >
              {regenerateMutation.isPending ? "Regenerating…" : "Regenerate"}
            </button>
          )}
        </div>
      </div>

      {regenerateMutation.isError && <ErrorNotice error={regenerateMutation.error} />}

      <div className="knowledge-card" aria-label="Service Dependency Topology Map">
        <div className="knowledge-topology-header">
          <div>
            <h2>Service Dependency Topology Map</h2>
            <p className="muted">Click any service node to inspect its auto-generated Wiki documentation.</p>
          </div>
          <div className="knowledge-topology-legend" aria-label="Topology health legend">
            <span className="knowledge-legend-item">
              <span className="knowledge-dot knowledge-dot-healthy" /> Healthy
            </span>
            <span className="knowledge-legend-item">
              <span className="knowledge-dot knowledge-dot-degraded" /> Degraded
            </span>
            <span className="knowledge-legend-item">
              <span className="knowledge-dot knowledge-dot-critical" /> Critical
            </span>
          </div>
        </div>

        <div className="knowledge-topology-wrap">
          <svg
            className="knowledge-topology-svg"
            viewBox="0 0 820 260"
            role="img"
            aria-label="Interactive service dependency topology graph"
          >
            <defs>
              <marker
                id="wiki-arrow"
                viewBox="0 0 10 10"
                refX="9"
                refY="5"
                markerWidth="6"
                markerHeight="6"
                orient="auto-start-reverse"
              >
                <path d="M 0 1 L 10 5 L 0 9 z" className="knowledge-topo-arrow" />
              </marker>
            </defs>

            {wiki.edges.map((edge) => {
              const from = nodeMap.get(edge.from);
              const to = nodeMap.get(edge.to);
              if (!from || !to) return null;
              const x1 = from.x + NODE_W / 2;
              const y1 = from.y;
              const x2 = to.x - NODE_W / 2 - 4;
              const y2 = to.y;
              const midX = (x1 + x2) / 2;
              const midY = (y1 + y2) / 2;
              const isRelated = activePage.id === edge.from || activePage.id === edge.to;
              return (
                <g key={`${edge.from}-${edge.to}`} className={isRelated ? "knowledge-topo-edge active" : "knowledge-topo-edge"}>
                  <path
                    d={`M ${x1} ${y1} C ${midX} ${y1}, ${midX} ${y2}, ${x2} ${y2}`}
                    fill="none"
                    markerEnd="url(#wiki-arrow)"
                  />
                  <text x={midX} y={midY - 6} textAnchor="middle" className="knowledge-topo-protocol">
                    {edge.protocol}
                  </text>
                </g>
              );
            })}

            {wiki.nodes.map((node) => {
              const isSelected = activePage.id === node.id;
              return (
                <g
                  key={node.id}
                  role="button"
                  tabIndex={0}
                  aria-label={`Inspect service ${node.service}`}
                  aria-pressed={isSelected}
                  className={`knowledge-topo-node knowledge-topo-tier-${node.tier} ${isSelected ? "selected" : ""}`}
                  transform={`translate(${node.x - NODE_W / 2}, ${node.y - NODE_H / 2})`}
                  onClick={() => selectService(node.id)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter" || event.key === " ") {
                      event.preventDefault();
                      selectService(node.id);
                    }
                  }}
                >
                  <rect width={NODE_W} height={NODE_H} rx={8} ry={8} className="knowledge-topo-rect" />
                  <circle
                    cx={14}
                    cy={NODE_H / 2}
                    r={4.5}
                    className={`knowledge-topo-dot knowledge-topo-dot-${node.health}`}
                  />
                  <text x={26} y={20} className="knowledge-topo-label">
                    {node.service}
                  </text>
                  <text x={26} y={35} className="knowledge-topo-sub">
                    {node.tier}
                  </text>
                </g>
              );
            })}
          </svg>
        </div>
      </div>

      <div className="knowledge-wiki-layout">
        <aside className="knowledge-tree" aria-label="Service wiki pages">
          <div className="knowledge-tree-title">Services ({wiki.pages.length})</div>
          <ul className="knowledge-wiki-nav">
            {wiki.pages.map((page) => (
              <li key={page.id}>
                <button
                  type="button"
                  className={`knowledge-wiki-nav-btn ${activePage.id === page.id ? "active" : ""}`}
                  onClick={() => selectService(page.id)}
                >
                  <span className="knowledge-wiki-nav-row">
                    <span className={`knowledge-dot knowledge-dot-${page.health}`} />
                    <span className="knowledge-file-title">{page.service}</span>
                  </span>
                  <span className="knowledge-wiki-nav-meta">
                    <span>{page.tier}</span>
                    {page.comments.length > 0 && <span>{page.comments.length} cmt</span>}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </aside>

        <article className="knowledge-doc-panel" aria-label={`Wiki page for ${activePage.service}`}>
          <div className="knowledge-doc-header">
            <div className="knowledge-doc-meta">
              <div className="knowledge-doc-title-row">
                <h2>{activePage.title}</h2>
                {activePage.auto_created && <span className="knowledge-badge knowledge-badge-auto">Auto-created</span>}
                <span className={`knowledge-badge knowledge-badge-health-${activePage.health}`}>
                  {activePage.health}
                </span>
              </div>
              <p className="muted">
                Owner: <strong>{activePage.owner}</strong> · Tier: {activePage.tier} · Updated{" "}
                {formatTimestamp(activePage.updated_at)}
              </p>
            </div>
          </div>

          <div className="knowledge-wiki-deps">
            <div>
              <span className="muted">Depends on: </span>
              {activePage.depends_on.length > 0 ? (
                activePage.depends_on.map((dep) => (
                  <button key={dep} type="button" className="knowledge-dep-chip" onClick={() => selectService(dep)}>
                    {dep}
                  </button>
                ))
              ) : (
                <span className="muted">None</span>
              )}
            </div>
            <div>
              <span className="muted">Called by: </span>
              {activePage.depended_by.length > 0 ? (
                activePage.depended_by.map((dep) => (
                  <button key={dep} type="button" className="knowledge-dep-chip" onClick={() => selectService(dep)}>
                    {dep}
                  </button>
                ))
              ) : (
                <span className="muted">Edge ingress</span>
              )}
            </div>
          </div>

          <div className="knowledge-subtabs" role="tablist" aria-label="Wiki page views">
            <button
              type="button"
              role="tab"
              className={`knowledge-subtab ${subTab === "doc" ? "active" : ""}`}
              aria-selected={subTab === "doc"}
              onClick={() => setSubTab("doc")}
            >
              Documentation
            </button>
            <button
              type="button"
              role="tab"
              className={`knowledge-subtab ${subTab === "comments" ? "active" : ""}`}
              aria-selected={subTab === "comments"}
              onClick={() => setSubTab("comments")}
            >
              Comments ({activePage.comments.length})
            </button>
          </div>

          {subTab === "doc" ? (
            <div>
              {selectedQuote ? (
                <div className="knowledge-quote-bar" role="region" aria-label="Selected text actions">
                  <span className="knowledge-quote-preview">“{selectedQuote}”</span>
                  <button type="button" className="button primary" onClick={() => quoteInComment(selectedQuote)}>
                    Quote in comment
                  </button>
                </div>
              ) : (
                <p className="knowledge-quote-hint muted">
                  Select any text in the documentation below to quote it in a comment.
                </p>
              )}

              <div
                ref={docContainerRef}
                className="knowledge-doc-body"
                onMouseUp={captureSelection}
                onKeyUp={captureSelection}
              >
                <MarkdownView content={activePage.markdown} />
              </div>
            </div>
          ) : (
            <div className="knowledge-comments-pane" aria-label="Wiki page comments">
              {commentMutation.isError && <ErrorNotice error={commentMutation.error} />}

              {activePage.comments.length === 0 ? (
                <EmptyState title="No comments yet">
                  Select text on the Documentation tab to quote a passage, or leave a note for the team below.
                </EmptyState>
              ) : (
                <ul className="knowledge-comment-list">
                  {activePage.comments.map((comment) => (
                    <li key={comment.id} className="knowledge-comment-card">
                      <div className="knowledge-comment-meta">
                        <strong>{comment.author}</strong>
                        <span className="knowledge-time">{formatTimestamp(comment.created_at)}</span>
                      </div>
                      {comment.quote && <blockquote className="knowledge-md-quote">{comment.quote}</blockquote>}
                      <p className="knowledge-proposal-text">{comment.body}</p>
                    </li>
                  ))}
                </ul>
              )}

              {canWrite && (
                <form
                  className="knowledge-form knowledge-subpanel"
                  onSubmit={(event) => {
                    event.preventDefault();
                    commentMutation.mutate({
                      pageId: activePage.id,
                      body: commentBody,
                      quote: commentQuote || null,
                    });
                  }}
                >
                  {commentQuote && (
                    <div className="knowledge-quoted-draft">
                      <blockquote className="knowledge-md-quote">{commentQuote}</blockquote>
                      <button type="button" className="button" onClick={() => setCommentQuote("")}>
                        Remove quote
                      </button>
                    </div>
                  )}
                  <label className="knowledge-field">
                    <span>Add a comment</span>
                    <textarea
                      ref={commentInputRef}
                      required
                      rows={3}
                      className="knowledge-textarea"
                      aria-label="Wiki comment body"
                      placeholder="Add context, flag stale architecture details, or note an upcoming migration…"
                      value={commentBody}
                      onChange={(event) => setCommentBody(event.target.value)}
                    />
                  </label>
                  <div className="knowledge-form-actions">
                    <button type="submit" className="button primary" disabled={commentMutation.isPending}>
                      {commentMutation.isPending ? "Posting…" : "Post comment"}
                    </button>
                  </div>
                </form>
              )}
            </div>
          )}
        </article>
      </div>
    </section>
  );
}
