import { useQuery } from "@tanstack/react-query";
import { Outlet, useLocation, useNavigate, useSearchParams } from "react-router";
import type { Me } from "../../api/auth";
import type { PageModule } from "../../app/pages";
import { can, useMe } from "../../auth/session";
import { PageHeader } from "../../ui/PageHeader";
import { BankWikiTab } from "./BankWikiTab";
import { ProductionFilesTab } from "./ProductionFilesTab";
import { FilesTab } from "./FilesTab";
import { PostmortemRequest } from "./PostmortemRequest";
import { GuidanceTab } from "./GuidanceTab";
import { KNOWLEDGE_MEMORIES_QUERY_KEY, MemoriesTab } from "./MemoriesTab";
import { KNOWLEDGE_PROPOSALS_QUERY_KEY, ProposalsTab } from "./ProposalsTab";
import { SkillsTab } from "./SkillsTab";
import { SourcesTab } from "./SourcesTab";
import { UploadsTab } from "./UploadsTab";
import { WikiTab } from "./WikiTab";
import { listMemories } from "./bankApi";
import { listMemoryProposals } from "../../api/knowledge";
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

type KnowledgeTab =
  | "wiki"
  | "memories"
  | "uploads"
  | "skills"
  | "files"
  | "guidance"
  | "proposals"
  | "world"
  | "sources";

const RIGHTS_LABEL: Record<KnowledgeRights, string> = {
  admin: "Knowledge rights: Admin",
  write: "Knowledge rights: Write",
  read: "Knowledge rights: Read",
  none: "No knowledge access",
};

const BANK_TABS: { id: KnowledgeTab; label: string }[] = [
  { id: "wiki", label: "Wiki" },
  { id: "memories", label: "Memories" },
  { id: "uploads", label: "Uploaded docs" },
  { id: "skills", label: "Skills" },
];

const EXTRA_TABS: { id: KnowledgeTab; label: string }[] = [
  { id: "files", label: "Files" },
  { id: "guidance", label: "Guidance" },
  { id: "proposals", label: "Proposals" },
  { id: "world", label: "World Model" },
  { id: "sources", label: "Sources" },
];

function parseTab(raw: string | null): KnowledgeTab {
  if (
    raw === "memories" ||
    raw === "uploads" ||
    raw === "skills" ||
    raw === "files" ||
    raw === "guidance" ||
    raw === "proposals" ||
    raw === "world" ||
    raw === "sources"
  ) {
    return raw;
  }
  return "wiki";
}

function KnowledgePage() {
  const me = useMe();
  const rights = knowledgeRights(me);
  const [searchParams, setSearchParams] = useSearchParams();
  const location = useLocation();
  const navigate = useNavigate();
  const selectedTab = location.pathname === "/knowledge/skills" ? "skills" : parseTab(searchParams.get("tab"));
  const tabs = [...BANK_TABS, ...EXTRA_TABS.filter((tab) => __MOCK_API__ || tab.id === "files")];
  const activeTab = tabs.some((tab) => tab.id === selectedTab) ? selectedTab : "wiki";

  const memoriesQuery = useQuery({
    queryKey: KNOWLEDGE_MEMORIES_QUERY_KEY,
    queryFn: listMemories,
    enabled: can(me, "knowledge.read"),
  });
  const proposalsQuery = useQuery({
    queryKey: KNOWLEDGE_PROPOSALS_QUERY_KEY,
    queryFn: listMemoryProposals,
    enabled: __MOCK_API__ && can(me, "knowledge.read"),
  });

  const pendingMemories = memoriesQuery.data?.items.filter((item) => item.status === "pending").length ?? 0;
  const pendingProposals = proposalsQuery.data?.items.filter((item) => item.status === "pending").length ?? 0;

  const selectTab = (tab: KnowledgeTab) => {
    if (tab === "skills") {
      navigate("/knowledge/skills");
      return;
    }
    const next = new URLSearchParams(searchParams);
    if (tab === "wiki") {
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

      <PostmortemRequest />

      <div className="knowledge-tabs" role="tablist" aria-label="Knowledge sections">
        {tabs.map((tab) => {
          const count = tab.id === "memories" ? pendingMemories : tab.id === "proposals" ? pendingProposals : 0;
          return (
            <button
              key={tab.id}
              id={`knowledge-tab-${tab.id}`}
              type="button"
              role="tab"
              className="knowledge-tab"
              aria-selected={activeTab === tab.id}
              aria-controls={`knowledge-panel-${tab.id}`}
              onClick={() => selectTab(tab.id)}
            >
              <span>{tab.label}</span>
              {count > 0 && (
                <span className="knowledge-tab-count" aria-label={`${count} pending`}>
                  {count}
                </span>
              )}
            </button>
          );
        })}
      </div>

      {activeTab === "wiki" && (
        <div id="knowledge-panel-wiki" role="tabpanel" aria-labelledby="knowledge-tab-wiki">
          <BankWikiTab />
        </div>
      )}
      {activeTab === "memories" && (
        <div id="knowledge-panel-memories" role="tabpanel" aria-labelledby="knowledge-tab-memories">
          <MemoriesTab />
        </div>
      )}
      {activeTab === "uploads" && (
        <div id="knowledge-panel-uploads" role="tabpanel" aria-labelledby="knowledge-tab-uploads">
          <UploadsTab />
        </div>
      )}
      {activeTab === "skills" && (
        <div id="knowledge-panel-skills" role="tabpanel" aria-labelledby="knowledge-tab-skills">
          <SkillsTab />
        </div>
      )}
      {activeTab === "files" && (
        <div id="knowledge-panel-files" role="tabpanel" aria-labelledby="knowledge-tab-files">
          {__MOCK_API__ ? <FilesTab /> : <ProductionFilesTab />}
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
      {activeTab === "world" && (
        <div id="knowledge-panel-world" role="tabpanel" aria-labelledby="knowledge-tab-world">
          <WikiTab />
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
