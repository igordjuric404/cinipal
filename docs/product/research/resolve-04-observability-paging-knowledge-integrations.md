# Resolve AI: observability, paging, ticketing, knowledge and feature-flag integrations

Research group R4. Source: 39 downloaded pages from the Resolve AI docs site, all read in full, one file per integration. `splunk.md` is an index page for three Splunk products. `alert-webhooks.md` and `alertmanager-webhooks.md` cover generic webhook ingestion. Every fact is followed by its source file in brackets. Nothing is filled in from general knowledge. Where the source is silent, the block says "not stated".

Conventions used in every block:
- **Purpose**: what Resolve does with the integration.
- **Data read**: read tools, using the names in the source tables.
- **Write actions**: write tools, if any.
- **Auth and scopes**: credential type and exact scope or role names.
- **Setup steps**: UI path, in order.
- **Config fields**: Resolve UI or Satellite fields.
- **Alert ingestion**: whether and how alerts arrive.
- **Cloud vs Satellite**: which deployment modes the source describes.
- **Limits and caveats**.

Terminology used by the source:
- **Resolve UI** (cloud): the integration page at `agent.resolve.ai/integrations/<name>/connect`.
- **Satellite**: the in-network component, installed by Helm (`oci://registry-1.docker.io/resolveaihq/satellite-chart`), configured through `resolve-values.yaml`.
- **Read tools / Write tools**: accordions on each integration page. Write tools are gated by Tool permissions, documented on a page not in this input [tool-permissions.md, cited from many files].
- **Primary On-Call**: Resolve is paged first on a team's chosen routes, investigates, and then closes or escalates the page [datadog.md, pagerduty.md, splunk-on-call.md, incident-io.md, rootly.md].

---

## 0. Cross-cutting model

### 0.1 Deployment modes

- Most integrations offer two modes: **Resolve UI (Cloud)** and **Satellite**. Satellite is for systems reachable only from inside the customer network, and it keeps the credential in-network [datadog.md, humio.md, logicmonitor.md, logzilla.md, wavefront.md, backstage.md].
- Satellite configuration pattern shared by most pages [datadog.md, dynatrace.md, chronosphere.md, humio.md, logz-io.md, logzilla.md, solarwinds.md, wavefront.md, backstage.md, opensearch.md, kloudfuse.md, splunk-enterprise.md]:
  1. `kubectl apply` a Kubernetes `Secret` (`type: Opaque`, values under `stringData`).
  2. Add an entry under `integrations:` in `resolve-values.yaml` with `type`, `create: true`, `secretName`, and `connection`.
  3. Run `helm upgrade --install ... --values resolve-values.yaml`.
  4. Resolve auto-creates the integration instance and it is checked on the integrations page.
- Pages that say "Satellite-only" (no Cloud path described): OpenSearch [opensearch.md], Kloudfuse [kloudfuse.md], Splunk Enterprise (prerequisite; no Cloud steps) [splunk-enterprise.md].
- Pages that are "Cloud only" (no Satellite section): Honeycomb [honeycomb.md], Sentry [sentry.md], New Relic [new-relic.md], LaunchDarkly [launchdarkly.md], Linear [linear.md], Notion [notion.md], Atlassian [atlassian.md], PagerDuty [pagerduty.md], Splunk On-Call [splunk-on-call.md], incident.io [incident-io.md], Rootly [rootly.md], ClickHouse [clickhouse.md], Catchpoint [catchpoint.md], Alert Webhooks [alert-webhooks.md], Alertmanager [alertmanager-webhooks.md].
- Pages that point to a separate on-prem guide not in this input: Grafana (self-hosted) [grafana.md], Elasticsearch (self-hosted) [elasticsearch.md].

### 0.2 Satellite values keys and secret key names

| Integration | Values key (`integrations.<key>`) | `type` | Secret key(s) | Source |
|---|---|---|---|---|
| Datadog | `datadogOnPrem` | `datadog` | `apiKey`, `appKey` | [datadog.md] |
| Dynatrace | `dynatrace` | `dynatrace` | `apiToken`, `appToken` | [dynatrace.md] |
| Splunk Observability | `splunkObservability` | `splunkObservability` | `token` | [splunk-observability.md] |
| Splunk Enterprise | `splunkIntegration` | `splunk` | `token` | [splunk-enterprise.md] |
| Chronosphere | `chronosphereOnPrem` | `chronosphere` | `token` | [chronosphere.md] |
| Wavefront | `wavefrontIntegration` | `wavefront` | `token` | [wavefront.md] |
| Scalyr | `scalyrOnPrem` | `scalyr` | `token` | [scalyr.md] |
| Logz.io | `logzioIntegration` | `logzio` | `apiToken` | [logz-io.md] |
| LogZilla | `logzillaIntegration` | `logzilla` | `apiToken` | [logzilla.md] |
| Humio | `humioIntegration` | `humio` | `token` | [humio.md] |
| Sumo Logic | `sumologicOnPrem` | `sumologic` | `accessId`, `accessKey` | [sumologic.md] |
| Kloudfuse | `kloudfuseIntegration` | `kloudfuse` | `username`, `password` | [kloudfuse.md] |
| OpenSearch | `opensearchIntegration` | `opensearch` | `token` (bearer) or `username`, `password` (basic) | [opensearch.md] |
| VictoriaMetrics/VictoriaLogs | `victoriaMetricsIntegration` | `prometheus` | `token` (Enterprise only) | [victorialogs.md] |
| SolarWinds DPM | `solarwindsIntegration` | `solarwinds` | `token` | [solarwinds.md] |
| ServiceNow | `serviceNow` | `serviceNow` | `clientId`, `clientSecret` | [servicenow.md] |
| Snowflake | `snowflakeIntegration` | `snowflake` | none; `privateKey` is inline in `connection` | [snowflake.md] |
| LogicMonitor | `logicmonitor-main` (example key) | `logicMonitor` | `accessId`, `accessKey` or `apiToken`; optional `requestHeadersOverrides` | [logicmonitor.md] |
| Cribl Search | `cribl-search-main` (example key) | `criblSearch` | `clientSecret` | [cribl-search.md] |
| Backstage | `backstageIntegration` | `backstage` | `token` | [backstage.md] |
| Glean (MCP) | `glean` (example key) | `mcpIntegration` | `token` under `secret:` | [glean.md] |

Satellite `connection` fields by integration are listed in each block.

### 0.3 Primary On-Call (common model)

Five integrations offer Primary On-Call: Datadog [datadog.md], PagerDuty [pagerduty.md], Splunk On-Call [splunk-on-call.md], incident.io [incident-io.md], Rootly [rootly.md]. Common steps and terms in their guides:

- Page routing is set per **alert filter**. The filter is set to one of **Handle pages**, **Investigate**, or **Off**. The change is applied with **Review and apply** and confirmed with a button named for the choice (for example **Confirm and enable Handle pages** on Datadog and Rootly) [datadog.md, rootly.md].
- **Fallback timeout**: if Resolve does not act within the timeout, the existing escalation continues and pages the on-call engineer as usual. Each vendor implements it differently (see each block) [datadog.md, pagerduty.md, splunk-on-call.md, incident-io.md, rootly.md].
- **Take Resolve off the pager**: set the filter back to **Investigate** or **Off** and click **Review and apply**. Resolve removes its routing rules or paths; the escalation policy it created is left in place or deleted depending on vendor [datadog.md, pagerduty.md, splunk-on-call.md, incident-io.md, rootly.md].
- **Terraform**: each guide warns that Terraform-managed routing will be overwritten at the next apply unless the same change is made in Terraform [datadog.md, pagerduty.md, splunk-on-call.md, incident-io.md, rootly.md].
- **Admin rights**: the setup needs an org admin in Resolve, or a team admin for the team being set up [datadog.md, pagerduty.md, splunk-on-call.md, incident-io.md, rootly.md].
- **Dedicated paging user**: each vendor requires a dedicated user for Resolve, not a person's account. Splunk On-Call and Rootly share one user across all teams on a connection [pagerduty.md, splunk-on-call.md, incident-io.md, rootly.md, datadog.md].

### 0.4 Alert webhook pattern (common)

- Setup in Resolve: integration page > **Edit** > **Webhooks** > **+** creates a named webhook token. Auto-generated instructions show the endpoint and token. Finish the instructions before closing, or the webhook must be recreated [grafana.md, sentry.md, splunk-enterprise.md, new-relic.md, chronosphere.md, datadog.md, alert-webhooks.md].
- Authentication for generic webhooks: `Authorization: Bearer <ingestToken>` header, or `url?token=<ingestToken>` query parameter [alert-webhooks.md].
- Generic webhooks use a template. See the block for **Alert Webhooks** in section 2.1.

### 0.5 Read vs write tool model (MCP and API)

- Resolve checks each MCP tool as read or write when it connects, and checks again when the vendor changes the tool. Results are shown under **Tool permissions** on the integration page. This applies to Glean, Linear, Notion, Atlassian, incident.io [glean.md, linear.md, notion.md, atlassian.md, incident-io.md].
- Write tools are governed by Tool permissions, documented on a page that is not in this input [tool-permissions.md]. Where a block gives a default for a write tool, the source states it.
- Write tools under LaunchDarkly cannot be set to **Always allow**; each action needs approval in Resolve [launchdarkly.md].

### 0.6 Helm command variants (documentation inconsistency)

Most Satellite pages use `helm upgrade --install resolve-satellite oci://... --values resolve-values.yaml`. Five pages use `helm upgrade --install oci://... --version <LatestChart> --values resolve-values.yaml --set image.tag=<LatestImage>` with no release name: Kloudfuse [kloudfuse.md], OpenSearch [opensearch.md], Scalyr [scalyr.md], Splunk Enterprise [splunk-enterprise.md], VictoriaLogs [victorialogs.md]. These pages also point to the Docker Hub tags for chart and image versions [opensearch.md, kloudfuse.md].

---

## 1. Metrics, traces and full-stack observability

### 1.1 Full-stack observability platforms

#### 1.1.1 Datadog

- **Purpose**: ingest metrics, logs, dashboards and traces for alert investigations. Can change monitor thresholds. Can page through Datadog On-Call (Primary On-Call) and receive alerts from Datadog monitors via a webhook [datadog.md].
- **Data read** (Read tools) [datadog.md]:
  - Query metrics, logs, spans and traces.
  - List metric names and tags, log facet values, and span attributes.
  - Search and get monitors, get a monitor's recent firing history, list active downtimes.
  - Read dashboards, notebooks, SLOs, events, and incidents.
  - Search and aggregate RUM events.
  - Search and aggregate CI pipeline and test events.
  - List synthetic tests; get a test's steps and run results.
  - Query Database Monitoring and Continuous Profiling data.
  - List teams and their members, links, and owned resources.
  - Get custom metrics usage, tag cardinality, and Metrics without Limits configuration; estimate the effect of changing it.
- **Write actions** [datadog.md]:
  - Change a monitor's threshold (Write tools; requires `monitors_write`).
  - Primary On-Call also tags monitors selected for routing, and writes routing and escalation configuration in Datadog On-Call (requires `monitors_write` and the On-Call write scopes below).
- **Auth and scopes** [datadog.md]:
  - Two keys: an **API Key** and an **App Key**, created at the Datadog org settings pages. Name them `resolve`.
  - App Key minimum scopes (if granular App Key scopes are used):
    - APM: `apm_api_catalog_read`, `apm_pipelines_read`, `apm_read`, `apm_service_catalog_read`
    - Dashboards: `dashboards_read`
    - Events: `events_read`
    - Logs: `logs_read_data`, `logs_read_index_data`
    - Metrics: `metrics_read`, `timeseries_query`
    - Monitors: `monitors_read`, `monitors_downtime`; add `monitors_write` for write tools
    - Notebooks: `notebooks_read`
    - RUM: `rum_apps_read`
    - SLOs: `slos_read`
    - Teams: `teams_read`
    - Usage: `usage_read`
  - Service accounts are supported: create a service account with a role that has the scopes above, then create an App Key for it [datadog.md].
  - Primary On-Call adds these App Key scopes: `on_call_read`, `user_access_read`, `on_call_respond`, `on_call_write`, `workflows_read`, `workflows_write`, `monitors_write`. `org_app_keys_read` is recommended. **Actions API Access** must be enabled on the App Key [datadog.md].
- **Setup steps** (Resolve UI) [datadog.md]:
  1. Open the Datadog integration in Resolve, click **Add Connection**.
  2. Enter a name (for example `Datadog-Main`).
  3. Leave **Environments** blank for all environments, or list ones matching the Satellite config.
  4. Paste the API Key and App Key.
  5. Enter the site domain (for example `datadoghq.com`).
  6. (Optional) enable Sensitive Data Redaction.
  7. Turn on **Service Map Enabled**.
  8. Click **Save**.
