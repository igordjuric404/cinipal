import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll } from "vitest";
import { signOutMock } from "../mocks/accounts";
import { resetDb } from "../mocks/db";
import { handlers } from "../mocks/handlers";

/** The same mock API as `make web-mock`. Use server.use(...) to override one route in a test. */
export const server = setupServer(...handlers);

beforeAll(() => server.listen({ onUnhandledRequest: "error" }));
afterEach(() => {
  cleanup();
  server.resetHandlers();
  resetDb();
  signOutMock();
  document.cookie = "cinipal_csrf=; path=/; max-age=0";
  window.history.replaceState(null, "", "/");
});
afterAll(() => server.close());
