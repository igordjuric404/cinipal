import { useMutation, useQuery } from "@tanstack/react-query";
import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import { Link, Navigate, NavLink, Outlet, useLocation } from "react-router";
import type { Me } from "../api/auth";
import { api } from "../api/client";
import { listInvestigations } from "../api/investigations";
import { can, useMe, useSession, useSignOut } from "../auth/session";
import { EmptyState, ErrorNotice, Loading } from "../ui/states";
import { getAllPages } from "./App";
import type { PageModule } from "./pages";
import { TimePreferencesProvider } from "./time";
import {
  getInvestigationFlags,
  getOrgName,
  toggleInvestigationFlag,
  useWorkspaceSubscription,
} from "./workspaceStore";
import "./shell.css";

interface SidebarChatItem {
  id: string;
  title: string;
  pinned?: boolean;
  starred?: boolean;
  updated_at?: string;
  created_at: string;
}

interface NavGroup {
  id: string;
  label: string;
  items: { path: string; label: string; to: string; icon: string }[];
}

const NAV_GROUPS: NavGroup[] = [
  {
    id: "workspace",
    label: "Workspace",
    items: [
      { path: "", label: "Home", to: "/", icon: "home" },
      { path: "chat", label: "Chat", to: "/chat", icon: "chat" },
      { path: "investigations", label: "Investigations", to: "/investigations", icon: "search" },
    ],
  },
  {
    id: "operations",
    label: "Operations",
    items: [
      { path: "on-call", label: "On-call", to: "/on-call", icon: "bell" },
      { path: "workers", label: "Workers", to: "/workers", icon: "cpu" },
      { path: "issues", label: "Issues", to: "/issues", icon: "alert" },
      { path: "tasks", label: "Tasks", to: "/tasks", icon: "check" },
    ],
  },
  {
    id: "platform",
    label: "Platform",
    items: [
      { path: "knowledge", label: "Knowledge", to: "/knowledge", icon: "book" },
      { path: "actions", label: "Actions", to: "/actions", icon: "bolt" },
      { path: "tools", label: "Tool permissions", to: "/tools", icon: "check" },
      { path: "integrations", label: "Integrations", to: "/integrations", icon: "plug" },
      { path: "analytics", label: "Analytics", to: "/analytics", icon: "chart" },
      { path: "settings", label: "Settings", to: "/settings", icon: "sliders" },
    ],
  },
];

