import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";
import { type BillableAction, getMyUsage, getOrgUsage, type LimitStateItem } from "../../api/settings";
import { can, useMe } from "../../auth/session";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";

type UsageScope = "org" | "mine";

const ACTION_LABELS: Record<BillableAction, string> = {
  chat: "Chat",
  task: "Task",
  investigation: "Investigation",
  incident: "Incident",
  triage: "Triage",
};

const MOCK_USAGE_BREAKDOWN = [
  { label: "Automated alert investigations", credits: 7840, share: 48, tokens: "4.92M tokens" },
  { label: "Interactive chat & triage", credits: 4620, share: 28, tokens: "2.89M tokens" },
  { label: "Scheduled workers", credits: 2610, share: 16, tokens: "1.64M tokens" },
  { label: "Action execution & verification", credits: 1350, share: 8, tokens: "0.82M tokens" },
];

const MOCK_BURNDOWN_POINTS = [
  { day: "Day 1", remaining: 24400, ideal: 24167 },
  { day: "Day 6", remaining: 20900, ideal: 20000 },
  { day: "Day 11", remaining: 16800, ideal: 15833 },
  { day: "Day 16", remaining: 12450, ideal: 11667 },
  { day: "Day 21", remaining: 8580, ideal: 7500 },
  { day: "Day 30", remaining: 1550, ideal: 0 },
];

function formatTokens(count: number): string {
  if (count >= 1_000_000) return `${(count / 1_000_000).toFixed(2)}M`;
  if (count >= 1_000) return `${(count / 1_000).toFixed(1)}k`;
  return count.toLocaleString("en-US");
}

function limitBadgeClass(state: LimitStateItem["state"]): string {
  switch (state) {
    case "exhausted":
    case "blocked_zero":
    case "blocked_until_raised_or_reset":
    case "at_limit":
      return "settings-badge settings-badge-danger";
    case "warning":
      return "settings-badge settings-badge-warn";
    case "unlimited":
      return "settings-badge settings-badge-stub";
    default:
      return "settings-badge settings-badge-active";
  }
}

function limitStateLabel(state: LimitStateItem["state"]): string {
  switch (state) {
    case "exhausted":
    case "at_limit":
      return "Exhausted";
    case "blocked_zero":
      return "Blocked (0)";
    case "blocked_until_raised_or_reset":
      return "Blocked until reset";
    case "warning":
      return "Warning";
    case "unlimited":
      return "Unlimited";
    default:
      return "OK";
  }
}

