import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { createBrowserRouter, Navigate, type RouteObject, RouterProvider } from "react-router";
import { ApiError } from "../api/client";
import { SESSION_KEY } from "../auth/session";
import { SignInPage } from "../auth/SignInPage";
import { CrashPage, NotFoundPage } from "../ui/states";
import { type PageModule, pages } from "./pages";
import { placeholderPages } from "./Placeholders";
import { RequirePermission, RequireSession } from "./Shell";

export function getAllPages(): PageModule[] {
  const existingPaths = new Set(pages.map((p) => p.path));
  const placeholders = placeholderPages.filter((p) => !existingPaths.has(p.path));
  return [...pages, ...placeholders];
}

export function createQueryClient(): QueryClient {
  // Any 401 means the session ended: the shell then sends the person to the sign-in page.
  const onError = (error: Error) => {
    if (error instanceof ApiError && error.status === 401) client.setQueryData(SESSION_KEY, null);
  };
  const client = new QueryClient({
    queryCache: new QueryCache({ onError }),
    mutationCache: new MutationCache({ onError }),
    defaultOptions: {
      queries: {
        // Only a server or network failure is worth another try.
        retry: (count, error) => count < 2 && error instanceof ApiError && (error.status === 0 || error.status >= 500),
        retryDelay: (count) => 300 * 2 ** count,
      },
    },
  });
  return client;
}

export function createRoutes(extraRoutes: RouteObject[] = []): RouteObject[] {
  const allPages = getAllPages();
  const homePage = allPages.find((page) => page.path === "");
  const nonIndexPages = allPages.filter((page) => page.path !== "");

  return [
    { path: "/sign-in", element: <SignInPage />, errorElement: <CrashPage /> },
    ...extraRoutes,
    {
      path: "/",
      element: <RequireSession />,
      errorElement: <CrashPage />,
      children: [
        {
          index: true,
          element: homePage ? <RequirePermission page={homePage} /> : <Navigate to="/investigations" replace />,
          errorElement: <CrashPage />,
        },
        ...nonIndexPages.map((page) => ({
          path: page.path,
          element: <RequirePermission page={page} />,
          errorElement: <CrashPage />,
          children: page.children,
        })),
        { path: "*", element: <NotFoundPage /> },
      ],
    },
  ];
}

export function App({ extraRoutes }: { extraRoutes?: RouteObject[] }) {
  const [client] = useState(createQueryClient);
  const [router] = useState(() => createBrowserRouter(createRoutes(extraRoutes)));
  return (
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  );
}