- **Config fields** [datadog.md]:

  | Field | Notes |
  |---|---|
  | Name | Free text. |
  | Environments | Blank = all environments. |
  | API Key | From Datadog org settings. |
  | App Key | From Datadog application keys. |
  | Site domain | Example `datadoghq.com`. |
  | Sensitive Data Redaction | Optional toggle. |
  | Service Map Enabled | Toggle. |

- **Satellite** [datadog.md]: secret keys `apiKey`, `appKey`. Values: `integrations.datadogOnPrem` with `type: "datadog"`, `create: true`, `connection.site: datadoghq.com`, `connection.serviceMapEnabled: true`, and optional `connection.redactionConfig.enabled: true`.
- **Alert ingestion** [datadog.md]:
  1. Integration > **Edit** > **Webhooks** > `+`; name the token **Monitors**; save.
  2. In Datadog, go to the Webhooks integration, click **+ New**, copy the fields from Resolve, save.
  3. For each monitor, under **Configure notifications & automations**, add `@webhook-resolveai`.
  - Terraform users add `@webhook-resolveai` to each monitor's **Message** field instead.
- **Primary On-Call** (see 3.1.1).
- **Cloud vs Satellite**: both [datadog.md].
- **Limits and caveats** [datadog.md]:
  - Service Map default value not stated.
  - Monitor write tools require the `monitors_write` scope; without it only reads are available.

#### 1.1.2 Grafana (Grafana Cloud, Grafana IRM, webhooks)

- **Purpose**: read dashboards, data sources, alert rules and Grafana IRM schedules from Grafana Cloud. Change alert rule thresholds. Page people in Grafana IRM [grafana.md].
- **Data read** [grafana.md]:
  - Search dashboards and read their panels and queries.
  - List data sources and query metrics, logs, SQL, and Zabbix data sources.
  - Get an alert rule and its firing history.
  - List Grafana IRM alert groups, teams, users, schedules, and shifts; get who is on call.
  - Get Adaptive Metrics rules and active series totals.
  - Read annotations as change events, such as deployments and configuration changes.
- **Write actions** [grafana.md]:
  - Change an alert rule's threshold.
  - Page someone in Grafana IRM; acknowledge a page; add a note to a page; escalate a page; resolve a page.
- **Auth and scopes** [grafana.md]:
  - Read: a service account token. The Viewer role is enough.
  - Create a service account through the UI or API (`POST /api/serviceaccounts` with `"role":"Viewer"`), then a token (`POST /api/serviceaccounts/<id>/tokens`). The API key is shown once.
  - Grafana Cloud can authenticate with a Bearer token.
  - Write, alert thresholds: on Grafana v11 and later add the `alert.provisioning:write` RBAC permission to the service account. On older versions use the Admin role instead of Viewer.
  - Write, paging in Grafana IRM: create an API key in Grafana IRM for the user Resolve pages as, and paste it into **OnCall bot-user API key** on the integration. Grafana IRM does not accept service account tokens for these actions.
- **Setup steps** [grafana.md]:
  1. Sign in to Resolve and open `agent.resolve.ai/integrations/grafana/connect`.
  2. Click **Add Connection**; enter **Token** and **URL** (the Grafana instance endpoint).
  3. For write tools, add the RBAC permission or API key above.
  4. After a change, check that the integration health check still passes.
- **Config fields** [grafana.md]: Token; URL; OnCall bot-user API key (for paging).
- **Alert ingestion** [grafana.md]: Edit > Webhooks > `+`; name the token; follow the generated instructions. The source says Grafana sends alert events to Resolve via webhook.
- **Cloud vs Satellite** [grafana.md]: Grafana Cloud through the Resolve UI. Self-hosted Grafana requires the Resolve Satellite and the Grafana On-Prem guide. That guide is not in this input.
- **Supported data sources (FAQ)** [grafana.md]: Tempo, Loki, Prometheus, Mimir, Alert Manager, Elasticsearch, ClickHouse, SolarWinds, Pyroscope, and all supported plugins.
- **Limits and caveats** [grafana.md]:
  - The Viewer role is sufficient for read; on older Grafana versions write tools need Admin.
  - Paging needs a separate IRM API key; a service account token is not accepted.

#### 1.1.3 Splunk Observability Cloud

- **Purpose**: ingest metrics, logs, dashboards and traces for incident investigations [splunk-observability.md].
- **Data read** [splunk-observability.md]:
  - Query metrics; list metric names, dimensions, and dimension values.
  - Search spans and get traces.
  - Search dashboards and read their charts, queries, and variables.
  - List detectors and alerts.
- **Write actions**: none listed [splunk-observability.md].
- **Auth and scopes** [splunk-observability.md]:
  - Org Access Token with API permissions. In Splunk Observability: Settings > Access Tokens > Create Token.
  - Name and Scope tab: name `resolve-token`; **API Token with Roles**; token scope `read_only`.
  - Permissions tab: default "Only Admins can read".
  - Expiration: 1 year recommended.
- **Setup steps (Resolve UI)** [splunk-observability.md]:
  1. Open the Splunk Observability integration, click **Add Connection**.
  2. Enter a name (for example `Splunk-Observability-Main`).
  3. Environments: blank for all, or match Satellite config.
  4. Paste the Org Access Token.
  5. Enter the **Realm** (for example `us0`, `us1`, `eu0`). The realm appears in `app.<realm>.signalfx.com`.
  6. (Optional) enable Sensitive Data Redaction.
  7. Turn on **Service Map Enabled**.
  8. Click **Save**.
- **Satellite** [splunk-observability.md]: secret key `token`. Values: `integrations.splunkObservability` with `type: "splunkObservability"`, `connection.realm`, and optional `redactionConfig.enabled`. The Satellite section does not mention Service Map.
- **Alert ingestion**: not described in this source. Detectors and alerts are read-only tools.
- **Cloud vs Satellite**: both [splunk-observability.md].
- **Limits and caveats** [splunk-observability.md]:
  - The intro says the connection ingests logs, but no log search tool is listed.
  - The page's image alt text says "New Relic integration setup in Resolve". This is a copy error in the source, not a product fact.

#### 1.1.4 New Relic

- **Purpose**: investigate with NRQL, entities, issues, change events and dashboards. Receives alerts via webhook [new-relic.md].
- **Data read** [new-relic.md]:
  - Run NRQL queries.
  - List an entity's recent logs.
  - Search entities by tag; get an entity; list its related entities.
  - List open issues; search incidents.
  - List alert policies and conditions.
  - List an entity's error groups from Errors Inbox.
  - List an entity's change events, such as deployments.
  - List dashboards and read their widgets and queries.
  - List synthetic monitors.
  - List entity types.
  - List the accounts the API key can access.
- **Write actions**: none listed [new-relic.md].
- **Auth** [new-relic.md]: a New Relic API key with **Key type** `User`, created at the API Keys admin page, scoped to the chosen Account.
- **Setup steps** [new-relic.md]:
  1. In New Relic, open the API Keys admin page, click **Create a Key**, pick the Account, set Key type `User`, name it `ResolveAI`, copy the key.
  2. In Resolve, open `agent.resolve.ai/integrations/newRelic/connect`, click **Add Connection**.
  3. Fill in Name, API Key, Environment, Account ID(s), and optionally **Advanced > Is EU** for EU data centers.
  4. Save.
- **Config fields** [new-relic.md]: Name; API Key; Environment; Account ID (the source says "Account ID(s)"); Advanced > Is EU.
- **Alert ingestion** [new-relic.md]: Edit > Webhooks > `+`; name the webhook; follow the generated in-app instructions.
- **Cloud vs Satellite**: Cloud only. No Satellite section [new-relic.md].
- **Limits and caveats**: none stated beyond the Is EU flag.

#### 1.1.5 Dynatrace

- **Purpose**: ingest metrics, logs, dashboards and problems for investigations [dynatrace.md].
- **Data read** [dynatrace.md]:
  - Search logs; query log counts and aggregations over time.
  - Query metrics; list metric names and dimensions.
  - Search spans and get traces.
  - List problems.
  - Search dashboards and read their tiles, queries and variables.
  - Run DQL queries.
- **Write actions**: none listed [dynatrace.md].
- **Auth and scopes** [dynatrace.md]: two tokens, because Dynatrace has two APIs.
  - **Access Token** (classic Environment API), Apps > Access Tokens, name `resolve-access-token`: `metrics.read`, `entities.read`, `problems.read`, `events.read`, `settings.read`.
  - **Platform Token** (Grail / Documents API), Account Management > Identity & access management > Platform tokens, name `resolve-platform-token`: `storage:buckets:read`, `storage:bucket-definitions:read`, `storage:logs:read`, `storage:metrics:read`, `storage:spans:read`, `storage:events:read`, `storage:entities:read`, `storage:smartscape:read`, `storage:system:read`, `document:documents:read`.
- **URLs** [dynatrace.md]:
  - `apiUrl` (classic): `https://<tenant-id>.live.dynatrace.com`
  - `appUrl` (platform): `https://<tenant-id>.apps.dynatrace.com`
- **Setup steps (Resolve UI)** [dynatrace.md]:
  1. Open the Dynatrace integration, click **Add Connection**.
  2. Enter a name (for example `Dynatrace-Main`).
  3. Set **Environment** (for example `production`).
  4. Paste the Access token and the Platform token.
  5. Enter API URL and App URL.
  6. (Optional) enable Sensitive Data Redaction.
  7. Click **Save**.
- **Satellite** [dynatrace.md]: secret keys `apiToken` (access token) and `appToken` (platform token). Values: `integrations.dynatrace` with `type: "dynatrace"`, `connection.apiUrl`, `connection.appUrl`, optional `redactionConfig.enabled: true`.
- **What Resolve ingests** [dynatrace.md]:
  - Infrastructure entities: hosts, services, processes, and Smartscape topology used to build the service map.
  - Alert rules: Dynatrace metric events and problem patterns.
  - Problems: open and historical, used as alerts during investigations.
  - Logs: queried on demand via Grail with DQL.
  - Metrics: queried on demand with the Dynatrace Metric Selector language.
  - Dashboards: Platform dashboards (Documents API) loaded for chart context.
- **Alert ingestion**: problems are pulled as alerts. No webhook section [dynatrace.md].
- **Cloud vs Satellite**: both [dynatrace.md].
- **Limits and caveats** [dynatrace.md]:
  - Alert rules are listed under "What Resolve Ingests" but no tool in the Read tools table reads them.
  - Metric Selector is the query language for metrics; logs use DQL.

#### 1.1.6 Honeycomb

- **Purpose**: respond to alerts and import the service map into the Knowledge Graph [honeycomb.md].
- **Data read** [honeycomb.md]:
  - Run queries on a dataset.
  - List datasets and columns; analyze a column's values.
  - List spans; get a trace and a link to it in Honeycomb; get a span's attributes.
  - Run BubbleUp to compare a selection of events with the baseline.
  - Get the service map and a health profile for each service.
  - List and get triggers; list notification recipients.
  - List and get SLOs.
  - List and get boards.
  - List markers, such as deployments.
- **Write actions**: none listed [honeycomb.md].
- **Auth** [honeycomb.md]: a **Configuration Key** (secret only). Classic Ingest Keys do not work. The `key_id` is not required. Each Configuration Key is scoped to one environment. Create it in Manage Environments > the environment > API Keys > Configuration tab > Create Configuration Key.
- **Setup steps** [honeycomb.md]:
  1. Open the Honeycomb integration in Resolve, click **Add Connection**.
  2. Enter a Connection Name (for example `honeycomb-production`).
  3. Enter the Base URL (default `https://api.honeycomb.io`).
  4. Paste the API Key (the Configuration Key).
  5. (Optional) expand **Advanced**: Environments; Service Map toggle; Max Dependencies.
  6. Click **Save** and confirm the status is healthy.
  7. To view the map, open **Knowledge Graph > Application Map** after the next scrape.
- **Config fields** [honeycomb.md]:

  | Field | Default | Range / notes |
  |---|---|---|
  | Connection Name | none | Example `honeycomb-production`. |
  | Base URL | `https://api.honeycomb.io` | |
  | API Key | none | Configuration Key secret. |
  | Environments | blank = all Resolve environments | Advanced. |
  | Service Map | off | Advanced toggle; imports the dependency graph into the Knowledge Graph. |
  | Max Dependencies | 10,000 | 1 to 64,000. Advanced. |

- **Alert ingestion**: not described.
- **Cloud vs Satellite**: Cloud only [honeycomb.md].
- **Limits and caveats**: one environment per connection; create one connection per Honeycomb environment [honeycomb.md].