function UsageBurndownPreview() {
  const allowance = 25000;
  const used = 16420;
  const width = 440;
  const height = 140;
  const padL = 42;
  const padR = 24;
  const padT = 14;
  const padB = 24;
  const innerW = width - padL - padR;
  const innerH = height - padT - padB;

  const xOf = (idx: number) => padL + (idx / (MOCK_BURNDOWN_POINTS.length - 1)) * innerW;
  const yOf = (val: number) => padT + innerH - (val / allowance) * innerH;

  const actualPath = MOCK_BURNDOWN_POINTS.slice(0, 5)
    .map((p, i) => `${i === 0 ? "M" : "L"} ${xOf(i).toFixed(1)} ${yOf(p.remaining).toFixed(1)}`)
    .join(" ");
  const projectedPath = `M ${xOf(4).toFixed(1)} ${yOf(MOCK_BURNDOWN_POINTS[4]!.remaining).toFixed(1)} L ${xOf(5).toFixed(1)} ${yOf(MOCK_BURNDOWN_POINTS[5]!.remaining).toFixed(1)}`;
  const idealPath = MOCK_BURNDOWN_POINTS.map(
    (p, i) => `${i === 0 ? "M" : "L"} ${xOf(i).toFixed(1)} ${yOf(p.ideal).toFixed(1)}`,
  ).join(" ");

  return (
    <div className="settings-usage-preview" role="region" aria-label="Mock usage breakdown and monthly burndown preview">
      <div className="settings-usage-preview-head">
        <div>
          <h3>Monthly allowance &amp; burndown preview</h3>
          <p className="muted">
            Credit burndown and workload projection paired with live M12 ledger metering and limit states.
          </p>
        </div>
        <Link to="/analytics" className="button">
          Open Analytics
        </Link>
      </div>

      <div className="settings-usage-kpis">
        <div className="settings-usage-kpi">
          <span className="muted">Monthly allowance</span>
          <strong>{allowance.toLocaleString("en-US")} cr</strong>
        </div>
        <div className="settings-usage-kpi">
          <span className="muted">Used (mock preview)</span>
          <strong>{used.toLocaleString("en-US")} cr (65.7%)</strong>
        </div>
        <div className="settings-usage-kpi">
          <span className="muted">Projected EOM remaining</span>
          <strong>1,550 cr · 9 days left</strong>
        </div>
      </div>

      <div className="settings-usage-grid">
        <div className="settings-usage-block">
          <h4>Monthly burndown</h4>
          <svg
            className="settings-burndown-svg"
            viewBox={`0 0 ${width} ${height}`}
            role="img"
            aria-label="Settings monthly credit burndown preview chart"
          >
            {[0, 0.5, 1].map((r) => {
              const y = padT + innerH * (1 - r);
              return (
                <g key={r}>
                  <line x1={padL} y1={y} x2={width - padR} y2={y} className="settings-chart-grid" />
                  <text x={padL - 6} y={y + 4} textAnchor="end" className="settings-chart-axis">
                    {`${Math.round((allowance * r) / 1000)}k`}
                  </text>
                </g>
              );
            })}
            <path d={idealPath} className="settings-chart-ideal" />
            <path d={actualPath} className="settings-chart-actual" />
            <path d={projectedPath} className="settings-chart-projected" />
            {MOCK_BURNDOWN_POINTS.map((p, i) => (
              <text key={p.day} x={xOf(i)} y={height - 6} textAnchor="middle" className="settings-chart-axis">
                {p.day}
              </text>
            ))}
          </svg>
        </div>

        <div className="settings-usage-block">
          <h4>Breakdown by workload</h4>
          <ul className="settings-usage-bars">
            {MOCK_USAGE_BREAKDOWN.map((item) => (
              <li key={item.label} className="settings-usage-bar-item">
                <div className="settings-usage-bar-head">
                  <span>{item.label}</span>
                  <span className="muted">
                    {item.credits.toLocaleString("en-US")} cr · {item.tokens}
                  </span>
                </div>
                <div className="settings-usage-track">
                  <div className="settings-usage-fill" style={{ width: `${item.share}%` }} />
                </div>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}

export function UsageSection({ standalone = false }: { standalone?: boolean }) {
  const me = useMe();
  const canReadOrg = can(me, "analytics.read") || can(me, "events.read");
  const [adminScope, setAdminScope] = useState<UsageScope>("org");
  const scope: UsageScope = canReadOrg ? adminScope : "mine";

  const query = useQuery({
    queryKey: ["usage", scope],
    queryFn: () => (scope === "org" ? getOrgUsage() : getMyUsage()),
  });

  const data = query.data;
  const totals = data?.totals;
  const allowance = data?.allowance;
  const byAction = data?.by_action ?? [];
  const limits = data?.limits ?? [];
  const warnings = data?.warnings ?? [];

  return (
    <section className="settings-section" aria-labelledby="settings-usage-heading">
      <div className="settings-section-head">
        <div>
          <h2 id="settings-usage-heading">{standalone ? "Billed usage and limits" : "Usage and limits"}</h2>
          <p className="settings-lead">
            {scope === "org"
              ? "Organization billed units, ledger tokens/cost, allowance, and active limit states."
              : "Your own billed units, tokens, cost, and personal limit states."}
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

      {data && (
        <>
          {data.source === "not_metered" && (
            <div className="settings-info-banner" role="status">
              <div>
                <span className="settings-badge settings-badge-stub">Not metered</span>
              </div>
              <p className="muted">
                Usage metering is not enabled yet (<code>not_metered</code>). Per-user metered counts remain zero until
                live billing telemetry is connected; the burndown preview below uses mock data.
              </p>
            </div>
          )}

          {warnings.length > 0 && (
            <div className="settings-info-banner" role="status" aria-label="Limit warnings">
              <div>
                <span className="settings-badge settings-badge-warn">Limit warning</span>
              </div>
              <p>{warnings.join(" ")}</p>
            </div>
          )}

          {(totals || allowance) && (
            <div className="settings-usage-kpis" role="region" aria-label="Allowance and ledger summary">
              {allowance && (
                <div className="settings-usage-kpi">
                  <span className="muted">Org usage limit (month)</span>
                  <strong>
                    {allowance.used.toLocaleString("en-US")} / {allowance.label}
                    {allowance.used_pct !== null ? ` (${allowance.used_pct}%)` : ""}
                  </strong>
                  {allowance.used_pct !== null && (
                    <div className="settings-usage-track">
                      <div
                        className="settings-usage-fill"
                        style={{ width: `${Math.min(100, allowance.used_pct)}%` }}
                      />
                    </div>
                  )}
                </div>
              )}
              {totals && (
                <>
                  <div className="settings-usage-kpi">
                    <span className="muted">Billed units</span>
                    <strong>{totals.units.toLocaleString("en-US")}</strong>
                  </div>
                  <div className="settings-usage-kpi">
                    <span className="muted">
                      {totals.cost_available ? "Ledger cost (USD)" : "Ledger tokens (subscription)"}
                    </span>
                    <strong>
                      {totals.cost_available
                        ? totals.cost_display
                        : `${formatTokens(totals.total_tokens)} tokens · ${totals.num_turns.toLocaleString("en-US")} turns`}
                    </strong>
                  </div>
                </>
              )}
            </div>
          )}

          {byAction.length > 0 && (
            <div className="settings-usage-block" role="region" aria-label="Usage by billable action">
              <h3>Units &amp; cost by billable action</h3>
              <div className="settings-table-wrap">
                <table className="settings-table" aria-label="Usage by billable action">
                  <thead>
                    <tr>
                      <th scope="col">Billable action</th>
                      <th scope="col" className="settings-num">
                        Units
                      </th>
                      <th scope="col" className="settings-num">
                        Tokens
                      </th>
                      <th scope="col" className="settings-num">
                        Turns
                      </th>
                      <th scope="col" className="settings-num">
                        Cost
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {byAction.map((row) => (
                      <tr key={row.billable_action}>
                        <td>{ACTION_LABELS[row.billable_action] ?? row.billable_action}</td>
                        <td className="settings-num">{row.units.toLocaleString("en-US")}</td>
                        <td className="settings-num">{row.total_tokens.toLocaleString("en-US")}</td>
                        <td className="settings-num">{row.num_turns.toLocaleString("en-US")}</td>
                        <td className="settings-num">
                          {row.cost_available ? row.cost_display : <span className="muted">Subscription</span>}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                  {totals && (
                    <tfoot>
                      <tr>
                        <th scope="row">Total</th>
                        <td className="settings-num">
                          <strong>{totals.units.toLocaleString("en-US")}</strong>
                        </td>
                        <td className="settings-num">
                          <strong>{totals.total_tokens.toLocaleString("en-US")}</strong>
                        </td>
                        <td className="settings-num">
                          <strong>{totals.num_turns.toLocaleString("en-US")}</strong>
                        </td>
                        <td className="settings-num">
                          <strong>
                            {totals.cost_available ? totals.cost_display : "Subscription"}
                          </strong>
                        </td>
                      </tr>
                    </tfoot>
                  )}
                </table>
              </div>
            </div>
          )}

          {limits.length > 0 && (
            <div className="settings-usage-block" role="region" aria-label="Current limit states">
              <h3>Current limit states</h3>
              <div className="settings-table-wrap">
                <table className="settings-table" aria-label="Current limit states">
                  <thead>
                    <tr>
                      <th scope="col">Scope</th>
                      <th scope="col">Trigger</th>
                      <th scope="col">Window</th>
                      <th scope="col" className="settings-num">
                        Used / Limit
                      </th>
                      <th scope="col">State</th>
                      <th scope="col">Resets (UTC)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {limits.map((lim) => (
                      <tr key={`${lim.scope_type}:${lim.scope_id}:${lim.trigger_class}:${lim.window}`}>
                        <td>
                          <code>{lim.scope_type}</code>
                          {lim.scope_type !== "org" ? ` · ${lim.scope_id}` : ""}
                        </td>
                        <td>{lim.trigger_class}</td>
                        <td>{lim.window}</td>
                        <td className="settings-num">
                          {lim.used.toLocaleString("en-US")} / {lim.label}
                        </td>
                        <td>
                          <span className={limitBadgeClass(lim.state)}>{limitStateLabel(lim.state)}</span>
                        </td>
                        <td className="muted">{lim.resets_at.slice(0, 10)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          <UsageBurndownPreview />

          {data.rows.length === 0 ? (
            <EmptyState title="No usage recorded">Usage rows will appear here once activity is recorded.</EmptyState>
          ) : (
            <div className="settings-table-wrap">
              <table className="settings-table" aria-label="Usage by user">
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
                  {data.rows.map((row) => (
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
