import type { RouteObject } from "react-router";
import type { Permission } from "../api/auth";

/**
 * One top-level page. A folder under src/pages/ with a page.tsx that exports `page`
 * is routed and listed in the sidebar; no shared file needs an edit.
 */
export interface PageModule {
  title: string;
  /** Router path without the leading slash. Child routes go into `children`. */
  path: string;
  /** Position in the sidebar, or null for a page that is only linked to. */
  navOrder: number | null;
  /** Without this permission the page is hidden, and its URL shows "no access". */
  permission?: Permission;
  element: React.ReactNode;
  children?: RouteObject[];
}

const modules = import.meta.glob<{ page: PageModule }>("../pages/*/page.tsx", { eager: true });

export const pages: PageModule[] = Object.values(modules)
  .map((module) => module.page)
  .sort((a, b) => (a.navOrder ?? Infinity) - (b.navOrder ?? Infinity));
