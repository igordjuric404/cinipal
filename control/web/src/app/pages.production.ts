import type { PageModule } from "./pages";

const modules = import.meta.glob<{ page: PageModule }>([
  "../pages/*/page.tsx",
  "!../pages/chat/page.tsx",
  "!../pages/issues/page.tsx",
  "!../pages/tasks/page.tsx",
  "!../pages/workers/page.tsx",
], { eager: true });

export const pages = Object.values(modules)
  .map((module) => module.page)
  .sort((a, b) => (a.navOrder ?? Infinity) - (b.navOrder ?? Infinity));
