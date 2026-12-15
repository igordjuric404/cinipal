# Traversal: integrations (research group T4)

Source folder: `/tmp/cinipal-research/groups/T4`. 37 files, one per integration (`integrations__<slug>.md`). Every file was read in full. Each file starts with the same Mintlify search-API boilerplate and documentation-index header, which carries no product facts and is not cited.

Citation form: every fact ends with the source file name in brackets. A fact stated by two pages cites both. "Not documented" means the T4 page for that integration says nothing on the point. It does not mean the capability is absent.

## 0. Conventions and cross-cutting facts

### 0.1 Uniform block used below

Each integration uses the same bullets: Purpose, Data read, Write actions and default action policy, Auth and scopes or roles, Setup, Config fields, Connector requirement, Limits and caveats.

### 0.2 Read-only default and the Actions page

- Traversal is read-only by default. Write happens only when the user gives the connection write access (an "Access level" set to "Read and write", or a token with write scope). The exceptions are Slack and Microsoft Teams, where Traversal posts its findings. [integrations__github.md]
- Read-only by default is also stated for MCP servers, with a pointer to the architecture intro. [integrations__mcp-servers.md]
- For every write-capable integration, the page says that whether each action runs, waits for approval, or is blocked is set on the Actions page (`https://docs.traversal.com/using-traversal/actions.md`). That page is not in this folder. Its default policy values are therefore unknown from T4. Pages that say this: [integrations__github.md], [integrations__grafana.md], [integrations__linear.md], [integrations__pagerduty.md], [integrations__servicenow.md].
- The default action policy per write action is therefore NOT stated in T4 for any integration. Only the "Access level" default (Read only) is stated, for ServiceNow and PagerDuty. [integrations__servicenow.md] [integrations__pagerduty.md]

### 0.3 Private network access (Connector)

- Where a service endpoint is not reachable from the internet, the integration is connected through a Traversal Connector deployed in a network that can reach it. In the form the user selects the connector under **Network Access Needed** (wording on most pages) or **Network Access** (MCP servers). The service does not need public exposure. [integrations__alertmanager.md] [integrations__azure-resource-manager.md] [integrations__loki.md] [integrations__mcp-servers.md]
- The Connector changes the network the calls come from, not how Traversal authenticates. [integrations__azure-resource-manager.md]
- Connector deployment and network requirements: `https://docs.traversal.com/setup/connector.md` (not in T4). [integrations__alertmanager.md]
- Connector is required, not optional, for Kubernetes: the integration must be associated with a Connector that can reach the API endpoint. [integrations__kubernetes.md]
- Pages with no Connector or private-network section: AWS Account, CloudWatch, Coralogix, Datadog, FireHydrant, incident.io, Linear, Microsoft Teams, MotherDuck, Notion, PagerDuty, Slack, ThousandEyes. These pages say nothing about a Connector, so the Connector requirement for them is unknown from T4. [integrations__aws-cli.md] [integrations__cloudwatch.md] [integrations__coralogix.md] [integrations__datadog.md] [integrations__firehydrant.md] [integrations__incident-io.md] [integrations__linear.md] [integrations__microsoft-teams.md] [integrations__motherduck.md] [integrations__notion.md] [integrations__pagerduty.md] [integrations__slack.md] [integrations__thousandeyes.md]
- ClickHouse: "If your ClickHouse server isn't reachable from the internet, connect it through the Traversal Connector." [integrations__clickhouse.md]
- VictoriaMetrics: if not reachable from the internet, tell the Traversal representative; Traversal reaches it through a Connector. [integrations__victoria-metrics.md]
- The Connector validates the API server's TLS certificate using its upstream trust configuration. A private CA is added there. [integrations__kubernetes.md]

### 0.4 Connection-check behaviour

- Connection checks are described for: ClickHouse (runs `SELECT 1` as the configured user on save) [integrations__clickhouse.md]; Dynatrace (tests every credential provided and reports pass or fail per surface) [integrations__dynatrace.md]; ServiceNow (connection test reads the `incident` table) [integrations__servicenow.md]; Confluence (Cloud health check needs only `search:confluence`) [integrations__confluence.md]; Azure DevOps (a failed check is diagnosed by token expiry, scope, and URL form) [integrations__azure-devops.md]. Microsoft Teams and Slack: no connection check is described beyond the Slack health check in 8.1.
- Slack: the Slack tile on the Integrations page must pass its health check after install. [integrations__slack.md]

### 0.5 Names and navigation

- The Integrations page is reached as **Integrations** on most pages. ClickHouse uses **Company Knowledge > Integrations**. [integrations__clickhouse.md]
- The Azure integration tile is named **Azure CLI + Monitor**. [integrations__azure-resource-manager.md]
- The AWS Account integration uses the slug `aws-cli` but the page title is "AWS Account". [integrations__aws-cli.md]
- The Kubernetes page is titled "Kubernetes" and the Microsoft Teams page "Set up Microsoft Teams". [integrations__kubernetes.md] [integrations__microsoft-teams.md]

## 1. Integration index

Columns: integration, what it reads, whether T4 documents any write, Connector, auth. "Not documented" means no write capability is described in T4.

| Integration | Reads | Write (per T4) | Connector | Auth |
|---|---|---|---|---|
| Alertmanager | alerts, alert groups | not documented | Yes | optional bearer token, optional `X-Scope-OrgID` [integrations__alertmanager.md] |
| AppDynamics | metrics, request snapshots | not documented | Yes | OAuth client (Client ID and secret) [integrations__appdynamics.md] |
| AWS Account (`aws-cli`) | AWS resource inventory and config, Cost Explorer | not documented; policy "not exclusively read-only" | not mentioned (STS) | cross-account IAM role, ExternalId [integrations__aws-cli.md] |
| Azure CLI + Monitor (ARM and Azure Monitor pages) | resource config, Activity Log, Service Health, role metadata, Log Analytics, metrics | none; read-only roles | Yes | workload identity federation, Reader and Log Analytics Reader [integrations__azure-resource-manager.md] |
| Azure DevOps | projects, repos, PRs, code | not documented | Yes | PAT, read scopes [integrations__azure-devops.md] |
| ClickHouse | logs, traces, metrics, events (SQL) | none; SELECT-only | Yes (tip) | username and password, or mTLS proxy cert [integrations__clickhouse.md] |
| CloudWatch | metrics, log groups, Logs Insights | none; read-only role | not mentioned | cross-account IAM role, ExternalId [integrations__cloudwatch.md] |
| Confluence | pages (CQL search) | not documented | Yes | Atlassian API token (Cloud); username and password or PAT / bearer (Data Center) [integrations__confluence.md] |
| Coralogix | logs, metrics | not documented | not mentioned | API key, `DataQuerying` preset [integrations__coralogix.md] |
| Datadog | logs, metrics, spans, RUM, incidents, events, monitors, dashboards | not documented | not mentioned | API key + Application key [integrations__datadog.md] |
| Dynatrace | entities, problems, metrics, events, logs, spans, settings | not documented | Yes | Classic API token and/or Platform OAuth client [integrations__dynatrace.md] |
| Elasticsearch | log documents | not documented | Yes | API key or username and password [integrations__elasticsearch.md] |
| FireHydrant | incidents, postmortems | not documented | not mentioned | API key [integrations__firehydrant.md] |
| GitHub | PRs, commits, code, Actions, checks, deployments, issues | optional: comment, request changes, merge PRs (App, Read and write); opening PRs off by default | Yes (GHE) | GitHub App (recommended or read-only), PAT, GHE PAT [integrations__github.md] |
| GitLab | MRs, commits, code, discussions | optional draft MRs (off by default) | Yes (self-hosted) | project, group or personal access token [integrations__gitlab.md] |
| Grafana | dashboards, alert rules, datasource proxy | optional: silences; create and update dashboards (Editor role, Read and write) | Yes | service account token (Viewer) or username and password [integrations__grafana.md] |
| incident.io | incidents, linked alerts | not documented | not mentioned | API key (`inc_`) [integrations__incident-io.md] |
| Jira | issues, comments, attachments (JQL) | not documented | Yes | Atlassian API token (Cloud); username and password (Data Center) [integrations__jira.md] |
| Kubernetes | events, logs, resource usage, workload topology (read-only kubectl) | none; read-only by design | Required | ServiceAccount TokenRequest, static bearer token, or AWS EKS derived [integrations__kubernetes.md] |
| Linear | issues, comments, attachments | optional: create and update issues (Write key, Read and write) | not mentioned | personal API key [integrations__linear.md] |
| Loki | logs (LogQL), labels | not documented | Yes | optional API token and `X-Scope-OrgID`; or via Grafana [integrations__loki.md] |
| MCP Server | tools of any MCP server | depends on the server; "blocked tools" list | Yes (Network Access) | bearer token, client credentials, or OAuth 2.0 [integrations__mcp-servers.md] |
| Microsoft Teams | messages that mention or are delivered to the app, team and chat names, members | posts reports | not mentioned | Teams app package, RSC, optional tenant app permissions [integrations__microsoft-teams.md] |
| Mimir | PromQL metrics, labels | not documented | Yes | optional bearer or basic auth, optional `X-Scope-OrgID`; or via Grafana [integrations__mimir.md] |
| MotherDuck | analytical SQL reads | none; read-only token | not mentioned | Read Scaling access token [integrations__motherduck.md] |
| Notion | pages and database entries shared with the integration | not documented | not mentioned | internal integration token [integrations__notion.md] |
| OpenSearch | log and event documents | not documented | Yes | username and password, API key, API key with ID, or bearer (JWT) [integrations__opensearch.md] |
| PagerDuty | incidents, alerts, log entries, on-calls, schedules, escalation policies, services | optional: declare, snooze, resolve (Full access key, Read and write) | not mentioned | API key (Read-only default) [integrations__pagerduty.md] |
| Prometheus | PromQL metrics, labels | not documented | Yes | Grafana Cloud: basic auth; self-hosted: optional basic; other cloud: bearer [integrations__prometheus.md] |
| Sentry | events, issues, releases, alerts, members, teams | none; all scopes read-only | Yes | internal integration token (recommended) or personal auth token [integrations__sentry.md] |
| ServiceNow | any readable table; incidents, changes, CIs, services, attachments; ACC metrics via batch POST | optional: create and update incidents (Read and write) | Yes | OAuth client credentials, OAuth password grant, basic auth, API key [integrations__servicenow.md] |
| Slack | nothing documented as read | posts findings | not mentioned | Slack app install (SaaS or dedicated) [integrations__slack.md] |
| Splunk | SPL search results from indexes | none; read-only | Yes | bearer token, or username and password [integrations__splunk.md] |
| Tempo | traces by tag and trace ID | not documented | Yes | optional bearer token and `X-Scope-OrgID`; direct or via Grafana [integrations__tempo.md] |
| ThousandEyes | network, HTTP and DNS test results; alerts | not documented | not mentioned | OAuth Bearer API token [integrations__thousandeyes.md] |
| VictoriaMetrics | PromQL metrics, labels | not documented | Yes (via representative) | basic, bearer, or none; set up by Traversal [integrations__victoria-metrics.md] |

## 2. Observability and telemetry

### 2.1 Full-stack and multi-signal platforms

#### 2.1.1 Datadog