#### 1.1.7 Chronosphere

- **Purpose**: query metrics, logs, traces, events and dashboards; receive alerts through a notifier [chronosphere.md].
- **Data read** [chronosphere.md]:
  - Query metrics with PromQL; list series, label names, label values, and metric metadata.
  - Search logs; get a log by ID; query log counts over time; list log fields and their values.
  - List traces.
  - List events and the labels you can filter them by.
  - Search dashboards and read their panels and queries.
  - Get metric cardinality by metric and label.
- **Write actions**: none listed [chronosphere.md].
- **Auth** [chronosphere.md]: a Chronosphere **service account** API token. The source recommends a "Read-only" service account for ResolveAI. Service account setup is linked to Chronosphere's docs [chronosphere.md].
- **Setup steps (Resolve UI)** [chronosphere.md]:
  1. Open the Chronosphere integration, click **Add Connection**.
  2. Enter a name (for example `Chronosphere-Main`).
  3. Environments: blank for all, or match Satellite config.
  4. Paste the API token.
  5. Enter the site domain (example `https://myorg.chronosphere.io`).
  6. (Optional) list dashboard slugs to allowlist. Blank = all dashboards accessible.
  7. Click **Save**.
- **Satellite** [chronosphere.md]: secret key `token`. Values: `integrations.chronosphereOnPrem`, `type: "chronosphere"`, `connection.site: <yourcompany.chronosphere.io>`, optional `redactionConfig.enabled`.
- **Alert ingestion** [chronosphere.md]:
  1. Integration > **Edit** > **Webhooks** > `+`; name the webhook.
  2. In Chronosphere, go to Alerts > Notifiers and create a Notifier with the webhook URL from Resolve.
  3. Enable **Notify when Resolved**.
  4. Add the Notifier to the team's **Notification Policy**.
- **Cloud vs Satellite**: both [chronosphere.md].
- **Limits and caveats** [chronosphere.md]:
  - Site format differs between sections: the UI example is `https://myorg.chronosphere.io`, the Satellite example is `<yourcompany.chronosphere.io>` with no scheme.

#### 1.1.8 Wavefront (VMware Aria Operations for Applications)

- **Purpose**: query metrics and read dashboards [wavefront.md].
- **Data read** [wavefront.md]:
  - Query metrics with Wavefront Query Language (WQL).
  - List the metric names that dashboards use, and point tags and their values.
  - Search dashboards by name, description or tag; read their charts and queries.
- **Write actions**: none listed [wavefront.md].
- **Auth** [wavefront.md]: a Wavefront API token, sent as a bearer token.
- **Setup steps (Resolve UI)** [wavefront.md]:
  1. Open the Wavefront integration and select **Cloud**.
  2. Enter Name, Environments, Url (for example `https://yourcompany.wavefront.com`), and Token.
  3. Click **Save**, then **Check Health** (lists dashboards and runs a test metric query).
- **Satellite** [wavefront.md]: secret key `token`; values `integrations.wavefrontIntegration` with `type: "wavefront"` and `connection.url`.
- **Alert ingestion**: not described.
- **Cloud vs Satellite**: both [wavefront.md].

#### 1.1.9 Catchpoint

- **Purpose**: ingest synthetic monitoring data, tests and alerts for investigations [catchpoint.md].
- **Data read** [catchpoint.md]:
  - List synthetic tests.
  - Get a test's run results and errors.
  - Get the details of a test run, including each step of a transaction.
  - List alerts.
  - List favorite charts; read their Apdex, availability and response-time trends.
  - List nodes and their locations.
- **Write actions**: none listed.
- **Auth** [catchpoint.md]: an API key and secret from Settings > API > Create Key.
- **Setup steps** [catchpoint.md]: open the Catchpoint integration, **Add Connection**, enter Connection Name, paste API Key and Secret, optionally set Environments, click **Save**. Confirm the healthy status.
- **Cloud vs Satellite**: Cloud only [catchpoint.md].

#### 1.1.10 Sentry

- **Purpose**: read-only access to Sentry data as evidence during investigations. Receives issue alerts [sentry.md].
- **Data read** [sentry.md]:
  - Search issues and get an issue's details.
  - List an issue's events and get a full event with its stack trace.
  - Query error events and event volume over time.
  - Search spans and get traces.
  - List alert rules.
- **Write actions**: none. The source describes the integration as read-only [sentry.md].
- **Auth and scopes** [sentry.md]: a **Personal Token** with `org:read`, `project:read`, `event:read`, `alerts:read`. Sentry Organization Tokens are not sufficient. Admin permissions are needed in Sentry to create a Personal Token.
- **Setup steps** [sentry.md]:
  1. Open the Sentry integration in Resolve; **Add Connection**.
  2. Enter a name (for example `Sentry-Production`).
  3. Paste the Personal Token.
  4. Enter the Organization Slug.
  5. Enter the Sentry URL.
  6. **Save**.
- **Alert ingestion** [sentry.md]:
  1. In Resolve, open the Sentry integration > **Edit** > **Webhooks** > `+`; save the generated webhook URL.
  2. In Sentry, go to Developer Settings > Custom Integrations > **Create New Integration** > **Internal Integration**.
  3. Name it, enter the Resolve Webhook URL, enable **Alert Rule Action**, leave other fields as default, save.
  4. On each alert rule, **Edit Rule** > Then section > **Send a notification via an integration**, choose the custom integration.
- **Cloud vs Satellite**: Cloud only [sentry.md].

### 1.2 Log and search platforms

#### 1.2.1 Splunk Enterprise

- **Purpose**: query logs and saved searches during investigations. Receives Splunk alerts via webhook [splunk-enterprise.md].
- **Prerequisite**: Resolve Satellite must be installed first to create the Splunk connection [splunk-enterprise.md].
- **Data read** [splunk-enterprise.md]:
  - Run SPL searches.
  - List and run saved searches.
  - List indexes, sourcetypes, sources, hosts, and fields.
  - Get an index's size, retention, and event count.
  - Search dashboards and read their panels and queries.
  - List knowledge objects, such as macros, data models, and lookups.
  - Get the Splunk server's version and deployment details.
- **Write actions**: none listed.
- **Auth** [splunk-enterprise.md]:
  - A dedicated service account role with the **Power** role, plus the `rest_access_server_endpoints` capability (not in Power by default).
  - A REST authentication token (bearer) for that account.
  - GUI: User = service account; **Audience** = a specific identifier, example `resolve-ai-access`.
  - REST: `curl -k -u <user>:<password> -X POST https://<splunk-server>:8089/services/authorization/tokens?output_mode=json --data name=resolve-access-key --data audience=Power`.
  - The bearer token is shown once.
- **Satellite setup** [splunk-enterprise.md]:
  1. Create a secret with key `token`.
  2. Values: `integrations.splunkIntegration`, `type: splunk`, `create: true`, `secretName`, `connection.url`, `connection.mandatoryQueryFields` (example `["index", "splunk_server_group", "sourcetype"]`).
  3. Apply the Helm command (no release name; see 0.6).
  4. Verify on the Splunk integration page: health checks.
- **Alert ingestion** [splunk-enterprise.md]:
  1. In Resolve, open the Splunk integration > **Edit** > **Webhooks** > `+`; save.
  2. In Splunk, add the Resolve webhook URL as a webhook **alert action** on each alert to forward.
  3. Alerts must have **Sharing** set to **App** or **Global**.
  4. Allowlist the Resolve webhook endpoint in Splunk's webhook allowlist.
- **Optional masking** [splunk-enterprise.md]: create `props.conf` in `/opt/splunk/etc/system/local` on the search heads that send alerts, with a `SEDCMD-url` rule that rewrites `https://api.app0.resolve.ai/...` to `XXXX-XXXX-XXXX` for `[source::.../var/log/splunk/splunkd*]`. Restart splunkd (CLI `/opt/splunk/bin/splunk restart`, or Settings > Server Controls > Restart Splunk).
- **Config fields** [splunk-enterprise.md]: `url`, `mandatoryQueryFields`, secret `token`.
- **Cloud vs Satellite**: Satellite is required [splunk-enterprise.md].
- **Limits and caveats** [splunk-enterprise.md]:
  - **Audience** conflict: GUI says to use an identifier such as `resolve-ai-access`, but the REST example uses `audience=Power`. See section 7.
  - `mandatoryQueryFields` forces every Resolve query to include the listed fields.

#### 1.2.2 Elasticsearch (Elastic Cloud)

- **Purpose**: search logs and documents, query metrics, and read APM spans. Cloud integration; self-hosted needs the Satellite [elasticsearch.md].
- **Data read** [elasticsearch.md]:
  - Search logs and other documents with Query DSL or ES|QL.
  - Get a document by ID.
  - Query metrics.
  - Search APM spans, get traces, and aggregate spans over time.
  - List indices; get their mappings and shards.
- **Write actions**: none listed.
- **Auth** [elasticsearch.md]: a **read-only API key**. Create it in Stack Management > API Keys, or by REST (`PUT` to `/_security/api_key` with `{"name":"resolve-ai-api-access"}`). The UI role descriptor:
  - `cluster`: `cluster:monitor/main`, `cluster:monitor/stats`, `cluster:monitor/state`.
  - `indices`: `names: ["*"]`, `privileges: ["read", "view_index_metadata", "monitor"]`.
  - The encoded token is shown once.
- **Setup steps** [elasticsearch.md]: login to Resolve > Elasticsearch Cloud > **Add Connection** > Name, Url (with port), Token (the API key).
- **Config fields** [elasticsearch.md]: Url; Token.
- **Alert ingestion**: not described.
- **Cloud vs Satellite**: Cloud through Resolve UI; self-hosted through Satellite and "Elasticsearch On-Prem" guide not in input [elasticsearch.md].
- **Limits and caveats** [elasticsearch.md]:
  - The REST example uses `curl -k` (skips TLS verification) and its JSON body is missing a closing brace.
  - The section header says "Service Account Token", but the steps create an API key.

#### 1.2.3 OpenSearch (Satellite only)

- **Purpose**: search logs and documents, read OpenTelemetry metrics and trace indices stored by Data Prepper, read dashboards [opensearch.md].
- **Prerequisite**: Resolve Satellite [opensearch.md].
- **Data read** [opensearch.md]:
  - Search logs and other documents with Query DSL.
  - Query OpenTelemetry metrics that Data Prepper stores.
  - Search spans, get traces, and aggregate spans over time, from Data Prepper trace indices.
  - Search dashboards and read their panels and queries.
  - List indices.
  - Get cluster health.
- **Write actions**: none listed.
- **Auth: JWT** [opensearch.md]:
  - OpenSearch 2.11 is the earliest version that supports JWT auth [opensearch.md].
  - Update the domain access policy to allow JWT users.
  - Create keys: `openssl genrsa -out privatekey.pem 2048`, `openssl rsa -in privatekey.pem -pubout -out publickey.pem`.
  - In the OpenSearch Service console, under Domain configuration > JWT authentication and authorization, enable it, and upload or paste the public key.
  - Optional: **Subject key** and **Roles key** (blank uses the defaults).
  - Create the token with a library (Node: `jsonwebtoken`; Python: `pyjwt`). Algorithm `RS256` (OpenSearch supports RS256 or ES256). Payload example: `sub: "opensearch-user"`, `roles: ["all_access"]`. Optional `issuer`.
- **Satellite setup** [opensearch.md]:
  1. Create a secret with top-level key `token` (the JWT).
  2. Values: `integrations.opensearchIntegration`, `type: opensearch`, `create: true`, `secretName`, `connection.url`.
  3. Optional `connection.authType`: `bearer` (default, sends `token`) or `basic` (sends `username` and `password`).
  4. Optional `connection.healthCheckIndex`: an index the health check reads, for users with no cluster permissions.
  5. Install with the Helm command in 0.6.
  6. The integration instance is auto-created. Check it in the integrations page under "Opensearch".
- **Config fields** [opensearch.md]:

  | Field | Default | Notes |
  |---|---|---|
  | `url` | none | OpenSearch endpoint. |
  | `authType` | `bearer` | `bearer` or `basic`. |
  | `healthCheckIndex` | not set | Index for health check. |

- **Alert ingestion**: not described.
- **Cloud vs Satellite**: Satellite only [opensearch.md].
- **Limits and caveats** [opensearch.md]:
  - JWT needs OpenSearch 2.11 or later.
  - The Satellite section calls the value an "API Key" and says it must have `token: 'token-value'`. The steps use a JWT.

#### 1.2.4 Humio (Falcon LogScale)

