import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { getMyUsage, getOrgUsage } from "../../api/settings";
import { can, useMe } from "../../auth/session";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";

type UsageScope = "org" | "mine";

export function UsageSection() {
  const me = useMe();
  const canReadOrg = can(me, "events.read");
  const [adminScope, setAdminScope] = useState<UsageScope>("org");
  const scope: UsageScope = canReadOrg ? adminScope : "mine";

  const query = useQuery({
    queryKey: ["usage", scope],
    queryFn: () => (scope === "org" ? getOrgUsage() : getMyUsage()),
  });

  return (
    <section className="settings-section" aria-labelledby="settings-usage-heading">
      <div className="settings-section-head">
        <div>
          <h2 id="settings-usage-heading">Usage and limits</h2>
          <p className="settings-lead">
            {scope === "org"
              ? "Organization usage across members."
              : "Your own investigation, chat, and token usage."}
          </p>
        </div>

        {canReadOrg && (
          <div className="settings-scope" role="group" aria-label="Usage scope">
            <button type="button" aria-pressed={scope === "org"} onClick={() => setAdminScope("org")}>
              Organization
            </button>
            <button type="button" aria-pressed={scope === "mine"} onClick={() => setAdminScope("mine")}>
              My usage
            </button>
          </div>
        )}
      </div>

      {query.isPending && <Loading label="Loading usage" />}
      {query.isError && <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />}

      {query.data && (
        <>
          {query.data.source === "not_metered" && (
            <div className="settings-info-banner" role="status">
              <div>
                <span className="settings-badge settings-badge-stub">Not metered</span>
              </div>
              <p className="muted">
                Usage metering is not enabled yet (<code>not_metered</code>). Counts remain zero until metering and
                limits are connected.
              </p>
            </div>
          )}

          {query.data.rows.length === 0 ? (
            <EmptyState title="No usage recorded">Usage rows will appear here once activity is recorded.</EmptyState>
          ) : (
            <div className="settings-table-wrap">
              <table className="settings-table">
                <thead>
                  <tr>
                    <th scope="col">User</th>
                    <th scope="col" className="settings-num">
                      Investigations
                    </th>
                    <th scope="col" className="settings-num">
                      Chats
                    </th>
                    <th scope="col" className="settings-num">
                      Tokens
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {query.data.rows.map((row) => (
                    <tr key={row.user.id}>
                      <td>{row.user.email}</td>
                      <td className="settings-num">{row.investigations.toLocaleString("en-US")}</td>
                      <td className="settings-num">{row.chats.toLocaleString("en-US")}</td>
                      <td className="settings-num">{row.tokens.toLocaleString("en-US")}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </section>
  );
}
