import type { ReactNode } from "react";
import { Link, useRouteError } from "react-router";
import { ApiError } from "../api/client";

export function Loading({ label, full }: { label: string; full?: boolean }) {
  return (
    <p className={full ? "loading centered" : "loading"} role="status">
      {label}…
    </p>
  );
}

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <section className="empty">
      <h2>{title}</h2>
      {children && <p className="muted">{children}</p>}
    </section>
  );
}

export function ErrorNotice({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  return (
    <div className="notice error" role="alert">
      <p>{error instanceof ApiError ? error.message : "Something went wrong."}</p>
      {onRetry && (
        <button type="button" className="button" onClick={onRetry}>
          Try again
        </button>
      )}
    </div>
  );
}

export function NotFoundPage() {
  return (
    <EmptyState title="This page does not exist">
      <Link to="/investigations">Go to Investigations</Link>
    </EmptyState>
  );
}

export function CrashPage() {
  console.error(useRouteError());
  return (
    <main className="centered">
      <div className="notice error" role="alert">
        <p>This page stopped working.</p>
        <button type="button" className="button" onClick={() => window.location.reload()}>
          Reload
        </button>
      </div>
    </main>
  );
}
