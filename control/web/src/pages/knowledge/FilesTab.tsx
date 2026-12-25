import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type ChangeEvent, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router";
import type { Page } from "../../api/client";
import type { KnowledgeFile } from "../../api/knowledge";
import { can, useMe } from "../../auth/session";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import {
  createKnowledgeFile,
  type KnowledgeFileDetail,
  listAlertRules,
  listKnowledgeFilesDetail,
  updateKnowledgeFile,
} from "./api";
import { MarkdownView } from "./markdown";

export const KNOWLEDGE_FILES_QUERY_KEY = ["knowledge", "files"] as const;
const ALERT_RULES_QUERY_KEY = ["knowledge", "alert-rules"] as const;

type FileKind = KnowledgeFile["kind"];

const ALL_KINDS: FileKind[] = ["service", "runbook", "incident"];

const KIND_LABELS: Record<FileKind, string> = {
  service: "Service",
  runbook: "Runbook",
  incident: "Incident",
};

function formatDate(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return new Intl.DateTimeFormat(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  }).format(date);
}

function folderOf(path: string): string {
  const idx = path.lastIndexOf("/");
  return idx === -1 ? "root" : path.slice(0, idx);
}

function inferKindFromPath(path: string): FileKind {
  if (path.startsWith("services/")) return "service";
  if (path.startsWith("incidents/")) return "incident";
  return "runbook";
}

function titleFromFilename(filename: string, content: string): string {
  const heading = /^#\s+(.+)$/m.exec(content);
  if (heading?.[1]?.trim()) return heading[1].trim();
  return filename
    .replace(/\.md$/i, "")
    .split(/[-_]+/)
    .filter(Boolean)
    .map((part) => part[0]!.toUpperCase() + part.slice(1))
    .join(" ");
}

