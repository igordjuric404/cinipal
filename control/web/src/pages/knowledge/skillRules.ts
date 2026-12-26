/** Skill editor rules from REQ-KNW-197 and REQ-KNW-062. */
export const DESCRIPTION_MAX = 1024;
export const DESCRIPTION_LIMIT_MESSAGE = "Descriptions are limited to 1024 characters";
export const DESCRIPTION_HINT = "Describe when to use it, not what it contains";

export const ADD_MENU_ITEMS = ["Import from template", "Import from GitHub", "New Skill"] as const;

export function clipDescription(value: string): string {
  return value.length > DESCRIPTION_MAX ? value.slice(0, DESCRIPTION_MAX) : value;
}
