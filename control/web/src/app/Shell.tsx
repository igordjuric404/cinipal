import { useMutation } from "@tanstack/react-query";
import { useEffect } from "react";
import { Navigate, NavLink, Outlet, useLocation } from "react-router";
import type { Me } from "../api/auth";
import { can, useMe, useSession, useSignOut } from "../auth/session";
import { EmptyState, ErrorNotice, Loading } from "../ui/states";
import { type PageModule, pages } from "./pages";

export function RequireSession() {
  const session = useSession();
  const location = useLocation();
  if (session.isPending) return <Loading label="Loading Cinipal" full />;
  if (session.isError) {
    return (
      <main className="centered">
        <ErrorNotice error={session.error} onRetry={() => void session.refetch()} />
      </main>
    );
  }
  if (!session.data) {
    const here = location.pathname + location.search + location.hash;
    return <Navigate to={here === "/" ? "/sign-in" : `/sign-in?${new URLSearchParams({ return_to: here })}`} replace />;
  }
  return <Shell me={session.data} />;
}

function Shell({ me }: { me: Me }) {
  const signOut = useMutation({ mutationFn: useSignOut() });
  return (
    <div className="shell">
      <a className="skip-link" href="#content">
        Skip to content
      </a>
      <header className="sidebar">
        <p className="wordmark">Cinipal</p>
        <nav aria-label="Main">
          <ul>
            {pages
              .filter((page) => page.navOrder !== null && can(me, page.permission))
              .map((page) => (
                <li key={page.path}>
                  <NavLink to={`/${page.path}`}>{page.title}</NavLink>
                </li>
              ))}
          </ul>
        </nav>
        <div className="account">
          {__MOCK_API__ && <p className="mock-flag">Mock data</p>}
          <p className="account-email" title={me.user.email}>
            {me.user.email}
          </p>
          {me.role && <p className="muted">{me.role === "admin" ? "Admin" : "Member"}</p>}
          <button type="button" className="button" onClick={() => signOut.mutate()} disabled={signOut.isPending}>
            {signOut.isPending ? "Signing out…" : "Sign out"}
          </button>
          {signOut.isError && (
            <p className="error-text" role="alert">
              Sign-out failed. Try again.
            </p>
          )}
        </div>
      </header>
      <main id="content" tabIndex={-1}>
        <Outlet />
      </main>
    </div>
  );
}

export function RequirePermission({ page }: { page: PageModule }) {
  const me = useMe();
  useEffect(() => {
    document.title = `${page.title} · Cinipal`;
    return () => {
      document.title = "Cinipal";
    };
  }, [page.title]);
  if (!can(me, page.permission)) {
    return (
      <EmptyState title="You do not have access to this page">
        Only an organization admin can open {page.title}.
      </EmptyState>
    );
  }
  return page.element;
}