function NavIcon({ name }: { name: string }) {
  const props = {
    width: 15,
    height: 15,
    viewBox: "0 0 16 16",
    fill: "none",
    stroke: "currentColor",
    strokeWidth: 1.5,
    strokeLinecap: "round" as const,
    strokeLinejoin: "round" as const,
    "aria-hidden": true,
  };
  switch (name) {
    case "home":
      return (
        <svg {...props}>
          <path d="M2.5 7.2 8 2.5l5.5 4.7v6.3h-3.8V9.8H6.3v3.7H2.5V7.2Z" />
        </svg>
      );
    case "chat":
      return (
        <svg {...props}>
          <path d="M2.5 3.5h11v7.5H6l-3.5 2.5V3.5Z" />
        </svg>
      );
    case "search":
      return (
        <svg {...props}>
          <circle cx="7" cy="7" r="4.2" />
          <path d="m10.2 10.2 3.3 3.3" />
        </svg>
      );
    case "bell":
      return (
        <svg {...props}>
          <path d="M4.2 11V7a3.8 3.8 0 0 1 7.6 0v4l1.2 1.5H3L4.2 11Z" />
          <path d="M6.8 13.8a1.3 1.3 0 0 0 2.4 0" />
        </svg>
      );
    case "cpu":
      return (
        <svg {...props}>
          <rect x="4" y="4" width="8" height="8" rx="1.2" />
          <path d="M6.5 2v2M9.5 2v2M6.5 12v2M9.5 12v2M2 6.5h2M2 9.5h2M12 6.5h2M12 9.5h2" />
        </svg>
      );
    case "alert":
      return (
        <svg {...props}>
          <circle cx="8" cy="8" r="5.8" />
          <path d="M8 5v3.5M8 11h.01" />
        </svg>
      );
    case "check":
      return (
        <svg {...props}>
          <rect x="2.5" y="2.5" width="11" height="11" rx="2" />
          <path d="m5.3 8.1 1.8 1.8 3.6-3.8" />
        </svg>
      );
    case "book":
      return (
        <svg {...props}>
          <path d="M3 3h4.5a1.5 1.5 0 0 1 1.5 1.5V13a1.5 1.5 0 0 0-1.5-1.2H3V3Z" />
          <path d="M13 3H8.5A1.5 1.5 0 0 0 7 4.5V13a1.5 1.5 0 0 1 1.5-1.2H13V3Z" />
        </svg>
      );
    case "bolt":
      return (
        <svg {...props}>
          <path d="M8.8 2 3.8 9h4l-.6 5 5-7h-4l.6-5Z" />
        </svg>
      );
    case "plug":
      return (
        <svg {...props}>
          <path d="M6 2.5v3M10 2.5v3M4.5 5.5h7v2.3a3.5 3.5 0 0 1-7 0V5.5ZM8 11.3v2.7" />
        </svg>
      );
    case "chart":
      return (
        <svg {...props}>
          <path d="M3 13V8M8 13V4M13 13V6" />
        </svg>
      );
    default:
      return (
        <svg {...props}>
          <path d="M3 4.5h10M3 8h10M3 11.5h10" />
          <circle cx="5.5" cy="4.5" r="1.2" fill="currentColor" />
          <circle cx="10.5" cy="8" r="1.2" fill="currentColor" />
          <circle cx="6.5" cy="11.5" r="1.2" fill="currentColor" />
        </svg>
      );
  }
}

export function RequireSession() {
  const session = useSession();
  const location = useLocation();
  if (session.isPending) return <Loading label="Loading Cinipal" full />;
  if (session.isError) {
    return (
      <main className="centered">
        <ErrorNotice error={session.error} onRetry={() => void session.refetch()} />
      </main>
    );
  }
  if (!session.data) {
    const here = location.pathname + location.search + location.hash;
    return <Navigate to={here === "/" ? "/sign-in" : `/sign-in?${new URLSearchParams({ return_to: here })}`} replace />;
  }
  return (
    <TimePreferencesProvider>
      <Shell me={session.data} />
    </TimePreferencesProvider>
  );
}

type LibraryFilter = "recent" | "pinned" | "starred";

interface LibraryEntry {
  id: string;
  kind: "chat" | "inv";
  title: string;
  to: string;
  timestamp: string;
  pinned: boolean;
  starred: boolean;
}

function initialsFromEmail(email: string): string {
  const local = email.split("@")[0] ?? "U";
  const parts = local.split(/[._-]+/).filter(Boolean);
  if (parts.length >= 2) return `${parts[0]![0]}${parts[1]![0]}`.toUpperCase();
  return local.slice(0, 2).toUpperCase();
}

