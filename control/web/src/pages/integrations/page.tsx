import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { type Connection, type ConnectionHealth, listConnections } from "../../api/connections";
import type { PageModule } from "../../app/pages";
import { can, useMe } from "../../auth/session";
import { PageHeader } from "../../ui/PageHeader";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import { ConnectForm } from "./ConnectForm";
import { ConnectionCard } from "./ConnectionCard";
import { getVendorAdapter, HEALTH_META, VENDOR_ADAPTERS } from "./vendors";
import "./integrations.css";

type HealthFilter = "all" | ConnectionHealth;

const HEALTH_ORDER: readonly ConnectionHealth[] = ["healthy", "stale", "failed", "revoked"];

function IntegrationsPage() {
  const me = useMe();
  const canManage = can(me, "connections.manage");

  const [showConnectForm, setShowConnectForm] = useState(false);
  const [healthFilter, setHealthFilter] = useState<HealthFilter>("all");
  const [bannerMessage, setBannerMessage] = useState<string | null>(null);

  const query = useQuery({
    queryKey: ["connections"],
    queryFn: listConnections,
  });

  const grafanaAdapter = getVendorAdapter("grafana");
  const connections = query.data?.items ?? [];

  const counts: Record<HealthFilter, number> = {
    all: connections.length,
    healthy: 0,
    stale: 0,
    failed: 0,
    revoked: 0,
  };
  for (const row of connections) counts[row.health] += 1;

  const visibleConnections =
    healthFilter === "all" ? connections : connections.filter((row) => row.health === healthFilter);

  const handleCreated = (created: Connection) => {
    setShowConnectForm(false);
    setHealthFilter("all");
    setBannerMessage(`Connected ${created.name} (read-only) — health check passed. Saved credentials are not shown.`);
  };

  return (
    <div className="integrations-section">
      <PageHeader
        title="Integrations"
        actions={
          canManage && !showConnectForm ? (
            <button
              type="button"
              className="button primary"
              onClick={() => {
                setBannerMessage(null);
                setShowConnectForm(true);
              }}
            >
              Connect Grafana
            </button>
          ) : undefined
        }
      />

      <p className="integrations-lead">
        Connected infrastructure tools and their health. New connections are read-only by default, and saved
        credentials are write-only and never returned to the browser.
      </p>

      {!canManage && (
        <div className="integrations-banner" role="note">
          <p>Read-only view. Only organization admins can connect, test, rotate, or revoke integrations.</p>
        </div>
      )}

      {bannerMessage && (
        <div className="integrations-banner integrations-banner-success" role="status">
          <p>{bannerMessage}</p>
          <button type="button" className="button" onClick={() => setBannerMessage(null)}>
            Dismiss
          </button>
        </div>
      )}

      {canManage && showConnectForm && (
        <ConnectForm
          adapter={grafanaAdapter}
          onSuccess={handleCreated}
          onCancel={() => setShowConnectForm(false)}
        />
      )}

      {query.isPending ? (
        <Loading label="Loading integrations" />
      ) : query.isError ? (
        <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />
      ) : connections.length === 0 ? (
        <EmptyState title="No integrations connected">
          {canManage
            ? "Connect your local Grafana instance to start querying metrics and logs."
            : "No infrastructure integrations have been configured by an organization admin yet."}
        </EmptyState>
      ) : (
        <>
          <div className="integrations-filters" role="group" aria-label="Filter by health">
            <button
              type="button"
              className="integrations-filter-btn"
              aria-pressed={healthFilter === "all"}
              onClick={() => setHealthFilter("all")}
            >
              <span>All</span>
              <span className="integrations-filter-count">{counts.all}</span>
            </button>
            {HEALTH_ORDER.map((state) => (
              <button
                key={state}
                type="button"
                className="integrations-filter-btn"
                aria-pressed={healthFilter === state}
                onClick={() => setHealthFilter(state)}
              >
                <span>{HEALTH_META[state].label}</span>
                <span className="integrations-filter-count">{counts[state]}</span>
              </button>
            ))}
          </div>

          {visibleConnections.length === 0 ? (
            <EmptyState title={`No ${HEALTH_META[healthFilter as ConnectionHealth].label.toLowerCase()} integrations`}>
              Try another health filter to view your other connections.
            </EmptyState>
          ) : (
            <section className="integrations-list" aria-label="Connected integrations">
              {visibleConnections.map((connection) => (
                <ConnectionCard key={connection.id} connection={connection} canManage={canManage} />
              ))}
            </section>
          )}
        </>
      )}

      {canManage && (
        <section className="integrations-catalog" aria-labelledby="adapters-heading">
          <div>
            <h2 id="adapters-heading">Available adapters</h2>
            <p className="integrations-lead">
              Grafana is ready to connect now. Additional vendor adapters reuse this setup flow as they land.
            </p>
          </div>
          <div className="integrations-catalog-grid">
            {VENDOR_ADAPTERS.map((adapter) => (
              <div key={adapter.id} className="integrations-adapter-card">
                <div>
                  <div className="integrations-adapter-head">
                    <h3>{adapter.label}</h3>
                    <span className="integrations-adapter-cat">{adapter.category}</span>
                  </div>
                  <p className="integrations-hint">{adapter.description}</p>
                </div>
                <div>
                  {adapter.setupSupported ? (
                    <button
                      type="button"
                      className="button"
                      onClick={() => {
                        setBannerMessage(null);
                        setShowConnectForm(true);
                      }}
                    >
                      Configure {adapter.label}
                    </button>
                  ) : (
                    <span className="integrations-pill integrations-pill-soon">Coming soon</span>
                  )}
                </div>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}

export const page: PageModule = {
  title: "Integrations",
  path: "integrations",
  navOrder: 30,
  element: <IntegrationsPage />,
};
