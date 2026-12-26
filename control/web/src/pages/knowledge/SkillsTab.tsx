import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { ApiError } from "../../api/client";
import { can, useMe } from "../../auth/session";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import {
  createSkill,
  getSkill,
  getSkillsData,
  importSkillFromGitHub,
  importSkillTemplate,
  type SkillItem,
  type SkillTemplate,
} from "./api";
import { MarkdownView } from "./markdown";
import {
  ADD_MENU_ITEMS,
  clipDescription,
  DESCRIPTION_HINT,
  DESCRIPTION_LIMIT_MESSAGE,
  DESCRIPTION_MAX,
} from "./skillRules";

export const SKILLS_QUERY_KEY = ["knowledge", "skills"] as const;

type EditorMode = "closed" | "create";
type AddPanel = "closed" | "menu" | "template" | "github";

function formatLastUsed(value: string | null): string {
  if (!value) return "Never";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

function insertAtCursor(current: string, snippet: string): string {
  return current ? `${current.replace(/\s*$/, "")}\n${snippet}` : snippet;
}

export function SkillsTab() {
  const me = useMe();
  const canWrite = can(me, "knowledge.write");
  const client = useQueryClient();

  const [addPanel, setAddPanel] = useState<AddPanel>("closed");
  const [editorMode, setEditorMode] = useState<EditorMode>("closed");
  const [statusBanner, setStatusBanner] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [expandedName, setExpandedName] = useState<string | null>(null);
  const [expandedBody, setExpandedBody] = useState<string>("");

  const [draftName, setDraftName] = useState("");
  const [draftDescription, setDraftDescription] = useState("");
  const [draftBody, setDraftBody] = useState("");
  const [githubRepo, setGithubRepo] = useState("");
  const [githubDirectory, setGithubDirectory] = useState("");

  const query = useQuery({
    queryKey: SKILLS_QUERY_KEY,
    queryFn: getSkillsData,
  });

  const refresh = async (message: string) => {
    await client.invalidateQueries({ queryKey: SKILLS_QUERY_KEY });
    setStatusBanner(message);
    setSaveError(null);
  };

  const onSaveError = (error: unknown) => {
    setSaveError(error instanceof ApiError ? error.message : "Could not save the skill.");
  };

  const createMutation = useMutation({
    mutationFn: createSkill,
    onSuccess: async (created) => {
      setEditorMode("closed");
      setAddPanel("closed");
      await refresh(`Saved skill "${created.name}"`);
    },
    onError: onSaveError,
  });

  const templateMutation = useMutation({
    mutationFn: importSkillTemplate,
    onSuccess: async (created) => {
      setAddPanel("closed");
      await refresh(`Imported template "${created.name}"`);
    },
    onError: onSaveError,
  });

  const githubMutation = useMutation({
    mutationFn: importSkillFromGitHub,
    onSuccess: async (result) => {
      setAddPanel("closed");
      const names = result.skills.map((skill) => skill.name).join(", ") || "no skills";
      await refresh(`Imported ${names} from GitHub`);
      setGithubRepo("");
      setGithubDirectory("");
    },
    onError: onSaveError,
  });

  const openCreate = () => {
    setDraftName("");
    setDraftDescription("");
    setDraftBody("# Procedure\n\n1. Inspect the alert window.\n2. Record the evidence.\n");
    setEditorMode("create");
    setAddPanel("closed");
    setStatusBanner(null);
    setSaveError(null);
  };

  const descriptionAtLimit = draftDescription.length >= DESCRIPTION_MAX;
  const menuItems = useMemo(() => {
    const github = query.data?.github_connected ?? false;
    return ADD_MENU_ITEMS.filter((item) => item !== "Import from GitHub" || github);
  }, [query.data?.github_connected]);

  if (query.isPending) return <Loading label="Loading skills" />;
  if (query.isError) return <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />;

  const { skills, templates } = query.data;

  const openSkill = async (skill: SkillItem) => {
    if (expandedName === skill.name) {
      setExpandedName(null);
      setExpandedBody("");
      return;
    }
    const detail = await getSkill(skill.name);
    setExpandedName(skill.name);
    setExpandedBody(detail.body);
  };

  return (
    <section className="knowledge-section" aria-label="Skills">
      <div className="knowledge-section-header">
        <p className="knowledge-lead">
          Investigation skills are SKILL.md documents. A saved skill is available to the next investigation
          without a restart.
        </p>
        {canWrite && (
          <div className="knowledge-add-menu">
            <button
              type="button"
              className="button primary"
              aria-haspopup="menu"
              aria-expanded={addPanel !== "closed"}
              onClick={() => setAddPanel(addPanel === "closed" ? "menu" : "closed")}
            >
              + Add
            </button>
            {addPanel === "menu" && (
              <div className="knowledge-add-menu-list" role="menu" aria-label="Add skill">
                {menuItems.map((item) => (
                  <button
                    key={item}
                    type="button"
                    role="menuitem"
                    className="knowledge-add-menu-item"
                    onClick={() => {
                      if (item === "New Skill") openCreate();
                      else if (item === "Import from template") setAddPanel("template");
                      else setAddPanel("github");
                    }}
                  >
                    {item}
                  </button>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      {saveError && (
        <div className="notice error" role="alert">
          <p>{saveError}</p>
        </div>
      )}
      {statusBanner && (
        <div className="knowledge-inline-status" role="status">
          {statusBanner}
        </div>
      )}

      {addPanel === "template" && (
        <div className="knowledge-card" aria-label="Import from template">
          <h2>Import from template</h2>
          <ul className="knowledge-skill-list">
            {templates.map((tpl: SkillTemplate) => (
              <li key={tpl.name} className="knowledge-skill-card">
                <strong className="knowledge-file-title">{tpl.name}</strong>
                <p className="knowledge-lead">{tpl.description}</p>
                <button
                  type="button"
                  className="button"
                  disabled={templateMutation.isPending}
                  onClick={() => templateMutation.mutate(tpl.name)}
                >
                  Import {tpl.name}
                </button>
              </li>
            ))}
          </ul>
          <button type="button" className="button" onClick={() => setAddPanel("closed")}>
            Cancel
          </button>
        </div>
      )}

      {addPanel === "github" && (
        <div className="knowledge-card" aria-label="Import from GitHub">
          <h2>Import from GitHub</h2>
          <form
            className="knowledge-form"
            onSubmit={(event) => {
              event.preventDefault();
              githubMutation.mutate({ repo: githubRepo, directory: githubDirectory });
            }}
          >
            <label className="knowledge-field">
              <span>Repository</span>
              <input
                className="knowledge-input"
                aria-label="GitHub repository"
                placeholder="owner/repo"
                value={githubRepo}
                onChange={(event) => setGithubRepo(event.target.value)}
                required
              />
            </label>
            <label className="knowledge-field">
              <span>Directory</span>
              <input
                className="knowledge-input"
                aria-label="GitHub directory"
                placeholder="skills"
                value={githubDirectory}
                onChange={(event) => setGithubDirectory(event.target.value)}
              />
            </label>
            <div className="knowledge-form-actions">
              <button type="submit" className="button primary" disabled={githubMutation.isPending}>
                Import directory
              </button>
              <button type="button" className="button" onClick={() => setAddPanel("closed")}>
                Cancel
              </button>
            </div>
          </form>
        </div>
      )}

      {editorMode === "create" && (
        <div className="knowledge-doc-panel" aria-label="Skill editor">
          <div className="knowledge-doc-header">
            <h2>New Skill</h2>
            <button type="button" className="button" onClick={() => setEditorMode("closed")}>
              Cancel
            </button>
          </div>
          <form
            className="knowledge-form"
            onSubmit={(event) => {
              event.preventDefault();
              setSaveError(null);
              createMutation.mutate({
                name: draftName,
                description: draftDescription,
                body: draftBody,
              });
            }}
          >
            <label className="knowledge-field">
              <span>Name</span>
              <input
                type="text"
                required
                className="knowledge-input"
                aria-label="Skill name"
                placeholder="checkout-triage"
                value={draftName}
                onChange={(event) => setDraftName(event.target.value)}
              />
            </label>
            <label className="knowledge-field">
              <span>Description</span>
              <textarea
                required
                className="knowledge-textarea"
                aria-label="Skill description"
                maxLength={DESCRIPTION_MAX}
                value={draftDescription}
                onChange={(event) => setDraftDescription(clipDescription(event.target.value))}
              />
              <span className="muted">
                {DESCRIPTION_HINT}. {draftDescription.length}/{DESCRIPTION_MAX}
              </span>
              {descriptionAtLimit && (
                <span className="knowledge-limit-message" role="status">
                  {DESCRIPTION_LIMIT_MESSAGE}
                </span>
              )}
            </label>
            <div className="knowledge-md-toolbar" role="toolbar" aria-label="Markdown formatting">
              <button type="button" className="button" onClick={() => setDraftBody(insertAtCursor(draftBody, "## Heading"))}>
                Heading
              </button>
              <button type="button" className="button" onClick={() => setDraftBody(insertAtCursor(draftBody, "- Item"))}>
                List
              </button>
              <button
                type="button"
                className="button"
                onClick={() => setDraftBody(insertAtCursor(draftBody, "| Column | Value |\n| --- | --- |\n| a | b |"))}
              >
                Table
              </button>
              <button type="button" className="button" onClick={() => setDraftBody(insertAtCursor(draftBody, "[label](https://example.test)"))}>
                Link
              </button>
              <button type="button" className="button" onClick={() => setDraftBody(`${draftBody}**bold**`)}>
                Bold
              </button>
            </div>
            <label className="knowledge-field">
              <span>SKILL.md</span>
              <textarea
                rows={10}
                className="knowledge-textarea"
                aria-label="Skill markdown"
                value={draftBody}
                onChange={(event) => setDraftBody(event.target.value)}
              />
            </label>
            <div className="knowledge-md-preview" aria-label="Markdown preview">
              <MarkdownView content={draftBody} />
            </div>
            <div className="knowledge-form-actions">
              <button type="submit" className="button primary" disabled={createMutation.isPending}>
                Save skill
              </button>
              <button type="button" className="button" onClick={() => setEditorMode("closed")}>
                Cancel
              </button>
            </div>
          </form>
        </div>
      )}

      <div className="knowledge-card" aria-label="Skill list">
        <h2>Skills ({skills.length})</h2>
        {skills.length === 0 ? (
          <EmptyState title="No skills yet">Use + Add to import a template or write a new skill.</EmptyState>
        ) : (
          <table className="knowledge-skill-table">
            <thead>
              <tr>
                <th scope="col">Name</th>
                <th scope="col">Description</th>
                <th scope="col">Source</th>
                <th scope="col">Last used</th>
                <th scope="col">Invocations</th>
                <th scope="col"> </th>
              </tr>
            </thead>
            <tbody>
              {skills.map((skill) => (
                <tr key={skill.id}>
                  <td className="knowledge-file-title">{skill.name}</td>
                  <td>{skill.description}</td>
                  <td>{skill.source}</td>
                  <td>{formatLastUsed(skill.last_used_at)}</td>
                  <td>{skill.invocations}</td>
                  <td>
                    <button type="button" className="button" onClick={() => void openSkill(skill)}>
                      {expandedName === skill.name ? "Hide" : "View"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {expandedName && <MarkdownView content={expandedBody} className="knowledge-doc-body" />}
      </div>
    </section>
  );
}
