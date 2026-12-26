import { useQuery } from "@tanstack/react-query";
import { Outlet, useLocation, useNavigate, useSearchParams } from "react-router";
import type { Me } from "../../api/auth";
import { listMemoryProposals } from "../../api/knowledge";
import type { PageModule } from "../../app/pages";
import { can, useMe } from "../../auth/session";
import { PageHeader } from "../../ui/PageHeader";
import { FilesTab } from "./FilesTab";
import { GuidanceTab } from "./GuidanceTab";
import { KNOWLEDGE_PROPOSALS_QUERY_KEY, ProposalsTab } from "./ProposalsTab";
import { SkillsTab } from "./SkillsTab";
import { SourcesTab } from "./SourcesTab";
import { WikiTab } from "./WikiTab";
import "./knowledge.css";

export type KnowledgeRights = "none" | "read" | "write" | "admin";

/** Knowledge rights derived from the org role and permissions (M04-08). */
export function knowledgeRights(me: Pick<Me, "role" | "permissions">): KnowledgeRights {
  if (me.role === "admin" || (me.permissions.includes("knowledge.write") && me.permissions.includes("connections.manage"))) {
    return "admin";
  }
  if (me.permissions.includes("knowledge.write")) return "write";
  if (me.permissions.includes("knowledge.read")) return "read";
  return "none";
}

type KnowledgeTab = "files" | "guidance" | "proposals" | "wiki" | "skills" | "sources";

const RIGHTS_LABEL: Record<KnowledgeRights, string> = {
  admin: "Knowledge rights: Admin",
  write: "Knowledge rights: Write",
  read: "Knowledge rights: Read",
  none: "No knowledge access",
};

function parseTab(raw: string | null): KnowledgeTab {
  if (raw === "guidance" || raw === "proposals" || raw === "wiki" || raw === "skills" || raw === "sources") {
    return raw;
  }
  return "files";
}

function KnowledgePage() {
  const me = useMe();
  const rights = knowledgeRights(me);
  const [searchParams, setSearchParams] = useSearchParams();
  const location = useLocation();
  const navigate = useNavigate();
  const activeTab = location.pathname === "/knowledge/skills" ? "skills" : parseTab(searchParams.get("tab"));

  const proposalsQuery = useQuery({
    queryKey: KNOWLEDGE_PROPOSALS_QUERY_KEY,
    queryFn: listMemoryProposals,
    enabled: can(me, "knowledge.read"),
  });

  const pendingCount = proposalsQuery.data?.items.filter((item) => item.status === "pending").length ?? 0;

  const selectTab = (tab: KnowledgeTab) => {
    if (tab === "skills") {
      navigate("/knowledge/skills");
      return;
    }
    const next = new URLSearchParams(searchParams);
    if (tab === "files") {
      next.delete("tab");
    } else {
      next.set("tab", tab);
    }
    next.delete("kind");
    next.delete("q");
    next.delete("status");
    if (location.pathname === "/knowledge/skills") {
      navigate({ pathname: "/knowledge", search: next.toString() ? `?${next.toString()}` : "" });
      return;
    }
    setSearchParams(next, { replace: true });
  };

  return (
    <>
      <PageHeader
        title="Knowledge"
        actions={
          <span className={`knowledge-rights ${rights === "admin" ? "knowledge-rights-admin" : ""}`}>
            {RIGHTS_LABEL[rights]}
          </span>
        }
      />

      <div className="knowledge-tabs" role="tablist" aria-label="Knowledge sections">
        <button
          id="knowledge-tab-files"
          type="button"
          role="tab"
          className="knowledge-tab"
          aria-selected={activeTab === "files"}
          aria-controls="knowledge-panel-files"
          onClick={() => selectTab("files")}
        >
          Files
        </button>
        <button
          id="knowledge-tab-guidance"
          type="button"
          role="tab"
          className="knowledge-tab"
          aria-selected={activeTab === "guidance"}
          aria-controls="knowledge-panel-guidance"
          onClick={() => selectTab("guidance")}
        >
          Guidance
        </button>
        <button
          id="knowledge-tab-proposals"
          type="button"
          role="tab"
          className="knowledge-tab"
          aria-selected={activeTab === "proposals"}
          aria-controls="knowledge-panel-proposals"
          onClick={() => selectTab("proposals")}
        >
          <span>Proposals</span>
          {pendingCount > 0 && (
            <span className="knowledge-tab-count" aria-label={`${pendingCount} pending`}>
              {pendingCount}
            </span>
          )}
        </button>
        <button
          id="knowledge-tab-wiki"
          type="button"
          role="tab"
          className="knowledge-tab"
          aria-selected={activeTab === "wiki"}
          aria-controls="knowledge-panel-wiki"
          onClick={() => selectTab("wiki")}
        >
          World Model
        </button>
        <button
          id="knowledge-tab-skills"
          type="button"
          role="tab"
          className="knowledge-tab"
          aria-selected={activeTab === "skills"}
          aria-controls="knowledge-panel-skills"
          onClick={() => selectTab("skills")}
        >
          Skills
        </button>
        <button
          id="knowledge-tab-sources"
          type="button"
          role="tab"
          className="knowledge-tab"
          aria-selected={activeTab === "sources"}
          aria-controls="knowledge-panel-sources"
          onClick={() => selectTab("sources")}
        >
          Sources
        </button>
      </div>

      {activeTab === "files" && (
        <div id="knowledge-panel-files" role="tabpanel" aria-labelledby="knowledge-tab-files">
          <FilesTab />
        </div>
      )}
      {activeTab === "guidance" && (
        <div id="knowledge-panel-guidance" role="tabpanel" aria-labelledby="knowledge-tab-guidance">
          <GuidanceTab />
        </div>
      )}
      {activeTab === "proposals" && (
        <div id="knowledge-panel-proposals" role="tabpanel" aria-labelledby="knowledge-tab-proposals">
          <ProposalsTab />
        </div>
      )}
      {activeTab === "wiki" && (
        <div id="knowledge-panel-wiki" role="tabpanel" aria-labelledby="knowledge-tab-wiki">
          <WikiTab />
        </div>
      )}
      {activeTab === "skills" && (
        <div id="knowledge-panel-skills" role="tabpanel" aria-labelledby="knowledge-tab-skills">
          <SkillsTab />
        </div>
      )}
      {activeTab === "sources" && (
        <div id="knowledge-panel-sources" role="tabpanel" aria-labelledby="knowledge-tab-sources">
          <SourcesTab />
        </div>
      )}
    </>
  );
}

export const page: PageModule = {
  title: "Knowledge",
  path: "knowledge",
  navOrder: 25,
  permission: "knowledge.read",
  element: <Outlet />,
  children: [
    { index: true, element: <KnowledgePage /> },
    { path: "skills", element: <KnowledgePage /> },
  ],
};
