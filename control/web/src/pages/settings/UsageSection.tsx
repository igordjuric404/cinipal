import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";
import { getMyUsage, getOrgUsage } from "../../api/settings";
import { can, useMe } from "../../auth/session";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";

type UsageScope = "org" | "mine";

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
            Mock-mode preview showing how credit burndown and category quotas will render once live metering lands.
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
                Usage metering is not enabled yet (<code>not_metered</code>). Per-user metered counts remain zero until
                live billing telemetry is connected; the burndown preview below uses mock data.
              </p>
            </div>
          )}

          <UsageBurndownPreview />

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
