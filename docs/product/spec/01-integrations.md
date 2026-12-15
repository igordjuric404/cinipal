# Integrations and connectors: catalog, framework and requirements

Scope: the integration framework (deployment modes, Satellite and Connector, authentication types, read and write access, approval policies, health checks, datasets and environment scoping, setup flow, secrets and redaction, limits, plans), the generic MCP client and MCP server surfaces, alert ingestion (webhooks and pulls), and every observability, paging and incident, chat, code and CI/CD, cloud and infrastructure, ticketing and knowledge, feature-flag, data-warehouse and identity integration named in the research, for both Resolve AI (R) and Traversal (T).
Sources: the 19 files in `docs/product/research/`. Primary files: `resolve-03`, `resolve-04`, `traversal-04`. Other files were searched by keyword and their matching sections read. Browsing was not used.
Conventions: every fact carries a citation `(R: <key> §<section> / <source page>)` or `(T: <key> §<section> / <source page>)`. Keys: `resolve-01` = resolve-01-core-workflows.md, `resolve-02` = resolve-02-governance-security-surfaces.md, `resolve-03` = resolve-03-satellite-infra-code-integrations.md, `resolve-04` = resolve-04-observability-paging-knowledge-integrations.md, `resolve-05` = resolve-05-site-product-1.md, `resolve-06` = resolve-06-site-product-2.md, `resolve-07/08/09` = the three Resolve blog and news files, `traversal-01` to `traversal-10` = the matching Traversal files. "not documented" means the research says nothing on that point; it does not mean the capability is absent. Where the two products or two pages disagree, both versions are kept and the item is listed in Part C.

Uniform block used for every integration in Parts A.4 to A.12. Each product gets the same fields: **Purpose**, **Read**, **Write and policy**, **Auth and scopes**, **Setup**, **Config**, **Deployment** (Satellite or Connector), **Alerts**, **Limits**.

---

## Part A — Capability tree

### A.1 Integration framework (both products)

#### A.1.1 Deployment modes and network path

##### A.1.1.1 Resolve: Cloud (Resolve UI) versus Satellite

- Most integrations have two modes: **Resolve UI (Cloud)** and **Satellite**. Satellite is for systems reachable only from inside the customer network; the credential stays in-network. (R: resolve-04 §0.1)
- Cloud integrations are configured at `agent.resolve.ai/integrations/<name>/connect` (for example `/integrations/git/connect`, `/integrations/gcp/connect`, `/integrations/mcpIntegration/connect`). (R: resolve-04 §1.1.2; resolve-03 §5.7, §6.5, §7.4, §9.2)
- Cloud-only integrations (no Satellite section in the source): Honeycomb, Sentry, New Relic, LaunchDarkly, Linear, Notion, Atlassian, PagerDuty, Splunk On-Call, incident.io, Rootly, ClickHouse, Catchpoint, Alert Webhooks, Alertmanager. (R: resolve-04 §0.1)
- Satellite-only integrations: OpenSearch, Kloudfuse, Splunk Enterprise (Satellite is a prerequisite and no Cloud steps are given). (R: resolve-04 §0.1, §1.2.1, §1.2.3, §1.4.3)
- Pages that point to a separate on-prem guide not in the research: Grafana self-hosted, Elasticsearch self-hosted. (R: resolve-04 §0.1; resolve-03 §12, §13)
- Azure is Commercial cloud only; Government and sovereign clouds are not supported for the Resolve Azure integration. (R: resolve-03 §10.1)

##### A.1.1.2 Resolve: Satellite (in-network component)

- Definition: a lightweight agent that runs inside the customer's infrastructure, proxies queries to observability systems and streams results to Resolve through encrypted channels. Credentials stay behind the firewall. (R: resolve-03 §1.1)
- Deployment options:

  | Deployment | Compute | Install source |
  |---|---|---|
  | Kubernetes | Any K8s cluster | Helm chart `resolveaihq/satellite-chart`, OCI `oci://registry-1.docker.io/resolveaihq/satellite-chart` (R: resolve-03 §1.2) |
  | Azure AKS with Microsoft Entra Workload ID | Satellite pod in one host AKS cluster | `satellite-on-aks.md` (R: resolve-03 §1.2, §3) |
  | AWS ECS Fargate | ECS Fargate service | CloudFormation `satellite.yaml` (R: resolve-03 §1.2, §2) |
  | CDK8s | Helm chart wrapped in a cdk8s `Helm` construct | Manifests generated from code; "You cannot directly edit YAML files or run Helm commands when using CDK8s." (R: resolve-03 §1.4) |

- Image and chart locations: `hub.docker.com/r/resolveaihq/satellite-chart/tags` and `hub.docker.com/r/resolveaihq/satellite/tags`. (R: resolve-03 §1.2)
- Kubernetes install prerequisites: `kubectl` cluster access, Helm 3.x, admin access to Resolve to create ingest tokens. (R: resolve-03 §1.3)
- Kubernetes install steps:
  1. Admin opens `https://agent.resolve.ai/admin/tokens` (UI path "Admin > Tokens"), clicks **Create Ingest Token**, names it (example `production-main-cluster`), clicks **Create ingest token**, and copies it immediately. (R: resolve-03 §1.3)
  2. Production: store the token in a Kubernetes Secret or an external secrets manager (AWS Secrets Manager, Azure Key Vault, HashiCorp Vault). Dev only: inline `ingest.token`. (R: resolve-03 §1.3)
  3. Run `helm install resolve-satellite oci://registry-1.docker.io/resolveaihq/satellite-chart --values resolve-values.yaml`. (R: resolve-03 §1.3)
  4. If an admission controller rejects pods for missing labels, add `podLabels:`. (R: resolve-03 §1.3)
  5. Check permissions: `kubectl describe clusterrole resolve-satellite`. (R: resolve-03 §1.3)
  6. Verify in the UI at `https://agent.resolve.ai/integrations/kubernetes/connect` (Kubernetes Integrations page). (R: resolve-03 §1.3)
- Required values:

  | Key | Required | Meaning |
  |---|---|---|
  | `ingest.token` (or `ingest.tokenSecretName` in CDK8s and AKS) | Yes (inline is dev-only) | Token from the ingest-token step |
  | `clusterName` | Yes | Global identifier, e.g. `prod-main` |
  | `environment` | Yes | e.g. `production`, `staging`, `qa`; must match exactly on each integration (R: resolve-03 §1.3, §1.11, §16.2) |

- Satellite Helm values reference (keys named in the R3 pages):

  | Key | Type or example | Notes | Source |
  |---|---|---|---|
  | `ingest.token` | string | Inline token, dev only | resolve-03 §1.11 |
  | `ingest.tokenSecretName` | string | Secret holding the token | resolve-03 §1.11 (CDK8s, AKS) |
  | `clusterName` | string | e.g. `prod-main` | resolve-03 §1.11 |
  | `environment` | string | Must match integration environments | resolve-03 §1.11 |
  | `podLabels` | map | Admission-controller labels; AKS needs `azure.workload.identity/use: "true"` | resolve-03 §1.11 |
  | `serviceAccount.create`, `serviceAccount.name` | bool, string | AKS example `create: true`; name must match the federated credential subject | resolve-03 §1.11 |
  | `serviceAccount.annotations."azure.workload.identity/client-id"` | string | Managed identity client ID | resolve-03 §1.11 |
  | `customRbacRules` | list of `{apiGroups, resources, verbs}` | Adds rules; example for `metrics.k8s.io` pods and nodes, verbs `get`, `list`; needs Metrics Server | resolve-03 §1.11, §11 |
  | `integrations.<name>` | object | `type`, `create`, `secretName`, `secret`, `connection`, `integrationScopes` | resolve-03 §1.11 |
  | `integrations.<name>.integrationScopes.<teamId>.enabled` | bool | Per-team enable state | resolve-03 §1.11 |
  | `gitVolume.type` | `emptyDir` or `persistentVolumeClaim` | Git clone volume | resolve-03 §1.11 |
  | `gitVolume.emptyDir.sizeLimit` | `10Gi` default | Ephemeral | resolve-03 §1.11 |
  | `gitVolume.persistentVolumeClaim.spec.accessModes` | `ReadWriteOnce` (example) | | resolve-03 §1.11 |
  | `gitVolume.persistentVolumeClaim.spec.resources.requests.storage` | `100Gi` (example) | | resolve-03 §1.11 |
  | `dnstap.enabled` | bool | Enables DNS Tap | resolve-03 §1.11, §4 |
  | `dnstap.staticIP` | IP | Satellite IP, example `172.20.0.42` | resolve-03 §1.11, §4.2 |
  | `podSecurityContext`, `securityContext` | object | Top-level; see A.1.1.4 | resolve-03 §1.10–1.11 |
  | `volumes` / `volumeMounts` | list | Top level; projected KSA token for GCP | resolve-03 §9.2 |
  | `image.tag` | string | Set with `--set image.tag=<LatestImage>` in some guides | resolve-03 §12.3, §13.3 |
  | `configOverride` | bool, default `false` | See A.1.1.4 | resolve-03 §1.10 |

- Satellite connectivity:
  - Bidirectional gRPC over HTTP/2.0 streaming to the Resolve backend; long-lived connections "spanning over 30 minutes". (R: resolve-03 §1.7)
  - All communication is HTTP/2.0 with encryption; token authentication verifies every request. (R: resolve-03 §1.7)
  - Proxy: works if the proxy supports long-lived HTTP/2.0 streaming; otherwise allowlist the static Resolve IP block `18.97.138.16/29` (8 addresses). (R: resolve-03 §1.7, §18)
  - The Satellite makes HTTP requests to local on-prem integrations and to Kubernetes. (R: resolve-03 §1.7)
  - Outbound HTTPS is required from the AKS host cluster to Resolve SaaS, and the pod must reach every API server. (R: resolve-03 §3.5)
- Satellite resource requirements: CPU 1 core; memory 8 GB; storage 1 GB base plus Git storage. "The satellite keeps most working data in memory. Storage is used for container images and temporary file sources, as well as code repositories cloned by the Git integration." (R: resolve-03 §1.8)
- Scaling: a single Satellite is "sufficient for most deployments". Replicas do not coordinate; Resolve's backend load-balances across replicas. Multiple replicas give HA and rolling upgrades. (R: resolve-03 §1.1; resolve-05 §7.2 "load balancing managed automatically by Resolve AI's backend")
- Multiple Kubernetes clusters from one Satellite: supported when the kubeconfig is supplied within the secret value. (R: resolve-03 §1.1, §1.13; resolve-05 §7.2)
- Upgrades: since Satellite v1.1.0 the Satellite uses StatefulSets with PVC templates (PVCs disabled by default). Upgrade latest: `helm upgrade resolve-satellite oci://... --values resolve-values.yaml`; to a chart version add `--version <chart-version>`. Rollback: `helm rollback resolve-satellite`. Rolling upgrades are claimed zero-downtime. (R: resolve-03 §1.12; resolve-05 §7.2 "rolling back ... takes a single command")
- Version gates named in the research:

  | Feature | Minimum Satellite version | Source |
  |---|---|---|
  | StatefulSet and PVC templates | v1.1.0 | resolve-03 §1.12 |
  | Git write: run or cancel GitHub Actions runs | v1.1.28 | resolve-03 §1.12, §5.3 |
  | Git write: retry a workflow run, create a branch | v1.1.48 | resolve-03 §1.12, §5.3 |
  | Git write: pull or merge request tools, revert a commit | v1.1.56 | resolve-03 §1.12, §5.3, §6.1 |
  | Git commit signing | v1.1.68 | resolve-03 §1.12, §2.13, §5.8 |
  | Temporal Cloud (API key) | v1.1.35 | resolve-03 §14.4 |
  | Temporal mTLS | v1.1.36 | resolve-03 §14.6 |
  | Temporal write tools (`allowWrites`) | v1.1.52 | resolve-03 §14.4 |
  | AWS write tools via Satellite | v1.1.65 | resolve-03 §7.8 |
  | LogicMonitor LMv1 auth | v1.1.59 | resolve-04 §1.4.1 |
  | Cribl Search | v1.1.62 | resolve-04 §1.2.10 |

- Satellite health: no health port is given for the Kubernetes Satellite. The ECS Satellite exposes `:13131/live` (HTTP 200). (R: resolve-03 §1.13, §2.11, §18)
- Satellite log messages expected on ECS start-up: `Satellite starting...`, `Connected to Resolve SaaS`, `Integration [name] initialized`, `Health check passed`. (R: resolve-03 §2.11)
- Satellite Kubernetes default integration: the chart creates an in-cluster `k8s` Kubernetes integration by default; defining a `kubernetes` integration skips the default. (R: resolve-03 §1.9)

##### A.1.1.3 Resolve: Satellite integration pattern and values keys

- Every integration is declared under `integrations:` in `resolve-values.yaml`; credentials live in Kubernetes Secrets. (R: resolve-03 §1.9)
- Pattern: (1) create a Kubernetes Secret with credentials; (2) reference it in values; (3) set connection parameters; (4) `helm upgrade`. Resolve auto-creates the integration instance and it is checked on the integrations page. (R: resolve-03 §1.9; resolve-04 §0.1)
- Secret creation shape (Opaque, values under `stringData`), and the generic form `kubectl create secret generic <secret-name> --from-literal=token="<your-api-token>"` (multiple keys via repeated `--from-literal`). Read a value with `kubectl get secret <name> -o jsonpath='{.data.<key>}' | base64 -d`. (R: resolve-04 §0.2; resolve-02 §5.4–5.5)
- Each integration entry carries: `type`, `create: true`, `secretName` or `secret` (inline; Helm creates the Secret), `connection`. Do not set both `secret:` and `secretName:` for the same integration; if neither, no secrets are available at runtime. (R: resolve-03 §1.9; mcp-integrations via resolve-03 §15.7)
- Integration keys and secret key names by integration (R: resolve-04 §0.2 table):

  | Integration | Values key (`integrations.<key>`) | `type` | Secret key(s) |
  |---|---|---|---|
  | Datadog | `datadogOnPrem` | `datadog` | `apiKey`, `appKey` |
  | Dynatrace | `dynatrace` | `dynatrace` | `apiToken`, `appToken` |
  | Splunk Observability | `splunkObservability` | `splunkObservability` | `token` |
  | Splunk Enterprise | `splunkIntegration` | `splunk` | `token` |
  | Chronosphere | `chronosphereOnPrem` | `chronosphere` | `token` |
  | Wavefront | `wavefrontIntegration` | `wavefront` | `token` |
  | Scalyr | `scalyrOnPrem` | `scalyr` | `token` |
  | Logz.io | `logzioIntegration` | `logzio` | `apiToken` |
  | LogZilla | `logzillaIntegration` | `logzilla` | `apiToken` |
  | Humio | `humioIntegration` | `humio` | `token` |
  | Sumo Logic | `sumologicOnPrem` | `sumologic` | `accessId`, `accessKey` |
  | Kloudfuse | `kloudfuseIntegration` | `kloudfuse` | `username`, `password` |
  | OpenSearch | `opensearchIntegration` | `opensearch` | `token` (bearer or JWT) or `username`, `password` (basic) |
  | VictoriaMetrics / VictoriaLogs | `victoriaMetricsIntegration` | `prometheus` | `token` (Enterprise only) |
  | SolarWinds DPM | `solarwindsIntegration` | `solarwinds` | `token` |
  | ServiceNow | `serviceNow` | `serviceNow` | `clientId`, `clientSecret` |
  | Snowflake | `snowflakeIntegration` | `snowflake` | none; `privateKey` inline in `connection` |
  | LogicMonitor | `logicmonitor-main` (example) | `logicMonitor` | `accessId`, `accessKey` or `apiToken`; optional `requestHeadersOverrides` |
  | Cribl Search | `cribl-search-main` (example) | `criblSearch` | `clientSecret` |
  | Backstage | `backstageIntegration` | `backstage` | `token` |
  | Glean (MCP) | `glean` (example) | `mcpIntegration` | `token` under `secret:` |

  (R: resolve-04 §0.2)

- Integration block examples from resolve-03 §1.9 (keys as written): Kubernetes `kubernetes` with `namespaceIncludeList`, `enableAuditLogging`, `contextName`, `environment`; Prometheus `prometheus` with `url`, `serviceMapEnabled`; Grafana alerts `grafana` with `url`, `alertScrapingEnabled`; Elasticsearch `elasticsearch` with `url`, `indexAllowList`; Datadog `datadog` with `site`, `redactionConfig.enabled`, `redactionConfig.targetJsonPaths`; Splunk `splunk` with `url`; Grafana on-prem `grafana` with `url`, `useGrafanaProxy: true`, `linksDomainOverride`; Git `git` with `authConfigs`, `disableWrites`; CloudWatch `cloudwatch` with `region`, `logGroupName`; Azure `azure` with `tenantId`, `clientId`, `subscriptionIds`, `resourceGroups`, `logAnalyticsWorkspaceIds`; GCP `gcp` with `projectId`, `cli.enabled`, `resourceNames`, `workloadIdentityConfigJson`; Temporal `temporal` with `address`, `namespaces`, `apiKey`, `allowWrites`, `remoteConfigKey`, `tlsServerName`; MCP `mcpIntegration` with `mcpServerUrl`, `authMethod`, `token`, `toolCallTimeoutMs`, `oidcAuthData`, `customAuthData`. (R: resolve-03 §1.9)
- Resolve reference-schema types (from the Resolve Satellite reference page, a different key set from the examples above; see Part C). Each row: key, `type`, notable connection fields.

  | Key | `type` | Connection fields named |
  |---|---|---|
  | `alertManagerOnPrem` | `alertManager` | `labelFilters` (name, operation, values), `datasourceUid`, `multiTenantScopes`, `alertRulesApiHost`, `requestHeadersOverrides`, `url` |
  | `awsOnPrem` | `aws` | `region` (enum), `accessKeyId`, `secretAccessKey`, `logGroupName` |
  | `chronosphereOnPrem` | `chronosphere` | `url`, `alertScrapingFilters`, `dashboardAllowList` (all allowed if unset) |
  | `datadogOnPrem` | `datadog` | `apiKey`, `appKey`, `site`, `serviceMapEnabled`, `attachServiceMapNodesToEnvironment`, `alertScrapingEnabled`, `alertFilters` (operation, tags, notificationPolicies), `redactionConfig` |
  | `dnstap` | (no type) | `ignoreExternalIPs` (default false) |
  | `elasticsearchOnPrem` | `elasticsearch` | `url`, `indexAllowList` (all if unset) |
  | `gcp` | `gcp` | `resourceNames`, `projectId`, `workloadIdentityConfigJson` |
  | `grafanaOnPrem` | `grafana` | `alertScrapingEnabled`, `alertScrapingFilters`, `alertScrapingApi` (default `provisioning-api`), `includeDatasources` / `excludeDatasources` (not both), `datasourceOverrides`, `linksDomainOverride`, `requestHeadersOverrides`, `url`, `useGrafanaProxy` |
  | `gitOnSatellite` | `git` | `remoteURLs` |
  | `kubernetesOnPrem` | `kubernetes` | `namespaceIncludeList` (comma-separated; all if empty) |
  | `lokiOnPrem` | `loki` | `datasourceUid`, `multiTenantScopes`, `alertRulesApiHost`, `requestHeadersOverrides`, `url` |
  | `prometheusOnPrem` | `prometheus` | `alertRulesApiHost`, `serviceMapEnabled`, `serviceMapFilters`, `datasourceUid`, `multiTenantScopes`, `requestHeadersOverrides`, `url` |
  | `scalyrOnPrem` | `scalyr` | `url`, `redactionConfig` |
  | `splunkOnPrem` | `splunk` | `url`, `redactionConfig` |
  | `sumologicOnPrem` | `sumologic` | `accessId`, `accessKey`, `url` (enum) |
  | `tempoOnPrem` | `tempo` | `datasourceUid`, `multiTenantScopes`, `alertRulesApiHost`, `requestHeadersOverrides`, `url` |
  | `toolCallOnPrem` | `toolCall` | `toolCallType` (enum), `requestConfig` (method enum, url, responseFormat enum, filters), `transformSchema` |

  (R: resolve-01 §12.1). Notes from the same section: `requestAdditionalHeaders` is deprecated across types in favour of `requestHeadersOverrides`; `multiTenantScopes` takes `requestHeaderKey` and `requestHeaderValues`; most enum values are shown as `<enum>` with no list, and `toolCallType`, `requestConfig.method`, `responseFormat` and `sumologic.url` are unspecified. (R: resolve-01 §12.2)

- Datadog `appKey` scopes listed by the reference schema: `apm_service_catalog_read`, `apm_api_catalog_read`, `apm_pipelines_read`, `apm_read`, `dashboards_read`, `metrics_read`, `monitors_read`, `timeseries_query`, `logs_read_data`, `events_read`. (R: resolve-01 §12.2)
- Datadog `site` takes the domain only (e.g. `datadoghq.com`), not a URL. Datadog `alertFilters.tags` empty matches all; `notificationPolicies` empty matches all; regex allowed. (R: resolve-01 §12.2)
- Grafana `alertScrapingApi` default `provisioning-api`. (R: resolve-01 §12.2)
- Kubernetes `inferApplications` (values under the Kubernetes integration): `enabled`, `applicationNameJsonPaths` (ordered JSON paths, bracket notation, and `+` concatenation). Used to create Application entities without manual setup. (R: resolve-01 §11)
- Config reload: the research conflicts on whether a values change needs a Satellite restart. See Part C, item C-SAT-2.

##### A.1.1.4 Resolve: Satellite secrets, TLS, redaction and access controls

- Secret mount: "The Satellite mounts these secrets as files at `/etc/secrets/<secret-name>/`." The MCP page and the AKS page use `/etc/secrets/<integration-name>/`. See Part C, item C-SAT-3. Each key becomes a file. At runtime, mounted secrets are merged into the connection object as top-level properties (so `$.token` resolves to the `token` key). (R: resolve-03 §1.9, §15.7)
- Secret management guidance: production uses Kubernetes Secrets with etcd encryption at rest, or AWS Secrets Manager, HashiCorp Vault, Azure Key Vault (and Google Secret Manager on the Git page). Rotation is by updating the secret, with no downtime. (R: resolve-03 §1.10, §19.1 #12; resolve-02 §5.1–5.3)
- Secret types named by the Satellite (R: resolve-03 §1.11 secret-key table):

  | Secret key | Used by |
  |---|---|
  | `kubeconfig.yaml` | Kubernetes integration with a kubeconfig |
  | `kubeconfig` (inline) | AKS per-cluster integration |
  | `token` (top-level) | Grafana service account token; Elasticsearch API key |
  | `clientSecret` | Azure app registration secret |
  | `accessKeyId`, `secretAccessKey` | CloudWatch via Satellite (static AWS keys) |
  | `apiKey`, `appKey` | Datadog (AWS Secrets Manager JSON form) |
  | `commitSigningPrivateKey` | Git commit signing |
  | `tokenAuthCredentials`, `gheAuthCredentials`, `trustedCertificateOverrides` | Git |

- `configOverride` (default `false`): when false, all changes need Helm updates ("No remote configuration tampering is possible"). When true, admins can edit integration settings in the Resolve web UI; documented as "for testing and development, not recommended for production". The second section says when disabled the edit-config option is hidden. (R: resolve-03 §1.10)
- `domainAllowList` (array of domain strings, wildcards such as `*.example.com`): every HTTP request URL is validated before execution; a disallowed domain throws an error. Empty or undefined = all domains permitted (default). Applies to HTTP-based integrations. (R: resolve-03 §1.10)
- `integrationScopes`: a sibling of `connection`, keyed by Resolve team IDs, each `enabled: true|false`. A team set to `false` cannot use the integration; teams set true and teams not listed are enabled by default. The UI locks these controls. Team-specific connection overrides stay editable and survive re-registration. To return control to the UI, remove the block and run `helm upgrade`; the UI then starts from the last stored scoped settings. (R: resolve-03 §1.9)
- Audit logging (`connection.enableAuditLogging: true`): records request method, URL, request body, response status code, integration key and success or failure for every HTTP request to an external integration. Each record is tagged `"audit": true`. View with `kubectl logs statefulset/resolve-satellite --tail=100 | grep '"audit":true'`. (R: resolve-03 §1.10)
- Integration Access Logs (Satellite only): records outbound API requests by the Satellite during autonomous execution and human-in-the-loop investigations. Fields: integration and endpoint, HTTP method and status code, request and response sizes, success or failure, sanitized metadata. Each record carries `audit: true`; key fields `integrationKey`, `method`, `baseUrl` (no query parameters), `statusCode`, `result` (`success`|`error`), `requestBodyBytes`, `responseBodyBytes`. Access is stdout/stderr or OTLP only; not in the Audit Logs API and not retained by Resolve. "Audit logs never capture authentication secrets or tokens used in request headers." (R: resolve-02 §2.6)
- OTLP export of Integration Access Logs: both `OTLP_LOGGING` (OTLP only) or `OTLP_AND_CONSOLE_LOGGING` (OTLP and stdout/stderr) set to `"true"`, plus a receiver URL `OTLP_LOGS_RECEIVER_URL` (falls back to `OTLP_RECEIVER_URL`). Endpoint `{URL}/v1/logs`, protocol OTLP HTTP/JSON. If neither URL is set, OTLP export is disabled. (R: resolve-02 §2.6)
- HTTPS client certificates at integration level: `httpAgentCertificate` (CA to verify the server), `httpAgentClientCert` (client cert, mTLS), `httpAgentClientKey` (client key). Each is raw PEM or a file path. File-path keys `httpAgentCertificatePath`, `httpAgentClientCertPath`, `httpAgentClientKeyPath` sit at integration level, beside `secretDir` and `connection`. (R: resolve-03 §1.10)
- Non-root (recommended): pod-level `runAsNonRoot: true`, `runAsUser: 1000`, `runAsGroup: 1000`, `fsGroup: 1000`; container-level `allowPrivilegeEscalation: false`, `capabilities.drop: [ALL]`. (R: resolve-03 §1.10)
- Redaction at the Satellite (`connection.redactionConfig`): `enabled: true` and `targetJsonPaths` (JSON paths); matched values are masked before transmission. Example paths `$.tags.user_email`, `$.attributes.customer_name` (Datadog). Supported in Datadog, Scalyr, Splunk. (R: resolve-03 §1.10; resolve-02 §4.5)
- Secret-manager and ingest-token guidance in the Resolve UI: ingest tokens are created under "Ingest Tokens" in the Resolve UI. (R: resolve-05 §7.2)

##### A.1.1.5 Traversal: SaaS, Connector and BYOC

- Traversal does not install anything on the customer's hosts, applications or production services. The optional Connector and Processor are services the customer deploys and manages. (T: traversal-03 §8.4; traversal-01 §1.2.1)
- Three deployment options: multi-tenant SaaS; single-tenant SaaS (dedicated deployment); BYOC (bring your own cloud). (T: traversal-03 §1.1.2)
- SaaS (multi-tenant): direct integrations reach the customer's services over the internet; external ingress from Connectors and Processors uses mTLS. (T: traversal-03 §1.1.3, §1.1.1)
- Single-tenant SaaS: "external ingress from Connectors and Processors, including telemetry, uses mTLS by default. Dedicated ingress at the customer's domain." (T: traversal-03 §1.1.4)
- BYOC: private sources are reached via the Connector plus dedicated PrivateLink service endpoints; deployment and operational access is through a cross-account IAM AssumeRole scoped to the dedicated account; if the Slack integration is used, inbound webhooks from Slack to the BYOC API must be allowed, typically `https://slack.<customer>.traversal.com`. (T: traversal-03 §1.1.5, §1.3.2, §1.3.5)
- Connector architecture: pull-based and outbound-only. The Connector initiates a persistent, bidirectional, encrypted tunnel to the Edge Controller (SaaS control plane, or the BYOC deployment). No inbound firewall rules are needed. (T: traversal-03 §1.1.6; traversal-02 §Connector, changelog [78])
- Connector components: "Traversal Connector | Customer environment | Initiates the outbound tunnel; executes HTTP requests against internal services". (T: traversal-03 §1.1.6)
- Tunnel is outbound mTLS: the Connector authenticates with a client certificate and verifies the controller with a trusted CA certificate. The tunnel can go through a PrivateLink service endpoint. Forward proxy: an HTTP CONNECT proxy is supported. (T: traversal-03 §1.1.6)
- Connector listening: "Only listening port: an internal health-check endpoint for the orchestrator's readiness checks." It does not accept external traffic. (T: traversal-03 §1.1.6; setup note C14 in §10 of the same file)
- Destination control: organization administrators configure the integration destinations the Connector calls. Network controls decide which HTTP(S) destinations it can reach, including redirect targets. (T: traversal-03 §1.1.6)
- Restricting egress: Kubernetes `NetworkPolicy` restricts by pod, namespace or IP CIDR only where the cluster's network plugin enforces it; hostname (FQDN) rules need an FQDN-aware policy, egress gateway or firewall. (T: traversal-03 §1.1.6, §2.8)
- No data persistence: "stateless, transient forwarding". Responses covered by a redaction rule are buffered in memory, not stored or logged. (T: traversal-03 §1.1.6, §6.10)
- Connector's only other outbound connection is `telemetry.<deployment_name>.traversal.com` for its own OTLP metrics, traces and logs; no customer data in telemetry, only tunnel status, latency and error rates. (T: traversal-03 §1.1.6)
- Connector setup (SaaS, Helm, recommended):
  - Prerequisites: Kubernetes cluster with Helm 3.14 or later, or a host with Docker or another container runtime; `openssl` 1.1.1 or newer; outbound to the Edge Controller and telemetry endpoint on port 443; organization admin in the web app. (T: traversal-03 §2.1)
  - Location: profile (bottom of left nav) > **Settings** > **Infrastructure** > **Connectors** > **Add connector**. (T: traversal-03 §2.2)
  - Step 1: enter name and description. The app assigns a connector ID (UUID). (T: traversal-03 §2.2)
  - Step 2: generate key and certificate on the customer's machine, so the key never leaves the environment: `openssl ecparam -name prime256v1 -genkey -noout -out traversal-connector-<id>.key`, then `openssl req -new -key ... -out ....csr -subj "/" -addext "subjectAltName=URI:spiffe://traversal.com/tenant/<org_id>/<org_name>"`. Upload the `.csr` only. (T: traversal-03 §2.2)
  - CSR rules enforced by the app: PEM, 64 KiB or smaller; NIST P-256 (`prime256v1`) EC key, RSA rejected; SHA-256, SHA-384 or SHA-512 signature; empty subject; exactly one extension, a single SAN URI matching the one the app shows. (T: traversal-03 §2.2)
  - Certificates valid one year; a connector can have up to two active certificates at a time. (T: traversal-03 §2.2)
  - Step 3: download `client.crt`; the app generates the install command with the chart or image version pinned. Status: **Waiting for connection**, **Offline** or **Online**. Ready when **Online**. (T: traversal-03 §2.2)
  - Helm chart: public OCI artifact `oci://registry-1.docker.io/traversalext/traversal-connector-charts`; image `traversalext/traversal-connector` (public, multi-platform `linux/amd64`, `linux/arm64`); source `InteractionLabs/traversal-connector` (open source). The chart creates the `traversal` namespace with `--create-namespace`. (T: traversal-03 §2.3, §2.4)
  - Chart 0.10 and later require `pipes.*` trust values; chart 0.10.3 and later mount cert and key from a Kubernetes Secret as files and need connector image 0.10.3 or later. `podSecurityContext.fsGroup` must stay set (chart default `65532`). GitOps (Argo CD, Flux) and internal registry mirrors are supported. Pods connect within seconds; a readiness probe gates traffic. (T: traversal-03 §2.3)
  - Docker form: requires `TRAVERSAL_CAPABILITY_*` variables from version 0.10; `--user` maps the host user; rootless Docker uses `--user 0:0`; Podman needs `--userns=keep-id`, and `,relabel=private` on SELinux hosts. Health endpoints `/healthz` and `/readyz` on `HTTP_PORT` (default `8080`). (T: traversal-03 §2.4)
  - Connector reads files at start-up; restart after replacing them. (T: traversal-03 §2.4)
- Connector configuration reference (key settings and defaults):

  | Helm key | Env var | Default | Meaning |
  |---|---|---|---|
  | `envName` | `ENV_NAME` | none | Label tagging metrics, logs, traces (e.g. `acme-prod`) |
  | `connectorID` | `TRAVERSAL_CONNECTOR_ID` | none | Lower-case UUID; sent as header `X-Traversal-Connector-ID` |
  | `controllerURL` | `TRAVERSAL_CONTROLLER_URL` | none | `https://edge.<base-domain>`, no path |
  | `controllerTLS.certPEM`, `controllerTLS.keyPEM` | `TLS_DIR` | none | Client cert and key; leaf first, then intermediates |
  | `controllerTLS.existingSecret` | n/a | none | Secret with `tls.crt`, `tls.key`, optional `ca.crt` |
  | `controllerTLS.caPEM` | `ca.crt` in `TLS_DIR` | system trust | CA for the control plane |
  | `pipes.trustedRoots.current` / `pipes.capabilityKeys`, `pipes.capabilityIssuer` | `TRAVERSAL_CAPABILITY_ROOTS` / `_KEYS`, `TRAVERSAL_CAPABILITY_ISSUER` | none | Required from chart and image 0.10 |
  | `otel.metricsEndpoint`, `otel.tracesEndpoint`, `otel.logsEndpoint` | `OTEL_EXPORTER_OTLP_*_ENDPOINT` | none | Connector's own telemetry; required unless disabled |
  | `otel.protocol` | `OTEL_EXPORTER_OTLP_PROTOCOL` | chart 0.11.0+ `http/json` (HTTPS 443); earlier charts `grpc` on 4317 | `grpc` or `http/protobuf` = gRPC |
  | `otel.sidecar.enabled` | n/a | `true` | Helm forwarder (Alloy); `false` exports directly |
  | `otel.sidecar.image` | n/a | `traversalext/alloy` | Override for mirrors |
  | `disableTelemetry` | `TRAVERSAL_DISABLE_TELEMETRY` | `false` | "highly discouraged" |
  | `proxyURL` | `EGRESS_PROXY_URL` | none | HTTP forward proxy; must start `http://`; must not intercept TLS |
  | `upstreamTLS.caPEM` | `UPSTREAM_TLS_CA_BASE64` | system trust | PEM CA for internal services |
  | `upstreamTLS.existingSecret` | n/a | none | Secret key `ca.crt`; pod won't start until it exists |
  | `upstreamTLS.caFile` | `UPSTREAM_TLS_CA_FILE` | none | Mutually exclusive with the base64 variable |
  | n/a | `UPSTREAM_TLS_VERIFY` | `true` | Verify upstream TLS |
  | n/a | `HTTP_PORT` | `8080` | Health-check port |
  | n/a | `REQUEST_TIMEOUT` | `60s` | Per-request timeout |
  | `maxRequestBodySizeMB` | `MAX_REQUEST_BODY_SIZE_MB` | `32` | Max request body sent upstream |
  | `maxResponseBodySizeMB` | `MAX_RESPONSE_BODY_SIZE_MB` | `32` | Max upstream response; applies to redaction-covered hosts only |
  | `maxDecodedResponseBodySizeMB` | `MAX_DECODED_RESPONSE_BODY_SIZE_MB` | `256` | Max response after decompression; same scope |
  | `terminationGracePeriodSeconds` | `TRAVERSAL_TERMINATION_GRACE_PERIOD_SECONDS` | `45` | Whole seconds, 16 to 86400; drain = value minus 15 s |
  | n/a | `TRAVERSAL_PIPES_DRAIN_GRACE` | `30s` | Sets drain directly; shorter wins |
  | `podDisruptionBudget.enabled` | n/a | `true` | `false` renders no PDB |
  | `podDisruptionBudget.maxUnavailable` | n/a | `25%` | Rounded up |
  | `replicaCount` | n/a | `5` | Replicas |
  | n/a | `ENV_LEVEL` | `production` | `production` or `development`; switches log format and relaxes telemetry and https requirements; does not change log verbosity |
  | n/a | `TRAVERSAL_TUNNELS_COUNT` / `TRAVERSAL_PIPES_MAX` | `2` (max 8) / `200` | Replacements for removed variables from 0.10.0 |

  (T: traversal-03 §2.5; removed since 0.10.0 with no effect: `MAX_TUNNELS_ALLOWED`, `MAX_CONCURRENT_REQUESTS`, `RECONNECT_INTERVAL`, `MAX_BACKOFF_DELAY`, `TLS_SERVER_NAME`)
- Connector telemetry: from connector 0.11.0 telemetry uses OTLP/HTTP on port 443; earlier and OTLP/gRPC configured connectors use 4317. Endpoints must be `https://` with a host; plain `http://` only for loopback. The Connector exits at start-up if an endpoint is unset or invalid, unless telemetry is disabled or `ENV_LEVEL=development`. (T: traversal-03 §2.6; traversal-02 changelog [5])
- Connector shutdown: on stop it stops accepting new pipes, tells clients on open pipes to stop sending, and Traversal routes the next request to another replica. From connector 0.12.0 an idle connector stops at once and only in-flight requests are waited for. (T: traversal-03 §2.9; traversal-02 changelog [1])
- Connector health page: profile > **Settings** > **Infrastructure** > **Connectors** > connector > info icon next to status > **Connector health**. Metrics shown: **Active tunnels** (0 = not connected), **Requests (last hour)**, **% successful**. "Online doesn't mean healthy." (T: traversal-03 §2.11.1)
- Connector status meanings: **Online** (connected and working); **Waiting for connection** (never connected; persistent means blocked); **Offline** (connected before, dropped). (T: traversal-03 §2.11.1)
- Connector failure patterns: `NO_ACTIVE_TUNNEL` or 503 across integrations means the Edge has no tunnel for the connector; run more than one replica. Several integrations failing together points at the Connector. A certificate error from an internal system is fixed by adding a CA via `upstreamTLS`. (T: traversal-03 §2.11.2; setup troubleshooting)
- Connector certificate expiry: a connector that goes Offline after working usually has an expired one-year certificate; regenerate key and CSR in the app and redeploy. (T: traversal-03 §2.11.2)
- Connector release verification: images signed with Cosign; public key from `https://raw.githubusercontent.com/InteractionLabs/traversal-connector/${VERSION}/cosign.pub`; chart checksum `.sha256` from GitHub releases; SBOM and provenance attestations. (T: traversal-03 §2.10)
- PrivateLink: connect the environment to Traversal over AWS PrivateLink. Four endpoint services: `api`, `app`, `edge` (Connector) and `ingest` (Processor). Traffic stays on the AWS backbone. (T: traversal-03 §4.1; traversal-02 changelog [77]; traversal-03 §4.5 DNS model)
- Processor (inbound log ingestion; separate from the Connector): runs in the customer cluster, redacts before forwarding. Setup location: **Settings** > **Infrastructure** > **Processors** > **Add processor**; requires organization admin; `traversal` namespace must already exist; image `traversalext/traversal-processor` (private); chart `oci://registry-1.docker.io/traversalext/traversal-processor-charts` (public). (T: traversal-03 §3.1–3.2; traversal-02 changelog [38], [52], [79])
- Processor ingestion paths: Splunk HEC (always on the main ingest port 3000, chart 0.8.2 or later; `POST /services/collector`, `POST /services/collector/event`, health `GET /services/collector/health` and `/health/1.0`; max 10,000 events per batch; tokens not validated, so restrict by network; `/raw` and `/ack` return 404) and log ingestion from Amazon SQS (off by default; chart 0.5.0 or later; sidecar polls the queue; NDJSON messages; required permissions `sqs:ReceiveMessage`, `sqs:DeleteMessage`, `sqs:GetQueueAttributes`, `sqs:ChangeMessageVisibility`; credential routes EKS Pod Identity, IRSA or a Kubernetes Secret). (T: traversal-03 §3.10–3.11)
- Processor sizing: `normal` plus SQS adapter = 6 cores and 5 GiB (`c8g.2xlarge`); `large` plus adapter = 11 cores and 11 GiB (`c8g.4xlarge`). (T: traversal-03 §3.10)
- Processor log senders not supported: Splunk universal and heavy forwarders (S2S, raw TCP, syslog); route those through Cribl Stream or Vector. (T: traversal-03 §3.11)
- Traversal egress IP allowlists (published as stable but "may change"): direct integrations from the SaaS: `50.112.45.78`, `35.162.155.1`, `52.43.83.98`; Connector: `edge.traversal.com` IPs `44.254.181.73`, `16.148.183.36`, `54.71.194.238`; `telemetry.traversal.com` IPs `184.33.54.68`, `44.230.130.223`, `100.22.80.68`; Processor: `ingest.traversal.com` IPs `52.13.31.181`, `16.146.208.114`, `44.241.232.92`. The lists do not apply to single-tenant SaaS and BYOC. (T: traversal-03 §5.1–5.4)
- Connector egress requirement: HTTPS/mTLS to the controller URL and telemetry endpoint on 443. (T: traversal-03 §5.5)
- Traversal-side allowlist requirements named by the integration pages: ServiceNow allows `3.16.200.209/32` for the Resolve cloud only (Satellite connections come from the customer's own infrastructure) (R: resolve-04 §5.1); Snowflake network policy must allow ResolveAI cloud or Satellite egress IP (R: resolve-04 §1.3.2); Splunk Cloud port 8089 must be allow-listed for Traversal's IPs (T: traversal-04 §2.3.4); ClickHouse Cloud IP access list must include Traversal's IPs (T: traversal-04 §2.3.5); Traversal's IP addresses for allow-listing are referenced on a page not in the research (T: traversal-04 §10.2).

#### A.1.2 Authentication types

- Resolve authentication families used by integrations:

  | Family | Used for | Source |
  |---|---|---|
  | API key or API token (single value) | Datadog (apiKey+appKey pair), Splunk Observability (Org Access Token), Dynatrace (Access and Platform tokens), Chronosphere (service account API token), Wavefront (API token, bearer), Humio (API token, bearer), Logz.io (API token), LogZilla (user API token), Scalyr (API key), Sumo Logic (Access ID and Access Key), Catchpoint (API key and secret), SolarWinds (API token), Cribl Search (client ID and secret), Honeycomb (Configuration Key), New Relic (User API key), Sentry (Personal Token), Elasticsearch (encoded API key), ClickHouse (username and password), Glean (user-scoped Client API token), Backstage (static token scoped to the catalog plugin), incident.io (API key), PagerDuty (API token), Rootly (Global API key), LaunchDarkly (API access token), Linear (personal API key) | resolve-04 §1 |
  | Service account token (Grafana) | Grafana Viewer role; Editor for writes | resolve-04 §1.1.2; resolve-03 §12.2 |
  | OAuth 2.0 browser flow | Atlassian MCP (OAuth 2.1), Linear MCP, Notion MCP, MCP servers with OAuth 2.0 | resolve-04 §5.2, §5.3, §6.1; resolve-03 §15.4 |
  | OAuth client (client credentials) | ServiceNow (client credentials or password grant), Dynatrace Platform (OAuth client), AppDynamics (API client), OIDC for MCP | resolve-04 §5.1; resolve-03 §15.4 |
  | Cross-account IAM role with External ID | AWS read role, CloudWatch, EKS | resolve-03 §7.4; traversal-04 §3.1 |
  | Workload Identity Federation | Azure (Entra managed identity or app registration); GCP (AWS identity or Satellite Kubernetes SA) | resolve-03 §9.2, §10; traversal-04 §3.2.1 |
  | Service account key JSON | GCP | resolve-03 §9.2 Option 1 |
  | mTLS client certificate | Temporal (mTLS), ClickHouse via mTLS proxy, Traversal Connector certificate | resolve-03 §14.6; resolve-04 §1.3.1; traversal-03 §2.2 |
  | JWT | OpenSearch (JWT, OpenSearch 2.11 or later) | resolve-04 §1.2.3; traversal-04 §2.3.3 |
  | GitHub App | GitHub (Resolve-managed or BYO), GHE | resolve-03 §5.2, §6 |
  | Username and password | Splunk Enterprise (service account), Elasticsearch, Kloudfuse, OpenSearch (basic); Traversal: Splunk, Elasticsearch, OpenSearch, Grafana (not with SSO), Jira Data Center, Confluence Data Center, Mimir and Loki (optional basic/bearer) | resolve-04 §1.2.1, §1.2.3, §1.4.3; traversal-04 §2.1.4, §2.2, §2.3, §6.1, §6.3 |
  | Basic auth | Prometheus (Grafana Cloud basic auth), Mimir | traversal-04 §2.2.1 |

- Traversal authentication families used by integrations:

  | Family | Used for | Source |
  |---|---|---|
  | API key (identifies the org) plus Application key | Datadog | traversal-04 §2.1.1 |
  | Bearer token | Grafana (service account token), Splunk, Tempo, Loki, Mimir, Alertmanager, Prometheus (other cloud), OpenSearch | traversal-04 §2 |
  | Basic | VictoriaMetrics; Mimir; Prometheus Grafana Cloud | traversal-04 §2.2 |
  | Personal access token (PAT) | GitHub (classic or fine-grained), GitLab (PAT, project or group token), Azure DevOps (PAT only; username and password not accepted) | traversal-04 §3.2.2, §4.1, §4.2 |
  | Atlassian API token | Jira Cloud, Confluence Cloud | traversal-04 §6.1, §6.3 |
  | Internal integration token | Notion | traversal-04 §6.4 |
  | Personal API key | Linear (`lin_api_`) | traversal-04 §6.2 |
  | OAuth Bearer API token | ThousandEyes | traversal-04 §7.2 |
  | Personal auth or internal integration token | Sentry (internal integration recommended) | traversal-04 §2.6.1 |
  | OAuth client credentials, OAuth password grant, basic, API key header | ServiceNow | traversal-04 §5.4 |
  | Classic API token plus OAuth 2.0 client | Dynatrace (Classic and Platform) | traversal-04 §2.1.2 |
  | OAuth client | AppDynamics | traversal-04 §2.1.3 |
  | Cross-account IAM role via STS with ExternalId | AWS Account, CloudWatch, EKS | traversal-04 §3.1, §3.3.1 |
  | Workload identity federation (Kubernetes OIDC) | Azure CLI + Monitor | traversal-04 §3.2.1 |
  | ServiceAccount TokenRequest or static bearer | Kubernetes | traversal-04 §3.3.1 |
  | GitHub App installation | GitHub | traversal-04 §4.1 |
  | Read Scaling access token | MotherDuck | traversal-04 §7.1 |
  | Slack app install; Teams app package with RSC | Slack; Microsoft Teams | traversal-04 §8.1, §8.2 |
  | Connector client certificate (SPIFFE SAN) | Connector to controller | traversal-03 §2.2 |

- Traversal OAuth and token-handling details for MCP: OAuth 2.0 authorization-code flow with PKCE (RFC 7636) and Dynamic Client Registration (RFC 7591); discovery via RFC 9728 and RFC 8414; access and refresh tokens stored encrypted and refreshed automatically; authorization and token endpoints must use HTTPS. (T: traversal-04 §9.1)

#### A.1.3 Read and write access

##### A.1.3.1 Resolve: tool types, permission values and where they apply

- Two kinds of tools: **read tools** (fetch data during investigations; take no actions) and **write tools** (act in an integration, e.g. open a pull request, run a workflow, page someone, including tools that delete). (R: resolve-02 §1.1)
- Permission values (UI labels): **Blocked** (Resolve cannot see or use the tool); **Needs approval** (a person must approve each use); **Always allow** (Resolve uses the tool as needed). (R: resolve-02 §1.2)
- Which permission a tool type can take:

  | Tool type | Blocked | Needs approval | Always allow |
  |---|---|---|---|
  | Read tool of a built-in integration (e.g. Datadog, Temporal) | Yes | No | Yes |
  | Write tool of a built-in integration | Yes | Yes | Yes, except a few (example: alert threshold changes) |
  | Any tool of an MCP integration | Yes | Yes | Yes |

  (R: resolve-02 §1.3)
- Built-in read tools never wait for approval. Start as Always allow. Block one to keep Resolve away from that data. (R: resolve-02 §1.3)
- A few tools cannot be changed (example: in Slack Resolve can always read the thread it was mentioned in and send and edit its own messages). A permission a tool cannot take is greyed out with a hover reason. (R: resolve-02 §1.3)
- Scope levels, most specific wins: Task override > team override > organization default. Only admins can change the organization default and team overrides. (R: resolve-02 §1.4)
- Team override: "Disable the integration for a team" removes the team's access. If enabled, any tool's permission can change for that team; other tools keep the organization default. Teams with overrides are listed first with a count. Team overrides apply to investigations of that team's alerts and to chats and Tasks started by its members. (R: resolve-02 §1.5)
- Task override: set when a Task is set up; can make a tool less permissive but not more. Admins can set any permission on a Task (the page leaves "your Task" for non-admin users unclear). (R: resolve-02 §1.6)
- Unknown tools: "It blocks tools it does not recognize. It treats an MCP tool as a write tool unless it can confirm the tool only reads, and new write tools start at Needs approval." (R: resolve-05 §4 Actions page, product__actions)
- Policy hierarchy as stated on the actions page: each team sets every tool to Blocked, Needs approval or Always allow. "The most specific level applies, in the order task, team, organization and the tool's default. Only an organization admin can make a task less strict than the levels above it." (R: resolve-05 §4 Actions page)
- Enforcement: "Enforced in code. The agent can request an action. It cannot approve one, change the policy or skip review." Rules are checked "before every execution, not through instructions in the prompt." (R: resolve-05 §4)
- Turning on write tools: integrations are read-only until write access is granted by following the steps on the integration's page: usually credentials with write access and sometimes a connection setting; then each write tool's permission is set on the integration page. (R: resolve-02 §1.9)
- Connection-level write switches: Git `disableWrites`; Temporal `allowWrites` ("Resolve writes only to connections that set it, and only to the namespaces listed on that connection"); AWS write role ARN (empty = read-only connection). (R: resolve-03 §5.4, §14.3, §7.4)

##### A.1.3.2 Resolve: MCP tool classification and approval flow

- Resolve sorts each MCP tool into read or write at connect time and again when the server changes the tool. Classification uses annotations:

  | `readOnlyHint` | `destructiveHint` | Resolve treats the tool as |
  |---|---|---|
  | `true` | not set or `false` | Read tool |
  | `true` | `true` | Read or write, as Resolve determines |
  | `false` | any | Write tool |
  | not set | any | Read or write, as Resolve determines |

  (R: resolve-02 §1.7; resolve-03 §15.5)
- When in doubt Resolve treats the tool as a write tool; it decides from the tool's name, description and input parameters. After classification, a tool gets the default for its kind until an admin changes it. (R: resolve-02 §1.7)
- `tools/list` annotations used: `readOnlyHint` and `destructiveHint`. `title` and `outputSchema` are accepted but unused. (R: resolve-03 §15.2)
- Approval flow (R: resolve-02 §1.8):
  1. Resolve decides an action would help, requests it with the reason and exact change. It never requests a Blocked tool.
  2. Permission check: Needs approval puts the request on an approval card (web app, Slack or Teams); Approve runs the action; Reject changes nothing. Always allow runs without waiting.
  3. The action runs as the tool's **Runs as** identity.
  4. The request, decision and result are recorded in Action History.
  - Each approval covers only the one change shown; permissions are checked again at approval and again before the run.
- Resolve-side approval expiry: not stated in the Resolve research. Traversal side: one hour (see A.1.3.4).
- Runs as (R: resolve-02 §1.10):
  - Default: the integration's shared credentials.
  - Exception: App for GitHub only; an action that needs approval can run as the approver. The action can do only what both the GitHub App and the approver are allowed to do. The approver signs in with GitHub OAuth on first approval. The user token is stored encrypted for at most 8 hours; no refresh tokens are kept. If the approver has not connected GitHub, the action does not run; Resolve never falls back to shared credentials. If GitHub refuses the approver, nothing changes and the request is recorded as denied. An action whose tool is Always allow always uses shared credentials. Per-user credentials work on github.com only.
  - Audit field `credential_used`: `shared` or `user`.
- Limiting reach: Resolve can change only what the integration's credentials allow; blocks apply to the whole organization, one team, or one Task. (R: resolve-02 §1.11)
- Action History: admin-only page `agent.resolve.ai/admin/actions`; lists what Resolve requested, why, who approved or rejected, the result and the source investigation. Action History's Proposal ID equals the `action_id` in audit events. (R: resolve-02 §1.12)

##### A.1.3.3 Resolve: Read-only defaults and write-capable integrations

- Resolve "Read-only access to the minimum data needed" and "Read-only by default" on the site; "Access is read-only until you widen it". (R: resolve-05 §7.1; resolve-06 §1.4.1, §6.6)
- Integrations that Resolve can write to (named by the actions page): AWS, GitHub, Temporal and LaunchDarkly, and any MCP server connected. (R: resolve-05 §4 Actions page)
- Integrations that the research documents with write tools: Git and GitHub App (PR, branch, revert, workflow runs, reply to threads), AWS (Support case, ECS and ASG scaling, EC2 and RDS restart, Lambda config), Temporal (cancel, pause or unpause schedule, terminate, reset), ServiceNow (create and update incidents, work notes), PagerDuty (page, acknowledge, resolve, note, escalate, reassign), Grafana (silences, alert threshold, dashboards, IRM paging), Datadog (monitor threshold; On-Call routing), Linear (issues, projects, documents, labels), Notion (pages and databases), Atlassian (Jira and Confluence create, edit, comment, transition), LaunchDarkly (flag toggles, rollout, targets, approvals), incident.io (incidents, alerts, status page, schedule override), Slack (its own messages and reactions, pins, canvases, invites, topic), Teams (its own messages; delete requires approval), MCP servers (depends on the server), Glean (artifacts, memory). (R: resolve-03 §5.3, §6.3, §7.3, §14.3; resolve-04 §1.1.1–1.1.2, §3.1.2–3.1.5, §4.1, §5.2–5.3, §6.1–6.2; resolve-02 §11.1–11.2, §15)
- Write tools on the **Actions** policy page (defaults): see A.1.3.5.

##### A.1.3.4 Traversal: read-only default and write enablement

- Traversal is read-only by default. Writes happen only when the user gives the connection write access (an "Access level" set to "Read and write", or a token with write scope). Exceptions: Slack and Microsoft Teams, where Traversal posts findings. (T: traversal-04 §0.2; traversal-01 §1.2.1)
- The "Access level" control appears on GitHub, Grafana, Linear, PagerDuty and ServiceNow. Default is stated only for PagerDuty and ServiceNow (Read only). (T: traversal-04 §0.2, §10.2)
- Read-only is stated for MCP servers, with a pointer to the architecture intro; for an MCP server, read-only status depends on the server's tools. (T: traversal-04 §0.2, §10.1)
- Write actions are classed by integration in T4:
  - GitHub: Access level **Read and write** (GitHub App Recommended only): comment on, request changes to, and merge PRs (conflict noted in Part C). Opening PRs: off by default; enable by asking the Traversal team; requires the GitHub App (Recommended) or a PAT that can write; pushes to a `traversal-ai/` branch and opens the PR; "It doesn't merge pull requests." (T: traversal-04 §4.1)
  - GitLab: optional draft merge requests with fixes; off by default; the Traversal team turns it on; requires the `api` scope and a role that can push branches (e.g. Developer). (T: traversal-04 §4.2)
  - Grafana: optional; with the Editor role and Access level Read and write, Traversal can create silences and create and update dashboards. (T: traversal-04 §2.1.4)
  - PagerDuty: API key created with **Full access**; in Traversal set Access level to **Read and write**; each change is made as the person behind it, whose email must match a PagerDuty user. Actions: declare, snooze and resolve incidents. (T: traversal-04 §5.1)
  - ServiceNow: optional; the credential's user needs the `itil` role (or equivalent) and read access to `sys_choice`; leave `snc_read_only` off that user (it blocks every write); Access level **Read and write**. Write scope: create and update incidents. (T: traversal-04 §5.4)
  - Linear: create and update issues; requires the API key's Write permission and Access level Read and write; Traversal acts as the key owner. (T: traversal-04 §6.2)
  - Slack and Teams: post findings. (T: traversal-04 §8.1, §8.2)
  - MCP servers: depends on the server; tools that write must be placed in the server's **Blocked tools** list. (T: traversal-04 §9.1)
  - Traversal "never needs write access" for ServiceNow; the batch POST is the only non-GET call and "creates and modifies no records". (T: traversal-04 §5.4)
- Traversal write-scope rule across integrations: write happens only through a connection with write access (token with write scope, or a write-capable MCP tool). (T: traversal-01 §4.1)
- Slack and Teams permission sets: no write or data-plane access to connected systems granted by the Slack or Teams app. (T: traversal-03 §8.5; traversal-01 §1.2.1)
- Writes for code: "Writes rejected by default; write only if explicitly granted." (T: traversal-03 §8.4)
- Repository checkouts for code integrations run in an ephemeral agent sandbox; customer repository writes are rejected. (T: traversal-02 changelog [35]; traversal-04 §4.1)

##### A.1.3.5 Traversal: Actions policy, approvals and audit

- Actions are changes Traversal can make in other systems during an investigation (declare an incident, create an issue, comment on a PR). (T: traversal-01 §4.1)
- Each action has one organization-wide policy: **Blocked** (does not run), **Ask first** (proposes and waits for approval), **Always allow** (runs without asking). Choosing Always allow prompts a confirmation. The policy applies wherever the investigation started, including Worker investigations. If the action's integration is not connected, the row offers to connect it. (T: traversal-01 §4.3)
- Settings location: profile at the bottom of the left navigation > **Settings > Actions**; tabs **Policies** and **Activity**; only Org admins can see or change a policy. (T: traversal-01 §4.2)
- Default policy table (verbatim from the Traversal actions page):

  | Category | Action | Integrations | Default | Can be set to |
  |---|---|---|---|---|
  | Incident management | Declare an incident | PagerDuty, ServiceNow | Ask first | Blocked, Ask first, Always allow |
  | Incident management | Resolve an incident | PagerDuty | Ask first | Blocked, Ask first, Always allow |
  | Incident management | Update an incident | ServiceNow | Ask first | Blocked, Ask first, Always allow |
  | Incident management | Silence or snooze an alert | Grafana, PagerDuty | Always allow | Blocked, Always allow |
  | Tickets | Create an issue | Linear | Ask first | Blocked, Ask first, Always allow |
  | Tickets | Update an issue | Linear | Ask first | Blocked, Ask first, Always allow |
  | Dashboards | Create a dashboard | Grafana | Ask first | Blocked, Ask first, Always allow |
  | Dashboards | Update a dashboard | Grafana | Ask first | Blocked, Ask first, Always allow |
  | Code and pull requests | Comment on a PR | GitHub | Ask first | Blocked, Ask first, Always allow |
  | Code and pull requests | Comment on a line of a PR | GitHub | Ask first | Blocked, Ask first, Always allow |
  | Code and pull requests | Flag a PR as blocking | GitHub | Ask first | Blocked, Ask first, Always allow |
  | Code and pull requests | Merge a PR | GitHub | Ask first | Blocked, Ask first |
  | Code and pull requests | Close a pull request | GitHub | Always allow | Blocked, Always allow |
  | Code and pull requests | Comment on an issue | GitHub | Always allow | Blocked, Always allow |
  | Code and pull requests | Open or draft a PR | GitHub | Always allow | Blocked, Always allow |
  | Code and pull requests | Edit a PR's title, description or base | GitHub | Always allow | Blocked, Always allow |
  | Code and pull requests | Open or draft an MR | GitLab | Always allow | Blocked, Always allow |
  | Code and pull requests | Edit an MR's title, description or target | GitLab | Always allow | Blocked, Always allow |
  | Code and pull requests | Push commits to a branch | GitHub, GitLab | Always allow | Blocked, Always allow |

  (T: traversal-01 §4.4)
- Notes from the same table: some rows cover one action in several integrations; expanding a row sets a separate policy per integration. PagerDuty actions need a person behind them, so a Worker or service-account request is proposed for approval even under Always allow. Opening a PR also needs write access on the GitHub or GitLab connection. Merge a PR has no Always allow option. (T: traversal-01 §4.4)
- Traversal's own research notes the default table's rationale is not given. (T: traversal-01 §4.4)
- Conflict: the Traversal integration pages say the default per action is "not stated" and point to the same actions page. See Part C, item C-TRV-5.
- Approval: the request appears where the investigation runs (web app, or a card in Slack or Teams). Buttons **Approve** and **Dismiss**; several can be handled at once. Who can approve: anyone in the org who can run investigations AND can use the connection the action needs, including the requester. **Service accounts cannot approve.** (T: traversal-01 §4.5)
- Expiry: a request expires after one hour. (T: traversal-01 §4.5)
- Approved actions run "exactly as proposed". (T: traversal-01 §4.5)
- Slack or Teams approvals: Traversal confirms the chat account belongs to the user; otherwise it replies with a link to approve in the web app. (T: traversal-01 §4.5)
- Blocked actions are not run; the org admin changes the policy on the **Policies** tab. (T: traversal-01 §4.6)
- Activity tab: columns **Time**, **Integration**, **Action**, **Investigation**, **Requested by**, **Status**; status values **Needs approval**, **Running**, **Executed**, **Failed**, **Blocked**, **Dismissed**, **Expired**; filters on Status and Requested by; search; date range up to 90 days; **Export CSV**; grouped rows for actions proposed together. (T: traversal-01 §4.7)
- Restricting who uses an action is through integration access (A.11.5) and approvals by role. (T: traversal-01 §4.8)

#### A.1.4 Health checks and connection status

- Resolve: each integration has a **Check Health** button after save (for example Wavefront lists dashboards and runs a test metric query; Humio lists repositories and views and counts alert rules; Logz.io searches the last 10 minutes; LogZilla searches the last 10 minutes; SolarWinds calls the API and confirms samples; Cribl Search requests a token and lists search jobs; Backstage reads one entity; Snowflake runs test queries). (R: resolve-04 §1.1.8, §1.2.4–1.2.7, §1.4.2, §1.2.10, §6.3, §1.3.2)
- Resolve health checks for paging: **Test On-Call Setup Access**, **Test On-Call Read Access**, **Test On-Call Setup Permissions**, **Test Webhook Configuration**, **Test On-Call Paging Permissions**, webhook delivery status, and routing health. (R: resolve-04 §3.1.1–3.1.5)
- Resolve Satellite health: "Check Health" on the integration; Grafana integration health after a change. (R: resolve-04 §1.1.2)
- Resolve Temporal health: two steps (liveness: Temporal CLI on the Satellite; connectivity to the first configured namespace). Both must pass. (R: resolve-03 §14.7)
- Resolve Git health: repository listing and health check; token expiry makes the health check and refresh fail for that auth config until credentials are updated. (R: resolve-03 §5.8)
- Resolve integration health-check warnings: an absent `User.ReadBasic.All` makes the Teams integration's health check show a warning. (R: resolve-02 §11.3)
- Resolve Splunk On-Call health checks: **Test API Access**; **Webhook signature verification**. (R: resolve-04 §3.1.3)
- Resolve incident.io health checks: **Event delivery** (last signed event); **Test On-Call Setup Permissions**. (R: resolve-04 §3.1.4)
- Traversal: every integration shows a live connection-health badge; credentials are verified when connected and rolled back if they fail; a test query can run against a connected integration from settings. (T: traversal-02 changelog [85]; traversal-01 §1.2.2)
- Traversal integration tiles show counts such as "2 connected · 1 needs attention"; clicking a tile shows each connection's health check. (T: traversal-01 §1.2.2)
- Traversal Slack: the Slack tile must pass its health check after install. (T: traversal-04 §8.1)
- Traversal connection checks described: ClickHouse runs `SELECT 1` as the configured user on save; Dynatrace tests every credential and reports pass or fail per surface; ServiceNow reads the `incident` table; Confluence (Cloud) needs only `search:confluence`; Azure DevOps diagnoses failure by token expiry, scope and URL form. Microsoft Teams and Slack: no connection check beyond the Slack health check. (T: traversal-04 §0.4)
- Traversal Connector health: see A.1.1.5.

#### A.1.5 Datasets, environments and scoping

- Resolve environments: data is grouped by environment; the environment name must match across the Satellite and observability tools; if names differ, Resolve cannot link alerts, logs and dashboards in investigations. (R: resolve-03 §16.2; resolve-04 §0.3, §1.1.1)
- Resolve environments per connection: Datadog (blank = all environments), Splunk Observability, Dynatrace (`production`), Chronosphere, Scalyr (one per row, matching the Satellite install), Sumo Logic (one per row), Wavefront, Humio, LogicMonitor, Cribl Search, Azure (`environments`), GCP (`environments`: `production`, `staging`), Snowflake, ClickHouse. (R: resolve-04 §1.x; resolve-03 §16.2)
- Resolve scoping controls by integration: Datadog `alertFilters`; Splunk Enterprise `mandatoryQueryFields` (forces every query to include the listed fields, e.g. `index`, `splunk_server_group`, `sourcetype`); Humio `searchDomainAllowList` (empty = all repos and views the token can access); Elasticsearch `indexAllowList`; Chronosphere `dashboardAllowList`; Kubernetes `namespaceIncludeList`; Grafana `includeDatasources` / `excludeDatasources`; Azure `resourceGroups`, `logAnalyticsWorkspaceIds`; GCP `resourceNames`; CloudWatch `logGroupName` and the Log Group Allow List; Git `tokenAuthRemoteURLs` and `disabledSubcommands`; Temporal `namespaces`; Honeycomb one environment per connection; Snowflake `databases` and `logDatabases`; Splunk On-Call routing keys; Linear and Notion shared-with-integration. (R: resolve-03 §1.9, §2.4, §5.2, §7.4, §8.2, §9.3, §14.4; resolve-04 §1.1.1, §1.1.6, §1.2.1, §1.2.4, §1.2.9, §1.3.2, §1.4.1, §3.1.3, §6.1)
- GCP scope summary: `resourceNames` (log search) accepts `projects/`, `folders/`, `organizations/`, or a log bucket view; folder and org entries include future child projects. `projectId` (metrics, alerts, dashboards, BigQuery context) is one project per connection. `cli.enabled` (Satellite only) enables read-only gcloud commands. (R: resolve-03 §9.3)
- Azure scope: the connection is tenant-level; resource groups narrow reads in the first subscription. (R: resolve-03 §10.4; T: traversal-04 §3.2.1)
- Traversal environments: Traversal sees what the token's user can see. Notably GitHub `Repositories` (owner/repo list) or `Organization` narrows access "in Traversal"; GitLab `Project IDs` and `Group ID` "don't restrict the token or on-demand reads". (T: traversal-04 §4.1, §4.2, §10.1)
- Traversal CloudWatch: queries only the regions configured on the integration; a region not listed is not queried. (T: traversal-04 §3.1.2)
- Traversal AWS Account: one integration per AWS account; repeat for each. (T: traversal-04 §3.1.1)
- Traversal Kubernetes: one integration per cluster. (T: traversal-04 §3.3.1)
- Traversal Azure: one integration per identity; Commercial cloud only. (T: traversal-04 §3.2.1)
- Traversal Mimir: Organization ID (optional, multi-tenant only); Loki: Organization ID sent as `X-Scope-OrgID`. (T: traversal-04 §2.2.2, §2.3.1)
- Traversal Azure DevOps: narrow by using a dedicated user with limited projects. (T: traversal-04 §3.2.2)
- Traversal Splunk Cloud: only port 8089 on the management API; Web UI URL (often 8000) is not the API. (T: traversal-04 §2.3.4)
- Traversal ClickHouse: dedicated user with only `SELECT` grants on named databases; `system.tables`, `system.columns`, `system.databases` grants for discovery. (T: traversal-04 §2.3.5)
- Traversal Datadog: RUM available only to orgs with RUM access enabled in Traversal. (T: traversal-04 §2.1.1)
- Traversal datasets: ClickHouse "tables"; Splunk "indexes"; Dynatrace Grail "buckets" and storage scopes; Datadog "log indexes and Flex Logs"; Honeycomb "dataset" (R side; see A.9.7). Traversal Snowflake/BigQuery: not in the T research.
- Restricted connections (identity-based scoping): see A.11.5.

#### A.1.6 Setup flow (generic)

- Resolve generic setup (R: resolve-04 §0; resolve-03 §16.3):
  1. Name the org after login ("Set up ResolveAI for your environment"); colleagues with the same email domain can auto-join once the org exists. (R: resolve-03 §16.3)
  2. Connect integrations, in recommended order: observability (logs, metrics, dashboards, traces, alerts); code (Git); infrastructure (AWS, GCP, Kubernetes); knowledge (Confluence, Notion); chat (Slack, MS Teams). (R: resolve-03 §16.3)
  3. Configure: name (e.g. `prod-grafana`) and connection details (instance URL, API token or OAuth). (R: resolve-03 §16.3)
  4. Start: once integrations show a green checkmark, click **Ask your first question**. Sample prompts: "What integrations are configured?", "Show me the most important services and their dependencies", "What were the most recent deployments?". (R: resolve-03 §16.3)
  - Pro tips: connect at least two integrations (for example code plus telemetry) to get the strongest insights; use descriptive names; start with primary logging and monitoring. (R: resolve-03 §16.3)
  - Troubleshooting: connection failures (check API permissions and URL accessibility); missing tools (scroll the full list or ask for a custom integration). (R: resolve-03 §16.3)
  - Onboarding prerequisites: a Resolve account; credentials for the primary tools; permission to create API tokens or service accounts. (R: resolve-03 §16.3)
  - Team Knowledge follows connection; Resolve can draft updates to the team's knowledge doc when a new integration connects ("most useful today for logs integrations"). (R: resolve-01 Knowledge section, knowledge-setup-guide.md)
- Resolve Slack setup: request a demo to get access; then (1) log in; (2) open App Integration at `agent.resolve.ai/integrations/slack/connect`; (3) add Name; (4) click Install Application; (5) pick the workspace and click Allow; (6) invite the app with `/add` > **Add apps to this channel** > search **Resolve** > **Add**; (7) `/resolve list-channels`. (R: resolve-02 §11.1)
- Traversal generic setup (T: traversal-01 §1.2.2):
  1. Log in; go to **Integrations** in the left nav.
  2. Connect integrations; guidance: "Start with telemetry... If you're on Datadog, connect that first. Once telemetry is in place, add GitHub and productivity tools."
  3. Connected integrations appear under **Connected**.
  4. Start asking questions on the **Home** page.
- Traversal Connector and Processor are set up from **Integrations** (changelog [38]: "Deploy and manage the Traversal Connector and Traversal Processor from the Integrations page"). (T: traversal-02 changelog [38])
- Traversal per-integration setup: each integration page sets fields in the Integrations page, usually after creating a key or token in the vendor system. The per-integration steps are in A.4 to A.10.
- Traversal MCP setup: see A.2.2.

#### A.1.7 Credential storage and redaction

- Resolve: "Credentials are never passed to the agent." (R: resolve-05 §4)
- Resolve cloud: Datadog API credentials "are stored securely within your infrastructure and never transmitted to Resolve AI's cloud" (Satellite); "Resolve AI does not store raw Datadog data." (R: resolve-05 §7.4)
- Resolve GCP: with Service Account Key, the private key JSON is stored in the Resolve integration configuration; with WIF only the federation config JSON and project ID are stored (R: resolve-05 §7.7; resolve-03 §9.2). Contradiction noted in Part C.
- Resolve AWS Cloud: "No long-lived credentials are stored by Resolve AI's cloud, and raw AWS data is never retained outside of active investigations." (R: resolve-05 §7.5)
- Resolve Sensitive Data Redaction, cloud: "Option 1: redaction for cloud integrations" (default patterns, plus targeted paths); Satellite redaction (`redactionConfig`); Security Sidecar proxy with secret resolution. (R: resolve-02 §4.1–4.6)
- Resolve built-in redaction patterns: a regex list of 10 PII-type patterns; the security FAQ says PII, secrets and tokens. (R: resolve-02 §4.3, §15 #6)
- Traversal Connector redaction: regex rules; Connector uses Go RE2; Processor uses Rust `regex`; neither supports lookahead, lookbehind or backreferences. (T: traversal-03 §6.1)
- Traversal Connector rules file: `redaction-rules.toml` (exactly one of three forms; mounted at `/etc/traversal/redaction-rules.toml`); `redaction.reloadInterval` default `10s`; after three consecutive failed reloads the Connector exits; an unreadable or invalid file at start-up stops start. (T: traversal-03 §2.7, §6.7)
- Traversal Connector refusal: a covered response is refused rather than forwarded unredacted under listed conditions. (T: traversal-03 §6.4)
- Traversal host filtering: omitted or empty `hosts` matches every hostname; `hosts = ['.*']` makes all-host scope explicit; a typo `host =` applies the rule to every host. (T: traversal-03 §6.5, §6.2.1)
- Traversal field filtering: `redact_fields` and `skip_fields` apply to structured-data rules only. (T: traversal-03 §6.6)
- Traversal Processor rules are a separate file format; a Connector-shaped file in the Processor config rejects the whole configuration; a Processor-shaped file loaded by the Connector silently loads zero rules. (T: traversal-03 §6.2, §6.8)
- Traversal: "Redaction covers PII, secrets, customer identifiers, or any defined fields before data leaves the network." (T: traversal-02 changelog [79])
- Traversal credential placement guidance: "Never store credentials in plaintext... Always use Kubernetes secrets" (on the DNS Tap page; the Satellite equivalent is Resolve A.1.1.4). Traversal's Connector key stays on the customer's machine.

#### A.1.8 Limits, plans and quotas

- Resolve plan limits: Standard: up to 100 users and up to 5 integrations; Enterprise and Custom: unlimited users and unlimited integrations. Feature matrix row: "Integrations | up to 5 | unlimited | unlimited". (R: resolve-05 §5.6 feature matrix, pricing.html.txt)
- Resolve pricing text: "Standard includes up to 100 users and 5 integrations. Enterprise and Custom have no limit on users or integrations." (R: resolve-05 §5, pricing.html.txt)
- Resolve chat limits: user 1 message per second and 5 per minute; bot 2 per second and 30 per minute; organization 500 per minute; mention syntax `@Resolve` in Slack, `@ResolveAI` in Teams. (R: resolve-01 §13.1)
- Resolve auto-investigation budgets: triage (hourly 250, daily 750) and deep investigation (hourly 30, daily 100), two independent budgets; Enterprise can run unlimited manual investigations. (R: resolve-01 §13.2)
- Resolve integration API rate limits: no numeric rate limit stated in any integration page. (R: resolve-04 §8)
- Resolve incident-channel webhook: no rate limit or retry behaviour stated. (R: resolve-01 §Gaps; incident-channels.md)
- Resolve Satellite limits: no numeric limits for namespaces or clusters beyond the cluster-size assumption; Kubernetes namespace concurrency 10 (configurable with contact); ~25 requests per second (vendor claim); 1 to 2 MiB per shard. (R: resolve-03 §1.6)
- Resolve GitHub App: "no hardcoded per-repo size limits in docs-level config"; limits come from Satellite CPU, memory, network and storage. (R: resolve-03 §5.8)
- Resolve Athena guardrails: query timeout 60 s; scan limit 100 GB; result cap 1,000 rows. (R: resolve-03 §8.4)
- Resolve MCP tool-call timeout: default 30,000 ms; max 300,000 ms. (R: resolve-03 §15.7)
- Resolve Honeycomb: max dependencies default 10,000, range 1 to 64,000. (R: resolve-04 §1.1.6)
- Resolve Alert Webhooks: template rendering timeouts; "templates with loops cannot be health checked." (R: resolve-04 §2.1)
- Traversal limits: no integration page gives a rate limit or API quota. Numeric limits in T4: MCP tool call timeout 30,000 ms default; up to 20 enabled MCP tools across all connected servers; tool description 500 characters or fewer; Jira attachments up to 512 KiB. (T: traversal-04 §10.2, §4 MCP)
- Traversal Connector limits: body sizes (32 MB, 32 MB, 256 MB), replicas (5), `REQUEST_TIMEOUT` (60s), `TRAVERSAL_TERMINATION_GRACE_PERIOD_SECONDS` (45). See A.1.1.5.
- Traversal Session/API concurrency and event logs: concurrency limit on Sessions; event logs limited to 100 per minute. (T: traversal-02 Part 1 item 11; traversal-02 API overview)
- Traversal usage limits: investigations across the organization, members and Workers; admins manage under **Settings > Usage** (changelog [18]). (T: traversal-02 changelog [18]; traversal-01 usage limits section)
- Traversal plan tiers: not stated for integrations. (T: not documented)
- Traversal Teams app package production version 1.6.0. (T: traversal-04 §8.2)
- Traversal Athena or other query limits: not documented in T research.

#### A.1.9 Audit and records

- Resolve Audit Logs: three kinds of audit logs; Audit Logs API; retention 30 days for everything on the Audit Logs API; export to SIEM. (R: resolve-02 §2.1–2.5, §15 #27)
- Resolve audit event categories named in the research: `actions` and `tool_permissions` (resolve-02 §2.3 holds the full event list; only these two categories are captured in this spec).
- Resolve audit: "Audit Logs record ... who, which tool, how it ended, tool-permission changes. They leave out what was sent to the tool, the reason, and the result." Those are only in Action History. (R: resolve-02 §1.12, §2.4)
- Traversal Activity tab: actions with requester, approver, investigation (90-day range). (T: traversal-01 §4.7)
- Traversal event log (API): `integrations.create`, `integrations.update`, `integrations.delete` (also `api_keys.create`, `api_keys.delete`, `users.invite_sent`, `users.invite_accepted`, `users.role_granted`, `users.archive`, `auth.login`, `auth.logout`, `sessions.create`, `sessions.update`, `sessions.delete`). `data` for lifecycle events is a snapshot; `integrations.create` returns `id`, `name`, `type`, `created_by_user_id`, `created_by_user_email`. Filter with `type` (EventLogType). Rate limit 100 per minute. (T: traversal-02 API event logs; x-openapi.yaml-docs.traversal.com)

### A.2 Generic MCP client and MCP servers

#### A.2.1 Resolve as MCP client (`mcpIntegration`)

- **Purpose**: Resolve calls the tools of any remotely hosted MCP server during investigations (for systems with no native integration). Each MCP server is one integration with its own URL, auth and tool permissions. (R: resolve-03 §15; resolve-02 §1.7)
- **Hosting**: MCP servers must be remotely hosted. Provider-hosted servers (examples: Linear MCP, Atlassian MCP) are on an allowlist of trusted MCP servers; adding one needs Resolve support. Self-hosted servers run in the customer's environment and connect through the Satellite. (R: resolve-03 §15.3)
- **Transports**: Streamable HTTP (MCP spec 2025-03-26) and HTTP with SSE (MCP spec 2024-11-05). (R: resolve-03 §15.1)
- **Required JSON-RPC methods on the server**:
  - `tools/list` (discovery): called on first connect and "periodically thereafter". If it fails or returns an empty list the integration appears unhealthy and no tools are available. Fields used: `name` (required, unique), `description` (required; injected into agent prompts), `inputSchema` (recommended JSON Schema; defaults to empty object). (R: resolve-03 §15.2)
  - `tools/call` (invocation): request `{"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": ..., "arguments": {...}}}`; response must follow the standard MCP `tools/call` format. (R: resolve-03 §15.2)
- **Authentication methods** (`authMethod`):

  | Method | Value | Description |
  |---|---|---|
  | Token | `token` | `Authorization: Bearer <token>`; no "Bearer " prefix in the value; required when token |
  | OAuth | `oauth` | OAuth 2.0 flow; public MCP integrations only; UI-only (not in the Helm enum); flow is automatic |
  | OIDC | `oidc` | Client credentials with an external OIDC provider (example Microsoft Entra); the Satellite refreshes tokens |
  | Custom | `custom` | Custom header name and value (`customAuthData.headerName`, `authSchema` JSONPath such as `$.token`) |
  | None | `none` | No auth |

  Default when omitted: `token`. (R: resolve-03 §15.4, §15.7)
- **Satellite configuration** (full reference shape, R: resolve-03 §15.7):

  ```
  integrations:
    <integration-name>:
      type: mcpIntegration
      create: true
      connection:
        mcpServerUrl: <string>           # required; e.g. http://mcp-server.internal:8000/sse or .../mcp
        authMethod: <enum>               # token | oidc | custom | none; default token
        token: <string>                  # required when authMethod is token
        toolCallTimeoutMs: <number>      # default 30000; max 300000
        oidcAuthData:                    # required when authMethod is oidc
          clientId, clientSecret, externalOidcProviderUrl (token endpoint),
          externalOidcParameters: {microsoftEntraApplicationId, scope, audience}
        customAuthData:                  # required when authMethod is custom
          headerName: <string>           # e.g. Authorization, X-API-Key
          authSchema: <string>           # JSONPath, e.g. $.token
      secret: {<key>: <value>}           # inline; Helm creates a Kubernetes Secret
      secretName: <string>               # or an existing Secret (Vault, External Secrets Operator)
  ```

  Secret mechanics: "do not use both"; mounted as files; merged into the connection object as top-level properties. Helm chart changes need `helm upgrade` and a pod restart for Secret and ConfigMap re-mount (the research conflicts; see Part C). (R: resolve-03 §15.7; resolve-04 §6.2)
- **Auth examples**: Token: `authMethod: token`, `token: "my-secret-token-value"`. OIDC: `externalOidcProviderUrl: "https://login.microsoftonline.com/{tenant-id}/oauth2/v2.0/token"`; Satellite gets and refreshes tokens automatically (`client_credentials`). Custom: `customAuthData: {headerName: Authorization, authSchema: "$.token"}` with `secret: {token: "Bearer my-secret-token-value"}`. None: `authMethod: none`. (R: resolve-03 §15.7)
- **Read or write detection and permissions**: classification at connect time and on tool change; results editable under **Tool permissions** on the MCP integration (`agent.resolve.ai/integrations/mcpIntegration/edit`). Classification rules in A.1.3.2. (R: resolve-03 §15.5; resolve-02 §1.7)
- **Resolve Cloud setup**: Integrations > **MCP Integration** tile > **MCP Server URL**, **Auth method**, **Token** > **Save**; Resolve calls `tools/list`. Connect page: `agent.resolve.ai/integrations/mcpIntegration/connect`. (R: resolve-03 §15.6; resolve-04 §6.2)
- **Known public examples**:
  - Devin: server `https://mcp.devin.ai/mcp`. Org-scoped service-user key: **Token** (`Authorization: Bearer <key>`). Enterprise or personal key also needs `X-Org-Id`, so use **Custom** with both headers. Prefer service-user keys (`cog_...`) over legacy `apk_` keys if agents should open Devin sessions. (R: resolve-03 §15.6)
  - Glean: server `https://<tenant>-be.glean.com/mcp/default`; `authMethod: token`; user-scoped Client API token with scopes `MCP`, `AGENTS`, `SEARCH`, `CHAT`, `ANSWERS`, `DOCUMENTS`, `TOOLS`, `ENTITIES`. Tool naming: Glean may advertise "Enterprise Document Search". After the Satellite change, restart the pod because the Kubernetes Secret is only re-mounted on pod restart. (R: resolve-04 §6.2)
  - Atlassian: endpoint `https://mcp.atlassian.com/v1/mcp`; OAuth 2.1 browser flow. See A.7.2.
  - Linear: `https://mcp.linear.app/mcp` (preset); OAuth sign-in. See A.7.3.
  - Notion: `https://mcp.notion.com/mcp` (preset); OAuth. See A.7.4.
  - incident.io: MCP server tools, API-key scoped. See A.6.5.
- **Limits**: MCP tool-call timeout default 30,000 ms, max 300,000 ms. (R: resolve-03 §15.7, §18)
- **Resolve MCP server tool surface** (Resolve as a server, for coding agents): endpoint `https://agent.resolve.ai/mcp/v2`, Streamable HTTP, stateless; eleven tools: `ask`, `start_investigation`, `steer_investigation`, `get_investigation`, `list_investigations`, `get_chat`, `list_chats`, `list_alerts`, `read_file`, `upload_attachment`, `submit_feedback`. Auth: OAuth (Claude Code, Codex, Devin) or API token (`Authorization: Bearer`). Live progress via a short-lived scoped watch token in a returned `curl` command. `start_investigation` is a billable deep investigation. (R: resolve-02 §12.1)
- **Resolve MCP beta migration and REST API**: see resolve-02 §12.2–12.3 (not expanded here).

#### A.2.2 Traversal MCP client ("MCP Servers" integration)

- **Purpose**: call the tools of any Model Context Protocol server during investigations, for systems with no native integration. (T: traversal-04 §9.1)
- **Model**: each MCP server is its own integration instance with its own URL and auth. Start from the **MCP Server** card or a vendor card (New Relic, Rootly, Wiz), which opens the same form. (T: traversal-04 §9.1)
- **Transports**: Streamable HTTP and SSE. (T: traversal-04 §9.1)
- **Discovery**: Traversal lists the server's tools; the user chooses which to enable and gives each an agent-facing description. (T: traversal-04 §9.1)
- **Settings**: Server URL (streamable-http endpoint); Network Access (connector or **Public internet**, shown when the org has a connector); Authentication (Bearer token, Client credentials, OAuth 2.0); Blocked tools; Tool Call Timeout (ms, under Advanced; default 30,000 ms). (T: traversal-04 §9.1)
- **Auth methods**:
  - Bearer token: `Authorization: Bearer <token>` by default; Advanced: **Header Name** (e.g. `X-Api-Key`) and **Auth Scheme** (empty sends the token with no prefix). Fields: Server URL, Authentication, Token. (T: traversal-04 §9.1)
  - Client credentials: OAuth 2.0 `client_credentials` or similar. Fields: Server URL, Token URL, Client ID, Client Secret. Advanced: **Token Request Style** (default **Basic auth + JSON body**; **Basic auth + form-encoded body** for standard OAuth; **HMAC-signed request**); optional **Request Body (JSON)**; **Token Response Key** (default `access_token`). A fresh token is fetched as needed. (T: traversal-04 §9.1)
  - OAuth 2.0: authorization-code flow with PKCE and Dynamic Client Registration; authorize once in a popup with **Authorize**; access and refresh tokens stored encrypted and refreshed automatically. (T: traversal-04 §9.1)
- **Write behaviour**: "Traversal is read-only by default. Tools that write must be put in the server's **Blocked tools** list." Default policy for enabled tools is not stated. (T: traversal-04 §9.1)
- **Enabled-tool limits**: up to 20 enabled tools across all connected MCP servers; tool description 500 characters or fewer; a tool with no description is not surfaced; both limits enforced at save. (T: traversal-04 §9.1)
- **Tool selection behaviour**: the agent first sees enabled tool names and descriptions, not full schemas; it loads a schema only when a description looks relevant. (T: traversal-04 §9.1)
- **Connector**: required when the server or its OAuth token endpoint is not public; pick the connector under **Network Access**. (T: traversal-04 §9.1)
- **Design guidance**: prefer native integrations where they exist; expose granular, single-purpose tools rather than one black-box agent tool, because Traversal must cite evidence. (T: traversal-04 §9.1)
- **Related pages not in the research**: MCP security page and the Traversal MCP server page. (T: traversal-04 §9.1)
- **Traversal MCP connection (Traversal as the MCP server)**: endpoint `https://api.traversal.com/mcp` (streamable-http). Single-tenant or BYOC: organization API URL with `/mcp/` appended (trailing slash differs from SaaS). Auth: sign in with a Traversal account (OAuth; add the server with no `Authorization` header; if sign-in is not enabled for the org, the client gets 403) or a key (MCP key from **Settings > MCP**; API key from **Settings > API keys**; an MCP key works only with the MCP server, not the REST API). (T: traversal-01 §10.1, §10.3; traversal-05 §5.4)
- **Traversal MCP tools**: `investigate` (start or follow up with `session_id` as `follow_up_session_id`; runs `lightning` unless `mode` is `default`; returns the report if it finishes within `wait_seconds`), `read_investigation`, `read_citation`, `list_investigations` (org admins signed in through OAuth can list every investigation), `product_feedback`, `list_knowledge`, `read_knowledge`, `list_workers`, `read_worker`, `read_worker_feed`. Tool availability: SaaS; single-tenant or BYOC: contact a representative. No write tool for systems outside Traversal; the only write tool for Workers is `send_to_worker`, which writes to Traversal's own feed. (T: traversal-01 §10.5, §10.7)
- **Traversal MCP client list**: Claude Code (`claude mcp add --transport http traversal https://api.traversal.com/mcp`), Claude (web and desktop, Connectors Directory), Codex, Cursor (`.cursor/mcp.json`), OpenCode (plugin `@traversal/opencode`), ChatGPT (custom MCP server with OAuth; business: admins only), VS Code (MCP: Add Server, HTTP). Managed Claude Code environments need `serverUrl` in `allowedMcpServers` if an allowlist exists. (T: traversal-01 §10.4)
- **MCP latency**: first pass typically returns in 30 seconds to 2 minutes (vendor-stated). (T: traversal-01 §10.2)
- **MCP and billing**: MCP-triggered investigations count as Human-triggered with a user's credentials and Auto-triggered with a service-account key. (T: traversal-01 §10.7)

### A.3 Alert ingestion: webhooks and pulls

#### A.3.1 Resolve

- **Generic Alert Webhooks** (`alert-webhooks`): transforms any webhook payload into an alert event; for monitors with no first-class integration. (R: resolve-04 §2.1)
  - Setup: Integrations page > **Alert Webhook** > **Add Connection**; enter Name; **Save**; reopen the instance; **Edit** > **Webhooks** > `+`. The UI shows the endpoint URL and token. Finish the instructions before closing. (R: resolve-04 §2.1)
  - Authentication: `Authorization: Bearer <ingestToken>` header, or the query parameter `url?token=<ingestToken>`. (R: resolve-04 §0.4, §2.1)
  - Method: the monitoring system `POST`s to the endpoint. Enable with **Enable Integration**. Manage tokens from the post-setup view. (R: resolve-04 §2.1)
  - Template: LiquidJS with custom filters; the output must be valid JSON matching the AlertEvent schema. Required fields `id`, `time` (ISO 8601), `action` (`fire`, `warn` or `resolve`). Optional fields: `name`, `summary`, `description`, `sourceUrl`, `labels`, `isHighPriority`, `threshold`, `metadata`, `attribution` (`entityKey`, `confidence`). Template context: `webhook` (payload) and `now` (ISO 8601). (R: resolve-04 §2.1)
  - Custom filters: `to_number` (0 for invalid), `to_boolean` (`true` or `1` is true), `iso8601` (falls back to current time), `regex_extract`, `json`, `default`, `hash` (consistent hash for IDs), `date` (supports `now`), `truncate`. Loops and conditionals are supported but "templates with loops cannot be health checked". (R: resolve-04 §2.1)
  - Troubleshooting messages: "Missing required field" (`id`, `time`, `action`); invalid JSON; type conversion errors; rendering timeouts. Validation tool and sample-payload testing are "Coming Soon"; use health-check results for validation errors. (R: resolve-04 §2.1)
  - Template generation: the research includes an LLM prompt for generating templates; described as a usage aid, not a product feature. (R: resolve-04 §2.1)
- **Alertmanager** (`alertmanager-webhooks`): Integrations > Alert Manager > **Edit** > **Webhooks** > `+` > **Save**; copy the generated receiver instructions into the Alertmanager receiver configuration. No field list is given in the research. Cloud only. (R: resolve-04 §2.2, §0.1)
- **Vendor-specific webhooks** (R: resolve-04 §2.4):

  | Vendor | Setup |
  |---|---|
  | Datadog | Webhook token "Monitors"; add `@webhook-resolveai` to each monitor under **Configure notifications & automations**, or to the monitor **Message** field for Terraform users |
  | Grafana | Webhook token; generated instructions. Grafana Cloud contact point with the instructions shown; create a **Notification Policy** |
  | New Relic | Webhook token; generated in-app instructions |
  | Sentry | Webhook URL; Sentry Internal Integration with **Alert Rule Action** enabled; set **Send a notification via an integration** on each alert rule |
  | Chronosphere | Webhook token; Alerts > Notifiers with the webhook URL, **Notify when Resolved** on; add to the team's **Notification Policy** |
  | Splunk Enterprise | Webhook token; add as a webhook alert action on each alert; alerts must have **Sharing** set to **App** or **Global**; allowlist the Resolve endpoint in Splunk |
  | PagerDuty | Generic Webhooks (v3); `incident.triggered` and `incident.resolved`; `Authorization` header with the full value including `Bearer` |
  | Rootly | Webhook with `alert.created` and `alert.updated`; signing secret |
  | incident.io | Outgoing webhook; `public_escalation.escalation_created_v1` and `public_escalation.escalation_status_updated_v1`; signing secret starts `whsec_` |
  | Splunk On-Call | Webhook named `resolveai`; Auth Code required |
  | Dynatrace | No webhook; problems are pulled |
  | Splunk Observability | No webhook section |
  | Alertmanager | Webhook token; generated receiver instructions |

- **Incident channel auto-join webhook** (not an alert webhook; channel creation trigger): Incident channels (`agent.resolve.ai/admin/incidents`) > **Set up** > **Auto-join webhook** > **Create webhook**; the URL and token are shown once. The incident tool POSTs `{"channelId": "C1234567890", "channelType": "incident"}` with `Authorization: Bearer <webhook token>` and `Content-Type: application/json`. `channelId` is the Slack channel ID, not the name. Store the token in the incident tool's secrets. A 409 response means the Slack workspace declined the `channels:join` scope; have the incident tool invite `@Resolve` first. (R: resolve-01 §10; resolve-01 incident-channels.md)
- **Incident channel group-chat and thread models**: Group chat per incident (`/incident` mention or **Incident mode webhook** with `channelId` or `chatUrl`); channel per incident (name patterns `incident-*`, `*-sev?`, where `*` matches any characters and `?` one); thread per incident (selected Teams channels; each top-level post starts an investigation). (R: resolve-01 §10)
- **Alert filters**: an alert filter decides which alerts are investigated; Slack alert channels decide where Resolve responds. (R: resolve-02 §11.1 Team Knowledge auto-investigation steps)
- **Auto-investigation**: Team Knowledge (`agent.resolve.ai/teams`) > team > **Alerts** tab > create an alert filter > turn on **Auto-Investigate** > save. Unmatched alerts can be investigated with `@Resolve /rca` in the Slack thread. (R: resolve-02 §11.1)
- **CloudWatch alarms**: once connected, Resolve ingests CloudWatch alarm state transitions as alerts (Traversal: no equivalent; see A.3.2). Setup in Investigations > Alerts; filter on severity, alarm name and service; enable auto-investigate; modes **Triage**, **Adaptive**, **Always deep investigate**. For Slack or Teams replies set the channel type to **Alert**. (R: resolve-03 §7.6)
- **Datadog monitors, Grafana alerts and PagerDuty**: ingested through the vendor blocks in A.4 and A.6.
- **Alert Worker and alert data**: the research does not specify rate limits or retries for incoming alert webhooks. (R: resolve-01 §Gaps)
- **Resolve alert ingest for Dynatrace**: problems are pulled as alerts; no webhook. (R: resolve-04 §1.1.5)
- **Resolve alert ingest for Splunk On-Call and Rootly**: the Primary On-Call path ingests pages through the vendor webhook (A.6.4, A.6.6).

#### A.3.2 Traversal

- Traversal has no generic inbound alert webhook documented; the research documents no webhook events. (T: traversal-02 §Webhook events; traversal-01 §10; traversal-04 §0.2)
- Traversal reads alerts by pulling them through the connected system (examples: Alertmanager alerts and alert groups; Grafana alert rules and firing states; PagerDuty incidents, alerts and on-call; ServiceNow `em_alert` table; ThousandEyes alerts; Sentry alert rules; Dynatrace problems; Datadog monitors state and history). (T: traversal-04 §2.5.1, §2.1.4, §5.1, §5.4, §7.2, §2.6.1)
- Traversal pull pattern: "Most tools query on demand and wait their turn behind rate limits. Traversal stays continuously updated." Push-based capture and pull-based queries are described together as "API-based capture with push and pull." (T: traversal-05 §6.5 platform/integrations)
- Traversal Processor accepts inbound logs over Splunk HEC and SQS (A.1.1.5). Traversal Slack and Teams accept @mentions and configured triggers. (T: traversal-03 §3.10–3.11)
- Traversal Connector can be used for private alert sources, e.g. Alertmanager ("Connector: Yes"). (T: traversal-04 §2.5.1)
- Traversal alert-related configuration: no Traversal alert-filter UI is documented in the research apart from the Worker and Alert Worker concepts. (T: traversal-01 §3, §5; not documented as an integration setting)
- Rate limits for pulls: not documented.


---

### A.4 Observability and telemetry integrations

Uniform block per integration: **R** (Resolve) and **T** (Traversal). "Read" = read tools or data read. "Write" = write tools and default policy. "Deployment" = Cloud or Satellite (R) and Connector (T).

#### A.4.1 Full-stack and multi-signal platforms

##### A.4.1.1 Datadog

- **R (resolve-04 §1.1.1 / datadog.md; resolve-03 §1.9; resolve-01 §12.2; resolve-05 §7.4)**
  - Purpose: ingest metrics, logs, dashboards and traces for alert investigations; can change monitor thresholds; can page through Datadog On-Call; receives Datadog monitor alerts by webhook.
  - Read: query metrics, logs, spans and traces; list metric names and tags, log facet values and span attributes; search and get monitors, a monitor's recent firing history and active downtimes; read dashboards, notebooks, SLOs, events and incidents; search and aggregate RUM events; search and aggregate CI pipeline and test events; list synthetic tests and get a test's steps and results; query Database Monitoring and Continuous Profiling; list teams and members; get custom metrics usage, tag cardinality and Metrics without Limits configuration and estimate the effect of changing it. Data scope named on the site: metrics, logs, APM traces, alerts, dashboard data, host tags. (R: resolve-04 §1.1.1; resolve-05 §7.4)
  - Write: change a monitor's threshold (write tools; requires `monitors_write`). Primary On-Call also tags monitors selected for routing and writes routing and escalation configuration in Datadog On-Call. Without `monitors_write`, only reads are available. (R: resolve-04 §1.1.1)
  - Auth and scopes: two keys, an **API Key** and an **App Key**, created in Datadog org settings; name them `resolve`. Service accounts are supported: create a service account with a role that has the scopes, then an App Key for it. App Key minimum scopes (granular):

    | Area | Scopes |
    |---|---|
    | APM | `apm_api_catalog_read`, `apm_pipelines_read`, `apm_read`, `apm_service_catalog_read` |
    | Dashboards | `dashboards_read` |
    | Events | `events_read` |
    | Logs | `logs_read_data`, `logs_read_index_data` |
    | Metrics | `metrics_read`, `timeseries_query` |
    | Monitors | `monitors_read`, `monitors_downtime`; add `monitors_write` for write tools |
    | Notebooks | `notebooks_read` |
    | RUM | `rum_apps_read` |
    | SLOs | `slos_read` |
    | Teams | `teams_read` |
    | Usage | `usage_read` |

    (R: resolve-04 §1.1.1). Primary On-Call adds `on_call_read`, `user_access_read`, `on_call_respond`, `on_call_write`, `workflows_read`, `workflows_write`, `monitors_write`; `org_app_keys_read` is recommended; **Actions API Access** must be enabled on the App Key. (R: resolve-04 §1.1.1, §3.1.1). The Datadog reference-schema minimum for `appKey` is in A.1.1.3.
  - Setup (Resolve UI): (1) open the Datadog integration and click **Add Connection**; (2) enter a name (example `Datadog-Main`); (3) leave **Environments** blank for all or list ones matching the Satellite config; (4) paste the API Key and App Key; (5) enter the site domain (example `datadoghq.com`); (6) optional Sensitive Data Redaction; (7) turn on **Service Map Enabled**; (8) **Save**. (R: resolve-04 §1.1.1)
  - Config fields: Name; Environments; API Key; App Key; Site domain; Sensitive Data Redaction (toggle); Service Map Enabled (toggle). Service Map default is not stated. (R: resolve-04 §1.1.1)
  - Deployment: Cloud and Satellite. Satellite: `integrations.datadogOnPrem`, `type: "datadog"`, `create: true`, `connection.site: datadoghq.com`, `connection.serviceMapEnabled: true`, optional `connection.redactionConfig.enabled: true`; secret keys `apiKey`, `appKey`. (R: resolve-04 §1.1.1)
  - Alerts: integration > **Edit** > **Webhooks** > `+`, name the token **Monitors**, save; in Datadog, Webhooks integration > **+ New**, copy the fields from Resolve; add `@webhook-resolveai` to each monitor under **Configure notifications & automations**. Terraform users add it to each monitor's **Message** field. (R: resolve-04 §1.1.1, §2.4)
  - Primary On-Call: A.6.2.
  - Limits: multiple accounts or sites: "Each Datadog connection holds a single site and its own API key + App key." (R: resolve-05 §7.4). Products supported: Infrastructure Monitoring, APM, Log Management, Monitors and Alerts, dashboards, SLOs and custom event streams. (R: resolve-05 §7.4) Alert noise: filters transient spikes and auto-resolved conditions. (R: resolve-05 §7.4)
- **T (traversal-04 §2.1.1 / datadog.md; traversal-02 changelog [28], [33]; traversal-03 §5.1)**
  - Purpose: pull metrics, logs, traces, RUM, alerts and events during investigations.
  - Read: logs (indexes and Flex Logs storage if used); metrics (time series and tag metadata); spans and traces (APM); RUM (sessions, views, actions, errors, resources, long tasks); incidents (active and historical); events; monitors (state and alert history); dashboards (panel definitions). Flex Logs are searched automatically with no setup if the org uses Flex (changelog [28]). RUM investigations link to the matching query in Datadog RUM Explorer (changelog [33]).
  - Write: none documented; the page describes read-only access throughout.
  - Auth: API key (identifies the org) plus Application key (authorizes queries as a user).
  - Scopes: unscoped key (recommended): create the Application key under a dedicated service user with the **Datadog Read Only Role**. Scoped key: `logs_read_data`, `metrics_read`, `timeseries_query`, `apm_read`, `rum_apps_read`, `incident_read`, `events_read`, `monitors_read`, `dashboards_read`. `metrics_read` alone is not enough for metric values; `timeseries_query` must also be granted. (T: traversal-04 §2.1.1)
  - Setup: (1) Organization Settings > API Keys > New Key (name `traversal`); (2) Organization Settings > Application Keys > New Key, under the read-only user or with explicit scopes; (3) find the API URL from the browser URL; (4) Integrations > Datadog: enter API URL, API key and Application key. (T: traversal-04 §2.1.1)
  - API URL table: `app.datadoghq.com` to `https://api.datadoghq.com`; `us3.datadoghq.com` to `https://api.us3.datadoghq.com`; `us5.datadoghq.com` to `https://api.us5.datadoghq.com`; `app.datadoghq.eu` to `https://api.datadoghq.eu`; `ap1.datadoghq.com` to `https://api.ap1.datadoghq.com`; `ap2.datadoghq.com` to `https://api.ap2.datadoghq.com`; `app.ddog-gov.com` to `https://api.ddog-gov.com`. (T: traversal-04 §2.1.1)
  - Config: Datadog API URL; API key; Application key. Connector: not mentioned. (T: traversal-04 §2.1.1)
  - RUM: only for organizations with RUM access enabled in Traversal (contact the Traversal representative); RUM rolling out to enabled orgs "requires an existing Datadog connection with access to the relevant RUM applications". Traversal sends only investigation-relevant RUM fields and does not retrieve Session Replay recordings. Coverage depends on Browser SDK placement, sampling, retention filters and RUM retention window. A zero-result query does not prove no customers were affected. (T: traversal-04 §2.1.1; traversal-02 changelog [33])
  - Limits: no numeric quotas on the page. (T: traversal-04 §2.1.1)

##### A.4.1.2 Grafana (Grafana Cloud, Grafana IRM, webhooks, self-hosted)

- **R (resolve-04 §1.1.2 / grafana.md; resolve-03 §12)**
  - Purpose: read dashboards, data sources, alert rules and Grafana IRM schedules; change alert rule thresholds; page people in Grafana IRM.
  - Read: search dashboards and read their panels and queries; list data sources and query metrics, logs, SQL and Zabbix data sources; get an alert rule and its firing history; list Grafana IRM alert groups, teams, users, schedules and shifts and get who is on call; get Adaptive Metrics rules and active series totals; read annotations as change events (deployments, configuration changes). (R: resolve-04 §1.1.2; resolve-03 §12.1)
  - Write: change an alert rule's threshold; page someone in Grafana IRM; acknowledge a page; add a note; escalate; resolve. (R: resolve-04 §1.1.2)
  - Auth: read uses a service account token with the **Viewer** role. Create the service account through the UI or API (`POST /api/serviceaccounts` with `"role":"Viewer"`), then a token (`POST /api/serviceaccounts/<id>/tokens`; the key is shown once). Grafana Cloud can authenticate with a Bearer token. Write, alert thresholds: on Grafana v11 and later add the `alert.provisioning:write` RBAC permission to the service account; on older versions use the Admin role. Write, paging in Grafana IRM: create an API key in Grafana IRM for the user Resolve pages as and paste it into **OnCall bot-user API key**; Grafana IRM does not accept service account tokens for these actions. (R: resolve-04 §1.1.2)
  - Setup: sign in at `agent.resolve.ai/integrations/grafana/connect`; **Add Connection**; enter **Token** and **URL**; for write tools add the RBAC permission or the API key; after a change check the health check. (R: resolve-04 §1.1.2)
  - Config: Token; URL; OnCall bot-user API key (paging). (R: resolve-04 §1.1.2)
  - Deployment: Grafana Cloud via the Resolve UI; self-hosted Grafana requires the Satellite (R: resolve-03 §12.3; `grafanaOnPrem` / `grafanaIntegration` keys, see A.1.1.3). Satellite config: secret key `token` (top-level); `integrations.grafanaIntegration` with `type: grafana`, `connection.useGrafanaProxy: true`, `connection.url`, optional `connection.linksDomainOverride`; deploy `helm upgrade --install oci://... --version <LatestChart> --values resolve-values.yaml --set image.tag=<LatestImage>` (no release name; see Part C). The integration instance is auto-created. (R: resolve-03 §12.2–12.3)
  - Satellite alternate block: `integrations.grafanaOnPrem` with `connection.url`, `connection.alertScrapingEnabled: true`, `domainAllowList`, `integrationScopes`. (R: resolve-03 §12.3)
  - Alerts: integration > **Edit** > **Webhooks** > `+`; name the token; follow the generated instructions. Grafana Cloud: add a webhook contact point with the instructions shown and a **Notification Policy**. The webhook URL and token format are not shown. Two alert paths: the webhook and AlertManager scraping (`alertScrapingEnabled`). (R: resolve-04 §1.1.2; resolve-03 §12.4)
  - Supported data sources (FAQ): Tempo, Loki, Prometheus, Mimir, Alert Manager, Elasticsearch, ClickHouse, SolarWinds, Pyroscope, and all supported plugins. (R: resolve-04 §1.1.2)
  - Caveats: Viewer is sufficient for read; older versions need Admin for write; IRM paging needs a separate IRM API key. (R: resolve-04 §1.1.2)
  - Satellite redaction: none named for Grafana. The example redaction block in resolve-02 uses AWS-style fields for `type: grafana`, likely an example error. (R: resolve-02 §15 #10)
- **T (traversal-04 §2.1.4 / grafana.md; traversal-04 §2.2.2, §2.3.1, §2.4.1)**
  - Purpose: query dashboards, metrics, logs, traces and alerts through Grafana.
  - Read: dashboard panel definitions and queries; Grafana-managed alert rules and their states; metrics, logs and traces via the data source proxy.
  - Write: optional. With the Editor role and Access level **Read and write**, Traversal can create silences and create and update dashboards. Each action's run, approval or block setting is on the Actions page. (T: traversal-04 §2.1.4; traversal-01 §4.4 Grafana rows: Silence or snooze an alert (Always allow default), Create a dashboard (Ask first), Update a dashboard (Ask first))
  - Auth: bearer token (recommended): service account with role **Viewer** (Editor for writes), then "Add service account token" (shown once). Username and password: a user with read access; does not work with SSO (Okta, Azure AD, Google). (T: traversal-04 §2.1.4)
  - Setup: (1) copy the base Grafana URL (example `https://your-instance.grafana.net`), not a dashboard link (`.../d/<uid>/...`); (2) Administration > Service Accounts > create with Viewer role > Add service account token; (3) Integrations > Grafana: enter URL and credentials. (T: traversal-04 §2.1.4)
  - Config: URL; credentials (bearer token, or username and password); Access level (Read only or Read and write). Connector: yes. (T: traversal-04 §2.1.4)
  - Dependency: Loki, Mimir and Tempo can be reached "Via Grafana" with the same service account token; Traversal auto-discovers them. (T: traversal-04 §2.3.1, §2.2.2, §2.4.1)
  - Alerts: Grafana-managed alert rules and states are read; no alert webhook is documented for Traversal. (T: traversal-04 §2.1.4)
- Page-level note: Resolve has a Grafana Cloud page (`grafana.md`, resolve-04) and a Grafana On-Prem page (`grafana-on-prem.md`, resolve-03 §12; resolve-04 §0.1 says the self-hosted guide is not in its input). Traversal has one Grafana page covering both. (T: traversal-04 §2.1.4)

##### A.4.1.3 Splunk Observability Cloud

- **R (resolve-04 §1.1.3 / splunk-observability.md)**
  - Purpose: ingest metrics, logs, dashboards and traces for incident investigations (the intro says logs; no log tool is listed; see Part C).
  - Read: query metrics; list metric names, dimensions and dimension values; search spans and get traces; search dashboards and read charts, queries and variables; list detectors and alerts.
  - Write: none listed.
  - Auth: Org Access Token with API permissions: Settings > Access Tokens > Create Token; name `resolve-token`; **API Token with Roles**; token scope `read_only`; Permissions tab default "Only Admins can read"; expiry 1 year recommended.
  - Setup: open the Splunk Observability integration > **Add Connection**; name (example `Splunk-Observability-Main`); Environments (blank for all); paste the Org Access Token; enter **Realm** (`us0`, `us1`, `eu0`; appears in `app.<realm>.signalfx.com`); optional Sensitive Data Redaction; turn on **Service Map Enabled**; **Save**.
  - Satellite: secret key `token`; `integrations.splunkObservability` with `type: "splunkObservability"`, `connection.realm`, optional `redactionConfig.enabled`. The Satellite section does not mention Service Map. (R: resolve-04 §1.1.3)
  - Alerts: not described; detectors and alerts are read-only tools. Deployment: Cloud and Satellite.
- **T**: Splunk Observability is not in the Traversal research. The Traversal "Splunk" integration is Splunk Enterprise (A.4.2.4).

##### A.4.1.4 New Relic

- **R (resolve-04 §1.1.4 / new-relic.md)**
  - Purpose: investigate with NRQL, entities, issues, change events and dashboards; receives alerts via webhook.
  - Read: run NRQL queries; list an entity's recent logs; search entities by tag; get an entity and its related entities; list open issues; search incidents; list alert policies and conditions; list an entity's error groups from Errors Inbox; list change events such as deployments; list dashboards and read widgets and queries; list synthetic monitors; list entity types; list the accounts the API key can access.
  - Write: none listed.
  - Auth: New Relic API key with **Key type** `User`, created at the API Keys admin page, scoped to the chosen Account.
  - Setup: API Keys admin page > **Create a Key**; pick the Account; Key type `User`; name `ResolveAI`; copy. In Resolve open `agent.resolve.ai/integrations/newRelic/connect` > **Add Connection**; fill Name, API Key, Environment, Account ID(s); optional **Advanced > Is EU** for EU data centers; **Save**.
  - Alerts: Edit > Webhooks > `+`; name the webhook; follow the in-app instructions.
  - Deployment: Cloud only.
- **T**: not in the Traversal research.

##### A.4.1.5 Dynatrace

- **R (resolve-04 §1.1.5 / dynatrace.md)**
  - Purpose: ingest metrics, logs, dashboards and problems for investigations.
  - Read: search logs and log counts over time; query metrics and list metric names and dimensions; search spans and get traces; list problems; search dashboards and read tiles, queries and variables; run DQL queries. Ingested: infrastructure entities (hosts, services, processes, Smartscape topology used for the service map), alert rules (listed as "what Resolve ingests" but no read tool; see Part C), problems (open and historical, used as alerts), logs (on demand via Grail with DQL), metrics (on demand with the Metric Selector language), dashboards (Platform dashboards).
  - Write: none listed.
  - Auth: two tokens. **Access Token** (classic Environment API; Apps > Access Tokens; name `resolve-access-token`): `metrics.read`, `entities.read`, `problems.read`, `events.read`, `settings.read`. **Platform Token** (Grail and Documents; Account Management > Identity & access management > Platform tokens; name `resolve-platform-token`): `storage:buckets:read`, `storage:bucket-definitions:read`, `storage:logs:read`, `storage:metrics:read`, `storage:spans:read`, `storage:events:read`, `storage:entities:read`, `storage:smartscape:read`, `storage:system:read`, `document:documents:read`.
  - URLs: `apiUrl` (classic) `https://<tenant-id>.live.dynatrace.com`; `appUrl` (platform) `https://<tenant-id>.apps.dynatrace.com`.
  - Setup: Dynatrace integration > **Add Connection**; name (example `Dynatrace-Main`); **Environment** (example `production`); paste Access and Platform tokens; enter API URL and App URL; optional Sensitive Data Redaction; **Save**.
  - Satellite: secret keys `apiToken` (access token) and `appToken` (platform token); `integrations.dynatrace` with `type: "dynatrace"`, `connection.apiUrl`, `connection.appUrl`, optional `redactionConfig.enabled: true`.
  - Alerts: problems are pulled; no webhook.
  - Deployment: Cloud and Satellite.
- **T (traversal-04 §2.1.2 / dynatrace.md)**
  - Purpose: pull entities, Davis-detected problems, metrics, logs, traces and Grail data.
  - Read: entities and topology (host, service, process, application, dependencies); problems; metrics; events; logs (classic and Grail DQL); spans and traces; settings (read-only, e.g. anomaly-detection rules).
  - Write: none documented; settings are read-only.
  - Two API surfaces (connect either or both): Classic Environment API at `*.live.dynatrace.com` with API token (`dt0c01...`), covering entities, problems, events, classic metrics, classic logs and SLOs; Platform / Grail at `*.apps.dynatrace.com` with OAuth 2.0 client credentials, covering DQL against logs, events, spans, metrics and bizevents.
  - Deployment fit: Managed or self-hosted: Classic only (Grail is SaaS-only). SaaS Grail-only: OAuth client only. SaaS mid-migration: both.
  - Classic token scopes: minimum `metrics.read` (required to connect; powers `/api/v2/metrics/query`); recommended `entities.read`, `problems.read`, `events.read`, `releases.read` (only where Releases is enabled; falls back to events), `settings.read`, `logs.read`, `slo.read`, `traces.lookup`. Traversal reads only metrics until the other scopes are granted.
  - Platform OAuth client scopes: minimum to connect `document:documents:read`; data scopes `storage:buckets:read` (required with any `storage:<table>:read`), `storage:metrics:read`, `storage:logs:read`, `storage:events:read`, `storage:spans:read`, `storage:bizevents:read`, `storage:system:read`. Without `storage:buckets:read`, DQL returns zero records with the notice "No bucket permissions for table <name>"; `dt.entity.*` does not need it. Traversal reads no Grail data until a `storage:*:read` scope is granted.
  - Setup: Classic: Settings > Integration > Dynatrace API > Generate token; choose scopes; copy (shown once); note the Classic Environment URL (`https://<env-id>.live.dynatrace.com`; managed form `https://<your-domain>/e/<env-id>`). Platform: Account Management > Identity & access management > OAuth clients > Create client; storage scopes; copy Client ID, Client secret, Account URN (secret shown once); Platform URL `https://<env-id>.apps.dynatrace.com`. Integrations > Dynatrace: fill the Classic and/or Platform section; **Save**; the check reports pass or fail per surface.
  - Config: Classic Environment URL; API Token; Platform URL; OAuth Client ID (starts `dt0s02.`); OAuth Client Secret; Account URN (`urn:dtaccount:<uuid>`, from Account Management > Overview).
  - Connector: yes. Troubleshooting: classic permission error means regenerate the token with `metrics.read`; "no data" or permission error on one query means the scope is missing; mixing Classic and Platform hosts is rejected; a Grail SSO error means check the Client ID, Secret and Account URN (URN, not environment ID).

##### A.4.1.6 AppDynamics (T only)

- **T (traversal-04 §2.1.3 / appdynamics.md)**
  - Purpose: pull application metrics and request snapshots.
  - Read: metrics across tiers, nodes and backends; "logs" are request snapshots (transaction snapshots for slow or erroring requests).
  - Write: none documented.
  - Auth: OAuth. Traversal requests and refreshes access tokens itself from the API client's Client ID and Client Secret. Do not generate a temporary access token in the UI.
  - Roles on the API client: `Applications & Dashboards Viewer (Default)` and `Dashboards Viewer (Default)`.
  - Setup: Controller UI as an Account Owner or API-client manager; User name > Administration > API Clients > **+ Create**; Client Name and description; **Generate Secret** (shown once); add the two viewer roles; save; find Controller URL and Controller Account under Administration > Account Overview (or "My Splunk AppDynamics Account"); Integrations > AppDynamics: enter Client ID, Client Secret, Base URL; **Save**.
  - Config: Client ID (format `<apiClientName>@<accountName>`, e.g. `traversal@mycompany`); Client Secret; Base URL (controller URL, e.g. `https://example.saas.appdynamics.com`; not the token URL).
  - Connector: yes. Caveat: empty or unauthorized responses mean check roles and the Client ID format.
- **R**: AppDynamics is not in the Resolve research (only the Resolve library lists it, resolve-05 §7.1 names; no integration page).

##### A.4.1.7 Coralogix (T only; R library only)

- **T (traversal-04 §2.1.5 / coralogix.md)**
  - Purpose: query logs and metrics during investigations.
  - Read: logs; metrics. No detail on query language or fields.
  - Write: none documented.
  - Auth: personal API key from Settings > API Keys > Personal Keys > **+ New Key**, role preset **DataQuerying**; shown once.
  - Endpoints by region: EU1 `https://api.coralogix.com`; EU2 `https://api.eu2.coralogix.com`; US1 `https://api.coralogix.us`; US2 `https://api.cx498.coralogix.com`; AP1 (India) `https://api.app.coralogix.in`; AP2 (Singapore) `https://api.coralogixsg.com`. Region can be read from the account URL (`your-team.cx498.coralogix.com` is US2).
  - Config: API endpoint; API key. Connector: not mentioned. Limits: none stated; page is short.
- **R**: Coralogix appears in the Resolve library (resolve-05 §7.1) and in Prometheus auth as a bearer-token cloud (T: traversal-04 §2.2.1 mentions Coralogix in the Prometheus block); no Resolve page is in the research.

#### A.4.2 Metrics

##### A.4.2.1 Prometheus

- **T (traversal-04 §2.2.1 / prometheus.md)**
  - Purpose: query time-series metrics.
  - Read: PromQL instant and range queries; label names and values.
  - Write: none documented.
  - Auth by deployment type: Grafana Cloud: Basic authentication (username is the numeric instance ID; password is a `glc_...` access policy token with scope `metrics:read` for the stack; bearer does not work). Self-hosted: optional basic auth. Other cloud (Amazon Managed Prometheus, Coralogix): Bearer token.
  - Setup (Grafana Cloud): log in at grafana.com/auth/sign-in and launch the stack; Connections > Data sources > `grafanacloud-<stack>-prom`; copy the Prometheus server URL (e.g. `https://prometheus-prod-XX-prod-us-west-0.grafana.net/api/prom`) and the instance ID from the Authentication User field; Portal > Security > Access Policies > Create access policy with `metrics:read` for the stack; Add token; copy `glc_...`; Integrations > Prometheus: Server URL; Basic Authentication; Username (instance ID); Password (token).
  - Self-hosted setup: Server URL (e.g. `http://prometheus:9090`); if behind a proxy or Grafana use the direct URL from the data source Connection section, not the dashboard URL.
  - Connector: yes.
- **R (resolve-03 §1.9; resolve-01 §12.1)**: Prometheus is a Satellite type `prometheus` (`prometheusOnPrem`) with `url`, `serviceMapEnabled`, `serviceMapFilters` (example `client_service_namespace` = `default,demo`), `datasourceUid`, `multiTenantScopes`, `requestHeadersOverrides`, `alertRulesApiHost`. No Resolve Prometheus Cloud page in the research. (R: resolve-01 §12.1–12.2; resolve-05 §7.1 library)

##### A.4.2.2 Mimir

- **T (traversal-04 §2.2.2 / mimir.md)**
  - Purpose: query long-term Prometheus metrics storage.
  - Read: PromQL instant and range queries; labels.
  - Write: none documented.
  - Auth: none, bearer token or basic auth, depending on the proxy or gateway in front of Mimir (Mimir has no built-in authentication).
  - Multi-tenancy: `X-Scope-OrgID` header sent on every request when an org ID is set.
  - Setup: direct connection: Mimir HTTP API endpoint including `/prometheus` (e.g. `https://mimir.yourcompany.com/prometheus`); or Via Grafana: no extra setup beyond the Grafana integration; Traversal auto-discovers Mimir through the Grafana service account. Grafana handles tenancy.
  - Config: Mimir URL (with `/prometheus`); credentials (optional); Organization ID (optional, multi-tenant only). Connector: yes.
- **R**: no Resolve Mimir page; Resolve Satellite type `prometheus` and `multiTenantScopes` cover the pattern (resolve-01 §12.1).

##### A.4.2.3 VictoriaMetrics (and VictoriaLogs)

- **T (traversal-04 §2.2.3 / victoria-metrics.md)**
  - Purpose: query metrics. Read: time series via PromQL instant and range; labels. Write: none documented.
  - Setup: not self-serve. The user contacts the Traversal representative with cluster URLs (e.g. `https://vm.example.com:8428`) and the auth type (basic, bearer or none). Connector: if not internet-reachable, Traversal reaches it through a Connector in the customer's network.
- **R (resolve-04 §1.2.9 / victorialogs.md; resolve-04 §0.2)**
  - Purpose: query logs (page is titled VictoriaLogs; body refers to VictoriaMetrics; see Part C).
  - Read: search logs; query log counts and aggregations over time. Write: none.
  - Auth: read-only API key from VictoriaMetrics; set in the UI as **Advanced Settings > Auth Type** `bearer` and **Token**. Enterprise: a Satellite secret with key `token`.
  - Cloud setup: open the integrations page > **Add Connection**; name (example `Production VictoriaLogs`); Environments; URL for the VictoriaMetrics instance; optional **Advanced Settings** for auth; **Save**.
  - Satellite: `integrations.victoriaMetricsIntegration`, `type: prometheus`, `create: true`, `connection.url`. The Enterprise example omits `secretName`, so the token is not linked to the connection (Part C).
  - Alerts: not described. Deployment: Cloud and Satellite.

#### A.4.3 Logs and search platforms

##### A.4.3.1 Splunk Enterprise

- **R (resolve-04 §1.2.1 / splunk-enterprise.md; resolve-04 §0.6)**
  - Purpose: query logs and saved searches; receives Splunk alerts via webhook. Satellite required; no Cloud path.
  - Read: run SPL searches; list and run saved searches; list indexes, sourcetypes, sources, hosts and fields; get an index's size, retention and event count; search dashboards and read panels and queries; list knowledge objects (macros, data models, lookups); get the server version and deployment details.
  - Write: none listed.
  - Auth: a dedicated service account with the **Power** role plus the `rest_access_server_endpoints` capability (not in Power by default). A REST authentication token (bearer) for that account. GUI: User = service account; **Audience** = a specific identifier (example `resolve-ai-access`). REST: `curl -k -u <user>:<password> -X POST https://<splunk-server>:8089/services/authorization/tokens?output_mode=json --data name=resolve-access-key --data audience=Power`. The bearer token is shown once.
  - Satellite setup: create a secret with key `token`; `integrations.splunkIntegration`, `type: splunk`, `create: true`, `secretName`, `connection.url`, `connection.mandatoryQueryFields` (example `["index", "splunk_server_group", "sourcetype"]`); apply the Helm command with no release name; verify health checks on the Splunk integration page.
  - Alerts: in Resolve open the Splunk integration > **Edit** > **Webhooks** > `+`; in Splunk add the Resolve webhook URL as a webhook alert action on each alert; alerts must have **Sharing** set to **App** or **Global**; allowlist the Resolve webhook endpoint in Splunk's webhook allowlist.
  - Optional masking: `props.conf` in `/opt/splunk/etc/system/local` on search heads with a `SEDCMD-url` rule rewriting `https://api.app0.resolve.ai/...` to `XXXX-XXXX-XXXX` for `[source::.../var/log/splunk/splunkd*]`; restart splunkd.
  - Config: `url`, `mandatoryQueryFields`, secret `token`. Limits: `mandatoryQueryFields` forces every Resolve query to include the listed fields; Audience conflict (GUI "resolve-ai-access" versus REST `audience=Power`; Part C).
- **T (traversal-04 §2.3.4 / splunk.md; traversal-04 §0.3)**
  - Purpose: run read-only searches on indexed logs.
  - Read: search results via SPL. Write: none documented; "read-only".
  - URL: the splunkd management URL over HTTPS, usually port `8089` (e.g. `https://splunk.mycompany.com:8089`). Base URL only, before any `/services/...` path. Do not use the Web UI URL (often `8000`).
  - Splunk Cloud: port 8089 is closed by default; the administrator must allow-list Traversal's connecting IPs on the management port.
  - Auth: bearer token (token auth must be enabled; creator role needs `edit_tokens_own` for self or `edit_tokens_all` for any user; the target user must exist; LDAP or SAML may affect creation; Settings > Tokens > New Token for a user with read access to the indexes; shown once). Username and password: a user with read access; Traversal manages the session key itself.
  - Config: REST API base URL; credentials. Connector: yes. On failure check: URL is the management API over HTTPS; the user or token can read the indexes; the URL has no `/services/...` path.

##### A.4.3.2 Elasticsearch

- **R (resolve-04 §1.2.2 / elasticsearch.md; resolve-03 §13)**
  - Purpose: search logs and documents, query metrics, read APM spans. Cloud integration; self-hosted needs the Satellite.
  - Read: search logs and documents with Query DSL or ES|QL; get a document by ID; query metrics; search APM spans, get traces and aggregate spans; list indices; get mappings and shards.
  - Write: none listed.
  - Auth: read-only API key. Create in Stack Management > API Keys, or by REST (`PUT` to `/_security/api_key` with `{"name":"resolve-ai-api-access"}`). UI role descriptor: `cluster`: `cluster:monitor/main`, `cluster:monitor/stats`, `cluster:monitor/state`; `indices`: `names: ["*"]`, `privileges: ["read", "view_index_metadata", "monitor"]`. Encoded token shown once.
  - Setup: login to Resolve > Elasticsearch Cloud > **Add Connection** > Name, Url (with port), Token (the API key).
  - Config: Url; Token.
  - Alerts: not described.
  - Deployment: Cloud through the UI; self-hosted through the Satellite (`elasticsearch` type, `url`, `indexAllowList`; secret `token`; secret name shown as both `elasticsearch-resolve-access-token` and `elastic-resolve-access-token`; see Part C).
  - Limits: the REST example uses `curl -k` and its JSON body is missing a closing brace; the section header says "Service Account Token" but the steps create an API key.
- **T (traversal-04 §2.3.2 / elasticsearch.md)**
  - Purpose: query log indices and use results as evidence. Read: documents from log indices. Write: none documented.
  - Auth, Elastic Cloud: encoded API key created at Settings > Access > API keys > Create API key with read access to the indices; use a **user** API key, not a cross-cluster key.
  - Auth, self-managed: username and password of a user with read access; API key (single encoded value from Stack Management > Security > API keys); or **API Key with ID** when Elastic shows separate `id` and `api_key`.
  - Setup: Elastic Cloud: Help icon > Connection details > copy the Elasticsearch endpoint (e.g. `https://my-project-XXXX.es.us-central1.gcp.elastic.cloud`); self-managed e.g. `https://elasticsearch.mycompany.com:9200`; create the credential; Integrations > Elasticsearch: Host and Authentication.
  - Config: Host; Authentication (API Key, API Key with ID, or username and password). Connector: yes. Caveat: the endpoint is the Elasticsearch URL, not Kibana.

##### A.4.3.3 OpenSearch

- **R (resolve-04 §1.2.3 / opensearch.md)**
  - Purpose: search logs and documents; read OpenTelemetry metrics and trace indices stored by Data Prepper; read dashboards. Satellite only.
  - Read: search logs with Query DSL; query OpenTelemetry metrics stored by Data Prepper; search spans, get traces and aggregate spans from Data Prepper trace indices; search dashboards and read panels and queries; list indices; get cluster health.
  - Write: none listed.
  - Auth: JWT. OpenSearch 2.11 is the earliest version supporting JWT. Update the domain access policy to allow JWT users; create keys with `openssl genrsa -out privatekey.pem 2048` and `openssl rsa -in privatekey.pem -pubout -out publickey.pem`; in the OpenSearch Service console, Domain configuration > JWT authentication and authorization; enable and upload or paste the public key; optional Subject key and Roles key (blank uses defaults). Create the token with a library (Node `jsonwebtoken`, Python `pyjwt`), algorithm `RS256` (or `ES256`), payload example `sub: "opensearch-user"`, `roles: ["all_access"]`, optional `issuer`.
  - Satellite setup: secret with top-level key `token` (the JWT); `integrations.opensearchIntegration`, `type: opensearch`, `create: true`, `secretName`, `connection.url`; optional `connection.authType` (`bearer` default, sends `token`; or `basic`, sends `username` and `password`); optional `connection.healthCheckIndex` (for users with no cluster permissions); install with the no-release-name command; instance auto-created under "Opensearch".
  - Config: `url` (required); `authType` (default `bearer`); `healthCheckIndex` (not set).
  - Alerts: not described. Deployment: Satellite only.
  - Limits: JWT needs OpenSearch 2.11 or later; the Satellite section calls the value an "API Key" but uses a JWT (Part C).
- **T (traversal-04 §2.3.3 / opensearch.md)**
  - Purpose: query log and event indices. Read: documents from log and event indices. Write: none documented.
  - Hosts: one or more OpenSearch host URLs (e.g. `https://opensearch.mycompany.com:9200`).
  - Auth options: username and password of a read-only role in OpenSearch Dashboards assigned to a user; API key (single encoded value, read-only); API key with ID (**API Key ID** and **API Key Secret**); bearer token only if the cluster accepts `Authorization: Bearer <token>` (typically JWT; signed by a trusted issuer; subject or role claims must map to OpenSearch permissions; test with `curl -H "Authorization: Bearer $TOKEN" https://opensearch.example.com:9200/_cluster/health`; On-Behalf-Of tokens are short-lived and usually a poor fit).
  - Config: host URLs; credentials; optional **Base URL for UI** (OpenSearch Dashboards URL for clickable links). Connector: yes.

##### A.4.3.4 Humio (Falcon LogScale) (R only)

- **R (resolve-04 §1.2.4 / humio.md)**
  - Purpose: search logs and read alert rules.
  - Read: search logs; query log counts and aggregations; list repositories and views; list alert rules.
  - Write: none listed.
  - Auth: API token sent as bearer token; needs read access to every repository and view Resolve should search, and to the alerts in those repositories.
  - Cloud setup: Humio > select **Cloud**; Name; Environments; Url (base URL, e.g. `https://logs.example.com`); Token; optional **Advanced**: **Search Domain Allow List** (empty = all repositories and views the token can access), **Links Domain Override** (empty = base URL); **Save**; **Check Health** (lists repositories and views, counts alert rules).
  - Satellite: secret key `token`; `integrations.humioIntegration`, `type: humio`, `create: true`, `secretName`, `connection.url`, optional `connection.searchDomainAllowList` (list), optional `connection.linksDomainOverride`.
  - Alerts: not described beyond reading alert rules. Deployment: Cloud and Satellite.

##### A.4.3.5 Logz.io (R only)

- **R (resolve-04 §1.2.5 / logz-io.md)**
  - Purpose: search logs. Read: search logs; log counts and aggregations.
  - Auth: API token for the account whose logs Resolve should search; region-specific API URL (e.g. `api.logz.io`, `api-eu.logz.io`).
  - Cloud setup: Logz.io > **Cloud**; Name; Environments; **Url** (API URL; `https://` used if no scheme) and **Api Token**; **Save**; **Check Health** (searches the last 10 minutes of logs).
  - Satellite: secret key `apiToken`; `integrations.logzioIntegration`, `type: logzio`, `create: true`, `secretName`, `connection.url`.
  - Alerts: not described. Write: none.

##### A.4.3.6 LogZilla (R only)

- **R (resolve-04 §1.2.6 / logzilla.md)**
  - Purpose: search log events, including syslog.
  - Read: search log events by message text, host, program, severity or facility.
  - Auth: user-level API token. Create in LogZilla Cloud at Settings > Auth Tokens, or on self-hosted with `logzilla authtoken create -U <user>`. Tokens starting with `ingest-` cannot search; Resolve rejects them.
  - Cloud setup: LogZilla > **Cloud**; Name; Environments; Base Url (e.g. `https://acme.logzilla.cloud`) and Api Token; **Save**; **Check Health** (searches the last 10 minutes of events).
  - Satellite: secret key `apiToken`; `integrations.logzillaIntegration`, `type: logzilla`, `create: true`, `secretName`, `connection.baseUrl`.
  - Limits: use `https://` where possible; the token is sent with every request. Alerts: not described.

##### A.4.3.7 Scalyr (R only)

- **R (resolve-04 §1.2.7 / scalyr.md)**
  - Purpose: log integration. Read: no tool table in the source. Write: none.
  - Auth: Scalyr API key from `app.scalyr.com/help/api-keys`; the API token needs **Log Read Access**.
  - Cloud setup: Integrations > Scalyr > **Add Connection**; Name; Environments (one per row, matching the Satellite install); API key; optional sensitive data redaction; **Save**.
  - Satellite: secret key `token`; `integrations.scalyrOnPrem`, `type: "scalyr"`, `create: true`, `secretName`; optional `connection.redactionConfig.enabled: true`; no-release-name Helm form.

##### A.4.3.8 Sumo Logic (R only)

- **R (resolve-04 §1.2.8 / sumologic.md)**
  - Purpose: search logs; list source categories and fields.
  - Read: search logs; log counts and aggregations; list source categories and log fields.
  - Auth and scopes: Access ID and Access Key. The token needs **Run Log Search**, **Run Metric Search** and **View Monitors** (no monitor read tool is listed; Part C).
  - Cloud setup: Integrations > Sumologic > **Add Connection**; Name; Environments (one per row); API Endpoint from the dropdown; Access ID; Access Key; **Save**.
  - Satellite (private network): secret with `accessId` and `accessKey`; `integrations.sumologicOnPrem`, `type: sumologic`, `create: true`, `secretName`, `connection.url` (example `https://api.us2.sumologic.com`); Helm release name `resolve-satellite`.

##### A.4.3.9 VictoriaLogs: see A.4.2.3.

##### A.4.3.10 Cribl Search (R only)

- **R (resolve-04 §1.2.10 / cribl-search.md)**
  - Purpose: read-only access to data in a Cribl.Cloud workspace, including Cribl Lake, object stores and other datasets.
  - Read: run Cribl Search queries; list datasets; list saved searches. Write: none.
  - Auth: Cribl.Cloud API Credential (Client ID and Client Secret), created by an Owner or Admin. Read-only setup: **Organization Permissions** set to **User**; under **Workspace Access**, give the workspace **Member** permission with the **User** Cribl Search permission. Per-credential permissions need a plan that includes Organization Permissions; without it every API Credential has Admin access.
  - Workspace and org ID: from `https://<workspace>-<organization>.cribl.cloud`.
  - Cloud setup: Integrations > **Cribl Search** > **Add Connection**; Name; Environments; Workspace name; Organization ID; Client ID; Client secret; **Save**; **Check Health** (requests a token and lists search jobs).
  - Satellite: v1.1.62 or later; secret key `clientSecret`; `integrations.cribl-search-main`, `type: criblSearch`, `create: true`, `secretName`, `connection.workspaceName`, `connection.organizationId`, `connection.clientId`.

#### A.4.4 SQL, warehouse and database data

Data-warehouse sub-section lives in A.9. ClickHouse, Snowflake, MotherDuck and Athena are described there; the blocks below cover the log-store ClickHouse usage only by pointer.

#### A.4.5 Traces

##### A.4.5.1 Tempo

- **T (traversal-04 §2.4.1 / tempo.md)**
  - Purpose: query distributed traces. Read: traces searched by tags and fetched by trace ID. Write: none documented.
  - Two access modes: Direct Tempo endpoint (Tempo base URL for monolithic; query-frontend or gateway for microservices; or Grafana Cloud `https://<your-stack>.grafana.net/tempo`; do not add `/api/traces/<trace_id>`). Grafana datasource proxy: `https://<your-grafana-host>/api/datasources/proxy/uid/<uid>` where `<uid>` is the data source UID from the Grafana edit URL (`/connections/datasources/edit/<uid>` or `/datasources/edit/<uid>`); example `https://grafana.example.com/api/datasources/proxy/uid/tempo`; do not copy the Connection URL.
  - Auth: optional bearer token and optional `X-Scope-OrgID`. Direct: the token authenticates to a gateway or reverse proxy. Grafana proxy: the token must authenticate to Grafana.
  - Config: URL; optional token; optional Organization ID. Connector: yes.
- **R (resolve-01 §12.1 `tempoOnPrem`; resolve-05 §7.1 library; resolve-06 §7)**: Tempo appears as Satellite type `tempo` with `datasourceUid`, `multiTenantScopes`, `alertRulesApiHost`, `requestHeadersOverrides`, `url`. Resolve's blog mentions Tempo traces in case studies only.

#### A.4.6 Alerts and errors

##### A.4.6.1 Alertmanager

- **T (traversal-04 §2.5.1 / alertmanager.md)**
  - Purpose: query alerts currently held by an Alertmanager endpoint, including Grafana-managed Alertmanager.
  - Read: active alerts and alert groups; silenced and inhibited alerts when a question needs them. Write: none documented.
  - Auth: optional bearer token; optional Organization ID only when the deployment expects `X-Scope-OrgID`.
  - Setup: base URL (e.g. `https://alertmanager.example.com:9093` or `https://alertmanager-us-central1.grafana.net`; for Grafana copy the HTTP URL from Connections > Data sources > Alertmanager). Do not enter a dashboard URL or `/api/v2/alerts`. If Grafana provisions the data source, ask the administrator for the direct URL and credentials.
  - Config: URL; optional token; optional Organization ID. Connector: yes.
- **R (resolve-04 §0.1, §2.2)**: Resolve Alertmanager is Cloud-only (webhook-based; see A.3.1), with the Satellite key `alertManagerOnPrem` / type `alertManager` in the reference schema (resolve-01 §12.1). Part C item C-SRC-2.

##### A.4.6.2 Sentry

- **R (resolve-04 §1.1.10 / sentry.md)**
  - Purpose: read-only access to Sentry data as evidence; receives issue alerts.
  - Read: search issues and get details; list an issue's events and get a full event with its stack trace; query error events and event volume over time; search spans and get traces; list alert rules.
  - Write: none; read-only.
  - Auth: **Personal Token** with `org:read`, `project:read`, `event:read`, `alerts:read`. Sentry Organization Tokens are not sufficient. Admin permissions in Sentry needed to create a Personal Token.
  - Setup: Sentry integration > **Add Connection**; Name (example `Sentry-Production`); Personal Token; Organization Slug; Sentry URL; **Save**.
  - Alerts: integration > **Edit** > **Webhooks** > `+`; save the generated webhook URL. In Sentry: Developer Settings > Custom Integrations > **Create New Integration** > **Internal Integration**; name it; enter the Resolve webhook URL; enable **Alert Rule Action**; save. On each alert rule: **Edit Rule** > Then > **Send a notification via an integration** > the custom integration.
  - Deployment: Cloud only.
- **T (traversal-04 §2.6.1 / sentry.md)**
  - Purpose: pull error context and issue information to reference ongoing and past incidents.
  - Read: events (error and performance); issues (grouped errors with status and metadata); releases (metadata to correlate errors with deploys). Write: none ("Traversal only ever reads from Sentry. Every scope below is read-only.").
  - Auth: Sentry API auth token. The DSN is the write-only SDK ingestion key and does not authorize reads.
  - Scopes (set every resource to Read): `event:read`, `project:read`, `project:releases`, `org:read`, `member:read`, `team:read`, `alerts:read`.
  - Setup, internal integration (recommended): Settings > Custom Integrations > Create New Integration > Internal; name (e.g. `traversal-prod`); grant read scopes; copy the auth token; org-scoped, survives staff leaving. Setup, personal auth token (fallback): Settings > Auth Tokens > Create New Token; read scopes; non-expiring; shown once; tied to an individual account.
  - Config: Auth Token; Organization Slug (`sentry.io/organizations/my-org`); Base URL (optional; blank = `sentry.io`; `https://de.sentry.io` for EU; instance URL for self-hosted). Connector: yes.

#### A.4.7 Infrastructure, database and synthetic monitoring

##### A.4.7.1 Honeycomb (R only)

- **R (resolve-04 §1.1.6 / honeycomb.md)**
  - Purpose: respond to alerts; import the service map into the Knowledge Graph.
  - Read: run queries on a dataset; list datasets and columns; analyze a column's values; list spans; get a trace and a link to it in Honeycomb; get a span's attributes; run BubbleUp to compare a selection with the baseline; get the service map and a health profile for each service; list and get triggers; list notification recipients; list and get SLOs; list and get boards; list markers (deployments).
  - Write: none listed.
  - Auth: **Configuration Key** (secret only). Classic Ingest Keys do not work. `key_id` not required. Each Configuration Key is scoped to one environment. Create in Manage Environments > the environment > API Keys > Configuration tab > Create Configuration Key.
  - Setup: Honeycomb integration > **Add Connection**; Connection Name (example `honeycomb-production`); Base URL (default `https://api.honeycomb.io`); API Key (Configuration Key); optional **Advanced**: Environments, Service Map toggle, Max Dependencies; **Save** and confirm healthy; view the map at **Knowledge Graph > Application Map** after the next scrape.
  - Config fields: Connection Name; Base URL (`https://api.honeycomb.io`); API Key; Environments (blank = all Resolve environments); Service Map (off; imports dependency graph into the Knowledge Graph); Max Dependencies (default 10,000; range 1 to 64,000).
  - Limits: one environment per connection; create one connection per Honeycomb environment. Cloud only.
- **T**: Honeycomb is not in the Traversal integration list (Part C, item C-HNY-1: the Traversal Knowledge Bank page names Honeycomb as a source).

##### A.4.7.2 Chronosphere (R only)

- **R (resolve-04 §1.1.7 / chronosphere.md)**
  - Purpose: query metrics, logs, traces, events and dashboards; receive alerts through a notifier.
  - Read: query metrics with PromQL; list series, label names, label values and metric metadata; search logs; get a log by ID; log counts over time; list log fields and values; list traces; list events and the labels to filter by; search dashboards and read panels and queries; get metric cardinality by metric and label.
  - Write: none listed.
  - Auth: Chronosphere **service account** API token. The source recommends a "Read-only" service account.
  - Setup: Chronosphere integration > **Add Connection**; Name (example `Chronosphere-Main`); Environments; paste the API token; site domain (example `https://myorg.chronosphere.io`); optional dashboard slugs to allowlist (blank = all dashboards accessible); **Save**.
  - Satellite: secret key `token`; `integrations.chronosphereOnPrem`, `type: "chronosphere"`, `connection.site: <yourcompany.chronosphere.io>`, optional `redactionConfig.enabled`. The reference schema also lists `url`, `alertScrapingFilters`, `dashboardAllowList`.
  - Alerts: Integration > **Edit** > **Webhooks** > `+`; in Chronosphere Alerts > Notifiers create a Notifier with the Resolve webhook URL; enable **Notify when Resolved**; add the Notifier to the team's **Notification Policy**.
  - Limits: site format differs between sections (Part C).

##### A.4.7.3 Wavefront (VMware Aria Operations for Applications) (R only)

- **R (resolve-04 §1.1.8 / wavefront.md)**
  - Purpose: query metrics and read dashboards.
  - Read: query metrics with WQL; list the metric names that dashboards use, and point tags and values; search dashboards by name, description or tag; read charts and queries.
  - Write: none. Auth: Wavefront API token, sent as a bearer token.
  - Setup: Wavefront integration > select **Cloud**; Name; Environments; Url (e.g. `https://yourcompany.wavefront.com`); Token; **Save**; **Check Health** (lists dashboards and runs a test metric query).
  - Satellite: secret key `token`; `integrations.wavefrontIntegration`, `type: "wavefront"`, `connection.url`.
  - Alerts: not described.

##### A.4.7.4 Catchpoint (R only)

- **R (resolve-04 §1.1.9 / catchpoint.md)**
  - Purpose: ingest synthetic monitoring data, tests and alerts.
  - Read: list synthetic tests; get a test's run results and errors; get details of a test run including each transaction step; list alerts; list favorite charts and read Apdex, availability and response-time trends; list nodes and their locations.
  - Write: none. Auth: API key and secret from Settings > API > Create Key.
  - Setup: open the Catchpoint integration > **Add Connection**; enter Connection Name; paste API Key and Secret; optionally set Environments; **Save**; confirm healthy.
  - Cloud only.

##### A.4.7.5 Kloudfuse (R only, Satellite only)

- **R (resolve-04 §1.4.3 / kloudfuse.md)**
  - Purpose: read dashboards and alert silences. Prerequisite: Satellite.
  - Read: search dashboards and read panels and queries; list alert silences. Write: none listed.
  - Auth: Kloudfuse user credentials in a Secret with keys `username` and `password`.
  - Satellite: `integrations.kloudfuseIntegration`, `type: kloudfuse`, `create: true`, `secretName`, `connection.url`; no-release-name Helm form; auto-created.
  - Limits: the secret text says the key must be "the top-level key token: 'username' and 'password'" (Part C).

##### A.4.7.6 LogicMonitor (R only)

- **R (resolve-04 §1.4.1 / logicmonitor.md)**
  - Purpose: read-only access to alerts, devices and datasource data; uses the LogicMonitor REST API v3.
  - Read: list and get alerts; search devices; list a device's datasources and their instances; read datapoints for a datasource instance. Write: none (read-only).
  - Auth: create an API-only user with a role that has **View** on **Resources** and **Alerts** (the built-in `readonly` role also works). Create an API token for that user: **LMv1** (Access ID and Access Key, key shown once) or **Bearer** (one token). Tokens from users with the built-in **Administrator** role are rejected. Requires permission to add users and roles, and **Allow Creation of API Tokens**.
  - Setup: Integrations > LogicMonitor > **Add Connection**; name (example `LogicMonitor Prod`); environments; Company (the `<company>` in `https://<company>.logicmonitor.com`); Auth mode `lmv1` or `bearer`; Access ID and Access key, or API token; optional gateway: Base URL (replaces `https://<company>.logicmonitor.com/santaba/rest`), Request headers overrides (JSON, e.g. `{"X-Api-Key": "<key>"}`), auth mode `gateway`; **Save**; **Check Health**.
  - Satellite: LMv1 needs Satellite v1.1.59 or later; Bearer works on any version. Secret keys `accessId`, `accessKey` (LMv1) or `apiToken` (Bearer), optional `requestHeadersOverrides`; `integrations.logicmonitor-main`, `type: logicMonitor`, `create: true`, `secretName`, `connection.company`, `connection.authMode` (`lmv1`, `bearer` or `gateway`), optional `connection.baseUrl`.
  - Alerts: read through the API, not pushed. Deployment: Cloud and Satellite.

##### A.4.7.7 SolarWinds Database Performance Monitor (DPM) (R only)

- **R (resolve-04 §1.4.2 / solarwinds.md)**
  - Purpose: read database health, query performance, metrics, events and alert configuration. The source has no tool table.
  - Write: none listed.
  - Auth: DPM API token from **Settings** > **API Tokens**; role **Read-Only (with samples)**; a plain **Read Only** token works for everything except query samples.
  - Setup: open SolarWinds DPM, select **Cloud**; Name; Environments; Token; under **Advanced**, Url (default `https://app.vividcortex.com`); **Save**; **Check Health** (calls the API, queries metrics, confirms the token can read samples).
  - Satellite: secret key `token`; `integrations.solarwindsIntegration`, `type: solarwinds`, `connection.url: "https://app.vividcortex.com"`.

##### A.4.7.8 ThousandEyes (T only)

- **T (traversal-04 §7.2 / thousandeyes.md)**
  - Purpose: pull network test data and alert context.
  - Read: network, HTTP and DNS test results; active and historical alerts. Write: none documented.
  - Auth: user API token of type **OAuth Bearer Token**: Manage > Account Settings > Users and Roles > your user > Profile > User API Tokens > OAuth Bearer Token > Create (MFA may prompt); shown once.
  - Config: API token. Connector: not mentioned.
- **R**: not in the Resolve research.


---

### A.5 Code, CI/CD and change sources

#### A.5.1 Git (Resolve) and GitHub, GitLab, Azure DevOps (both)

##### A.5.1.1 Resolve: Git integration: purpose and two independent choices

- Purpose: connect Resolve to the codebase to query code during investigations, pull evidence, and propose code changes for review. (R: resolve-03 §5.1)
- Two independent choices: (1) where Git commands run: **Git on Cloud** (Resolve-managed) or **Git on Satellite** (Kubernetes or ECS); (2) how Resolve authenticates: `github` (Resolve's App for GitHub), `ghe` (BYO GitHub App), or `token` (PAT). All three work on Cloud and on Satellite. (R: resolve-03 §5.1)
- One integration can hold several auth configs under `authConfigs`, e.g. `github` for github.com, `ghe` for on-prem GHE, `token` for GitLab. (R: resolve-03 §5.1–5.2)
- Cloud or Satellite comparison (R: resolve-03 §5.1):

  | Area | Git on Cloud | Git on Satellite |
  |---|---|---|
  | Where commands run | Resolve-managed cloud | A Satellite worker in your environment |
  | Who operates | Resolve | Your team |
  | Repo reachability | From Resolve cloud | From Satellite, incl. private networks and air-gapped instances |
  | Storage | "Resolve-managed persistent storage" | Volume on Satellite: PVC (K8s) or EFS (ECS); "Both are functionally identical." |

- Choose Satellite for private repos, in-cluster data residency, custom networking and cluster-level security; choose Cloud for the fastest setup or when a Satellite cannot be deployed. (R: resolve-03 §5.1)
- Read tools (both): clone, fetch, search repositories and read files; read commit history, diffs and blame; read pull or merge requests including comments and review threads; read pipelines and CI status. (R: resolve-03 §5.3)
- Read capabilities that depend on auth: reading PR data and check status and GitHub Actions runs works with `github` or `ghe` (recommended App permissions), and with `token` against GitHub repos if the token has `Actions: Read`, `Pull requests: Read`, `Checks: Read`, `Contents: Read`, `Metadata: Read`. (R: resolve-03 §5.3)
- Git commands run by the integration (Satellite): network `git clone` and `git fetch`; local read-only history, diffs and file inspection; file system and text tools; write tools when on. Code residency: "Repositories are cloned and managed in your environment. Code stays in your infrastructure, except for investigation snippets that are sent when needed for analysis." (R: resolve-03 §5.1)
- Write tools (both): commit changes to a branch and open a PR or MR (GitHub, GitLab); update a PR or MR title and description; reply to, resolve or reopen review threads; revert a commit (GitHub opens a PR; other providers get a pushed branch); run, retry or cancel GitHub Actions workflows and create a branch (GitHub). Write tools need write access on the credentials and `disableWrites` must not be `true`. (R: resolve-03 §5.3)
- Write tools run with the integration's credentials. Only GitHub can run a write as the approver's own account, through the Resolve-managed app on github.com. (R: resolve-03 §5.3; resolve-02 §1.10)

##### A.5.1.2 Auth types (Resolve Git)

| Auth type | Who it is for | Notes | Source |
|---|---|---|---|
| `github` | github.com through Resolve's App for GitHub | One-click install; no app credentials, no private key, no base URL; works only against github.com; tokens managed by Resolve via installation metadata | resolve-03 §5.2 |
| `ghe` | Customer-owned GitHub App on any variant (github.com, GHE Cloud, GHE Server) | Provide App ID, installation ID, private key and API base URL; air-gapped GHE Server reachable only inside the network | resolve-03 §5.2 |
| `token` | GitLab, Bitbucket, Azure DevOps, self-hosted Git, or GitHub via PAT | Username and PAT; used when an app install is impossible | resolve-03 §5.2 |

- Decision table (R: resolve-03 §5.2): standard github.com with no App policy: `github`; github.com with compliance needing a customer-owned app: `ghe` (base URL `https://api.github.com`); GitHub Enterprise Cloud (`*.ghe.com`): `ghe` (Resolve's App is github.com only); GHE Server reachable from Resolve cloud: `ghe` on Cloud (`baseUrl` at `/api/v3`); GHE Server only inside the network: `ghe` on Satellite; GitLab, Bitbucket, Azure DevOps, self-hosted or PAT: `token`; mixed providers: several auth configs in one integration.
- Matching rules (R: resolve-03 §5.2): `connection.authConfigs.<name>` must match the credential key: `tokenAuthCredentials.<name>` for `type: token`, `gheAuthCredentials.<name>` for `type: ghe`. `trustedCertificateOverrides.<name>` uses the same key. `tokenAuthRemoteURLs` on an auth config defines which repos use it. `ghe.{baseUrl, appId, installationId}` points at the instance and installation; repos are discovered from the installation. The `github` type needs no secret entry.
- Repository URL format: HTTPS only (`https://github.com/org/repo.git`, `https://gitlab.com/...`, `https://bitbucket.org/...`, `https://github.company.com/...`). SSH URLs are not supported. (R: resolve-03 §5.2)

##### A.5.1.3 Resolve Git connection fields and safety switches

| Field | Values | Behaviour | Source |
|---|---|---|---|
| `connection.disableWrites` | `true` | Read-only; turns off all write tools | resolve-03 §5.4 |
| | `false` | Write tools allowed if version and credentials allow | |
| | omitted | Default: `github` or `ghe` present: writes enabled; token-only: read-only | |
| `connection.gitSSLNoVerify` | `true` | Disables SSL verification; docs warn it "weakens transport security. Prefer `trustedCertificateOverrides`" | resolve-03 §5.4 |
| `connection.disabledSubcommands` | list, e.g. `["config", "remote"]` | Blocks listed `git <subcommand>` operations; command validation enforces path safety | resolve-03 §5.4 |
| `connection.commitSigningEmail` | email | Requires `commitSigningPrivateKey` in the secret | resolve-03 §5.4 |

- Ways to get read-only: `disableWrites: true`, or token-only auth with `disableWrites` omitted; also `disabledSubcommands`. (R: resolve-03 §5.4)
- Full connection schema (R: resolve-03 §5.8): `authConfigs.<authName>.type` (`token`|`github`|`ghe`), `tokenAuthRemoteURLs` (required for token), `ghe` (required for ghe), `tokenAuthCredentials.<authName>` (`username`, `token`), `gheAuthCredentials.<authName>` (`privateKey`), `trustedCertificateOverrides.<authName>` (PEM), `gitSSLNoVerify`, `disableWrites`, `disabledSubcommands`, `commitSigningEmail`.

##### A.5.1.4 Resolve: Git on Cloud setup

- Connection screen: `agent.resolve.ai/integrations/git/edit`. (R: resolve-03 §5.7)
- Option 1: GitHub managed auth (recommended): Git Integrations > create a **Cloud** connection > select **GitHub** auth > complete the GitHub authorization or install flow > select repositories > verify health check and repository listing. (R: resolve-03 §5.7)
- Option 2: BYO GitHub App (GHE): instance reachable from Resolve cloud; four values: API base URL (`https://api.github.com` or `https://ghe.your-company.com/api/v3`), App ID, installation ID (from `.../settings/installations/<id>`), private key PEM. Create a Cloud connection; select **GHE** auth; fill the four fields; save; verify. (R: resolve-03 §5.7)
- Option 3: token auth: create a PAT with required scopes; create a Cloud connection; select **Token** auth; provide connection name, username, token and repository HTTPS URLs; verify. (R: resolve-03 §5.7)
- Sign commits on Cloud: open the connection; under **Advanced behavior** turn on **Sign commits**; enter **Committer email** (verified on the signing account); paste the private key into **Private SSH signing key**; save. Verify by asking Resolve to open a PR/MR in a test repo: expect **Verified**. Rotate by leaving the field blank when editing other fields. (R: resolve-03 §5.7)
- Git on Satellite (Kubernetes) setup options: GitHub auth (`integrations.gitGithub` `type: git`, `create: true`, `connection.authConfigs.githubApp.type: "github"`, plus `gitVolume.type: persistentVolumeClaim`; then click **Install GitHub App** in the UI); BYO GHE (`integrations.gitGhe`, `secretName: git-credentials`, `authConfigs.myGheApp` with `type: "ghe"` and `ghe: {baseUrl, appId, installationId}`); token auth (`tokenAuthCredentials.githubToken.{username, token}`, `integrations.gitToken` with `authConfigs.githubToken.type: "token"` and `tokenAuthRemoteURLs`; multi-org keys `githubOrgOneToken`, `githubOrgTwoToken`, `gitlabToken`); mixed auth example `gitMulti` with `githubCloud`, `myGheApp`, `gitlabToken`. (R: resolve-03 §5.8)
- Git on Satellite storage: `emptyDir` (default; `sizeLimit: 10Gi`; ephemeral; full re-clone after pod restart); `persistentVolumeClaim` (production; `accessModes: [ReadWriteOnce]`, `resources.requests.storage: 100Gi` example; persists). Disk sizing: total repo size × 1.5 to 2.0. "Use PVC for production." (R: resolve-03 §5.8)
- Git on Satellite refresh: "Repositories are refreshed during scheduled scrape/health workflows... typically every few minutes depending on your org scrape cadence." No fixed interval. (R: resolve-03 §5.8)
- Git on Satellite "How the path works": Integrations Gateway resolves auth configs and prepares tool commands; GitHub repo lists from installation metadata refresh; token credentials and certs from the secret-backed connection data; GHE private key mints short-lived installation tokens against `baseUrl`; refresh uses `cloneOrFetch` with concurrency limits; read commands can run against specific refs with temporary worktrees; command validation blocks unsafe paths and subcommands. (R: resolve-03 §5.8)
- Git on Satellite troubleshooting: health check failures (token or username in secret; invalid PEM; `authConfigs` keys mismatch secret keys; reachability to the repo host; PEM validity of cert overrides); clone failures (auth failed; timeout; disk pressure; non-HTTPS URL); refresh issues (credentials changed; host connectivity; storage headroom); unexpected read-only (check `disableWrites` explicitly; token-only defaults to read-only; check Satellite version). (R: resolve-03 §5.8)
- Token expiry: health checks and refresh fail for that auth config until credentials are updated. Multiple permission sets: use several auth configs. Adding repos: GitHub or GHE: grant more repos at install or update; token: add URLs under `tokenAuthRemoteURLs` and redeploy. (R: resolve-03 §5.8)
- Size limits: "no hardcoded per-repo size limits in docs-level config"; limits come from Satellite CPU, memory, network and storage. (R: resolve-03 §5.8)
- Custom SSL certificates: secret key `trustedCertificateOverrides` with the same auth-config key as `tokenAuthCredentials`; PEM. (R: resolve-03 §5.8)
- Git on ECS: same Git integration with EFS (`EnableGitVolume=true`); GitHub App auth on ECS: `type: github` in `IntegrationsConfig`, then **Install GitHub App**; token auth: secret in Secrets Manager referenced by ARN in `secretName`. (R: resolve-03 §5.9, §2.10)

##### A.5.1.5 Commit signing (Resolve Git)

- Purpose: Resolve signs the commits it creates (including reverts) with an SSH key so hosts show them as verified. One signing key and one committer email per Git connection, shared by all auth configs. If signing fails, Resolve stops before pushing. (R: resolve-03 §5.6)
- Step 1: `ssh-keygen -t ed25519 -f resolve-commit-signing` (empty passphrase). Existing key: `ssh-keygen -y -P '' -f path/to/private-key` prints the public key only if the key has no passphrase. (R: resolve-03 §5.6)
- Step 2: register the public key on a dedicated machine account. GitHub: Settings > SSH and GPG keys > New SSH key, key type **Signing Key** (the default "Authentication Key" cannot verify commits). GitLab: user settings, usage type **Signing**. Use the same verified email on each host. (R: resolve-03 §5.6)
- Security: anyone with the private key can sign commits as the signing account. (R: resolve-03 §5.6)
- Satellite (Kubernetes): requires v1.1.68 or later; put the private key in the Secret as `commitSigningPrivateKey` (create with `kubectl -n <ns> create secret generic git-credentials --from-file=commitSigningPrivateKey=resolve-commit-signing`, or patch an existing secret with `jq`); add `commitSigningEmail` under the Git connection; `helm upgrade` then `kubectl -n <ns> rollout restart statefulset -l app.kubernetes.io/instance=resolve-satellite`. Turn off: remove `commitSigningPrivateKey` from the secret, then remove `commitSigningEmail` and reapply; if only one is left, Resolve stops before pushing. GitOps tools remove the key on sync unless added at the source. (R: resolve-03 §5.8)
- ECS: requires v1.1.68; store `commitSigningPrivateKey` in the Git secret (Secrets Manager); add `commitSigningEmail`; update the CloudFormation stack; rotate with `aws ecs update-service ... --force-new-deployment`; turn off in the same order as Kubernetes. (R: resolve-03 §2.13)

##### A.5.1.6 Traversal: GitHub

- **T (traversal-04 §4.1 / github.md; traversal-02 changelog [17], [22], [35])**
  - Purpose: correlate incidents with code changes (PRs, commits, files); can open PRs with fixes if enabled.
  - Read: recent PRs, diffs and review comments; commit history and changed files; file contents and code search; GitHub Actions workflow logs and artifact ZIPs (following GitHub's authenticated redirects, including result-storage hosts); read-only GitHub CLI operations for PRs, issues, workflows, releases and repo context.
  - Repository access: API data plus a temporary checkout of an allowed repository for local search and analysis; clones and remote-reference inspection use read-only Git; checkouts run in an ephemeral agent sandbox; credentials are provided only for the sandbox operation and redacted from output.
  - Write: access level **Read and write** (GitHub App Recommended only): comment on, request changes to, and merge PRs; each action's run, approval or block setting is on the Actions page. Opening PRs: off by default; enable by asking the Traversal team; requires the GitHub App (Recommended) or a write-capable PAT; Traversal pushes to a `traversal-ai/` branch and opens the PR; "It doesn't merge pull requests." When Traversal opens a PR, the description starts with a link to the source investigation. (T: traversal-04 §4.1; traversal-02 changelog [22])
  - Auth options: GitHub App (Recommended): Integrations > GitHub > GitHub App (Recommended) > **Install GitHub App**; select accounts and repositories; Installation ID returns automatically; an existing Installation ID can be pasted. GitHub App (read-only): **Install read-only GitHub App**; an Installation ID belongs to one app. Personal access token: `repo` and `read:org` scopes (classic `repo` includes write access; fine-grained tokens work but are not recommended). GitHub Enterprise: PAT with `repo` and `read:org`; API URL e.g. `https://github.yourcompany.com/api/v3`.
  - Permissions, GitHub App (Recommended): repository read and write: Contents, Pull requests; repository read-only: Actions, Checks, Commit statuses, Deployments, Issues, Metadata; organization read-only: Events, Members; account read-only: Copilot Chat, Copilot Editor Context, Events; also read access to issue field and issue type data. Permissions, read-only app: Actions, Checks, Commit statuses, Contents, Deployments, Issues, Metadata, Pull requests (read); Organization: Events, Members; Account: Copilot Chat, Copilot Editor Context, Events.
  - Scoping: optional **Repositories** (`owner/repo`) or **Organization** (org-wide); narrows GitHub access in Traversal.
  - Config: integration type (GitHub App Recommended, GitHub App read-only, Personal Access Token, GitHub Enterprise); Installation ID; token; API URL (GHE); Access level; Repositories or Organization.
  - Connector: required for private or self-hosted endpoints. GHE checkout supports the instance at the hostname root (`https://github.yourcompany.com`, API at `/api/v3`); instances under a path prefix are not compatible with checkout.
  - Read-only checkouts run in an ephemeral sandbox; "Customer repository writes are rejected." Public GitHub and GitHub Enterprise are supported, including private instances reachable through a Connector. (T: traversal-02 changelog [35])

##### A.5.1.7 Resolve: App for GitHub (github.com, BYO GitHub App)

- **R (resolve-03 §6 / app-for-github.md)**
  - Purpose: GitHub connection for code, PRs, Actions and checks. Three ways to connect: github.com via the Resolve-managed app (fastest); bring-your-own GitHub App (GHE Cloud, GHE Server, or github.com when you want to operate the app yourself); token auth (see A.5.1.2).
  - How it works: GitHub issues a short-lived installation token per request; users never manage PATs. The agent pulls code, commits and PRs during an investigation. "When asked for a fix, Resolve proposes code changes and opens a PR for review. It never merges."
  - Read tools: read code, commit history and diffs; read PRs including diffs, comments and review threads; read GitHub Actions workflow runs and definitions; read check runs and commit statuses; read issues, discussions, deployments and merge queues.
  - Write tools: run a GitHub Actions workflow; retry a workflow run; cancel a workflow run; create a branch; open a PR or push changes to an existing PR's branch; revert a commit; update a PR's title and description; reply to, resolve or reopen PR review threads. To turn on write tools: **Read and write** on Contents, Pull requests and Actions. Satellite-run connections need v1.1.56 or later.
  - Runs as: each write tool that needs approval runs as the **Resolve** identity (app's own credentials; GitHub audit log shows the app) or the **Approver** (approver's own GitHub account; can only do what both the app and the approver can do). Choose under **Runs as** for each tool in **Tool permissions** (`agent.resolve.ai/integrations/git/edit`). Approver runs work only with the Resolve-managed app on github.com. An action set to Always allow always runs as Resolve. Resolve records who requested and who approved each write. (R: resolve-03 §6.4; resolve-02 §1.10)
  - Connect via the Resolve-managed app: log in; open `agent.resolve.ai/integrations/git/connect`; create a new integration; add a **Name**; click **Install Application**; in GitHub pick all or a subset of repositories; **Save**. The managed app requests the same permission set as the BYO app. (R: resolve-03 §6.5)
  - BYO GitHub App (R: resolve-03 §6.6): (1) org main page > Settings > Developer settings > GitHub Apps; (2) new app with the name (e.g. `ResolveAI`), Homepage `https://resolve.ai/`, and **Webhook** unchecked **Active** ("Resolve does not consume GitHub webhooks"); (3) repository permissions: Read: checks, commit statuses, deployments, discussions, issues, merge queues, metadata; Read and write: code (Contents), pull requests, actions; repository selection is the lever for keeping workflows out of reach; Read-only on code and PRs keeps Resolve investigate-only, and remediation fails at runtime; (4) credentials: App ID (General tab); private key via **Generate a private key** (`.pem`; shown once); (5) **Install App** at org level, All repositories or Only select repositories; check the permission summary; (6) installation ID: profile > Settings > Applications > Configure (trailing number of the URL); API base URL: github.com `https://api.github.com`; GHE Cloud `https://api.your-org.ghe.com`; GHE Server v2.5+ `https://github.your-company.com/api/v3`; (7) configure Resolve: SaaS path (Cloud, **GHE** auth tab: API base URL, App ID, Installation ID, Private key PEM; save; verify) or Satellite path (**On-prem**, **Add GHE auth**, Satellite Configuration for Git form generates values YAML and secret template; secret `gheAuthCredentials.<authConfigName>.privateKey`; values `integrations.gitGhe` with `type: git`, `secretName: git-credentials`, `connection.authConfigs.myGheApp` with `type: "ghe"`, `ghe.baseUrl`, `appId`, `installationId`; `gitVolume.type: persistentVolumeClaim`; `helm upgrade`).
  - Update note: Actions is now Read and write; an older installation needs the update prompt accepted. No reinstall.
  - Permission per capability (R: resolve-03 §6.7): repository read (clone, file reads, history, diffs): Contents (Read), Metadata (Read); PR data: Pull requests (Read), Contents (Read), Metadata (Read); propose changes and open PRs: Contents (Read & write), Pull requests (Read & write), Metadata (Read); read Actions runs and definitions: Actions (Read); dispatch, retry or cancel runs: Actions (Read & write); PR check status: Checks (Read), Pull requests (Read); commit statuses, deployments, discussions, issues, merge queue: matching read permission. A 403 at runtime usually means a missing permission; update the app, accept the prompt on the installation, retry.
  - Permission detail table (R: resolve-03 §6.6): Actions Read & write; Checks Read; Commit statuses Read; Contents Read & write; Deployments Read; Discussions Read; Issues Read; Merge queues Read; Metadata Read (mandatory base); Pull requests Read & write.
  - FAQ (R: resolve-03 §6.8): data looked at: repo tree; PRs (open and merged) with diffs and review comments; commit metadata; repo metadata (default branch, topics, permissions); workflow definitions and recent runs; check runs and CI status; Issues and Discussions referenced as context. Source code: "No. Source code is streamed from GitHub at runtime only and is not persisted or mirrored"; exception: small snippets in investigations, saved in Resolve SaaS or sent to Slack (conflict; Part C). Changes to repos: via write tools; the app cannot merge or change repo settings. `disableWrites: true` blocks all write paths. Deploy or roll back without asking: only if an admin sets workflow tools to **Always allow**; **Needs approval** (Resolve proposes and waits) or **Blocked**. Turning off workflow triggering: block the workflow tools in Tool permissions (org or team); remove repositories from the installation; set Actions back to read-only on a BYO app, or narrow the fine-grained PAT. GitHub IP allowlist: contact `help@resolve.ai`.
  - Notable: `Actions` is Read-only on older installs; accept update prompt.

##### A.5.1.8 Traversal: GitLab

- **T (traversal-04 §4.2 / gitlab.md)**
  - Purpose: correlate incidents with recent code changes (commits, merge requests). Works with gitlab.com and self-managed.
  - Read: recent MRs, diffs and discussions; commit history and changed files; file contents and code search. Repository access: API plus temporary checkout of an allowed project (read-only Git operations for clone and remote references); projects and groups available are limited by the integration's configuration and credentials; checkouts run in an ephemeral sandbox with the same credential isolation as GitHub.
  - Write: optional. Traversal can open draft merge requests with fixes when asked; off by default; the Traversal team turns it on; requires the `api` scope and a role that can push branches (e.g. **Developer**). "The `api` scope permits writes, so grant it only to a token scoped to projects Traversal may change." Actions: Open or draft an MR (Always allow default), Edit an MR's title/description/target (Always allow default), Push commits to a branch (GitHub, GitLab; Always allow default) (T: traversal-01 §4.4).
  - Token choice: one project: project access token; one group: group access token; unrelated projects: personal access token from a dedicated account that is a member only of those projects.
  - Scopes: `read_api` and `read_repository` for read-only (the default, all Traversal needs); role **Reporter** for project and group tokens.
  - Setup: project token: Settings > Access tokens; Reporter; `read_api`, `read_repository`; expiry; copy; Integrations > GitLab > Project Access Token; numeric Project ID; token. Group token: same at group level; Group Access Token; numeric Group ID. PAT: User Settings > Access Tokens (`gitlab.com/-/user_settings/personal_access_tokens`); `read_api` and `read_repository`; Integrations > GitLab: paste token; Project IDs (comma-separated IDs or paths such as `mygroup/service-api`) or Group ID.
  - Self-hosted: expand **Self-Hosted Configuration**; host base URL (e.g. `https://gitlab.yourcompany.com`); do not include `/api/v4`; HTTPS hostname root with no path prefix.
  - Access caveats: Project IDs and Group ID "don't restrict the token or on-demand reads"; check which projects the token can read. On self-managed GitLab, internal accounts can read Internal projects without membership; for a PAT account limited to assigned projects, ask an admin to mark it **External**.
  - Rotation: rotate before expiry and update in Traversal.
  - Connector: required for private or self-hosted GitLab.
- **R (resolve-03 §5.5 / git.md)**: GitLab is a `token` auth provider in Resolve's Git integration (A.5.1.2). Write (MR creation): scope `api` (the only read-write API scope; `write_repository` alone is not sufficient); owner role at least **Developer** on the connected projects or groups; `disableWrites: false`. Read-only: `read_repository` AND `read_api` (both required); owner role at least **Reporter** (Guest cannot read private code); keep `disableWrites: true`. Classic GitLab PATs are not per-repo; use project or group access tokens or fine-grained PATs. A GitLab project with the "Reject unverified users" push rule needs the pushing account as signing account. Resolve-side GitLab tool list: Clone, fetch, search, read PR/MR data, pipelines (read); Commit changes and open MR, update MR title and description, reply to, resolve or reopen review threads (write), Revert (pushed branch).

##### A.5.1.9 Traversal: Azure DevOps

- **T (traversal-04 §3.2.2 / azure-devops.md; traversal-02 changelog [24])**
  - Purpose: correlate incidents with recent code changes by reading repos and PRs. Works with Azure DevOps Services (`dev.azure.com`) and Azure DevOps Server (on-premises).
  - Read: projects the token can see (discovered automatically); Git repositories in each project; pull requests (recent PRs, diffs, reviewers, review threads); code (file contents, directory listings, code search). The page does not list pipelines or work items as read data, though scopes for Build and Work Items are requested (Part C).
  - Write: none documented.
  - Auth: personal access token. Username and password do not work; Azure DevOps retired alternate credentials. Scopes (all read): Code (Read); Work Items (Read); Build (Read); Project and Team (Read).
  - Setup: User settings > Personal access tokens > New Token; name (e.g. `traversal-prod`); select the org; grant the four read scopes; create and copy immediately; Organization URL `https://dev.azure.com/your-organization` (Services) or collection URL e.g. `https://tfs.yourcompany.com/tfs/DefaultCollection` (Server), without a project name or `/_apis`; Integrations > Azure DevOps: organization URL and token; **Save**.
  - Scoping: Traversal sees what the token's user can see; to narrow, use a dedicated user with limited projects.
  - Caveats: on Azure DevOps Server, code search needs the Code Search extension; without it, repos, files and PRs still work.
  - Connector: yes. Example queries: find `CheckoutService` config; PRs merged into a repo in the hour before an incident; compare stack trace with implementation.
- **R (resolve-03 §10 / azure-devops in library; resolve-05 §7.1)**: Azure DevOps is named in the Resolve integration library only; no Resolve page is in the research.

##### A.5.1.10 Other code hosts

- Bitbucket: Resolve library only (resolve-05 §7.1); Resolve `token` auth covers Bitbucket repos (resolve-03 §5.2).
- Bitbucket read-only PAT scopes (Traversal-side guidance for Resolve token auth): Repositories: Read; Pull requests: Read; Pipelines: Read. (R: resolve-03 §5.5)
- Azure DevOps read-only scopes: Code (Read), Build (Read). (R: resolve-03 §5.5)
- GitHub PAT with `Actions: Read`, `Pull requests: Read`, `Checks: Read`, `Contents: Read`, `Metadata: Read` for read-only Resolve token use (R: resolve-03 §5.3); fine-grained PAT: Read and write on Contents and Pull requests for PR creation; Read-only on Metadata (mandatory), Checks, Commit statuses, Deployments, Discussions, Issues, Merge queues; Actions Read-only or Read and write (R: resolve-03 §5.5).
- GitHub classic PAT: `repo` (private) or `public_repo` (public-only); classic `repo` is broad. (R: resolve-03 §5.5)
- Other code platforms in the Resolve library: GitLab, Bitbucket, Jenkins, Buildkite, argo, Azure DevOps (resolve-05 §7.1). Traversal's library has no Jenkins, Buildkite or Argo integration (T: traversal-05 §6.2).
- Argo: Resolve customer Gametime wired Argo for event sourcing (R: resolve-05 §7.2; resolve-08 blog).
- Jenkins and Buildkite: library entries only (R: resolve-05 §7.1); Jenkins is also a Traversal "VIA MCP" entry (T: traversal-05 §6.3).

#### A.5.2 CI/CD integration (GitHub Actions and pipelines)

- Resolve: Git read tools cover pipelines and CI status (A.5.1.1); GitHub Actions run, retry, cancel and dispatch are write tools (A.5.1.7); the GitHub Actions workflow tools are governed by Always allow, Needs approval or Blocked. (R: resolve-03 §5.3, §6.3; resolve-02 §1.3)
- Resolve action examples in the actions page: deploy or roll back via workflow tools; "Cloudflare managed challenge via a Resolve action" (Terraform change, customer example). (R: resolve-05 §4; resolve-05 §7.11)
- Traversal: GitHub Actions workflow logs and artifact ZIPs can be read (T: traversal-02 changelog [22]); GitHub Actions checks and workflows are read (T: traversal-04 §4.1). Traversal cannot trigger workflows in the research (no write tool for Actions).
- Traversal Azure DevOps pipelines: "Build (Read)" scope requested; pipeline reads are not documented (T: traversal-04 §3.2.2).
- Resolve deploy monitoring: "watch #engineering for deploys; runs post-deploy health checks" (Task trigger "On deploy event"). (R: resolve-05 §3 product__ai-sre)
- Traversal Worker deploy monitoring: deploy monitoring is a Worker use case (T: traversal-05 §4).

### A.6 Paging and incident management

#### A.6.1 Resolve: Primary On-Call (common model)

- Primary On-Call: Resolve is paged first on a team's chosen routes, investigates, then closes or escalates the page. Five vendors offer it: Datadog, PagerDuty, Splunk On-Call, incident.io, Rootly. (R: resolve-04 §0.3)
- Page routing is set per **alert filter**: **Handle pages**, **Investigate**, or **Off**. Applied with **Review and apply** and confirmed with a button named for the choice (e.g. **Confirm and enable Handle pages** on Datadog and Rootly). (R: resolve-04 §0.3)
- Fallback timeout: if Resolve does not act within the timeout, the existing escalation continues and pages the on-call engineer. No default is stated for any vendor. (R: resolve-04 §0.3, §8)
- Take Resolve off the pager: set the filter back to **Investigate** or **Off**; **Review and apply**. Resolve removes its routing rules or paths; the escalation policy it created is left or deleted depending on the vendor. (R: resolve-04 §0.3)
- Terraform: each guide warns that Terraform-managed routing will be overwritten at the next apply unless the same change is made in Terraform. (R: resolve-04 §0.3)
- Admin: the setup needs an org admin in Resolve, or a team admin for the team. (R: resolve-04 §0.3)
- Dedicated paging user: each vendor requires a dedicated user for Resolve, not a person's account; Splunk On-Call and Rootly share one user across all teams on a connection. (R: resolve-04 §0.3)
- Common setup steps: connect the paging tool; send a test event where supported; check health checks on the **Integrations** page. (R: resolve-01 §Primary On-Call setup, primary-on-call-get-started)
- Labels for alert filters: per-tool lists in A.6.2–A.6.6.
- Routing health: Resolve reads the configuration back and reports that routing is verified (Datadog). "Verification changes nothing in PagerDuty" (PagerDuty). (R: resolve-04 §3.1.1, §3.1.3)
- Notes in the paging tool: optional note stating the decision and reason; off by default; turn on **Post decisions to your paging system** under **How Resolve responds** in Integration & Notifications. (R: resolve-01 §Primary On-Call safety)

#### A.6.2 Datadog On-Call (Resolve)

- **R (resolve-04 §3.1.1 / datadog.md)**
  - Purpose: Resolve is paged first through Datadog On-Call on the teams and alerts a team chooses; it closes the page or escalates it to the on-call engineer.
  - Prerequisites: Datadog On-Call set up per team with routing rules or a default escalation policy; permission to invite a user in Datadog; **Actions API Access** on the App Key; admin access in Resolve.
  - App Key scopes (table): `on_call_read` (read escalation policies and team routing rules); `user_access_read` (list users to pick the Datadog user); `on_call_respond` (acknowledge, escalate, resolve, comment on pages); `on_call_write` (create the escalation policy and team routing rule); `workflows_read`, `workflows_write` (create the workflow that delivers pages to Resolve); `monitors_write` (tag monitors selected for routing); `org_app_keys_read` (recommended; check the App Key's scopes). Without these scopes, everything else still works but Primary On-Call cannot be set up.
  - Setup: (1) connect Datadog On-Call: add scopes and enable **Actions API Access**; Resolve checks and lists missing scopes; (2) create a Datadog user (Organization Settings > Users > invite, e.g. `Resolve OnCall Bot`, with an email the organization controls; must be a regular user, not a service account); (3) in Resolve, select that user; (4) configure team routing: choose the team's Datadog On-Call teams; saving does not change Datadog; (5) route pages: set an alert filter to **Handle pages**, **Review and apply**, then **Confirm and enable Handle pages**. Resolve reads the configuration back and reports routing verified.
  - What Resolve changes: adds a copy in front of each of the team's paging rules for the filter's conditions; no webhook to create and no test event; Resolve creates a workflow that delivers pages to it and checks it after every change. Test On-Call Setup Access shows scope status.
  - Labels: `datadog.tags.<tag key>` (any tag on the page, including monitor tags, group tags and priority); `datadog_monitor_id` on its own only; service, team, environment and priority work only as tags; urgency and alert name cannot route pages.
  - Fallback: the escalation policy has Resolve as its first step, followed by a copy of the existing steps; if Resolve does not act within the fallback timeout, Datadog moves to the next step.
  - Limitations: a routing rule with support hours or an acknowledgement timeout cannot route to Resolve; a routing rule with no escalation policy only notifies and does not reach Resolve; a monitor must page exactly one Datadog On-Call team.
  - Take off the pager: set the filter to **Investigate** or **Off**, then **Review and apply**; Resolve removes its routing rules, monitor tags and unused escalation policies. Terraform overwrites apply.
- **T**: Datadog On-Call is not in the Traversal research.

#### A.6.3 PagerDuty

- **R (resolve-04 §3.1.2 / pagerduty.md; resolve-02 §1.10)**
  - Purpose: receive PagerDuty webhooks to trigger investigations; scrape alerts from the PagerDuty API; Primary On-Call.
  - Prerequisites: PagerDuty Admin or Account Owner to create the webhook; admin access to the PagerDuty integrations page in Resolve; a dedicated PagerDuty user for Resolve with an email the organization controls (do not reuse a responder's account; may count toward the license); a role for that user on each team; an escalation policy with a human level behind Resolve on every service Resolve handles; **Event Orchestration** to route only some alerts to Resolve (without it, Resolve takes every page on a service and escalates straight away the ones a filter does not match).
  - Read tools: list and get incidents; list alerts grouped under an incident; list who is on call (across schedules or for one schedule); list and get schedules; list and get escalation policies; list services and users; get the user the API token belongs to.
  - Write tools: page users by creating an incident on a service; acknowledge and resolve an incident; add a note; escalate an incident to a level of its policy; reassign an incident to another escalation policy.
  - Auth and scopes: write tools need an **API Token** that can update incidents, plus the email of the PagerDuty user they act as (**Write From Email**); PagerDuty requires a user's email on every change made through its API. Account API key: full access needed (a read-only key cannot make changes). User API token: user needs the **Responder** base role or higher, or **Responder** or **Manager** team role. Read tools use the **API Token**, or the **On-call API Token** if the API Token is not set.
  - Primary On-Call role table: **Manager** team role on each team (recommended): read incidents, escalation policies, services, schedules, users and teams; acknowledge, resolve, escalate, add notes; create services, escalation policies and Event Orchestrations that route pages; guided setup. **Restricted Access** base role plus **Responder** team role on each team: same reads and incident updates; no configuration changes; manual setup by an admin. Resolve never needs to manage users, teams, schedules or billing, or delete anything.
  - Webhook (Resolve side): Resolve > PagerDuty > **Add Connection**; Name (example `PagerDuty`); skip Environments; **Save**; reopen > **Edit** > **Webhooks** > `+`; name it (example `frontend latency`); copy the Webhook URL and Custom Header; Edit > **Advanced Settings** > enter the **Webhook Secret** > **Save**. Optional: enter the **API Token** under Advanced Settings to enable alert scraping.
  - Webhook (PagerDuty side): open the service > **Integrations** > **Add Webhook**; Webhook URL from Resolve; event subscriptions `incident.triggered`, `incident.resolved`; Custom Header from Resolve; **Add Webhook**; copy the webhook secret into Resolve. Primary On-Call variant uses Generic Webhooks (v3): Integrations > Generic Webhooks (v3) > New Webhook; Scope Type **Account** or **Team**; subscribe only to the two incident events; custom header `Authorization` with the full value including `Bearer`; save the header before creating the webhook; copy the signing secret into Resolve.
  - Write tools setup: choose a dedicated user (example `resolve-bot@yourcompany.com`); enter that user's email as **Write From Email** in Advanced Settings, plus the API Token; **Save**; **Test PagerDuty Action Prerequisites**.
  - Primary On-Call setup: create the dedicated user (People > Users > Add Users) and give the team roles; as that user, My Profile > User Settings > API Access > **Create API User Token** (shown once) and paste into Resolve as the **On-call API Token**; Resolve shows which user it is connected as, whether it can handle pages and whether it has optional access for guided setup; create the webhook; refresh checks; select the webhook; paste the signing secret; send a test event (webhook > **Manage** > **Test** > **Send Test Event** > confirm; then in Resolve **Verify test event**; "Signed webhook received by Resolve"); route pages: set a filter to **Handle pages** and **Review and apply**.
  - Routing modes: **Every page on a service** (Resolve joins the service's escalation policy as level 1; no new service; integration key unchanged; if other services share the policy, Resolve creates a separate copy with Resolve as level 1 and moves the service to it); **Selected alerts** (per service Resolve creates a new service that pages Resolve first, an escalation policy that pages Resolve and then the original, and an Event Orchestration rule sending selected alerts to the new service; the monitoring tool must replace the integration key with the one Resolve shows; change only the key); **Send every page on [service] instead** (limits Resolve to a filter's alerts without Event Orchestration; Resolve becomes level 1 for every page and escalates unmatched pages straight away; **Route only matching pages instead** reverses it); **Set it up myself** tab (Resolve lists changes as UI steps or API commands; **Check PagerDuty** verifies).
  - Labels: `service`; `pagerduty.summary`, `pagerduty.severity`, `pagerduty.source`, `pagerduty.component`, `pagerduty.group`, `pagerduty.class`, `pagerduty.dedup_key`; `pagerduty.custom_details.<path>`; urgency, priority and team are set after routing and cannot route pages.
  - Fallback: the delay on Resolve's escalation level; if Resolve does not act within it, PagerDuty moves to the next level.
  - Health checks: **Test Webhook Configuration**; webhook delivery status; **Test On-Call Read Access**; **Test On-Call Setup Permissions**; routing health (whether Resolve still takes the first page or PagerDuty changed since setup).
  - Take off the pager: set the filter to **Investigate** or **Off**; **Review and apply**. Every-page routing: Resolve removes only its own level. Selected-alerts routing: Resolve turns off its rule; point the monitoring tool back at the original key; Resolve does not delete the service, policy or Event Orchestration.
  - Terraform: add Resolve's level as the first `rule` block of the escalation policy; also apply service and Event Orchestration changes in Terraform.
  - Deployment: Cloud only.
  - Traversal-side rule for PagerDuty writes: a Worker or service account that asks for a PagerDuty action gets an approval proposal even under Always allow. (T: traversal-01 §4.4; see A.1.3.5.) The Resolve research does not state an equivalent rule.
- **T (traversal-04 §5.1 / pagerduty.md; traversal-02 changelog [36]; traversal-01 §4.4)**
  - Purpose: pull incident details, on-call coverage and escalation history.
  - Read: incidents (status, urgency, service, escalation policy, assignees; filter by service, status, time window); alerts and log entries (the full timeline for one incident); on-calls (who is on call for an escalation policy or schedule, past, current, future); schedules and escalation policies; services, teams, users and maintenance windows. Changelog: "Pulls incident details, on-call coverage and escalation history into an investigation... A single read-only API key is needed to connect."
  - Write: optional. Declare, snooze and resolve incidents, as the organization's action policies allow. Actions: Declare an incident (Ask first), Resolve an incident (Ask first), Silence or snooze an alert (Always allow); see A.1.3.5.
  - Auth: API key; read-only by default; Access level **Read only** unless write is enabled.
  - Write enablement: create the key with **Full access**; in Traversal set Access level to **Read and write**; each change is made as the person behind it, so that person's email must match a PagerDuty user.
  - Setup: Integrations > API Access Keys > Create New API Key; name (e.g. `traversal-prod`); access level Read-only; copy (shown once); Integrations > PagerDuty: paste the key; leave Access level at Read only.
  - Config: API key; Access level. No base URL.
  - Caveats: account-level keys are not tied to one user; Traversal sees whatever the key can see; no scoping to teams or services.
  - Connector: not mentioned.

#### A.6.4 Splunk On-Call (formerly VictorOps)

- **R (resolve-04 §3.1.3 / splunk-on-call.md)**
  - Purpose: scrape incidents from the Splunk On-Call API and ingest them as alerts; during investigations look up who is on call, read on-call schedules, pull the current incident list; Primary On-Call.
  - Prerequisites: Splunk On-Call global admin to create the API key and webhook; admin access in Resolve; a dedicated Splunk On-Call user for Resolve that has accepted its invitation (all teams on a connection share it); a routing key whose only target is the team's escalation policy; the Rules Engine (optional).
  - Read tools: list who is on call; get a team's or user's on-call schedule; list incidents; list teams.
  - Write tools: page users or escalation policies by creating an incident; acknowledge and resolve; reroute to other users or policies; add a note. Write tools need a full API key and the dedicated user.
  - Auth table: API ID and a read-only API key (ingestion and investigations); API ID and a **full** API key (Primary On-Call: acknowledge, resolve, reroute, notes, create the escalation policy, switch routing keys); webhook **Auth Code** (verifies every delivery; required).
  - API key setup: Integrations > API tab (admins only); copy **Your API ID**; **+ New Key**; description (e.g. `ResolveAI`); tick **Read-only** for read-only, leave unticked for Primary On-Call; create; copy the API Key value.
  - Routing keys (optional): Settings > Routing Keys; comma-separated list in Resolve (e.g. `platform, payments-team`); blank = all incidents.
  - Config: Name; Api Id; Api Key; Routing Keys (optional).
  - Primary On-Call setup: (1) a global admin creates a full key; Resolve checks that it can act on incidents and change routing; (2) choose Resolve's Splunk On-Call user; (3) create the webhook: Integrations > 3rd Party Integrations > Webhooks; webhook named `resolveai` with the exact URL Resolve shows; the API cannot create this webhook; copy the **Auth Code** into Resolve (required); (4) no test event exists; the first real page proves delivery; (5) route pages: filter to **Handle pages**, **Review and apply**, then **Apply changes**.
  - What Resolve creates: an escalation policy whose step 1 runs Resolve's webhook immediately, then hands off to the existing policy if Resolve does not respond within the fallback timeout; the existing policy is not edited; the routing key switches to the new policy; with the Rules Engine, rules are added so only the alerts the filters select go to Resolve. Routing changes can take up to 10 minutes.
  - Manual setup: a new escalation policy in the same team (do not edit the existing one); step 1 (0 minutes) Execute webhook with the Resolve webhook only; step 2 (after the fallback timeout) Execute policy with the existing policy only; save; select it in Resolve; **Refresh and verify**; switch the routing key to the new policy.
  - Labels: `routingKey`, `entityId`, `host`, `service`, `monitorName`, `monitorType`, `alertname`, `teams`, `teamNames`, `escalation_policy`. With the Rules Engine only `alertname`, `service`, `entityId`, `monitorName`, `host` can route, one condition per filter.
  - Health checks: **Test API Access**; **Webhook signature verification**; the team's alert settings report when a routing key no longer pages Resolve's policy or the policy was edited.
  - Take off the pager: set the filter to **Investigate** or **Off**; Resolve switches the routing key back and removes its rules; the policy and webhook stay in Splunk On-Call.
  - Limits: the default routing key cannot be changed through the Splunk On-Call API; managed-as-code policies or routing keys must be changed in code too.
  - Cloud only.
- **T**: Splunk On-Call is not in the Traversal research.

#### A.6.5 incident.io

- **R (resolve-04 §3.1.4 / incident-io.md)**
  - Purpose: Primary On-Call, plus the incident.io MCP server to read and update incidents, alerts, on-call and status pages.
  - Prerequisites: an incident.io admin who can create API keys and webhooks; admin access in Resolve; an enabled alert route that already pages a human escalation path (Resolve is placed in front of it); a delivery method shared by all teams: a Resolve user (dedicated incident.io user; may need a paid seat), or a Slack or MS Teams channel with the incident.io app (not an active alert channel).
  - API key permissions (Primary On-Call): **Create and manage on-call resources** and **Create and manage escalations** (these also let Resolve read alerts, schedules and escalations).
  - API key permissions (MCP tools, optional): View data (read public incidents and most organization settings; needed to list incidents); View all incident data (private incidents, alerts and escalations); View catalog (catalog entries such as teams and services); Create incidents and Edit incidents; Publish status pages; Manage workflows. A tool needing a missing permission fails when used.
  - MCP read tools: list and get incidents; read status updates; list follow-ups; read post-mortems; list and get alerts; list alert sources; list pages; see who is on call on a schedule; see who an escalation path pages; list teams and users; browse catalog entries.
  - MCP write tools: create or update an incident; post a message in the incident channel; create a follow-up; attach an alert to an incident; resolve alerts; add a note to an alert; page a user or escalation path; acknowledge a page; create a schedule override; draft and publish a status page update.
  - Each MCP tool is checked read or write on connect and on change; results are under **Tool permissions** on the incident.io integration. The tool list is incident.io's and may change.
  - Setup: API key: incident.io > **Settings** > **API keys** > **Add new**; name `Resolve`; grant the two on-call permissions; copy (shown once); paste into Resolve and save; Resolve checks that the key can act on escalations. Delivery method: **A Resolve user** or **A Slack or Teams channel** (add the incident.io app (`/invite @incident.io` in Slack) and enter the channel **ID**, not its name). Webhook: incident.io > **Settings** > **Webhooks**; outgoing webhook with the URL Resolve shows; subscribe to `public_escalation.escalation_created_v1` and `public_escalation.escalation_status_updated_v1`; copy the signing secret (starts `whsec_`) into Resolve (required). Test: **Settings** > **Webhooks** > endpoint > **Testing** > **Send Example**; Resolve reports a signed event with its time. Route pages: filter to **Handle pages**, **Review and apply**; set the fallback timeout; **Choose escalation paths** (existing paths; Resolve creates a `Resolve first` path for each); **Apply changes**.
  - What Resolve creates: an escalation path named `Resolve first` followed by the name of each selected path; pages Resolve and continues to the existing path if Resolve does not respond in the fallback timeout; the existing path is not edited; selected alert routes switch to the new path, or a rule sends only matching alerts.
  - Labels: alert title; alert source; `priority`; any alert attribute with a single text or catalog value by snake-case name (e.g. `affected_service`); the escalation path. Cannot route on deduplication keys, labels from the source alert, or attributes with several values.
  - Fallback: the acknowledgement timeout on Resolve's level expires and incident.io continues to the existing path; to change it later, set it in incident.io and apply again.
  - Health checks: **Event delivery** (last signed event); **Test On-Call Setup Permissions** (both permissions present).
  - Take off the pager: filter to **Investigate** or **Off**; **Review and apply**; the `Resolve first` path stays and can be deleted in incident.io.
  - Limitations: alert routes that choose their escalation path by expression must be switched by hand; escalations with no related alert are not handled; routes or paths managed as code must be changed in code too.
  - Cloud UI only in the source; Satellite not stated.
- **T (traversal-04 §5.2 / incident-io.md; traversal-04 §0.2)**
  - Purpose: reference incident details, linked alerts, severities, statuses and timelines.
  - Read: incidents (details, severities, statuses, timelines); alerts linked to incidents. Write: none documented.
  - Auth: API key starts with `inc_`, shown once; grant read access to incidents and related metadata; for team-scoped keys, the key must cover each team whose incidents Traversal should read.
  - Setup: Settings > API Keys > Create API key (e.g. "Traversal"); copy; Integrations > incident.io: paste key. No base URL or other auth fields.
  - Slack channel join (separate step): create an incident.io Workflow: Settings > Workflows > New Workflow; trigger "An incident is created or changed"; optional filters (e.g. severity; empty = every incident channel); step "Invite a Slack bot user to the incident channel" selecting the **Traversal** bot; save as draft, then **Save and set live**; when asked whether to run on incident changes, select **No**; requires the Traversal Slack app installed in the same workspace.
  - Connector: not mentioned.

#### A.6.6 Rootly On-Call (R only)

- **R (resolve-04 §3.1.5 / rootly.md)**
  - Purpose: Primary On-Call for Rootly escalation policies; Resolve is paged first, investigates, and either closes the alert or escalates it to the policy's responders.
  - Prerequisites: a Rootly admin who can create roles, API keys and webhooks; admin access in Resolve; a dedicated Rootly user for Resolve created in Rootly first (shared by every team on the connection); a Global API key with a custom On-Call role.
  - On-Call role permissions: **Alerts**: create, read, update (read the page; acknowledge, resolve, escalate; add a note). **Escalation Policies**: create, read, update, delete (add Resolve's path in front of each path; keep it in position; remove it when taken off the pager). **Alert Sources**: read. **Services**: read; **Teams**: read. **Webhooks**: read. **On-Call Roles**: read (recommended). Investigation needs only Alerts: read, Teams: read and Webhooks: read. If write access to escalation policies is not allowed, use manual setup: an admin makes the changes and Resolve verifies them.
  - Setup: Settings > Roles & Permissions > On-Call > **Create**; enable only the permissions above; Settings > API Keys: create a Global API key with that On-Call role (any Incident Response role also works); paste into Resolve; Resolve checks and lists missing permissions. Select the dedicated Rootly user. Webhook: generate a webhook URL in Resolve (shown once); in Rootly Settings > Webhooks create with that URL; enable; subscribe to `alert.created` and `alert.updated`; copy the signing secret and save (Rootly hides it after saving); paste into Resolve and **Save**. Route pages: choose the team's Rootly escalation policies; filter to **Handle pages**; **Review and apply**; **Confirm and enable Handle pages**.
  - What Resolve adds: a path in front of each path of the policy for the filter's conditions; matching pages reach Resolve first; if it does not respond within the fallback timeout, Rootly continues to that path's responders; nothing else on the policy changes.
  - Labels: only `rootly.payload.<field>` labels (e.g. `rootly.payload.alert_title`, `rootly.payload.alert_priority`, `rootly.payload.alert_urgency_id`, `rootly.payload.severity`, `rootly.payload.commonLabels.<name>` such as `alertname`, `service`, `team`, `namespace`, `cluster`); service, team and environment are not labels; the escalation policy is chosen in the policy picker.
  - Fallback: Resolve's path copies the existing responders behind Resolve; timeout is the fallback timeout.
  - Health checks: **Test Webhook Configuration**; **Test On-Call Paging Permissions**.
  - Limitations: policies with deferral paths, quiet or conditional notifications, or a default path that is not last cannot be routed until changed in Rootly; if Resolve's paths are edited, reordered or deleted in Rootly, Resolve reports the mismatch and offers to restore.
  - Terraform: routing changes each listed policy, which other teams' pages may use.
  - Take off the pager: filter to **Investigate** or **Off**; **Review and apply**; when no filter needs a policy, Resolve removes its paths.
  - Cloud only.
- Grafana IRM paging (R: resolve-04 §3.2): Grafana IRM is a write-capable target through the Grafana integration (A.4.1.2), not a Primary On-Call vendor in the research.

#### A.6.7 Grafana IRM (R) and FireHydrant (T)

- Grafana IRM groups for team membership: on-call schedule group, members = everyone in the schedule's current rotations (not overrides) (R: resolve-02 §9.1).
- Grafana IRM read: alert groups, teams, users, schedules and shifts; who is on call (R: resolve-04 §1.1.2).
- Grafana IRM write: page, acknowledge, note, escalate, resolve; OnCall bot-user API key (R: resolve-04 §1.1.2).
- **T FireHydrant (traversal-04 §5.3 / firehydrant.md)**: Purpose: pull incident context and postmortems. Read: incident names, severity, current status, postmortem data. Write: none documented. Auth: API key; Settings > API Keys > + Create API key > Create; shown once. Config: the API key only. Connector: not mentioned. Limits: no scopes or quotas stated. FireHydrant is not in the Resolve research.

#### A.6.8 Incident channels (Resolve chat-based incident response)

- Incident channel models in Slack: channel name matches an incident pattern (example `inc-*`) or created by an incident webhook; the Slack modes table: **Team channel type Alert**, **Change event**, **General**, **Channel Resolve was invited to**, **Incident channel**. With **Proactively share insights** Resolve posts evidence-backed findings and answers thread follow-ups; with **Catch up new participants** it sends new joiners a private summary. (R: resolve-02 §11.1 Slack modes table)
- Microsoft Teams incident models: **Thread per incident**, **Group chat per incident**, **Channel per incident**; chosen in **Admin > Incident Channels**. (R: resolve-02 §11.2)
- Pinned summary requires `pins:write`. (R: resolve-01 §Gaps; resolve-02 §11.1)
- Traversal: incident channels handled by Slack and Teams Workers (`@Traversal worker-start` in Teams; incident, alerts or custom Worker types). (T: traversal-02 changelog [23])
- Traversal incident auto-invitation: incident.io Workflow invites the Traversal bot (A.6.5). (T: traversal-04 §5.2)


---

### A.7 Ticketing, work tracking and knowledge

#### A.7.1 ServiceNow (both)

- **R (resolve-04 §5.1 / servicenow.md; resolve-03 §1.9 for the Satellite keys)**
  - Purpose: read the CMDB, incidents and change requests; add work notes to incidents.
  - Read: query a ServiceNow table; count or aggregate records; search change requests; get attachments on change requests and incidents.
  - Write: add a work note to an incident. Needs the application user's role to have write access to incident work notes.
  - Auth: an **OAuth - Client credentials grant** inbound integration (Inbound Integrations > **New integration** > **OAuth - Client credentials grant**). Application user role needs access to `cmdb_rel_ci` and `cmdb_ci_*`; for write tools the role also needs read access to `incident` and write access to its `work_notes` field. Copy **Client ID** and **Client Secret**.
  - IP allow rule: if the instance restricts inbound traffic (System Security > IP Address Access Control), allow `3.16.200.209/32`. Needed only for the Resolve cloud.
  - Setup (UI): ServiceNow integration page; Name; Environments; Client ID; Client Secret; **Save**. Satellite: secret keys `clientId`, `clientSecret`; `integrations.serviceNow`, `type: serviceNow`, `create: true`, `secretName`, `connection.url` (e.g. `https://yourcompany.service-now.com`).
  - Troubleshooting for older versions (Yokohama and earlier): System Properties > All Properties > New: `glide.oauth.inbound.client.credential.grant_type.enabled` (type `true | false`, value `true`); Application Registry record for Resolve > Configure > Form Layout; move **OAuth Application User** to Selected; on the record set it to the user whose role grants table access.
  - Deployment: Cloud and Satellite.
- **T (traversal-04 §5.4 / servicenow.md; traversal-03 §8.4)**
  - Purpose: read-only operational context for incidents, changes, CIs and services; ITOM event data, CMDB, Knowledge, problems; ACC metrics.
  - Read access model: Traversal calls `GET /api/now/table/{table}`; it can read any table the credentials can read; the integration user's access decides what is visible.
  - Recommended tables (ITSM, CMDB): `incident` (used for the connection test); `change_request`; `change_task`; `task_ci`; `sys_user_group`; `sys_attachment`; `cmdb_ci`; `cmdb_rel_ci`; `cmdb_ci_service`; `cmdb_ci_business_app`.
  - Module tables (if used): `em_alert` (ITOM Event Management); `kb_knowledge` (Knowledge); `problem` and `problem_task` (Problem Management); `incident_task` (ITSM); `service_offering` (CMDB). Other and custom tables or database views can be added during onboarding.
  - Additional endpoints: `GET /api/now/attachment/{sys_id}/file` (downloads attachments for records already read); `POST /api/now/v1/batch` (reads ACC / Clotho metrics: CPU, memory, disk; the only non-GET call; it creates and modifies no records; security reviews may flag the method).
  - Auth options: OAuth client credentials (Client ID, Client Secret, Token URL, optional Scope; for Microsoft Entra ID v2 the scope is the API resource identifier followed by `/.default`); OAuth password grant (Username, Password, Token URL for the integration user); basic authentication (Username and Password in the Basic header on each request; no token URL); API key (sent in the `apikey` header; instance URL is the gateway service root e.g. `https://api.example.com/servicenow`, without `/api/now/table`).
  - Token URL (usually): `https://<your-instance>.service-now.com/oauth_token.do`.
  - Config: Instance URL; Authentication; credentials per method; Access level (Read only by default).
  - Prerequisites: instance URL; token URL for OAuth; integration user with read access to the recommended tables; ACC or Clotho permissions for metrics. Role names such as `snc_read_only` (table reads) and `sn_clotho_user` (Clotho metrics) are examples only.
  - Write access (optional): give the credential's user the `itil` role (or another role that creates and updates incidents) and read access to `sys_choice` (hold reasons and close codes); leave `snc_read_only` off that user (it blocks every write); set Access level to **Read and write**. Write scope: create and update incidents.
  - Connector: yes. Caveat: read-only access to `incident` is enough to connect; "never needs write access."
  - Action policies: Declare an incident (Ask first; PagerDuty, ServiceNow); Update an incident (Ask first). (T: traversal-01 §4.4)

#### A.7.2 Jira and Confluence (Atlassian)

- **R (resolve-04 §5.2 / atlassian.md; resolve-01 §Knowledge; resolve-08 blog)**
  - Purpose: find and follow runbooks in Confluence; triage tickets; comment on incident tickets; evidence during investigations. Connection is **Atlassian MCP** (Cloud MCP only).
  - Prerequisites: an Atlassian user account with permissions to the Jira and Confluence apps and to the relevant spaces and projects.
  - Connection: MCP endpoint `https://mcp.atlassian.com/v1/mcp`; OAuth 2.1 browser flow.
  - Read tools: Jira: get an issue; search issues with JQL; list comments. Confluence: read a page; list pages in a space; list comments.
  - Write tools: Jira: create or edit an issue; move an issue to a new status; add a comment. Confluence: create or update a page; add a comment.
  - Setup: Integrations > Atlassian tile; MCP endpoint; **Save**; browser OAuth 2.1 flow with the Applications (JIRA, Confluence) that set the scope; **Approve**; choose the App site if applicable; **Accept**; configure MCP tools (**View-only** is selected by default); **Save Configuration**; return to Resolve; **Save**; add team knowledge (a section in the team's Resolve.md describing where runbooks live).
  - Defaults: view-only is the default tool selection.
  - Test questions: "What confluence spaces do you have access to?"; "What runbooks do you have access to?"; "What JIRA projects do you have access to?"; "Examine the latest 10 JIRA tickets for project ACME and provide me the pattern of failures."
  - Resolve blog: the Atlassian MCP launch (Nov 26, 2025) cites a PostgreSQL runbook from Confluence with memory thresholds 85% warning and 95% critical; the examples are vendor-written scenarios. (R: resolve-07 "Announcing Atlassian MCP support" post)
  - Alerts: not described. Deployment: Cloud MCP only.
- **T (traversal-04 §6.1, §6.3 / jira.md, confluence.md; traversal-04 §0.4)**
  - Jira purpose: read issues and projects to relate incidents to engineering work.
  - Jira read: issue details, status, priority and assignee through JQL search; comments; attachments of type image, text, JSON or XML up to 512 KiB. Write: none documented.
  - Jira Cloud auth: Atlassian API token (`id.atlassian.com/manage-profile/security/api-tokens`; name; expiry; shown once). Scoped tokens: select the Jira app, grant read-only access; `read:jira-work` covers the endpoints Traversal uses.
  - Jira Cloud setup: Integrations > Jira: instance URL (e.g. `https://company.atlassian.net`), account email, API token, Cloud ID (only if the API is routed through Atlassian's gateway `.../ex/jira/{cloudId}/...`).
  - Jira Data Center: auth **Username & Password** only; full Jira URL including the context path (e.g. `/jira`); uses REST API v2; personal access token, bearer and SSO-only authentication are not supported; not included: Assets, Jira Service Management ops alerts, dedicated changelog reconstruction.
  - Jira connector: yes.
  - Confluence purpose: surface runbooks, procedures and postmortems and cite them as evidence.
  - Confluence read: page content via CQL search and fetch by ID; space metadata used to scope searches. Write: none documented.
  - Confluence Cloud auth: Atlassian API token; site URL (usually `https://company.atlassian.net/wiki`), account email, API token. Scopes for "optimal agent performance": `search:confluence` (CQL search; required for discovering runbooks), `read:page:confluence` (fetch full page), `read:space:confluence` (space metadata). Only `search:confluence` is needed for the UI health check.
  - Confluence Data Center auth: Username & Password (full Confluence URL, username, password); or Bearer Token (personal access token), requires Data Center 7.9 or later (Settings > Personal access tokens). Include a context path such as `/confluence`.
  - Confluence connector: yes. Confluence Cloud health check needs only `search:confluence`.
  - Cross-product: Atlassian DC tokens differ between Jira (not supported) and Confluence (supported from 7.9) (T: traversal-04 §10.1).

#### A.7.3 Linear

- **R (resolve-04 §5.3 / linear.md)**
  - Purpose: find issues related to an alert or incident and read comments; look up projects, teams and documents; create or update issues and comment.
  - Prerequisites: a Linear account with access to the teams and projects. Resolve acts as this account; the source suggests a dedicated service account for shared access.
  - Connection: MCP endpoint `https://mcp.linear.app/mcp` (preset); browser OAuth sign-in; choose workspace; approve.
  - Read tools: issues (get, search, list comments); projects and teams (list projects, list teams, list issue statuses and labels); documents (read, search).
  - Write tools: issues (create or update, add a comment, create a label); projects (create or update); documents (create or update).
  - Defaults: **write tools are turned off by default**; turn on those needed.
  - Setup: Integrations > Linear tile > **Save** > OAuth sign-in > check tool list > turn on write tools > **Save**.
  - Test questions: "Which Linear teams do you have access to?"; "Find open Linear issues that mention checkout errors."
  - Cloud MCP only.
- **T (traversal-04 §6.2 / linear.md; traversal-04 §0.2)**
  - Purpose: read issues and projects to relate incidents to engineering work.
  - Read: issues (title, description, status, priority, labels, assignee); comment threads; images attached to issues and comments.
  - Write: optional. Create and update issues. Requires the API key's **Write** permission and Access level **Read and write**. Traversal acts as the user who owns the key. Action policies: Create an issue (Ask first), Update an issue (Ask first) (T: traversal-01 §4.4).
  - Auth: personal API key (starts `lin_api_`); Settings > Security and Access > Personal API Keys > New API Key (e.g. `traversal-prod`) > Create.
  - Config: API key; Access level. Connector: not mentioned.

#### A.7.4 Notion

- **R (resolve-04 §6.1 / notion.md)**
  - Purpose: search the workspace and read runbooks and postmortems; read databases and comments; create or update pages and comment.
  - Prerequisites: a Notion account with access to the pages; the source suggests a dedicated account for shared access.
  - Connection: MCP endpoint `https://mcp.notion.com/mcp` (preset); browser OAuth; choose workspace; approve.
  - Read tools: search pages; read a page; list comments; read a database and its entries; list users and teams.
  - Write tools: create, update, move or duplicate a page; add a comment; create or update a database.
  - Defaults: **write tools are turned off by default**.
  - Setup: Integrations > Notion tile > **Save** > OAuth > check tool list > turn on write tools > **Save**. Team knowledge: a line in Resolve.md saying where runbooks live.
  - Test questions: "Which Notion pages do you have access to?"; "Find the runbook for the payments service in Notion."
  - Cloud MCP only.
- **T (traversal-04 §6.4 / notion.md; traversal-03 §8.4)**
  - Purpose: surface runbooks, incident procedures and postmortems. Read: page content and database entries shared with the integration. Write: none documented.
  - Auth: internal integration token from Notion's integrations page (starts `secret_`).
  - Setup: notion.so internal integrations page > **New integration** > create; copy the token; Content access tab > Edit access to select pages and databases; or on a page: **Share** > invite the integration with at least **Can read**; Integrations > Notion: paste the token.
  - Links: after connection, Traversal fetches shared content from `notion.so` and `notion.site` links; a missing page means it is not shared with the integration.
  - Connector: not mentioned.

#### A.7.5 Glean (R only, MCP)

- **R (resolve-04 §6.2 / glean.md)**
  - Purpose: search Glean-indexed knowledge (Confluence, Google Drive, Slack, Notion, and other crawled sources) and look up people, teams and entities.
  - Prerequisites: a Glean user who can create a Client API token; the MCP endpoint `https://<tenant>-be.glean.com/mcp/default`.
  - Auth and scopes: user-scoped Client API token (not global), so requests carry the acting user's permissions; scopes `MCP`, `AGENTS`, `SEARCH`, `CHAT`, `ANSWERS`, `DOCUMENTS`, `TOOLS`, `ENTITIES`. Narrower scopes need Glean's confirmation.
  - Read tools: search indexed content, read a document, search code; find people and expertise; search Gmail or Outlook; find meeting notes.
  - Write tools: save or update an artifact in the Glean Library; share an artifact; add, update or delete a memory. Default on or off state not stated.
  - Setup: Integrations > **MCP Integration** tile > **MCP Server URL** (`https://<tenant>-be.glean.com/mcp/default`), **Auth method** `token`, **Token** > **Save**; Resolve calls `tools/list`. Satellite: see A.2.1.
  - Test questions: "What Glean sources do you have access to?"; "Search Glean for the latest runbook on database failover."; "Use Glean to find who owns the payments service."
  - Naming: Glean may advertise tools as "Enterprise Document Search".

#### A.7.6 Backstage (software catalog, R only)

- **R (resolve-04 §6.3 / backstage.md)**
  - Purpose: look up teams, service ownership and related resources. Reads teams; services and resources they own; each entity's repositories, dashboards, on-call annotations and dependencies.
  - Prerequisites: the Backstage backend base URL (e.g. `https://backstage.internal:7007`) and a **static external access token restricted to the catalog plugin**.
  - Read: catalog API only; no tool table in the source. Write: none.
  - Setup (UI): Backstage tile > Cloud > Name; Environments; Url; Token > **Save** > **Check Health** (reads one entity).
  - Satellite: secret key `token`; `integrations.backstageIntegration`, `type: backstage`, `create: true`, `secretName`, `connection.url`.
  - Deployment: Cloud and Satellite.

#### A.7.7 Knowledge sources in Traversal

- Traversal reads Confluence, Notion, Jira, Linear, ServiceNow knowledge and tickets to build the **Traversal Wiki** (auto-created from connected systems, regenerated as systems change; read-only for people; comments allowed). (T: traversal-03 §8.4; traversal-02 changelog [34]; traversal-05 Traversal Wiki table)
- Knowledge Bank: skills, memories and uploaded docs. Memories are proposed by Traversal and approved by a person, in the web app or the same Slack thread. Skills and uploaded docs are editable in place and shared organization-wide; all members can contribute and review. (T: traversal-02 changelog [34]; traversal-01 Knowledge Bank section)
- Knowledge Bank through the API: manage content via the Knowledge Files API (`changelog [48]`). Service-account members can manage knowledge files through the Knowledge Files API (T: traversal-03 §10 C15 notes a conflict on Member vs Org admin).
- Team Knowledge (Resolve): `agent.resolve.ai/teams`; team docs describe where runbooks live (Atlassian, Notion); Resolve can draft updates to the team's knowledge doc when a new integration connects. (R: resolve-04 §6.1, §5.2; resolve-01 Knowledge section)

### A.8 Feature flags and change management

#### A.8.1 LaunchDarkly (R; T via MCP list)

- **R (resolve-04 §4.1 / launchdarkly.md)**
  - Purpose: read feature flags, targeting, segments, experiments and change history during investigations. Can check whether a flag changed shortly before a problem started. With write tools on, Resolve can turn a flag on or off and change who gets which variation.
  - How it works: REST API with an API access token. Flag changes are read from the LaunchDarkly audit log.
  - Read tools: list and search projects, flags and segments; show a flag's targeting in an environment; check where a flag is still evaluated across environments; show an environment's settings including its approval settings; search the change history; search contexts; list experiments and metrics.
  - Write tools: turn a flag on or off; change a flag's default rollout; add or remove a flag's individual targets; change what a targeting rule serves; request a flag change through LaunchDarkly's approvals. Each write tool changes one flag in one environment. Every action needs approval in Resolve; these tools **cannot be set to Always allow**. In an environment that requires LaunchDarkly approvals, Resolve files an approval request; the flag changes only after it is approved and applied in LaunchDarkly. (R: resolve-04 §4.1, §0.5)
  - Auth and role: organization settings > **Authorization** > create an API access token. Reader role: read tools. Writer, or a custom role that can update flags: read and write tools. Write tools appear once Resolve confirms the token can change flags.
  - Setup: Integrations > LaunchDarkly tile; paste the token and choose the instance (most accounts use `https://app.launchdarkly.com`); **Save**.
  - Verify: ask "Which LaunchDarkly projects do you have access to?" and "What flags changed in production in the last 24 hours?"
  - Alerts: not described. Deployment: Cloud UI only.
  - Limits: per-action approval is mandatory and cannot be bypassed in the source.
- **T**: LaunchDarkly is named under "VIA MCP" (T: traversal-05 §6.3). Traversal's LaunchDarkly MCP server is not described beyond the list.
- Resolve blog: "Actions": "Tools in scope: AWS, GitHub, Temporal and LaunchDarkly, and in any MCP server you connect." (R: resolve-05 §4)

### A.9 Data warehouses and SQL stores

#### A.9.1 Snowflake (R only)

- **R (resolve-04 §1.3.2 / snowflake.md)**
  - Purpose: query warehouses for database and log data during investigations and chats.
  - Read: run SQL queries; list tables and views; get a table's columns and size; check the status of queries Resolve has run. Write: none listed.
  - Auth: **key-pair (RSA) authentication only**. Password, OAuth and API-key are not supported.
  - Setup steps: (1) generate an RSA key pair: unencrypted `openssl genrsa 2048 | openssl pkcs8 -topk8 -inform PEM -out rsa_key.p8 -nocrypt` then `openssl rsa -in rsa_key.p8 -pubout -out rsa_key.pub`; encrypted: drop `-nocrypt` and add `-v2 aes-256-cbc`. (2) `CREATE USER RESOLVEAI TYPE = SERVICE;` and `ALTER USER RESOLVEAI SET RSA_PUBLIC_KEY = '<public key body without BEGIN/END lines>';`. (3) confirm `LOGIN_NAME` with `DESCRIBE USER <user>`; it must match the username entered in Resolve or the login fails with `JWT token is invalid`. (4) copy `RSA_PUBLIC_KEY_FP` (`SHA256:...`). (5) grant `USAGE` on the warehouse, `USAGE` on the database, `USAGE ON ALL SCHEMAS IN DATABASE`, and `SELECT ON ALL TABLES IN DATABASE` to a role. (6) if a network policy is set, allow ResolveAI's cloud or the Satellite's egress IP.
  - Connection fields: `organizationName` (required); `accountName` (required); `url` (required, e.g. `https://xy12345.us-east-1.snowflakecomputing.com`); `username` (required; must match `LOGIN_NAME`); `privateKey` (required; base64 body only with BEGIN/END lines stripped); `publicKeyFingerprint` (required; `SHA256:...`); `warehouse` (required); `privateKeyPassphrase` (optional; encrypted keys); `databases` (optional; general queries); `logDatabases` (optional; log data).
  - Cloud setup: Snowflake Integration > **Add Connection**; Name; Environments; fields; **Save**. After saving the private key displays as `***` (UI masking).
  - Satellite: `integrations.snowflakeIntegration`, `type: snowflake`, `connection` with the fields above; the example places `privateKey` inline; the text recommends a Kubernetes secret; apply and restart the Satellite.
  - Verify: green status means Resolve can authenticate and run test queries.
  - Troubleshooting: health check fails with no login attempts: key cannot be parsed (re-paste as base64 body only); `401` with `JWT token is invalid` (code `390144`): `username` mismatch or fingerprint mismatch (after a rename, re-run `ALTER USER ... SET RSA_PUBLIC_KEY`); connects but only `SNOWFLAKE` and `SNOWFLAKE_SAMPLE_DATA` visible: role has no grants (verify with `SHOW GRANTS TO ROLE <role>`); connection times out: network policy blocks Resolve.
  - Deployment: Cloud and Satellite.
- **T**: Snowflake is not in the Traversal research.

#### A.9.2 ClickHouse (both)

- **R (resolve-04 §1.3.1 / clickhouse.md)**
  - Purpose: query ClickHouse for metrics, logs and database data.
  - Read: run SQL queries; list databases and tables. Write: none.
  - Auth: a read-only user with `SELECT` on the databases Resolve should query; recommended the `readonly` settings profile.
  - Ports: ClickHouse Cloud on `8443` (HTTPS); self-hosted on `8443` (HTTPS) or `8123` (HTTP).
  - Cloud setup: ClickHouse Integration > **Add Connection**; Name; Environments; URL with port (`https://<host>.clickhouse.cloud:8443`); Username; Password; **Save**.
  - Verify failures: check network (reachable from Resolve cloud or Satellite), credentials (test with `clickhouse-client` or `curl`), and permissions (`SELECT` on target databases).
  - Satellite: no Satellite setup described (refers to the Satellite for on-prem). Alerts: not described. Cloud only in the source's pages.
- **T (traversal-04 §2.3.5 / clickhouse.md; traversal-02 changelog [6])**
  - Purpose: write and run SQL against ClickHouse tables (logs, traces, metrics, events) during investigations; works with ClickHouse Cloud and self-managed, any schema.
  - Data read: rows from granted tables; schema from `system.databases`, `system.tables`, `system.columns`.
  - Read-only at three layers: (1) Traversal checks every query before sending: allowed single statement beginning `SELECT`, `WITH`, `SHOW`, `DESCRIBE`, `EXPLAIN` or `EXISTS`; refused: multiple statements, `SETTINGS` clauses, `INTO OUTFILE`, and table functions reaching other systems (`url`, `s3`, `remote`, `file`, `mysql`); (2) queries are sent as HTTP `GET`, which ClickHouse runs in `readonly` mode; (3) the dedicated user has only `SELECT` grants.
  - Auth: username and password, or mTLS proxy.
  - Setup (username and password): endpoint from Cloud console > Connect > HTTPS (e.g. `https://abc123.us-east-1.aws.clickhouse.cloud:8443`); self-managed HTTPS port usually `8443`; a reverse-proxy path is allowed; endpoint must be `https://` with no credentials, query string or fragment; SQL: `CREATE USER traversal IDENTIFIED BY '<password>' SETTINGS readonly = 1;` `GRANT SELECT ON otel.* TO traversal;` `GRANT SELECT ON system.tables, system.columns, system.databases TO traversal;` (do not grant `URL`, `REMOTE`, `S3`); Company Knowledge > Integrations > ClickHouse: HTTPS endpoint; Default database (optional); Username and Password; **Save**; the check runs `SELECT 1`.
  - Setup (mTLS proxy): ClickHouse users XML maps the proxy certificate (`ssl_certificates` > `subject_alt_name`, e.g. `DNS:proxy.example.com`) to a user such as `traversal_ro` with `GRANT SELECT ON otel.*`; integration: proxy HTTPS endpoint; Authentication **Client Certificate from a Proxy**; user name; Traversal sends `X-ClickHouse-User` and `X-ClickHouse-SSL-Certificate-Auth: on`; no password.
  - Config: HTTPS endpoint; Default database (optional); Authentication (Username and Password, or Client Certificate from a Proxy); user name; password.
  - Connector: recommended when the server is not internet-reachable.
  - Troubleshooting: 403 for a wrong password; `SELECT 1` refused means grants or IP allow-list; the native port (`9000` or `9440`) is wrong, use HTTPS (`8443`); ClickHouse Cloud: add Traversal's IP addresses to the service IP access list.
  - Traversal: ClickHouse is "Coming soon" on the Traversal site (T: traversal-05 §6.4) (Part C).

#### A.9.3 MotherDuck (T only)

- **T (traversal-04 §7.1 / motherduck.md)**
  - Purpose: run analytical queries on MotherDuck's serverless DuckDB platform.
  - Read: analytical SQL reads. Write: none; read-only by default; Traversal runs read queries only. A **Read Scaling** token allows `SELECT` and blocks writes and admin operations, enforced by MotherDuck.
  - Auth: access token of type **Read Scaling**: app.motherduck.com > organization name > Settings > + Create token (e.g. `traversal-prod`) > type Read Scaling > copy (not shown again).
  - Config: access token. Connector: not mentioned.

#### A.9.4 Athena and Glue (R; AWS)

- **R (resolve-03 §8 / aws-athena.md)**
  - Purpose: query CloudTrail audit logs, VPC Flow Logs, ALB access logs and other operational data in S3 with Athena.
  - AWS has no read-only Athena managed policy; a custom inline policy is needed on the Resolve IAM role (`resolve-access-role`). Inline policy (verbatim, condensed): `AthenaQueryAccess` allows `athena:StartQueryExecution`, `athena:GetQueryExecution`, `athena:GetQueryResults`, `athena:StopQueryExecution`, `athena:ListDatabases`, `athena:ListDataCatalogs`, `athena:ListTableMetadata`, `athena:ListWorkGroups`, `athena:GetWorkGroup` on `*`; `GlueReadOnly` allows `glue:GetDatabase`, `glue:GetDatabases`, `glue:GetTable`, `glue:GetTables`, `glue:GetPartitions` on `*`; `AthenaQueryResultsAccess` allows `s3:GetBucketLocation`, `s3:GetObject`, `s3:ListBucket`, `s3:PutObject`, `s3:ListMultipartUploadParts`, `s3:AbortMultipartUpload`, `s3:ListBucketMultipartUploads` on `arn:aws:s3:::aws-athena-query-results-*` and its objects.
  - Workgroup (typically `primary`) must have a **default query results S3 location**; without it queries fail. Console: Amazon Athena > Workgroups > select workgroup > Edit > Query result location > Save.
  - Guardrails: read-only SQL only (`SELECT`, `SHOW`, `DESCRIBE`, `EXPLAIN`; DDL and DML blocked); 60-second timeout; 100 GB scan limit; 1,000-row result limit.
  - Gap: the S3 read permissions are scoped to the results bucket; the doc does not say how Athena reads the source data bucket (Part C).
  - Athena is an optional extension of the AWS integration. (R: resolve-05 §7.5)

#### A.9.5 Cribl Search (R only)

- See A.4.3.10.

#### A.9.6 BigQuery (R; GCP)

- **R (resolve-03 §9.1 / gcp.md)**: run BigQuery queries; list datasets, tables and table schemas. Uses the GCP connection's Project ID and identity; the GCP connection needs `projectId`. (R: resolve-03 §9.1, §9.3)

#### A.9.7 Dataset and table concepts (both products)

- Honeycomb: "dataset" is the query unit; list datasets and columns; analyze a column's values; "Run queries on a dataset." (R: resolve-04 §1.1.6)
- Cribl Search: list datasets and saved searches. (R: resolve-04 §1.2.10)
- Splunk: indexes, sourcetypes, sources, hosts and fields; index size, retention and event count. (R: resolve-04 §1.2.1)
- Datadog: log indexes and Flex Logs (T: traversal-04 §2.1.1; traversal-02 changelog [28]). Resolve's Datadog connection has no dataset allowlist; scoping is by environment and `alertFilters` (R: resolve-01 §12.2).
- Elasticsearch: `indexAllowList` (Satellite) and index patterns such as `application-logs-*`, `system-logs-*` (R: resolve-03 §1.9). Traversal: indices (T: traversal-04 §2.3.2).
- ClickHouse: databases and tables granted; `system.*` discovery tables. (T: traversal-04 §2.3.5)
- Dynatrace Grail: buckets, `storage:<table>:read` scopes and `dt.entity.*` tables. (T: traversal-04 §2.1.2)
- GCP: `resourceNames` for log containers (projects, folders, organizations, log bucket views); `projectId` for metrics; BigQuery datasets. (R: resolve-03 §9.3)
- Snowflake: `databases` and `logDatabases`. (R: resolve-04 §1.3.2)
- Traversal Splunk: indexes; Resolve Splunk: indexes plus `mandatoryQueryFields`. (R: resolve-04 §1.2.1; T: traversal-04 §2.3.4)

---

### A.10 Chat and communication surfaces

#### A.10.1 Slack (both)

- **R (resolve-02 §11.1 / app-for-slack.md; resolve-05 §7.1)**
  - Purpose: investigate alerts autonomously in incident channels and ask questions of observability data interactively. Access: "To get access to the ResolveAI application, request a demo." (gated)
  - Install: (1) log in at `agent.resolve.ai`; open App Integration at `agent.resolve.ai/integrations/slack/connect`; (2) add a **Name**; click **Install Application**; (3) in Slack pick the workspace and click **Allow**; (4) invite: in the alerts channel type `/add` > **Add apps to this channel** > search **Resolve** > **Add**; (5) list monitored channels with `/resolve list-channels`.
  - Required bot scopes (29): `app_mentions:read`, `assistant:write`, `canvases:read`, `canvases:write`, `channels:history`, `channels:read`, `channels:write.invites`, `channels:write.topic`, `chat:write`, `commands`, `files:read`, `files:write`, `groups:history`, `groups:read`, `groups:write.invites`, `groups:write.topic`, `im:history`, `im:read`, `im:write`, `links:read`, `links:write`, `mpim:history`, `mpim:read`, `pins:read`, `pins:write`, `reactions:read`, `reactions:write`, `usergroups:read`, `users:read`, `users:read.email`.
  - Required user scope (1): `channels:read` (basic info on public channels, for the installing user).
  - Optional bot scopes (2): `channels:join` (join public channels configured through an incident webhook or team settings; on by default; if declined add Resolve manually); `search:read.public` (search public channels when asked).
  - Read tools (Slack): read channel messages and threads; search messages; read change announcements from change event channels; search channels, list channels Resolve is in and a channel's members; search users and read profiles; list user groups and members; read canvases and text files and file details; get reactions on a message; list scheduled messages.
  - Write tools (Slack): post, schedule, edit and delete its own messages and thread replies; reply with an ephemeral message; add and remove its own reactions; pin and unpin messages; create and edit canvases; invite people to a channel; set a channel's topic and purpose.
  - Write permission management: see tool permissions (A.1.3).
  - Ways in: `@Resolve` in any joined channel; reply in a thread with `@Resolve`; in incident channels with **Proactively share insights** on, follow-ups in a thread Resolve is part of need no mention; `@Resolve /rca` in an alert thread; watch rules (plain-language event-driven tasks); direct messages; `/resolve list-channels`.
  - Stop Resolve responding: open channel > channel name > **Integrations** > **Apps** > remove **Resolve**.
  - Channel connection modes (table): **Team channel type Alert** (answers `@Resolve`; matches alert messages; replies with progress for matching auto-investigation filters); **Team channel type Change event** (reads deploy and release notifications; does not post on its own); **Team channel type General** (discussion only); **Channel Resolve was invited to** (`/invite @Resolve`; no auto-investigation); **Incident channel** (name matches an incident pattern such as `inc-*`, or created by an incident webhook; runs an incident investigation in the background).
  - Auto-investigation (team-level): ResolveAI > **Team Knowledge** (`agent.resolve.ai/teams`) > team > **Alerts** tab > create an alert filter > **Auto-Investigate** on; save; add the channel as an **Alert** channel under **Slack channels**. Filters decide which alerts; Slack alert channels decide where Resolve responds.
  - Feedback: 👍 and 👎 on responses recorded for quality review; not converted into long-term memory.
  - Org-wide proactivity setting: **Decide how Resolve acts**.
  - Support: `help@resolve.ai`.
- **T (traversal-04 §8.1 / slack.md; traversal-01 §8.10; traversal-03 §8.5)**
  - Purpose: start investigations and receive reports in Slack; users tag `@Traversal` in channels; Traversal reads conversation context where it participates and posts results back, including charts and files.
  - Read and write: Traversal posts findings to Slack (the only documented write exception besides Teams).
  - SaaS install: Traversal > Integrations > Slack > **Add to Slack**; must be signed into Traversal and start from the Slack tile; a Slack workspace administrator completes the install; review the requested permissions and approve; the Slack tile must pass its health check.
  - Dedicated deployment (single-tenant SaaS and BYOC): Traversal creates a dedicated Slack app; request the install link from the Traversal team; a Slack workspace admin opens it and installs; Traversal provisions the app.
  - Verify: tag `@Traversal` in a channel the app has been added to. Uninstall: Slack > Settings & administration > Manage apps > Traversal > Remove. Data deletion: email `support@traversal.com` with the workspace ID.
  - Scopes (verbatim T1 §8.10, 23 tokens): `commands`; `chat:write`; `app_mentions:read`; `channels:read`, `groups:read`, `im:read`, `mpim:read`; `channels:history`, `groups:history`, `im:history`, `mpim:history`; `channels:join`; `files:read`, `files:write`; `links:read`, `links:write`; `pins:read`, `pins:write`; `reactions:read`; `reactions:write`; `users:read`, `users:read.email`; `incoming-webhook`. The write scopes "don't change anything in your other systems."
  - Scope groups (T3 §8.5): reads conversation context (`app_mentions:read`, `channels:history`, `groups:history`, `im:history`, `mpim:history`, `channels:read`, `groups:read`, `im:read`, `mpim:read`, `reactions:read`, `pins:read`, `links:read`, `files:read`); resolves requester identity (`users:read`, `users:read.email`); posts back (`chat:write`, `im:write`, `reactions:write`, `files:write`, `links:write`, `commands`, `incoming-webhook`); joins channels (`channels:join`). Difference from T1: T3 does not list `pins:write`, and T1 does (Part C).
  - Workers in Slack operate within these same scopes. (T: traversal-01 §8.10)
  - Access: Slack "sees only channels it is added to"; Slack install by a workspace admin. (T: traversal-03 §8.5)
  - Connector: not mentioned.
  - Slack trigger behaviour (T: traversal-01 §11 C6–C8): channel-join triggers match on name, topic or description; only org admins can register, view or delete triggers; auto-deploy of Workers covers public channels only (Teams behaviour differs; Part C).
  - Slack output: includes a feedback option and a memory proposal card (T: traversal-01 §11 C9). The Slack activity feed is labelled "Private chat" with a "This Slack feed is read-only" notice (T: traversal-05 surfaces section).

#### A.10.2 Microsoft Teams (both)

- **R (resolve-02 §11.2–11.3 / app-for-ms-teams.md; app-permissions.md)**
  - Supported features: Chat via `@ResolveAI` (supported); incident investigations in incident channels, threads and group chats (supported); proactive alert investigations (supported); change events from deploy, release or infrastructure posts (**Coming soon**).
  - Prerequisites: if the org restricts third-party Teams apps, a Teams admin must allow the app and grant admin consent; otherwise end users install from the Microsoft Teams marketplace.
  - Limits: reads and posts only in teams and group chats where installed and one-to-one chats people start; only what the person asking can see (reads a channel or chat only when the asker is a member or asked from it); no file contents (for SharePoint or OneDrive attachments only file name and link); only its own messages can be edited, deleted or reacted to.
  - Read tools: read messages and threads in channels and group chats; find channels and group chats by name; list channels and group chats a person is in among those the asker is in; list members; find a person by name or email; read images pasted into messages; get names and links of attached files; get reactions; check app installation and permissions in a team or group chat.
  - Write tools: post messages and thread replies; edit its own messages; delete its own messages (**a person must approve each deletion**); add and remove its own reactions.
  - Installation steps: (1) install ResolveAI from the Teams marketplace; (2) Admin consent: Teams Admin Center (`admin.teams.microsoft.com`) > **Teams Apps** > ResolveAI > **Grant admin consent**; if the org restricts third-party apps, also allow ResolveAI under **Org-wide app settings** or **App permission policies**; (3) add to a channel (**[ + ]** icon) or group chat (**Add agents and bots**); (4) configure the channel from the welcome card's **Configure Channel**: **General** (@-mention for questions), **Alerts** (proactively investigates alerts), **Incident** (incident responder); how incidents are recognised across the org is set in **Admin > Incident Channels**; (5) authenticate: first add prompts sign-in to the ResolveAI organization; (6) examples: `@ResolveAI get 5 error log lines from <clusterName>`; `@ResolveAI list a few alerts from PagerDuty from the last 6 hours`.
  - Commands: `@ResolveAI configure` (reopen the channel configuration card); `@ResolveAI subscribe` (proactive alert responses); `@ResolveAI unsubscribe` (stop proactive responses; direct mentions still work); `@ResolveAI list` (list all org channels subscribed to proactive investigations; tenant-wide). `subscribe` and `unsubscribe` are not available in Incident channels.
  - Incident models: **Thread per incident**, **Group chat per incident**, **Channel per incident**.
  - RSC permissions (six, scope limited to the team or chat where installed): `ChatMessage.Read.Chat`, `TeamsAppInstallation.Read.Chat` (chat); `ChannelMessage.Read.Group` (lets Resolve follow an incident channel without a mention), `ChannelSettings.Read.Group`, `ChannelMember.Read.Group`, `TeamsAppInstallation.Read.Group` (team). Installed before a permission was requested: a team owner or chat member must update and consent again.
  - Tenant-wide Graph permission: `User.ReadBasic.All` (Application type; granted once by a Microsoft admin); reads basic profile (name, email) so Resolve knows the sender; cannot read messages, files or calendar. Without it, Resolve may not know who sent some messages and the health check shows a warning.
  - Chat limits: `@ResolveAI` mention syntax; chat rate limits in A.1.8.
- **T (traversal-04 §8.2 / microsoft-teams.md; traversal-03 §8.6; traversal-02 changelog [50], [23])**
  - Purpose: start investigations and receive reports in Teams; users @mention `@Traversal`; Traversal posts reports.
  - Package: a `.zip` Teams app package from the Traversal team, uploaded by a Microsoft 365 or Teams administrator to the org app catalog; appears under **Built for your org**; can take a few hours. Production package version **1.6.0** adds `ChannelMember.Read.Group` (needed for private-channel Workers); updating does not grant it to a team that already has the app. `TeamSettings.Read.Group`, `ChatSettings.Read.Chat`, `ChatMember.Read.Chat` have been in the package since 1.3.0. Older packages lack names and members without application permissions.
  - Availability: Teams Admin Center > Teams apps > Manage apps > Traversal > Users and groups > Availability (Everyone, Specific users or groups, or No one). Org-wide: custom apps must be allowed under Manage apps > Actions > Org-wide app settings > Custom apps; status can be set to Blocked.
  - RSC: granted when someone adds Traversal to a team, chat or meeting. Restriction: if RSC is set to `DisabledForAllApps`, Traversal cannot be installed.
  - Message delivery: `ChannelMessage.Read.Group` and `ChatMessage.Read.Chat` must be consented; otherwise Teams delivers only @mentions. Usually the package is older than 1.3.0 or users have not accepted the update.
  - Application permissions (optional, tenant-wide; unlock auto-join for meetings and org-wide features): `Chat.ReadBasic.All`, `TeamsAppInstallation.ReadWriteAndConsentSelfForChat.All`, `AppCatalog.Read.All`. Changes can take up to an hour.
  - Granting: Teams Admin Center: Traversal details > Permissions > Grant admin consent, then Accept; admin-consent URL `https://login.microsoftonline.com/<TENANT_ID>/adminconsent?client_id=60dd587e-57dd-406a-8424-96059aa83967` (Traversal's production app ID; a dedicated deployment uses its own package ID); Entra admin center: Enterprise applications > Traversal > Permissions > Grant admin consent. Consent needs a Global Administrator or Privileged Role Administrator.
  - Connect the workspace (self-serve): the first interaction produces a prompt; a Traversal org admin clicks **Connect to Traversal**.
  - Resource-level permissions named by Traversal (T3 §8.6): reads `ChannelMessage.Read.Group`, `ChatMessage.Read.Chat`, `TeamSettings.Read.Group`, `ChannelSettings.Read.Group`, `ChatSettings.Read.Chat`; identity `ChatMember.Read.Chat` or `User.Read.All`; posts as its registered app.
  - Worker commands in Teams: `@Traversal worker-start` (start form: pick an Incident, Alerts or Custom Worker, add instructions), `@Traversal worker-stop`; restarting restores type and instructions. Anyone in the org can start a Worker; anyone in the channel can stop one. (T: traversal-02 changelog [23])
  - Channel-join triggers: Teams channel-join triggers deploy a Worker on channel creation in any team where Traversal is installed; whether the public-only auto-deploy rule applies to Teams is not stated. (T: traversal-01 §11 C8)
  - Uninstall: set status to Blocked or availability to No one; revoke application permissions under Entra > Enterprise applications > Traversal > Permissions.
  - Data export or deletion: email `support@traversal.com` with the tenant ID.
  - Connector: not mentioned.
  - Blog note: "Traversal MCP works in Claude Code, Cursor, and other MCP-compatible interfaces." (T: traversal-07 blog)

---

### A.11 Identity integrations

#### A.11.1 Resolve: single sign-on (SAML 2.0)

- Supported IdPs named: Google SSO, Okta, Azure AD (Entra). All three are set up as SAML 2.0 custom apps in these pages. Security FAQ claims "SAML and OIDC-based SSO"; only SAML 2.0 setup pages exist (Part C). (R: resolve-02 §6.1, §15 #4)
- Sign-in runs on `app0.resolve.ai`; SAML values use `app0.resolve.ai`; after sign-in the app opens at `agent.resolve.ai`. (R: resolve-02 §6.1)
- Just-in-time provisioning: "Users are provisioned automatically the first time they log in." Sign-in enforcement (A.11.3) ends JIT creation for people outside the directory. (R: resolve-02 §6.1, §15 #17)
- Roles: two org roles, **Member** and **Admin**; assignment by defining groups in the IdP (examples `eng-team`, `resolve-admins`) and asking the Resolve contact to map groups to Member or Admin. (R: resolve-02 §6.2)
- Admin-only permissions (R: resolve-02 §6.2 table): Member: view and start investigations, view integrations (read-only), view settings (read-only). Admin adds: add and manage integrations; manage ingest tokens; configure data redaction rules. Other admin-only items: Action History, team overrides and organization tool defaults, Teams API token creation, Satellites list, Admin > Authentication, Admin > Incident Channels, Admin > API Tokens.
- **Okta SAML** (R: resolve-02 §6.3): must be completed by an Okta administrator; requires a licence supporting custom SAML apps (typically Okta Workforce Identity at Business or Enterprise). Create App Integration > **SAML 2.0**; app name `ResolveAI`; Single sign-on URL `https://app0.resolve.ai/auth/saml/callback`; Audience URI (SP Entity ID) `app0.resolve.ai`; Default RelayState blank; Name ID format `Unspecified`; Application username `Okta username` (must be the primary email; otherwise `user.email`); attribute statements `email` = `user.email`, `firstName` = `user.firstName`, `lastName` = `user.lastName`; Sign On > **View Setup Instructions**; send Sign on URL, Sign out URL, Issuer and signing certificate to the Resolve contact. Test: assign a test user; sign in at `agent.resolve.ai` in an incognito window; click the Resolve AI tile (IdP-initiated). Optional group attributes: Name `groups`, Filter (example `resolve-admins`). Warning: create a separate SAML app for Resolve when evaluating several vendors.
- **Azure AD (Entra) SAML** (R: resolve-02 §6.4): Enterprise applications > **+ New application** > **+ Create your own application** > name `ResolveAI` > "Integrate any other application..." > create; Single sign-on > SAML; Identifier (Entity ID) `app0.resolve.ai`; Reply URL (ACS) `https://app0.resolve.ai/auth/saml/callback`; claims: `nameidentifier` = `user.userprincipalname`; `email` = `user.userprincipalname` or `user.mail`; `firstName` = `user.givenname`; `lastName` = `user.surname`; optional groups; **create SAML Certificate**; assign users; share Login URL, Logout URL, Azure AD Identifier and Base64 Certificate.
- **Google Workspace SAML** (R: resolve-02 §6.5): Admin console > Apps > Web and mobile apps > Add app > Add custom SAML app; name `Resolve`; share SSO URL, Entity ID, Certificate (or `metadata.xml`); ACS URL `https://app0.resolve.ai/auth/saml/callback`; Entity ID `app0.resolve.ai`; Start URL blank; Name ID format `UNSPECIFIED`; Name ID `Primary email`; attributes Primary email to `email`, First name to `firstName`, Last name to `lastName`, Groups to `groups` (optional); enable the app for the groups.
- SSO comparison (R: resolve-02 §6.6): Okta and Entra have SCIM; Google has no SCIM in the research; only Okta has a troubleshooting section and test steps.

#### A.11.2 Resolve: SCIM 2.0 directory sync

- SCIM 2.0 provisioning: the IdP pushes users and groups to Resolve. Link a group to a team to keep that team's roster current. Enforce sign-in against the directory. (R: resolve-02 §7.1)
- Effects: a push does not grant or remove access; pushed users appear active in the imported directory; a pushed group does not affect a team until linked; push users before groups. (R: resolve-02 §7.1)
- Deactivation: user inactive = account frozen and sessions ended immediately, not deleted; user deleted = account tombstoned and sessions ended, record retained; user re-created = account restored (only a fresh create restores a removed user); group deleted = stops conferring membership, linked teams update. (R: resolve-02 §7.2)
- Supported operations: `/Users` and `/Groups`: list, create, read, replace, update, delete; `/ServiceProviderConfig` and `/Schemas` readable; not supported: bulk operations, sorting, password changes. List default 100 per page, maximum page size 200. Filters: `/Users` accepts `userName eq "value"` only (`externalId eq` not supported); `/Groups` accepts `displayName eq "value"` or `externalId eq "value"`. Other filters return an explicit error. (R: resolve-02 §7.3)
- Refused pushes: "Email domain is not configured for this SCIM connection." Only email domains configured on the connection are accepted; matching is exact (subdomains not included). Refusals show as **Sync needs attention** on **Admin > Authentication**. (R: resolve-02 §7.4)
- Okta SCIM setup (R: resolve-02 §7.5): Resolve > **Admin > Authentication** > **Directory provisioning (SCIM)** > **Generate SCIM credentials**; base URL `https://api.app0.resolve.ai/scim/v2/i/<your-connection-id>`; SCIM token shown only on create or rotate; Okta: Applications > ResolveAI > General > App Settings > Edit > Provisioning = SCIM > Save; Provisioning > Integration > Edit: SCIM connector base URL; unique identifier for users `userName`; push actions: Push New Users, Push Profile Updates, Push Groups; Authentication Mode HTTP Header; Authorization `Bearer <SCIM token>`; Test Connector Configuration; To App: Create Users, Update User Attributes, Deactivate Users; attribute mapping `userName` = `user.email`, `givenName` = `user.firstName`, `familyName` = `user.lastName` (only `userName` required); Push Groups tab > Push group memberships immediately on. Link groups to teams in Resolve, not Okta.
- Rotation: **Rotate** issues a replacement; the old token keeps working for 24 hours. **Revoke** stops it immediately.
- Entra ID SCIM setup (R: resolve-02 §7.6): Tenant URL is the Entra variant `https://api.app0.resolve.ai/scim/v2/i/<connection-id>?aadOptscim062020` (the suffix is optional; both accepted); token shown once; Entra > Enterprise applications > ResolveAI > Provisioning > Automatic; Admin Credentials Tenant URL and Secret Token; Mappings > Provision Microsoft Entra ID Users: change `userName` from `userPrincipalName` to `mail`; `name.givenName` = `givenName`; `name.familyName` = `surname`; `active` = account enabled state; Resolve refuses users whose `mail` is empty; scope to assigned users and groups; Provisioning Status On. Entra sends group changes about every 40 minutes.
- Directory field mapping (R: resolve-02 §7.7): `userName` = Okta `user.email`, Entra `mail`; `givenName` = `user.firstName`, `givenName`; `familyName` = `user.lastName`, `surname`; `active` = deactivate action, account enabled.

#### A.11.3 Resolve: sign-in enforcement

- Restricts sign-in to people in the synced directory. Off until turned on. Review: Admin > Authentication > **Sign-in enforcement** > start the review; Resolve opens **Review access changes**: removals (people who can sign in today and would lose access), additions (people in the directory who would gain access), unaffected. Confirm text: **Enable sign-in enforcement** if no one loses access, otherwise **Remove N users and enable sign-in enforcement** (destructive). (R: resolve-02 §8)
- Preconditions: sync health healthy ("Needs attention: the last directory push failed" otherwise); at least one active user in the directory; enabling must not remove every admin. (R: resolve-02 §8)
- Limit: lists include only people Resolve already knows; enabling ends JIT creation for everyone else at the domain. Stale comparison: Resolve refuses confirmation if the directory changed; start again. Turning off: **Turn off sign-in enforcement**. Push failure while on: enforcement stays on. (R: resolve-02 §8)

#### A.11.4 Resolve: team membership from groups

- Supported group sources (R: resolve-02 §9.1): identity provider directory groups over SCIM (everyone in the group); PagerDuty escalation policy (everyone on the schedules the policy uses, plus users it targets directly; needs an API token); Grafana IRM on-call schedule (everyone in the current rotations, not overrides); Rootly team (connect with an API key). The Teams API lists more sources including Datadog and incident.io (R: resolve-02 §15 #3).
- Sync timing: Okta sends group changes when they happen; Entra sends on its provisioning cycle (about 40 minutes); Resolve reads PagerDuty, Grafana IRM and Rootly groups about every 10 minutes; within a linked team Resolve updates within seconds. (R: resolve-02 §9.2)
- Matching: IdP groups contain provisioned users; on-call groups match by email address (case-insensitive); unmatched people are left off the team. (R: resolve-02 §9.3)
- Linking: permission is team admin or org admin; open the team > **Members**; choose a group for the Member role, the Admin role, or both; confirm; linking replaces members with the group members (removes people added by hand). Rules: one group per role; one source per team; a team admin cannot link a group that would remove their own Admin role; the organization-wide team cannot be linked. (R: resolve-02 §9.4)
- Roles: each person gets the role of the group they are in; in both groups gets Admin. (R: resolve-02 §9.5)
- While linked: members cannot be added or removed by hand. Deleting a group in its source removes people only in that group. Unlinking: people only in the unlinked group are removed; unlinking the last group removes all members. (R: resolve-02 §9.6–9.7)
- Team membership does not give access to Resolve; sign-in controls who can use it. (R: resolve-02 §9.8)
- Large-change behaviour: each member arrives as a separate request; Resolve waits about 3 seconds after the last request, then updates once. (R: resolve-02 §9.9)

#### A.11.5 Traversal: integration access (restricted connections, FGA)

- Concept: choose which integration connections each user can see and Traversal can use for them. Restricting limits use to selected users, groups and service accounts. Access is set per connection instance; to separate part of a system, add it as its own connection with scoped credentials. (T: traversal-03 §9.4.1; traversal-02 changelog [2])
- Access types: **Open** (every user, group and service account; default for new connections); **Restricted** (only selected users, groups and service accounts). A user's access is the combination of restricted connections assigned to them directly and through groups.
- Restrict on add: when adding a connection or MCP server, set **Access type** to **Restricted**, search and select users, service accounts and groups; also select Workers' or auto-trigger service accounts. (T: traversal-03 §9.4.2)
- Change later: Integrations page > open the integration > connection card > **Access restriction** row > **Manage**; choose Open or Restricted (a restricted connection needs at least one user, service account or group; to remove the last, make it Open); removed items can be **Restore**d; **Save changes**. (T: traversal-03 §9.4.3)
- Whose access is used (T: traversal-03 §9.4.4): Traversal web app: the signed-in user; `@mention` or DM in Slack or Teams: the person who sent the message; auto-trigger in a Slack or Teams channel: the chat default service account **Traversal Chat** unless an admin changed the default; API or MCP: the owner of the API key (a user or a service account); Worker: the Worker's service account.
- Workers and auto-triggers: a restricted connection without selecting the Workers and Chat accounts stops Workers and auto-triggered investigations from using it. The two accounts "don't get access through any user or group, and these accounts can't join a group." (T: traversal-03 §9.4.5)
- What people see: a restricted connection shows a lock on the Integrations page; org admins see who can use it; other users see **Restricted**. An investigation by a user who cannot use a connection leaves that connection out. (T: traversal-03 §9.4.6)
- Workers and auto-triggered investigations get restricted connections only by granting the service accounts **Traversal Workers** and **Traversal Chat** (changelog [2]). The service-accounts page instead names a default **Traversal Automation** account; see Part C.
- Resolve equivalent: team overrides and "Disable the integration for a team" (A.1.3.1) and integration scopes in Satellite (`integrationScopes`, A.1.1.4). Resolve does not document a per-user integration restriction. (R: resolve-02 §1.5; resolve-03 §1.9)

#### A.11.6 Traversal: sign-in, roles and directory sync

- Sign-in methods: SSO, Google sign-in and email magic links; org admin controls which are available. Entry: `app.traversal.com` or the dedicated deployment's address. The user enters the email; the email domain identifies the org and shows the methods. No match: "Email not found". (T: traversal-03 §7.1)
- Organization access models (T: traversal-03 §7.2): invite-only (default for most orgs; one-time invite code tied to the email; consumed on first use); open access (domain-based; any user with a registered matching email domain; other domains still need an invite).
- Inviting users: Settings > **User Management** (roles page says Settings > Account management; Part C); enter emails and choose a role; the invitee gets an email with a one-time invite code; re-inviting an existing user with a higher role grants it immediately. (T: traversal-03 §7.3)
- Enterprise SSO providers: Okta, Microsoft Entra ID, Google Workspace, any SAML 2.0 or OIDC provider. Every IdP requires users or groups to be assigned to the Traversal application ("The most common cause of failed SSO logins"). Users identified by email: SAML NameID to primary email (format `EmailAddress`); OIDC `email` scope and claim. (T: traversal-03 §7.4, §7.4.1)
- Okta (OIDC): create App Integration > **OIDC - OpenID Connect** > Web Application; redirect URI `https://dev-ppocc0m78uclwopp.us.auth0.com/login/callback` (as written; Part C); optional initiate login URI `https://app.traversal.com`; assignments; copy Client ID and secret; scopes `openid email profile`; send Okta domain, Client ID, secret and scopes. (T: traversal-03 §7.4.2)
- Entra ID: App registration (name e.g. "Traversal"), Web platform redirect URI, client secret (value shown once), **Grant admin consent** (without it, assigned users see "Request pending"), Enterprise application > Properties > **Assignment required = Yes**; send domain, Application (client) ID and secret value. (T: traversal-03 §7.4.3)
- SAML 2.0: send Metadata URL (recommended) or Sign In URL plus X509 cert (`.pem` or `.cer`); optional Sign Out URL; User ID Attribute (defaults NameID); Protocol Binding (`HTTP-POST` or `HTTP-Redirect`; default `HTTP-Redirect`); signed authentication request (`yes`/`no`, default `no`; if yes, signing algorithm `RSA-SHA256` default or `RSA-SHA1`, digest `SHA256` default or `SHA1`); attribute mappings for `email`, `name`, optional `groups` or `roles`; Traversal returns ACS URL and SP Entity ID. (T: traversal-03 §7.4.4)
- OIDC generic: issuer URL (discovered via `/.well-known/openid-configuration`), client ID, client secret, scopes `openid email profile`. (T: traversal-03 §7.4.5)
- Google Workspace: Admin Console > Apps > Web and mobile apps > Add custom SAML app; download IdP metadata XML; ACS URL and Entity ID from Traversal; Name ID format `EMAIL`; map `email` and `name`; user access on for everyone or scoped to OUs; send domain, metadata XML and mappings. (T: traversal-03 §7.4.6)
- Directory sync: Okta and Microsoft Entra push users and groups over SCIM; endpoint, mapping and deprovisioning not described in the source. (T: traversal-03 §7.6)
- Roles: Org admin, Org member, Setup-only (authentication page); Read-only member (roles page; changelog [4]). (T: traversal-03 §7.5, §10 C9)
- Session security: OIDC and OAuth 2.0 with PKCE for browser sign-in; short-lived access tokens refreshed in background; HTTPS-only cookies; CSRF protection; token lifetimes not stated. (T: traversal-03 §7.8)
- Common sign-in errors: "Email not found"; "An invite is required"; "Your invite has expired" (resend creates a fresh code and invalidates the old); redirect URI mismatch; "User is not assigned to the client application" (Okta); "Request pending" (Entra); "Signed in, no data" (integrations not configured yet). (T: traversal-03 §7.7)
- Operator access (BYOC and single-tenant): operators sign in with SSO plus second factor; BYOC uses a Tailscale-based VPN; Okta is the operator IdP per the BYOC egress list. (T: traversal-03 §7.9)
- Service accounts (for API and MCP clients): organization-owned identities; investigations belong to the service account; replacement keys on the same account continue its sessions; created by org admins at **Settings > Account management > Service accounts**; admins can issue and rotate keys, disable access and review 7-day session activity; default account **Traversal Automation** (Admin, cannot be disabled or deleted) per T3 §10 C3; service accounts cannot approve actions (T: traversal-01 §4.5; traversal-02 changelog [32]). Conflict on the service-account roles Admin/Member vs Org admin/Org member (Part C).
- API key types: personal (owning user's role; **Settings > API keys**); service account (org-owned; **Settings > Account management > Service accounts**; Admin only); MCP (owning user's role; works only with the MCP server; **Settings > MCP**). (T: traversal-02 API authentication)
- Read-only members and Setup-only users cannot create personal API keys or MCP keys; in some organizations only Org admins can create personal API keys. (T: traversal-02 API authentication)

#### A.11.7 Traversal and Resolve: group, team and access mapping

- Traversal groups: org admins create groups of users and service accounts in **Settings > Account management > Groups**; groups manage roles, integration access and usage limits. (T: traversal-02 changelog [3]; traversal-08 blog)
- Resolve groups: SCIM groups and on-call groups mapped to teams (A.11.4).

---

### A.12 Cloud providers, clusters and infrastructure

#### A.12.1 AWS (Resolve)

- **Purpose**: a temporary-access IAM role lets Resolve read metrics, logs and events for troubleshooting, with no long-lived credentials stored. The role is global and usable across the allowed regions. With write tools on, Resolve can open AWS Support cases, scale ECS services and ASGs, restart EC2 instances and RDS databases, and more. (R: resolve-03 §7.1)
- **Read tools**: query CloudWatch metrics; search CloudWatch Logs, including Logs Insights; search and read CloudWatch dashboards; read RDS Performance Insights; read text objects in S3; run Athena SQL queries (A.9.4); run read-only AWS commands across services (describe EC2, ECS services, EKS clusters; CloudTrail events; X-Ray traces; Cost Explorer). (R: resolve-03 §7.2)
- **Write tools**: open an AWS Support case; scale an ECS service or Auto Scaling group; restart an EC2 instance or RDS database; change a Lambda function's memory or timeout; run other AWS commands that update resources. (R: resolve-03 §7.3)
- **Write rules**: each action runs one command, once, in one of the connection's regions, using the write role; Resolve runs a command only if the write role's IAM policy allows it AND the connection's tool permissions allow it; commands that remove resources are a separate tool with their own permission. (R: resolve-03 §7.3)
- **Connect steps (Resolve)**: log in; open `agent.resolve.ai/integrations/aws/connect`; **Add Connection**; **View Instructions** gives account-specific guidance. (R: resolve-03 §7.4)
- **IAM (AWS)**: create read role `resolve-access-role`; trust relationship to the target account shown in Resolve with an External ID you choose; managed policies `SecurityAudit`, `CloudWatchReadOnlyAccess`, `AmazonRDSReadOnlyAccess`, `IAMReadOnlyAccess`; copy the Role ARN and External ID. Trust policy (verbatim, `<id>` is the External ID): `{"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Principal": {"AWS": "arn:aws:iam::590183716134:root"}, "Action": "sts:AssumeRole", "Condition": {"StringEquals": {"sts:ExternalId": "<id>"}}}]}`. (R: resolve-03 §7.4)
- **Optional write role**: second role `resolve-write-role` with the same trust and External ID ("Resolve sends one External ID for both roles"); attach a policy limited by ARN. Write-capable actions and IAM actions: `support create-case` (`support:CreateCase`, needs Business Support+); `ecs update-service` (`ecs:UpdateService`); `autoscaling update-auto-scaling-group` (`autoscaling:UpdateAutoScalingGroup`); `ec2 reboot-instances` (`ec2:RebootInstances`); `rds reboot-db-instance` (`rds:RebootDBInstance`); `lambda update-function-configuration` (`lambda:UpdateFunctionConfiguration`). Using the read role for writes is possible but "every read runs with write permissions." (R: resolve-03 §7.4)
- **Resolve AWS connection fields**: Name (e.g. "Production AWS"); Region(s); External ID; Role ARN; CloudWatch Log Group Allow List (restricted list of log group names Resolve may query; "anything outside the list is inaccessible"); Write role ARN (optional; empty = read-only connection). (R: resolve-03 §7.4; resolve-05 §7.5)
- **Tool permissions (AWS)**: set on the AWS integration (`agent.resolve.ai/integrations/aws/edit`), for the org or one team; "Until AWS moves into Tool permissions, this section appears as Command policy." A connection without tool permissions can't run any write commands. (R: resolve-03 §7.5)

  | Class | Examples | Permissions |
  |---|---|---|
  | Read | `describe-instances`, `get-metric-data` | Always allow, or Blocked |
  | Write | `update-service`, `update-auto-scaling-group` | Blocked, Needs approval, or Always allow |
  | Destructive | `terminate-instances`, `delete-bucket` | Blocked, Needs approval, or Always allow |

  Rules: per-command rules under **Rules**, matching `service:operation` with `*` wildcard (e.g. `ec2:reboot-*`); most specific wins; if two match equally, the less permissive wins; rules can only block reads; only a rule naming the exact operation can make a destructive command more permissive than its class; **Test a command** box shows what Resolve would do. (R: resolve-03 §7.5)
- **CloudWatch alarms as an alert source**: see A.3.1.
- **CloudWatch through the Satellite** (private VPC): Satellite installed first; Kubernetes Secret with `accessKeyId`, `secretAccessKey` (name `cloudwatch-resolve-credentials`); `integrations.cloudwatchOnPrem` with `type: cloudwatch`, `create: true`, `secretName`, `connection.region`, optional `connection.logGroupName`; `helm upgrade --install`. Write tools through the Satellite: v1.1.65 or later with `writeRoleArn` in the Satellite configuration. Conflict: the main AWS flow avoids long-lived keys; the Satellite path uses static keys (Part C). (R: resolve-03 §7.8; resolve-05 §7.5)
- **Resolve AWS Support and Business Support+**: AWS Support actions need Business Support+. (R: resolve-03 §7.4)
- **Resolve Amazon CloudWatch Omni (AWS marketplace)**: ResolveAI runs inside CloudWatch Omni; a space administrator selects ResolveAI in Omni settings (Settings > Integrations > ResolveAI > review read-only access > connect); "CloudWatch provisions the role, so there is no IAM policy to write." The agent sees "the space's logs, traces, and service dependency map, read-only" and cannot change the environment. Trigger mode: make ResolveAI the space's default investigation agent, or start one in one click. Trial: two weeks with up to $1,000 in Resolve Pro tokens (Omni customers only); eligible AWS accounts may receive $1,000 CloudWatch credits for OpenTelemetry ingestion valid 30 days. Step-up: "Primary on-call, Incident resolutions, Issue remediation, Production automation" in Slack or Teams. (R: resolve-05 §7.6; resolve-07 blog Nov 29, 2026)
- **Resolve AWS FAQ** (R: resolve-05 §7.5): required permissions are "four read-only managed policies... No write permissions are required." Each AWS account needs its own IAM role and integration connection. Standard setup uses no long-lived access keys.
- **Traversal AWS Account** (`aws-cli`, T: traversal-04 §3.1.1 / aws-cli.md; traversal-02 changelog [40])
  - Purpose: use the AWS CLI to inventory resources and inspect configuration across AWS services, for account-level investigation; separate from CloudWatch.
  - Read: resource inventory and configuration across services; Cost Explorer data (cost trend and cost drivers). Example prompts: inventory compute, database and networking; find resources contributing to an incident; summarize AWS cost trend. Investigates EC2, EKS, RDS, Lambda, load balancers and networking.
  - Write: none documented as a Traversal feature. The attached policy is "predominantly investigative, but it is not exclusively read-only."
  - Auth: cross-account IAM role via STS; short-lived credentials per command; no long-lived access keys. Managed policy `AIDevOpsAgentAccessPolicy` (AWS managed) attached by the CloudFormation template. Trust `sts:ExternalId` pinned to `traversal:<your_org_id>`.
  - Setup: Integrations > AWS Account > download the CloudFormation template (pre-filled with external ID and Traversal's AWS account ID); deploy in the AWS console or `aws cloudformation deploy`; copy the role ARN from stack outputs and the external ID; enter the form fields.
  - Config: AWS Account ID (12-digit; unique per integration); Role ARN; External ID; Default Region (for STS and as CLI default).
  - Limits: one integration per AWS account; Cost analysis requires Cost Explorer enabled and available to the role. Connector: not mentioned.
- **Traversal CloudWatch** (T: traversal-04 §3.1.2 / cloudwatch.md; traversal-02 changelog [47])
  - Purpose: query CloudWatch metrics and logs during investigations; pull-based and read-only.
  - Read: metrics (discover; query time series and statistics; inspect CloudWatch dashboards); logs (discover log groups and streams; read and filter events; run Logs Insights queries). Regions: only the regions configured on the integration.
  - Write: none; the role is read-only.
  - Auth: cross-account IAM role via STS; `sts:ExternalId` pinned to `traversal:<your_org_id>`; no long-lived keys. IAM actions limited to CloudWatch and CloudWatch Logs; `Resource: "*"` (APIs do not support narrower scoping).
  - Setup: Integrations > CloudWatch > download CloudFormation template (no parameters; pre-filled); deploy in the AWS account; copy the role ARN from stack outputs; enter Role ARN and Regions.
  - Config: Role ARN; Regions. Limits: one integration per account. Connector: not mentioned.
  - Traversal changelog: "Connects directly to Amazon CloudWatch to pull metrics and logs during investigations, using a cross-account IAM role." (T: traversal-02 changelog [47]); Traversal site: "Introducing CloudWatch and AWS Account Integrations" (Oct 28, 2026 headline only) (T: traversal-05 resources table).
- **AWS (Traversal) vs CloudWatch (Traversal)**: configure both for broad context plus region-specific telemetry; the policies differ in kind (T: traversal-04 §3.1.3).
- **AWS Satellite and Omni path** for Traversal: not described.

#### A.12.2 Azure (both)

- **R (resolve-03 §10 / azure.md)**
  - Scope and tools: read-only access to Azure Monitor logs and metrics, Application Insights telemetry, alerts, and Microsoft Entra sign-in and audit logs. Azure Commercial Cloud only. Read tools: run KQL queries on Log Analytics workspaces; query Azure Monitor metrics and list the metrics a resource publishes; list Azure Monitor alerts and metric and log search alert rules; list resources and get a resource's configuration; list shared dashboards and workbooks and read their queries.
  - Prerequisites: in Entra: Application Developer, Cloud Application Administrator or Application Administrator (to create an app registration and client secret). In Azure: Owner, User Access Administrator or RBAC Administrator on each subscription or resource group granted.
  - App registration: Microsoft Entra ID > App registrations > New registration; "Accounts in this organizational directory only"; redirect URI empty; copy Directory (tenant) ID and Application (client) ID; Certificates & secrets > Client secrets > New client secret; copy the **Value** (not the Secret ID; shown once).
  - Roles on each subscription or resource group: **Monitoring Reader** (metrics and alerts); **Log Analytics Reader** (log queries and Application Insights telemetry). Warning: Log Analytics workspaces are often in another subscription; grant Log Analytics Reader on the workspace subscription too, or log queries come back empty.
  - Connect (Resolve UI): Integrations > Azure (`agent.resolve.ai/integrations/azure/connect`) > **Add Connection**; Name (e.g. `Azure Prod`); environments; fields: Directory (tenant) ID; Application (client) ID; Client Secret (the Value); Subscription IDs; optional **Resource Groups** (narrows reads in the first subscription); optional **Log Analytics workspace IDs** (includes workspaces with Entra sign-in and audit logs); **Save**; **Check Health**.
  - Connect (Satellite; private network or secret must not leave): "Only the tenant, client and subscription identifiers reach ResolveAI." Secret `azure-credentials`, key `clientSecret`; `integrations.azure-main` with `type: azure`, `create: true`, `secretName`, `connection.tenantId`, `clientId`, `subscriptionIds`, optional `resourceGroups`, `logAnalyticsWorkspaceIds`.
  - Azure scope in the Resolve Kubernetes block (AKS): Satellite on AKS uses Workload Identity (A.12.4).
- **T (traversal-04 §3.2.1 / azure-resource-manager.md, azure-monitor.md (identical text); traversal-02 changelog [24])**
  - Tile name: **Azure CLI + Monitor**. Purpose: let the agent inspect the Azure environment (current configuration and runtime, recent changes, Azure-side problems, Azure Monitor logs and metrics).
  - Cloud scope: Azure Commercial only; Government and sovereign clouds not supported.
  - Data read: resource inventory and configuration via Azure Resource Graph; change history via the Activity Log (scoped to subscriptions); Resource and Service Health; access and identity metadata (role assignments, metadata only); Azure Monitor Logs (Log Analytics KQL); Azure Monitor Metrics (platform and custom).
  - Write: none. Traversal requests no Contributor, data-plane or Cost Management Reader access.
  - Auth: Microsoft Entra Workload Identity Federation; short-lived token per API call; no password, API key or secret stored. Identity: a user-assigned managed identity (recommended) or an app registration in the user's tenant, trusted to a specific Traversal Kubernetes cluster by a federated credential. Traversal creates nothing in the tenant.
  - Connection level: tenant; Traversal discovers each subscription the identity can see; one integration per identity.
  - Required roles per subscription: **Reader** (inventory, configuration, change history, Resource and Service Health, access metadata, Azure Monitor Metrics); **Log Analytics Reader** (contents of Log Analytics workspaces; without it a workspace is visible but its contents are not). A workspace in a different subscription needs Log Analytics Reader on that subscription, or Traversal reports "no logs found".
  - Setup (ARM template, recommended): Integrations > Azure CLI + Monitor > download the ARM template (pre-filled with Traversal's cluster OIDC issuer); deploy with `az deployment sub create --location <location> --template-file traversal-azure-managed-identity.json --parameters resourceGroupName=<rg> roleAssignmentScopes='["<subscription-id>"]'`; copy the Client ID from the output; enter Client ID and tenant ID. Management-group variant: leave `roleAssignmentScopes` empty; run `az deployment mg create --management-group-id <id> ...` with `principalId`.
  - Setup (manual, managed identity): `az identity create --name traversal-access --resource-group <rg> --location <location>`; federated credential: scenario "Kubernetes accessing Azure resources", audience `api://AzureADTokenExchange`, issuer and subject from the integration tile; roles `Reader` and `Log Analytics Reader` per subscription via `az role assignment create`; Client ID (`az identity show ... --query clientId -o tsv`) and tenant ID (`az account show --query tenantId -o tsv`).
  - Setup (manual, app registration): App registrations > New registration (single tenant); Certificates & secrets > Federated credentials > Add credential > "Other issuer", audience `api://AzureADTokenExchange`; no client secret; assign both roles to the service principal per subscription; enter Client ID and tenant ID.
  - Config: Client ID (identity or app); tenant ID. Connector: yes ("network choice only; authentication is the same"). Limits: Commercial Cloud only; one integration per identity; Azure DevOps is a separate integration.
  - Traversal Azure DevOps: A.5.1.9.
  - Traversal site: Azure Monitor listed as "Coming soon" (T: traversal-05 §6.4).
  - Resolve Azure has an Azure DevOps library entry (R: resolve-05 §7.1) only.

#### A.12.3 Google Cloud Platform (Resolve only)

- **R (resolve-03 §9 / gcp.md; resolve-05 §7.7)**
  - Read tools: search Cloud Logging log entries and list log names; query Cloud Monitoring metrics including PromQL and MQL; list a project's metrics and label values; list and get Cloud Trace traces; list Error Reporting error groups; list alerting policies and alerts; list dashboards and their widgets and queries; list and get Personalized Service Health incidents; run BigQuery queries and list datasets, tables and schemas; run read-only gcloud commands (only on a GCP connection on the Satellite with `cli.enabled: true`).
  - A GCP connection has one Project ID for metrics, alerts and dashboards; log search uses `resourceNames`.
  - Log sources named on the site: Google Cloud Observability (Cloud Logging) from GKE, Cloud Run, Cloud Functions, Compute Engine and others writing to Cloud Logging. Capabilities: cloud log analysis across configured projects and organizations; cross-project investigation; deployment and change correlation.
  - Write: none documented on GCP. Permission statement on site: `roles/logging.viewer` on the GCP project; "No write permissions are required." (R: resolve-05 §7.7)
  - Option 1, Service Account Key: create a service account (`console.cloud.google.com/iam-admin/serviceaccounts/create`); grant `roles/logging.viewer` on the projects, folders or organizations; for metrics, alerts and dashboards also `roles/monitoring.viewer` on the SA's project; create a JSON private key. In Resolve: Integrations > **GCP** (`agent.resolve.ai/integrations/gcp/connect`) > **Add Connection**; Name; environments; Resource Names (`projects/PROJECT_ID`, `folders/FOLDER_ID`, `organizations/ORG_ID`, or a log bucket view); **Authentication**: **Service Account Key**; paste the whole JSON into *Service Account Key JSON*; **Save**; **Check Health**. Site: "With Service Account Key, the private key JSON is stored securely within your Resolve AI integration configuration." Recommendation: SA key is simpler; WIF is recommended when static keys are disallowed. (R: resolve-03 §9.2; resolve-05 §7.7)
  - Option 2, Workload Identity Federation (AWS to GCP): Resolve's workload on AWS authenticates to GCP with its AWS identity; no long-lived private key; Resolve stores only the federation config JSON and the project ID. In GCP: create or reuse a Workload Identity Pool; add an AWS provider (Resolve support provides the AWS account ID and IAM role ARN to trust); create or choose a service account to impersonate with `roles/logging.viewer` and `roles/monitoring.viewer` on the Project ID's project; grant the pool principal `roles/iam.workloadIdentityUser`; **Download config** (JSON has `"type": "external_account"`). In Resolve: **Authentication**: **Workload Identity Federation**; paste into *Workload Identity Config JSON*; enter **Project ID**; **Save**; **Check Health**.
  - Option 3, WIF (Satellite Kubernetes Service Account): the Satellite pod mints GCP tokens inside the cluster as its KSA; no GCP SA key; works with GKE (including private clusters) and clusters whose OIDC issuer GCP can reach; only the credential-config-file method is supported (GKE metadata-server auto-discovery is not). Steps: find the KSA (`kubectl get statefulset -n <ns> -l app.kubernetes.io/name=satellite -o jsonpath=...serviceAccountName`); get the issuer (`kubectl get --raw /.well-known/openid-configuration | jq -r .issuer`); create pool and provider (`gcloud iam workload-identity-pools create resolve-satellite-pool --location=global`; `providers create-oidc resolve-satellite-provider ... --attribute-mapping="google.subject=assertion.sub"`); grant `roles/logging.viewer` and `roles/monitoring.viewer` to the federated principal `principal://iam.googleapis.com/projects/PROJECT_NUMBER/locations/global/workloadIdentityPools/resolve-satellite-pool/subject/system:serviceaccount:<ns>:<ksa>`; generate the credential config with `gcloud iam workload-identity-pools create-cred-config ... --credential-source-file=/var/run/secrets/resolve-gcp-wif/token --credential-source-type=text --output-file=credential-config.json`; Helm: projected token volume (`serviceAccountToken`, `path: token`, `expirationSeconds: 3600`, `audience: https://iam.googleapis.com/projects/...`) mounted at `/var/run/secrets/resolve-gcp-wif` read-only; integration `type: gcp`, `create: true`, `connection.projectId`, `connection.cli.enabled` (optional), `connection.resourceNames` (e.g. `folders/...`), `connection.workloadIdentityConfigJson` as a `|` block string (not a Secret file; a bare JSON file is parsed as YAML and auth "silently skipped (all calls fail with 401)"); apply with one `helm upgrade`; **Check Health**.
  - Project scope summary: `resourceNames` (log search: `projects/`, `folders/`, `organizations/`, or a log bucket view); `projectId` (metrics, alerts, dashboards, BigQuery context); `cli.enabled` (Satellite only).
  - Reference-schema note: GCP `projectId` is required when `workloadIdentityConfigJson` is used, or when `resourceNames` has no `projects/PROJECT_ID` entry (R: resolve-01 §12.2).
- **T**: GCP is not in the Traversal integration list ("Google Cloud" is "Coming soon" on the Traversal site; T: traversal-05 §6.4).

#### A.12.4 Kubernetes

- **R (resolve-03 §1, §11 / kubernetes.md; resolve-05 §7.2–7.3; resolve-01 §11)**
  - Purpose: continuously monitor clusters through the API server, building a model of pods, services, deployments, jobs and more across targeted namespaces; read-only.
  - Data read: pod status, deployment events, node conditions, ConfigMaps, jobs, custom resources, namespace config, service topology; "Raw cluster data is never stored or retained by Resolve AI."
  - Collected resources: Pods, Services, Deployments, Jobs, ConfigMaps, Events, Nodes, PVCs and CRDs (resolve-03 §1.6). Watch API with caching and concurrency; namespace concurrency 10 threads (contact ResolveAI to configure); polling interval (conflict: 5 or 10 minutes; C-SAT-1).
  - Standard ClusterRole (categories): Core: ConfigMaps, Events, Namespaces, Nodes, Pods, Services; Workload controllers: DaemonSets, Deployments, ReplicaSets, StatefulSets; Storage: PersistentVolumes, PersistentVolumeClaims, StorageClasses; Batch: Jobs, CronJobs; Custom resources: ArgoRollout, Istio VirtualService, Istio Gateway. "No exec, create, delete, or patch permissions are required." (R: resolve-05 §7.3; resolve-03 §1.5)
  - AKS ClusterRole `resolve-satellite-reader` (verbatim verbs `get`, `watch`, `list`): core (`configmaps`, `endpoints`, `events`, `namespaces`, `nodes`, `persistentvolumeclaims`, `persistentvolumes`, `pods`, `pods/log`, `services`); `discovery.k8s.io` `endpointslices`; `batch` `jobs`, `cronjobs`; `apps` `deployments`, `statefulsets`, `daemonsets`, `replicasets`; `storage.k8s.io` `storageclasses`; `autoscaling` `horizontalpodautoscalers`; `apiextensions.k8s.io` `customresourcedefinitions`; `argoproj.io` `rollouts`; `networking.istio.io` `*`; `keda.sh` `scaledobjects` (R: resolve-03 §3.6). Bound by ClusterRoleBinding `resolve-satellite-reader` on each cluster. Built-in Azure RBAC Reader "not enough on its own."
  - Access: "fully read-only mode, with get, list, and watch scoped to the resource types and namespaces you allow." Standard RBAC is read-only: "does not write to the Kubernetes API server." (R: resolve-05 §7.3; resolve-03 §1.6)
  - Namespace scoping: `namespaceIncludeList` (comma-separated string); Kubernetes `enableAuditLogging`; `contextName`; `environment`.
  - Multi-cluster: one Satellite connects multiple clusters via kubeconfig in the secret value; AKS: one Kubernetes integration per cluster with an inline kubeconfig; each cluster needs a different kubeconfig user name.
  - Kubernetes Satellite setup steps (4): ingest token; `resolve-values.yaml`; `helm install`; verify on the Kubernetes Integrations page.
  - Investigation patterns: pod failure (CrashLoopBackOff, OOMKill, failed readiness); deployment change correlation; node and resource pressure; automatic service dependency mapping through DNS Tap; workload health (replica counts, HPA events, restarts, job failures).
  - Infer applications: `inferApplications` (R: resolve-01 §11).
  - Resolve Satellite install on AKS: A.12.5.
  - Stated limits: no cluster count limit in the FAQ beyond the multi-cluster kubeconfig rule.
- **T (traversal-04 §3.3.1 / kubernetes.md; traversal-02 changelog [34])**
  - Purpose: scoped, read-only `kubectl` investigations of any Kubernetes-conformant cluster through a Connector.
  - Data read: cluster events, logs, resource usage, workload topology. Allowed kubectl operations: resource reads and descriptions; bounded log retrieval; resource usage; events; API discovery; rollout status and history; authorization checks.
  - Rejected: mutating operations; streaming or watch modes; plugins; wrappers; path-qualified binaries; pipes; redirects; shell chains and substitutions; credential or destination overrides; output modes that read templates from files.
  - Write: none. RBAC is the authoritative boundary; do not grant secrets, `pods/exec`, port forwarding, write verbs, wildcards or impersonation.
  - Connector: required; the Connector must reach the API endpoint and validates its certificate with the Connector's upstream trust configuration. One integration per cluster.
  - Standard Kubernetes fields: cluster name; API server URL; optional default namespace; Certificate Authority Data (base64 PEM CA bundle); prefer a trusted CA over **Skip TLS Verification**.
  - Authentication: **ServiceAccount TokenRequest** (recommended): a requester credential mints short-lived tokens for a target ServiceAccount; target RBAC controls access; requester Role or ClusterRole rule `apiGroups: [""]`, `resources: ["serviceaccounts/token"]`, `resourceNames: ["traversal-agent-reader"]`, `verbs: ["create"]`; fields: target name, namespace, requester bearer token, optional audience and lifetime. **Static Bearer Token**: long-lived ServiceAccount token; use only when TokenRequest is unsupported.
  - AWS EKS (derived): CloudFormation template configures cross-account IAM and maps the role into the cluster with an EKS Access Entry, plus AWS's managed `AmazonAIOpsAssistantPolicy`; parameters `ClusterName` and `RoleNameSuffix`; fields EKS Cluster Name, AWS Region, Role ARN, External ID, optional default namespace; Traversal assumes the role for a short session and mints a short-lived EKS token.
  - Example questions: CPU and memory by namespace; recent warning events; crashing pods and logs; Deployments, ReplicaSets, Pods, Services and Ingresses for a workload.
  - Connector-based setup: "Connect any Kubernetes-conformant cluster through a Traversal Connector using ServiceAccount credentials. Or use the AWS EKS setup with short-lived, cross-account authentication." (T: traversal-02 changelog [34])
  - Rate limits and resource quotas: not stated.

#### A.12.5 Resolve Satellite on AKS and ECS (Resolve)

- AKS (R: resolve-03 §3): host AKS cluster with OIDC issuer and workload identity; user-assigned managed identity federated with the Satellite's service account (namespace `resolve-satellite`, SA `resolve-satellite`, issuer = host cluster OIDC issuer, audience `api://AzureADTokenExchange`); kubelogin (bundled in the image) exchanges the pod's SA token for a short-lived Microsoft Entra token using server ID `6dae42f8-4368-4678-94ff-3960e28e3630` (the AKS Microsoft Entra server application ID); read-only ClusterRole bound to the managed identity on each cluster; no Kubernetes token, client secret or certificate stored; one Kubernetes integration per cluster; kubeconfig fields: unique `users[].name` per cluster; `command: kubelogin`; `args: [get-token, --login, workloadidentity, --server-id, ...]`; `interactiveMode: Never`; `apiVersion: client.authentication.k8s.io/v1beta1`; Helm values include `serviceAccount.annotations."azure.workload.identity/client-id"` and `podLabels."azure.workload.identity/use": "true"`. Install: `helm upgrade --install resolve-satellite oci://... -n resolve-satellite --create-namespace -f resolve-values.yaml`. Adding a cluster: apply the RBAC; create a kubeconfig with a new user name; add a `kubernetes` integration and `helm upgrade`; the federated credential does not change. Verification: pod Running; logs show `Resolve Satellite Tool Request` with `"result":"success"`; "No AZURE_ variables in the pod" means missing label, SA annotation or workload identity disabled on host; Forbidden on nodes: ClusterRoleBinding missing, only Azure RBAC Reader assigned, or propagation delay (Azure RBAC "can take a few minutes").
- ECS (R: resolve-03 §2): Fargate; CloudFormation `satellite.yaml` (latest or pinned `releases/vX.Y.Z/satellite.yaml`); required parameters `IngestTokenSecretArn`, `ExecutionRoleArn`, `TaskRoleArn`, `EcsClusterArn`, `SecurityGroupId`, `SubnetIds`, `SatelliteName`; optional `Image` (`resolveaihq/satellite`), `ImageTag` (`latest`), `LogLevel` (`info`; `debug`, `info`, `warn`, `error`), `Cpu` (1024), `Memory` (8192 MB), `DesiredCount` (1), `AssignPublicIp` (`DISABLED`), `EnableGitVolume` (`false`), `IntegrationsConfig` (YAML); EFS parameters `VpcId`, `EfsPerformanceMode` (`generalPurpose`), `EfsThroughputMode` (`bursting`). Secrets in Secrets Manager: ingest token (plain string, e.g. `resolve/satellite/ingest-token`), Git credentials (JSON `tokenAuthCredentials`), Datadog (JSON `apiKey`, `appKey`); IAM execution role with `AmazonECSTaskExecutionRolePolicy` and inline `SecretsManagerAccess` on `arn:aws:secretsmanager:REGION:ACCOUNT_ID:secret:resolve/satellite/*`; EFS inline `EFSAccess` for `elasticfilesystem:ClientMount` and `ClientWrite` (Git only). Network: VPC DNS support and hostnames enabled; at least two subnets; egress HTTPS 443 to Resolve SaaS and integrations; NFS 2049 to EFS. Verification: `aws ecs list-tasks`; `aws logs tail`; UI Admin > Satellites status "Connected"; health `curl http://$TASK_IP:13131/live` (HTTP 200); EFS mount check via ECS Exec. Container name `satellite`; service name pattern `resolve-satellite-<SatelliteName>`. EFS: encrypted; access point path `/git` with UID/GID 1000; mount path `/integrationData/git`; `DeletionPolicy: Retain`; cost about $0.30/GB/month (vendor-stated). Updates: `ImageTag=v1.2.3`; `DesiredCount` above 1 gives rolling zero-downtime updates; deletion leaves IAM roles, secrets and EFS for manual removal.

#### A.12.6 Temporal (Resolve only)

- **R (resolve-03 §14 / temporal.md)**
  - How it works: Resolve runs Temporal CLI commands against the Temporal frontend over gRPC; commands run from the Satellite in every case (required even for Temporal Cloud). Three auth modes: Temporal Cloud (API key over TLS), mTLS (client certificate; Cloud or self-hosted), self-hosted (plaintext gRPC inside the network).
  - Read tools: list and describe workflows, task queues, schedules and namespaces; show workflow event history; count workflows matching a query; get a running workflow's stack trace.
  - Write tools: cancel a workflow; pause or unpause a schedule; terminate a workflow; reset a workflow. Turned on with `allowWrites` on the connection; "Resolve writes only to connections that set it, and only to the namespaces listed on that connection." Permissions per tool in Tool permissions.
  - Temporal Cloud (API key): prerequisites: Satellite v1.1.35 or later with egress to `*.tmprl.cloud:7233`; API key with read access to the namespaces (write access only if write tools are on); gRPC endpoint `<namespace>.<account>.tmprl.cloud:7233`; namespaces in the form `<namespace>.<account>`. Values: `integrations.temporalIntegration` with `type: temporal`, `connection.address`, `connection.namespaces` (first is default), `connection.apiKey` (enables TLS and API-key auth), `connection.allowWrites` (optional). "The API key is stored encrypted" (location unspecified; Part C). Apply the config and restart the Satellite.
  - Self-hosted (no auth): Satellite must reach the frontend (example `temporal-frontend.temporal.svc.cluster.local:7233`); no API key; restart after apply.
  - mTLS: Satellite v1.1.36 or later; do not set `apiKey` as well (mutually exclusive); needs client cert and key (PEM) and CA (PEM) if private; values: `connection.remoteConfigKey: temporalIntegration` (required; selects the client cert config), `connection.tlsServerName` (optional SNI), `httpAgentClientCertPath: /etc/secrets/temporal/client.crt`, `httpAgentClientKeyPath: /etc/secrets/temporal/client.key`, `httpAgentCertificatePath: /etc/secrets/temporal/ca.crt` (private CA only). Inline PEM also works. TLS turns on automatically when a client cert is present.
  - Health check: two steps (liveness: Temporal CLI available on the Satellite; connectivity: first configured namespace reachable with configured auth).
  - Symptoms: auth or connectivity fails (bad or expired key, wrong endpoint, no egress); mTLS handshake fails (wrong cert or key; CA trust; set `tlsServerName` if the cert name differs); health fails at connectivity (`address` and gRPC network policy); `Namespace '<name>' is not allowed for this integration` (add to `namespaces`); `Temporal writes are not enabled in this satellite's configuration for this connection` (set `allowWrites: true` and restart).
  - Minimum Satellite for writes: v1.1.52.
- **T**: Temporal is not in the Traversal research.
- Resolve blog: Temporal named as an action target (resolve-05 §7.11).

#### A.12.7 DNS Tap (Resolve)

- **R (resolve-03 §4 / dns-tap.md; resolve-03 §1.6)**
  - What it is: an open-source protocol that streams DNS query and response logs to a TCP endpoint. The Satellite builds a runtime dependency map from pod-to-pod DNS resolutions with no app instrumentation: a live dependency graph; upstream and downstream relationships in investigations; detection when a service goes down and others are affected. Push model; no observable latency or load (vendor claim). FAQ: logs contain all DNS queries and responses plus requester IP and port.
  - Setup: (1) get the Satellite cluster IP (`kubectl get service <your satellite name>`) or set `dnstap.staticIP`; (2) enable in values: `dnstap: {enabled: true, staticIP: <IP>}` with `ingest.token`, `clusterName`, `environment`; install or upgrade; (3) point CoreDNS at the Satellite with one Corefile line `dnstap tcp://<satellite IP>:4444 full` (port 4444). Platform variants: generic Kubernetes (ConfigMap `Corefile`); Amazon EKS (Add-ons > CoreDNS > Edit > Optional configuration settings; "Do not remove or replace any required settings"; or Terraform `cluster_addons.coredns.configuration_values`); Azure AKS (ConfigMap `coredns-custom` with key `dnstap.override`).
  - Config: DNS Tap listener port 4444. The `ignoreExternalIPs` option (default false) skips external service entities (R: resolve-01 §12.1).

#### A.12.8 Traversal: other connectivity sources (summary)

- Traversal sources through the Connector: ClickHouse, VictoriaMetrics, Loki, Tempo, Prometheus, Mimir, Alertmanager, Elasticsearch, OpenSearch, Splunk, Dynatrace, AppDynamics, Sentry, Confluence, Jira (Data Center), GitHub (GHE), GitLab (self-hosted), Azure DevOps (on-premises), Kubernetes, MCP servers (Network Access), Grafana (private), and Azure via the Connector "network choice only." (T: traversal-04 §0.3, §2–§9)
- Traversal integrations with no Connector or private-network section: AWS Account, CloudWatch, Coralogix, Datadog, FireHydrant, incident.io, Linear, Microsoft Teams, MotherDuck, Notion, PagerDuty, Slack, ThousandEyes. (T: traversal-04 §0.3)


---

## Part B — Side-by-side comparison table

| Feature | Resolve (R) | Traversal (T) | Sources |
|---|---|---|---|
| Deployment, cloud | Cloud integrations at `agent.resolve.ai/integrations/<name>/connect` | SaaS, single-tenant SaaS, BYOC | R: resolve-04 §0.1; T: traversal-03 §1.1.2 |
| In-network component | Satellite: Helm (K8s), AKS (Workload Identity), ECS Fargate (CloudFormation), CDK8s | Connector: outbound-only mTLS tunnel (Helm or Docker); Processor for log ingest | R: resolve-03 §1.2; T: traversal-03 §2, §3 |
| Connection direction | Satellite opens outbound HTTP/2 streaming to Resolve SaaS; allowlist `18.97.138.16/29` if proxy | Connector opens outbound tunnel to Edge; no inbound rules | R: resolve-03 §1.7; T: traversal-03 §1.1.6 |
| Connector/Satellite health | Satellite "Connected" on Admin > Satellites; ECS `:13131/live`; K8s no port given | Connector status Waiting / Online / Offline; health page with tunnels and success % | R: resolve-03 §2.11; T: traversal-03 §2.11 |
| Credential storage | Kubernetes Secrets or external secrets manager; cloud integrations store keys in Resolve config (GCP SA key, Snowflake key) | Credentials in Traversal app (API keys, tokens); Connector key generated on customer host; Connector stateless | R: resolve-03 §1.10; resolve-05 §7.7; T: traversal-03 §2.2, §1.1.6 |
| Config as code | `resolve-values.yaml` under `integrations:`; `configOverride` default false | Admin UI; Connector Helm values; no Traversal config-as-code described | R: resolve-03 §1.9–1.10; T: traversal-03 §2.5 |
| Read-only default | Built-in read tools Always allow; write tools Needs approval or Blocked | Read-only by default; writes only with write access setting or write-scope token | R: resolve-02 §1.2–1.3; T: traversal-04 §0.2 |
| Write permission levels | Blocked, Needs approval, Always allow (per tool; team and task overrides) | Blocked, Ask first, Always allow (per action; organization-wide) | R: resolve-02 §1.2, §1.4; T: traversal-01 §4.3 |
| Default write policy | Not stated per integration in the research; new write tools start at Needs approval | Table of defaults (Ask first, Always allow) in traversal-01 §4.4; traversal-04 says "not stated" | R: resolve-05 §4; T: traversal-01 §4.4; traversal-04 §0.2 |
| Who may approve | Anyone who can run investigations and use the connection; approver runs with own GitHub identity only on github.com | Anyone who can run investigations and use the connection; service accounts cannot approve | R: resolve-02 §1.10; T: traversal-01 §4.5 |
| Approval expiry | Not stated | One hour | T: traversal-01 §4.5 |
| Access restriction | Team override (disable integration for team); Satellite `integrationScopes`; no per-user restriction documented | Open or Restricted per connection (users, groups, service accounts) | R: resolve-02 §1.5; resolve-03 §1.9; T: traversal-03 §9.4 |
| Health checks | Check Health button after save; paging test buttons; Temporal two-step | Live connection-health badge; verification on connect with rollback; test query | R: resolve-04 §1; T: traversal-02 changelog [85] |
| Environment / scope | Environments per connection; match Satellite `environment`; allowlists per integration | Per-connection scope (GitHub repos or org; GitLab IDs do not restrict; CloudWatch regions) | R: resolve-03 §16.2; T: traversal-04 §4 |
| Alert ingestion | Webhooks (token, Bearer or `?token=`); Alertmanager receiver; vendor webhooks; scraping; CloudWatch alarms | No inbound webhook documented; pulls from connected systems | R: resolve-04 §2; T: traversal-04 §2.5 |
| MCP client | `mcpIntegration`: token, oauth, oidc, custom or none; `tools/list` and `tools/call` | MCP Servers: bearer, client credentials, OAuth 2.0 with PKCE and DCR; max 20 enabled tools | R: resolve-03 §15; T: traversal-04 §9.1 |
| MCP server (product as server) | `https://agent.resolve.ai/mcp/v2`; 11 tools; OAuth or token | `https://api.traversal.com/mcp`; investigate, read, knowledge and Worker tools; OAuth or key | R: resolve-02 §12.1; T: traversal-01 §10 |
| Paging / on-call | Primary On-Call for Datadog, PagerDuty, Splunk On-Call, incident.io, Rootly; Grafana IRM | PagerDuty (read; write with Full access key); incident.io incidents; FireHydrant | R: resolve-04 §3; T: traversal-04 §5 |
| Kubernetes | Satellite read-only ClusterRole (get, list, watch); namespace allowlist | Connector required; read-only kubectl allowlist; TokenRequest or EKS derived | R: resolve-03 §1.5, §11; T: traversal-04 §3.3.1 |
| AWS | IAM role (read) with External ID; optional write role; CloudWatch Satellite with static keys; Omni path | Cross-account IAM role for AWS Account and CloudWatch; EKS via CloudFormation | R: resolve-03 §7; T: traversal-04 §3.1 |
| Azure | Entra app registration or Satellite with clientSecret; Commercial only | Workload Identity Federation; managed identity; Reader and Log Analytics Reader; Commercial only | R: resolve-03 §10; T: traversal-04 §3.2.1 |
| GCP | Service account key JSON, WIF from AWS, or WIF from Satellite KSA | Not documented | R: resolve-03 §9; T: none |
| Git / code | Git Cloud or Satellite; github, ghe or token; commit signing; `disableWrites` | GitHub App (Recommended or read-only), PAT, GHE; GitLab project/group/personal token; Azure DevOps PAT | R: resolve-03 §5; T: traversal-04 §4, §3.2.2 |
| Code writes | PRs, branches, reverts, workflow runs (when enabled and approved); Runs as approver on github.com | Draft MRs (GitLab) and PRs to `traversal-ai/` branch (GitHub) when enabled; no merge in the opening feature | R: resolve-03 §6.3; T: traversal-04 §4.1–4.2 |
| Ticketing | ServiceNow (read; work notes); Atlassian MCP; Linear MCP; Notion MCP; Glean MCP | ServiceNow (read; incident create and update); Jira; Confluence; Linear; Notion | R: resolve-04 §5–6; T: traversal-04 §5.4, §6 |
| Feature flags | LaunchDarkly (read; write with per-action approval) | Not documented (MCP list entry only) | R: resolve-04 §4.1; T: traversal-05 §6.3 |
| Data warehouses | Snowflake (RSA key pair), ClickHouse, BigQuery (GCP), Athena | ClickHouse (SELECT-only, validated), MotherDuck (Read Scaling token) | R: resolve-04 §1.3; T: traversal-04 §2.3.5, §7.1 |
| Chat | Slack app (29 bot scopes); Teams app (RSC, asker-visibility) | Slack app (23 scope tokens); Teams package 1.6.0 (RSC; optional tenant permissions) | R: resolve-02 §11; T: traversal-01 §8.10, traversal-04 §8.2 |
| Identity (SSO) | SAML 2.0 for Okta, Entra, Google; JIT; roles Member and Admin | SSO (Okta OIDC, Entra, SAML, Google, generic OIDC); magic links; invite-only or domain access; roles | R: resolve-02 §6; T: traversal-03 §7 |
| Directory sync | SCIM 2.0 (Okta, Entra); sign-in enforcement; team-group mapping | Okta and Entra SCIM mentioned; not detailed | R: resolve-02 §7–9; T: traversal-03 §7.6 |
| Redaction | Satellite `redactionConfig`; cloud redaction; Security Sidecar | Connector and Processor regex rules (RE2 and Rust regex); refusal on failed redaction | R: resolve-02 §4; T: traversal-03 §6 |
| Audit | Audit Logs API (30 days retention); Action History; Satellite Integration Access Logs | Event log API (integration and key events); Activity tab (90-day filter) | R: resolve-02 §2, §15 #27; T: traversal-02 API, traversal-01 §4.7 |
| Plan limits | Standard: 5 integrations, 100 users; Enterprise and Custom unlimited | Not documented | R: resolve-05 §5.6; T: none |
| Rate limits | Chat and investigation budgets documented; no integration API limits | No integration rate limit documented; Sessions concurrency and event logs 100 per minute | R: resolve-01 §13; T: traversal-02 API |
| Integration count | "60+" integrations; library of 62 printed entries (may be partial) | 35 named integrations plus MCP servers (text); page counts 32 | R: resolve-05 §7.1, resolve-06; T: traversal-01 §1.2.3, traversal-05 §6.1 |

---

## Part C — Contradictions and unknowns

Each item names the sources in conflict. No item is resolved by invention.

### C.1 Satellite and Connector deployment (Resolve)

- **C-SAT-1 Kubernetes collection interval.** Three statements in `resolve-03` §1.6: "every 10 minutes (configurable)" (data-sources FAQ); "Polling interval is 10 minutes" (performance FAQ); "Kubernetes API reads occur every 5 minutes by default" ("How often"). Changing the interval requires a Resolve contact. (R: resolve-03 §1.6, §19.1 #1)
- **C-SAT-2 Configuration reload.** `resolve-03` §1.9 and `resolve-02` §5.4: a file watcher detects changes, "no manual restarts required". `resolve-04` (Glean, Satellite) and `resolve-03` §15.7 (MCP): Secrets and ConfigMaps "are only re-mounted on pod restart". `resolve-03` §14.4 (Temporal): restart the Satellite. `resolve-03` §3.8 (AKS): restart the pod after fixing values. (R: resolve-03 §19.1 #2)
- **C-SAT-3 Secret mount directory.** `/etc/secrets/<secret-name>/` (resolve-03 §1.9) versus `/etc/secrets/<integration-name>/` (resolve-03 §15.7). AKS uses `/etc/secrets/aks-prod-westus/kubeconfig` where the directory is the integration key and the Secret is inline. (R: resolve-03 §19.1 #3)
- **C-SAT-4 Standard ClusterRole content.** `resolve-03` §1.5 lists Core, Workload controllers and CRDs (ArgoRollout, Istio VirtualService, Istio Gateway) and says jobs and PVCs are collected in the FAQ; `resolve-05` §7.3 lists Storage (PVs, PVCs, StorageClasses) and Batch (Jobs, CronJobs) in the ClusterRole. Verbs are not stated for the standard role (the AKS role gives `get`, `watch`, `list`). The AKS role adds KEDA `scaledobjects` and `networking.istio.io/*`, which the standard page does not mention. (R: resolve-03 §1.5, §19.1 #4; resolve-05 §7.3)
- **C-SAT-5 Helm release name.** Most pages use `helm upgrade --install resolve-satellite oci://...`. Five pages (Kloudfuse, OpenSearch, Scalyr, Splunk Enterprise, VictoriaLogs) and the Grafana and Elasticsearch on-prem pages use the form with no release name. (R: resolve-04 §0.6; resolve-03 §19.1 #9)
- **C-SAT-6 Satellite integration keys across sources.** The reference-schema page (resolve-01 §12.1) uses keys such as `awsOnPrem` (type `aws`), `grafanaOnPrem`, `kubernetesOnPrem`, `gitOnSatellite` (type `git`), `toolCallOnPrem` (type `toolCall`), `alertManagerOnPrem` (type `alertManager`). The integration pages use `cloudwatchOnPrem` (type `cloudwatch`), `grafanaIntegration` (type `grafana`), `kubernetes` (the default `k8s` key), `gitGhe` / `gitGithub` (type `git`), and `mcpIntegration`. The two sets are not reconciled. (R: resolve-01 §12.1; resolve-03 §1.9, §12, §13, §15.7)
- **C-SAT-7 Elasticsearch secret name.** The Secret example is named `elasticsearch-resolve-access-token`; `secretName` on the same page is `elastic-resolve-access-token`. (R: resolve-03 §13.3, §19.1 #8)
- **C-SAT-8 Temporal API key placement.** Examples place `apiKey` inline in values; Satellite guidance says keep credentials in Kubernetes Secrets; the page says "stored encrypted" without naming the store. (R: resolve-03 §14.4, §19.1 #7)
- **C-SAT-9 Snowflake private key placement.** The Satellite example puts `privateKey` inline; the text recommends mounting it from a Kubernetes Secret. (R: resolve-04 §1.3.2, §7 #9)
- **C-SAT-10 Grafana on-prem webhook.** The steps describe Grafana Cloud contact points for an on-prem integration; the webhook URL and token format are not shown. (R: resolve-03 §12.4, §19.1 #10)
- **C-SAT-11 Secret manager list.** The Satellite page names AWS Secrets Manager, Azure Key Vault and HashiCorp Vault; the Git page adds Google Secret Manager. (R: resolve-03 §19.1 #12)
- **C-SAT-12 Satellite redaction naming.** Option 2 is "Satellite" in the option list but "On-Prem Redaction from Satellite Sidecar" in its heading; the Security Sidecar section is a separate proxy. The Helm key `sidecarProxy.enableRedaction` and the env var `ENABLE_REDACTION` are said to control the same thing without a mapping. (R: resolve-02 §15 #8–9)
- **C-SRC-2 Alertmanager.** `resolve-04` lists Alertmanager as Cloud-only (webhook receiver); `resolve-01` §12.1 has an on-prem key `alertManagerOnPrem` with type `alertManager` and label filters. (R: resolve-04 §0.1; resolve-01 §12.1)
- **C-SAT-13 ECS Helm and CLI sample.** The "Update to New Version" CLI sample includes a comment inside a shell command that will not run as written. (R: resolve-03 §19.3)
- **C-SAT-14 Satellite Kubernetes Health port.** No health port is given for the K8s Satellite; ECS uses `:13131/live`. (R: resolve-03 §1.13)

### C.2 Authentication and secrets

- **C-AUTH-1 CloudWatch via Satellite uses static keys.** The main AWS flow avoids long-lived credentials (External ID role assumption). The Satellite path uses `accessKeyId` and `secretAccessKey` in a Secret and no role assumption is described. (R: resolve-03 §7.8, §19.1 #6; resolve-05 §7.5)
- **C-AUTH-2 Grafana redaction example.** The example redaction block for `type: grafana` uses AWS-style fields (`region`, `accessKeyId`, `secretAccessKey`); probably an example error. (R: resolve-02 §15 #10)
- **C-AUTH-3 PagerDuty token fields.** Primary On-Call uses an **On-call API Token**; write tools use **API Token** and **Write From Email**; read tools use **API Token** and fall back to **On-call API Token**. The page does not say which token is used for writes when both are set. (R: resolve-04 §7 #5)
- **C-AUTH-4 Splunk Enterprise audience.** GUI: Audience = "a specific identifier for the target application (eg resolve-ai-access)". REST example: `audience=Power`. (R: resolve-04 §1.2.1, §7 #2)
- **C-AUTH-5 Kloudfuse secret keys.** The text says the Secret must have "the top-level key token: 'username' and 'password'"; the example uses `username` and `password`. (R: resolve-04 §1.4.3, §7 #3)
- **C-AUTH-6 OpenSearch credential type.** The Satellite text says an "API Key" with top-level `token`; the steps create a JWT. (R: resolve-04 §1.2.3, §7 #4)
- **C-AUTH-7 VictoriaLogs and VictoriaMetrics.** The page title says VictoriaLogs; the body says "Connect ResolveAI to VictoriaMetrics to query logs"; the Satellite block uses `victoriaMetricsIntegration` with `type: prometheus`; the verify step says "Prometehus". (R: resolve-04 §1.2.9, §7 #1)
- **C-AUTH-8 Elasticsearch read-only status of REST keys.** The read-only role descriptor is shown only for the UI path; the REST example sends only `name`; UNCLEAR whether a REST-created key is read-only. The REST example is also malformed. (R: resolve-03 §13.2, §19.2; resolve-04 §1.2.2)
- **C-AUTH-9 Personal token names.** MCP page: "User menu > Personal API Tokens"; REST page: "User menu > API Tokens". Admin token location labelled "Admin > API Tokens" and `/admin/api-tokens`. (R: resolve-02 §15 #12–13)
- **C-AUTH-10 Organization tokens for triggering investigations.** REST page: triggering requires a personal token; organization tokens get 401. MCP page: an organization token is an option for shared or service use; whether `start_investigation` or `ask` accept it is not stated. (R: resolve-02 §15 #14)
- **C-AUTH-11 Teams admin for tool permissions.** Tool permissions page: only admins change team overrides. Team-group page: a team admin can link groups. Whether a team admin can change tool permissions is unclear. (R: resolve-02 §15 #15)
- **C-AUTH-12 Traversal service accounts for MCP and Sessions.** The changelog says service-account keys support the Sessions API and Traversal MCP; the authentication page says service accounts serve the REST Sessions and Knowledge Files APIs and that MCP keys are a separate personal-owner type. (T: traversal-02 Part 1 items 3–4)
- **C-AUTH-13 Personal key for both API and MCP.** The changelog says personal keys authenticate with "the Traversal API and the MCP server"; the authentication page lists MCP as its own key type. (T: traversal-02 Part 1 item 4)
- **C-AUTH-14 Read-only member and API or MCP.** The changelog says the Read-only member role cannot run investigations in the API or MCP; the Sessions API requires the `member` role; whether Read-only member satisfies that requirement is not stated. (T: traversal-02 Part 1 item 5)

### C.3 Git and code

- **C-GIT-1 Source code persistence.** Resolve GitHub FAQ: "No. Source code is streamed from GitHub at runtime only and is not persisted or mirrored" (exception: small snippets). Git on Cloud: storage is "Resolve-managed persistent storage"; the Git on Cloud page does not say whether clones persist. (R: resolve-03 §6.8, §5.1, §19.1 #5)
- **C-GIT-2 Git on Satellite refresh cadence.** "Typically every few minutes depending on your org scrape cadence"; no interval given. (R: resolve-03 §5.8, §19.2)
- **C-GIT-3 Replica sharing of the Git volume.** The PVC example uses `ReadWriteOnce` with StatefulSet `replicas` above 1; how replicas share `gitVolume` is not explained. (R: resolve-03 §19.2)
- **C-TRV-C1 GitHub: can Traversal merge PRs?** The opening-PR section says Traversal "doesn't merge pull requests"; the Access-level section says with the GitHub App (Recommended) and Read and write it can comment on, request changes to, and merge PRs. Both statements are on one page. The action table in traversal-01 §4.4 says "Merge a PR" is Ask first. (T: traversal-04 §4.1, §10.1; traversal-01 §4.4)
- **C-TRV-C2 GitHub: read-only default versus write permission.** The GitHub App (Recommended) requests write on Contents and Pull requests at install, whether or not PR opening is enabled. The PAT option uses classic `repo`, which "includes write access". (T: traversal-04 §10.1)
- **C-TRV-C3 Scoping model differs.** GitHub Repositories or Organization "narrow[s] GitHub access in Traversal"; GitLab Project IDs and Group ID "don't restrict the token or on-demand reads". (T: traversal-04 §10.1)
- **C-TRV-C4 Azure DevOps reads.** The Azure Resource Manager page says Azure DevOps covers "source control, pipelines"; the Azure DevOps page lists only projects, repositories, PRs and code as read data, while requesting Build (Read) and Work Items (Read). (T: traversal-04 §10.1, §3.2.2)
- **C-TRV-C5 ServiceNow POST.** The only non-GET call is a POST to the Batch API that "creates and modifies no records"; security reviews may flag the method. (T: traversal-04 §10.1)
- **C-TRV-C6 MCP read-only default.** For an MCP server, read-only status depends on the server; the only documented control is the Blocked tools list. (T: traversal-04 §10.1)
- **C-TRV-C7 Jira and Confluence Data Center tokens.** Jira DC: personal access token, bearer and SSO-only not supported. Confluence DC: personal access token (bearer) from 7.9. (T: traversal-04 §10.1)
- **C-TRV-C8 AWS policy read-only status.** CloudWatch is read-only (CloudWatch actions only); AWS Account is "predominantly investigative, but it is not exclusively read-only". (T: traversal-04 §10.1, §3.1.3)
- **C-TRV-C9 Azure Monitor and Azure Resource Manager pages.** The two files are identical except for the H1 and describe one integration. (T: traversal-04 §10.1)
- **C-TRV-C10 Navigation names.** ClickHouse uses **Company Knowledge > Integrations**; others use **Integrations**. (T: traversal-04 §10.1)

### C.4 Write permissions and approvals

- **C-WR-1 Default write policy per action.** Traversal integration pages say the default for every write action is "not stated" and point to the actions page; the actions page (traversal-01 §4.4) gives a table of defaults. Resolve: Linear and Notion write tools off by default; Atlassian view-only default; Glean not stated; the Resolve Actions page says new write tools start at Needs approval; the permission-type table says write tools can be Blocked, Needs approval or Always allow with no default stated per integration. (T: traversal-04 §0.2, §10.2; traversal-01 §4.4; R: resolve-04 §0.5, §7 #12; resolve-05 §4; resolve-02 §1.3) (Item referenced as C-TRV-5 in A.1.3.5.)
- **C-TRV-5 Default action policy.** Same as C-WR-1; kept as the Traversal cross-reference used in A.1.3.5.
- **C-WR-2 Access level default.** The Access level control appears on GitHub, Grafana, Linear, PagerDuty and ServiceNow; the default is stated only for PagerDuty and ServiceNow (Read only). (T: traversal-04 §0.2, §10.2)
- **C-WR-3 Approval expiry.** Traversal: one hour. Resolve: no expiry stated for approvals. (T: traversal-01 §4.5; R: resolve-02 §1.8)
- **C-WR-4 Audit and activity retention.** Resolve Audit Logs API: 30 days. Traversal Activity filter: date range up to 90 days. Resolve Action History retention: not stated. (R: resolve-02 §15 #27; T: traversal-01 §4.7)
- **C-WR-5 Traversal PagerDuty write rule.** Traversal: PagerDuty actions need a person behind them and are proposed for approval even under Always allow. Resolve: no equivalent rule stated. (T: traversal-01 §4.4)
- **C-WR-6 Team-level versus org-level restriction.** Resolve team override "Disable the integration for a team" removes access; Traversal restricts by user, group or service account. Not the same unit; no conflict.
- **C-PD-1 PagerDuty key permission.** Changelog [36]: "A single read-only API key is needed to connect." T4: read-only by default; write needs a Full access key and Read and write. (T: traversal-02 changelog [36]; traversal-04 §5.1)

### C.5 Chat, identity and roles

- **C-SLK-1 Traversal Slack scope list.** Traversal-01 §8.10 lists 23 tokens including `pins:write`. Traversal-03 §8.5 groups scopes without `pins:write` (pins:read only). (T: traversal-01 §8.10; traversal-03 §8.5)
- **C-TMS-1 Teams asker visibility versus channel following.** Resolve reads a channel only when the asker is a member or asked from it; `ChannelMessage.Read.Group` lets Resolve follow an incident channel without a mention; how these combine is unclear. (R: resolve-02 §15 #28)
- **C-SLK-2 Asker visibility per platform.** The Resolve Slack page imposes no asker restriction on reads; the Teams page does. The rule is per platform. (R: resolve-02 §15 #29)
- **C-TMS-2 Teams delivery.** Traversal delivers only @mentions unless `ChannelMessage.Read.Group` and `ChatMessage.Read.Chat` are consented; usually an older package or unaccepted update. (T: traversal-04 §8.2)
- **C-TRV-C11 Teams and Slack channel-join matching.** Slack matches on name, topic or description; Teams matches name or description only. Whether public-only auto-deploy applies to Teams is not stated. (T: traversal-01 §11 C6, C8)
- **C-TRV-C12 Admin-only trigger management.** Slack: only org admins can register, view or delete triggers; Teams: not stated. (T: traversal-01 §11 C7)
- **C-ID-1 SSO protocol.** Security FAQ: "SAML and OIDC-based SSO"; all Resolve SSO setup pages are SAML 2.0. (R: resolve-02 §15 #4)
- **C-ID-2 Azure SSO email claim.** SAML page allows `user.userprincipalname` or `user.mail`; SCIM for Entra requires `mail` (UPN is refused or mismatched). (R: resolve-02 §15 #11)
- **C-ID-3 Team membership with linked groups.** Team-group page: while linked, members cannot be added or removed by hand. Teams API: `groupBindings` and `additionalMembers` can be used together. (R: resolve-02 §15 #1)
- **C-ID-4 Team-group source list.** Teams API: groups from SCIM, PagerDuty, Grafana IRM, Rootly, Datadog and incident.io. Team-group page: four sources. (R: resolve-02 §15 #3)
- **C-ID-5 Integration Access Logs versus Audit Logs API.** The audit page has three kinds of logs on one stream; FAQ 2 says integration access logs are only available from the Satellite. (R: resolve-02 §15 #5)
- **C-ID-6 Entra sync timing.** Entra sends group changes about every 40 minutes per the team-group page; the directory-sync page gives no interval; the 40-minute figure has no cited source. (R: resolve-02 §15 #26)
- **C-ID-7 Just-in-time provisioning.** SSO page: "Users are provisioned automatically the first time they log in" (no condition); enforcement ends JIT for people outside the directory. (R: resolve-02 §15 #17)
- **C-ID-8 Sign-in methods.** Traversal deployment pages say users sign in with SSO only; the authentication page says SSO, Google sign-in and email magic links with the admin choosing. (T: traversal-03 §10 C8)
- **C-TRV-C13 Roles naming.** Settings navigation: "Settings → User Management" (auth page) versus "Settings → Account management" (roles page). Service-account roles: Org admin or Org member (roles page) versus Admin or Member (service-accounts page). Admin-level listing of sessions requires contacting Traversal. (T: traversal-03 §10 C1, C2, C4)
- **C-TRV-C14 Default Traversal service accounts.** Integration-access page: **Traversal Workers** and **Traversal Chat**. Service-accounts page: **Traversal Automation** (Admin, cannot be disabled or deleted). Neither page mentions the other's account name. (T: traversal-03 §10 C3)
- **C-TRV-C15 Knowledge Bank role conflict.** Roles table: View and manage Knowledge Bank is Org admin only; Service-accounts page: Member can manage knowledge files through the Knowledge Files API. (T: traversal-03 §10 C15)
- **C-TRV-C16 Identity redirect host.** Auth page uses `https://dev-ppocc0m78uclwopp.us.auth0.com/login/callback` (a `dev-` tenant) for every IdP; production callback host is not given. Treat as unconfirmed. (T: traversal-03 §10 C10)
- **C-TRV-C17 Roles at sign-in.** Auth page lists Org admin, Org member and Setup-only; roles page lists four roles including Read-only member. (T: traversal-03 §10 C9)

### C.6 Observability, paging and other integrations

- **C-DD-1 Datadog Satellite and cloud.** Datadog connects by API key without a Satellite (R: resolve-05 §7.2, §7.4); Satellite Datadog is also documented (R: resolve-04 §1.1.1). Both modes are valid; no conflict; listed for the record.
- **C-SPL-1 Splunk Observability logs.** The intro says the connection ingests logs; no log tool is listed. (R: resolve-04 §1.1.3, §7 #6)
- **C-SPL-2 Splunk Observability Service Map.** Cloud steps include Service Map; the Satellite block does not. Datadog Satellite includes `serviceMapEnabled`. (R: resolve-04 §7 #7)
- **C-DYN-1 Dynatrace alert rules.** "What Resolve Ingests" lists alert rules; the Read tools table lists only problems. (R: resolve-04 §1.1.5, §7 #8)
- **C-CHR-1 Chronosphere site format.** UI example `https://myorg.chronosphere.io`; Satellite example `<yourcompany.chronosphere.io>` with no scheme. (R: resolve-04 §7 #11)
- **C-VICT-1 Helm chart labels.** VictoriaLogs Enterprise example lacks `secretName`. (R: resolve-04 §7 #1)
- **C-GCP-1 GCP permissions.** `resolve-05` §7.7 gives only `roles/logging.viewer` ("No write permissions are required"); `resolve-03` §9.2 also requires `roles/monitoring.viewer` for metrics, alerts and dashboards. (R: resolve-05 §7.7; resolve-03 §9.2)
- **C-GCP-2 Stored credential for GCP.** resolve-05 §7.7: the private key JSON "is stored securely within your Resolve AI integration configuration" for the SA key; resolve-03 §9.2 WIF: "Resolve stores only the federation config JSON and the project ID." Both are correct for different options; listed for the record.
- **C-GCP-3 GCP projectId.** The reference schema says `projectId` is required when `workloadIdentityConfigJson` is used or when `resourceNames` has no `projects/PROJECT_ID` entry (resolve-01 §12.2); resolve-03 §9.2 requires `projectId` for WIF Satellite configs. No conflict.
- **C-HNY-1 Honeycomb.** The Traversal Knowledge Bank page lists Honeycomb as a logs and traces source; the Traversal integrations list does not include Honeycomb. (T: traversal-01 §1.2.3; traversal-01 §11 C2)
- **C-CLK-1 ClickHouse on the Traversal site.** The Traversal site labels ClickHouse "Coming soon"; the Traversal integration page and changelog [6] (2026-12-02) describe it as shipped. (T: traversal-05 §6.4; traversal-02 changelog [6])
- **C-TRV-C18 Azure Monitor on the Traversal site.** Labelled "Coming soon" on the site; the integration page and changelog [24] (2026-10-14) describe it as shipped. (T: traversal-05 §6.4; traversal-02 changelog [24])
- **C-SRC-1 Google Cloud on the Traversal site.** Labelled "Coming soon"; no Traversal GCP integration page in the research. (T: traversal-05 §6.4)
- **C-SRC-3 Integration counts (Resolve).** Site and blog say "60+ integrations"; the library shows 62 printed entries including `custom-tool` and says the list may be partial; the Standard plan caps at 5 integrations. The 60+ set is not enumerated. (R: resolve-05 §7.1, §5.6; resolve-06 §7; resolve-06 unknowns)
- **C-SRC-4 Integration counts (Traversal).** Page counts shown (All 32; Telemetry 18; Developer Tools 4; Productivity 9; Custom 1; VIA MCP 1; Coming Soon 1) do not reconcile with the listed cards. The integration pages list 35 named integrations plus MCP servers (19 telemetry, 6 developer, 10 productivity). (T: traversal-05 §6.1; traversal-01 §1.2.3)
- **C-SRC-5 Traversal Connector and Resolve Satellite wording.** The Resolve pages say "Satellite is for systems reachable only from inside the customer network"; the Traversal pages say the Connector is required only for private endpoints and "not mentioned" for several pages. Not conflicting; the Traversal Connector requirement is unknown for 13 integrations.
- **C-SRC-6 Telemetry port for Traversal Connector.** Port 443 from 0.11.0; 4317 for earlier or OTLP/gRPC configured connectors. (T: traversal-03 §5.2; traversal-02 changelog [5]) Version-gated, not conflicting.
- **C-TRV-C19 Telemetry host naming.** Architecture: `telemetry.<deployment_name>.traversal.com`; install commands `telemetry.<base-domain>`; egress lists `telemetry.traversal.com`. (T: traversal-03 §10 C5)
- **C-TRV-C20 Processor port 8443.** Processor config is fetched from `ingest.<baseDomain>:8443`; the egress lists do not mention 8443. (T: traversal-03 §10 C6)
- **C-TRV-C21 Connector health port exposure.** The architecture says the only listening port is the internal health endpoint; the Docker example publishes `8080:8080` to the host. (T: traversal-03 §10 C14)
- **C-TRV-C22 Processor key names.** `certB64`/`keyB64` versus `certBase64`/`keyBase64` (both appear). (T: traversal-03 §10 C13)
- **C-TRV-C23 Traversal BYOC web app.** The BYOC page says web app and authentication are handled outside the BYOC deployment; the PrivateLink page exposes an `app` endpoint service. (T: traversal-03 §10 C7)
- **C-TRV-C24 Traversal BYOC VPC sizing wording.** "Dedicated `/20` Class A CIDR block": `/20` is not Class A. (T: traversal-03 §10 C12)
- **C-TRV-C25 Traversal Responsibility matrix.** Single-tenant and BYOC pages have empty owner cells. (T: traversal-03 §10 C11)
- **C-TRV-C26 Traversal Connector Helm chart versions.** Chart 0.10 requires `pipes.*` values; chart 0.10.3 requires connector image 0.10.3; the version the app shows must match `image.tag`. (T: traversal-03 §2.3, §2.11.3) Version-gated; not conflicting.

### C.7 Unknowns

- Resolve default write policy for each write tool of each integration (C-WR-1).
- Resolve approval expiry and Action History retention (C-WR-3, C-WR-4).
- Resolve rate limits for integration APIs and webhooks: no numeric limit in any integration page (resolve-04 §8; resolve-01 §Gaps).
- Resolve "60+ integrations" membership (C-SRC-3).
- Resolve integration plan tiers beyond Standard and Enterprise (resolve-05 §5.6 notes the matrix is inferred from flat text).
- Traversal per-integration default action policy beyond the actions table (C-TRV-5).
- Traversal integration plan tiers and quotas (no document in the research).
- Traversal MCP server tool list beyond the names in traversal-01 §10.5 (T: traversal-01 §10).
- Traversal Connector rate limits and "Connector: not mentioned" for 13 integrations (traversal-04 §0.3).
- Traversal Slack and Teams bot OAuth scopes complete list (C-SLK-1; traversal-04 §8.1 and §8.2 give no list).
- Traversal Teams Graph permissions full list (T: traversal-03 §8.6 refers to an external page not in the research).
- Traversal Connector and Processor release-level behaviours for 0.10–0.12 (T: traversal-03 §2.5 gives the values; the upgrade-compatibility table is partial).
- Resolve Satellite rate limits and replica behaviour for `gitVolume` (C-GIT-3).
- Resolve and Traversal GHE checkout frequency (C-GIT-2).
- Resolve Glean default write state: not stated (resolve-04 §6.2).
- Resolve Notion and Linear per-action default: off by default (both products). (R: resolve-04 §5.3, §6.1)
- Resolve chat-level feedback retention: not stated (resolve-05 §4). Not an integration item; omitted.
- Resolve Integration Access Logs retention: "not retained by Resolve" (resolve-02 §2.6) and retention in customer systems is not stated.
- Traversal SCIM endpoint, mapping and deprovisioning (T: traversal-03 §7.6).
- Traversal Splunk Cloud allowlist addresses (not in the research: T: traversal-04 §10.2).
- Traversal Teams data privacy page (not in the research; T: traversal-04 §10.2).
- Traversal integration-level SSO group mapping details beyond the claim names (T: traversal-03 §7.4.4).
- Traversal Azure DevOps pipeline and work-item reads (C-TRV-C4).
- Traversal AWS Account managed policy contents (`AIDevOpsAgentAccessPolicy`) (T: traversal-04 §3.1.1; not in the research).
- Resolve Datadog service map default (resolve-04 §1.1.1: not stated).
- Resolve Athena S3 source bucket read permission (resolve-03 §8.5).
- Resolve Temporal `apiKey` storage location (C-SAT-8).
- Resolve MCP `oauth` `authMethod` in Helm enum: not in the enum (UI only) (resolve-03 §15.4).
- Resolve Azure Satellite Secret mount directory (resolve-03 §19.2).
- Resolve GCP `resourceNames` format beyond examples (resolve-03 §19.2).

---

## Part D — Functional requirements

Each requirement is atomic and testable. Tags: `[R]` Resolve, `[T]` Traversal, `[R,T]` both.

### D.1 Framework: connections, deployment and secrets

REQ-INT-001 A Resolve integration connection shall accept a name, an optional list of environments (blank means all), and credentials, and shall be saved before its health check runs. [R]

REQ-INT-002 A Resolve integration shall show a health check result after save, and the Integrations page shall show the status of every connection. [R]

REQ-INT-003 A Traversal integration tile shall show counts of connected and "needs attention" connections and shall open each connection's health check on click. [T]

REQ-INT-004 A Traversal integration connection shall be verified when credentials are saved, and failed credentials shall be rolled back. [T]

REQ-INT-005 A test query shall be runnable against a connected Traversal integration from settings. [T]

REQ-INT-006 Integration credentials shall never be passed to the agent or to a model; the agent shall receive only tool results. [R]

REQ-INT-007 A Resolve Satellite shall keep integration credentials inside the customer network and shall never transmit raw credential values to Resolve SaaS. [R]

REQ-INT-008 A Resolve Satellite shall open an encrypted HTTP/2 streaming connection to Resolve SaaS and shall authenticate every request with the ingest token. [R]

REQ-INT-009 A Resolve Satellite shall use the static Resolve egress block `18.97.138.16/29` where the customer's proxy does not support long-lived HTTP/2 streaming. [R]

REQ-INT-010 Each Satellite integration shall be declared under `integrations:` with `type`, `create`, `secretName` or `secret`, and `connection`. [R]

REQ-INT-011 A Satellite integration shall not set both `secret` and `secretName`; a configuration that sets neither shall make no secrets available at runtime. [R]

REQ-INT-012 The Satellite shall mount each Secret key as a file and shall merge the mounted values into the connection as top-level properties. [R]

REQ-INT-013 A Satellite deployment shall require the ingest token, `clusterName` and `environment`, and `environment` shall match the environment name on each connected integration exactly. [R]

REQ-INT-014 `configOverride` shall default to false; when it is false, integration changes shall be possible only through Helm. [R]

REQ-INT-015 When `configOverride` is true, the Resolve UI shall allow editing of integration settings and the product shall mark this setting as not recommended for production. [R]

REQ-INT-016 The Satellite shall reject an HTTP request to a domain not matched by `domainAllowList` before executing it, and shall allow all domains when the list is empty. [R]

REQ-INT-017 With `enableAuditLogging` true, every HTTP request to an external integration shall be logged with method, URL, body, status code, integration key and outcome, tagged `"audit": true`. [R]

REQ-INT-018 Audit records from the Satellite shall never contain authentication secrets or tokens from request headers. [R]

REQ-INT-019 The Satellite shall mask values at `redactionConfig.targetJsonPaths` before transmission when `redactionConfig.enabled` is true. [R]

REQ-INT-020 The Satellite shall accept per-integration TLS material as raw PEM or as file paths for the CA, client certificate and client key. [R]

REQ-INT-021 The Satellite shall support running as user 1000 with privilege escalation disabled and all capabilities dropped when the recommended security context is applied. [R]

REQ-INT-022 The Satellite shall declare its requirement as 1 CPU, 8 GB memory and 1 GB base storage. [R]

REQ-INT-023 A Satellite integration with `integrationScopes` entry `enabled: false` for a team shall prevent that team from using the integration, while the UI shall lock those controls. [R]

REQ-INT-024 The Satellite shall emit Integration Access Logs as structured JSON with `audit: true` on stdout or stderr, and additionally to OTLP when `OTLP_LOGGING` or `OTLP_AND_CONSOLE_LOGGING` is set to `"true"` and a receiver URL is set. [R]

REQ-INT-025 A Traversal Connector shall open an outbound mTLS tunnel to the Edge Controller and shall accept no inbound external traffic other than its internal health endpoint. [T]

REQ-INT-026 A Connector client key shall be generated on the customer's machine as an NIST P-256 key, and the platform shall accept only a CSR with an empty subject, exactly one SAN URI and no RSA key. [T]

REQ-INT-027 A Connector certificate shall be valid for one year, and a connector shall hold at most two active certificates at a time. [T]

REQ-INT-028 A Connector shall report one of the statuses Waiting for connection, Online or Offline. [T]

REQ-INT-029 The Connector health page shall show active tunnels, requests in the last hour and the percentage of successful requests. [T]

REQ-INT-030 The Connector shall refuse to start if the redaction rules file is missing, invalid or unreadable at start-up. [T]

REQ-INT-031 The Connector shall exit after three consecutive failed reloads of the redaction rules file. [T]

REQ-INT-032 The Connector shall validate upstream TLS certificates unless `UPSTREAM_TLS_VERIFY` is set to false, and shall accept a private CA through `upstreamTLS` settings. [T]

REQ-INT-033 A stopping Connector shall stop accepting new pipes, wait only for in-flight requests, and finish within `terminationGracePeriodSeconds` minus 15 seconds. [T]

REQ-INT-034 The Connector shall export its own telemetry to HTTPS OTLP endpoints and shall exit at start-up if an endpoint is unset or invalid, unless telemetry is disabled or the environment level is development. [T]

REQ-INT-035 The Traversal Processor shall accept Splunk HEC batches of up to 10,000 events and shall return 200, 400, 413 or 503 with the documented result codes. [T]

REQ-INT-036 A Traversal Processor HEC endpoint shall not validate sender tokens, so the ingest port shall be restricted by network controls. [T]

REQ-INT-037 A Traversal Processor SQS adapter shall poll the queue from inside the cluster and shall require SQS receive, delete, attribute and visibility permissions. [T]

REQ-INT-038 A Traversal Connector shall be required for any Kubernetes integration, and each Kubernetes integration shall be bound to one cluster. [T]

REQ-INT-039 Traversal shall restrict Connector egress to destinations configured by org admins and shall route redirects only to allowed destinations. [T]

REQ-INT-040 A Traversal Connector shall not store, cache or log request or response data, except responses buffered in memory for redaction. [T]

### D.2 Access levels, approvals and actions

REQ-INT-041 Each Resolve integration tool shall be classified as read or write, and read tools shall start as Always allow. [R]

REQ-INT-042 Each Resolve tool shall have one permission from Blocked, Needs approval or Always allow. [R]

REQ-INT-043 Resolve shall apply the most specific permission in the order Task override, team override, then organization default. [R]

REQ-INT-044 A non-admin Task override shall be able to make a tool less permissive than its inherited permission and not more permissive. [R]

REQ-INT-045 Resolve shall treat an MCP tool as a write tool unless it can confirm the tool only reads. [R]

REQ-INT-046 A newly classified write tool shall start at Needs approval. [R]

REQ-INT-047 Resolve shall never request an action on a tool whose permission is Blocked. [R]

REQ-INT-048 Each approval shall cover only the single action shown, and permissions shall be checked again at approval and again before execution. [R]

REQ-INT-049 An action with permission Always allow shall run under the shared integration credentials. [R]

REQ-INT-050 For a GitHub action run as the approver, the approver's user token shall be stored for at most 8 hours and no refresh token shall be kept. [R]

REQ-INT-051 If the approver has not connected GitHub, an approver-run action shall not run and shall never fall back to shared credentials. [R]

REQ-INT-052 Resolve shall record for each action the requester, the approver, the permission applied, the identity used (`shared` or `user`) and the outcome in Action History. [R]

REQ-INT-053 Resolve shall run an action only when the connection's credentials allow it (for example an active write role, a write-scoped token or `disableWrites` not true). [R]

REQ-INT-054 A Git connection with `disableWrites: true` shall reject every write tool. [R]

REQ-INT-055 A token-only Git connection with `disableWrites` omitted shall default to read-only. [R]

REQ-INT-056 Temporal write tools shall run only on connections that set `allowWrites: true` and only on namespaces listed on that connection. [R]

REQ-INT-057 AWS write tools shall run only when the write role's IAM policy and the connection's tool permissions both allow the command, and only in a region of the connection. [R]

REQ-INT-058 An AWS command that removes resources shall be governed by a separate tool permission from update commands. [R]

REQ-INT-059 LaunchDarkly write actions shall require per-action approval and shall not be settable to Always allow. [R]

REQ-INT-060 A LaunchDarkly write action shall change one flag in one environment. [R]

REQ-INT-061 In a LaunchDarkly environment that requires approvals, a write action shall file an approval request and shall change the flag only after approval in LaunchDarkly. [R]

REQ-INT-062 Traversal action policy shall be one of Blocked, Ask first or Always allow, and shall apply to the whole organization including Worker investigations. [T]

REQ-INT-063 Traversal shall propose an action for approval when the policy is Ask first, and shall expire an unapproved request after one hour. [T]

REQ-INT-064 A Traversal PagerDuty action requested by a Worker or service account shall require approval even when its policy is Always allow. [T]

REQ-INT-065 A Traversal service account shall not approve an action. [T]

REQ-INT-066 Only a person who can run investigations and can use the connection the action needs, including the requester, shall approve a Traversal action. [T]

REQ-INT-067 Traversal shall run an approved action exactly as proposed. [T]

REQ-INT-068 Traversal shall provide an Activity view of actions with time, integration, action, investigation, requester, approver and status, filterable by date range up to 90 days and exportable to CSV. [T]

REQ-INT-069 A Traversal connection shall expose write capability only when it has write access set to Read and write or a write-scoped credential, or when an MCP tool can change systems. [T]

REQ-INT-070 The Traversal GitHub PR feature shall push its change to a `traversal-ai/` branch and shall not merge pull requests. [T]

REQ-INT-071 Traversal shall run repository checkouts in an ephemeral sandbox, shall provide credentials only for the sandbox operation, and shall redact credentials from output. [T]

REQ-INT-072 Traversal shall reject customer repository writes from the code integrations. [T]

REQ-INT-073 Traversal Kubernetes investigations shall allow only the documented read-only kubectl operations and shall reject mutating, streaming, piped, redirected or chained commands. [T]

REQ-INT-074 Traversal Azure access shall use short-lived workload identity tokens and shall store no password, API key or secret. [T]

REQ-INT-075 The main AWS connection shall use a cross-account IAM role with an External ID and shall store no long-lived access keys. [R,T]

REQ-INT-076 A Traversal CloudWatch integration shall query only the regions configured on the connection. [T]

REQ-INT-077 A Resolve CloudWatch connection shall query only the log groups on its Log Group Allow List when the list is set. [R]

REQ-INT-078 Resolve Athena queries shall be limited to SELECT, SHOW, DESCRIBE and EXPLAIN, with a 60-second timeout, a 100 GB scan limit and a 1,000-row result cap. [R]

REQ-INT-079 A Traversal ClickHouse query shall be a single statement beginning with SELECT, WITH, SHOW, DESCRIBE, EXPLAIN or EXISTS, and shall be sent as an HTTP GET so that ClickHouse runs it in readonly mode. [T]

REQ-INT-080 The Traversal ClickHouse user shall hold SELECT grants only. [T]

REQ-INT-081 A Resolve Snowflake connection shall authenticate only with an RSA key pair. [R]

REQ-INT-082 A Resolve Snowflake connection shall require `username` to match the `LOGIN_NAME` of the user. [R]

REQ-INT-083 A Resolve Splunk Enterprise connection shall include the `mandatoryQueryFields` in every query it runs. [R]

REQ-INT-084 A Resolve Elasticsearch connection shall limit queries to the indices matched by `indexAllowList`. [R]

REQ-INT-085 A Resolve Kubernetes connection shall limit reads to the namespaces in `namespaceIncludeList` when the list is set. [R]

REQ-INT-086 A Resolve Honeycomb connection shall use a Configuration Key scoped to one environment; classic ingest keys shall not be accepted. [R]

### D.3 Health checks and status

REQ-INT-087 A Resolve Temporal integration shall pass its health check only when the Temporal CLI is available on the Satellite and the first configured namespace is reachable with the configured authentication. [R]

REQ-INT-088 A Resolve PagerDuty routing health check shall report when Resolve no longer takes the first page or when the vendor routing changed since setup. [R]

REQ-INT-089 A Traversal Slack integration shall pass its health check before the Slack tile is treated as connected. [T]

REQ-INT-090 A Traversal ClickHouse connection shall run `SELECT 1` as the configured user on save. [T]

REQ-INT-091 A Traversal ServiceNow connection test shall read the `incident` table. [T]

REQ-INT-092 A Traversal Confluence Cloud health check shall pass with the `search:confluence` scope alone. [T]

REQ-INT-093 A Traversal Dynatrace connection check shall test each credential provided and report pass or fail per surface. [T]

REQ-INT-094 A Resolve Splunk On-Call Primary On-Call setup shall verify API access and webhook signature. [R]

REQ-INT-095 A Resolve incident.io Primary On-Call setup shall report the last signed event time and whether the key has both on-call permissions. [R]

### D.4 Scoping, environments and datasets

REQ-INT-096 Resolve shall group data by environment and shall not link alerts, logs and dashboards whose environment names differ. [R]

REQ-INT-097 A Resolve GCP connection shall use `resourceNames` for log search and `projectId` for metrics, alerts, dashboards and BigQuery context. [R]

REQ-INT-098 A Resolve GCP `resourceNames` folder or organization entry shall cover all child log projects, including ones created later. [R]

REQ-INT-099 A Resolve Azure connection shall be scoped to a tenant with a list of subscriptions and optional resource groups and Log Analytics workspace IDs. [R,T]

REQ-INT-100 A Traversal Azure integration shall discover every subscription the identity can see and shall be one integration per identity. [T]

REQ-INT-101 A Traversal GitHub integration with a Repositories or Organization scope shall narrow the repositories Traversal can access. [T]

REQ-INT-102 A Traversal GitLab Project ID or Group ID setting shall not restrict the token's access; the access shall be controlled by the token. [T]

REQ-INT-103 A Traversal AWS Account and CloudWatch integration shall each be configured once per AWS account. [T]

REQ-INT-104 A Traversal Kubernetes integration shall be bound to one cluster. [T]

REQ-INT-105 A Traversal Mimir or Loki connection shall send the `X-Scope-OrgID` header on every request when an organization ID is set. [T]

REQ-INT-106 A Traversal Dynatrace Platform connection shall read no Grail table until a `storage:<table>:read` scope and `storage:buckets:read` are granted. [T]

REQ-INT-107 A Traversal Splunk connection shall use the management URL on port 8089 with no `/services/` path. [T]

### D.5 Setup, deployment and versions

REQ-INT-108 A Resolve Satellite on Kubernetes shall be installed with Helm from the `satellite-chart` OCI registry using an values file that holds `ingest.token` or `ingest.tokenSecretName`, `clusterName` and `environment`. [R]

REQ-INT-109 A Resolve Satellite upgrade shall use `helm upgrade` and rollback shall use `helm rollback`. [R]

REQ-INT-110 A Resolve Satellite StatefulSet and PVC templates shall require Satellite v1.1.0 or later. [R]

REQ-INT-111 Git write tools shall require Satellite v1.1.28 (run or cancel workflows), v1.1.48 (retry workflow, create branch) and v1.1.56 (PR and MR tools, revert). [R]

REQ-INT-112 Git commit signing on a Satellite shall require v1.1.68 or later. [R]

REQ-INT-113 Temporal Cloud, mTLS and write tools on a Satellite shall require v1.1.35, v1.1.36 and v1.1.52 or later respectively. [R]

REQ-INT-114 AWS write tools through the Satellite shall require v1.1.65 or later. [R]

REQ-INT-115 LogicMonitor LMv1 tokens on a Satellite shall require v1.1.59 or later; Cribl Search on a Satellite shall require v1.1.62 or later. [R]

REQ-INT-116 Traversal Connector chart 0.10 and later shall require the `pipes.*` capability trust values, and the Connector shall refuse to run without them. [T]

REQ-INT-117 A Traversal Connector shall send telemetry over HTTPS on port 443 from chart 0.11.0 and later; earlier versions may use gRPC on port 4317. [T]

REQ-INT-118 A Traversal Connector with `terminationGracePeriodSeconds` below 16 shall refuse to start. [T]

REQ-INT-119 A Traversal Processor SQS adapter shall require chart 0.5.0 or later and HEC shall require chart 0.8.2 or later. [T]

### D.6 Alert ingestion (webhooks and pulls)

REQ-INT-120 A Resolve generic Alert Webhook shall accept the ingest token as `Authorization: Bearer <token>` or as a `token` query parameter. [R]

REQ-INT-121 A Resolve Alert Webhook template shall produce JSON with required fields `id`, `time` (ISO 8601) and `action` (`fire`, `warn` or `resolve`). [R]

REQ-INT-122 A Resolve Alert Webhook health check shall report a missing required field or invalid JSON from the template. [R]

REQ-INT-123 A Resolve webhook setup shall display its endpoint and token in the instructions, and the instructions shall be completed before the dialog closes. [R]

REQ-INT-124 A Resolve Splunk alert shall be forwarded only when its Sharing is App or Global. [R]

REQ-INT-125 A Resolve Sentry alert rule shall send its notification through an internal integration with the Alert Rule Action enabled. [R]

REQ-INT-126 A Resolve incident channel auto-join webhook shall accept `channelId` and `channelType` in a JSON body with a bearer token shown once at creation. [R]

REQ-INT-127 A Resolve incident channel auto-join webhook shall return 409 when the Slack workspace has declined the `channels:join` scope. [R]

REQ-INT-128 A Resolve Dynatrace integration shall pull problems as alerts and shall not require a webhook. [R]

REQ-INT-129 A Traversal integration shall read alerts through the connected system's API and shall not expose an inbound alert webhook in the documented scope. [T]

REQ-INT-130 A Resolve CloudWatch alarm state transition shall be ingested as an alert when the AWS integration is connected. [R]

REQ-INT-131 A Resolve alert filter shall decide which alerts are auto-investigated, and a Slack alert channel shall decide where Resolve responds. [R]

REQ-INT-132 A Resolve alert that matches no filter, or whose filter has auto-investigation disabled, shall be investigable on demand with `@Resolve /rca`. [R]

### D.7 Primary On-Call and paging

REQ-INT-133 Resolve Primary On-Call shall route pages per alert filter with the values Handle pages, Investigate or Off, applied by Review and apply. [R]

REQ-INT-134 Taking Resolve off the pager shall remove only the routing rules and paths Resolve created, and shall keep the original escalation policy. [R]

REQ-INT-135 Every paging vendor setup shall require a dedicated user for Resolve, not a responder's account. [R]

REQ-INT-136 A Resolve paging route shall place Resolve as the first step of the escalation path, with a fallback that hands the page to the existing path after the fallback timeout. [R]

REQ-INT-137 A Resolve Datadog routing rule with support hours or an acknowledgement timeout shall not be routed to Resolve. [R]

REQ-INT-138 A Resolve Datadog monitor shall page exactly one Datadog On-Call team to be routed. [R]

REQ-INT-139 Resolve shall read routing configuration back after a change and report routing as verified. [R]

REQ-INT-140 A Resolve PagerDuty routing mode "Every page on a service" shall add Resolve as level 1 without changing the service's integration key. [R]

REQ-INT-141 A Resolve PagerDuty "Selected alerts" routing shall create one service, one escalation policy and one Event Orchestration rule per service and shall change only the monitoring tool's integration key. [R]

REQ-INT-142 Resolve shall not modify PagerDuty users, teams, schedules, billing or delete resources during Primary On-Call setup. [R]

REQ-INT-143 A Resolve PagerDuty write action shall require an API token and a Write From Email address. [R]

REQ-INT-144 A Resolve Splunk On-Call Primary On-Call setup shall require a full-access API key; a read-only key shall suffice for read-only use. [R]

REQ-INT-145 A Resolve incident.io Primary On-Call setup shall require the two on-call API key permissions. [R]

REQ-INT-146 A Resolve Rootly Primary On-Call setup shall require the On-Call role with the listed permissions, and shall offer manual setup when escalation policy writes are not permitted. [R]

REQ-INT-147 A Resolve Grafana IRM write action shall require an IRM API key; a service account token shall not be accepted for IRM actions. [R]

REQ-INT-148 Traversal PagerDuty integration shall write only when the key is Full access and the connection's access level is Read and write, and each change shall be attributed to the person whose email matches a PagerDuty user. [T]

### D.8 Chat and communication

REQ-INT-149 The Resolve Slack app shall request the 29 listed bot scopes and shall treat `channels:join` as optional and on by default. [R]

REQ-INT-150 A Resolve Slack channel set to Alert type shall match alert messages to alerts and reply with progress for alerts matching an auto-investigation filter. [R]

REQ-INT-151 A Resolve Slack channel set to Change event type shall read deploy and release notifications and shall not post on its own. [R]

REQ-INT-152 A Resolve Slack incident channel shall run a background investigation and, with Proactively share insights on, shall post evidence-backed findings. [R]

REQ-INT-153 Resolve shall reply to follow-up thread messages without a new mention in an incident channel with Proactively share insights on. [R]

REQ-INT-154 A Resolve Teams app shall read messages only in teams and group chats where the app is installed and only when the asker is a member or asked from that chat. [R]

REQ-INT-155 A Resolve Teams app shall require approval for every message deletion. [R]

REQ-INT-156 A Resolve Teams app shall read incident channel messages without a mention only when `ChannelMessage.Read.Group` is consented for the team. [R]

REQ-INT-157 A Traversal Teams app shall deliver only @mentions when `ChannelMessage.Read.Group` and `ChatMessage.Read.Chat` are not consented. [T]

REQ-INT-158 A Traversal Teams package shall be version 1.6.0 or later to include `ChannelMember.Read.Group`. [T]

REQ-INT-159 Traversal Slack write scopes shall not grant write access to connected systems. [T]

REQ-INT-160 A Traversal Slack installation shall be started by a signed-in user from the Traversal Slack tile and completed by a workspace administrator. [T]

REQ-INT-161 A Traversal Teams app with `DisabledForAllApps` RSC shall not be installable. [T]

REQ-INT-162 A Resolve Slack `/resolve list-channels` command shall list the alert channels monitored across the organization. [R]

### D.9 MCP client and server

REQ-INT-163 A Resolve MCP integration shall call `tools/list` on connect and periodically thereafter, and an empty or failed list shall mark the integration unhealthy. [R]

REQ-INT-164 A Resolve MCP integration tool call shall time out after 30,000 ms by default, with a maximum configurable value of 300,000 ms. [R]

REQ-INT-165 A Resolve MCP integration shall support the authentication methods token, oauth, oidc, custom and none, with token as the default. [R]

REQ-INT-166 A Resolve MCP integration in the Satellite shall reject a configuration with both `secret` and `secretName`. [R]

REQ-INT-167 A Resolve MCP integration shall accept provider-hosted servers only from the trusted allowlist, and self-hosted servers only through the Satellite. [R]

REQ-INT-168 A Traversal MCP Server integration shall allow at most 20 enabled tools across all connected MCP servers. [T]

REQ-INT-169 A Traversal MCP tool description shall be 500 characters or fewer and a tool without a description shall not be exposed to the agent. [T]

REQ-INT-170 A Traversal MCP Server integration shall exclude every tool named in its Blocked tools list. [T]

REQ-INT-171 A Traversal MCP Server integration shall fetch a fresh OAuth or client-credentials token when needed and shall store OAuth tokens encrypted. [T]

REQ-INT-172 A Traversal MCP OAuth endpoint shall use HTTPS for authorization and token endpoints. [T]

REQ-INT-173 The Resolve MCP server shall run as stateless Streamable HTTP at `/mcp/v2` and shall expose the eleven tools named in A.2.1. [R]

REQ-INT-174 A Traversal MCP `investigate` call shall run in lightning mode unless `mode` is `default`. [T]

REQ-INT-175 A Traversal MCP key shall work only with the MCP server and shall not authorize the REST API. [T]

REQ-INT-176 A Traversal MCP OAuth sign-in shall return 403 when sign-in is not enabled for the organization. [T]

REQ-INT-177 A Traversal MCP-triggered investigation shall count as Human-triggered when run with a user's credentials and Auto-triggered when run with a service account key. [T]

### D.10 Ticketing, knowledge and feature flags

REQ-INT-178 Resolve Linear write tools shall be off by default and shall be enabled per tool. [R]

REQ-INT-179 Resolve Notion write tools shall be off by default. [R]

REQ-INT-180 Resolve Atlassian MCP shall select view-only tools by default. [R]

REQ-INT-181 A Resolve Glean connection shall use a user-scoped Client API token with the scopes MCP, AGENTS, SEARCH, CHAT, ANSWERS, DOCUMENTS, TOOLS and ENTITIES. [R]

REQ-INT-182 A Resolve Backstage connection shall use a static token restricted to the catalog plugin. [R]

REQ-INT-183 A Traversal Notion connection shall read only the pages and databases shared with the integration. [T]

REQ-INT-184 A Traversal Jira Data Center connection shall authenticate with username and password only and shall use REST API v2. [T]

REQ-INT-185 A Traversal Jira Cloud attachment shall be read when it is an image, text, JSON or XML file of up to 512 KiB. [T]

REQ-INT-186 A Traversal ServiceNow connection shall read tables with GET requests; its batch endpoint shall send GET sub-requests only and shall create or modify no records. [T]

REQ-INT-187 A Resolve ServiceNow write action shall require the application user to have write access to incident work notes. [R]

REQ-INT-188 A Traversal ServiceNow write (incident create and update) shall require Read and write access, the `itil` role on the integration user and the `snc_read_only` role to be absent. [T]

REQ-INT-189 A Traversal Linear write shall require a personal API key with Write permission and Access level Read and write. [T]

REQ-INT-190 A Resolve LaunchDarkly connection shall use an API access token with the Reader role for reads, and Writer or a custom flag role for writes. [R]

REQ-INT-191 A Traversal Confluence Data Center bearer token shall require Data Center 7.9 or later. [T]

REQ-INT-192 A Traversal Sentry connection shall use only read scopes: event, project, releases, org, member, team and alerts. [R,T]

REQ-INT-193 A Traversal Sentry connection shall not use the DSN for reads. [T]

### D.11 Data stores and warehouses

REQ-INT-194 A Resolve Snowflake private key shall be supplied as the base64 body only, without BEGIN and END lines. [R]

REQ-INT-195 A Resolve Cribl Search connection shall use a Client ID and Client Secret created by an Owner or Admin, with Organization Permissions set to User where the plan allows. [R]

REQ-INT-196 A Resolve ClickHouse connection shall require a user with SELECT on the databases to query and shall run `SELECT 1` on save. [R,T]

REQ-INT-197 A Traversal MotherDuck connection shall use a Read Scaling access token, which enforces read-only queries. [T]

REQ-INT-198 A Resolve OpenSearch JWT connection shall require OpenSearch 2.11 or later. [R]

REQ-INT-199 A Resolve Elasticsearch Cloud connection shall use an encoded read-only API key with the role descriptor for cluster monitor and index read privileges. [R]

REQ-INT-200 A Traversal Elasticsearch Elastic Cloud connection shall use a user API key and not a cross-cluster key. [T]

REQ-INT-201 A Resolve LogicMonitor connection shall reject tokens from the built-in Administrator role. [R]

REQ-INT-202 A Resolve SolarWinds DPM connection shall use a token with the Read-Only (with samples) role to read query samples. [R]

REQ-INT-203 A Resolve Honeycomb connection shall create one connection per Honeycomb environment. [R]

### D.12 Observability credentials and scopes

REQ-INT-204 A Datadog connection shall require an API key and an application key and a site domain, and the application key shall include `metrics_read` and `timeseries_query` to return metric values. [R,T]

REQ-INT-205 A Traversal Datadog RUM query shall not retrieve Session Replay recordings. [T]

REQ-INT-206 A Resolve Datadog Primary On-Call setup shall require the App Key scopes `on_call_read`, `user_access_read`, `on_call_respond`, `on_call_write`, `workflows_read`, `workflows_write` and `monitors_write`, and Actions API Access. [R]

REQ-INT-207 A Resolve Splunk Observability connection shall use an Org Access Token with scope read_only and a Realm. [R]

REQ-INT-208 A Resolve Dynatrace connection shall use an Access Token and a Platform Token, and the Platform Token shall include `document:documents:read` and the `storage:*` read scopes needed. [R]

REQ-INT-209 A Traversal Dynatrace Classic connection shall include `metrics.read`, and a Platform OAuth client shall include `document:documents:read` to connect. [T]

REQ-INT-210 A Traversal Dynatrace Platform account URN shall have the `urn:dtaccount:` form. [T]

REQ-INT-211 A Traversal Grafana connection shall use a service account token with the Viewer role for reads and Editor for writes, and the URL shall be the base Grafana URL. [T]

REQ-INT-212 A Resolve Grafana write to alert thresholds shall require the `alert.provisioning:write` permission on Grafana v11 or later. [R]

REQ-INT-213 A Traversal Prometheus connection to Grafana Cloud shall use basic auth with the numeric instance ID and a `glc_` token with `metrics:read`; bearer shall not be used. [T]

REQ-INT-214 A Traversal AppDynamics connection shall use an OAuth API client with the two viewer roles, and its Client ID shall use the form `<apiClientName>@<accountName>`. [T]

REQ-INT-215 A Traversal Coralogix connection shall use a personal API key with the DataQuerying preset. [T]

REQ-INT-216 A Resolve Catchpoint connection shall use an API key and secret from Settings > API. [R]

REQ-INT-217 A Traversal ThousandEyes connection shall use an OAuth Bearer Token. [T]

REQ-INT-218 A Resolve Chronosphere connection shall use a service account API token, and the source recommends a read-only service account. [R]

REQ-INT-219 A Resolve Splunk Enterprise connection shall use a service account with the Power role and the `rest_access_server_endpoints` capability. [R]

REQ-INT-220 A Traversal Splunk token shall be created by a user whose role has `edit_tokens_own` or `edit_tokens_all` and shall be shown once. [T]

REQ-INT-221 A Resolve Sumo Logic connection shall use an Access ID and Access Key with Run Log Search, Run Metric Search and View Monitors. [R]

REQ-INT-222 A Resolve Kloudfuse connection shall store `username` and `password` in the Secret. [R]

REQ-INT-223 A Traversal Azure DevOps connection shall use a personal access token with the Code, Work Items, Build and Project and Team read scopes. [T]

REQ-INT-224 A Traversal GitLab connection shall use read_api and read_repository scopes and the Reporter role for project and group tokens. [R,T]

REQ-INT-225 A Resolve GitLab write (merge request creation) shall require the `api` scope and the Developer role on the connected projects or groups. [R,T]

REQ-INT-226 A Traversal GitHub connection by personal access token shall use the `repo` and `read:org` scopes. [T]

REQ-INT-227 A Resolve Git connection using a GitHub App shall request Contents and Pull requests read and write for PR proposals, and Actions read and write for workflow runs. [R]

REQ-INT-228 A Resolve Git connection using token auth shall accept only HTTPS repository URLs. [R]

REQ-INT-229 A Resolve Git commit signing shall stop before pushing when signing fails. [R]

REQ-INT-230 A Resolve Git on Satellite connection shall default to a 10 GiB `emptyDir` and shall recommend a persistent volume claim for production. [R]

REQ-INT-231 A Traversal GHE checkout shall be supported only when the GHE instance is at the hostname root with the API at `/api/v3`. [T]

REQ-INT-232 A Resolve Azure connection shall require the Monitoring Reader and Log Analytics Reader roles on each subscription, and Log Analytics Reader on the subscription that hosts the workspace. [R]

REQ-INT-233 A Traversal Azure connection shall require the Reader and Log Analytics Reader roles on each subscription, and Log Analytics Reader on the workspace's subscription. [T]

REQ-INT-234 Azure integrations shall support only Azure Commercial Cloud. [R,T]

REQ-INT-235 A Resolve Azure cloud connection shall store the client secret, and a Satellite Azure connection shall read it from the `clientSecret` key of a Kubernetes Secret. [R]

### D.13 Cloud and infrastructure

REQ-INT-236 A Resolve AWS connection shall require a read role with the four managed read policies and an External ID, and shall accept an optional write role with the same External ID. [R]

REQ-INT-237 A Resolve AWS connection shall state that no write permissions are required for the read role. [R]

REQ-INT-238 A Traversal AWS Account connection shall use a cross-account role with `sts:ExternalId` set to `traversal:<org id>`. [T]

REQ-INT-239 A Resolve CloudWatch Satellite connection shall store `accessKeyId` and `secretAccessKey` in a Secret, and the Satellite shall require v1.1.65 or later for write tools. [R]

REQ-INT-240 A Resolve AWS support action shall require a Business Support plan or higher. [R]

REQ-INT-241 A Resolve GCP service account connection shall require `roles/logging.viewer` on each log scope and `roles/monitoring.viewer` on the project for metrics. [R]

REQ-INT-242 A Resolve GCP Workload Identity Federation connection shall store the federation JSON as a string, not as a raw Secret file. [R]

REQ-INT-243 A Resolve GCP Satellite connection shall use the Kubernetes service account's projected token with audience `https://iam.googleapis.com/...` at `/var/run/secrets/resolve-gcp-wif/token`. [R]

REQ-INT-244 A Resolve GCP `cli.enabled` setting shall enable read-only gcloud commands only on a Satellite connection. [R]

REQ-INT-245 A Resolve Kubernetes Satellite ClusterRole shall grant only get, list and watch. [R,T]

REQ-INT-246 A Traversal Kubernetes connection shall use a ServiceAccount TokenRequest by default and a static bearer token only when TokenRequest is unsupported. [T]

REQ-INT-247 A Resolve AKS Satellite shall authenticate with a managed identity federated to the Satellite's service account, and shall store no Kubernetes token, client secret or certificate. [R]

REQ-INT-248 A Resolve Satellite on AKS shall use one Kubernetes integration per cluster with a unique user name per kubeconfig. [R]

REQ-INT-249 A Resolve Satellite on ECS shall require the ingest token in Secrets Manager, and its IAM execution role shall read only secrets under `resolve/satellite/*`. [R]

REQ-INT-250 A Resolve Satellite on ECS shall expose a `/live` health endpoint on port 13131 that returns HTTP 200 when healthy. [R]

REQ-INT-251 A Resolve Temporal connection shall run commands from the Satellite in every mode, including Temporal Cloud. [R]

REQ-INT-252 A Resolve Temporal API key and mTLS client certificate shall not both be set on the same connection. [R]

REQ-INT-253 A Resolve DNS Tap shall receive DNS logs on TCP port 4444 from CoreDNS. [R]

REQ-INT-254 A Traversal Azure Resource Manager integration shall create no credential in the customer's tenant. [T]

REQ-INT-255 A Traversal Connector-based Kubernetes integration shall require the Connector's network to reach the API endpoint and shall validate the API server certificate with the Connector's upstream trust. [T]

REQ-INT-256 A Traversal PrivateLink connection shall offer endpoint services `api`, `app`, `edge` and `ingest`. [T]

REQ-INT-257 Traversal egress IP lists shall not apply to single-tenant SaaS or BYOC deployments. [T]

### D.14 Identity, SSO, SCIM and access

REQ-INT-258 A Resolve SAML SSO connection shall use ACS `https://app0.resolve.ai/auth/saml/callback` and SP Entity ID `app0.resolve.ai`. [R]

REQ-INT-259 A Resolve SAML email claim shall map to the user's primary email address. [R,T]

REQ-INT-260 A Resolve user shall be provisioned just in time at first login unless sign-in enforcement is on. [R]

REQ-INT-261 Resolve SCIM shall accept only email domains configured on the connection, matched exactly. [R]

REQ-INT-262 Resolve SCIM `/Users` shall accept only the `userName eq` filter, and `/Groups` only `displayName eq` or `externalId eq`. [R]

REQ-INT-263 Resolve SCIM list responses shall return 100 items per page by default and at most 200. [R]

REQ-INT-264 A Resolve SCIM token rotation shall keep the old token valid for 24 hours, and revocation shall invalidate it immediately. [R]

REQ-INT-265 Resolve SCIM on Entra shall map `userName` to `mail`, and a user with an empty `mail` shall be refused. [R]

REQ-INT-266 A Resolve SCIM user deactivation shall freeze the account and end its sessions while keeping the record. [R]

REQ-INT-267 Resolve sign-in enforcement shall show removals, additions and unaffected people before enabling, and shall refuse confirmation when the comparison is stale. [R]

REQ-INT-268 Resolve sign-in enforcement shall not be enabled while sync health is not healthy or while enabling would remove every admin. [R]

REQ-INT-269 Linking a Resolve team to a group shall replace the team's members with the group's members and shall require a team admin or organization admin. [R]

REQ-INT-270 A Resolve team admin shall not link a group that would remove that admin's own Admin role. [R]

REQ-INT-271 The Resolve organization-wide team shall not be linkable to a group. [R]

REQ-INT-272 Resolve on-call group members shall be matched to Resolve users by case-insensitive email address. [R]

REQ-INT-273 A Traversal invite-only organization shall issue a one-time invite code that is consumed on first use. [T]

REQ-INT-274 A Traversal domain-based organization shall admit users with a registered email domain without an invite. [T]

REQ-INT-275 A Traversal SSO sign-in for Okta or Entra shall refuse users who are not assigned to the application. [T]

REQ-INT-276 A Traversal Entra sign-in shall require admin consent for the app registration. [T]

REQ-INT-277 Traversal browser sign-in shall use OIDC with PKCE, short-lived access tokens and HTTPS-only cookies. [T]

REQ-INT-278 A Traversal restricted connection shall be usable only by the selected users, groups and service accounts, and at least one must be selected. [T]

REQ-INT-279 A Traversal new connection shall default to Open access. [T]

REQ-INT-280 Only org admins shall change which users and service accounts may use a Traversal connection. [T]

REQ-INT-281 A Traversal Workers and auto-triggered investigations shall use a restricted connection only when the Traversal Workers and Traversal Chat service accounts are granted access. [T]

REQ-INT-282 A Traversal investigation shall leave out any connection the initiating user cannot use. [T]

REQ-INT-283 A Traversal service account shall be created and rotated by an org admin, and its activity shall be reviewable for seven days. [T]

REQ-INT-284 Resolve team overrides shall allow an admin to disable an integration for one team, after which no tool of that integration is usable by that team. [R]

REQ-INT-285 Resolve shall retain Audit Logs API records for 30 days. [R]

REQ-INT-286 A Resolve Action History proposal ID shall equal the `action_id` in the matching audit event. [R]

REQ-INT-287 A Traversal integration create, update and delete event shall record the integration's id, name, type and creator. [T]

REQ-INT-288 The Traversal event log API shall return at most 100 events per minute. [T]

### D.15 Limits and plans

REQ-INT-289 The Resolve Standard plan shall limit each organization to 5 integrations and 100 users; Enterprise and Custom plans shall have no such limit. [R]

REQ-INT-290 Resolve chat shall enforce 1 message per second and 5 per minute per user, 2 per second and 30 per minute per bot, and 500 per minute per organization. [R]

REQ-INT-291 Resolve triage investigations shall have separate budgets of 250 per hour and 750 per day, independent of deep investigations at 30 per hour and 100 per day. [R]

REQ-INT-292 Traversal usage limits for investigations shall be managed by org admins under Settings > Usage. [T]

REQ-INT-293 A Traversal Connector request body shall be capped at 32 MB by default and a covered response at 32 MB (and 256 MB decoded) by default. [T]

REQ-INT-294 A Traversal MCP connection shall allow a tool call timeout of 30,000 ms by default. [T]

REQ-INT-295 A Resolve Honeycomb Max Dependencies setting shall accept values from 1 to 64,000 with a default of 10,000. [R]

REQ-INT-296 A Resolve Athena workgroup shall define a default query result S3 location before queries run. [R]

### D.16 Chat-to-integration routing and identity of actions

REQ-INT-297 A Traversal chat-originated investigation shall use the identity of the person who sent the message. [T]

REQ-INT-298 A Traversal auto-triggered channel investigation shall use the Traversal Chat service account unless an admin has changed the default. [T]

REQ-INT-299 A Traversal investigation started through the API or MCP shall use the identity of the API key owner. [T]

REQ-INT-300 A Resolve Slack or Teams approval card shall show the exact change and the reason, and one click shall run the change. [R]

REQ-INT-301 A Traversal approval raised in Slack or Teams shall require the chat account to be confirmed as belonging to the approving user, and an unconfirmed account shall receive a link to approve in the web app. [T]

REQ-INT-302 Resolve and Traversal approval requests shall be visible to the requester and approver in their respective Activity or Action History views. [R,T]

---

Part D summary: 302 requirements (REQ-INT-001 to REQ-INT-302) across framework, access, health, scoping, setup, alerts, paging, chat, MCP, ticketing, data stores, observability, cloud, identity and limits.