- **Purpose**: pull metrics, logs, traces, RUM, alerts and events during investigations. [integrations__datadog.md]
- **Data read**: logs (log indexes and Flex Logs storage if used); metrics (time series and tag metadata); spans and traces (APM); RUM (sessions, views, actions, errors, resources, long tasks); incidents (active and historical); events; monitors (state and alert history); dashboards (panel definitions). [integrations__datadog.md]
- **Write actions and default policy**: none documented. The page describes read-only access throughout. [integrations__datadog.md]
- **Auth**: API key (identifies the org) plus Application key (authorizes queries as a user). [integrations__datadog.md]
- **Scopes**:
  - Unscoped key (recommended): create the Application key under a dedicated service user with the **Datadog Read Only Role**. The key inherits that user's permissions. [integrations__datadog.md]
  - Scoped key: `logs_read_data`, `metrics_read`, `timeseries_query`, `apm_read`, `rum_apps_read`, `incident_read`, `events_read`, `monitors_read`, `dashboards_read`. [integrations__datadog.md]
  - `metrics_read` alone is not enough for metric values. `timeseries_query` must also be granted. [integrations__datadog.md]
- **Setup**:
  1. Organization Settings > API Keys > New Key. Name it (example `traversal`) and copy it. [integrations__datadog.md]
  2. Organization Settings > Application Keys > New Key, under the read-only user (unscoped) or with explicit scopes. [integrations__datadog.md]
  3. Find the API URL from the browser URL (table below). [integrations__datadog.md]
  4. Integrations > Datadog: enter API URL, API key, Application key. [integrations__datadog.md]
- **API URL table** (browser URL to API URL): `app.datadoghq.com` to `https://api.datadoghq.com`; `us3.datadoghq.com` to `https://api.us3.datadoghq.com`; `us5.datadoghq.com` to `https://api.us5.datadoghq.com`; `app.datadoghq.eu` to `https://api.datadoghq.eu`; `ap1.datadoghq.com` to `https://api.ap1.datadoghq.com`; `ap2.datadoghq.com` to `https://api.ap2.datadoghq.com`; `app.ddog-gov.com` to `https://api.ddog-gov.com`. [integrations__datadog.md]
- **Config fields**: Datadog API URL; API key; Application key. [integrations__datadog.md]
- **Connector**: not mentioned. [integrations__datadog.md]
- **RUM**: available only to organizations with RUM access enabled in Traversal; contact the Traversal representative. [integrations__datadog.md]
- **RUM data limits**: Traversal sends only investigation-relevant RUM fields and does not retrieve Session Replay recordings. Coverage depends on where the Browser SDK is installed, and on sampling, retention filters and the RUM retention window. Event types can have different sampling rates. A zero-result query does not prove no customers were affected. Frontend-to-backend correlation needs Datadog RUM/APM correlation fields. [integrations__datadog.md]
- **Example prompts by area**: logs, metrics, spans and traces, RUM, incidents, events, monitors, dashboards. [integrations__datadog.md]
- **Limits and caveats**: no numeric quotas on the page. [integrations__datadog.md]

#### 2.1.2 Dynatrace

- **Purpose**: pull entities, Davis-detected problems, metrics, logs, traces and Grail data. [integrations__dynatrace.md]
- **Data read**: entities and topology (host, service, process, application, dependencies); problems; metrics; events; logs (classic and Grail DQL); spans and traces; settings (read-only, e.g. anomaly-detection rules). [integrations__dynatrace.md]
- **Write actions and default policy**: none documented. Settings are read-only. [integrations__dynatrace.md]
- **Two API surfaces** (connect either or both):
  - Classic Environment API, host `*.live.dynatrace.com`, auth API token (`dt0c01...`). Covers entities, problems, events, classic metrics, classic logs, SLOs. [integrations__dynatrace.md]
  - Platform / Grail, host `*.apps.dynatrace.com`, auth OAuth 2.0 client credentials. Covers DQL against logs, events, spans, metrics, bizevents. [integrations__dynatrace.md]
- **Deployment fit**: Managed or self-hosted: Classic only (Grail is SaaS-only). SaaS Grail-only: OAuth client only. SaaS mid-migration: provide both. [integrations__dynatrace.md]
- **Classic token scopes**:
  - Minimum: `metrics.read` (required to connect; powers `/api/v2/metrics/query`). [integrations__dynatrace.md]
  - Recommended: `entities.read` (`/api/v2/entities`); `problems.read` (`/api/v2/problems`); `events.read` (`/api/v2/events`); `releases.read` (`/api/v2/releases`, only where Releases is enabled; falls back to events if absent); `settings.read` (`/api/v2/settings/objects`); `logs.read` (classic logs); `slo.read`; `traces.lookup`. [integrations__dynatrace.md]
  - Traversal reads only metrics until the other scopes are granted. [integrations__dynatrace.md]
- **Platform OAuth client scopes**:
  - Minimum to connect: `document:documents:read` (also reads Grail dashboards). No `storage:*` is needed to connect. [integrations__dynatrace.md]
  - Data scopes: `storage:buckets:read` (required alongside any `storage:<table>:read`); `storage:metrics:read`; `storage:logs:read`; `storage:events:read`; `storage:spans:read`; `storage:bizevents:read`; `storage:system:read` (system tables, schema discovery). [integrations__dynatrace.md]
  - Without `storage:buckets:read`, DQL queries succeed but return zero records with the notice `No bucket permissions for table <name>`. The only table that does not need it is `dt.entity.*`. [integrations__dynatrace.md]
  - Traversal reads no Grail data until a `storage:*:read` scope is granted. [integrations__dynatrace.md]
- **Setup**:
  1. Classic: Settings > Integration > Dynatrace API > Generate token; choose scopes; copy (shown once). Note the Classic Environment URL `https://<env-id>.live.dynatrace.com`. Managed URL form: `https://<your-domain>/e/<env-id>`. [integrations__dynatrace.md]
  2. Platform: Account Management > Identity & access management > OAuth clients > Create client; choose storage scopes; copy Client ID, Client secret, Account URN (secret shown once). Platform URL `https://<env-id>.apps.dynatrace.com`. [integrations__dynatrace.md]
  3. Integrations > Dynatrace: fill the Classic and/or Platform section; Save. The check reports pass or fail per surface. [integrations__dynatrace.md]
- **Config fields**: Classic Environment URL; API Token; Platform URL; OAuth Client ID (starts `dt0s02.`); OAuth Client Secret; Account URN (`urn:dtaccount:<uuid>`, from Account Management > Overview). [integrations__dynatrace.md]
- **Connector**: Yes (Private network access section). [integrations__dynatrace.md]
- **Troubleshooting**: classic permission error means regenerate the token with `metrics.read`; a "no data" or permission error on one query means the scope is missing on the token or OAuth client; mixing Classic and Platform hosts is rejected; Grail SSO error means check Client ID, Secret and Account URN (URN, not environment ID). [integrations__dynatrace.md]

#### 2.1.3 AppDynamics

- **Purpose**: pull application metrics and request snapshots. [integrations__appdynamics.md]
- **Data read**: metrics across tiers, nodes and backends; "logs" are request snapshots (transaction snapshots for slow or erroring requests). [integrations__appdynamics.md]
- **Write actions and default policy**: none documented. [integrations__appdynamics.md]
- **Auth**: OAuth. Traversal requests and refreshes access tokens itself from the API client's Client ID and Client Secret. Do not generate a temporary access token in the UI. [integrations__appdynamics.md]
- **Roles on the API client**: `Applications & Dashboards Viewer (Default)` and `Dashboards Viewer (Default)`. [integrations__appdynamics.md]
- **Setup**:
  1. Sign in to the Controller UI as an Account Owner or a user who can manage API clients (Launch Controller from Account Overview if needed). [integrations__appdynamics.md]
  2. User name > Administration > API Clients > + Create. [integrations__appdynamics.md]
  3. Enter a Client Name and description. Click Generate Secret and copy it immediately (shown once). [integrations__appdynamics.md]
  4. Under Roles, Add the two viewer roles. Save. [integrations__appdynamics.md]
  5. Find the Controller URL and Controller Account under Administration > Account Overview (or "My Splunk AppDynamics Account" from the user name). [integrations__appdynamics.md]
  6. Integrations > AppDynamics: enter Client ID, Client Secret, Base URL; Save. [integrations__appdynamics.md]
- **Config fields**: Client ID (format `<apiClientName>@<accountName>`, e.g. `traversal@mycompany`); Client Secret; Base URL (controller URL, e.g. `https://example.saas.appdynamics.com`; do not enter the full token URL). [integrations__appdynamics.md]
- **Connector**: Yes. [integrations__appdynamics.md]
- **Caveats**: empty or unauthorized responses mean check the roles and the `<apiClientName>@<accountName>` format. [integrations__appdynamics.md]

#### 2.1.4 Grafana

- **Purpose**: query dashboards, metrics, logs, traces and alerts through Grafana. [integrations__grafana.md]
- **Data read**: dashboard panel definitions and queries; Grafana-managed alert rules and their states; metrics, logs and traces via the data source proxy. [integrations__grafana.md]
- **Write actions and default policy**: optional. With the Editor role and Access level Read and write, Traversal can create silences and create and update dashboards. Each action's run, approval or block setting is on the Actions page (not in T4). [integrations__grafana.md]
- **Auth**:
  - Bearer token (recommended): service account in Grafana, role **Viewer** (Editor for writes), then "Add service account token". Token shown once. [integrations__grafana.md]
  - Username and password: a user with read access. Does not work when Grafana uses SSO (Okta, Azure AD, Google). [integrations__grafana.md]
- **Setup**:
  1. Copy the base Grafana URL (for example `https://your-instance.grafana.net`). Do not use a dashboard link (`.../d/<uid>/...`): it "doesn't work and doesn't produce an obvious error". [integrations__grafana.md]
  2. Administration > Service Accounts > create with Viewer role > Add service account token. [integrations__grafana.md]
  3. Integrations > Grafana: enter URL and credentials. [integrations__grafana.md]
- **Config fields**: URL; credentials (bearer token, or username and password); Access level (Read only or Read and write). [integrations__grafana.md]
- **Connector**: Yes. [integrations__grafana.md]
- **Dependency**: Loki, Mimir and Tempo can reach data "Via Grafana" with the same service account token (see those sections). [integrations__loki.md] [integrations__mimir.md] [integrations__tempo.md]

#### 2.1.5 Coralogix

- **Purpose**: query logs and metrics during investigations. [integrations__coralogix.md]
- **Data read**: logs; metrics. The page gives no detail on query language or fields. [integrations__coralogix.md]
- **Write actions and default policy**: none documented. [integrations__coralogix.md]
- **Auth**: personal API key from Settings > API Keys > Personal Keys > + New Key, role preset **DataQuerying**. Shown once. [integrations__coralogix.md]
- **API endpoints by region**:
  - EU1: `https://api.coralogix.com`
  - EU2: `https://api.eu2.coralogix.com`
  - US1: `https://api.coralogix.us`
  - US2: `https://api.cx498.coralogix.com`
  - AP1 (India): `https://api.app.coralogix.in`
  - AP2 (Singapore): `https://api.coralogixsg.com`
  - Region can be read from the account URL (`your-team.cx498.coralogix.com` is US2). [integrations__coralogix.md]
- **Config fields**: API endpoint; API key. [integrations__coralogix.md]
- **Connector**: not mentioned. [integrations__coralogix.md]
- **Limits and caveats**: none stated. The page is short. [integrations__coralogix.md]

### 2.2 Metrics

#### 2.2.1 Prometheus

