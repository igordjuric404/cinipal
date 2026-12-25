import { QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter, RouterProvider } from "react-router";
import { createQueryClient, createRoutes } from "../app/App";
import { type AccountName, signInAs } from "../mocks/accounts";
import { MOCK_PROVIDER_PATH, MockProviderPage } from "../mocks/MockProviderPage";

/** Render the whole app at a URL, signed in as a mock account (or not signed in). */
export function renderApp(url = "/", account?: AccountName) {
  if (account) signInAs(account);
  const router = createMemoryRouter(createRoutes([{ path: MOCK_PROVIDER_PATH, element: <MockProviderPage /> }]), {
    initialEntries: [url],
  });
  const client = createQueryClient();
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  return { router, client, user: userEvent.setup() };
}