export function FilesTab() {
  const me = useMe();
  const canWrite = can(me, "knowledge.write");
  const client = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();
  const rawKind = searchParams.get("kind") ?? "";
  const kindFilter = (ALL_KINDS as string[]).includes(rawKind) ? (rawKind as FileKind) : "";
  const searchFilter = searchParams.get("q") ?? "";

  const [selectedFolder, setSelectedFolder] = useState<string>("");
  const [collapsedFolders, setCollapsedFolders] = useState<Record<string, boolean>>({});
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [editorMode, setEditorMode] = useState<"view" | "edit" | "create">("view");

  // Edit / create draft state
  const [draftTitle, setDraftTitle] = useState("");
  const [draftPath, setDraftPath] = useState("");
  const [draftKind, setDraftKind] = useState<FileKind>("runbook");
  const [draftContent, setDraftContent] = useState("");
  const [draftRules, setDraftRules] = useState<string[]>([]);
  const [savedBanner, setSavedBanner] = useState<string | null>(null);
  const uploadInputRef = useRef<HTMLInputElement | null>(null);

  const query = useQuery({
    queryKey: KNOWLEDGE_FILES_QUERY_KEY,
    queryFn: listKnowledgeFilesDetail,
  });

  const alertRulesQuery = useQuery({
    queryKey: ALERT_RULES_QUERY_KEY,
    queryFn: listAlertRules,
  });

  const createMutation = useMutation({
    mutationFn: createKnowledgeFile,
    onSuccess: (created) => {
      client.setQueryData<Page<KnowledgeFileDetail>>(KNOWLEDGE_FILES_QUERY_KEY, (prev) =>
        prev ? { ...prev, items: [created, ...prev.items] } : { items: [created], next_cursor: null },
      );
      setSelectedId(created.id);
      setEditorMode("view");
      setSavedBanner(`Created ${created.path}`);
    },
  });

  const updateMutation = useMutation({
    mutationFn: ({ id, input }: { id: string; input: Parameters<typeof updateKnowledgeFile>[1] }) =>
      updateKnowledgeFile(id, input),
    onSuccess: (updated) => {
      client.setQueryData<Page<KnowledgeFileDetail>>(KNOWLEDGE_FILES_QUERY_KEY, (prev) =>
        prev ? { ...prev, items: prev.items.map((item) => (item.id === updated.id ? updated : item)) } : prev,
      );
      setEditorMode("view");
      setSavedBanner(`Saved ${updated.path}`);
    },
  });

  const allFiles = query.data?.items ?? [];

  const folderGroups = useMemo(() => {
    const map = new Map<string, KnowledgeFileDetail[]>();
    for (const file of allFiles) {
      const folder = folderOf(file.path);
      const bucket = map.get(folder) ?? [];
      bucket.push(file);
      map.set(folder, bucket);
    }
    return Array.from(map.entries()).sort(([a], [b]) => a.localeCompare(b));
  }, [allFiles]);

  const filteredFiles = useMemo(() => {
    const term = searchFilter.trim().toLowerCase();
    return allFiles.filter((file) => {
      if (selectedFolder && folderOf(file.path) !== selectedFolder) return false;
      if (kindFilter && file.kind !== kindFilter) return false;
      if (
        term &&
        !file.title.toLowerCase().includes(term) &&
        !file.path.toLowerCase().includes(term) &&
        !file.linked_alert_rules.some((rule) => rule.toLowerCase().includes(term))
      ) {
        return false;
      }
      return true;
    });
  }, [allFiles, selectedFolder, kindFilter, searchFilter]);

  const selectedFile = useMemo(
    () => allFiles.find((file) => file.id === selectedId) ?? null,
    [allFiles, selectedId],
  );

  const openDocument = (file: KnowledgeFileDetail) => {
    setSelectedId(file.id);
    setEditorMode("view");
    setSavedBanner(null);
  };

  const startEdit = (file: KnowledgeFileDetail) => {
    setSelectedId(file.id);
    setDraftTitle(file.title);
    setDraftPath(file.path);
    setDraftKind(file.kind);
    setDraftContent(file.content);
    setDraftRules(file.linked_alert_rules);
    setEditorMode("edit");
    setSavedBanner(null);
  };

  const startCreate = () => {
    const defaultFolder = selectedFolder && selectedFolder !== "root" ? selectedFolder : "runbooks";
    setDraftTitle("");
    setDraftPath(`${defaultFolder}/new-document.md`);
    setDraftKind(inferKindFromPath(`${defaultFolder}/`));
    setDraftContent("# New Document\n\n## Overview\n\nDescribe triage steps and verification checks.\n");
    setDraftRules([]);
    setEditorMode("create");
    setSavedBanner(null);
  };

  const handleUpload = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    const text = typeof file.text === "function" ? await file.text() : await new Response(file).text();
    const folder = selectedFolder && selectedFolder !== "root" ? selectedFolder : "runbooks";
    const path = `${folder}/${file.name.endsWith(".md") ? file.name : `${file.name}.md`}`;
    createMutation.mutate({
      title: titleFromFilename(file.name, text),
      path,
      kind: inferKindFromPath(path),
      content: text,
      linked_alert_rules: [],
    });
  };

  const toggleDraftRule = (ruleName: string) => {
    setDraftRules((prev) => (prev.includes(ruleName) ? prev.filter((r) => r !== ruleName) : [...prev, ruleName]));
  };

  const quickToggleAlertRule = (file: KnowledgeFileDetail, ruleName: string) => {
    const nextRules = file.linked_alert_rules.includes(ruleName)
      ? file.linked_alert_rules.filter((r) => r !== ruleName)
      : [...file.linked_alert_rules, ruleName];
    updateMutation.mutate({ id: file.id, input: { linked_alert_rules: nextRules } });
  };

  const setFilter = (key: "kind" | "q", value: string) => {
    const next = new URLSearchParams(searchParams);
    if (value) next.set(key, value);
    else next.delete(key);
    setSearchParams(next, { replace: true });
  };

  const clearFilters = () => {
    setSelectedFolder("");
    const next = new URLSearchParams(searchParams);
    next.delete("kind");
    next.delete("q");
    setSearchParams(next, { replace: true });
  };

  if (query.isPending) return <Loading label="Loading knowledge files" />;
  if (query.isError) return <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />;

  if (allFiles.length === 0 && editorMode !== "create") {
    return (
      <EmptyState title="No knowledge files yet">
        Service cards, runbooks, and incident notes for your organization will appear here.
      </EmptyState>
    );
  }

  const hasFilters = Boolean(kindFilter || searchFilter.trim() || selectedFolder);
  const availableAlertRules = alertRulesQuery.data?.items ?? [];

  return (
    <section className="knowledge-section" aria-label="Knowledge files">
      <div className="knowledge-section-header">
        <p className="knowledge-lead">
          Organization service cards, runbooks, and incident notes. Browse the folder tree, edit Markdown in place, or
          link runbooks to alert rules.
        </p>
        {canWrite && (
          <div className="knowledge-header-actions">
            <button type="button" className="button primary" onClick={startCreate}>
              New document
            </button>
            <button type="button" className="button" onClick={() => uploadInputRef.current?.click()}>
              Upload .md
            </button>
            <input
              ref={uploadInputRef}
              type="file"
              accept=".md,.markdown,text/markdown"
              aria-label="Upload markdown file"
              className="knowledge-sr-file"
              onChange={(event) => void handleUpload(event)}
            />
          </div>
        )}
      </div>

      {(createMutation.isError || updateMutation.isError) && (
        <ErrorNotice error={createMutation.error ?? updateMutation.error} />
      )}
      {savedBanner && (
        <div className="knowledge-inline-status" role="status">
          {savedBanner}
        </div>
      )}

      <div className="knowledge-files-layout">
        <aside className="knowledge-tree" aria-label="Folder tree">
          <div className="knowledge-tree-title">Folders</div>
          <button
            type="button"
            className={`knowledge-tree-root ${selectedFolder === "" ? "active" : ""}`}
            onClick={() => setSelectedFolder("")}
          >
            <span>All files</span>
            <span className="knowledge-tree-count">{allFiles.length}</span>
          </button>

          <ul className="knowledge-tree-list">
            {folderGroups.map(([folder, files]) => {
              const collapsed = Boolean(collapsedFolders[folder]);
              return (
                <li key={folder} className="knowledge-tree-group">
                  <div className="knowledge-tree-folder-row">
                    <button
                      type="button"
                      className="knowledge-tree-chevron"
                      aria-label={`${collapsed ? "Expand" : "Collapse"} ${folder}`}
                      aria-expanded={!collapsed}
                      onClick={() =>
                        setCollapsedFolders((prev) => ({
                          ...prev,
                          [folder]: !prev[folder],
                        }))
                      }
                    >
                      {collapsed ? "▸" : "▾"}
                    </button>
                    <button
                      type="button"
                      className={`knowledge-tree-folder ${selectedFolder === folder ? "active" : ""}`}
                      onClick={() => setSelectedFolder(selectedFolder === folder ? "" : folder)}
                    >
                      <span>{folder}/</span>
                      <span className="knowledge-tree-count">{files.length}</span>
                    </button>
                  </div>
                  {!collapsed && (
                    <ul className="knowledge-tree-files">
                      {files.map((file) => (
                        <li key={file.id}>
                          <button
                            type="button"
                            className={`knowledge-tree-file ${selectedId === file.id ? "active" : ""}`}
                            onClick={() => openDocument(file)}
                          >
                            <span className="knowledge-tree-file-name">{file.path.split("/").pop()}</span>
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}
                </li>
              );
            })}
          </ul>
        </aside>

        <div className="knowledge-files-main">
          <div className="knowledge-filters" role="search" aria-label="Filter knowledge files">
            <label className="knowledge-filter">
              <span>Kind</span>
              <select
                className="knowledge-select"
                aria-label="Filter by kind"
                value={kindFilter}
                onChange={(event) => setFilter("kind", event.target.value)}
              >
                <option value="">All kinds</option>
                {ALL_KINDS.map((kind) => (
                  <option key={kind} value={kind}>
                    {KIND_LABELS[kind]}
                  </option>
                ))}
              </select>
            </label>

            <label className="knowledge-filter">
              <span>Search</span>
              <input
                type="search"
                className="knowledge-input"
                aria-label="Search knowledge files"
                placeholder="Filter by title, path, or alert rule"
                value={searchFilter}
                onChange={(event) => setFilter("q", event.target.value)}
              />
            </label>

            {hasFilters && (
              <button type="button" className="button" onClick={clearFilters}>
                Clear filters
              </button>
            )}
          </div>

          {filteredFiles.length === 0 ? (
            <EmptyState title="No matching knowledge files">No files match the current filter.</EmptyState>
          ) : (
            <div className="knowledge-table-wrap">
              <table className="knowledge-table">
                <thead>
                  <tr>
                    <th scope="col">Document</th>
                    <th scope="col">Kind</th>
                    <th scope="col">Alert rules</th>
                    <th scope="col">Updated by</th>
                    <th scope="col">Updated</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredFiles.map((file) => (
                    <tr
                      key={file.id}
                      className={selectedId === file.id ? "knowledge-row-selected" : ""}
                      onClick={() => openDocument(file)}
                    >
                      <td>
                        <div className="knowledge-file-name">
                          <button
                            type="button"
                            className="knowledge-file-link"
                            onClick={(event) => {
                              event.stopPropagation();
                              openDocument(file);
                            }}
                          >
                            {file.title}
                          </button>
                          <code className="knowledge-code">{file.path}</code>
                        </div>
                      </td>
                      <td>
                        <span className={`knowledge-badge knowledge-badge-${file.kind}`}>{KIND_LABELS[file.kind]}</span>
                      </td>
                      <td>
                        {file.linked_alert_rules.length > 0 ? (
                          <div className="knowledge-rule-chips">
                            {file.linked_alert_rules.map((rule) => (
                              <span key={rule} className="knowledge-rule-chip">
                                {rule}
                              </span>
                            ))}
                          </div>
                        ) : (
                          <span className="muted">—</span>
                        )}
                      </td>
                      <td>{file.updated_by}</td>
                      <td className="knowledge-time">
                        <time dateTime={file.updated_at} title={file.updated_at}>
                          {formatDate(file.updated_at)}
                        </time>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {editorMode === "create" && (
            <div className="knowledge-doc-panel" aria-label="New document editor">
              <div className="knowledge-doc-header">
                <div>
                  <h2>Create new document</h2>
                  <p className="muted">Write Markdown directly into the organization knowledge bank.</p>
                </div>
                <button type="button" className="button" onClick={() => setEditorMode("view")}>
                  Cancel
                </button>
              </div>
              <form
                className="knowledge-form"
                onSubmit={(event) => {
                  event.preventDefault();
                  createMutation.mutate({
                    title: draftTitle,
                    path: draftPath,
                    kind: draftKind,
                    content: draftContent,
                    linked_alert_rules: draftKind === "runbook" ? draftRules : [],
                  });
                }}
              >
                <div className="knowledge-form-row">
                  <label className="knowledge-field">
                    <span>Title</span>
                    <input
                      type="text"
                      required
                      className="knowledge-input"
                      aria-label="Document title"
                      placeholder="e.g. Queue consumer stalled"
                      value={draftTitle}
                      onChange={(event) => setDraftTitle(event.target.value)}
                    />
                  </label>
                  <label className="knowledge-field">
                    <span>Path</span>
                    <input
                      type="text"
                      required
                      className="knowledge-input"
                      aria-label="Document path"
                      value={draftPath}
                      onChange={(event) => setDraftPath(event.target.value)}
                    />
                  </label>
                  <label className="knowledge-field">
                    <span>Kind</span>
                    <select
                      className="knowledge-select"
                      aria-label="Document kind"
                      value={draftKind}
                      onChange={(event) => setDraftKind(event.target.value as FileKind)}
                    >
                      {ALL_KINDS.map((kind) => (
                        <option key={kind} value={kind}>
                          {KIND_LABELS[kind]}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>

                {draftKind === "runbook" && availableAlertRules.length > 0 && (
                  <fieldset className="knowledge-rule-fieldset">
                    <legend>Linked alert rules</legend>
                    <div className="knowledge-rule-picker">
                      {availableAlertRules.map((rule) => (
                        <label key={rule.id} className="knowledge-rule-option">
                          <input
                            type="checkbox"
                            checked={draftRules.includes(rule.name)}
                            onChange={() => toggleDraftRule(rule.name)}
                          />
                          <span>{rule.name}</span>
                          <span className="muted">({rule.service})</span>
                        </label>
                      ))}
                    </div>
                  </fieldset>
                )}

                <label className="knowledge-field">
                  <span>Markdown content</span>
                  <textarea
                    className="knowledge-textarea"
                    rows={10}
                    aria-label="Document markdown"
                    value={draftContent}
                    onChange={(event) => setDraftContent(event.target.value)}
                  />
                </label>

                <div className="knowledge-form-actions">
                  <button type="submit" className="button primary" disabled={createMutation.isPending}>
                    {createMutation.isPending ? "Creating…" : "Create document"}
                  </button>
                  <button type="button" className="button" onClick={() => setEditorMode("view")}>
                    Cancel
                  </button>
                </div>
              </form>
            </div>
          )}

          {editorMode !== "create" && selectedFile && (
            <div className="knowledge-doc-panel" aria-label="Document viewer and editor">
              <div className="knowledge-doc-header">
                <div className="knowledge-doc-meta">
                  <div className="knowledge-doc-title-row">
                    <h2>{selectedFile.title}</h2>
                    <span className={`knowledge-badge knowledge-badge-${selectedFile.kind}`}>
                      {KIND_LABELS[selectedFile.kind]}
                    </span>
                  </div>
                  <div className="knowledge-doc-sub">
                    <code className="knowledge-code">{selectedFile.path}</code>
                    <span className="muted">
                      Updated {formatDate(selectedFile.updated_at)} by {selectedFile.updated_by}
                    </span>
                  </div>
                </div>
                <div className="knowledge-doc-actions">
                  {canWrite && editorMode === "view" && (
                    <button type="button" className="button primary" onClick={() => startEdit(selectedFile)}>
                      Edit document
                    </button>
                  )}
                  <button type="button" className="button" onClick={() => setSelectedId(null)}>
                    Close
                  </button>
                </div>
              </div>

              {selectedFile.kind === "runbook" && (
                <div className="knowledge-alert-link-bar" aria-label="Linked alert rules">
                  <span className="knowledge-alert-link-label">Linked alert rules:</span>
                  <div className="knowledge-rule-picker">
                    {availableAlertRules.map((rule) => {
                      const linked = selectedFile.linked_alert_rules.includes(rule.name);
                      return canWrite && editorMode === "view" ? (
                        <button
                          key={rule.id}
                          type="button"
                          className={`knowledge-rule-toggle ${linked ? "linked" : ""}`}
                          aria-pressed={linked}
                          disabled={updateMutation.isPending}
                          onClick={() => quickToggleAlertRule(selectedFile, rule.name)}
                        >
                          {linked ? "✓ " : "+ "}
                          {rule.name}
                        </button>
                      ) : linked ? (
                        <span key={rule.id} className="knowledge-rule-chip">
                          {rule.name}
                        </span>
                      ) : null;
                    })}
                  </div>
                </div>
              )}

              {editorMode === "view" ? (
                <MarkdownView content={selectedFile.content} className="knowledge-doc-body" />
              ) : (
                <form
                  className="knowledge-form"
                  onSubmit={(event) => {
                    event.preventDefault();
                    updateMutation.mutate({
                      id: selectedFile.id,
                      input: {
                        title: draftTitle,
                        path: draftPath,
                        kind: draftKind,
                        content: draftContent,
                        linked_alert_rules: draftKind === "runbook" ? draftRules : [],
                      },
                    });
                  }}
                >
                  <div className="knowledge-form-row">
                    <label className="knowledge-field">
                      <span>Title</span>
                      <input
                        type="text"
                        required
                        className="knowledge-input"
                        aria-label="Edit document title"
                        value={draftTitle}
                        onChange={(event) => setDraftTitle(event.target.value)}
                      />
                    </label>
                    <label className="knowledge-field">
                      <span>Path</span>
                      <input
                        type="text"
                        required
                        className="knowledge-input"
                        aria-label="Edit document path"
                        value={draftPath}
                        onChange={(event) => setDraftPath(event.target.value)}
                      />
                    </label>
                  </div>

                  {draftKind === "runbook" && availableAlertRules.length > 0 && (
                    <fieldset className="knowledge-rule-fieldset">
                      <legend>Linked alert rules</legend>
                      <div className="knowledge-rule-picker">
                        {availableAlertRules.map((rule) => (
                          <label key={rule.id} className="knowledge-rule-option">
                            <input
                              type="checkbox"
                              checked={draftRules.includes(rule.name)}
                              onChange={() => toggleDraftRule(rule.name)}
                            />
                            <span>{rule.name}</span>
                          </label>
                        ))}
                      </div>
                    </fieldset>
                  )}

                  <label className="knowledge-field">
                    <span>Markdown</span>
                    <textarea
                      className="knowledge-textarea"
                      rows={12}
                      aria-label="Edit document markdown"
                      value={draftContent}
                      onChange={(event) => setDraftContent(event.target.value)}
                    />
                  </label>

                  <div className="knowledge-form-actions">
                    <button type="submit" className="button primary" disabled={updateMutation.isPending}>
                      {updateMutation.isPending ? "Saving…" : "Save changes"}
                    </button>
                    <button type="button" className="button" onClick={() => setEditorMode("view")}>
                      Cancel
                    </button>
                  </div>
                </form>
              )}
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