- **Purpose**: search logs, and read alert rules [humio.md].
- **Data read** [humio.md]:
  - Search logs; query log counts and aggregations over time.
  - List repositories and views.
  - List alert rules.
- **Write actions**: none listed.
- **Auth** [humio.md]: an API token, sent as a bearer token. It needs read access to every repository and view Resolve should search, and to the alerts in those repositories.
- **Cloud setup** [humio.md]:
  1. Open Humio, select **Cloud**.
  2. Enter a Name and Environments.
  3. Enter Url (base URL, for example `https://logs.example.com`) and Token.
  4. Optional **Advanced**: **Search Domain Allow List** (empty = all repositories and views the token can access); **Links Domain Override** (empty = use base URL).
  5. **Save**, then **Check Health** (lists repositories and views, counts alert rules).
- **Satellite setup** [humio.md]: secret key `token`. Values: `integrations.humioIntegration`, `type: humio`, `create: true`, `secretName`, `connection.url`, optional `connection.searchDomainAllowList` (list), optional `connection.linksDomainOverride`.
- **Alert ingestion**: not described beyond reading alert rules.
- **Cloud vs Satellite**: both [humio.md]. Satellite is for instances that are only reachable inside the network.
- **Limits and caveats**: the allow list is the only scoping control in the source.

#### 1.2.5 Logz.io

- **Purpose**: search logs during investigations [logz-io.md].
- **Data read** [logz-io.md]: search logs; query log counts and aggregations over time.
- **Write actions**: none listed.
- **Auth** [logz-io.md]: an API token for the account whose logs Resolve should search. The API URL is region-specific (for example `api.logz.io`, `api-eu.logz.io`).
- **Cloud setup** [logz-io.md]:
  1. Open Logz.io, select **Cloud**.
  2. Enter Name and Environments.
  3. Enter **Url** (API URL; if it has no scheme, `https://` is used) and **Api Token**.
  4. **Save**, then **Check Health** (confirms the token and searches the last 10 minutes of logs).
- **Satellite setup** [logz-io.md]: secret key `apiToken`. Values: `integrations.logzioIntegration`, `type: logzio`, `create: true`, `secretName`, `connection.url`.
- **Alert ingestion**: not described.
- **Cloud vs Satellite**: both [logz-io.md].

#### 1.2.6 LogZilla

- **Purpose**: search log events, including syslog, during investigations [logzilla.md].
- **Data read** [logzilla.md]: search log events by message text, host, program, severity, or facility.
- **Write actions**: none.
- **Auth** [logzilla.md]: a **user-level API token**. Create in LogZilla Cloud at Settings > Auth Tokens, or on self-hosted with `logzilla authtoken create -U <user>`. Tokens starting with `ingest-` cannot search; Resolve rejects them.
- **Cloud setup** [logzilla.md]: open LogZilla, select **Cloud**; Name and Environments; Base Url (for example `https://acme.logzilla.cloud`) and Api Token; **Save**; **Check Health** (searches the last 10 minutes of events).
- **Satellite setup** [logzilla.md]: secret key `apiToken`. Values: `integrations.logzillaIntegration`, `type: logzilla`, `create: true`, `secretName`, `connection.baseUrl`.
- **Alert ingestion**: not described.
- **Cloud vs Satellite**: both [logzilla.md].
- **Limits and caveats**: use `https://` where possible, because the token is sent with every request [logzilla.md].

#### 1.2.7 Scalyr

- **Purpose**: log integration [scalyr.md].
- **Data read**: no tool table in the source [scalyr.md].
- **Write actions**: none listed.
- **Auth** [scalyr.md]: a Scalyr API key from `app.scalyr.com/help/api-keys`. The API token needs **Log Read Access**.
- **Cloud setup** [scalyr.md]: Integrations > Scalyr > **Add Connection**; Name; Environments (one per row, matching the Satellite install); API key; optional **sensitive data redaction**; **Save**.
- **Satellite setup** [scalyr.md]: secret key `token`. Values: `integrations.scalyrOnPrem`, `type: "scalyr"`, `create: true`, `secretName`. Optional `connection.redactionConfig.enabled: true`. Helm command in 0.6 form (no release name).
- **Alert ingestion**: not described.
- **Cloud vs Satellite**: both [scalyr.md].

#### 1.2.8 Sumo Logic

- **Purpose**: search logs; list source categories and fields [sumologic.md].
- **Data read** [sumologic.md]: search logs; query log counts and aggregations over time; list source categories and log fields.
- **Write actions**: none.
- **Auth and scopes** [sumologic.md]: Access ID and Access Key. The token needs **Run Log Search**, **Run Metric Search**, **View Monitors**.
- **Cloud setup** [sumologic.md]: Integrations > Sumologic > **Add Connection**; Name; Environments (one per row); API Endpoint from the dropdown; Access ID; Access Key; **Save**. Endpoint list: linked from the source's Sumo help page.
- **Satellite setup** (private network) [sumologic.md]:
  1. Secret with `accessId` and `accessKey`.
  2. Values: `integrations.sumologicOnPrem`, `type: sumologic`, `create: true`, `secretName`, `connection.url` (example `https://api.us2.sumologic.com`).
  3. Apply the Helm command (release name `resolve-satellite`).
  4. Verify on the Sumo Logic integration page.
- **Alert ingestion**: not described.
- **Cloud vs Satellite**: both [sumologic.md].
- **Limits and caveats**: the token is granted **View Monitors**, but no monitor read tool is listed [sumologic.md].

#### 1.2.9 VictoriaLogs (titled VictoriaLogs, text refers to VictoriaMetrics)

- **Purpose**: query logs [victorialogs.md].
- **Data read** [victorialogs.md]: search logs; query log counts and aggregations over time.
- **Write actions**: none.
- **Auth** [victorialogs.md]: a read-only API key from VictoriaMetrics, set in the UI as **Advanced Settings > Auth Type** `bearer` and **Token**. For VictoriaMetrics Enterprise, a Satellite secret with key `token`.
- **Cloud setup** [victorialogs.md]:
  1. Open the integrations page; **Add Connection**.
  2. Name (for example `Production VictoriaLogs`).
  3. Pick Environments.
  4. Enter the URL for the VictoriaMetrics instance.
  5. Optional **Advanced Settings** for auth.
  6. Click **Save**.
- **Satellite setup** [victorialogs.md]: `integrations.victoriaMetricsIntegration`, `type: prometheus`, `create: true`, `connection.url`. The Satellite entry uses `type: prometheus`.
- **Alert ingestion**: not described.
- **Cloud vs Satellite**: both [victorialogs.md].
- **Limits and caveats**: see section 7 for the naming inconsistency.

#### 1.2.10 Cribl Search

- **Purpose**: read-only access to data in a Cribl.Cloud workspace, including Cribl Lake, object stores and other datasets [cribl-search.md].
- **Data read** [cribl-search.md]: run Cribl Search queries; list datasets; list saved searches.
- **Write actions**: none.
- **Auth** [cribl-search.md]: a Cribl.Cloud API Credential (Client ID and Client Secret). Created by an Owner or Admin.
  - Read-only setup: set **Organization Permissions** to **User**; under **Workspace Access**, give the workspace **Member** permission with the **User** Cribl Search permission.
  - Per-credential permissions need a plan that includes Organization Permissions. Without it, every API Credential has Admin access.
- **Workspace and org ID** [cribl-search.md]: from the workspace URL `https://<workspace>-<organization>.cribl.cloud`.
- **Cloud setup** [cribl-search.md]: Integrations > **Cribl Search** > **Add Connection**; Name; Environments; Workspace name; Organization ID; Client ID; Client secret; **Save**; **Check Health** (requests a token and lists search jobs).
- **Satellite setup** [cribl-search.md]: Satellite v1.1.62 or later. Secret key `clientSecret`. Values: `integrations.cribl-search-main`, `type: criblSearch`, `create: true`, `secretName`, `connection.workspaceName`, `connection.organizationId`, `connection.clientId`.
- **Alert ingestion**: not described.
- **Cloud vs Satellite**: both [cribl-search.md].

### 1.3 SQL, warehouse and database data

#### 1.3.1 ClickHouse

- **Purpose**: query ClickHouse for metrics, logs and database data [clickhouse.md].
- **Data read** [clickhouse.md]: run SQL queries; list databases and tables.
- **Write actions**: none.
- **Auth** [clickhouse.md]: a read-only user with `SELECT` on the databases Resolve should query. Recommended: the `readonly` settings profile (link in source).
- **Ports** [clickhouse.md]: ClickHouse Cloud on `8443` (HTTPS). Self-hosted on `8443` (HTTPS) or `8123` (HTTP).
- **Cloud setup** [clickhouse.md]: ClickHouse Integration > **Add Connection**; Name; Environments; URL with port (`https://<host>.clickhouse.cloud:8443`); Username; Password; **Save**.
- **Verify failures** [clickhouse.md]: check Network (reachable from Resolve cloud or Satellite), Credentials (test with `clickhouse-client` or `curl`), Permissions (`SELECT` on target databases).
- **Satellite**: no Satellite setup described; the Verify section refers to the Satellite for on-prem deployments [clickhouse.md].
- **Alert ingestion**: not described.

#### 1.3.2 Snowflake

- **Purpose**: query warehouses for database and log data during investigations and chats [snowflake.md].
- **Data read** [snowflake.md]: run SQL queries; list tables and views, get a table's columns and size; check the status of queries Resolve has run.
- **Write actions**: none listed.
- **Auth** [snowflake.md]: **key-pair (RSA) authentication only**. Password, OAuth and API-key are not supported.
- **Setup steps** [snowflake.md]:
  1. Generate an RSA key pair:
     - Unencrypted: `openssl genrsa 2048 | openssl pkcs8 -topk8 -inform PEM -out rsa_key.p8 -nocrypt` then `openssl rsa -in rsa_key.p8 -pubout -out rsa_key.pub`.
     - Encrypted: drop `-nocrypt`, add `-v2 aes-256-cbc`.
  2. Create the user and register the key:
     - `CREATE USER RESOLVEAI TYPE = SERVICE;`
     - `ALTER USER RESOLVEAI SET RSA_PUBLIC_KEY = '<public key body, without BEGIN/END lines>';`
  3. Confirm `LOGIN_NAME` with `DESCRIBE USER <user>`. It must match the username entered in Resolve, or the login fails with `JWT token is invalid`.
  4. Copy `RSA_PUBLIC_KEY_FP` (`SHA256:...`) verbatim from `DESCRIBE USER RESOLVEAI`.
  5. Grant the role access: `GRANT USAGE ON WAREHOUSE <warehouse> TO ROLE <role>;`, `GRANT USAGE ON DATABASE <database> TO ROLE <role>;`, `GRANT USAGE ON ALL SCHEMAS IN DATABASE <database> TO ROLE <role>;`, `GRANT SELECT ON ALL TABLES IN DATABASE <database> TO ROLE <role>;`.
  6. If a network policy is set, allow ResolveAI's cloud or the Satellite's egress IP.
- **Connection fields** [snowflake.md]:

  | Field | Required | Description |
  |---|---|---|
  | `organizationName` | Yes | Snowflake organization name. |
  | `accountName` | Yes | Snowflake account name. |
  | `url` | Yes | e.g. `https://xy12345.us-east-1.snowflakecomputing.com`. |
  | `username` | Yes | Must match `LOGIN_NAME`. |
  | `privateKey` | Yes | Base64 body only, with the BEGIN/END lines stripped. |
  | `publicKeyFingerprint` | Yes | `SHA256:...` from `RSA_PUBLIC_KEY_FP`. |
  | `warehouse` | Yes | Warehouse used to run queries. |
  | `privateKeyPassphrase` | No | Only for encrypted keys. |
  | `databases` | No | Databases for general database queries. |
  | `logDatabases` | No | Databases that hold log data. |

- **Cloud setup** [snowflake.md]: Snowflake Integration > **Add Connection**; Name; Environments; fields above; **Save**. After saving, the private key displays as `***`, which is UI masking.
- **Satellite setup** [snowflake.md]: values `integrations.snowflakeIntegration`, `type: snowflake`, `connection` with the fields above. The source example places `privateKey` inline in the values file. It then recommends mounting the key from a Kubernetes secret. Apply and restart the Satellite.
- **Verify**: a green status means Resolve can authenticate and run test queries [snowflake.md].
- **Troubleshooting** [snowflake.md]:

  | Symptom | Cause | Fix |
  |---|---|---|
  | Health check fails, no login attempts in Snowflake | Key cannot be parsed | Re-paste `privateKey` as the base64 body only, without header and line breaks. |
  | `401` with `JWT token is invalid` (code `390144`) | `username` does not match `LOGIN_NAME`, or fingerprint mismatch | Match `LOGIN_NAME` and `RSA_PUBLIC_KEY_FP`; after a rename, re-run `ALTER USER ... SET RSA_PUBLIC_KEY`. |
  | Connects, but only `SNOWFLAKE` and `SNOWFLAKE_SAMPLE_DATA` visible | Role has no grants on your databases | Grant `USAGE`/`SELECT`; verify with `SHOW GRANTS TO ROLE <role>`. |
  | Connection times out | Network policy blocks Resolve | Allow ResolveAI cloud or Satellite egress IP. |

