import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Navigate, useSearchParams } from "react-router";
import { getProviders } from "../api/auth";
import { ErrorNotice, Loading } from "../ui/states";
import { useSession } from "./session";

/** The server checks this again; here it only keeps a bad link from leaving the app. */
export function localPath(value: string | null): string {
  return value && /^\/(?![/\\])[^\\\s]*$/.test(value) ? value : "/";
}

export function SignInPage() {
  const [params] = useSearchParams();
  const returnTo = localPath(params.get("return_to"));
  const session = useSession();
  const providers = useQuery({ queryKey: ["providers"], queryFn: getProviders });
  const [leaving, setLeaving] = useState(false);

  if (session.data) return <Navigate to={returnTo} replace />;

  const oidc = providers.data?.oidc;
  return (
    <main className="sign-in">
      <div className="sign-in-panel">
        <p className="wordmark">Cinipal</p>
        <h1>Sign in</h1>
        {providers.isPending && <Loading label="Checking sign-in options" />}
        {providers.isError && <ErrorNotice error={providers.error} onRetry={() => void providers.refetch()} />}
        {oidc?.enabled && (
          <>
            <p className="muted">Use your organization's account. You return here afterwards.</p>
            <a
              className="button primary wide"
              href={`${oidc.login_url}?${new URLSearchParams({ return_to: returnTo })}`}
              onClick={() => setLeaving(true)}
              aria-busy={leaving}
            >
              {leaving ? "Opening your provider…" : "Continue with single sign-on"}
            </a>
          </>
        )}
        {oidc && !oidc.enabled && (
          <div className="notice" role="status">
            <p>{oidc.problem ?? "Sign-in is not available."}</p>
            <p className="muted">Ask the person who runs Cinipal to set up a sign-in provider.</p>
          </div>
        )}
      </div>
    </main>
  );
}