- **Purpose**: query time-series metrics. [integrations__prometheus.md]
- **Data read**: PromQL instant and range queries; label names and values. [integrations__prometheus.md]
- **Write actions and default policy**: none documented. [integrations__prometheus.md]
- **Auth by deployment type**:
  - Grafana Cloud: Basic Authentication. Username is the numeric instance ID; password is a `glc_...` access policy token with scope `metrics:read` for the stack. Bearer does not work. [integrations__prometheus.md]
  - Self-hosted: optional basic auth. [integrations__prometheus.md]
  - Other cloud (e.g. Amazon Managed Prometheus, Coralogix): Bearer Token. [integrations__prometheus.md]
- **Setup (Grafana Cloud)**:
  1. Log in at grafana.com/auth/sign-in; Launch the stack (`https://<stack>.grafana.net`). [integrations__prometheus.md]
  2. Connections > Data sources > `grafanacloud-<stack>-prom`. Copy Prometheus server URL (e.g. `https://prometheus-prod-XX-prod-us-west-0.grafana.net/api/prom`) and the instance ID from the Authentication User field. [integrations__prometheus.md]
  3. Portal: Security > Access Policies > Create access policy with `metrics:read` for the stack; Add token; copy `glc_...`. [integrations__prometheus.md]
  4. Integrations > Prometheus: Server URL; Basic Authentication; Username (instance ID); Password (token). [integrations__prometheus.md]
- **Self-hosted setup**: Server URL (e.g. `http://prometheus:9090`); if behind a proxy or Grafana, use the direct URL from Grafana's data source Connection section, not the dashboard URL. [integrations__prometheus.md]
- **Connector**: Yes. [integrations__prometheus.md]

#### 2.2.2 Mimir

- **Purpose**: query long-term Prometheus metrics storage. [integrations__mimir.md]
- **Data read**: PromQL instant and range queries; labels. [integrations__mimir.md]
- **Write actions and default policy**: none documented. [integrations__mimir.md]
- **Auth**: none, bearer token, or basic auth, depending on the proxy or gateway in front of Mimir. Mimir has no built-in authentication. [integrations__mimir.md]
- **Multi-tenancy**: `X-Scope-OrgID` header sent on every request when an org ID is set. [integrations__mimir.md]
- **Setup**:
  1. Direct connection: Mimir HTTP API endpoint, including the `/prometheus` path (e.g. `https://mimir.yourcompany.com/prometheus`). [integrations__mimir.md]
  2. Or Via Grafana: no extra setup beyond the Grafana integration; Traversal auto-discovers Mimir through the Grafana service account. Grafana handles tenancy, no org ID needed. [integrations__mimir.md]
- **Config fields**: Mimir URL (with `/prometheus`); credentials (optional); Organization ID (optional, multi-tenant only). [integrations__mimir.md]
- **Connector**: Yes. [integrations__mimir.md]

#### 2.2.3 VictoriaMetrics

- **Purpose**: query metrics. [integrations__victoria-metrics.md]
- **Data read**: time series via PromQL instant and range queries; labels. [integrations__victoria-metrics.md]
- **Write actions and default policy**: none documented. [integrations__victoria-metrics.md]
- **Setup**: not self-serve. The user contacts the Traversal representative with cluster URLs (e.g. `https://vm.example.com:8428`) and the auth type (basic, bearer, or none). [integrations__victoria-metrics.md]
- **Connector**: if the endpoint is not internet-reachable, Traversal reaches it through a Connector in the user's network. [integrations__victoria-metrics.md]

### 2.3 Logs

#### 2.3.1 Loki

- **Purpose**: query logs from Grafana Loki. [integrations__loki.md]
- **Data read**: logs via LogQL; stream label names and values used to scope queries. [integrations__loki.md]
- **Write actions and default policy**: none documented. [integrations__loki.md]
- **Setup, direct connection (recommended)**:
  1. Loki base URL (e.g. `https://loki.yourcompany.com`). [integrations__loki.md]
  2. API token if authentication is needed; blank if unauthenticated. [integrations__loki.md]
  3. Org ID for multi-tenant deployments; sent as `X-Scope-OrgID` on every request. [integrations__loki.md]
  4. Integrations > Loki: Loki URL, API token (optional), Organization ID (optional). [integrations__loki.md]
- **Setup, Via Grafana**: Loki is configured as a Grafana data source. Traversal auto-discovers it with the Grafana service account token. No org ID in Traversal, because Grafana handles multi-tenancy. [integrations__loki.md]
- **Connector**: Yes. [integrations__loki.md]

#### 2.3.2 Elasticsearch

- **Purpose**: query log indices and use results as evidence. [integrations__elasticsearch.md]
- **Data read**: documents from log indices. [integrations__elasticsearch.md]
- **Write actions and default policy**: none documented. [integrations__elasticsearch.md]
- **Auth, Elastic Cloud**: encoded API key. Create at Settings > Access > API keys > Create API key with read access to the indices. Use a **user** API key, not a cross-cluster key. [integrations__elasticsearch.md]
- **Auth, self-managed**: one of:
  - Username and password of a user with read access. [integrations__elasticsearch.md]
  - API key: Stack Management > Security > API keys; paste the single encoded value. [integrations__elasticsearch.md]
  - API Key with ID: when Elastic shows separate `id` and `api_key`, select **API Key with ID** and enter both. [integrations__elasticsearch.md]
- **Setup**:
  1. Elastic Cloud: Help icon > Connection details > copy the Elasticsearch endpoint (e.g. `https://my-project-XXXX.es.us-central1.gcp.elastic.cloud`). Self-managed: e.g. `https://elasticsearch.mycompany.com:9200`. [integrations__elasticsearch.md]
  2. Create the credential (above). [integrations__elasticsearch.md]
  3. Integrations > Elasticsearch: Host and Authentication. [integrations__elasticsearch.md]
- **Config fields**: Host; Authentication (API Key, API Key with ID, or username and password). [integrations__elasticsearch.md]
- **Connector**: Yes. [integrations__elasticsearch.md]
- **Caveats**: the endpoint is the Elasticsearch URL, not Kibana. [integrations__elasticsearch.md]

#### 2.3.3 OpenSearch

- **Purpose**: query log and event indices. [integrations__opensearch.md]
- **Data read**: documents from log and event indices. [integrations__opensearch.md]
- **Write actions and default policy**: none documented. [integrations__opensearch.md]
- **Hosts**: one or more OpenSearch host URLs (e.g. `https://opensearch.mycompany.com:9200`). [integrations__opensearch.md]
- **Auth options**:
  - Username and password: a read-only role in OpenSearch Dashboards, assigned to a user. [integrations__opensearch.md]
  - API key: single encoded value, read-only. [integrations__opensearch.md]
  - API key with ID: **API Key ID** and **API Key Secret**. [integrations__opensearch.md]
  - Bearer token: only if the cluster accepts `Authorization: Bearer <token>` (typically JWT). Token must be signed by a trusted issuer and its subject or role claims must map to OpenSearch permissions. Test with `curl -H "Authorization: Bearer $TOKEN" https://opensearch.example.com:9200/_cluster/health`. On-Behalf-Of tokens are short-lived and usually a poor fit unless rotated automatically. [integrations__opensearch.md]
- **Config fields**: host URLs; credentials; optional **Base URL for UI** (OpenSearch Dashboards URL, for clickable links back to the UI). [integrations__opensearch.md]
- **Connector**: Yes. [integrations__opensearch.md]

#### 2.3.4 Splunk

- **Purpose**: run read-only searches on indexed logs. [integrations__splunk.md]
- **Data read**: search results via SPL. [integrations__splunk.md]
- **Write actions and default policy**: none documented; the page says "read-only". [integrations__splunk.md]
- **URL**: the splunkd management URL over HTTPS, usually port `8089`, e.g. `https://splunk.mycompany.com:8089`. Base URL only, before any `/services/...` path. Do not use the Web UI URL (often `8000`). [integrations__splunk.md]
- **Splunk Cloud**: port 8089 is closed by default. The administrator must allow-list Traversal's connecting IPs on the management port. [integrations__splunk.md]
- **Auth**:
  - Bearer token. Requirements: token auth enabled; the creator's role has `edit_tokens_own` (for self) or `edit_tokens_all` (for any user); the target user already exists. LDAP or SAML may affect creation. Steps: Settings > Tokens > New Token, create for a user with read access to the indexes, copy immediately (shown once). [integrations__splunk.md]
  - Username and password: a user with read access. Traversal signs in and manages the session key itself. [integrations__splunk.md]
- **Config fields**: REST API base URL; credentials. [integrations__splunk.md]
- **Connector**: Yes. [integrations__splunk.md]
- **Verification list on failure**: URL is the management API over HTTPS; the user or token can read the indexes; the URL has no `/services/...` path. [integrations__splunk.md]

#### 2.3.5 ClickHouse

- **Purpose**: write and run SQL against ClickHouse tables (logs, traces, metrics, events) during investigations. Works with ClickHouse Cloud and self-managed, any schema. [integrations__clickhouse.md]
- **Data read**: rows from granted tables; schema from `system.databases`, `system.tables`, `system.columns`. [integrations__clickhouse.md]
- **Write actions and default policy**: none. Read-only at three layers. [integrations__clickhouse.md]
  1. Traversal checks every query before sending. Allowed: a single statement beginning `SELECT`, `WITH`, `SHOW`, `DESCRIBE`, `EXPLAIN` or `EXISTS`. Refused: multiple statements, `SETTINGS` clauses, `INTO OUTFILE`, and table functions reaching other systems (`url`, `s3`, `remote`, `file`, `mysql`). [integrations__clickhouse.md]
  2. Queries are sent as HTTP `GET`, which ClickHouse always runs in `readonly` mode. [integrations__clickhouse.md]
  3. The dedicated user has only `SELECT` grants. [integrations__clickhouse.md]
- **Auth**: username and password, or mTLS proxy (below). [integrations__clickhouse.md]
- **Setup (username and password)**:
  1. Endpoint: Cloud console > Connect > HTTPS (e.g. `https://abc123.us-east-1.aws.clickhouse.cloud:8443`). Self-managed: HTTPS port usually `8443`. Reverse-proxy path allowed (e.g. `https://proxy.example.com/clickhouse/logs/`). [integrations__clickhouse.md]
  2. Endpoint must be `https://`; no credentials, query string or fragment in the URL. [integrations__clickhouse.md]
  3. SQL:
     ```sql
     CREATE USER traversal IDENTIFIED BY '<password>' SETTINGS readonly = 1;
     GRANT SELECT ON otel.* TO traversal;
     GRANT SELECT ON system.tables, system.columns, system.databases TO traversal;
     ```
     Replace `otel` with the database names. Do not grant `URL`, `REMOTE`, `S3` or other source privileges. [integrations__clickhouse.md]
  4. Company Knowledge > Integrations > ClickHouse: HTTPS endpoint; Default database (optional); Authentication Username and Password. Save; check runs `SELECT 1`. [integrations__clickhouse.md]
- **Setup (mTLS proxy)**:
  1. ClickHouse users XML maps the proxy certificate (`ssl_certificates` > `subject_alt_name`, e.g. `DNS:proxy.example.com`) to a user such as `traversal_ro` with `GRANT SELECT ON otel.*`. [integrations__clickhouse.md]
  2. Integration: proxy HTTPS endpoint; Authentication **Client Certificate from a Proxy**; user name. Traversal sends `X-ClickHouse-User` and `X-ClickHouse-SSL-Certificate-Auth: on`. No password. [integrations__clickhouse.md]