- **Cloud vs Satellite**: both [snowflake.md].

### 1.4 Infrastructure, database and synthetic monitoring

#### 1.4.1 LogicMonitor

- **Purpose**: read-only access to alerts, devices and datasource data for investigations. Uses the LogicMonitor REST API v3 [logicmonitor.md].
- **Data read** [logicmonitor.md]:
  - List and get alerts.
  - Search devices; list a device's datasources and their instances.
  - Read the datapoints collected for a datasource instance.
- **Write actions**: none (read-only) [logicmonitor.md].
- **Auth** [logicmonitor.md]:
  - Create an API-only user with a role that has **View** on **Resources** and **Alerts** (the built-in `readonly` role also works).
  - Create an API token for that user: **LMv1** (Access ID and Access Key, key shown once) or **Bearer** (one token).
  - Tokens from users with the built-in **Administrator** role are rejected.
  - Requires permission to add users and roles, and **Allow Creation of API Tokens**.
- **Setup steps (Resolve UI)** [logicmonitor.md]:
  1. Integrations > LogicMonitor > **Add Connection**; name (for example `LogicMonitor Prod`); list environments.
  2. Company: the `<company>` in `https://<company>.logicmonitor.com`.
  3. Auth mode: `lmv1` or `bearer`.
  4. Access ID and Access key, or API token.
  5. Optional gateway: Base URL (replaces `https://<company>.logicmonitor.com/santaba/rest`); Request headers overrides (JSON, for example `{"X-Api-Key": "<key>"}`); auth mode `gateway` (the gateway authenticates to LogicMonitor itself and Resolve sends only those headers).
  6. **Save**, then **Check Health**.
- **Satellite setup** [logicmonitor.md]:
  - Requires Satellite; LMv1 tokens need Satellite **v1.1.59** or later. Bearer works on any version.
  - Secret keys: `accessId`, `accessKey` (LMv1), or `apiToken` (Bearer), optional `requestHeadersOverrides`.
  - Values: `integrations.logicmonitor-main`, `type: logicMonitor`, `create: true`, `secretName`, `connection.company`, `connection.authMode` (`lmv1`, `bearer`, or `gateway`), optional `connection.baseUrl`.
- **Alert ingestion**: the alerts are read through the API, not pushed [logicmonitor.md].
- **Cloud vs Satellite**: both [logicmonitor.md].

#### 1.4.2 SolarWinds Database Performance Monitor (DPM)

- **Purpose**: read database health, query performance, metrics, events and alert configuration [solarwinds.md].
- **Data read**: the source has no tool table. Its intro names database health, query performance, metrics, events and alert configuration [solarwinds.md].
- **Write actions**: none listed.
- **Auth** [solarwinds.md]: a DPM API token from **Settings** > **API Tokens**. Give it the **Read-Only (with samples)** role. A plain **Read Only** token works for everything except query samples.
- **Setup steps (Resolve UI)** [solarwinds.md]:
  1. Open SolarWinds DPM, select **Cloud**.
  2. Enter Name, Environments, Token; under **Advanced**, Url (default `https://app.vividcortex.com`).
  3. **Save**, then **Check Health** (calls the API, queries metrics, confirms the token can read samples).
- **Satellite setup** [solarwinds.md]: secret key `token`; values `integrations.solarwindsIntegration`, `type: solarwinds`, `connection.url: "https://app.vividcortex.com"`.
- **Alert ingestion**: not described.
- **Cloud vs Satellite**: both [solarwinds.md].

#### 1.4.3 Kloudfuse (Satellite only)

- **Purpose**: read dashboards and alert silences [kloudfuse.md].
- **Prerequisite**: Resolve Satellite [kloudfuse.md].
- **Data read** [kloudfuse.md]: search dashboards and read their panels and queries; list alert silences.
- **Write actions**: none listed.
- **Auth** [kloudfuse.md]: Kloudfuse user credentials, stored in a secret with keys `username` and `password`.
- **Satellite setup** [kloudfuse.md]: values `integrations.kloudfuseIntegration`, `type: kloudfuse`, `create: true`, `secretName`, `connection.url`. Helm command per 0.6. The integration is auto-created.
- **Cloud vs Satellite**: Satellite only [kloudfuse.md].
- **Limits and caveats**: the secret text says the key must be "the top-level key token: 'username' and 'password'". The example uses `username` and `password`, so the word `token` is a source error. See section 7.

---

## 2. Alert ingestion (generic)

### 2.1 Alert Webhooks (generic)

- **Purpose**: transform any webhook payload into an alert event, for monitors without a first-class integration [alert-webhooks.md].
- **Prerequisite**: admin access to Resolve's Integrations page [alert-webhooks.md].
- **Setup steps** [alert-webhooks.md]:
  1. Integrations page > **Alert Webhook** > **Add Connection**.
  2. Enter a Name; **Save**; reopen the instance by clicking its name.
  3. **Edit** > **Webhooks** > `+`. The UI shows the endpoint URL and token. Finish the instructions before closing.
  4. Configure the monitoring system to `POST` to the endpoint, with either header `Authorization: Bearer <yourIngestToken>` or query parameter `url?token=<yourIngestToken>`.
  5. Switch **Enable Integration** on. Manage tokens from the post-setup view.
- **Template** (LiquidJS with custom filters) [alert-webhooks.md]:
  - The template must output valid JSON matching the AlertEvent schema.
  - Required fields: `id`, `time` (ISO8601), `action` (`fire`, `warn`, or `resolve`).
  - Optional fields used in examples: `name`, `summary`, `description`, `sourceUrl`, `labels`, `isHighPriority`, `threshold`, `metadata`, `attribution` (`entityKey`, `confidence`).
  - Template context: `webhook` (payload) and `now` (ISO8601 current time).
  - Custom filters:
    - Type conversion: `to_number` (defaults to 0 for invalid), `to_boolean` (`true` or `1` is true), `iso8601` (falls back to current time).
    - Data processing: `regex_extract`, `json`, `default`, `hash` (consistent hash for IDs), `date` (supports `now`).
    - `truncate` appears in an example.
  - Loops and conditionals (`{% if %}`, `{% case %}`, `{% for %}`) are supported in examples. The source warns: avoid loops if possible, "as templates with loops cannot be health checked" [alert-webhooks.md].
- **Troubleshooting** [alert-webhooks.md]:
  - "Missing required field": `id`, `time` and `action` must be in the output.
  - Invalid JSON output.
  - Type conversion errors.
  - Template rendering timeouts: simplify or reduce payload size.
  - Validation tool and sample-payload testing are marked "Coming Soon"; use health-check results for validation errors.
- **Supported actions**: `fire` (triggered/active), `warn` (warning state), `resolve` (cleared) [alert-webhooks.md].
- **Cloud vs Satellite**: not stated.
- **Template generator**: the source includes a prompt for generating templates with an LLM. Its "Template Generation Assistant" section is a usage aid, not a product feature [alert-webhooks.md].

### 2.2 Alertmanager (Prometheus Alertmanager)

- **Purpose**: receive Prometheus Alertmanager alerts [alertmanager-webhooks.md].
- **Setup** [alertmanager-webhooks.md]: open the Alert Manager integration, **Edit** > **Webhooks** > `+` > **Save**. Copy the generated instructions into the Alertmanager receiver configuration.
- **Data read / write**: none.
- **Cloud vs Satellite**: not stated.
- **Limits and caveats**: the page has no field list; the receiver configuration is in the generated instructions, which the source does not reproduce.

### 2.3 Splunk alert webhooks

See 1.2.1 (Splunk Enterprise), "Alert ingestion".

### 2.4 Vendor-specific alert webhooks (summary)

| Vendor | Setup | Source |
|---|---|---|
| Datadog | Webhook token "Monitors"; `@webhook-resolveai` on each monitor. | [datadog.md] |
| Grafana | Webhook token; generated instructions. | [grafana.md] |
| New Relic | Webhook token; generated instructions. | [new-relic.md] |
| Sentry | Webhook URL; Internal Integration with Alert Rule Action; add to each alert rule. | [sentry.md] |
| Chronosphere | Webhook token; Notifier with Notify when Resolved; add to Notification Policy. | [chronosphere.md] |
| Splunk Enterprise | Webhook token; alert action; Sharing App or Global; allowlist. | [splunk-enterprise.md] |
| PagerDuty | Generic Webhooks (v3); `incident.triggered` and `incident.resolved`; Authorization header. | [pagerduty.md] |
| Rootly | Webhook with `alert.created` and `alert.updated`; signing secret. | [rootly.md] |
| incident.io | Outgoing webhook; `public_escalation.escalation_created_v1`, `public_escalation.escalation_status_updated_v1`; `whsec_` secret. | [incident-io.md] |
| Splunk On-Call | Webhook named `resolveai`; Auth Code required. | [splunk-on-call.md] |
| Dynatrace | No webhook; problems are pulled. | [dynatrace.md] |
| Splunk Observability | No webhook section. | [splunk-observability.md] |
| Alertmanager | Webhook token; generated receiver instructions. | [alertmanager-webhooks.md] |

---

## 3. Paging and on-call

### 3.1 Primary On-Call integrations

#### 3.1.1 Datadog On-Call

- **Purpose**: Resolve is paged first through Datadog On-Call on the teams and alerts a team chooses. It investigates and then closes the page or escalates it to the on-call engineer [datadog.md].
- **Prerequisites** [datadog.md]:
  - Datadog On-Call set up for each team, with routing rules or a default escalation policy.
  - Permission to invite a user in Datadog.
  - **Actions API Access** enabled on the App Key.
  - Admin access in Resolve.
- **Permissions (App Key scopes)** [datadog.md]:

  | Scope | Why |
  |---|---|
  | `on_call_read` | Read escalation policies and team routing rules. |
  | `user_access_read` | List users to pick the Datadog user Resolve is paged as. |
  | `on_call_respond` | Acknowledge, escalate, resolve, and comment on pages. |
  | `on_call_write` | Create the escalation policy and team routing rule. |
  | `workflows_read`, `workflows_write` | Create the workflow that delivers pages to Resolve. |
  | `monitors_write` | Tag monitors selected for routing. |
  | `org_app_keys_read` (recommended) | Check the App Key's scopes before the first page. |

  - Without these scopes, everything else still works, but Primary On-Call cannot be set up [datadog.md].
- **Setup steps** [datadog.md]:
  1. Connect Datadog On-Call: add the scopes and enable **Actions API Access**. Resolve checks and lists missing scopes.
  2. Create a Datadog user: Organization Settings > Users > invite, for example `Resolve OnCall Bot`, with an email the organization controls; complete the invitation. Must be a regular user, not a service account.
  3. In Resolve, select that user.
  4. Configure team routing: choose the team's Datadog On-Call teams. Saving does not change Datadog.
  5. Route pages: set an alert filter to **Handle pages**, click **Review and apply**, then **Confirm and enable Handle pages**. Resolve reads the configuration back and reports that routing is verified.
- **What Resolve changes** [datadog.md]: it adds a copy in front of each of the team's paging rules, for the filter's conditions. Datadog On-Call has no webhook to create and no test event. Resolve creates a workflow that delivers pages to it and checks it after every change.
- **Labels for alert filters** [datadog.md]:
  - `datadog.tags.<tag key>`: any tag on the page, including monitor tags, group tags, and priority.
  - `datadog_monitor_id`, on its own only.
  - Service, team, environment and priority work only as tags. Urgency and alert name cannot route pages.
- **Fallback** [datadog.md]: the escalation policy has Resolve as its first step, followed by a copy of the existing steps. If Resolve does not act within the fallback timeout, Datadog moves to the next step.
- **Health checks** [datadog.md]: **Test On-Call Setup Access** shows scope status. The team's alert settings show whether routing in Datadog still matches, and offer **Restore** if it was changed.
- **Limitations** [datadog.md]:
  - A routing rule with support hours or an acknowledgement timeout cannot route to Resolve.
  - A routing rule with no escalation policy only notifies and does not reach Resolve.
  - A monitor must page exactly one Datadog On-Call team.
