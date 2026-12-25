import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";
import type { Page } from "../../api/client";
import { can, useMe } from "../../auth/session";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import {
  addDashboardGuidance,
  type DashboardGuidanceItem,
  getGuidanceDocument,
  type GuidanceDocument,
  listDashboardGuidance,
  reviewGuidanceSuggestion,
  updateDashboardGuidance,
  updateGuidanceDocument,
} from "./api";
import { DiffView, MarkdownView } from "./markdown";

export const GUIDANCE_QUERY_KEY = ["knowledge", "guidance"] as const;
export const DASHBOARD_GUIDANCE_QUERY_KEY = ["knowledge", "dashboards"] as const;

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

export function GuidanceTab() {
  const me = useMe();
  const canWrite = can(me, "knowledge.write");
  const client = useQueryClient();

  const [editingDoc, setEditingDoc] = useState(false);
  const [docDraft, setDocDraft] = useState("");
  const [docSaved, setDocSaved] = useState(false);
  const [diffMode, setDiffMode] = useState<"unified" | "split">("unified");
  const [pendingSugId, setPendingSugId] = useState<string | null>(null);

  // Dashboard guidance state
  const [showAddDashboard, setShowAddDashboard] = useState(false);
  const [dashName, setDashName] = useState("");
  const [dashProvider, setDashProvider] = useState<"grafana" | "datadog">("grafana");
  const [dashUrl, setDashUrl] = useState("");
  const [dashService, setDashService] = useState("orders-sync");
  const [editingDashId, setEditingDashId] = useState<string | null>(null);
  const [dashSummaryDraft, setDashSummaryDraft] = useState("");

  const guidanceQuery = useQuery({
    queryKey: GUIDANCE_QUERY_KEY,
    queryFn: getGuidanceDocument,
  });

  const dashboardsQuery = useQuery({
    queryKey: DASHBOARD_GUIDANCE_QUERY_KEY,
    queryFn: listDashboardGuidance,
  });

  const saveGuidance = useMutation({
    mutationFn: updateGuidanceDocument,
    onSuccess: (updated) => {
      client.setQueryData<GuidanceDocument>(GUIDANCE_QUERY_KEY, updated);
      setEditingDoc(false);
      setDocSaved(true);
    },
  });

  const reviewSuggestion = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: "accept" | "reject" }) =>
      reviewGuidanceSuggestion(id, decision),
    onMutate: ({ id }) => {
      setPendingSugId(id);
      setDocSaved(false);
    },
    onSuccess: (updated) => {
      client.setQueryData<GuidanceDocument>(GUIDANCE_QUERY_KEY, updated);
    },
    onSettled: () => {
      setPendingSugId(null);
    },
  });

  const createDashboard = useMutation({
    mutationFn: addDashboardGuidance,
    onSuccess: (created) => {
      client.setQueryData<Page<DashboardGuidanceItem>>(DASHBOARD_GUIDANCE_QUERY_KEY, (prev) =>
        prev ? { ...prev, items: [created, ...prev.items] } : { items: [created], next_cursor: null },
      );
      setShowAddDashboard(false);
      setDashName("");
      setDashUrl("");
    },
  });

  const saveDashboard = useMutation({
    mutationFn: ({ id, summary }: { id: string; summary: string }) => updateDashboardGuidance(id, { summary }),
    onSuccess: (updated) => {
      client.setQueryData<Page<DashboardGuidanceItem>>(DASHBOARD_GUIDANCE_QUERY_KEY, (prev) =>
        prev ? { ...prev, items: prev.items.map((item) => (item.id === updated.id ? updated : item)) } : prev,
      );
      setEditingDashId(null);
    },
  });

  if (guidanceQuery.isPending) return <Loading label="Loading Cinipal.md guidance" />;
  if (guidanceQuery.isError) return <ErrorNotice error={guidanceQuery.error} onRetry={() => void guidanceQuery.refetch()} />;

  const guidance = guidanceQuery.data;
  const pendingSuggestions = guidance.suggestions.filter((s) => s.status === "pending");
  const dashboards = dashboardsQuery.data?.items ?? [];

  return (
    <section className="knowledge-section" aria-label="Organization guidance and dashboards">
      <div className="knowledge-guidance-grid">
        <div className="knowledge-card" aria-label="Cinipal.md guidance document">
          <div className="knowledge-doc-header">
            <div>
              <div className="knowledge-doc-title-row">
                <h2>{guidance.path}</h2>
                <span className="knowledge-badge knowledge-badge-service">Org guidance</span>
              </div>
              <p className="muted">
                Updated {formatTimestamp(guidance.updated_at)} by {guidance.updated_by}
              </p>
            </div>
            {canWrite && !editingDoc && (
              <button
                type="button"
                className="button primary"
                onClick={() => {
                  setDocDraft(guidance.content);
                  setEditingDoc(true);
                  setDocSaved(false);
                }}
              >
                Edit Cinipal.md
              </button>
            )}
          </div>

          {saveGuidance.isError && <ErrorNotice error={saveGuidance.error} />}
          {docSaved && (
            <div className="knowledge-inline-status" role="status">
              Saved Cinipal.md
            </div>
          )}

          {editingDoc ? (
            <form
              className="knowledge-form"
              onSubmit={(event) => {
                event.preventDefault();
                saveGuidance.mutate(docDraft);
              }}
            >
              <label className="knowledge-field">
                <span>Guidance Markdown</span>
                <textarea
                  className="knowledge-textarea"
                  rows={14}
                  aria-label="Edit Cinipal.md content"
                  value={docDraft}
                  onChange={(event) => setDocDraft(event.target.value)}
                />
              </label>
              <div className="knowledge-form-actions">
                <button type="submit" className="button primary" disabled={saveGuidance.isPending}>
                  {saveGuidance.isPending ? "Saving…" : "Save Cinipal.md"}
                </button>
                <button type="button" className="button" onClick={() => setEditingDoc(false)}>
                  Cancel
                </button>
              </div>
            </form>
          ) : (
            <MarkdownView content={guidance.content} className="knowledge-doc-body" />
          )}
        </div>

        <div className="knowledge-card" aria-label="AI-suggested guidance edits">
          <div className="knowledge-doc-header">
            <div>
              <h2>AI-suggested edits</h2>
              <p className="muted">
                {pendingSuggestions.length > 0
                  ? `${pendingSuggestions.length} pending inline diff${pendingSuggestions.length === 1 ? "" : "s"} to review.`
                  : "All suggested guidance edits have been reviewed."}
              </p>
            </div>
          </div>

          {reviewSuggestion.isError && <ErrorNotice error={reviewSuggestion.error} />}

          {guidance.suggestions.length === 0 ? (
            <EmptyState title="No AI suggestions yet">
              Cinipal proposes inline updates to Cinipal.md when investigations uncover repeatable rules.
            </EmptyState>
          ) : (
            <ul className="knowledge-suggestion-list">
              {guidance.suggestions.map((sug) => {
                const isSaving = reviewSuggestion.isPending && pendingSugId === sug.id;
                return (
                  <li key={sug.id} className="knowledge-suggestion-card">
                    <div className="knowledge-proposal-top">
                      <div>
                        <strong className="knowledge-file-title">{sug.title}</strong>
                        <p className="knowledge-lead">{sug.rationale}</p>
                      </div>
                      <span
                        className={`knowledge-badge knowledge-badge-${
                          sug.status === "accepted" ? "approved" : sug.status
                        }`}
                      >
                        {sug.status === "accepted" ? "Accepted" : sug.status === "rejected" ? "Rejected" : "Pending"}
                      </span>
                    </div>

                    <DiffView diff={sug.diff} mode={diffMode} onModeChange={setDiffMode} />

                    <div className="knowledge-proposal-footer">
                      <span className="muted">
                        From{" "}
                        <Link to={`/investigations/${sug.investigation_id}`}>{sug.investigation_id}</Link>
                      </span>
                      {sug.status === "pending" && canWrite && (
                        <div className="knowledge-proposal-actions">
                          <button
                            type="button"
                            className="button primary"
                            disabled={isSaving}
                            onClick={() => reviewSuggestion.mutate({ id: sug.id, decision: "accept" })}
                          >
                            {isSaving ? "Applying…" : "Accept diff"}
                          </button>
                          <button
                            type="button"
                            className="button"
                            disabled={isSaving}
                            onClick={() => reviewSuggestion.mutate({ id: sug.id, decision: "reject" })}
                          >
                            Reject
                          </button>
                        </div>
                      )}
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </div>

      <div className="knowledge-card" aria-label="Dashboard guidance">
        <div className="knowledge-doc-header">
          <div>
            <h2>Dashboard guidance</h2>
            <p className="muted">
              Register Grafana or Datadog dashboards so Cinipal generates panel triage guidance and knows where to look.
            </p>
          </div>
          {canWrite && (
            <button
              type="button"
              className="button primary"
              onClick={() => setShowAddDashboard((prev) => !prev)}
            >
              {showAddDashboard ? "Close form" : "Add dashboard"}
            </button>
          )}
        </div>

        {(createDashboard.isError || saveDashboard.isError) && (
          <ErrorNotice error={createDashboard.error ?? saveDashboard.error} />
        )}

        {showAddDashboard && (
          <form
            className="knowledge-form knowledge-subpanel"
            onSubmit={(event) => {
              event.preventDefault();
              createDashboard.mutate({
                name: dashName,
                provider: dashProvider,
                url: dashUrl,
                service: dashService,
              });
            }}
          >
            <div className="knowledge-form-row">
              <label className="knowledge-field">
                <span>Dashboard name</span>
                <input
                  type="text"
                  required
                  className="knowledge-input"
                  aria-label="Dashboard name"
                  placeholder="e.g. Checkout Latency Overview"
                  value={dashName}
                  onChange={(event) => setDashName(event.target.value)}
                />
              </label>
              <label className="knowledge-field">
                <span>Provider</span>
                <select
                  className="knowledge-select"
                  aria-label="Dashboard provider"
                  value={dashProvider}
                  onChange={(event) => setDashProvider(event.target.value as "grafana" | "datadog")}
                >
                  <option value="grafana">Grafana</option>
                  <option value="datadog">Datadog</option>
                </select>
              </label>
              <label className="knowledge-field">
                <span>Service</span>
                <input
                  type="text"
                  required
                  className="knowledge-input"
                  aria-label="Dashboard service"
                  value={dashService}
                  onChange={(event) => setDashService(event.target.value)}
                />
              </label>
            </div>
            <label className="knowledge-field">
              <span>Dashboard URL</span>
              <input
                type="url"
                required
                className="knowledge-input"
                aria-label="Dashboard URL"
                placeholder="https://grafana.internal/d/..."
                value={dashUrl}
                onChange={(event) => setDashUrl(event.target.value)}
              />
            </label>
            <div className="knowledge-form-actions">
              <button type="submit" className="button primary" disabled={createDashboard.isPending}>
                {createDashboard.isPending ? "Generating summary…" : "Add & generate summary"}
              </button>
              <button type="button" className="button" onClick={() => setShowAddDashboard(false)}>
                Cancel
              </button>
            </div>
          </form>
        )}

        {dashboardsQuery.isPending ? (
          <Loading label="Loading dashboard guidance" />
        ) : dashboardsQuery.isError ? (
          <ErrorNotice error={dashboardsQuery.error} onRetry={() => void dashboardsQuery.refetch()} />
        ) : dashboards.length === 0 ? (
          <EmptyState title="No dashboards added yet">
            Add a Grafana or Datadog dashboard to generate investigation guidance automatically.
          </EmptyState>
        ) : (
          <ul className="knowledge-dashboard-list">
            {dashboards.map((dash) => {
              const isEditing = editingDashId === dash.id;
              return (
                <li key={dash.id} className="knowledge-dashboard-card">
                  <div className="knowledge-proposal-top">
                    <div>
                      <div className="knowledge-doc-title-row">
                        <strong className="knowledge-file-title">{dash.name}</strong>
                        <span className={`knowledge-badge knowledge-badge-${dash.provider === "grafana" ? "incident" : "runbook"}`}>
                          {dash.provider === "grafana" ? "Grafana" : "Datadog"}
                        </span>
                        <span className="knowledge-badge knowledge-badge-service">{dash.service}</span>
                      </div>
                      <a href={dash.url} target="_blank" rel="noreferrer" className="knowledge-code">
                        {dash.url}
                      </a>
                    </div>
                    {canWrite && !isEditing && (
                      <button
                        type="button"
                        className="button"
                        onClick={() => {
                          setEditingDashId(dash.id);
                          setDashSummaryDraft(dash.summary);
                        }}
                      >
                        Edit summary
                      </button>
                    )}
                  </div>

                  {isEditing ? (
                    <form
                      className="knowledge-form"
                      onSubmit={(event) => {
                        event.preventDefault();
                        saveDashboard.mutate({ id: dash.id, summary: dashSummaryDraft });
                      }}
                    >
                      <label className="knowledge-field">
                        <span>Generated summary</span>
                        <textarea
                          className="knowledge-textarea"
                          rows={4}
                          aria-label={`Edit summary for ${dash.name}`}
                          value={dashSummaryDraft}
                          onChange={(event) => setDashSummaryDraft(event.target.value)}
                        />
                      </label>
                      <div className="knowledge-form-actions">
                        <button type="submit" className="button primary" disabled={saveDashboard.isPending}>
                          {saveDashboard.isPending ? "Saving…" : "Save summary"}
                        </button>
                        <button type="button" className="button" onClick={() => setEditingDashId(null)}>
                          Cancel
                        </button>
                      </div>
                    </form>
                  ) : (
                    <p className="knowledge-proposal-text">{dash.summary}</p>
                  )}

                  <div className="knowledge-rule-chips">
                    {dash.key_panels.map((panel) => (
                      <span key={panel} className="knowledge-rule-chip">
                        {panel}
                      </span>
                    ))}
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </section>
  );
}
