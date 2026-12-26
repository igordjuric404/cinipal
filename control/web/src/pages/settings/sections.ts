import type { Me, Permission } from "../../api/auth";
import { can } from "../../auth/session";

export type SettingsSectionId =
  | "personalization"
  | "channels"
  | "actions"
  | "usage"
  | "account"
  | "connectors"
  | "api-keys"
  | "mcp";

export interface SettingsSection {
  id: SettingsSectionId;
  label: string;
  permission?: Permission;
}

export const SETTINGS_SECTIONS: readonly SettingsSection[] = [
  { id: "personalization", label: "Personalization" },
  { id: "channels", label: "Channel management", permission: "connections.manage" },
  { id: "actions", label: "Actions", permission: "actions.policy" },
  { id: "usage", label: "Usage and limits" },
  { id: "account", label: "Account management" },
  { id: "connectors", label: "Infrastructure (Connectors)", permission: "connections.manage" },
  { id: "api-keys", label: "API keys", permission: "keys.manage_own" },
  { id: "mcp", label: "MCP", permission: "keys.manage_own" },
];

export function canAccessSection(me: Me, section: SettingsSection): boolean {
  return can(me, section.permission);
}

export function visibleSections(me: Me): SettingsSection[] {
  return SETTINGS_SECTIONS.filter((section) => (__MOCK_API__ || section.id !== "channels") && canAccessSection(me, section));
}