- **Take off the pager** [datadog.md]: set the filter to **Investigate** or **Off**, then **Review and apply**. Resolve removes its routing rules, monitor tags and unused escalation policies.
- **Terraform** [datadog.md]: routing rewrites each listed team's On-Call routing rules. Make the same change in Terraform.

#### 3.1.2 PagerDuty

- **Purpose**: receive PagerDuty webhooks to trigger investigations, scrape alerts from the PagerDuty API, and Primary On-Call [pagerduty.md].
- **Prerequisites** [pagerduty.md]:
  - PagerDuty Admin or Account Owner to create the webhook.
  - Admin access to the PagerDuty integrations page in Resolve.
  - A dedicated PagerDuty user for Resolve, with an email the organization controls. Do not reuse a responder's account. This user may count toward the license.
  - A role for that user on each team (see Permissions).
  - An escalation policy with a human level behind Resolve on every service Resolve handles.
  - **Event Orchestration** to route only some of a service's alerts to Resolve. Without it, Resolve takes every page on a service and escalates straight away the ones a filter does not match.
- **Data read** (Read tools) [pagerduty.md]:
  - List and get incidents; list alerts grouped under an incident.
  - List who is on call, across schedules or for one schedule.
  - List and get schedules.
  - List and get escalation policies.
  - List services and users; get the user the API token belongs to.
- **Write actions** (Write tools) [pagerduty.md]:
  - Page users by creating an incident on a service.
  - Acknowledge and resolve an incident.
  - Add a note to an incident.
  - Escalate an incident to a level of its escalation policy.
  - Reassign an incident to another escalation policy.
- **Auth and scopes** [pagerduty.md]:
  - Write tools need an **API Token** that can update incidents, plus the email of the PagerDuty user they act as (**Write From Email**). PagerDuty requires a user's email on every change made through its API.
  - Account API key: **full access** needed. A read-only key cannot make changes.
  - User API token: the user needs the **Responder** base role or higher, or the **Responder** or **Manager** team role.
  - Read tools need read access and use the **API Token**, or the **On-call API Token** if the API Token is not set.
  - Resolve's dedicated user for the Primary On-Call route is given the Manager team role (recommended) or Restricted Access base role with Responder team role. See Permissions below.
- **Primary On-Call permissions** [pagerduty.md]:

  | Role for the Resolve user | Allows | Setup |
  |---|---|---|
  | **Manager** team role on each team (recommended) | Read incidents, escalation policies, services, schedules, users, and teams. Acknowledge, resolve, escalate, add notes. Create the services, escalation policies and Event Orchestrations that route pages. | Guided. |
  | **Restricted Access** base role and **Responder** team role on each team | Same reads and incident updates. No configuration changes. | Manual: an admin makes routing changes. |

  - Resolve never needs to manage users, teams, schedules or billing, or to delete anything [pagerduty.md].
- **Setup: webhook (Resolve side)** [pagerduty.md]:
  1. Resolve > PagerDuty integration > **Add Connection**; Name (for example `PagerDuty`); skip Environments; **Save**.
  2. Reopen the connection > **Edit** > **Webhooks** > `+`; name it (example `frontend latency`); copy the Webhook URL and Custom Header from the in-UI instructions.
  3. Edit > **Advanced Settings** > enter the **Webhook Secret** > **Save**.
  4. Optional: enter the **API Token** under Advanced Settings to enable alert scraping.
- **Setup: webhook (PagerDuty side)** [pagerduty.md]:
  1. Open the service in PagerDuty; **Integrations** > **Add Webhook**.
  2. Webhook URL: from Resolve.
  3. Event subscriptions: `incident.triggered`, `incident.resolved`.
  4. Custom Header: from Resolve.
  5. **Add Webhook**; copy the **webhook secret**. Paste it into Resolve (Advanced Settings).
  - The Primary On-Call variant uses Generic Webhooks (v3): Integrations > Generic Webhooks (v3) > New Webhook; Scope Type **Account** or **Team**; subscribe only to the two incident events; add a custom header named `Authorization` with the full value including `Bearer`; save the header before creating the webhook; copy the signing secret into Resolve.
- **Setup: write tools** [pagerduty.md]:
  1. Choose a dedicated user for Resolve (example `resolve-bot@yourcompany.com`).
  2. Enter that user's email as **Write From Email** in Advanced Settings, plus the API Token if not set.
  3. **Save**. Use **Test PagerDuty Action Prerequisites** to confirm.
- **Setup: Primary On-Call** [pagerduty.md]:
  1. Create the dedicated user (People > Users > Add Users) and give it the team roles above.
  2. Signed in as that user: My Profile > User Settings > API Access > **Create API User Token** (shown once). Paste it into Resolve as the **On-call API Token**.
  3. Resolve shows which user it is connected as, whether it can handle pages, and whether it has the optional access for guided setup. Verification changes nothing in PagerDuty.
  4. Create the webhook (see above). Select **Add Webhook**; in Resolve, refresh the checks, select the webhook, paste the signing secret.
  5. Send a test event: open the webhook > **Manage** > **Test** > **Send Test Event** > confirm. In Resolve, click **Verify test event**. Resolve shows **Signed webhook received by Resolve**. One verified webhook is enough.
  6. Route pages: set an alert filter to **Handle pages**, **Review and apply**.
- **Routing modes** [pagerduty.md]:
  - **Every page on a service**: Resolve joins the service's escalation policy as level 1. No new service is created; the integration key does not change. If other services share the escalation policy, Resolve creates a separate copy with Resolve as level 1 and moves the service to it. Other services keep the original policy.
  - **Selected alerts**: for each service Resolve creates a new service that pages Resolve first; an escalation policy that pages Resolve and then the original policy; and an Event Orchestration rule sending the selected alerts to the new service. Other alerts go to the original service.
  - Selected-alerts routing has one manual step: in the monitoring tool, replace the current PagerDuty integration key with the one Resolve shows. Change only the key.
  - To limit Resolve to a filter's alerts without Event Orchestration: **Send every page on [service] instead**. Resolve becomes level 1 for every page on the service and escalates any page the filter does not match straight away. **Route only matching pages instead** goes back.
  - **Set it up myself** tab: Resolve lists the changes per service as UI steps or API commands; click **Check PagerDuty** to verify.
- **Labels for alert filters** [pagerduty.md]:
  - `service`
  - `pagerduty.summary`, `pagerduty.severity`, `pagerduty.source`, `pagerduty.component`, `pagerduty.group`, `pagerduty.class`, `pagerduty.dedup_key`
  - `pagerduty.custom_details.<path>`
  - Urgency, priority and team are set after routing, so they cannot route pages. They still work for filters set to **Investigate**.
- **Fallback** [pagerduty.md]: the delay on Resolve's escalation level is the fallback. Set it to a value the team is comfortable with. If Resolve does not act within it, PagerDuty moves to the next level.
- **Health checks** [pagerduty.md]:
  - **Test Webhook Configuration**; webhook delivery status.
  - **Test On-Call Read Access**; **Test On-Call Setup Permissions**.
  - Routing health: whether Resolve still takes the first page or whether PagerDuty changed since setup.
- **Take off the pager** [pagerduty.md]: set the filter to **Investigate** or **Off**; **Review and apply**.
  - Every-page routing: Resolve removes only its own level.
  - Selected-alerts routing: Resolve turns off its routing rule. Point the monitoring tool back at the original key. Resolve does not delete the service, policy or Event Orchestration.
- **Terraform** [pagerduty.md]: add Resolve's level as the first `rule` block of the escalation policy if Terraform manages it; also apply service and Event Orchestration changes in Terraform.
- **Cloud vs Satellite**: Cloud only (no Satellite section) [pagerduty.md].
- **Limits and caveats** [pagerduty.md]:
  - Two token fields (API Token and On-call API Token) are named in different sections. See section 7.

#### 3.1.3 Splunk On-Call (formerly VictorOps)

- **Purpose**: scrape incidents from the Splunk On-Call API and ingest them as alerts. During investigations: look up who is on call, read on-call schedules, pull the current incident list. Primary On-Call [splunk-on-call.md].
- **Prerequisites** [splunk-on-call.md]:
  - Splunk On-Call global admin to create the API key and webhook.
  - Admin access in Resolve.
  - A dedicated Splunk On-Call user for Resolve, which has accepted its invitation. Resolve acknowledges, resolves, and reroutes as this user. All teams on a connection share it.
  - A routing key whose only target is the team's escalation policy.
  - The Rules Engine (optional), to route only some of a routing key's alerts to Resolve.
- **Data read** (Read tools) [splunk-on-call.md]: list who is on call; get a team's or a user's on-call schedule; list incidents; list teams.
- **Write actions** [splunk-on-call.md]: page users or escalation policies by creating an incident; acknowledge and resolve; reroute to other users or policies; add a note. Write tools need a full API key and the dedicated user.
- **Auth** [splunk-on-call.md]:

  | Credential | Used for |
  |---|---|
  | API ID and a read-only API key | Ingestion and investigations. |
  | API ID and a **full** API key (not read-only) | Primary On-Call: acknowledge, resolve, reroute, add notes, create the escalation policy, switch routing keys. |
  | Webhook **Auth Code** | Verifies every delivery from Splunk On-Call. Required. |

- **Setup: API key** [splunk-on-call.md]:
  1. Log in as admin; **Integrations** > **API** tab.
  2. Copy **Your API ID**.
  3. **+ New Key**; description (example `ResolveAI`); tick **Read-only** for read-only, leave it unticked for Primary On-Call.
  4. Create; copy the API Key value.
  - Only admins see the API tab.
- **Routing keys (optional)** [splunk-on-call.md]: Settings > Routing Keys. Comma-separated list in Resolve, for example `platform, payments-team`. Blank = all incidents.
- **Config fields** [splunk-on-call.md]: Name; Api Id; Api Key; Routing Keys (optional).
- **Setup: Primary On-Call** [splunk-on-call.md]:
  1. Connect: a global admin creates a full key. Resolve checks that it can act on incidents and change routing.
  2. Choose Resolve's Splunk On-Call user.
  3. Create the webhook: Integrations > 3rd Party Integrations > Webhooks; add a webhook named `resolveai` with the exact URL Resolve shows. The API cannot create this webhook. Copy the **Auth Code** into Resolve (required).
  4. No test event exists; the first real page proves delivery. Resolve then shows when it last received a signed page.
  5. Route pages: set an alert filter to **Handle pages**, **Review and apply**, then **Apply changes**.
- **What Resolve creates** [splunk-on-call.md]:
  - An escalation policy whose step 1 runs Resolve's webhook immediately, then hands off to the existing policy if Resolve does not respond within the fallback timeout. The existing policy is not edited.
  - It switches the routing key to the new policy. With the Rules Engine, rules are added so only the alerts the filters select go to Resolve.
  - Routing changes can take up to 10 minutes to apply.
- **Manual setup** [splunk-on-call.md]:
  1. Create a new escalation policy in the same team. Do not edit the existing one.
  2. Step 1, 0 minutes: **Execute webhook** with the Resolve webhook only.
  3. Step 2, after the fallback timeout: **Execute policy** with the existing policy only.
  4. Save; select it in Resolve; **Refresh and verify**.
  5. Switch the routing key to the new policy.
- **Labels for alert filters** [splunk-on-call.md]: `routingKey`, `entityId`, `host`, `service`, `monitorName`, `monitorType`, `alertname`, `teams`, `teamNames`, `escalation_policy`.
  - With a whole routing key, a filter can use any of them.
  - With the Rules Engine, only `alertname`, `service`, `entityId`, `monitorName`, `host` can route, one condition per filter.
- **Fallback** [splunk-on-call.md]: the Resolve policy hands off to the existing policy after the fallback timeout. Keep the existing policy unchanged.
- **Health checks** [splunk-on-call.md]: **Test API Access**; **Webhook signature verification**. The team's alert settings report when a routing key no longer pages Resolve's policy, or when that policy was edited in Splunk On-Call.
- **Take off the pager** [splunk-on-call.md]: set the filter to **Investigate** or **Off**; Resolve switches the routing key back and removes the rules it added. The policy and webhook stay in Splunk On-Call.
- **Cloud vs Satellite**: Cloud only [splunk-on-call.md].
- **Limits and caveats** [splunk-on-call.md]:
  - The default routing key cannot be changed through the Splunk On-Call API. Change it in Splunk On-Call.
  - Managed-as-code policies or routing keys must be changed in code too.

#### 3.1.4 incident.io (Primary On-Call and MCP)

