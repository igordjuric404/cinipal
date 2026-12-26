import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { type Connection, type ConnectionHealth, listConnections, listConnectionCapabilities } from "../../api/connections";
import type { PageModule } from "../../app/pages";
import { can, useMe } from "../../auth/session";
import { PageHeader } from "../../ui/PageHeader";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import { ConnectForm } from "./ConnectForm";
import { ConnectionCard } from "./ConnectionCard";
import { IntegrationDetailDrawer } from "./IntegrationDetailDrawer";
import { OpsPanels } from "./OpsPanels";
import { getVendorAdapter, HEALTH_META, VENDOR_ADAPTERS, PRODUCTION_ADAPTERS, type VendorAdapter } from "./vendors";
import "./integrations.css";

type HealthFilter = "all" | ConnectionHealth;

const HEALTH_ORDER: readonly ConnectionHealth[] = ["healthy", "stale", "failed", "revoked"];

function IntegrationsPage() {
  const me = useMe();
  const canManage = can(me, "connections.manage");

  const [activeAdapter, setActiveAdapter] = useState<VendorAdapter | null>(null);
  const [selectedConnectionId, setSelectedConnectionId] = useState<string | null>(null);
  const [healthFilter, setHealthFilter] = useState<HealthFilter>("all");
  const [categoryFilter, setCategoryFilter] = useState<string>("All");
  const [adapterSearch, setAdapterSearch] = useState("");
  const [bannerMessage, setBannerMessage] = useState<string | null>(null);

  const capabilities = useQuery({
    queryKey: ["connection-capabilities"],
    queryFn: listConnectionCapabilities,
    enabled: canManage && !__MOCK_API__,
  });
  const adapters = __MOCK_API__ ? VENDOR_ADAPTERS : PRODUCTION_ADAPTERS.filter((adapter) =>
    capabilities.data?.items.some((capability) => capability.id === adapter.id));
  const adapterCategories = ["All", ...Array.from(new Set(adapters.map((a) => a.category)))];
  const visibleAdapters = adapters.filter((adapter) => {
    if (categoryFilter !== "All" && adapter.category !== categoryFilter) return false;
    const q = adapterSearch.trim().toLowerCase();
    if (!q) return true;
    return (
      adapter.label.toLowerCase().includes(q) ||
      adapter.category.toLowerCase().includes(q) ||
      adapter.description.toLowerCase().includes(q)
    );
  });

  const query = useQuery({
    queryKey: ["connections"],
    queryFn: listConnections,
    enabled: canManage || __MOCK_API__,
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

  const selectedConnection = selectedConnectionId
    ? connections.find((row) => row.id === selectedConnectionId) ?? null
    : null;

  const handleCreated = (created: Connection) => {
    setActiveAdapter(null);
    setHealthFilter("all");
    setBannerMessage(`Connected ${created.name} (read-only) — health check passed. Saved credentials are not shown.`);
  };

  return (
    <div className="integrations-section">
      <PageHeader
        title="Integrations"
        actions={
          canManage && !activeAdapter && __MOCK_API__ ? (
            <button
              type="button"
              className="button primary"
              onClick={() => {
                setBannerMessage(null);
                setActiveAdapter(grafanaAdapter);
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
          <p>Only organization admins can manage integrations.</p>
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

      {canManage && activeAdapter && (
        <ConnectForm
          adapter={activeAdapter}
          onSuccess={handleCreated}
          onCancel={() => setActiveAdapter(null)}
        />
      )}

      {!canManage && !__MOCK_API__ ? null : query.isPending ? (
        <Loading label="Loading integrations" />
      ) : query.isError ? (
        <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />
      ) : connections.length === 0 ? (
        <EmptyState title="No integrations connected">
          {canManage
            ? (__MOCK_API__ ? "Connect your local Grafana instance to start querying metrics and logs." : "Choose an available adapter to add a connection.")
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
                <ConnectionCard
                  key={connection.id}
                  connection={connection}
                  canManage={canManage}
                  onInspect={(conn) => setSelectedConnectionId(conn.id)}
                />
              ))}
            </section>
          )}
        </>
      )}

      {canManage && (
        <section className="integrations-catalog" aria-labelledby="adapters-heading">
          <div>
            <h2 id="adapters-heading">Available adapters ({adapters.length})</h2>
            {capabilities.isError && <ErrorNotice error={capabilities.error} />}
            {!__MOCK_API__ && capabilities.isPending && <Loading label="Loading available adapters" />}
          </div>
          <div className="integrations-catalog-controls">
            <div className="integrations-filters" role="group" aria-label="Filter adapters by category">
              {adapterCategories.map((cat) => (
                <button
                  key={cat}
                  type="button"
                  className="integrations-filter-btn"
                  aria-pressed={categoryFilter === cat}
                  onClick={() => setCategoryFilter(cat)}
                >
                  <span>{cat}</span>
                </button>
              ))}
            </div>
            <input
              type="search"
              className="integrations-catalog-search"
              aria-label="Search adapters"
              placeholder="Search adapters"
              value={adapterSearch}
              onChange={(event) => setAdapterSearch(event.target.value)}
            />
          </div>
          <div className="integrations-catalog-grid">
            {visibleAdapters.map((adapter) => (
              <div key={adapter.id} className="integrations-adapter-card">
                <div>
                  <div className="integrations-adapter-head">
                    <h3>{adapter.label}</h3>
                    <span className="integrations-adapter-cat">{adapter.category}</span>
                  </div>
                  <p className="integrations-hint">{adapter.description}</p>
                </div>
                <div>
                  <button
                    type="button"
                    className="button"
                    onClick={() => {
                      setBannerMessage(null);
                      setActiveAdapter(adapter);
                    }}
                  >
                    Configure {adapter.label}
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {canManage && <OpsPanels />}

      {selectedConnection && (
        <IntegrationDetailDrawer
          connection={selectedConnection}
          canManage={canManage}
          onClose={() => setSelectedConnectionId(null)}
        />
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
