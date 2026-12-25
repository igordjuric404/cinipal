import { useEffect, useState } from "react";

const ORG_NAME_KEY = "cinipal.workspace.orgName";
const SETUP_DISMISSED_KEY = "cinipal.workspace.setupDismissed";
const INV_FLAGS_KEY = "cinipal.workspace.invFlags";
const TASKS_KEY = "cinipal.workspace.tasks";
const KNOWLEDGE_SAVED_KEY = "cinipal.workspace.knowledgeSaved";
const EVENT_NAME = "cinipal-workspace-change";

export interface ItemFlags {
  pinned?: boolean;
  starred?: boolean;
}

export interface WorkspaceTask {
  id: string;
  title: string;
  sourceChatId?: string;
  createdAt: string;
  status: "open" | "done";
}

export interface SavedKnowledgeNote {
  id: string;
  title: string;
  excerpt: string;
  sourceChatId?: string;
  savedAt: string;
}

function safeGet(key: string): string | null {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

function safeSet(key: string, value: string): void {
  try {
    window.localStorage.setItem(key, value);
    window.dispatchEvent(new Event(EVENT_NAME));
  } catch {
    // Ignore storage quota / private mode failures.
  }
}

export function getOrgName(): string {
  return safeGet(ORG_NAME_KEY)?.trim() || "Cinipal";
}

export function setOrgName(name: string): void {
  const cleaned = name.trim();
  safeSet(ORG_NAME_KEY, cleaned || "Cinipal");
}

export function isSetupDismissed(): boolean {
  return safeGet(SETUP_DISMISSED_KEY) === "1";
}

export function setSetupDismissed(dismissed: boolean): void {
  safeSet(SETUP_DISMISSED_KEY, dismissed ? "1" : "0");
}

export function getInvestigationFlags(): Record<string, ItemFlags> {
  const raw = safeGet(INV_FLAGS_KEY);
  if (!raw) return {};
  try {
    return JSON.parse(raw) as Record<string, ItemFlags>;
  } catch {
    return {};
  }
}

export function toggleInvestigationFlag(id: string, key: "pinned" | "starred"): Record<string, ItemFlags> {
  const current = getInvestigationFlags();
  const next: Record<string, ItemFlags> = {
    ...current,
    [id]: {
      ...current[id],
      [key]: !current[id]?.[key],
    },
  };
  safeSet(INV_FLAGS_KEY, JSON.stringify(next));
  return next;
}

export function getWorkspaceTasks(): WorkspaceTask[] {
  const raw = safeGet(TASKS_KEY);
  if (!raw) return [];
  try {
    return JSON.parse(raw) as WorkspaceTask[];
  } catch {
    return [];
  }
}

export function addWorkspaceTask(title: string, sourceChatId?: string): WorkspaceTask {
  const task: WorkspaceTask = {
    id: `task-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
    title: title.trim() || "Follow up on chat finding",
    sourceChatId,
    createdAt: new Date().toISOString(),
    status: "open",
  };
  const next = [task, ...getWorkspaceTasks()];
  safeSet(TASKS_KEY, JSON.stringify(next));
  return task;
}

export function toggleWorkspaceTask(id: string): WorkspaceTask[] {
  const next = getWorkspaceTasks().map((task) =>
    task.id === id ? { ...task, status: task.status === "open" ? ("done" as const) : ("open" as const) } : task,
  );
  safeSet(TASKS_KEY, JSON.stringify(next));
  return next;
}

export function getSavedKnowledgeNotes(): SavedKnowledgeNote[] {
  const raw = safeGet(KNOWLEDGE_SAVED_KEY);
  if (!raw) return [];
  try {
    return JSON.parse(raw) as SavedKnowledgeNote[];
  } catch {
    return [];
  }
}

export function addSavedKnowledgeNote(title: string, excerpt: string, sourceChatId?: string): SavedKnowledgeNote {
  const note: SavedKnowledgeNote = {
    id: `kn-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
    title: title.trim() || "Chat finding",
    excerpt: excerpt.slice(0, 400),
    sourceChatId,
    savedAt: new Date().toISOString(),
  };
  const next = [note, ...getSavedKnowledgeNotes()];
  safeSet(KNOWLEDGE_SAVED_KEY, JSON.stringify(next));
  return note;
}

export function useWorkspaceSubscription(tick?: () => void) {
  const [, setVersion] = useState(0);
  useEffect(() => {
    const handler = () => {
      setVersion((v) => v + 1);
      tick?.();
    };
    window.addEventListener(EVENT_NAME, handler);
    return () => window.removeEventListener(EVENT_NAME, handler);
  }, [tick]);
}