- **Purpose**: Primary On-Call, plus incident.io's MCP server to read and update incidents, alerts, on-call, and status pages [incident-io.md].
- **Prerequisites** [incident-io.md]:
  - An incident.io admin who can create API keys and webhooks.
  - Admin access in Resolve.
  - An enabled alert route that already pages a human escalation path. Resolve is placed in front of it.
  - A way for incident.io to reach Resolve, shared by all teams on the connection. Either:
    - **A Resolve user**: a dedicated incident.io user, which may need a paid seat; or
    - **A Slack or MS Teams channel**: a dedicated channel with the incident.io app. Do not reuse an active alert channel.
- **API key permissions (Primary On-Call)** [incident-io.md]: **Create and manage on-call resources** and **Create and manage escalations**. These two also let Resolve read alerts, schedules and escalations.
- **API key permissions (MCP tools, optional)** [incident-io.md]:

  | Permission | Adds |
  |---|---|
  | View data | Read public incidents and most organization settings. Needed by Resolve's tool to list incidents. |
  | View all incident data | Also private incidents, alerts and escalations. |
  | View catalog | Catalog entries, such as teams and services. |
  | Create incidents; Edit incidents | Create and update incidents. |
  | Publish status pages | Publish status page updates. |
  | Manage workflows | Create, change and run workflows. |

  - A tool that needs a permission the key does not have fails when used [incident-io.md].
- **MCP tools** [incident-io.md]:
  - Read: list and get incidents; read status updates; list follow-ups; read post-mortems; list and get alerts; list alert sources; list pages; see who is on call on a schedule; see who an escalation path pages; list teams and users; browse catalog entries.
  - Write: create or update an incident; post a message in the incident channel; create a follow-up; attach an alert to an incident; resolve alerts; add a note to an alert; page a user or escalation path; acknowledge a page; create a schedule override; draft and publish a status page update.
  - Resolve checks each tool as read or write on connect and again on change. Results are under **Tool permissions** on the incident.io integration.
  - The source says the tool list is incident.io's and may change at any time.
- **Setup steps** [incident-io.md]:
  1. API key: incident.io > **Settings** > **API keys** > **Add new**; name `Resolve`; grant the two on-call permissions; copy the key (shown once); paste into Resolve and save. Resolve checks that the key can act on escalations.
  2. Choose the delivery method: **A Resolve user** or **A Slack or Teams channel**. For a channel, add the incident.io app (`/invite @incident.io` in Slack) and enter the channel **ID**, not its name.
  3. Webhook: incident.io > **Settings** > **Webhooks**; create an outgoing webhook with the URL Resolve shows; subscribe to `public_escalation.escalation_created_v1` and `public_escalation.escalation_status_updated_v1`; copy the signing secret (starts `whsec_`) into Resolve. Required.
  4. Test: **Settings** > **Webhooks** > endpoint > **Testing** > **Send Example**. Resolve reports a signed event with its time.
  5. Route pages: set an alert filter to **Handle pages**, **Review and apply**. In the review:
     1. Set the fallback timeout.
     2. Click **Choose escalation paths**; select the existing paths each filter routes on. Resolve creates a `Resolve first` path for each one.
     3. **Apply changes**.
- **What Resolve creates** [incident-io.md]: an escalation path named `Resolve first` followed by the name of each selected path. It pages Resolve and continues to the existing path if Resolve does not respond in the fallback timeout. The existing path is not edited. It switches the selected alert routes to the new path, or adds a rule that sends only matching alerts.
- **Labels for alert filters** [incident-io.md]:
  - Alert title; alert source; `priority`.
  - Any alert attribute with a single text or catalog value, by snake-case name (for example `affected_service`).
  - The escalation path.
  - Cannot route on: deduplication keys, labels from the source alert, attributes with several values.
- **Fallback** [incident-io.md]: the acknowledgement timeout on Resolve's level expires and incident.io continues to the existing path. Resolve sets the timeout when it creates the path. To change it later, set Resolve's level acknowledgement timeout in incident.io as well, then apply again.
- **Health checks** [incident-io.md]: **Event delivery** shows when the last signed event arrived. **Test On-Call Setup Permissions** shows whether the key has both permissions.
- **Take off the pager** [incident-io.md]: set the filter to **Investigate** or **Off**; **Review and apply**. The `Resolve first` path stays, unused, and can be deleted in incident.io.
- **Cloud vs Satellite**: not stated. Cloud UI only in the source.
- **Limitations** [incident-io.md]:
  - Alert routes that choose their escalation path by expression must be switched by hand.
  - Escalations with no related alert (for example created by hand) are not handled.
  - Routes or paths managed as code must be changed in code too.

#### 3.1.5 Rootly On-Call

- **Purpose**: Primary On-Call for Rootly escalation policies. Resolve is paged first, investigates and either closes the alert or escalates it to the policy's responders [rootly.md].
- **Prerequisites** [rootly.md]:
  - A Rootly admin who can create roles, API keys and webhooks.
  - Admin access in Resolve.
  - A dedicated Rootly user for Resolve, created in Rootly first. Shared by every team on the connection.
  - A Global API key with a custom On-Call role.
- **Permissions (On-Call role)** [rootly.md]:

  | Permission | Why |
  |---|---|
  | **Alerts**: create, read, update | Read the page; acknowledge, resolve or escalate; add a note. |
  | **Escalation Policies**: create, read, update, delete | Add Resolve's path in front of each path; keep it in position; remove it when Resolve is taken off the pager. |
  | **Alert Sources**: read | Identify where an alert came from. |
  | **Services**: read; **Teams**: read | Match alerts to services and teams. |
  | **Webhooks**: read | Check the webhook is enabled and subscribed to the right events. |
  | **On-Call Roles**: read (recommended) | Confirm permissions before the first page. |

  - Investigation needs only Alerts: read, Teams: read and Webhooks: read. The rest are for handling pages [rootly.md].
  - If write access to escalation policies is not allowed, use manual setup: an admin makes the changes and Resolve only verifies them [rootly.md].
- **Setup steps** [rootly.md]:
  1. Role and key: Settings > Roles & Permissions > On-Call > **Create**; enable only the permissions above. Settings > API Keys: create a Global API key with that On-Call role (any Incident Response role also works). Paste into Resolve; Resolve checks and lists missing permissions.
  2. Select the dedicated Rootly user.
  3. Webhook: in Resolve, generate a webhook URL (shown once). In Rootly, Settings > Webhooks > create with that URL; enable; subscribe to `alert.created` and `alert.updated`; copy the signing secret and save (Rootly hides it after saving). Paste the secret into Resolve and **Save**.
  4. Route pages: choose the team's Rootly escalation policies; set the filter to **Handle pages**; **Review and apply**; **Confirm and enable Handle pages**.
- **What Resolve adds** [rootly.md]: a path in front of each path of the policy, for the filter's conditions. Matching pages reach Resolve first. If it does not respond within the fallback timeout, Rootly continues to that path's responders. Nothing else on the policy changes.
- **Labels for alert filters** [rootly.md]: only `rootly.payload.<field>` labels. Examples: `rootly.payload.alert_title`, `rootly.payload.alert_priority`, `rootly.payload.alert_urgency_id`, `rootly.payload.severity`, `rootly.payload.commonLabels.<name>` (for example `alertname`, `service`, `team`, `namespace`, `cluster`). The service, team and environment are not labels. The escalation policy is chosen in the policy picker.
- **Fallback** [rootly.md]: Resolve's path copies the existing responders behind Resolve. Timeout is the fallback timeout.
- **Health checks** [rootly.md]: **Test Webhook Configuration**; **Test On-Call Paging Permissions**.
- **Limitations** [rootly.md]:
  - Policies with deferral paths, quiet or conditional notifications, or a default path that is not last cannot be routed until changed in Rootly.
  - If Resolve's paths are edited, reordered or deleted in Rootly, Resolve reports the mismatch and offers to restore.
- **Terraform** [rootly.md]: routing changes each listed policy, which other teams' pages may use. Make the same change in Terraform.
- **Take off the pager** [rootly.md]: set filter to **Investigate** or **Off**; **Review and apply**. When no filter needs a policy, Resolve removes its paths. With manual setup, delete the listed paths and keep every other path.
- **Cloud vs Satellite**: Cloud only [rootly.md].

### 3.2 Grafana IRM paging

Covered in 1.1.2 (write tools: page, acknowledge, note, escalate, resolve; OnCall bot-user API key) [grafana.md]. Grafana IRM paging is not described as Primary On-Call in the source.

### 3.3 PagerDuty and Splunk On-Call (read access only)

- PagerDuty read tools run on the API Token or On-call API Token [pagerduty.md]. Blocks: 3.1.2.
- Splunk On-Call read tools run on a read-only key [splunk-on-call.md]. Blocks: 3.1.3.

---

## 4. Change management and feature flags

### 4.1 LaunchDarkly

- **Purpose**: read feature flags, targeting, segments, experiments and change history during investigations. Can check whether a flag changed shortly before a problem started. With write tools on, Resolve can turn a flag on or off and change who gets which variation [launchdarkly.md].
- **How it works** [launchdarkly.md]: REST API with an API access token. Flag changes are read from the LaunchDarkly audit log.
- **Data read** (Read tools) [launchdarkly.md]:
  - List and search projects, flags and segments.
  - Show a flag's targeting in an environment.
  - Check where a flag is still evaluated, across environments.
  - Show an environment's settings, including its approval settings.
  - Search the change history.
  - Search contexts.
  - List experiments and metrics.
- **Write actions** (Write tools) [launchdarkly.md]:
  - Turn a flag on or off.
  - Change a flag's default rollout.
  - Add or remove a flag's individual targets.
  - Change what a targeting rule serves.
  - Request a flag change through LaunchDarkly's approvals.
  - Each write tool changes one flag in one environment. Every action needs approval in Resolve, and these tools cannot be set to **Always allow**.
  - In an environment that requires LaunchDarkly approvals, Resolve files an approval request. The flag changes only after it is approved and applied in LaunchDarkly.
- **Auth and role** [launchdarkly.md]:
  - Organization settings > **Authorization** > create an API access token.
  - Reader role: read tools.
  - Writer, or a custom role that can update flags: read and write tools.
  - Write tools appear once Resolve confirms the token can change flags.
- **Setup steps** [launchdarkly.md]:
  1. Open Integrations and click the LaunchDarkly tile.
  2. Paste the token and choose the instance. Most accounts use `https://app.launchdarkly.com`.
  3. **Save**.
- **Verify** [launchdarkly.md]: ask Resolve "Which LaunchDarkly projects do you have access to?" and "What flags changed in production in the last 24 hours?"
- **Alert ingestion**: not described.
- **Cloud vs Satellite**: Cloud UI only [launchdarkly.md].
- **Limits and caveats** [launchdarkly.md]: per-action approval is mandatory and cannot be bypassed in the source.

---

## 5. Ticketing and incident records

### 5.1 ServiceNow

- **Purpose**: read the CMDB, incidents and change requests; add work notes to incidents [servicenow.md].
- **Data read** (Read tools) [servicenow.md]:
  - Query a ServiceNow table.
  - Count or aggregate records.
  - Search change requests.
  - Get attachments on change requests and incidents.
- **Write actions** [servicenow.md]: add a work note to an incident. Needs the application user's role to have write access to incident work notes.
- **Auth** [servicenow.md]: an **OAuth - Client credentials grant** inbound integration (Inbound Integrations > **New integration** > **OAuth - Client credentials grant**).
  - Application user role needs access to: `cmdb_rel_ci`, `cmdb_ci_*`.
  - For write tools, the role also needs read access to `incident` and write access to its `work_notes` field.
  - Copy **Client ID** and **Client Secret**.
- **IP allow rule** [servicenow.md]: if the instance restricts inbound traffic (System Security > IP Address Access Control), allow `3.16.200.209/32`. Needed only for the Resolve cloud. Satellite connections come from the customer's own infrastructure.
- **Setup: Resolve UI** [servicenow.md]: ServiceNow integration page; Name; Environments; Client ID; Client Secret; save.
- **Setup: Satellite** [servicenow.md]: secret keys `clientId`, `clientSecret`. Values: `integrations.serviceNow`, `type: serviceNow`, `create: true`, `secretName`, `connection.url` (for example `https://yourcompany.service-now.com`).
- **Troubleshooting: older versions (Yokohama and earlier)** [servicenow.md]:
  1. System Properties > All Properties > **New**: name `glide.oauth.inbound.client.credential.grant_type.enabled`, type `true | false`, value `true`.
  2. Open the Application Registry record for Resolve > context menu (≡) > **Configure > Form Layout**; move **OAuth Application User** to **Selected**; save.
  3. On the record, set **OAuth Application User** to the user whose role grants the table access.
- **Alert ingestion**: not described.
- **Cloud vs Satellite**: both [servicenow.md].

### 5.2 Atlassian (Jira and Confluence, MCP)

