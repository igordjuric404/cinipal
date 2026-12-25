import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { can, useMe } from "../../auth/session";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import {
  createSkill,
  getSkillsData,
  importSkillFromGitHub,
  type SkillItem,
  type SkillsPayload,
  type SkillTemplate,
  updateSkill,
} from "./api";
import { MarkdownView } from "./markdown";

export const SKILLS_QUERY_KEY = ["knowledge", "skills"] as const;

function heatLevel(count: number): 0 | 1 | 2 | 3 | 4 {
  if (count <= 0) return 0;
  if (count <= 2) return 1;
  if (count <= 4) return 2;
  if (count <= 7) return 3;
  return 4;
}

export function SkillsTab() {
  const me = useMe();
  const canWrite = can(me, "knowledge.write");
  const client = useQueryClient();

  const [githubUrl, setGithubUrl] = useState("");
  const [statusBanner, setStatusBanner] = useState<string | null>(null);
  const [editorMode, setEditorMode] = useState<"closed" | "create" | "edit">("closed");
  const [editingSkillId, setEditingSkillId] = useState<string | null>(null);
  const [expandedSkillId, setExpandedSkillId] = useState<string | null>(null);

  const [draftName, setDraftName] = useState("");
  const [draftDescription, setDraftDescription] = useState("");
  const [draftTags, setDraftTags] = useState("");
  const [draftInstructions, setDraftInstructions] = useState("");

  const query = useQuery({
    queryKey: SKILLS_QUERY_KEY,
    queryFn: getSkillsData,
  });

  const refreshSkills = async (message: string) => {
    await client.invalidateQueries({ queryKey: SKILLS_QUERY_KEY });
    setStatusBanner(message);
  };

  const createMutation = useMutation({
    mutationFn: createSkill,
    onSuccess: (created) => {
      client.setQueryData<SkillsPayload>(SKILLS_QUERY_KEY, (prev) => {
        if (!prev) return prev;
        const newCells = prev.heatmap_days.map((day) => ({
          skill_id: created.id,
          skill_name: created.name,
          day,
          count: 0,
          success_rate: created.success_rate,
        }));
        return {
          ...prev,
          skills: [created, ...prev.skills],
          heatmap: [...newCells, ...prev.heatmap],
        };
      });
      setEditorMode("closed");
      setStatusBanner(`Added skill "${created.name}"`);
    },
  });

  const updateMutation = useMutation({
    mutationFn: ({ id, input }: { id: string; input: Parameters<typeof updateSkill>[1] }) => updateSkill(id, input),
    onSuccess: (updated) => {
      client.setQueryData<SkillsPayload>(SKILLS_QUERY_KEY, (prev) => {
        if (!prev) return prev;
        return {
          ...prev,
          skills: prev.skills.map((s) => (s.id === updated.id ? updated : s)),
          heatmap: prev.heatmap.map((cell) =>
            cell.skill_id === updated.id ? { ...cell, skill_name: updated.name } : cell,
          ),
        };
      });
      setEditorMode("closed");
      setEditingSkillId(null);
      setStatusBanner(`Updated skill "${updated.name}"`);
    },
  });

  const importMutation = useMutation({
    mutationFn: importSkillFromGitHub,
    onSuccess: (imported) => {
      void refreshSkills(`Imported "${imported.name}" from GitHub`);
      setGithubUrl("");
    },
  });

  const openCreate = () => {
    setEditingSkillId(null);
    setDraftName("");
    setDraftDescription("");
    setDraftTags("triage, prometheus");
    setDraftInstructions("# Custom Skill\n\n1. Inspect service metrics and logs.\n2. Verify root cause before proposing remediation.\n");
    setEditorMode("create");
    setStatusBanner(null);
  };

  const openEdit = (skill: SkillItem) => {
    setEditingSkillId(skill.id);
    setDraftName(skill.name);
    setDraftDescription(skill.description);
    setDraftTags(skill.tags.join(", "));
    setDraftInstructions(skill.instructions);
    setEditorMode("edit");
    setStatusBanner(null);
  };

  const useTemplate = (tpl: SkillTemplate) => {
    createMutation.mutate({
      name: tpl.name,
      description: tpl.description,
      tags: tpl.tags,
      instructions: tpl.instructions,
      source: "template",
    });
  };

  if (query.isPending) return <Loading label="Loading skills" />;
  if (query.isError) return <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />;

  const { skills, templates, heatmap_days: days, heatmap } = query.data;
  const totalInvocations = skills.reduce((sum, s) => sum + s.invocations_30d, 0);

  return (
    <section className="knowledge-section" aria-label="Investigation skills">
      <div className="knowledge-section-header">
        <p className="knowledge-lead">
          Reusable investigation playbooks and diagnostic skills. Browse templates, import from GitHub, create custom
          skills, and monitor skill usage.
        </p>
        {canWrite && (
          <button type="button" className="button primary" onClick={openCreate}>
            New custom skill
          </button>
        )}
      </div>

      {(createMutation.isError || updateMutation.isError || importMutation.isError) && (
        <ErrorNotice error={createMutation.error ?? updateMutation.error ?? importMutation.error} />
      )}
      {statusBanner && (
        <div className="knowledge-inline-status" role="status">
          {statusBanner}
        </div>
      )}

      <div className="knowledge-card" aria-label="Skill usage heatmap">
        <div className="knowledge-topology-header">
          <div>
            <h2>Skill usage heatmap</h2>
            <p className="muted">Daily skill invocations across the last 7 days ({totalInvocations} runs in 30d).</p>
          </div>
          <div className="knowledge-heatmap-legend" aria-label="Heatmap intensity legend">
            <span className="muted">Less</span>
            <span className="knowledge-heat-swatch knowledge-heat-0" />
            <span className="knowledge-heat-swatch knowledge-heat-1" />
            <span className="knowledge-heat-swatch knowledge-heat-2" />
            <span className="knowledge-heat-swatch knowledge-heat-3" />
            <span className="knowledge-heat-swatch knowledge-heat-4" />
            <span className="muted">More</span>
          </div>
        </div>

        <div className="knowledge-heatmap-wrap">
          <table className="knowledge-heatmap-table">
            <thead>
              <tr>
                <th scope="col">Skill</th>
                {days.map((day) => (
                  <th key={day} scope="col">
                    {day}
                  </th>
                ))}
                <th scope="col">30d runs</th>
                <th scope="col">Success</th>
              </tr>
            </thead>
            <tbody>
              {skills.map((skill) => {
                const rowCells = days.map(
                  (day) =>
                    heatmap.find((c) => c.skill_id === skill.id && c.day === day) ?? {
                      skill_id: skill.id,
                      skill_name: skill.name,
                      day,
                      count: 0,
                      success_rate: skill.success_rate,
                    },
                );
                return (
                  <tr key={skill.id}>
                    <td className="knowledge-file-title">{skill.name}</td>
                    {rowCells.map((cell) => (
                      <td key={cell.day} className="knowledge-heat-td">
                        <span
                          className={`knowledge-heat-cell knowledge-heat-${heatLevel(cell.count)}`}
                          title={`${skill.name} on ${cell.day}: ${cell.count} runs (${cell.success_rate}% success)`}
                          aria-label={`${skill.name} ${cell.day}: ${cell.count} runs`}
                        >
                          {cell.count}
                        </span>
                      </td>
                    ))}
                    <td className="knowledge-time">{skill.invocations_30d}</td>
                    <td className="knowledge-time">{skill.success_rate}%</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {canWrite && (
        <div className="knowledge-card" aria-label="Import skill from GitHub">
          <h2>Import from GitHub URL</h2>
          <form
            className="knowledge-import-form"
            onSubmit={(event) => {
              event.preventDefault();
              importMutation.mutate(githubUrl);
            }}
          >
            <input
              type="url"
              required
              className="knowledge-input knowledge-import-input"
              aria-label="GitHub skill URL"
              placeholder="https://github.com/org/repo/blob/main/skills/db-triage.md"
              value={githubUrl}
              onChange={(event) => setGithubUrl(event.target.value)}
            />
            <button type="submit" className="button primary" disabled={importMutation.isPending}>
              {importMutation.isPending ? "Importing…" : "Import skill"}
            </button>
          </form>
        </div>
      )}

      {editorMode !== "closed" && (
        <div className="knowledge-doc-panel" aria-label="Skill editor">
          <div className="knowledge-doc-header">
            <h2>{editorMode === "create" ? "Create custom skill" : "Edit skill"}</h2>
            <button type="button" className="button" onClick={() => setEditorMode("closed")}>
              Cancel
            </button>
          </div>
          <form
            className="knowledge-form"
            onSubmit={(event) => {
              event.preventDefault();
              const parsedTags = draftTags
                .split(",")
                .map((t) => t.trim())
                .filter(Boolean);
              if (editorMode === "create") {
                createMutation.mutate({
                  name: draftName,
                  description: draftDescription,
                  tags: parsedTags,
                  instructions: draftInstructions,
                  source: "custom",
                });
              } else if (editingSkillId) {
                updateMutation.mutate({
                  id: editingSkillId,
                  input: {
                    name: draftName,
                    description: draftDescription,
                    tags: parsedTags,
                    instructions: draftInstructions,
                  },
                });
              }
            }}
          >
            <div className="knowledge-form-row">
              <label className="knowledge-field">
                <span>Skill name</span>
                <input
                  type="text"
                  required
                  className="knowledge-input"
                  aria-label="Skill name"
                  placeholder="e.g. Redis Failover Diagnostics"
                  value={draftName}
                  onChange={(event) => setDraftName(event.target.value)}
                />
              </label>
              <label className="knowledge-field">
                <span>Tags (comma-separated)</span>
                <input
                  type="text"
                  className="knowledge-input"
                  aria-label="Skill tags"
                  value={draftTags}
                  onChange={(event) => setDraftTags(event.target.value)}
                />
              </label>
            </div>
            <label className="knowledge-field">
              <span>Description</span>
              <input
                type="text"
                required
                className="knowledge-input"
                aria-label="Skill description"
                value={draftDescription}
                onChange={(event) => setDraftDescription(event.target.value)}
              />
            </label>
            <label className="knowledge-field">
              <span>Skill instructions (Markdown)</span>
              <textarea
                rows={8}
                className="knowledge-textarea"
                aria-label="Skill instructions"
                value={draftInstructions}
                onChange={(event) => setDraftInstructions(event.target.value)}
              />
            </label>
            <div className="knowledge-form-actions">
              <button
                type="submit"
                className="button primary"
                disabled={createMutation.isPending || updateMutation.isPending}
              >
                {editorMode === "create" ? "Create skill" : "Save skill"}
              </button>
              <button type="button" className="button" onClick={() => setEditorMode("closed")}>
                Cancel
              </button>
            </div>
          </form>
        </div>
      )}

      <div className="knowledge-card" aria-label="Active skills">
        <h2>Organization skills ({skills.length})</h2>
        {skills.length === 0 ? (
          <EmptyState title="No skills configured">Create a custom skill or install one from a template below.</EmptyState>
        ) : (
          <ul className="knowledge-skill-list">
            {skills.map((skill) => {
              const isExpanded = expandedSkillId === skill.id;
              return (
                <li key={skill.id} className="knowledge-skill-card">
                  <div className="knowledge-proposal-top">
                    <div>
                      <div className="knowledge-doc-title-row">
                        <strong className="knowledge-file-title">{skill.name}</strong>
                        <span className={`knowledge-badge knowledge-badge-${skill.source === "github" ? "runbook" : "service"}`}>
                          {skill.source}
                        </span>
                      </div>
                      <p className="knowledge-lead">{skill.description}</p>
                    </div>
                    <div className="knowledge-proposal-actions">
                      <button
                        type="button"
                        className="button"
                        onClick={() => setExpandedSkillId(isExpanded ? null : skill.id)}
                      >
                        {isExpanded ? "Hide" : "View"}
                      </button>
                      {canWrite && (
                        <button type="button" className="button" onClick={() => openEdit(skill)}>
                          Edit
                        </button>
                      )}
                    </div>
                  </div>
                  <div className="knowledge-rule-chips">
                    {skill.tags.map((tag) => (
                      <span key={tag} className="knowledge-rule-chip">
                        {tag}
                      </span>
                    ))}
                    {skill.source_url && (
                      <a href={skill.source_url} target="_blank" rel="noreferrer" className="knowledge-code">
                        GitHub source
                      </a>
                    )}
                  </div>
                  {isExpanded && <MarkdownView content={skill.instructions} className="knowledge-doc-body" />}
                </li>
              );
            })}
          </ul>
        )}
      </div>

      <div className="knowledge-card" aria-label="Skill templates">
        <div>
          <h2>Browse templates</h2>
          <p className="muted">Start from battle-tested SRE diagnostic templates and customize them for your stack.</p>
        </div>
        <div className="knowledge-template-grid">
          {templates.map((tpl) => (
            <div key={tpl.id} className="knowledge-template-card">
              <div className="knowledge-doc-title-row">
                <strong className="knowledge-file-title">{tpl.name}</strong>
                <span className="knowledge-badge knowledge-badge-incident">{tpl.category}</span>
              </div>
              <p className="knowledge-lead">{tpl.description}</p>
              <div className="knowledge-rule-chips">
                {tpl.tags.map((tag) => (
                  <span key={tag} className="knowledge-rule-chip">
                    {tag}
                  </span>
                ))}
              </div>
              {canWrite && (
                <button
                  type="button"
                  className="button"
                  disabled={createMutation.isPending}
                  onClick={() => useTemplate(tpl)}
                >
                  Use template
                </button>
              )}
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
