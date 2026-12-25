import type { HttpHandler } from "msw";

/** Every file in handlers/ exports `handlers`; adding a file is enough to register it. */
const modules = import.meta.glob<{ handlers: HttpHandler[] }>("./handlers/*.ts", { eager: true });

export const handlers = Object.values(modules).flatMap((module) => module.handlers);
