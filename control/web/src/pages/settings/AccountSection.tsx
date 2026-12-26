import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { createSlackLinkCode, getRetention, getSlackIdentity, unlinkSlackIdentity, type SlackLinkCodeResponse } from "../../api/settings";
import { useFormatTime } from "../../app/time";
import { useSession, useSignOut } from "../../auth/session";
import { ErrorNotice, Loading } from "../../ui/states";

export function AccountSection() {
  const { data: me } = useSession();
  const formatTime = useFormatTime();
  const signOut = useMutation({ mutationFn: useSignOut() });
  const retention = useQuery({
    queryKey: ["settings", "retention"],
    queryFn: getRetention,
  });

  const [pendingCode, setPendingCode] = useState<SlackLinkCodeResponse | null>(null);
  const identity = useQuery({
    queryKey: ["settings", "slack-identity", me?.user.id],
    queryFn: getSlackIdentity,
    enabled: Boolean(me),
    refetchInterval: (query) => pendingCode && new Date(pendingCode.expires_at).getTime() > Date.now()
      && !query.state.data?.items.some((item) => item.confirmed_at) ? 3000 : false,
  });
  const slackLinks = identity.data?.items ?? [];
  const confirmed = slackLinks.some((item) => item.confirmed_at);
  const unlink = useMutation({
    mutationFn: unlinkSlackIdentity,
    onSuccess: async () => {
      setPendingCode(null);
      await identity.refetch();
    },
  });
  const [copiedCode, setCopiedCode] = useState(false);

  const linkCodeMutation = useMutation({
    mutationFn: createSlackLinkCode,
    onSuccess: (issued) => {
      setPendingCode(issued);
      setCopiedCode(false);
    },
  });

  if (!me) return null;

  const roleLabel = me.role === "admin" ? "Admin" : me.role === "member" ? "Member" : "—";

  const handleGenerateCode = () => {
    linkCodeMutation.mutate();
  };

  const handleCopyCode = async () => {
    if (!pendingCode) return;
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(pendingCode.command);
      }
    } catch {
      // Clipboard may be unavailable in headless environments.
    }
    setCopiedCode(true);
    window.setTimeout(() => setCopiedCode(false), 2000);
  };

  return (
    <section className="settings-section" aria-labelledby="settings-account-heading">
      <div className="settings-section-head">
        <div>
          <h2 id="settings-account-heading">Account management</h2>
          <p className="settings-lead">Your signed-in profile, Slack identity link, and organization data retention.</p>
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
        <div className="settings-section-head">
          <div>
            <h3>Slack account</h3>
            <p className="settings-lead">
              Link your Slack user so @Cinipal mentions and incident approvals attribute directly to your account.
            </p>
          </div>
          {identity.data && (
            <span className={`settings-badge ${confirmed ? "settings-badge-active" : "settings-badge-revoked"}`}>
              {confirmed ? "Linked" : slackLinks.length ? "Slack confirmation required" : "Not linked"}
            </span>
          )}
        </div>

        {identity.isPending && <Loading label="Loading Slack identity" />}
        {identity.isError && <ErrorNotice error={identity.error} onRetry={() => void identity.refetch()} />}
        {slackLinks.length > 0 && (
          <>
            <dl className="settings-dl">
              {slackLinks.map((link) => (
                <div key={`${link.slack_team_id}/${link.slack_user_id}`}>
                  <dt>Slack user</dt>
                  <dd><code className="settings-code">{link.slack_user_id}</code></dd>
                  <dt>Linked at</dt>
                  <dd><time dateTime={link.linked_at}>{formatTime(link.linked_at)}</time></dd>
                </div>
              ))}
            </dl>
            <div className="settings-actions">
              <button type="button" className="button" disabled={unlink.isPending} onClick={() => unlink.mutate()}>
                Unlink Slack
              </button>
            </div>
            {unlink.isError && <ErrorNotice error={unlink.error} />}
          </>
        )}
        {identity.data && !confirmed && (
          <>
            {pendingCode ? (
              <div className="settings-secret-banner" role="region" aria-label="Slack link code">
                <p>
                  Run this command in any Slack channel or DM with Cinipal before{" "}
                  <time dateTime={pendingCode.expires_at}>{formatTime(pendingCode.expires_at)}</time>:
                </p>
                <div className="settings-secret-row">
                  <code className="settings-secret-value" data-testid="slack-link-code">
                    {pendingCode.command}
                  </code>
                  <button type="button" className="button" onClick={() => void handleCopyCode()}>
                    {copiedCode ? "Copied" : "Copy command"}
                  </button>
                </div>
                <div className="settings-actions">
                  <button type="button" className="button primary" onClick={() => void identity.refetch()}>
                    Check link status
                  </button>
                  <button
                    type="button"
                    className="button"
                    onClick={handleGenerateCode}
                    disabled={linkCodeMutation.isPending}
                  >
                    {linkCodeMutation.isPending ? "Generating…" : "Regenerate code"}
                  </button>
                </div>
              </div>
            ) : (
              <div className="settings-actions">
                <button
                  type="button"
                  className="button primary"
                  onClick={handleGenerateCode}
                  disabled={linkCodeMutation.isPending}
                >
                  {linkCodeMutation.isPending ? "Generating…" : "Generate link code"}
                </button>
              </div>
            )}
            {linkCodeMutation.isError && <ErrorNotice error={linkCodeMutation.error} />}
          </>
        )}
      </div>

      <div className="settings-card">
        <h3>Data retention</h3>
        {retention.isPending && <Loading label="Loading retention policy" />}
        {retention.isError && <ErrorNotice error={retention.error} onRetry={() => void retention.refetch()} />}
        {retention.data && (
          <>
            {retention.data.statement.split("\n\n").map((paragraph) => (
              <p key={paragraph}>{paragraph}</p>
            ))}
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