- **Config fields**: HTTPS endpoint; Default database (optional); Authentication (Username and Password, or Client Certificate from a Proxy); user name; password. [integrations__clickhouse.md]
- **Connector**: recommended tip when the server is not internet-reachable. [integrations__clickhouse.md]
- **Troubleshooting**: 403 for a wrong password; `SELECT 1` refused means grants or IP allow-list; the native port (`9000` or `9440`) is wrong, use HTTPS (usually `8443`). ClickHouse Cloud: add Traversal's IP addresses to the service IP access list (link to security page, not in T4). [integrations__clickhouse.md]

### 2.4 Traces

#### 2.4.1 Tempo

- **Purpose**: query distributed traces. [integrations__tempo.md]
- **Data read**: traces searched by tags and fetched by trace ID. [integrations__tempo.md]
- **Write actions and default policy**: none documented. [integrations__tempo.md]
- **Two access modes**:
  - Direct Tempo endpoint: Tempo base URL (monolithic), query-frontend or gateway (microservices), or Grafana Cloud `https://<your-stack>.grafana.net/tempo`. Do not add `/api/traces/<trace_id>`. [integrations__tempo.md]
  - Grafana datasource proxy: `https://<your-grafana-host>/api/datasources/proxy/uid/<uid>`, where `<uid>` is the data source UID in the Grafana edit URL (`/connections/datasources/edit/<uid>` or `/datasources/edit/<uid>`). Example: `https://grafana.example.com/api/datasources/proxy/uid/tempo`. Do not copy the data source's Connection URL. [integrations__tempo.md]
- **Auth**: optional bearer token and optional `X-Scope-OrgID`. With the direct endpoint the token authenticates to a gateway or reverse proxy. With the Grafana proxy the token must authenticate to Grafana or whatever sits in front of it. Set Organization ID only if told to; gateways often add the header. [integrations__tempo.md]
- **Config fields**: URL; optional token; optional Organization ID. [integrations__tempo.md]
- **Connector**: Yes. [integrations__tempo.md]

### 2.5 Alerts

#### 2.5.1 Alertmanager

- **Purpose**: query alerts currently held by an Alertmanager endpoint, including Grafana-managed Alertmanager. [integrations__alertmanager.md]
- **Data read**: active alerts and alert groups; silenced and inhibited alerts when a question needs them. [integrations__alertmanager.md]
- **Write actions and default policy**: none documented. [integrations__alertmanager.md]
- **Auth**: optional bearer token; optional Organization ID, only when the deployment expects `X-Scope-OrgID`. [integrations__alertmanager.md]
- **Setup**:
  1. Enter the base URL (e.g. `https://alertmanager.example.com:9093` or `https://alertmanager-us-central1.grafana.net`). For Grafana, copy the HTTP URL from Connections > Data sources > Alertmanager. [integrations__alertmanager.md]
  2. Do not enter a Grafana dashboard URL or a full API path such as `/api/v2/alerts`. [integrations__alertmanager.md]
  3. If Grafana provisions the data source, ask the administrator for the direct URL and credentials. [integrations__alertmanager.md]
  4. Integrations > Alertmanager: URL, optional token, optional Organization ID. [integrations__alertmanager.md]
- **Connector**: Yes. [integrations__alertmanager.md]

### 2.6 Errors

#### 2.6.1 Sentry

- **Purpose**: pull error context and issue information to reference ongoing and past incidents. [integrations__sentry.md]
- **Data read**: events (error and performance); issues (grouped errors with status and metadata); releases (metadata used to correlate errors with deploys). [integrations__sentry.md]
- **Write actions and default policy**: none. "Traversal only ever reads from Sentry. Every scope below is read-only." [integrations__sentry.md]
- **Auth**: Sentry API auth token. The DSN is the write-only SDK ingestion key and does not authorize reads. [integrations__sentry.md]
- **Scopes** (set every resource to **Read** if Sentry offers Read / Write / Admin per resource):
  - `event:read`: error and performance events. [integrations__sentry.md]
  - `project:read`: resolve projects. [integrations__sentry.md]
  - `project:releases`: release metadata. [integrations__sentry.md]
  - `org:read`: organization metadata. [integrations__sentry.md]
  - `member:read`: members referenced on issues. [integrations__sentry.md]
  - `team:read`: teams that own projects. [integrations__sentry.md]
  - `alerts:read`: alert rules, to correlate issues with triggered alerts. [integrations__sentry.md]
- **Setup, internal integration (recommended)**: Settings > Custom Integrations > Create New Integration > Internal; name (e.g. `traversal-prod`); grant read scopes; copy the auth token. An internal integration is org-scoped and survives staff leaving. [integrations__sentry.md]
- **Setup, personal auth token (fallback)**: Settings > Auth Tokens > Create New Token; name; select read scopes; non-expiring; copy (shown once). Tied to an individual account. [integrations__sentry.md]
- **Config fields**: Auth Token; Organization Slug (the org segment in `sentry.io/organizations/my-org`); Base URL (optional; blank means `sentry.io`; `https://de.sentry.io` for EU; instance URL for self-hosted or single-tenant). [integrations__sentry.md]
- **Connector**: Yes. [integrations__sentry.md]

## 3. Cloud providers and clusters

### 3.1 AWS

#### 3.1.1 AWS Account (slug `aws-cli`)

