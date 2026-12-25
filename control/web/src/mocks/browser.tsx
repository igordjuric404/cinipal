import { setupWorker } from "msw/browser";
import type { RouteObject } from "react-router";
import { handlers } from "./handlers";
import { MOCK_PROVIDER_PATH, MockProviderPage } from "./MockProviderPage";

/** Starts the mock API and returns the routes that exist only with it. */
export async function startMockApi(): Promise<RouteObject[]> {
  await setupWorker(...handlers).start({
    onUnhandledRequest(request, print) {
      // A call to a route with no mock is a mistake; assets and pages are not.
      if (/^\/(api|auth)\//.test(new URL(request.url).pathname)) print.error();
    },
  });
  return mockRoutes;
}

export const mockRoutes: RouteObject[] = [{ path: MOCK_PROVIDER_PATH, element: <MockProviderPage /> }];
