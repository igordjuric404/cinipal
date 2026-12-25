import { Link } from "react-router";

export function ChannelManagementSection() {
  return (
    <section className="settings-section" aria-labelledby="settings-channels-heading">
      <div className="settings-section-head">
        <div>
          <h2 id="settings-channels-heading">Channel management</h2>
          <p className="settings-lead">
            Configure incident channel naming, auto-routing, and Slack workspace bindings.
          </p>
        </div>
      </div>
      <div className="settings-card">
        <p>
          Incident channel settings will be configured here once Slack v2 channel management is wired. Only
          organization admins can manage incident channels.
        </p>
      </div>
    </section>
  );
}

export function ActionsSettingsSection() {
  return (
    <section className="settings-section" aria-labelledby="settings-actions-heading">
      <div className="settings-section-head">
        <div>
          <h2 id="settings-actions-heading">Actions</h2>
          <p className="settings-lead">
            Manage action approval policies (always allow, needs approval, blocked) and review action activity.
          </p>
        </div>
      </div>
      <div className="settings-card">
        <p>Action policies and approval activity live on the Actions screen.</p>
        <div className="settings-actions">
          <Link to="/actions" className="button primary">
            Open Actions
          </Link>
        </div>
      </div>
    </section>
  );
}

export function ConnectorsSection() {
  return (
    <section className="settings-section" aria-labelledby="settings-connectors-heading">
      <div className="settings-section-head">
        <div>
          <h2 id="settings-connectors-heading">Infrastructure (Connectors)</h2>
          <p className="settings-lead">
            Manage connector credentials, health checks, and read/write permissions for connected infrastructure.
          </p>
        </div>
      </div>
      <div className="settings-card">
        <p>
          Connector setup and credential rotation will be available here once connector management lands. You can also
          view connected tools under Integrations.
        </p>
        <div className="settings-actions">
          <Link to="/integrations" className="button">
            Open Integrations
          </Link>
        </div>
      </div>
    </section>
  );
}