- **Purpose**: use the AWS CLI to inventory resources and inspect configuration across AWS services, for account-level investigation. Separate from CloudWatch. [integrations__aws-cli.md]
- **Data read**: resource inventory and configuration across services; Cost Explorer data (cost trend and cost drivers). [integrations__aws-cli.md]
- **Example prompts**: inventory compute, database and networking; find resources contributing to an incident; summarize AWS cost trend. [integrations__aws-cli.md]
- **Write actions and default policy**: none documented as a Traversal feature. The attached policy is "predominantly investigative, but it is not exclusively read-only". [integrations__aws-cli.md]
- **Auth**: cross-account IAM role assumed through AWS STS. Short-lived credentials per command; no long-lived access keys. [integrations__aws-cli.md]
- **Managed policy**: `AIDevOpsAgentAccessPolicy` (AWS managed) attached by the CloudFormation template. Exact `Describe`, `Get` and `List` actions decide what is visible. Secrets-related services are not assumed inaccessible. Review the policy before deploying. [integrations__aws-cli.md]
- **Trust**: `sts:ExternalId` pinned to `traversal:<your_org_id>`. [integrations__aws-cli.md]
- **Setup**:
  1. Integrations > AWS Account > download CloudFormation template (pre-filled with external ID and Traversal's AWS account ID). [integrations__aws-cli.md]
  2. Deploy in the AWS console or with `aws cloudformation deploy`. [integrations__aws-cli.md]
  3. Copy the role ARN from stack outputs and the external ID from the template. [integrations__aws-cli.md]
  4. Enter the form fields. [integrations__aws-cli.md]
- **Config fields**: AWS Account ID (12-digit; unique per integration; used to select the connection); Role ARN; External ID (must match the trust policy); Default Region (used for STS and as CLI default; commands can target other regions). [integrations__aws-cli.md]
- **Limits and caveats**:
  - One integration per AWS account. Repeat for each account. [integrations__aws-cli.md]
  - Cost analysis requires Cost Explorer enabled and available to the role. [integrations__aws-cli.md]
  - Connector: not mentioned. [integrations__aws-cli.md]

#### 3.1.2 CloudWatch

- **Purpose**: query CloudWatch metrics and logs during investigations and correlate with other data. Pull-based and read-only. [integrations__cloudwatch.md]
- **Data read**:
  - Metrics: discover metrics; query time series and statistics; inspect CloudWatch dashboards. [integrations__cloudwatch.md]
  - Logs: discover log groups and streams; read and filter events; run Logs Insights queries. [integrations__cloudwatch.md]
- **Regions**: Traversal queries only the regions configured on the integration. Metrics and log groups are region-scoped. [integrations__cloudwatch.md]
- **Write actions and default policy**: none; the role is read-only. [integrations__cloudwatch.md]
- **Auth**: cross-account IAM role via STS; `sts:ExternalId` pinned to `traversal:<your_org_id>`. No long-lived keys. [integrations__cloudwatch.md]
- **IAM actions**: only the CloudWatch and CloudWatch Logs actions needed to list metrics, query data and statistics, read dashboards, discover log groups and streams, read and filter events, and run Logs Insights query operations. `Resource: "*"` because these APIs do not support narrower scoping. [integrations__cloudwatch.md]
- **Setup**:
  1. Integrations > CloudWatch > download CloudFormation template (no parameters; pre-filled). [integrations__cloudwatch.md]
  2. Deploy in the AWS account whose data is wanted. [integrations__cloudwatch.md]
  3. Copy the role ARN from the stack outputs. [integrations__cloudwatch.md]
  4. Enter Role ARN and Regions (every region hosting metrics or log groups to investigate). [integrations__cloudwatch.md]
- **Config fields**: Role ARN; Regions. [integrations__cloudwatch.md]
- **Limits**: one integration per account. A region not listed is not queried. [integrations__cloudwatch.md]
- **Connector**: not mentioned. [integrations__cloudwatch.md]

#### 3.1.3 (note) AWS Account versus CloudWatch

- The pages say to configure both when you want broad resource context and region-specific telemetry. [integrations__aws-cli.md] [integrations__cloudwatch.md]
- The two IAM policies differ in kind: CloudWatch is stated as read-only and limited to CloudWatch actions. AWS Account is stated as "not exclusively read-only". [integrations__cloudwatch.md] [integrations__aws-cli.md]

### 3.2 Microsoft Azure

#### 3.2.1 Azure CLI + Monitor (tile name; pages `azure-resource-manager` and `azure-monitor`)

- **Note on the two files**: `integrations__azure-monitor.md` and `integrations__azure-resource-manager.md` are the same page. The only difference is the H1 ("Azure Monitor" vs "Azure Resource Manager"). Both are described once here. [integrations__azure-monitor.md] [integrations__azure-resource-manager.md]
- **Purpose**: let the agent inspect the Azure environment: current configuration and runtime, recent changes, Azure-side problems, and Azure Monitor logs and metrics. One integration covers ARM and Azure Monitor. [integrations__azure-resource-manager.md]
- **Cloud scope**: Azure Commercial Cloud only. Government and sovereign clouds are not supported. [integrations__azure-resource-manager.md]
- **Data read**:
  - Resource inventory and configuration via Azure Resource Graph. [integrations__azure-resource-manager.md]
  - Change history via the Activity Log, scoped to subscriptions. [integrations__azure-resource-manager.md]
  - Resource and Service Health. [integrations__azure-resource-manager.md]
  - Access and identity metadata: role assignments (metadata only, no secret values). [integrations__azure-resource-manager.md]
  - Azure Monitor Logs: Log Analytics workspace queries (KQL). [integrations__azure-resource-manager.md]
  - Azure Monitor Metrics: platform and custom metrics. [integrations__azure-resource-manager.md]
- **Write actions and default policy**: none. Access is read-only; Traversal cannot create, modify or delete anything. Traversal requests no Contributor, data-plane or Cost Management Reader access. [integrations__azure-resource-manager.md]
- **Auth**: Microsoft Entra Workload Identity Federation. Short-lived token per API call (expires within minutes). No password, API key or secret is shared or stored. [integrations__azure-resource-manager.md]
- **Identity**: a user-assigned managed identity (recommended) or an app registration, in the user's tenant, trusted to a specific Traversal Kubernetes cluster by a federated credential. Traversal creates nothing in the tenant. [integrations__azure-resource-manager.md]
- **Connection level**: tenant. Traversal discovers each subscription the identity can see. One integration per identity. [integrations__azure-resource-manager.md]
- **Required roles** (on each subscription the user wants visible):
  - **Reader**: inventory, configuration, change history, Resource and Service Health, access metadata, Azure Monitor Metrics. [integrations__azure-resource-manager.md]
  - **Log Analytics Reader**: contents of Log Analytics workspaces. Without it, a workspace is visible but its contents are not. [integrations__azure-resource-manager.md]
  - Log Analytics caveat: a workspace can sit in a different subscription from the resources logging into it. Grant Log Analytics Reader on the subscription hosting the workspace. Without this, Traversal reports "no logs found" for resources that do have logs. [integrations__azure-resource-manager.md]
- **Setup (ARM template, recommended)**:
  1. Integrations > Azure CLI + Monitor > download the ARM template (pre-filled with Traversal's cluster OIDC issuer). [integrations__azure-resource-manager.md]
  2. Deploy:
     ```
     az deployment sub create --location <location> \
       --template-file traversal-azure-managed-identity.json \
       --parameters resourceGroupName=<your-resource-group> \
                    roleAssignmentScopes='["<subscription-id>"]'
     ```
     The template creates a managed identity, federates it, and grants Reader and Log Analytics Reader on the listed subscriptions. Repeat or add subscription IDs. Include the subscription hosting the Log Analytics workspaces. [integrations__azure-resource-manager.md]
  3. Copy the identity's Client ID from the deployment output. Integrations > Azure CLI + Monitor: enter Client ID and tenant ID. [integrations__azure-resource-manager.md]
  4. Management-group variant: leave `roleAssignmentScopes` empty, then run `curl -O https://templates.traversal.com/integrations/modules/management-group-role-assignment.json` and `az deployment mg create --management-group-id <id> --location <location> --template-file management-group-role-assignment.json --parameters principalId=<principalId>`. [integrations__azure-resource-manager.md]
- **Setup (manual, managed identity, recommended)**:
  1. Create: `az identity create --name traversal-access --resource-group <rg> --location <location>` (or Portal > Managed Identities). [integrations__azure-resource-manager.md]
  2. Federated credential: scenario "Kubernetes accessing Azure resources", audience `api://AzureADTokenExchange`, issuer and subject from the integration tile. CLI: `az identity federated-credential create --name <name> --identity-name traversal-access --resource-group <rg> --issuer "<issuer>" --subject "<subject>" --audiences api://AzureADTokenExchange`. Add once per subject. [integrations__azure-resource-manager.md]
  3. Roles: for each subscription, `az role assignment create --assignee-object-id "$PRINCIPAL_ID" --assignee-principal-type ServicePrincipal --role "Reader"` and `--role "Log Analytics Reader"` with `--scope /subscriptions/<subscription-id>`. [integrations__azure-resource-manager.md]
  4. Get Client ID (`az identity show ... --query clientId -o tsv`) and tenant ID (`az account show --query tenantId -o tsv`). Enter both in the integration. [integrations__azure-resource-manager.md]
- **Setup (manual, app registration)**: App registrations > New registration, "Accounts in this organizational directory only". Certificates & secrets > Federated credentials > Add credential > "Other issuer", audience `api://AzureADTokenExchange`. No client secret is needed or created. Assign both roles to the app's service principal per subscription. Enter the app's Client ID and tenant ID from the Overview page. [integrations__azure-resource-manager.md]
- **Config fields**: Client ID (identity or app); tenant ID. [integrations__azure-resource-manager.md]
- **Connector**: Yes. Network choice only; authentication is the same. [integrations__azure-resource-manager.md]
- **Limits and caveats**: Commercial Cloud only; one integration per identity; Azure DevOps is a separate integration. [integrations__azure-resource-manager.md]

#### 3.2.2 Azure DevOps

- **Purpose**: correlate incidents with recent code changes by reading repos and PRs. Works with Azure DevOps Services (`dev.azure.com`) and Azure DevOps Server (on-premises). [integrations__azure-devops.md]
- **Data read**:
  - Projects the token can see (discovered automatically). [integrations__azure-devops.md]
  - Git repositories in each project. [integrations__azure-devops.md]
  - Pull requests: recent PRs, diffs, reviewers, review threads. [integrations__azure-devops.md]
  - Code: file contents, directory listings, code-search results. [integrations__azure-devops.md]
  - The page does not list pipelines or work items as read data, though a scope for each is requested. See contradictions. [integrations__azure-devops.md]
- **Write actions and default policy**: none documented. [integrations__azure-devops.md]
- **Auth**: personal access token. Username and password do not work; Azure DevOps retired alternate credentials. [integrations__azure-devops.md]
- **Scopes (all read)**: Code (Read); Work Items (Read); Build (Read); Project and Team (Read). [integrations__azure-devops.md]
- **Setup**:
  1. User settings > Personal access tokens > New Token. Name it (e.g. `traversal-prod`), select the organization. [integrations__azure-devops.md]
  2. Grant the four read scopes. [integrations__azure-devops.md]
  3. Create and copy immediately (shown once). [integrations__azure-devops.md]
  4. Organization URL: `https://dev.azure.com/your-organization` (Services) or the collection URL, e.g. `https://tfs.yourcompany.com/tfs/DefaultCollection` (Server). Do not include a project name or `/_apis`. [integrations__azure-devops.md]
  5. Integrations > Azure DevOps: organization URL and token; Save. [integrations__azure-devops.md]
- **Scoping**: Traversal sees what the token's user can see. To narrow access, use a dedicated user with limited projects. [integrations__azure-devops.md]
- **Caveats**: On Azure DevOps Server, code search needs the Code Search extension configured for the collection; without it, repos, files and PRs still work. [integrations__azure-devops.md]
- **Connector**: Yes. [integrations__azure-devops.md]
- **Example queries**: find `CheckoutService` config; PRs merged into a repo in the hour before an incident; compare stack trace with implementation. [integrations__azure-devops.md]

### 3.3 Kubernetes

#### 3.3.1 Kubernetes (any conformant cluster; EKS variant)

- **Purpose**: scoped, read-only `kubectl` investigations of any Kubernetes-conformant cluster, reached through a Connector. [integrations__kubernetes.md]
- **Data read**: cluster events, logs, resource usage, workload topology. [integrations__kubernetes.md]
- **Write actions and default policy**: none. Mutating operations are rejected. [integrations__kubernetes.md]
- **Allowed kubectl operations**: resource reads and descriptions; bounded log retrieval; resource usage; events; API discovery; rollout status and history; authorization checks. [integrations__kubernetes.md]
- **Rejected**: mutating operations; streaming or watch modes; plugins; wrappers; path-qualified binaries; pipes; redirects; shell chains and substitutions; credential or destination overrides; output modes that read templates from files. [integrations__kubernetes.md]
- **RBAC rule**: Kubernetes RBAC is the authoritative boundary. Do not grant secrets, `pods/exec`, port forwarding, write verbs, wildcards or impersonation. Traversal will not run those anyway. [integrations__kubernetes.md]
- **One integration per cluster.** [integrations__kubernetes.md]
- **Connector**: required. The Connector must reach the Kubernetes API endpoint and validates its certificate. [integrations__kubernetes.md]
- **Setup type table**: Standard Kubernetes (ServiceAccount TokenRequest or static bearer token) and AWS EKS (cross-account IAM with EKS-derived tokens). [integrations__kubernetes.md]

Standard Kubernetes:
- Fields: cluster name; Kubernetes API server URL; optional default namespace; Certificate Authority Data (base64 PEM CA bundle). Prefer a trusted CA over **Skip TLS Verification**, which disables certificate verification. [integrations__kubernetes.md]
- Authentication:
  - **ServiceAccount TokenRequest** (recommended): a narrowly scoped requester credential mints short-lived tokens for a target ServiceAccount. The target's RBAC controls access. [integrations__kubernetes.md]
  - **Static Bearer Token**: long-lived ServiceAccount token. Use only when TokenRequest is unsupported; rotate per policy. [integrations__kubernetes.md]
- TokenRequest setup: create the target ServiceAccount with read-only bindings. Add a Role or ClusterRole for a separate requester identity:
  ```yaml
  rules:
    - apiGroups: [""]
      resources: ["serviceaccounts/token"]
      resourceNames: ["traversal-agent-reader"]
      verbs: ["create"]
  ```
  Replace `traversal-agent-reader`. In Traversal enter the target name, its namespace, and the requester bearer token. Optional token audience and lifetime. [integrations__kubernetes.md]

AWS EKS:
- Use: Amazon EKS. A CloudFormation template configures cross-account IAM and maps the role into the cluster with an EKS Access Entry. [integrations__kubernetes.md]
- Stack: a cross-account IAM role guarded by the external ID; an EKS Access Entry; a cluster-wide association with AWS's managed `AmazonAIOpsAssistantPolicy`. [integrations__kubernetes.md]
- CloudFormation parameters: `ClusterName` (exact EKS cluster name); `RoleNameSuffix` (blank for one cluster per account; unique suffix for more). Deploy in the account and region hosting the cluster. [integrations__kubernetes.md]
- Integration fields: EKS Cluster Name; AWS Region; Role ARN; External ID (if not populated); optional default namespace. Authentication "AWS EKS (derived)": Traversal assumes the role for a short session, discovers endpoint and CA, and mints a short-lived EKS token. No CA entry needed. [integrations__kubernetes.md]
- Connector still validates the server certificate using its upstream trust configuration. [integrations__kubernetes.md]
- Example questions: CPU and memory by namespace; recent warning events; crashing pods and logs; Deployments, ReplicaSets, Pods, Services, Ingresses for a workload. [integrations__kubernetes.md]

## 4. Code and change sources

### 4.1 GitHub

- **Purpose**: correlate incidents with code changes (PRs, commits, files). Can open PRs with fixes if enabled. [integrations__github.md]
- **Data read**: recent PRs, diffs and review comments; commit history and changed files; file contents and code search. [integrations__github.md]
- **Repository access**: API data plus a temporary checkout of an allowed repository for local search and analysis. Clones and remote-reference inspection use read-only Git. A guarded set of read-only GitHub operations covers PRs, issues, workflows, releases and other context. Checkouts run in an ephemeral agent sandbox; credentials are provided only for the sandbox operation and redacted from output. [integrations__github.md]
- **Write actions and default policy**:
  - Access level **Read and write** (GitHub App Recommended only): Traversal can comment on, request changes to, and merge PRs. Whether each runs, waits for approval, or is blocked is set on the Actions page (not in T4). [integrations__github.md]
  - Opening PRs: off by default. Enable by asking the Traversal team. Requires the GitHub App (Recommended) or a PAT that can write. Traversal pushes to a `traversal-ai/` branch and opens the PR. "It doesn't merge pull requests." [integrations__github.md]
  - Conflict with the access-level bullet above. See section 6. [integrations__github.md]
- **Auth options**:
  - GitHub App (Recommended): install via Integrations > GitHub > GitHub App (Recommended) > Install GitHub App; select accounts and repositories; Installation ID returns automatically. An existing Installation ID can be pasted. Save. [integrations__github.md]
  - GitHub App (read-only): same flow with Install read-only GitHub App. An Installation ID belongs to one app; the two are not interchangeable. [integrations__github.md]
  - Personal access token: github.com/settings/tokens, scopes `repo` and `read:org`. The classic `repo` scope includes write access. Fine-grained tokens work but are not recommended. [integrations__github.md]
  - GitHub Enterprise: PAT with `repo` and `read:org`; API URL e.g. `https://github.yourcompany.com/api/v3`. [integrations__github.md]
- **Permissions, GitHub App (Recommended)**:
  - Repository read and write: Contents, Pull requests. [integrations__github.md]
  - Repository read-only: Actions, Checks, Commit statuses, Deployments, Issues, Metadata. [integrations__github.md]
  - Organization read-only: Events, Members. [integrations__github.md]
  - Account read-only: Copilot Chat, Copilot Editor Context, Events. [integrations__github.md]
  - Also read access to issue field and issue type data. [integrations__github.md]
- **Permissions, GitHub App (read-only)**:
  - Repository: Actions, Checks, Commit statuses, Contents, Deployments, Issues, Metadata, Pull requests (read). [integrations__github.md]
  - Organization: Events, Members. Account: Copilot Chat, Copilot Editor Context, Events. [integrations__github.md]
  - Also read access to issue field and issue type data. [integrations__github.md]
- **Optional scoping**: **Repositories** (list in `owner/repo` format) or **Organization** (org-wide). [integrations__github.md]
- **Config fields**: integration type (GitHub App Recommended, GitHub App read-only, Personal Access Token, GitHub Enterprise); Installation ID; token; API URL (GHE); Access level; Repositories or Organization. [integrations__github.md]
- **Connector**: required for private or self-hosted endpoints. GHE checkout supports the instance at the hostname root (`https://github.yourcompany.com`, API at `/api/v3`). Instances under a path prefix (`https://github.yourcompany.com/github/`) are not compatible with checkout. [integrations__github.md]
- **Data correlation example prompts**: compare stack trace with implementation in `myorg/service-api`; inspect for latency code paths; check whether a recent PR changed retry behaviour. [integrations__github.md]

### 4.2 GitLab

- **Purpose**: correlate incidents with recent code changes (commits, merge requests). Works with gitlab.com and self-managed. [integrations__gitlab.md]
- **Data read**: recent MRs, diffs and discussions; commit history and changed files; file contents and code search. [integrations__gitlab.md]
- **Repository access**: API plus temporary checkout of an allowed project. Read-only Git operations for clone and remote references. The projects and groups available are limited by the integration's configuration and credentials. Checkouts run in an ephemeral sandbox with the same credential isolation as GitHub. [integrations__gitlab.md]
- **Write actions and default policy**: optional. Traversal can open draft merge requests with fixes when asked. Off by default; the Traversal team turns it on. Requires the `api` scope and a role that can push branches (e.g. **Developer**). The `api` scope permits writes, so grant it only to a token scoped to projects Traversal may change. [integrations__gitlab.md]
- **Token choice**:
  - One project: project access token. [integrations__gitlab.md]
  - One group: group access token. [integrations__gitlab.md]
  - Unrelated projects: personal access token from a dedicated account that is a member only of those projects. [integrations__gitlab.md]
- **Scopes**: `read_api` and `read_repository` for read-only (the default and all Traversal needs). Role **Reporter** for project and group tokens. [integrations__gitlab.md]
- **Setup**:
  - Project token: Settings > Access tokens; Reporter; `read_api`, `read_repository`; expiry; copy. Integrations > GitLab > Project Access Token; numeric Project ID; token. [integrations__gitlab.md]
  - Group token: same at group level; Group Access Token; numeric Group ID; token. [integrations__gitlab.md]
  - PAT: User Settings > Access Tokens (gitlab.com/-/user_settings/personal_access_tokens); select `read_api` and `read_repository`; expiry; copy. Integrations > GitLab; paste token; Project IDs (comma-separated IDs or paths such as `mygroup/service-api`) or Group ID. [integrations__gitlab.md]
- **Self-hosted**: expand **Self-Hosted Configuration**; enter host base URL (e.g. `https://gitlab.yourcompany.com`); do not include `/api/v4`. The URL must be the HTTPS hostname root with no path prefix. [integrations__gitlab.md]
- **Access caveats**:
  - Traversal's **Project IDs** and **Group ID** fields "don't restrict the token or on-demand reads". Check which projects the token can read. [integrations__gitlab.md]
  - On self-managed GitLab, internal accounts can read Internal projects without membership. Tokens created by internal users may see Internal projects outside their group. For a PAT account limited to assigned projects, ask an admin to mark it **External**. [integrations__gitlab.md]
- **Rotation**: rotate before expiry and update in Traversal. [integrations__gitlab.md]
- **Connector**: required for private or self-hosted GitLab. [integrations__gitlab.md]

### 4.3 Azure DevOps

See section 3.2.2. [integrations__azure-devops.md]

## 5. Incident management, on-call and ITSM

### 5.1 PagerDuty

- **Purpose**: pull incident details, on-call coverage and escalation history. [integrations__pagerduty.md]
- **Data read**:
  - Incidents: status, urgency, service, escalation policy, assignees; filter by service, status, time window. [integrations__pagerduty.md]
  - Alerts and log entries: the full alert and notification or escalation timeline for one incident. [integrations__pagerduty.md]
  - On-calls: who is on call for an escalation policy or schedule, at any time (past, current, future). [integrations__pagerduty.md]
  - Schedules and escalation policies. [integrations__pagerduty.md]
  - Services, teams, users, maintenance windows. [integrations__pagerduty.md]
- **Write actions and default policy**: optional. Declare, snooze and resolve incidents, as the organization's action policies allow. Whether each runs, waits for approval, or is blocked is set on the Actions page (not in T4). [integrations__pagerduty.md]
- **Auth**: API key. Read-only by default. Access level **Read only** on the Traversal side unless write is enabled. [integrations__pagerduty.md]
- **Write enablement**: create the key with **Full access**; in Traversal set Access level to **Read and write**. Each change is made as the person behind it, so that person's email must match a PagerDuty user. [integrations__pagerduty.md]
- **Setup**: Integrations > API Access Keys > Create New API Key; name (e.g. `traversal-prod`); access level Read-only; copy (shown once). Integrations > PagerDuty: paste the key; leave Access level at Read only. [integrations__pagerduty.md]
- **Config fields**: API key; Access level. No base URL. [integrations__pagerduty.md]
- **Caveats**: account-level keys are not tied to one user; Traversal sees whatever the key can see; no scoping to teams or services. [integrations__pagerduty.md]
- **Connector**: not mentioned. [integrations__pagerduty.md]

### 5.2 incident.io

- **Purpose**: reference incident details, linked alerts, severities, statuses and timelines. [integrations__incident-io.md]
- **Data read**: incidents (details, severities, statuses, timelines); alerts linked to incidents. [integrations__incident-io.md]
- **Write actions and default policy**: none documented. [integrations__incident-io.md]
- **Auth**: API key, starts with `inc_`, shown once. Grant read access to incidents and related metadata. For team-scoped keys, the key must cover each team whose incidents Traversal should read. [integrations__incident-io.md]
- **Setup**: Settings > API Keys > Create API key (name e.g. "Traversal"); copy; Integrations > incident.io: paste key. No base URL or other auth fields. [integrations__incident-io.md]
- **Slack channel join (separate step)**: incident.io can create a Slack channel per incident. To have the Traversal Slack bot join, create an incident.io Workflow:
  1. Settings > Workflows > New Workflow; trigger "An incident is created or changed". Optional filters (e.g. severity). Empty filters means every incident channel. [integrations__incident-io.md]
  2. Add step "Invite a Slack bot user to the incident channel"; select the **Traversal** bot. [integrations__incident-io.md]
  3. Save as draft, then Save and set live; when asked whether to run on incident changes, select **No**. [integrations__incident-io.md]
  4. Requires the Traversal Slack app installed in the same workspace. Test with a test incident. [integrations__incident-io.md]
- **Connector**: not mentioned. [integrations__incident-io.md]

### 5.3 FireHydrant

- **Purpose**: pull incident context and postmortems so the agent can reference ongoing incidents and past learnings. [integrations__firehydrant.md]
- **Data read**: incident names, severity, current status, postmortem data. [integrations__firehydrant.md]
- **Write actions and default policy**: none documented. [integrations__firehydrant.md]
- **Auth**: API key. Settings > API Keys > + Create API key > Create; shown once. [integrations__firehydrant.md]
- **Config fields**: the API key only. [integrations__firehydrant.md]
- **Connector**: not mentioned. [integrations__firehydrant.md]
- **Limits**: no scopes or quotas stated. [integrations__firehydrant.md]

### 5.4 ServiceNow

- **Purpose**: read-only operational context for incidents, changes, CIs and services; ITOM event data, CMDB, Knowledge, problems; ACC metrics. [integrations__servicenow.md]
- **Read access model**: Traversal calls `GET /api/now/table/{table}`. It can read any table the credentials can read; the integration user's access decides what is visible. [integrations__servicenow.md]
- **Recommended tables** (ITSM, CMDB):
  - `incident`: incidents; used for the connection test. [integrations__servicenow.md]
  - `change_request`: change requests. [integrations__servicenow.md]
  - `change_task`: tasks belonging to change requests. [integrations__servicenow.md]
  - `task_ci`: configuration items affected by incidents, changes, other tasks. [integrations__servicenow.md]
  - `sys_user_group`: assignment groups. [integrations__servicenow.md]
  - `sys_attachment`: attachment metadata on records read. [integrations__servicenow.md]
  - `cmdb_ci`: configuration items (CMDB). [integrations__servicenow.md]
  - `cmdb_rel_ci`: CI relationships (CMDB). [integrations__servicenow.md]
  - `cmdb_ci_service`: business services (CMDB). [integrations__servicenow.md]
  - `cmdb_ci_business_app`: business applications (CMDB). [integrations__servicenow.md]
- **Module tables** (read if the team uses the module):
  - `em_alert`: alert records (ITOM / Event Management). [integrations__servicenow.md]
  - `kb_knowledge`: knowledge articles (Knowledge). [integrations__servicenow.md]
  - `problem`, `problem_task`: problem records and their tasks (Problem Management). [integrations__servicenow.md]
  - `incident_task`: tasks belonging to incidents (ITSM). [integrations__servicenow.md]
  - `service_offering`: service offerings (CMDB). [integrations__servicenow.md]
- **Other and custom tables**: specialized CMDB classes, service catalog tables, or a custom table or database view that replaces a standard table can be added. Traversal "identifies any instance-specific tables worth adding with you during onboarding". [integrations__servicenow.md]
- **Additional endpoints**:
  - `GET /api/now/attachment/{sys_id}/file`: downloads attachment contents for records already read. [integrations__servicenow.md]
  - `POST /api/now/v1/batch`: reads ACC / Clotho metrics (CPU, memory, disk) for supported CIs. It is a POST because the Batch API carries sub-requests in the body, but it creates and modifies no records and only sends GET sub-requests. [integrations__servicenow.md]
- **Auth options**:
  - OAuth client credentials: Client ID, Client Secret, Token URL, optional Scope. For Microsoft Entra ID v2, Scope is the API resource identifier followed by `/.default`. [integrations__servicenow.md]
  - OAuth password grant: Username, Password, Token URL for the integration user. Traversal obtains tokens itself. [integrations__servicenow.md]
  - Basic authentication: Username and Password in the Basic header on each request. No token URL. [integrations__servicenow.md]
  - API key: sent in the `apikey` header, no OAuth. Instance URL is the gateway service root (e.g. `https://api.example.com/servicenow`), without `/api/now/table`. [integrations__servicenow.md]
- **Token URL** (usually): `https://<your-instance>.service-now.com/oauth_token.do`. [integrations__servicenow.md]
- **Config fields**: Instance URL; Authentication; credentials per method; Access level (Read only by default). [integrations__servicenow.md]
- **Prerequisites**: instance URL; token URL for OAuth; integration user with read access to the recommended tables; ACC or Clotho permissions for metrics. Role names vary (`snc_read_only` for table reads, `sn_clotho_user` for Clotho metrics are examples only). [integrations__servicenow.md]
- **Write access (optional)**:
  1. Give the credential's user the `itil` role (or another role that creates and updates incidents) and read access to `sys_choice` (hold reasons and close codes). [integrations__servicenow.md]
  2. Leave `snc_read_only` off that user; it blocks every write. [integrations__servicenow.md]
  3. Set Access level to **Read and write**. Actions run, wait for approval or are blocked per the Actions page (not in T4). [integrations__servicenow.md]
  - Write scope: create and update incidents. [integrations__servicenow.md]
- **Connector**: Yes. [integrations__servicenow.md]
- **Caveats**: read-only access to `incident` is enough to connect. The FAQ says Traversal "never needs write access". The batch POST is flagged as the one non-GET call. [integrations__servicenow.md]

## 6. Work tracking and knowledge

### 6.1 Jira

- **Purpose**: read issues and projects to relate incidents to engineering work. [integrations__jira.md]
- **Data read**: issue details, status, priority, assignee via JQL search; comments; attachments of type image, text, JSON or XML up to 512 KiB. [integrations__jira.md]
- **Write actions and default policy**: none documented. [integrations__jira.md]
- **Cloud auth**: Atlassian API token. For scoped tokens, select the Jira app, grant read-only access; `read:jira-work` covers the endpoints Traversal uses (issues, comments, JQL search, attachments). [integrations__jira.md]
- **Cloud setup**:
  1. id.atlassian.com/manage-profile/security/api-tokens; create token; name; expiry; copy (shown once). [integrations__jira.md]
  2. Integrations > Jira: instance URL (e.g. `https://company.atlassian.net`), account email, API token, Cloud ID (only if using the API gateway). [integrations__jira.md]
- **Cloud ID**: needed only if the Jira API is routed through Atlassian's API gateway (`.../ex/jira/{cloudId}/...`). Traversal exposes a separate Cloud ID field for this. [integrations__jira.md]
- **Data Center**:
  - Auth: **Username & Password** only. Full Jira URL including a context path (e.g. `/jira`). [integrations__jira.md]
  - Traversal uses Jira REST API v2 for Data Center. Personal access token, bearer token and SSO-only authentication are not supported. [integrations__jira.md]
  - Not included in Data Center support: Assets, Jira Service Management ops alerts, dedicated changelog reconstruction. [integrations__jira.md]
- **Connector**: Yes. [integrations__jira.md]

### 6.2 Linear

- **Purpose**: read issues and projects to relate incidents to engineering work. [integrations__linear.md]
- **Data read**: issues (title, description, status, priority, labels, assignee); comment threads; images attached to issues and comments. [integrations__linear.md]
- **Write actions and default policy**: optional. Create and update issues. Requires the API key to have **Write** permission and the connection's Access level set to **Read and write**. Traversal acts as the user who owns the key. Run/approval/block set on the Actions page (not in T4). [integrations__linear.md]
- **Auth**: personal API key (starts `lin_api_`). Settings > Security and Access > Personal API Keys > New API Key (e.g. `traversal-prod`) > Create. [integrations__linear.md]
- **Config fields**: API key; Access level. [integrations__linear.md]
- **Connector**: not mentioned. [integrations__linear.md]

### 6.3 Confluence

- **Purpose**: surface runbooks, procedures and postmortems and cite them as evidence. [integrations__confluence.md]
- **Data read**: page content via CQL search and fetch by ID; space metadata used to scope searches. [integrations__confluence.md]
- **Write actions and default policy**: none documented. [integrations__confluence.md]
- **Atlassian Cloud auth**: standard Atlassian API token (id.atlassian.com/manage-profile/security/api-tokens); name; expiry; copied once. Config: site URL (usually `https://company.atlassian.net/wiki`), account email, API token. [integrations__confluence.md]
- **Cloud scoped-token scopes** (for "optimal agent performance"):
  - `search:confluence`: CQL search; required for discovering runbooks. [integrations__confluence.md]
  - `read:page:confluence`: fetch full page content by ID. [integrations__confluence.md]
  - `read:space:confluence`: resolve space metadata. [integrations__confluence.md]
  - Only `search:confluence` is needed for the UI health check to pass. [integrations__confluence.md]
- **Data Center auth** (choose one):
  - Username & Password: an account that can read the pages and spaces; full Confluence URL, username, password. [integrations__confluence.md]
  - Bearer Token (Personal access token): requires Data Center 7.9 or later (older: use Username & Password). Settings (avatar) > Settings > Personal access tokens; optional expiry; copy. Choose Bearer Token; enter full URL and token. [integrations__confluence.md]
  - Include a context path such as `/confluence` where applicable. [integrations__confluence.md]
- **Connector**: Yes. [integrations__confluence.md]

### 6.4 Notion

- **Purpose**: surface runbooks, incident procedures and postmortems. [integrations__notion.md]
- **Data read**: page content and database entries shared with the integration. [integrations__notion.md]
- **Write actions and default policy**: none documented. [integrations__notion.md]
- **Auth**: internal integration token from Notion's integrations page (starts `secret_`, in the Secrets section). [integrations__notion.md]
- **Setup**:
  1. notion.so internal integrations page > New integration > create; copy the token. [integrations__notion.md]
  2. Content access tab > Edit access to select pages and databases. Or on a page: Share > invite the integration with at least **Can read**. [integrations__notion.md]
  3. Integrations > Notion: paste the token. [integrations__notion.md]
- **Links**: after connection, Traversal can fetch shared content from `notion.so` and `notion.site` links. A missing page means it is not shared with the integration. [integrations__notion.md]
- **Connector**: not mentioned. [integrations__notion.md]

## 7. Other data stores

### 7.1 MotherDuck

- **Purpose**: run analytical queries on MotherDuck's serverless DuckDB platform. [integrations__motherduck.md]
- **Write actions and default policy**: none. Read-only by default. Traversal runs read queries only. A **Read Scaling** token allows `SELECT` and blocks writes and admin operations, enforced by MotherDuck. [integrations__motherduck.md]
- **Auth**: access token of type **Read Scaling**. app.motherduck.com > organization name (top left) > Settings > + Create token (e.g. `traversal-prod`) > type Read Scaling > copy (not shown again). [integrations__motherduck.md]
- **Config fields**: access token. [integrations__motherduck.md]
- **Connector**: not mentioned. [integrations__motherduck.md]

### 7.2 ThousandEyes

- **Purpose**: pull network test data and alert context. [integrations__thousandeyes.md]
- **Data read**: network, HTTP and DNS test results; active and historical alerts. [integrations__thousandeyes.md]
- **Write actions and default policy**: none documented. [integrations__thousandeyes.md]
- **Auth**: user API token, type **OAuth Bearer Token**. Manage > Account Settings > Users and Roles > your user > Profile > User API Tokens > OAuth Bearer Token > Create (MFA may prompt). Copy (shown once). [integrations__thousandeyes.md]
- **Config fields**: API token. [integrations__thousandeyes.md]
- **Connector**: not mentioned. [integrations__thousandeyes.md]

## 8. Communication surfaces

### 8.1 Slack

- **Purpose**: let engineers start investigations and receive reports in Slack. [integrations__slack.md]
- **Read and write**: Traversal posts findings to Slack (GitHub page's exception). Users tag `@Traversal` in channels. [integrations__github.md] [integrations__slack.md]
- **Auth and scopes**: the page lists no OAuth scopes. It says only "Review the requested permissions and approve the install". [integrations__slack.md]
- **SaaS install**:
  1. Traversal > Integrations > Slack > Add to Slack. Must be signed into Traversal and start from the Slack tile so the app is provisioned for the right organization. A Slack workspace administrator must complete install. [integrations__slack.md]
  2. Review requested permissions; approve. [integrations__slack.md]
  3. Slack returns to Integrations; the Slack tile must pass its health check. [integrations__slack.md]
- **Dedicated deployment (single-tenant SaaS and BYOC)**: Traversal creates a dedicated Slack app. Request the install link from the Traversal team; a Slack workspace administrator opens it and installs; then Traversal provisions the app. [integrations__slack.md]
- **Verify**: tag `@Traversal` in a channel the app has been added to. [integrations__slack.md]
- **Uninstall**: Slack > Settings & administration > Manage apps > Traversal > Remove. [integrations__slack.md]
- **Data deletion**: email support@traversal.com with the workspace ID. [integrations__slack.md]
- **Connector**: not mentioned. [integrations__slack.md]

### 8.2 Microsoft Teams

- **Purpose**: start investigations and receive reports in Teams. [integrations__microsoft-teams.md]
- **Read and write**: Traversal posts reports in Teams (per [integrations__github.md]). Users @mention `@Traversal`. Which messages Traversal can read depends on RSC consent (below). [integrations__microsoft-teams.md]
- **Package**: a `.zip` Teams app package, obtained from the Traversal team; uploaded by a Microsoft 365 or Teams administrator to the org app catalog. Appears under **Built for your org** for allowed users. Can take a few hours. [integrations__microsoft-teams.md]
- **Package version**: production package is **1.6.0**. It adds `ChannelMember.Read.Group`, needed by private-channel Workers. Updating does not grant it to a team that already has the app. `TeamSettings.Read.Group`, `ChatSettings.Read.Chat` and `ChatMember.Read.Chat` have been in the package since 1.3.0. Older packages lack names and members without application permissions. [integrations__microsoft-teams.md]
- **Availability**: Teams Admin Center > Teams apps > Manage apps > Traversal > Users and groups > Availability (Everyone, Specific users or groups, or No one). Permission policies (if not app-centric) and setup policies (pin or auto-install). [integrations__microsoft-teams.md]
- **Org-wide**: custom apps must be allowed under Manage apps > Actions > Org-wide app settings > Custom apps. Status can be set to Blocked. [integrations__microsoft-teams.md]
- **Resource-specific consent (RSC)**: granted when someone adds Traversal to a team, chat or meeting. [integrations__microsoft-teams.md]
- **Application permissions (optional, tenant-wide)**: unlock org-wide features such as auto-joining meetings. Named permissions for auto-join: `Chat.ReadBasic.All`, `TeamsAppInstallation.ReadWriteAndConsentSelfForChat.All`, `AppCatalog.Read.All`. Changes can take up to an hour. [integrations__microsoft-teams.md]
- **Message delivery**: `ChannelMessage.Read.Group` and `ChatMessage.Read.Chat` must be consented; otherwise Teams delivers only @mentions. Usually the package is older than 1.3.0 or users have not accepted the update. [integrations__microsoft-teams.md]
- **Granting application permissions**:
  - Teams Admin Center: Traversal details > Permissions > Grant admin consent (or "Review permissions and consent"), then Accept. [integrations__microsoft-teams.md]
  - Admin-consent URL: `https://login.microsoftonline.com/<TENANT_ID>/adminconsent?client_id=60dd587e-57dd-406a-8424-96059aa83967`. That client ID is Traversal's production app. A dedicated deployment uses the app ID in its package. [integrations__microsoft-teams.md]
  - Entra admin center: Enterprise applications > Traversal > Permissions > Grant admin consent. [integrations__microsoft-teams.md]
  - Consent needs a Global Administrator or Privileged Role Administrator. Microsoft limits the Teams Admin Center option to Global Administrators. [integrations__microsoft-teams.md]
- **Connect the workspace (self-serve)**: the first interaction produces a prompt; a Traversal organization admin clicks **Connect to Traversal**. A Teams admin cannot complete this unless also a Traversal org admin. [integrations__microsoft-teams.md]
- **Uninstall**: set status to Blocked or availability to No one, or remove via the team's Manage apps page. Revoke application permissions under Entra > Enterprise applications > Traversal > Permissions. [integrations__microsoft-teams.md]
- **Data export or deletion**: email support@traversal.com with the tenant ID. [integrations__microsoft-teams.md]
- **Restriction**: if RSC is set to `DisabledForAllApps`, Traversal cannot be installed. The page links to a "data privacy and security" page not in T4. [integrations__microsoft-teams.md]
- **Connector**: not mentioned. [integrations__microsoft-teams.md]

## 9. Extensibility

### 9.1 MCP Servers

- **Purpose**: call the tools of any Model Context Protocol server during investigations, for systems with no native integration. [integrations__mcp-servers.md]
- **Model**: each MCP server is its own integration instance with its own URL and auth. Start from the **MCP Server** card or a vendor card (New Relic, Rootly, Wiz) which opens the same form. [integrations__mcp-servers.md]
- **Transports**: Streamable HTTP and SSE. [integrations__mcp-servers.md]
- **Discovery**: Traversal lists the server's tools; the user chooses which to enable and gives each an agent-facing description. [integrations__mcp-servers.md]
- **Write actions and default policy**: depends on the server. Traversal is read-only by default. Tools that write must be put in the server's **Blocked tools** list. Default policy for enabled tools is not stated in T4. [integrations__mcp-servers.md]
- **Auth methods**:
  - Bearer token: sent as `Authorization: Bearer <token>` by default. Advanced: **Header Name** (e.g. `X-Api-Key`) and **Auth Scheme** (empty sends the token without prefix). Fields: Server URL, Authentication, Token. [integrations__mcp-servers.md]
  - Client credentials: OAuth 2.0 `client_credentials` or similar. Fields: Server URL; Token URL; Client ID; Client Secret. Advanced: **Token Request Style** (default **Basic auth + JSON body**; **Basic auth + form-encoded body** for standard OAuth; **HMAC-signed request**); optional **Request Body (JSON)**; **Token Response Key** (default `access_token`). A fresh token is fetched as needed. [integrations__mcp-servers.md]
  - OAuth 2.0: authorization-code flow with PKCE (RFC 7636) and Dynamic Client Registration (RFC 7591). Authorize once in a popup via **Authorize**. Discovery via RFC 9728 and RFC 8414. Access and refresh tokens are stored encrypted and refreshed automatically when the server issues a refresh token. OAuth authorization and token endpoints must use HTTPS. [integrations__mcp-servers.md]
- **Enabled-tool limits**:
  - Up to **20** enabled tools across all connected MCP servers combined. [integrations__mcp-servers.md]
  - Tool description: 500 characters or fewer per tool. [integrations__mcp-servers.md]
  - A tool with no configured description is not surfaced to the agent. Both limits are enforced at save. [integrations__mcp-servers.md]
- **Tool selection behaviour**: the agent first sees enabled tools and descriptions, not full schemas; it loads a schema only when a description looks relevant. [integrations__mcp-servers.md]
- **Settings table**: Server URL (streamable-http endpoint); Network Access (connector or **Public internet**; shown when the org has a connector); Authentication (Bearer token, Client credentials, OAuth 2.0); Blocked tools; Tool Call Timeout (ms, under Advanced; default 30,000 ms). [integrations__mcp-servers.md]
- **Connector**: Yes. Pick the connector under **Network Access** if the server or its OAuth token endpoint is not public. [integrations__mcp-servers.md]
- **Design guidance (FAQ)**: prefer native integrations where they exist; expose granular, single-purpose tools rather than a single black-box agent tool, because Traversal must cite evidence. [integrations__mcp-servers.md]
- **Related pages not in T4**: MCP security page (`/integrations/mcp-servers-security`), Traversal MCP server (`/using-traversal/mcp.md`). [integrations__mcp-servers.md]

## 10. Contradictions, inconsistencies and gaps

### 10.1 Contradictions between pages

- **GitHub: can Traversal merge PRs?** The "Opening pull requests" section says Traversal "doesn't merge pull requests". The "Write access (optional)" section says that with the GitHub App (Recommended) and Access level **Read and write**, Traversal can "comment on, request changes to, and merge pull requests". Both are on the same page. Which is true for a given tenant is not resolvable from T4. [integrations__github.md]
- **GitHub: "read-only by default" versus write permissions.** The page says Traversal is read-only by default, but the GitHub App (Recommended) requests write permission on Contents and Pull requests at install, whether or not PR opening is enabled. The PAT option uses the classic `repo` scope, which "includes write access". [integrations__github.md]
- **Azure: what Azure DevOps covers.** The Azure Resource Manager and Azure Monitor pages describe Azure DevOps as covering "source control, pipelines". The Azure DevOps page lists only projects, Git repositories, pull requests and code as read data. It requests `Build (Read)` and `Work Items (Read)` scopes but documents no pipeline or work-item reads. [integrations__azure-resource-manager.md] [integrations__azure-devops.md]
- **Duplicate Azure pages.** `integrations__azure-monitor.md` and `integrations__azure-resource-manager.md` have identical text apart from the H1. Both describe one integration (tile "Azure CLI + Monitor"). [integrations__azure-monitor.md] [integrations__azure-resource-manager.md]
- **Jira Data Center versus Confluence Data Center on tokens.** The Jira Data Center page says personal access tokens, bearer tokens and SSO-only auth are not supported. The Confluence Data Center page supports a Personal access token (Bearer Token) from version 7.9. Both are Atlassian Data Center products; the difference is stated, not explained. [integrations__jira.md] [integrations__confluence.md]
- **Scoping model differs between code integrations.** For GitHub, the optional **Repositories** or **Organization** field "narrow[s] GitHub access in Traversal". For GitLab, the **Project IDs** and **Group ID** fields "don't restrict the token or on-demand reads". A user reading both pages could expect the same narrowing behaviour. [integrations__github.md] [integrations__gitlab.md]
- **AWS policy read-only status.** CloudWatch is described as "read-only" and limited to CloudWatch actions. The AWS Account page describes its managed policy as "predominantly investigative, but it is not exclusively read-only". The AWS Account page's intro calls it "broad account-level investigation". [integrations__cloudwatch.md] [integrations__aws-cli.md]
- **ServiceNow POST.** The page says Traversal "never needs write access" and that its only non-GET call is a POST to the Batch API, which "creates and modifies no records". The FAQ notes that a security review may flag the method. This is consistent but worth noting for reviews. [integrations__servicenow.md]
- **MCP read-only default.** The MCP page says Traversal is read-only by default. For an MCP server, read-only status depends entirely on the server's tools; the only documented control is the **Blocked tools** list. [integrations__mcp-servers.md]
- **Navigation names.** ClickHouse uses **Company Knowledge > Integrations**; other pages say **Integrations**. [integrations__clickhouse.md] [integrations__github.md]

### 10.2 Gaps and items not in T4

- The default action policy (runs, waits for approval, or blocked) for every write action. It is set on `https://docs.traversal.com/using-traversal/actions.md`, which is not in T4. [integrations__github.md] [integrations__pagerduty.md]
- The Connector setup and architecture pages: `https://docs.traversal.com/setup/connector.md` and `https://docs.traversal.com/architecture/connector.md`. Not in T4. [integrations__alertmanager.md]
- Traversal's IP addresses for allow-listing (ClickHouse Cloud, Splunk Cloud). Referenced at `https://docs.traversal.com/responsible-use/security.md#network-allowlisting`, not in T4. [integrations__clickhouse.md] [integrations__splunk.md]
- The Teams data privacy and security page (`.../integrations/microsoft-teams-data-privacy-and-security`), which describes what each Graph permission enables. Not in T4. [integrations__microsoft-teams.md]
- The MCP security page (`.../integrations/mcp-servers-security`). Not in T4. [integrations__mcp-servers.md]
- The Slack and Teams "using Traversal" pages and the Workers console page. Not in T4. [integrations__slack.md] [integrations__microsoft-teams.md]
- Single-tenant SaaS and BYOC architecture pages, which the Slack page links for the dedicated install. Not in T4. [integrations__slack.md]
- Coralogix, FireHydrant, Notion, Linear and ThousandEyes pages are short. No query languages, rate limits, data-retention or scope detail is given. [integrations__coralogix.md] [integrations__firehydrant.md] [integrations__notion.md] [integrations__linear.md] [integrations__thousandeyes.md]
- No integration page gives a rate limit or API quota. The only numeric limits in T4 are MCP server settings: tool call timeout 30,000 ms (default), 20 enabled tools across all servers, 500 characters per tool description. [integrations__mcp-servers.md] Other numeric or format limits: Jira attachments up to 512 KiB [integrations__jira.md]; Azure DevOps and Kubernetes have none stated.
- Slack and Microsoft Teams: the T4 pages describe install and provisioning only. They do not list the bot's OAuth scopes or the message-posting behaviour. [integrations__slack.md] [integrations__microsoft-teams.md]
- The "Access level" control appears on GitHub, Grafana, Linear, PagerDuty and ServiceNow. The default is stated only for PagerDuty and ServiceNow (Read only). Other pages do not state the default. [integrations__github.md] [integrations__grafana.md] [integrations__linear.md] [integrations__pagerduty.md] [integrations__servicenow.md]

## 11. Coverage check

- 37 files read. Every file is covered in sections 1 to 9. Azure Monitor and Azure Resource Manager are described once (section 3.2.1) because the text is identical. [integrations__azure-monitor.md] [integrations__azure-resource-manager.md]
- Pages with a write capability documented by T4: GitHub, GitLab (draft MRs), Grafana, Linear, PagerDuty, ServiceNow, MCP Servers (by server), and Slack and Microsoft Teams (posting). [integrations__github.md] [integrations__gitlab.md] [integrations__grafana.md] [integrations__linear.md] [integrations__pagerduty.md] [integrations__servicenow.md] [integrations__mcp-servers.md] [integrations__slack.md] [integrations__microsoft-teams.md]
- Pages that state an explicit read-only design: ClickHouse, CloudWatch, Azure Resource Manager, Kubernetes, MotherDuck, Sentry, Splunk, Dynatrace (settings read-only). [integrations__clickhouse.md] [integrations__cloudwatch.md] [integrations__azure-resource-manager.md] [integrations__kubernetes.md] [integrations__motherduck.md] [integrations__sentry.md] [integrations__splunk.md] [integrations__dynatrace.md]
