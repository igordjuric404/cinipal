import { useMutation, useQuery } from "@tanstack/react-query";
import { getRetention } from "../../api/settings";
import { useSession, useSignOut } from "../../auth/session";
import { ErrorNotice, Loading } from "../../ui/states";
import { useFormatTime } from "./time";

export function AccountSection() {
  const { data: me } = useSession();
  const formatTime = useFormatTime();
  const signOut = useMutation({ mutationFn: useSignOut() });
  const retention = useQuery({
    queryKey: ["settings", "retention"],
    queryFn: getRetention,
  });

  if (!me) return null;

  const roleLabel = me.role === "admin" ? "Admin" : me.role === "member" ? "Member" : "—";

  return (
    <section className="settings-section" aria-labelledby="settings-account-heading">
      <div className="settings-section-head">
        <div>
          <h2 id="settings-account-heading">Account management</h2>
          <p className="settings-lead">Your signed-in profile, active session, and organization data retention.</p>
        </div>
      </div>

      <div className="settings-card">
        <h3>Profile</h3>
        <dl className="settings-dl">
          <dt>Email</dt>
          <dd>{me.user.email}</dd>
          <dt>Role</dt>
          <dd>{roleLabel}</dd>
          <dt>Organization</dt>
          <dd>
            <code className="settings-code">{me.org_id}</code>
          </dd>
          <dt>Session expires</dt>
          <dd>
            <time dateTime={me.expires_at}>{formatTime(me.expires_at)}</time>
          </dd>
        </dl>

        <div className="settings-actions">
          <button
            type="button"
            className="button"
            onClick={() => signOut.mutate()}
            disabled={signOut.isPending}
          >
            {signOut.isPending ? "Signing out…" : "Sign out"}
          </button>
          {signOut.isError && (
            <p className="error-text" role="alert">
              Sign-out failed. Try again.
            </p>
          )}
        </div>
      </div>

      <div className="settings-card">
        <h3>Data retention</h3>
        {retention.isPending && <Loading label="Loading retention policy" />}
        {retention.isError && <ErrorNotice error={retention.error} onRetry={() => void retention.refetch()} />}
        {retention.data && (
          <>
            <p>{retention.data.statement}</p>
            <dl className="settings-dl">
              <dt>Session state</dt>
              <dd>{retention.data.session_state_retention_days} days</dd>
              <dt>Learned knowledge</dt>
              <dd>
                {retention.data.learned_knowledge_retention === "keep"
                  ? "Keep until removed"
                  : "Expire after retention window"}
              </dd>
            </dl>
          </>
        )}
      </div>
    </section>
  );
}