- **Purpose**: find and follow runbooks in Confluence; triage tickets; comment on incident tickets; evidence during investigations [atlassian.md].
- **Prerequisites** [atlassian.md]: an Atlassian user account with permissions to the Jira and Confluence apps and to the relevant spaces and projects.
- **Connection** [atlassian.md]: MCP endpoint `https://mcp.atlassian.com/v1/mcp`. OAuth 2.1 browser flow.
- **Data read** (Read tools) [atlassian.md]:
  - Jira: get an issue; search issues with JQL; list comments.
  - Confluence: read a page; list pages in a space; list comments.
- **Write actions** (Write tools) [atlassian.md]:
  - Jira: create or edit an issue; move an issue to a new status; add a comment.
  - Confluence: create or update a page; add a comment.
- **Setup steps** [atlassian.md]:
  1. Integrations > Atlassian tile; MCP endpoint `https://mcp.atlassian.com/v1/mcp`; **Save**.
  2. Browser OAuth 2.1 flow: select the Applications (JIRA, Confluence) that set the scope; **Approve**.
  3. Choose the App site (if applicable); **Accept**.
  4. Configure MCP tools (**View-only** is selected by default); **Save Configuration**.
  5. Return to Resolve; **Save**.
  6. Add team knowledge (see below).
- **Defaults** [atlassian.md]: view-only is the default tool selection.
- **Team knowledge** [atlassian.md]: add a section to the team's Resolve.md describing where runbooks live (for example the ACME space and Runbooks page, or the ROVER space's "Oncall runbooks" and "Alerts" sections). The source provides these as copyable templates.
- **Test questions** [atlassian.md]: "What confluence spaces do you have access to?"; "What runbooks do you have access to?"; "What JIRA projects do you have access to?"; "Examine the latest 10 JIRA tickets for project ACME and provide me the pattern of failures".
- **Alert ingestion**: not described.
- **Cloud vs Satellite**: Cloud MCP only [atlassian.md].

### 5.3 Linear (MCP)

- **Purpose**: find issues related to an alert or incident and read comments; look up projects, teams and documents; create or update issues and comment [linear.md].
- **Prerequisites** [linear.md]: a Linear account with access to the teams and projects. Resolve acts as this account; the source suggests a dedicated service account for shared access.
- **Connection** [linear.md]: MCP endpoint `https://mcp.linear.app/mcp` (preset). Browser OAuth sign-in; choose workspace; approve.
- **Data read** (Read tools) [linear.md]:
  - Issues: get an issue; search issues; list comments.
  - Projects and teams: list projects; list teams; list issue statuses and labels.
  - Documents: read a document; search documents.
- **Write actions** (Write tools) [linear.md]:
  - Issues: create or update an issue; add a comment; create a label.
  - Projects: create or update a project.
  - Documents: create or update a document.
- **Defaults** [linear.md]: **write tools are turned off by default**. Turn on the ones needed.
- **Setup steps** [linear.md]: Integrations > Linear tile > **Save** > OAuth sign-in > check the tool list > turn on write tools as needed > **Save**.
- **Test questions** [linear.md]: "Which Linear teams do you have access to?"; "Find open Linear issues that mention checkout errors."
- **Cloud vs Satellite**: Cloud MCP only [linear.md].

### 5.4 Incident.io and Rootly (incident records)

Their MCP and incident-record tools are in 3.1.4 and 3.1.5.

---

## 6. Knowledge and documentation

### 6.1 Notion (MCP)

- **Purpose**: search the workspace and read runbooks and postmortems; read databases and comments; create or update pages and comment [notion.md].
- **Prerequisites** [notion.md]: a Notion account with access to the pages. Resolve acts as this account; the source suggests a dedicated account for shared access.
- **Connection** [notion.md]: MCP endpoint `https://mcp.notion.com/mcp` (preset). Browser OAuth sign-in; choose workspace; approve.
- **Data read** (Read tools) [notion.md]:
  - Pages: search the workspace; read a page; list comments.
  - Databases: read a database and its entries.
  - Workspace: list users and teams.
- **Write actions** (Write tools) [notion.md]:
  - Pages: create, update, move or duplicate a page; add a comment.
  - Databases: create or update a database.
- **Defaults** [notion.md]: **write tools are turned off by default**.
- **Setup steps** [notion.md]: Integrations > Notion tile > **Save** > OAuth > check tool list > turn on write tools > **Save**.
- **Team knowledge** [notion.md]: add a line to Resolve.md saying where runbooks live (example "Runbooks are under the On-call page in the Engineering teamspace").
- **Test questions** [notion.md]: "Which Notion pages do you have access to?"; "Find the runbook for the payments service in Notion."
- **Cloud vs Satellite**: Cloud MCP only [notion.md].

### 6.2 Glean (MCP)

- **Purpose**: search Glean-indexed knowledge (Confluence, Google Drive, Slack, Notion, and other sources Glean crawls) and look up people, teams and entities [glean.md].
- **Prerequisites** [glean.md]: a Glean user who can create a Client API token, and the MCP endpoint `https://<tenant>-be.glean.com/mcp/default`.
- **Auth and scopes** [glean.md]:
  - A **user-scoped Client API token** (not global), so requests carry the acting user's permissions.
  - Scopes: `MCP`, `AGENTS`, `SEARCH`, `CHAT`, `ANSWERS`, `DOCUMENTS`, `TOOLS`, `ENTITIES`.
  - The source says these are the required set for MCP access. Narrower scopes need Glean's confirmation.
- **Data read** (Read tools) [glean.md]:
  - Search: search indexed content, read a document, search code.
  - People: find people and expertise.
  - Email and meetings: search Gmail or Outlook; find meeting notes.
- **Write actions** (Write tools) [glean.md]:
  - Artifacts: save or update an artifact in the Glean Library; share an artifact.
  - Memory: add, update or delete a memory.
  - Default on/off state not stated.
- **Setup: Resolve UI** [glean.md]: Integrations > **MCP Integration** tile > **MCP Server URL** (`https://<tenant>-be.glean.com/mcp/default`), **Auth method** `token`, **Token** > **Save**. Resolve calls `tools/list` to discover tools.
- **Setup: Satellite** [glean.md]: `integrations.glean` with `type: mcpIntegration`, `create: true`, `connection.mcpServerUrl`, `connection.authMethod: token`, `secret.token`. Run `helm upgrade` and restart the satellite pod, because the Kubernetes secret is only re-mounted on pod restart.
- **Test questions** [glean.md]: "What Glean sources do you have access to?"; "Search Glean for the latest runbook on database failover."; "Use Glean to find who owns the payments service."
- **Naming** [glean.md]: Glean's MCP may advertise tools as "Enterprise Document Search". Use that name in queries, or add a team-knowledge line that treats them as the same tool.
- **Other** [glean.md]: the source points to the MCP reference page for custom headers, externally managed secrets and OIDC. That page is not in this input.

### 6.3 Backstage (software catalog)

- **Purpose**: look up teams, service ownership and related resources. Reads teams; services and resources they own; each entity's repositories, dashboards, on-call annotations and dependencies [backstage.md].
- **Prerequisites** [backstage.md]: the Backstage backend base URL (for example `https://backstage.internal:7007`) and a **static external access token restricted to the catalog plugin**.
- **Data read** [backstage.md]: catalog API only. Resolve calls only the catalog API. No tool table in the source.
- **Write actions**: none.
- **Setup: Resolve UI** [backstage.md]: Backstage tile > Cloud > Name; Environments; Url; Token > **Save** > **Check Health** (reads one entity).
- **Setup: Satellite** [backstage.md]: secret key `token`. Values: `integrations.backstageIntegration`, `type: backstage`, `create: true`, `secretName`, `connection.url`.
- **Cloud vs Satellite**: both [backstage.md].

---

## 7. Contradictions and inconsistencies between pages

1. **VictoriaLogs vs VictoriaMetrics**. The page is titled VictoriaLogs and its tool is log search. Its body says "Connect ResolveAI to VictoriaMetrics to query logs", its setup fields say "your VictoriaMetrics instance", and the Satellite block uses `integrations.victoriaMetricsIntegration` with `type: prometheus`. The verify step says to select "Prometehus" (typo). The Enterprise example repeats the Satellite block without `secretName`, so the token is not linked to the connection [victorialogs.md].
2. **Splunk Enterprise token audience**. The GUI section says to set Audience to "a specific identifier for the target application (eg resolve-ai-access)". The REST example sets `audience=Power` [splunk-enterprise.md].
3. **Kloudfuse secret keys**. The text says the secret must have "the top-level key token: 'username' and 'password'". The example uses `username` and `password` [kloudfuse.md].
4. **OpenSearch credential type**. The Satellite text says "for a Opensearch API Key, it must have the top-level key token". The steps create a JWT [opensearch.md].
5. **PagerDuty token fields**. Primary On-Call uses an **On-call API Token** field. Write tools use an **API Token** field plus **Write From Email**. Read tools use **API Token**, falling back to **On-call API Token** when the API Token is not set. The page does not say which token is used for write actions when both are set [pagerduty.md].
6. **Splunk Observability logs**. The intro says the connection ingests logs. No log tool is listed [splunk-observability.md].
7. **Splunk Observability Service Map**. Service Map is an option in the Resolve UI steps. The Satellite block does not include it. The Datadog Satellite block does include `serviceMapEnabled` [splunk-observability.md, datadog.md].
8. **Dynatrace alert rules**. "What Resolve Ingests" lists alert rules. The Read tools table lists only "List problems" [dynatrace.md].
9. **Snowflake private key placement**. The Satellite example puts `privateKey` inline in the values file. The text recommends mounting it from a Kubernetes secret [snowflake.md].
10. **Helm command form**. Most pages use `helm upgrade --install resolve-satellite oci://...`. Kloudfuse, OpenSearch, Scalyr, Splunk Enterprise and VictoriaLogs use `helm upgrade --install oci://...` with no release name [see 0.6].
11. **Chronosphere site format**. UI: `https://myorg.chronosphere.io`. Satellite: `<yourcompany.chronosphere.io>` (no scheme) [chronosphere.md].
12. **Write-tool defaults**. Linear and Notion: write tools off by default. Atlassian: view-only selected by default. Glean: not stated. Others: not stated [linear.md, notion.md, atlassian.md, glean.md].
13. **Sumo Logic View Monitors scope**. The token scope list includes View Monitors. No monitor tool is listed [sumologic.md].
14. **Elasticsearch REST example**. The curl call uses `-k` and the JSON body is missing a closing brace. The section header says "Service Account Token", and the steps create an API key [elasticsearch.md].
15. **Splunk Observability image alt text**. The alt text on the token image says "New Relic integration setup in Resolve". This is a copy error [splunk-observability.md].

## 8. Gaps: referenced but not in this input, or not stated

- Pages linked but not in the input: `tool-permissions.md`, `mcp-integrations.md`, `team-knowledge`, `resolve-satellite`, `secret-management.md`, `sensitive-data-redaction.md`, `primary-on-call.md`, `primary-on-call-get-started.md`, the Grafana On-Prem guide, the Elasticsearch On-Prem guide, and the Chronosphere and Cribl service account docs [cited in multiple files].
- Satellite versions: only LogicMonitor (LMv1 needs v1.1.59) and Cribl Search (v1.1.62) state a minimum Satellite version [logicmonitor.md, cribl-search.md]. OpenSearch JWT needs OpenSearch 2.11 [opensearch.md].
- Satellite-only or Cloud-only status is stated for some integrations and not others (see 0.1).
- Rate limits: no numeric API rate limit is stated in any page.
- Timeouts stated: Logz.io and LogZilla health checks search the last 10 minutes [logz-io.md, logzilla.md]. Splunk On-Call routing changes can take up to 10 minutes [splunk-on-call.md]. Honeycomb max dependency range is 1 to 64,000, default 10,000 [honeycomb.md]. Primary On-Call fallback timeouts are chosen by the team; no default is stated for any vendor.
- Alert Webhooks template validation and sample-payload testing are "Coming Soon" [alert-webhooks.md].
- Dynatrace alert ingestion: problems are pulled; no webhook is described [dynatrace.md].
- Honeycomb, Catchpoint, ClickHouse, Scalyr, Humio, LogZilla, Wavefront, Backstage, Cribl Search, LogicMonitor and SolarWinds have no alert-ingestion section in their pages.
- Scalyr has no tool table. ClickHouse, Catchpoint, Honeycomb and Sentry have no Satellite section.
- Write-tool gating (who may approve, which tools default to on) is governed by Tool permissions, not in this input. LaunchDarkly write actions always need per-action approval in Resolve [launchdarkly.md].
