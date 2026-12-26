import type { Me, Permission, Role } from "../api/auth";

export const ORG_ID = "00000000-0000-4000-8000-000000000001";

const MEMBER: Permission[] = [
  "investigations.run",
  "investigations.read_own",
  "sessions.read",
  "knowledge.read",
  "knowledge.write",
  "actions.approve",
  "keys.manage_own",
];
const ADMIN: Permission[] = [
  ...MEMBER,
  "investigations.read_all",
  "events.read",
  "actions.policy",
  "connections.manage",
  "triggers.manage",
  "analytics.read",
  "limits.manage",
];

export interface Account {
  id: string;
  email: string;
  role: Role;
  permissions: Permission[];
}

export const ACCOUNTS = {
  admin: { id: "user-ada", email: "ada@example.test", role: "admin", permissions: ADMIN },
  member: { id: "user-grace", email: "grace@example.test", role: "member", permissions: MEMBER },
  other: { id: "user-linus", email: "linus@example.test", role: "member", permissions: MEMBER },
} satisfies Record<string, Account>;

export type AccountName = keyof typeof ACCOUNTS;

export const person = (account: Account) => ({ id: account.id, email: account.email });

export const toMe = (account: Account): Me => ({
  user: person(account),
  org_id: ORG_ID,
  role: account.role,
  permissions: account.permissions,
  expires_at: new Date(Date.now() + 30 * 60_000).toISOString(),
});

// localStorage, so a reload and a citation opened in a new tab stay signed in.
const KEY = "cinipal-mock-account";

export function signInAs(name: AccountName): void {
  localStorage.setItem(KEY, name);
  ensureCsrfCookie();
}

export function signOutMock(): void {
  localStorage.removeItem(KEY);
}

export function currentAccount(): Account | null {
  const name = localStorage.getItem(KEY);
  return name && name in ACCOUNTS ? ACCOUNTS[name as AccountName] : null;
}

export function ensureCsrfCookie(): void {
  if (!/(^|; )cinipal_csrf=/.test(document.cookie)) document.cookie = "cinipal_csrf=mock-csrf-token; path=/; samesite=strict";
}