function Shell({ me }: { me: Me }) {
  useWorkspaceSubscription();
  const signOut = useMutation({ mutationFn: useSignOut() });
  const [libraryFilter, setLibraryFilter] = useState<LibraryFilter>("recent");
  const [profileOpen, setProfileOpen] = useState(false);
  const profileRef = useRef<HTMLDivElement>(null);

  const allPages = useMemo(() => getAllPages(), []);
  const pageByPath = useMemo(() => new Map(allPages.map((p) => [p.path, p])), [allPages]);

  const chatsQuery = useQuery({
    queryKey: ["chats", "list"],
    enabled: __MOCK_API__,
    queryFn: async () => {
      try {
        const res = await api.get<{ items: SidebarChatItem[] }>("/api/v1/chats");
        return res.items;
      } catch {
        return [] as SidebarChatItem[];
      }
    },
    staleTime: 10_000,
    retry: false,
  });

  const invQuery = useQuery({
    queryKey: ["investigations", "sidebar"],
    queryFn: () => listInvestigations({ scope: "mine", limit: 6 }),
    staleTime: 30_000,
    retry: false,
  });

  useEffect(() => {
    if (!profileOpen) return;
    const onDown = (event: MouseEvent) => {
      if (profileRef.current && !profileRef.current.contains(event.target as Node)) {
        setProfileOpen(false);
      }
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setProfileOpen(false);
    };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [profileOpen]);

  const invFlags = getInvestigationFlags();

  const libraryItems = useMemo(() => {
    const entries: LibraryEntry[] = [];
    for (const chat of chatsQuery.data ?? []) {
      entries.push({
        id: chat.id,
        kind: "chat",
        title: chat.title || "Untitled chat",
        to: `/chat/${chat.id}`,
        timestamp: chat.updated_at || chat.created_at,
        pinned: Boolean(chat.pinned),
        starred: Boolean(chat.starred),
      });
    }
    for (const inv of invQuery.data?.items ?? []) {
      const flags = invFlags[inv.id];
      entries.push({
        id: inv.id,
        kind: "inv",
        title: inv.title,
        to: `/investigations/${inv.id}`,
        timestamp: inv.created_at,
        pinned: Boolean(flags?.pinned),
        starred: Boolean(flags?.starred),
      });
    }
    entries.sort((a, b) => Date.parse(b.timestamp) - Date.parse(a.timestamp));
    const filtered =
      libraryFilter === "pinned"
        ? entries.filter((item) => item.pinned)
        : libraryFilter === "starred"
          ? entries.filter((item) => item.starred)
          : entries;
    return filtered.slice(0, 6);
  }, [chatsQuery.data, invQuery.data?.items, invFlags, libraryFilter]);

  const orgName = getOrgName();

  return (
    <div className="shell shell-parity">
      <a className="skip-link" href="#content">
        Skip to content
      </a>
      <header className="sidebar sidebar-parity">
        <div className="sidebar-brand">
          <Link to="/" className="wordmark sidebar-wordmark">
            Cinipal
          </Link>
          {__MOCK_API__ && <span className="mock-flag sidebar-mock-pill">Mock</span>}
        </div>

        <Link to="/investigations" className="button primary sidebar-new-cta">
          <span aria-hidden="true">+</span> New investigation
        </Link>

        <div className="sidebar-scroll">
          <nav aria-label="Main" className="sidebar-nav">
            {NAV_GROUPS.map((group) => {
              const visibleItems = group.items.filter((item) => {
                const mod = pageByPath.get(item.path);
                return mod && can(me, mod.permission);
              });
              if (visibleItems.length === 0) return null;
              return (
                <div key={group.id} className="sidebar-nav-group">
                  <p className="sidebar-group-label">{group.label}</p>
                  <ul>
                    {visibleItems.map((item) => (
                      <li key={item.to}>
                        <NavLink to={item.to} end={item.to === "/"}>
                          <NavIcon name={item.icon} />
                          <span>{item.label}</span>
                        </NavLink>
                      </li>
                    ))}
                  </ul>
                </div>
              );
            })}
          </nav>

          <section className="sidebar-library" aria-label="Recent chats and investigations">
            <div className="sidebar-library-tabs" role="group" aria-label="Sidebar items filter">
              {(["recent", "pinned", "starred"] as const).map((tab) => (
                <button
                  key={tab}
                  type="button"
                  aria-pressed={libraryFilter === tab}
                  className={`sidebar-library-tab ${libraryFilter === tab ? "active" : ""}`}
                  onClick={() => setLibraryFilter(tab)}
                >
                  {tab === "recent" ? "Recent" : tab === "pinned" ? "Pinned" : "Starred"}
                </button>
              ))}
            </div>

            {libraryItems.length === 0 ? (
              <p className="sidebar-library-empty">
                {libraryFilter === "recent"
                  ? "No recent items yet."
                  : libraryFilter === "pinned"
                    ? "No pinned chats or investigations."
                    : "No starred chats or investigations."}
              </p>
            ) : (
              <ul className="sidebar-library-list">
                {libraryItems.map((item) => (
                  <li key={`${item.kind}-${item.id}`} className="sidebar-library-row">
                    <Link to={item.to} className="sidebar-library-link" title={item.title}>
                      <span className={`sidebar-kind-tag sidebar-kind-${item.kind}`}>
                        {item.kind === "chat" ? "Chat" : "Inv"}
                      </span>
                      <span className="sidebar-library-title">{item.title}</span>
                    </Link>
                    {item.kind === "inv" && (
                      <button
                        type="button"
                        className={`sidebar-star-btn ${item.starred ? "is-active" : ""}`}
                        aria-label={item.starred ? `Unstar ${item.title}` : `Star ${item.title}`}
                        title={item.starred ? "Unstar" : "Star"}
                        onClick={() => toggleInvestigationFlag(item.id, "starred")}
                      >
                        {item.starred ? "★" : "☆"}
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>

        <div className="sidebar-profile" ref={profileRef}>
          {profileOpen && (
            <div className="sidebar-profile-menu" role="menu" aria-label="Organization and profile menu">
              <div className="sidebar-profile-menu-head">
                <p className="sidebar-org-title">{orgName}</p>
                <p className="muted sidebar-menu-email">{me.user.email}</p>
              </div>
              <Link
                to="/settings/account"
                role="menuitem"
                className="sidebar-menu-item"
                onClick={() => setProfileOpen(false)}
              >
                Account management
              </Link>
              <Link
                to="/settings/personalization"
                role="menuitem"
                className="sidebar-menu-item"
                onClick={() => setProfileOpen(false)}
              >
                Personalization
              </Link>
              <Link
                to="/settings"
                role="menuitem"
                className="sidebar-menu-item"
                onClick={() => setProfileOpen(false)}
              >
                Workspace settings
              </Link>
              <button
                type="button"
                role="menuitem"
                className="sidebar-menu-item sidebar-menu-signout"
                onClick={() => signOut.mutate()}
                disabled={signOut.isPending}
              >
                {signOut.isPending ? "Signing out…" : "Sign out"}
              </button>
            </div>
          )}

          <button
            type="button"
            className="sidebar-profile-trigger"
            aria-haspopup="menu"
            aria-expanded={profileOpen}
            onClick={() => setProfileOpen((open) => !open)}
          >
            <span className="sidebar-avatar" aria-hidden="true">
              {initialsFromEmail(me.user.email)}
            </span>
            <span className="sidebar-profile-meta">
              <span className="sidebar-profile-org">{orgName}</span>
              <span className="sidebar-profile-email" title={me.user.email}>
                {me.user.email}
              </span>
            </span>
            {me.role && (
              <span className="sidebar-role-pill">{me.role === "admin" ? "Admin" : "Member"}</span>
            )}
          </button>

          {signOut.isError && (
            <p className="error-text sidebar-signout-error" role="alert">
              Sign-out failed. Try again.
            </p>
          )}
        </div>
      </header>
      <main id="content" tabIndex={-1}>
        <Suspense fallback={<Loading label="Loading page" />}><Outlet /></Suspense>
      </main>
    </div>
  );
}

export function RequirePermission({ page }: { page: PageModule }) {
  const me = useMe();
  useEffect(() => {
    document.title = `${page.title} · Cinipal`;
    return () => {
      document.title = "Cinipal";
    };
  }, [page.title]);
  if (!can(me, page.permission)) {
    return (
      <EmptyState title="You do not have access to this page">
        Only an organization admin can open {page.title}.
      </EmptyState>
    );
  }
  return page.element;
}
