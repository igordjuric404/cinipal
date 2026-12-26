import { lazy, type ReactNode } from "react";
import { NavLink, Outlet, useLocation } from "react-router";
import type { PageModule } from "../../app/pages";
import { useSession } from "../../auth/session";
import { PageHeader } from "../../ui/PageHeader";
import { EmptyState } from "../../ui/states";
const AccountSection = lazy(() => import("./AccountSection").then((module) => ({ default: module.AccountSection })));
const KeysSection = lazy(() => import("./KeysSection").then((module) => ({ default: module.KeysSection })));
const PersonalizationSection = lazy(() => import("./PersonalizationSection").then((module) => ({ default: module.PersonalizationSection })));
import { ActionsSettingsSection, ChannelManagementSection, ConnectorsSection } from "./PlaceholderSections";
import { canAccessSection, SETTINGS_SECTIONS, type SettingsSectionId, visibleSections } from "./sections";
const UsageSection = lazy(() => import("./UsageSection").then((module) => ({ default: module.UsageSection })));
import "./settings.css";

function RequireSection({ id, children }: { id: SettingsSectionId; children: ReactNode }) {
  const { data: me } = useSession();
  if (!me) return null;
  const section = SETTINGS_SECTIONS.find((candidate) => candidate.id === id)!;
  if (!__MOCK_API__ && id === "channels") return <EmptyState title="Section unavailable" />;
  if (!canAccessSection(me, section)) {
    return (
      <EmptyState title="You do not have access to this section">
        Only an organization admin can open {section.label}.
      </EmptyState>
    );
  }
  return <>{children}</>;
}

function SettingsLayout() {
  const { data: me } = useSession();
  const location = useLocation();
  if (!me) return null;
  const sections = visibleSections(me);
  const isIndex = location.pathname === "/settings" || location.pathname === "/settings/";

  return (
    <>
      <PageHeader title="Settings" />
      <div className="settings-layout">
        <nav className="settings-nav" aria-label="Settings sections">
          <ul>
            {sections.map((section) => (
              <li key={section.id}>
                <NavLink
                  to={`/settings/${section.id}`}
                  className={({ isActive }) => (isActive || (isIndex && section.id === "personalization") ? "active" : undefined)}
                >
                  {section.label}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
        <div className="settings-content">
          <Outlet />
        </div>
      </div>
    </>
  );
}

export const page: PageModule = {
  title: "Settings",
  path: "settings",
  navOrder: 40,
  element: <SettingsLayout />,
  children: [
    {
      index: true,
      element: (
        <RequireSection id="personalization">
          <PersonalizationSection />
        </RequireSection>
      ),
    },
    {
      path: "personalization",
      element: (
        <RequireSection id="personalization">
          <PersonalizationSection />
        </RequireSection>
      ),
    },
    {
      path: "channels",
      element: (
        <RequireSection id="channels">
          <ChannelManagementSection />
        </RequireSection>
      ),
    },
    {
      path: "actions",
      element: (
        <RequireSection id="actions">
          <ActionsSettingsSection />
        </RequireSection>
      ),
    },
    {
      path: "usage",
      element: (
        <RequireSection id="usage">
          <UsageSection />
        </RequireSection>
      ),
    },
    {
      path: "account",
      element: (
        <RequireSection id="account">
          <AccountSection />
        </RequireSection>
      ),
    },
    {
      path: "connectors",
      element: (
        <RequireSection id="connectors">
          <ConnectorsSection />
        </RequireSection>
      ),
    },
    {
      path: "api-keys",
      element: (
        <RequireSection id="api-keys">
          <KeysSection
            kind="personal"
            title="API keys"
            lead="Create personal API keys for CLI and API access. Keys are shown only once when created."
            createLabel="Create API key"
            emptyTitle="No personal API keys yet"
            emptyBody="Create a personal API key to authenticate scripts or CLI tools as your user."
          />
        </RequireSection>
      ),
    },
    {
      path: "mcp",
      element: (
        <RequireSection id="mcp">
          <KeysSection
            kind="mcp"
            title="MCP"
            lead="Create MCP keys to connect external AI clients to Cinipal. Each plain key is shown once on creation."
            createLabel="Create MCP key"
            emptyTitle="No MCP keys yet"
            emptyBody="Create an MCP key to connect an MCP client to your Cinipal workspace."
          />
        </RequireSection>
      ),
    },
  ],
};
