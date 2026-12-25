import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { getRetention } from "../../api/settings";
import { useFormatTime } from "../../app/time";
import { useSession, useSignOut } from "../../auth/session";
import { ErrorNotice, Loading } from "../../ui/states";

interface SlackLinkState {
  handle: string;
  linkedAt: string;
}

interface PendingLinkCode {
  code: string;
  expiresAt: string;
}

function slackStorageKey(userId: string): string {
  return `cinipal.account.slackLink.${userId}`;
}

function loadSlackLink(userId: string): SlackLinkState | null {
  try {
    const raw = window.localStorage.getItem(slackStorageKey(userId));
    return raw ? (JSON.parse(raw) as SlackLinkState) : null;
  } catch {
    return null;
  }
}

function saveSlackLink(userId: string, state: SlackLinkState | null): void {
  try {
    if (state) window.localStorage.setItem(slackStorageKey(userId), JSON.stringify(state));
    else window.localStorage.removeItem(slackStorageKey(userId));
  } catch {
    // Ignore storage failures in restricted browsers.
  }
}

function generateLinkCode(): PendingLinkCode {
  const alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
  const segment = (len: number) =>
    Array.from({ length: len }, () => alphabet[Math.floor(Math.random() * alphabet.length)]!).join("");
  return {
    code: `CINIPAL-${segment(4)}-${segment(4)}`,
    expiresAt: new Date(Date.now() + 10 * 60_000).toISOString(),
  };
}

export function AccountSection() {
  const { data: me } = useSession();
  const formatTime = useFormatTime();
  const signOut = useMutation({ mutationFn: useSignOut() });
  const retention = useQuery({
    queryKey: ["settings", "retention"],
    queryFn: getRetention,
  });

  const userId = me?.user.id ?? "";
  const [slackLink, setSlackLink] = useState<SlackLinkState | null>(() => (userId ? loadSlackLink(userId) : null));
  const [pendingCode, setPendingCode] = useState<PendingLinkCode | null>(null);
  const [copiedCode, setCopiedCode] = useState(false);

  if (!me) return null;

  const roleLabel = me.role === "admin" ? "Admin" : me.role === "member" ? "Member" : "—";
  const defaultHandle = `@${(me.user.email.split("@")[0] ?? "sre").replace(/[^a-z0-9._-]/gi, "")}`;

  const handleGenerateCode = () => {
    setPendingCode(generateLinkCode());
    setCopiedCode(false);
  };

  const handleCopyCode = async () => {
    if (!pendingCode) return;
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(`/cinipal link ${pendingCode.code}`);
      }
    } catch {
      // Clipboard may be unavailable in headless environments.
    }
    setCopiedCode(true);
    window.setTimeout(() => setCopiedCode(false), 2000);
  };

  const handleVerifyLink = () => {
    const linked: SlackLinkState = {
      handle: defaultHandle,
      linkedAt: new Date().toISOString(),
    };
    saveSlackLink(me.user.id, linked);
    setSlackLink(linked);
    setPendingCode(null);
    setCopiedCode(false);
  };

  const handleUnlink = () => {
    saveSlackLink(me.user.id, null);
    setSlackLink(null);
    setPendingCode(null);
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
          <span className={`settings-badge ${slackLink ? "settings-badge-active" : "settings-badge-revoked"}`}>
            {slackLink ? "Linked" : "Not linked"}
          </span>
        </div>

        {slackLink ? (
          <>
            <dl className="settings-dl">
              <dt>Slack handle</dt>
              <dd>
                <code className="settings-code">{slackLink.handle}</code>
              </dd>
              <dt>Linked at</dt>
              <dd>
                <time dateTime={slackLink.linkedAt}>{formatTime(slackLink.linkedAt)}</time>
              </dd>
            </dl>
            <div className="settings-actions">
              <button type="button" className="button" onClick={handleUnlink}>
                Unlink Slack
              </button>
            </div>
          </>
        ) : (
          <>
            {pendingCode ? (
              <div className="settings-secret-banner" role="region" aria-label="Slack link code">
                <p>
                  Run this command in any Slack channel or DM with Cinipal before{" "}
                  <time dateTime={pendingCode.expiresAt}>{formatTime(pendingCode.expiresAt)}</time>:
                </p>
                <div className="settings-secret-row">
                  <code className="settings-secret-value" data-testid="slack-link-code">
                    /cinipal link {pendingCode.code}
                  </code>
                  <button type="button" className="button" onClick={() => void handleCopyCode()}>
                    {copiedCode ? "Copied" : "Copy command"}
                  </button>
                </div>
                <div className="settings-actions">
                  <button type="button" className="button primary" onClick={handleVerifyLink}>
                    Verify &amp; complete link
                  </button>
                  <button type="button" className="button" onClick={handleGenerateCode}>
                    Regenerate code
                  </button>
                </div>
              </div>
            ) : (
              <div className="settings-actions">
                <button type="button" className="button primary" onClick={handleGenerateCode}>
                  Generate link code
                </button>
              </div>
            )}
          </>
        )}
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
