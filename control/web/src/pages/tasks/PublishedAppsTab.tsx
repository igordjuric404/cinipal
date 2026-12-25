import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { useFormatTime } from "../../app/time";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import {
  createAppFromTemplate,
  getPublishedApps,
  publishApp,
  type PublishedApp,
  rollbackAppVersion,
  toggleAppPin,
} from "./api";

export function PublishedAppsTab() {
  const queryClient = useQueryClient();
  const formatTime = useFormatTime();

  const [search, setSearch] = useState("");
  const [category, setCategory] = useState<string>("");
  const [openHistory, setOpenHistory] = useState<Record<string, boolean>>({ "app-301": true });
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [statusNote, setStatusNote] = useState<string | null>(null);

  const appsQuery = useQuery({
    queryKey: ["apps", "gallery"],
    queryFn: getPublishedApps,
  });

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["apps", "gallery"] });
  };

  const pinMutation = useMutation({
    mutationFn: ({ id, pinned }: { id: string; pinned: boolean }) => toggleAppPin(id, pinned),
    onSuccess: (updated) => {
      setStatusNote(`${updated.name} ${updated.pinned ? "pinned to top" : "unpinned"}.`);
      invalidate();
    },
  });

  const publishMutation = useMutation({
    mutationFn: ({ id, published }: { id: string; published: boolean }) => publishApp(id, published),
    onSuccess: (updated) => {
      setStatusNote(
        updated.published
          ? `Published ${updated.name}. Share link is now active.`
          : `Unpublished ${updated.name}. Share link disabled.`,
      );
      invalidate();
    },
  });

  const rollbackMutation = useMutation({
    mutationFn: ({ id, version }: { id: string; version: string }) => rollbackAppVersion(id, version),
    onSuccess: (updated, vars) => {
      setStatusNote(`Rolled back ${updated.name} to ${vars.version} (now active as ${updated.active_version}).`);
      invalidate();
    },
  });

  const templateMutation = useMutation({
    mutationFn: (templateId: string) => createAppFromTemplate(templateId),
    onSuccess: (created) => {
      setStatusNote(`Created and published "${created.name}" from starter template.`);
      setOpenHistory((prev) => ({ ...prev, [created.id]: true }));
      invalidate();
    },
  });

  const filteredApps = useMemo(() => {
    const apps = appsQuery.data?.apps ?? [];
    const q = search.trim().toLowerCase();
    return apps.filter((app) => {
      if (category && app.category !== category) return false;
      if (q) {
        const hay = `${app.name} ${app.description} ${app.category} ${app.author}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [appsQuery.data?.apps, search, category]);

  const handleCopyShareLink = (app: PublishedApp) => {
    if (navigator.clipboard?.writeText) {
      void navigator.clipboard.writeText(app.share_url).catch(() => undefined);
    }
    setCopiedId(app.id);
    setStatusNote(`Share link copied: ${app.share_url}`);
    window.setTimeout(() => setCopiedId((prev) => (prev === app.id ? null : prev)), 2500);
  };

  if (appsQuery.isPending) return <Loading label="Loading published apps" />;
  if (appsQuery.isError) {
    return <ErrorNotice error={appsQuery.error} onRetry={() => void appsQuery.refetch()} />;
  }

  return (
    <div className="apps-section">
      {statusNote && (
        <div className="tasks-banner" role="status">
          <span>{statusNote}</span>
        </div>
      )}

      <section className="tasks-filters" aria-label="Filter published apps">
        <div className="tasks-filter-field is-grow">
          <label htmlFor="apps-search">Search apps</label>
          <input
            id="apps-search"
            type="search"
            className="tasks-input"
            placeholder="Search published apps by name, category, or author…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <div className="tasks-filter-field">
          <label htmlFor="apps-category">Category</label>
          <select
            id="apps-category"
            className="tasks-select"
            value={category}
            onChange={(e) => setCategory(e.target.value)}
          >
            <option value="">All categories</option>
            <option value="Dashboard">Dashboard</option>
            <option value="SLO Tracker">SLO Tracker</option>
            <option value="Runbook App">Runbook App</option>
            <option value="Triage Tool">Triage Tool</option>
          </select>
        </div>
      </section>

      <section aria-label="Published apps gallery" style={{ display: "grid", gap: 12 }}>
        <div className="task-panel-header">
          <h2>App gallery ({filteredApps.length})</h2>
          <span className="muted" style={{ fontSize: 13 }}>
            Pinned apps stay at the top for your workspace
          </span>
        </div>

        {filteredApps.length === 0 ? (
          <EmptyState title="No published apps match these filters">
            Clear your filter or create an app from one of the starter templates below.
          </EmptyState>
        ) : (
          <div className="apps-grid">
            {filteredApps.map((app) => {
              const historyOpen = Boolean(openHistory[app.id]);
              return (
                <article key={app.id} className={`app-card ${app.pinned ? "is-pinned" : ""}`}>
                  <div className="app-card-head">
                    <div style={{ display: "grid", gap: 6 }}>
                      <div className="task-card-badges">
                        {app.pinned && <span className="task-pill task-status-active">Pinned</span>}
                        <span className="task-pill">{app.category}</span>
                        <span className="task-code-pill">{app.active_version}</span>
                        <span className={`task-pill ${app.published ? "task-run-succeeded" : "task-status-paused"}`}>
                          {app.published ? "Published" : "Draft"}
                        </span>
                      </div>
                      <h3 className="app-card-title">{app.name}</h3>
                    </div>
                  </div>

                  <p className="task-desc">{app.description}</p>

                  <div className="task-meta-row">
                    <span>By {app.author}</span>
                    <span>
                      {app.views_30d} views · Updated {formatTime(app.updated_at)}
                    </span>
                  </div>

                  {app.published && (
                    <div className="app-share-box">
                      <span className="app-share-url" title={app.share_url}>
                        {app.share_url}
                      </span>
                      <button
                        type="button"
                        className="button small"
                        onClick={() => handleCopyShareLink(app)}
                      >
                        {copiedId === app.id ? "Copied" : "Copy link"}
                      </button>
                    </div>
                  )}

                  <div className="app-card-actions">
                    <button
                      type="button"
                      className="button small"
                      disabled={pinMutation.isPending}
                      onClick={() => pinMutation.mutate({ id: app.id, pinned: !app.pinned })}
                    >
                      {app.pinned ? "Unpin" : "Pin to top"}
                    </button>
                    <button
                      type="button"
                      className="button small primary"
                      disabled={publishMutation.isPending}
                      onClick={() => publishMutation.mutate({ id: app.id, published: !app.published })}
                    >
                      {app.published ? "Unpublish" : "Publish & share"}
                    </button>
                    <button
                      type="button"
                      className="button small"
                      aria-expanded={historyOpen}
                      onClick={() => setOpenHistory((prev) => ({ ...prev, [app.id]: !historyOpen }))}
                    >
                      {historyOpen ? "Hide versions" : `Version history (${app.versions.length})`}
                    </button>
                  </div>

                  {historyOpen && (
                    <div className="app-versions" aria-label={`Version history for ${app.name}`}>
                      {app.versions.map((ver) => {
                        const isActive = ver.version === app.active_version;
                        return (
                          <div key={ver.version} className={`app-version-row ${isActive ? "is-active" : ""}`}>
                            <div style={{ display: "grid", gap: 3 }}>
                              <div className="task-card-badges">
                                <strong>{ver.version}</strong>
                                {isActive && <span className="task-pill task-status-active">Active</span>}
                                <span className="muted" style={{ fontSize: 12 }}>
                                  {ver.author} · {formatTime(ver.created_at)}
                                </span>
                              </div>
                              <p style={{ fontSize: 13 }}>{ver.summary}</p>
                            </div>
                            {!isActive && (
                              <button
                                type="button"
                                className="button small"
                                disabled={rollbackMutation.isPending}
                                onClick={() => rollbackMutation.mutate({ id: app.id, version: ver.version })}
                              >
                                Rollback to {ver.version}
                              </button>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  )}
                </article>
              );
            })}
          </div>
        )}
      </section>

      <section aria-label="Starter templates" style={{ display: "grid", gap: 12 }}>
        <div className="task-panel-header">
          <h2>Starter templates</h2>
          <span className="muted" style={{ fontSize: 13 }}>
            Launch a ready-to-share operational app in one click
          </span>
        </div>

        <div className="apps-grid">
          {appsQuery.data.templates.map((tpl) => (
            <article key={tpl.id} className="app-template-card">
              <div style={{ display: "grid", gap: 8 }}>
                <div className="task-card-badges">
                  <span className="task-pill">{tpl.category}</span>
                  <span className="task-dest-chip">Starter template</span>
                </div>
                <h3 className="app-card-title">{tpl.name}</h3>
                <p className="task-desc">{tpl.description}</p>
                <div className="app-template-highlights">
                  {tpl.highlights.map((item) => (
                    <span key={item} className="task-dest-chip">
                      {item}
                    </span>
                  ))}
                </div>
              </div>
              <div>
                <button
                  type="button"
                  className="button primary"
                  disabled={templateMutation.isPending}
                  onClick={() => templateMutation.mutate(tpl.id)}
                >
                  Use template
                </button>
              </div>
            </article>
          ))}
        </div>
      </section>
    </div>
  );
}
