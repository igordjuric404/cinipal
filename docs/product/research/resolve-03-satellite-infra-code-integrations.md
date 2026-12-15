# Resolve AI: Satellite, infrastructure, code and integrations specification

Research group R3. Product: Resolve AI (docs at docs.resolve.ai, app at agent.resolve.ai).

## 0. Scope and conventions

- Input folder: `/tmp/cinipal-research/groups/R3`. All 20 files were read in full. Nothing was browsed.
- Every fact is followed by its source file in brackets, e.g. `[resolve-satellite.md]`.
- "Vendor claim" marks performance, cost and outcome statements made by the vendor.
- "UNCLEAR" marks a point the source does not settle. "CONFLICT" marks a contradiction between pages. Both are also collected in section 19.
- Values are copied exactly (keys, enum values, versions, ARNs-as-examples). Placeholders are kept as written, e.g. `<your cluster name>`.
- Sample IDs, ARNs and IP addresses that appear in the docs are reproduced as examples, not as product constants, unless the doc states them as constants.

### 0.1 Source index

| File | Page | What it covers |
|---|---|---|
| `resolve-satellite.md` | Resolve Satellite | Kubernetes Satellite: what it does, Helm install, upgrades, integrations pattern, security controls, FAQ (resources, data sources, IPs, load) |
| `satellite-on-aks.md` | Satellite on Azure AKS | Workload Identity install with kubelogin, per-cluster kubeconfig, RBAC ClusterRole |
| `satellite-on-ecs.md` | Satellite on AWS ECS | CloudFormation Fargate deployment, IAM, Secrets Manager, EFS, parameters |
| `dns-tap.md` | DNS Tap | CoreDNS dnstap forwarding for runtime dependency discovery (K8s, EKS, AKS) |
| `git.md` | Git | Overview: Cloud vs Satellite, auth types, tools, PAT creation, commit signing |
| `git-on-cloud.md` | Git on Cloud | Cloud Git connection setup for github, ghe and token auth |
| `git-on-satellite.md` | Git on Satellite | Kubernetes Satellite Git config, secrets, storage, write-tool versions, signing |
| `app-for-github.md` | App for GitHub | Resolve-managed app and BYO GitHub App: permissions, install, IDs, Satellite/SaaS steps |
| `aws.md` | AWS | Read/write IAM roles, tool classes, tool permissions, CloudWatch via Satellite |
| `aws-athena.md` | AWS Athena | Inline IAM policy, workgroup setup, safety guardrails |
| `gcp.md` | GCP | SA key, Workload Identity Federation from AWS, WIF from Satellite KSA |
| `azure.md` | Azure | App registration, roles, Resolve-UI vs Satellite connection |
| `kubernetes.md` | Kubernetes | Read tools for the K8s integration |
| `grafana-on-prem.md` | Grafana On-Prem | Service account token, Satellite config, alert webhook steps |
| `elasticsearch-on-prem.md` | Elasticsearch On-Prem | Read-only API key, Satellite config, read tools |
| `temporal.md` | Temporal | Cloud (API key), self-hosted, mTLS connection, read/write tools |
| `mcp-integrations.md` | MCP | Resolve as MCP client: transports, required JSON-RPC methods, auth methods, Satellite-hosted config |
| `integrations.md` | Integrations | Environment matching rule |
| `connect-an-integration.md` | Connect an Integration | Onboarding guide (Part 2 of 5) |
| `workflows-and-extensibility.md` | Workflows & Extensibility | Index page: Alert Webhooks, Temporal (no content) |

### 0.2 Pages linked but not in this folder

These are referenced by the R3 pages. Their content is NOT captured here.

- Secret Management, `secret-management.md` (referenced from `resolve-satellite.md`, `dns-tap.md`, `azure.md`, `elasticsearch-on-prem.md`, `grafana-on-prem.md`)
- Sensitive Data Redaction, `sensitive-data-redaction.md` (referenced from `resolve-satellite.md`)
- Reference Schema, `reference-schema.md` (referenced from `resolve-satellite.md`, `aws.md`; the full per-type schema is not in R3)
- Tool Permissions, `tool-permissions.md` (referenced from `git.md`, `app-for-github.md`, `aws.md`, `temporal.md`, `mcp-integrations.md`)
- Auto Investigations, `auto-investigations.md`, and Alert Investigation Modes, `alert-investigation-modes.md` (referenced from `aws.md`)
- Alert Webhooks, `alert-webhooks.md` (referenced from `workflows-and-extensibility.md`)
- Setup and Integrations reference, `setup-and-integrations` (referenced from `connect-an-integration.md`)
- Team Knowledge, Auto Investigations, Tuning Accuracy, Resolve Overview (guided tour links in `connect-an-integration.md`)
- Confluence and Notion knowledge integrations, Slack and MS Teams chat integrations (named only, in `connect-an-integration.md`)
- Vendor docs linked only: Helm chart and image tags on Docker Hub, GitHub and GitLab token docs, AWS managed policy docs, Azure built-in role docs, GCP WIF docs.

---

## 1. Resolve Satellite (Kubernetes)

### 1.1 What the Satellite is

- A lightweight agent that runs inside the customer's infrastructure. It proxies queries to observability systems and streams results back to Resolve through encrypted channels. Credentials stay behind the firewall. [resolve-satellite.md]
- It reads the Kubernetes API server in a read-only mode and builds a model of the cluster (pods, services, deployments, jobs and more across configured namespaces). [resolve-satellite.md]
- Dependency discovery: the Satellite uses DNS Tap to see service-to-service DNS queries, so dependency mapping needs no app instrumentation. [resolve-satellite.md, dns-tap.md]
- Scaling: a single Satellite is "sufficient for most deployments". Replicas do not coordinate. Resolve's backend load-balances across replicas. Multiple replicas give HA and allow rolling upgrades. [resolve-satellite.md]
- Scaling FAQ: "The satellite architecture supports horizontal scaling through multiple replicas." No numeric limits are given. [resolve-satellite.md]
- One Satellite can connect to multiple Kubernetes clusters if the kubeconfig is supplied within the secret value. For AKS, use the AKS guide instead (per-cluster short-lived Entra tokens, no Kubernetes token stored). [resolve-satellite.md]

### 1.2 Deployment options

| Deployment | Compute | Source file |
|---|---|---|
| Kubernetes (Helm chart `resolveaihq/satellite-chart`) | Any K8s cluster | `resolve-satellite.md` |
| Azure AKS with Microsoft Entra Workload ID | Satellite pod in one AKS host cluster | `satellite-on-aks.md` |
| AWS ECS Fargate (CloudFormation) | ECS Fargate service | `satellite-on-ecs.md` |
| CDK8s | Helm chart wrapped by a cdk8s `Helm` construct (alternative install method) | `resolve-satellite.md` |

Notes:
- "Satellite" is the same product across the three deployments. Each guide says the other two exist. [resolve-satellite.md, satellite-on-aks.md, satellite-on-ecs.md]
- Chart and image locations: Helm chart `hub.docker.com/r/resolveaihq/satellite-chart/tags`, image `hub.docker.com/r/resolveaihq/satellite/tags`. [resolve-satellite.md]
- Helm OCI reference: `oci://registry-1.docker.io/resolveaihq/satellite-chart`. [resolve-satellite.md]

### 1.3 Kubernetes install, step by step

Prerequisites: `kubectl` cluster access, Helm 3.x, admin access to ResolveAI to create ingest tokens. [resolve-satellite.md]

1. **Create ingest token.** Admin opens `https://agent.resolve.ai/admin/tokens` (UI path "Admin > Tokens"), clicks **Create Ingest Token**, names it (example `production-main-cluster`), clicks **Create ingest token**, and copies it immediately. [resolve-satellite.md]
2. **Configure the token.** Production: store the token in a Kubernetes Secret or an external secrets manager (AWS Secrets Manager, Azure Key Vault, HashiCorp Vault), per Secret Management. Dev only: inline `ingest.token` in the values file ("no additional security"). [resolve-satellite.md]
3. **Install the chart:**
   ```
   helm install resolve-satellite \
     oci://registry-1.docker.io/resolveaihq/satellite-chart \
     --values resolve-values.yaml
   ```
   [resolve-satellite.md]
4. **Label workaround.** If an admission controller rejects pods for missing labels, add `podLabels:` (map) to the values, e.g. `team: your-team-name`. [resolve-satellite.md]
5. **Check permissions.** `kubectl describe clusterrole resolve-satellite`. The Satellite uses a ClusterRole. [resolve-satellite.md]
6. **Verify.** In the UI, open Kubernetes Integrations (`https://agent.resolve.ai/integrations/kubernetes/connect`). [resolve-satellite.md]

Minimum values (Required Values list):

| Key | Required | Meaning |
|---|---|---|
| `ingest.token` | Yes (dev) / use secret in prod | Token from step 1 |
| `clusterName` | Yes | Global identifier, e.g. `prod-main` |
| `environment` | Yes | e.g. `production`, `staging`, `qa`. Must match exactly on each integration (e.g. Datadog) |

[resolve-satellite.md]

### 1.4 CDK8s install

- The CDK8s path generates manifests from code. "You cannot directly edit YAML files or run Helm commands when using CDK8s." [resolve-satellite.md]
- Example construct: `new Helm(chart, 'resolve-satellite', { chart: 'oci://registry-1.docker.io/resolveaihq/satellite-chart', namespace: 'resolve', createNamespace: true, releaseName: 'resolve-satellite', values: { ingest: { tokenSecretName: 'satellite-token' }, clusterName: 'prod-cluster', environment: 'production' } })`. [resolve-satellite.md]
- Note the CDK8s example uses `ingest.tokenSecretName` (a Secret reference), while the Helm install example uses `ingest.token`. [resolve-satellite.md]

### 1.5 Kubernetes ClusterRole (standard Satellite)

Described as a ClusterRole named `resolve-satellite`. Rules are given as categories, not as YAML:

| Category | Resources listed in `resolve-satellite.md` |
|---|---|
| Core Resources | ConfigMaps, Events, Namespaces, Nodes, Pods, Services |
| Workload Controllers | DaemonSets, Deployments, ReplicaSets, StatefulSets |
| CRDs | ArgoRollout, istioVirtualService, istioGateway |

- The FAQ says the Satellite also collects Jobs, PVCs and Events (see 1.6). Jobs and PVCs do not appear in the category list. CONFLICT (minor). [resolve-satellite.md]
- Exact verbs are not stated for the standard ClusterRole. The AKS ClusterRole (section 3.4) states verbs. [resolve-satellite.md, satellite-on-aks.md]

### 1.6 Data sources and collection cadence

Two primary sources: the Kubernetes API Server and DNS Tap. [resolve-satellite.md]

**Kubernetes API Server:**
- Collects from: Pods, Services, Deployments, Jobs, ConfigMaps, Events, Nodes, PVCs, CRDs. [resolve-satellite.md]
- Uses Watch API with caching and concurrency. [resolve-satellite.md]
- Namespace concurrency: 10 threads ("contact us to configure"). [resolve-satellite.md]
- CRDs: ingests popular CRDs (ArgoRollout, IstioVirtualService, IstioGateway). Custom CRDs need a contact with ResolveAI. [resolve-satellite.md]

**Collection interval: CONFLICT.** Three statements in the same file disagree:
- "Default interval: every 10 minutes (configurable)". [resolve-satellite.md, data-sources accordion]
- "Polling interval is 10 minutes (configurable)". [resolve-satellite.md, performance accordion]
- "Kubernetes API reads occur every **5 minutes by default**." [resolve-satellite.md, "How often" accordion]
- Changing the interval requires contacting ResolveAI: "you will need to get in touch with your ResolveAI contact to make this configuration change." [resolve-satellite.md]

**Performance numbers (vendor claim)** [resolve-satellite.md, "performance impact" accordion]:
- Assumed cluster size: Namespaces ~1000, Nodes 400, Pods 10,000.
- Polling interval 10 minutes (configurable).
- Each poll sharded, fetches about 1 to 2 MiB.
- Concurrency limit 10 (configurable), roughly ~25 requests per second.
- "There should not be any observable load or latency on your system."

**DNS Tap:** open-source DNS log monitoring, captures service-to-service DNS (e.g. from CoreDNS), enables automatic runtime dependency discovery, push model (no polling). [resolve-satellite.md]

**Read-only:** "No. It is read-only and leverages the Kubernetes watch cache." Answer to "Does the Satellite write to the Kubernetes API server?" [resolve-satellite.md]

### 1.7 Connectivity

- Protocol: bidirectional gRPC over HTTP/2.0 streaming to the Resolve server. Long-lived connections "spanning over 30 minutes". [resolve-satellite.md]
- "All communication between the Satellite and Resolve's backend is over HTTP/2.0 with encryption." Token authentication verifies every request. [resolve-satellite.md]
- Proxy: if the proxy supports long-lived HTTP/2.0 streaming, it works. Otherwise allowlist the static Resolve IP. [resolve-satellite.md]
- Allowlist CIDR: `18.97.138.16/29` (a /29 block of 8 IPs). [resolve-satellite.md]
- The Satellite makes HTTP requests to local on-prem integrations and to Kubernetes. [resolve-satellite.md]
- Outbound HTTPS is required from the host cluster to Resolve SaaS (AKS guide). [satellite-on-aks.md]

### 1.8 Resource requirements

| Resource | Value | Source |
|---|---|---|
| CPU | 1 core | `resolve-satellite.md` FAQ |
| Memory | 8 GB | `resolve-satellite.md` FAQ |
| Storage | 1 GB base, plus Git storage | `resolve-satellite.md` FAQ |

- "The satellite keeps most working data in memory. Storage is used for container images and temporary file sources, as well as code repositories cloned by the Git integration." [resolve-satellite.md]
- ECS defaults match: Cpu 1024 (1 vCPU), Memory 8192 MB. [satellite-on-ecs.md]

### 1.9 Integrations pattern (Satellite-managed)

- Every integration is declared under `integrations:` in `resolve-values.yaml`. Credentials live in Kubernetes Secrets. [resolve-satellite.md]
- Four-step pattern: create a K8s Secret with credentials; reference it in values; set connection parameters; `helm upgrade`. [resolve-satellite.md]
- Hot reload: "The Satellite automatically detects configuration changes through a built-in file watcher, no manual restarts required." CONFLICT: `mcp-integrations.md` says the K8s Secret and ConfigMap "are only re-mounted on pod restart", and `temporal.md` says to "restart the Resolve Satellite" after changes. See section 19.
- Secret mount path: "The Satellite mounts these secrets as files at `/etc/secrets/<secret-name>/`." (`resolve-satellite.md`). `mcp-integrations.md` and `satellite-on-aks.md` use `/etc/secrets/<integration-name>/` instead. UNCLEAR which key the directory uses. See section 19.
- Secrets must be referenced by `secretName` (existing Secret) or by an inline block (`secret:`, Helm creates the Secret). The MCP page says: "Do not use both `secret:` and `secretName:` for the same integration. If neither is provided, no secrets are available at runtime." [mcp-integrations.md]
- Each integration is an entry with `type`, `create: true`, `secretName` or `secret`, `connection`. Example keys: `integrations.<name>.type`, `.create`, `.secretName`, `.connection`. [resolve-satellite.md, several]
- Kubernetes integration is included by default (the chart creates an in-cluster `k8s` integration). If you define a `kubernetes` integration, the default is skipped. [resolve-satellite.md, satellite-on-aks.md]

**Integration scoping by team (`integrationScopes`):**
- Add `integrationScopes` as a sibling of `connection` (not inside it). Keys are Resolve team IDs (visible in `/teams/<teamId>`). Each entry supports `enabled: true` or `enabled: false`. [resolve-satellite.md]
- When configured: Helm manages per-team enable/disable. Teams set to `enabled: false` cannot use the integration. Teams set true, and teams not listed, are enabled by default. The UI locks those controls. Team-specific connection overrides remain editable and are preserved across Satellite re-registration. [resolve-satellite.md]
- To return control to the UI: remove the `integrationScopes` block and run `helm upgrade`. The UI then uses the last stored scoped settings as its starting point. [resolve-satellite.md]

**Example integration blocks (verbatim keys):**

| Integration | type | Keys under `connection` | Source |
|---|---|---|---|
| Kubernetes | `kubernetes` | `namespaceIncludeList` (comma-separated string, e.g. `"production,staging,monitoring"`), `enableAuditLogging`, `contextName`, `environment` (multi-cluster) | `resolve-satellite.md` |
| Prometheus | `prometheus` | `url`, `serviceMapEnabled` (build service map from traces) | `resolve-satellite.md` |
| Grafana (alerts) | `grafana` | `url`, `alertScrapingEnabled` (ingest Grafana AlertManager alerts) | `resolve-satellite.md` |
| Elasticsearch | `elasticsearch` | `url`, `indexAllowList` (list of index patterns, e.g. `application-logs-*`, `system-logs-*`) | `resolve-satellite.md` |
| Datadog | `datadog` | `site` (e.g. `datadoghq.com`), `redactionConfig.enabled`, `redactionConfig.targetJsonPaths` | `resolve-satellite.md` |
| Splunk | `splunk` | `url`; certificate keys at the integration level (see 1.10) | `resolve-satellite.md` |
| Grafana (on-prem, full) | `grafana` | `url`, `useGrafanaProxy: true`, `linksDomainOverride` (optional, separate URL for external links) | `grafana-on-prem.md` |
| Git | `git` | `authConfigs`, `disableWrites`, etc. (section 5) | `git-on-satellite.md` |
| CloudWatch | `cloudwatch` | `region`, `logGroupName` (optional) | `aws.md` |
| Azure | `azure` | `tenantId`, `clientId`, `subscriptionIds` (list), optional `resourceGroups`, `logAnalyticsWorkspaceIds` | `azure.md` |
| GCP | `gcp` | `projectId`, `cli.enabled`, `resourceNames`, `workloadIdentityConfigJson` | `gcp.md` |
| Temporal | `temporal` | `address`, `namespaces`, `apiKey`, `allowWrites`, `remoteConfigKey`, `tlsServerName` | `temporal.md` |
| MCP | `mcpIntegration` | `mcpServerUrl`, `authMethod`, `token`, `toolCallTimeoutMs`, `oidcAuthData`, `customAuthData` | `mcp-integrations.md` |

The Grafana alert-scraping example and the Grafana on-prem example are two different integration blocks for the same product, both named `grafana`. Use the one from the source of truth for each setup. [resolve-satellite.md, grafana-on-prem.md]

### 1.10 Security controls

**Encrypted communication:** HTTP/2.0 with encryption, token authentication on every request, 30+ minute connections. [resolve-satellite.md]

**Secret storage:**
- Integration credentials (API tokens, passwords) stay in Kubernetes Secrets or a secrets manager inside the cluster. Raw values never leave the infrastructure. [resolve-satellite.md]
- Production recommendation: K8s Secrets with etcd encryption at rest, or AWS Secrets Manager, HashiCorp Vault, Azure Key Vault. Rotate with secret updates, no downtime. [resolve-satellite.md]

**`configOverride`** (default `false`):
- `false` (default): all changes need Helm updates. Enforces GitOps. "No remote configuration tampering is possible."
- `true`: admins can edit integration settings in the Resolve web UI. The docs say this is for testing and development, "not recommended for production." [resolve-satellite.md]
- The second section says that when disabled, the edit-config option is not shown in the UI. [resolve-satellite.md]

**`domainAllowList`** (array of domain strings, wildcards like `*.example.com`):
- Validates every HTTP request URL before execution. Throws an error if the domain is not allowed.
- Empty or undefined list = all domains permitted (default).
- Applies to HTTP-based integrations. Example: `domainAllowList: [yourteam.grafana.com, "*.yourcompany.com"]` under a `grafanaOnPrem` `connection`. [resolve-satellite.md]

**Audit logging** (`connection.enableAuditLogging: true`):
- Records request method, URL, request body, response status code, integration key, success/failure for every HTTP request to external integrations.
- Every record tagged `"audit": true`.
- View: `kubectl logs statefulset/resolve-satellite --tail=100 | grep '"audit":true'`. Replicas: `kubectl logs resolve-satellite-1`, etc. [resolve-satellite.md]

**Sensitive data redaction** (`connection.redactionConfig`):
- `enabled: true` and `targetJsonPaths` (JSON paths). Values at those paths are masked before transmission.
- Example: `$.tags.user_email`, `$.attributes.customer_name` (Datadog). [resolve-satellite.md]
- Full guide: Sensitive Data Redaction (not in R3). [resolve-satellite.md]

**HTTPS certificates:**
- Keys: `httpAgentCertificate` (CA cert to verify the server), `httpAgentClientCert` (client cert for mTLS), `httpAgentClientKey` (client private key). Each can be raw content or a file path.
- File-path keys: `httpAgentCertificatePath`, `httpAgentClientCertPath`, `httpAgentClientKeyPath`. These sit at integration level, next to `secretDir` and `connection`, not inside `connection`.
- Splunk example: `secretDir: /etc/secrets/splunkIntegration`, `type: splunk`, `connection.url`, plus the three path keys. [resolve-satellite.md]

**Non-root (recommended):**
- Top-level `podSecurityContext`: `runAsNonRoot: true`, `runAsUser: 1000`, `runAsGroup: 1000`, `fsGroup: 1000`.
- Top-level `securityContext`: `allowPrivilegeEscalation: false`, `capabilities.drop: [ALL]`.
- `fsGroup` makes the Git volume readable by the non-root user. [resolve-satellite.md]

### 1.11 Helm values reference (keys named in the R3 Satellite pages)

| Key | Type or example | Notes | Source |
|---|---|---|---|
| `ingest.token` | string | Inline token (dev only) | `resolve-satellite.md` |
| `ingest.tokenSecretName` | string | Secret name holding the token | `resolve-satellite.md` (CDK8s), `satellite-on-aks.md` |
| `clusterName` | string | e.g. `prod-main` | `resolve-satellite.md` |
| `environment` | string | Must match integration environments exactly | `resolve-satellite.md`, `integrations.md` |
| `podLabels` | map | Admission-controller labels; AKS needs `azure.workload.identity/use: "true"` | `resolve-satellite.md`, `satellite-on-aks.md` |
| `serviceAccount.create` | bool | `true` in AKS example | `satellite-on-aks.md` |
| `serviceAccount.name` | string | Must match the federated credential subject | `satellite-on-aks.md` |
| `serviceAccount.annotations."azure.workload.identity/client-id"` | string | Managed identity client ID | `satellite-on-aks.md` |
| `customRbacRules` | list of `{apiGroups, resources, verbs}` | Adds rules. Example for `metrics.k8s.io` pods and nodes, verbs `get`, `list` (needs Metrics Server) | `resolve-satellite.md` |
| `integrations.<name>` | object | `type`, `create`, `secretName`, `secret`, `connection`, `integrationScopes` | `resolve-satellite.md`, `mcp-integrations.md` |
| `integrations.<name>.integrationScopes.<teamId>.enabled` | bool | Team enable state | `resolve-satellite.md` |
| `gitVolume.type` | `emptyDir` or `persistentVolumeClaim` | Git clone volume | `git-on-satellite.md` |
| `gitVolume.emptyDir.sizeLimit` | `10Gi` (default) | Ephemeral | `git-on-satellite.md` |
| `gitVolume.persistentVolumeClaim.spec.accessModes` | `ReadWriteOnce` (example) | | `git-on-satellite.md` |
| `gitVolume.persistentVolumeClaim.spec.resources.requests.storage` | `100Gi` (example) | | `git-on-satellite.md` |
| `dnstap.enabled` | bool | `true` to enable | `dns-tap.md` |
| `dnstap.staticIP` | IP | Satellite IP, example `172.20.0.42` | `dns-tap.md` |
| `podSecurityContext` | object | Top-level, see 1.10 | `resolve-satellite.md` |
| `securityContext` | object | Top-level, see 1.10 | `resolve-satellite.md` |
| `volumes` / `volumeMounts` | list | Top-level, used for projected KSA token (GCP) | `gcp.md` |
| `image.tag` | string | Set with `--set image.tag=<LatestImage>` in some guides | `grafana-on-prem.md`, `elasticsearch-on-prem.md` |
| `configOverride` | bool, default `false` | See 1.10 | `resolve-satellite.md` |
| `integrations.<name>.secretDir` | path | Used in Splunk example | `resolve-satellite.md` |

Kubernetes Secret key names the docs require (secret format):

| Secret key | Used by | Source |
|---|---|---|
| `kubeconfig.yaml` | Kubernetes integration with a kubeconfig | `resolve-satellite.md` FAQ |
| `kubeconfig` (inline) | AKS per-cluster integration (`secret.kubeconfig`) | `satellite-on-aks.md` |
| `token` | Grafana service account token, Elasticsearch API key (must be top-level key `token`) | `grafana-on-prem.md`, `elasticsearch-on-prem.md` |
| `clientSecret` | Azure app registration secret (Satellite) | `azure.md` |
| `accessKeyId`, `secretAccessKey` | CloudWatch via Satellite (static AWS keys) | `aws.md` |
| `apiKey`, `appKey` | Datadog (AWS Secrets Manager JSON form) | `satellite-on-ecs.md` |
| `commitSigningPrivateKey` | Git commit signing | `git-on-satellite.md` |
| `tokenAuthCredentials`, `gheAuthCredentials`, `trustedCertificateOverrides` | Git | `git-on-satellite.md` |

### 1.12 Upgrades, rollback, versions

- Since Satellite v1.1.0 the Satellite uses StatefulSets (not Deployments) so PVC templates work. PVCs are disabled by default. Upgrading to v1.1.0+ needs no special handling. [resolve-satellite.md]
- Upgrade latest: `helm upgrade resolve-satellite oci://registry-1.docker.io/resolveaihq/satellite-chart --values resolve-values.yaml`. [resolve-satellite.md]
- Upgrade to a chart version: add `--version <chart-version>`. [resolve-satellite.md]
- Verify: `kubectl get pods -l app.kubernetes.io/name=satellite`; `kubectl describe pod resolve-satellite-0 | grep Image:`. [resolve-satellite.md]
- Rollback: `helm rollback resolve-satellite`. [resolve-satellite.md]
- Rolling upgrades: zero downtime claimed. [resolve-satellite.md]

Version gates named across the R3 pages (use as the minimum needed for each feature):

| Feature | Minimum Satellite version | Source |
|---|---|---|
| StatefulSet and PVC templates | v1.1.0 | `resolve-satellite.md` |
| Git write: run or cancel GitHub Actions runs | v1.1.28 | `git-on-satellite.md` |
| Git write: retry a workflow run, create a branch | v1.1.48 | `git-on-satellite.md` |
| Git write: pull or merge request tools, revert a commit | v1.1.56 | `git-on-satellite.md`, `app-for-github.md`, `git.md` |
| Git commit signing | v1.1.68 | `git-on-satellite.md`, `satellite-on-ecs.md` |
| Temporal (Cloud API key) | v1.1.35 | `temporal.md` |
| Temporal (mTLS) | v1.1.36 | `temporal.md` |
| Temporal write tools (`allowWrites`) | v1.1.52 | `temporal.md` |
| AWS write tools via Satellite | v1.1.65 | `aws.md` |

### 1.13 Troubleshooting and FAQ (Kubernetes Satellite)

- Use the Resolve UI page "Kubernetes Integrations" to verify connection. [resolve-satellite.md]
- Multi-cluster and AKS: see section 3.
- Custom proxy: see 1.7.
- Stated answers: "Does it work with our internal proxy?", "How do I handle PII data?" (points to Sensitive Data Redaction), "Can I configure ... multiple Kubernetes clusters?" (yes, one kubeconfig per secret value). [resolve-satellite.md]
- Health monitoring on the Satellite: no health port is given for the K8s Satellite. The ECS guide uses `:13131/live` (section 2.6). [satellite-on-ecs.md]

---

## 2. Satellite on AWS ECS Fargate

### 2.1 Architecture

- Compute: ECS Fargate (serverless containers). [satellite-on-ecs.md]
- Networking: runs in your VPC with configured subnets and security groups. [satellite-on-ecs.md]
- Storage: optional EFS volume for Git integration persistence. [satellite-on-ecs.md]
- Secrets: AWS Secrets Manager. [satellite-on-ecs.md]
- Logging: CloudWatch Logs. [satellite-on-ecs.md]
- Deploy with CloudFormation template `satellite.yaml`. [satellite-on-ecs.md]

### 2.2 Template download and version pinning

- Launch Stack (console): `https://console.aws.amazon.com/cloudformation/home#/stacks/create?stackName=resolve-satellite&templateURL=https://resolve-satellite-cloudformation.s3.us-east-2.amazonaws.com/releases/latest/satellite.yaml`. [satellite-on-ecs.md]
- CLI download: `https://resolve-satellite-cloudformation.s3.us-east-2.amazonaws.com/releases/latest/satellite.yaml`. [satellite-on-ecs.md]
- Pin a version by replacing `latest` with a version, e.g. `releases/v1.1.22/satellite.yaml`. [satellite-on-ecs.md]
- Launch Stack uses latest template version. [satellite-on-ecs.md]

### 2.3 Prerequisites: resources the template does NOT create

- Ingest token secret (Secrets Manager ARN).
- ECS task execution role and task role (can be the same role).
- ECS cluster (must already exist).
- Security group.
- Subnets (minimum 2 recommended for HA).
- VPC (DNS support and DNS hostnames must both be enabled).
[satellite-on-ecs.md]

### 2.4 CloudFormation parameters

**Required:**

| Parameter | Description |
|---|---|
| `IngestTokenSecretArn` | ARN of ingest token secret |
| `ExecutionRoleArn` | ARN of ECS task execution role |
| `TaskRoleArn` | ARN of ECS task role (can equal execution role) |
| `EcsClusterArn` | ARN of ECS cluster |
| `SecurityGroupId` | Security group ID for satellite tasks |
| `SubnetIds` | Comma-separated subnet IDs |
| `SatelliteName` | Name for this satellite instance |

**Optional:**

| Parameter | Default | Description |
|---|---|---|
| `Image` | `resolveaihq/satellite` | Container image repository |
| `ImageTag` | `latest` | Image tag |
| `LogLevel` | `info` | `debug`, `info`, `warn`, `error` |
| `Cpu` | `1024` | CPU units (1024 = 1 vCPU) |
| `Memory` | `8192` | MB |
| `DesiredCount` | `1` | Number of tasks |
| `AssignPublicIp` | `DISABLED` | `ENABLED` for public subnets without NAT |
| `EnableGitVolume` | `false` | Enable EFS volume for Git integration |
| `IntegrationsConfig` | `""` | YAML configuration for integrations |

**EFS (Git volume) parameters:**

| Parameter | Required | Default | Description |
|---|---|---|---|
| `VpcId` | Yes (per the EFS table) | none | VPC ID for EFS security group |
| `EfsPerformanceMode` | No | `generalPurpose` | EFS performance mode |
| `EfsThroughputMode` | No | `bursting` | EFS throughput mode |

- Step 1 table says `VpcId` is needed "only if `EnableGitVolume=true`". The EFS table lists it as required. These agree when Git volume is on. [satellite-on-ecs.md]
- Image is `ImageTag=latest` by default. The docs do not recommend pinning. Pinning is shown in the update example `ImageTag=v1.2.3`. [satellite-on-ecs.md]

Example deploy (Git integration with GitHub App):
```
aws cloudformation deploy --template-file satellite.yaml --stack-name resolve-satellite --region us-east-1 \
  --parameter-overrides IngestTokenSecretArn=... ExecutionRoleArn=... TaskRoleArn=... \
  EcsClusterArn=arn:aws:ecs:us-east-1:123456789:cluster/resolve-satellite-cluster \
  SecurityGroupId=sg-0a1b2c3d SubnetIds=subnet-abc123,subnet-def456 SatelliteName=my-satellite \
  EnableGitVolume=true VpcId=vpc-12345678 IntegrationsConfig="git: ..."
```
[satellite-on-ecs.md]

### 2.5 IAM role (created manually)

- Trust policy: `Principal.Service: ecs-tasks.amazonaws.com`, `Action: sts:AssumeRole`, version `2012-10-17`. [satellite-on-ecs.md]
- Managed policy: `arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy`. [satellite-on-ecs.md]
- Inline policy, Secrets Manager (verbatim):
  ```json
  {"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Action": ["secretsmanager:GetSecretValue"], "Resource": ["arn:aws:secretsmanager:REGION:ACCOUNT_ID:secret:resolve/satellite/*"]}]}
  ```
- Inline policy, EFS (only with Git integration): actions `elasticfilesystem:ClientMount`, `elasticfilesystem:ClientWrite`; resource `arn:aws:elasticfilesystem:REGION:ACCOUNT_ID:file-system/*`. [satellite-on-ecs.md]
- A separate execution role and task role are allowed (execution = image pull, secrets, logs; task = EFS). [satellite-on-ecs.md]
- CLI sample names the role `resolveSatelliteRole` and the inline policies `SecretsManagerAccess` and `EFSAccess`. The CLI sample uses `arn:aws:secretsmanager:*:*:secret:resolve/satellite/*` for the resource. [satellite-on-ecs.md]
- Because the secret name prefix is `resolve/satellite/`, secrets must use that prefix to be readable by this policy (implied by the policy, plus the examples). [satellite-on-ecs.md]

### 2.6 Secrets (AWS Secrets Manager)

- **Ingest token** (required): plaintext string, no JSON. Name example `resolve/satellite/ingest-token`. Generated in "Resolve UI > Admin > Tokens". [satellite-on-ecs.md]
- **Git credentials** (token auth only): JSON, `{"tokenAuthCredentials": {"myrepos": {"username": "...", "token": "..."}}}`. Name example `resolve/satellite/git-credentials`. [satellite-on-ecs.md]
- **Datadog** (optional): JSON, `{"apiKey": "...", "appKey": "..."}`. Name example `resolve/satellite/datadog-credentials`. [satellite-on-ecs.md]

### 2.7 Network

- VPC: `enableDnsSupport: true`, `enableDnsHostnames: true`. Internet access is required to reach Resolve SaaS. [satellite-on-ecs.md]
- Subnets: minimum 2. Private with NAT, or public with auto-assign public IP. [satellite-on-ecs.md]
- Security group egress: HTTPS 443 to Resolve SaaS; HTTPS 443 to integration endpoints; NFS 2049 to EFS security group (when Git uses EFS). [satellite-on-ecs.md]

### 2.8 ECS cluster and service naming

- Cluster must exist. The docs show `resolve-satellite-cluster` as a cluster name example. [satellite-on-ecs.md]
- Service name pattern in examples: `resolve-satellite-<SatelliteName>` (example `resolve-satellite-my-satellite`). Stack output `ServiceName`. [satellite-on-ecs.md]
- Container name: `satellite`. [satellite-on-ecs.md]

### 2.9 Git volume (EFS), created by the template when `EnableGitVolume=true`

1. EFS filesystem: encrypted, `generalPurpose` performance mode.
2. EFS security group: NFS 2049 from satellite tasks.
3. EFS access point: path `/git`, POSIX UID/GID `1000`.
4. EFS mount targets: one per subnet (2 to 3 minutes to become available).
[satellite-on-ecs.md]

- Mount path inside the container: `/integrationData/git`. [satellite-on-ecs.md]
- EFS has `DeletionPolicy: Retain`. Delete manually after stack deletion. [satellite-on-ecs.md]
- Cost (vendor-stated): EFS Standard storage about $0.30/GB/month. No provisioned capacity needed. Bursting throughput at no extra cost. [satellite-on-ecs.md]

### 2.10 Integrations configuration for ECS

- `IntegrationsConfig` takes YAML. All credentials go in Secrets Manager. [satellite-on-ecs.md]
- Git (GitHub App): `git: {type: git, create: true, connection: {authConfigs: {myrepos: {type: github}}}}`. No secret needed. Then install the GitHub App in the Resolve UI. [satellite-on-ecs.md]
- Git (token): adds `secretName` (ARN) and `authConfigs.myrepos` with `type: token` and `tokenAuthRemoteURLs`. [satellite-on-ecs.md]
- Datadog: `type: datadog`, `create: true`, `secretName` (ARN), `connection.site`. Supported sites: `datadoghq.com`, `datadoghq.eu`, `us3.datadoghq.com`, `us5.datadoghq.com`, `ddog-gov.com`. [satellite-on-ecs.md]
- Other types named (no details in R3): Grafana, Prometheus, Loki, Elasticsearch, Splunk, Kubernetes, AWS CloudWatch. Full schema is in Reference Schema (not in R3). [satellite-on-ecs.md]
- Multiple integrations: list several keys in `IntegrationsConfig` (datadog plus git example). [satellite-on-ecs.md]

### 2.11 Verification

1. Task running: `aws ecs list-tasks --cluster ... --service-name ... --desired-status RUNNING`. Expected `lastStatus: RUNNING`. [satellite-on-ecs.md]
2. Logs: stack output `LogGroupName`; `aws logs tail $LOG_GROUP --follow`. Expected messages: `Satellite starting...`, `Connected to Resolve SaaS`, `Integration [name] initialized`, `Health check passed`. [satellite-on-ecs.md]
3. UI: Admin > Satellites, status "Connected". [satellite-on-ecs.md]
4. Health: `curl http://$TASK_IP:13131/live` from a host in the same VPC. Expected HTTP 200. Port 13131. [satellite-on-ecs.md]
5. EFS mount: enable ECS Exec (`aws ecs update-service --enable-execute-command`), exec in, check `df -h | grep /integrationData/git`. [satellite-on-ecs.md]

### 2.12 Updates, deletion, troubleshooting

- Update version: `aws cloudformation deploy ... --parameter-overrides ImageTag=v1.2.3 ...`. Rolling update with zero downtime if `DesiredCount` > 1. [satellite-on-ecs.md]
- Add Git later: set `EnableGitVolume=true`, `VpcId`, `IntegrationsConfig`. Creates EFS and restarts the task. [satellite-on-ecs.md]
- Delete: `aws cloudformation delete-stack`, then wait. IAM roles and secrets are not deleted by the stack (delete with `aws secretsmanager delete-secret --force-delete-without-recovery` and `aws iam delete-role`). [satellite-on-ecs.md]
- Troubleshooting table (summary):
  - Task stops from PENDING: bad Secrets ARN, IAM missing Secrets Manager access, image pull failure, no NAT/IGW route. [satellite-on-ecs.md]
  - `Failed to mount EFS` / health check never passes: mount targets not ready (wait 2 to 3 min), NFS blocked, role lacks `ClientMount`/`ClientWrite`, VPC DNS not enabled. [satellite-on-ecs.md]
  - Not connected in UI: invalid ingest token, network blocked on HTTPS to Resolve SaaS. [satellite-on-ecs.md]
  - OOM: increase `Memory` (default 8192 MB). Check Container Insights. [satellite-on-ecs.md]
  - Integration queries fail: check secret format, egress 443, and token-auth key names matching `authConfigs` keys. [satellite-on-ecs.md]

### 2.13 Git commit signing on ECS

- Requires `v1.1.68` or later. [satellite-on-ecs.md]
- Store `commitSigningPrivateKey` in the Git secret (Secrets Manager). Commands use `jq` and AWS CLI. Secret ARN example. [satellite-on-ecs.md]
- Add `commitSigningEmail` under the git `connection`. [satellite-on-ecs.md]
- Apply by updating the CloudFormation stack (not a Helm command). Tasks read the secret at start. [satellite-on-ecs.md]
- Rotate: `aws ecs update-service --cluster resolve-satellite-cluster --service resolve-satellite-my-satellite --force-new-deployment`. [satellite-on-ecs.md]
- Turn off: remove `commitSigningPrivateKey` from the secret, then remove `commitSigningEmail` and update the stack. Keep that order. Resolve stops before pushing if only one of the two is left. [satellite-on-ecs.md]

---

## 3. Satellite on Azure AKS (Workload Identity)

### 3.1 Architecture

- Compute: a Satellite pod, installed with Helm, in one AKS cluster (the host cluster). [satellite-on-aks.md]
- Identity: user-assigned managed identity, federated with the satellite's Kubernetes service account. [satellite-on-aks.md]
- Auth: kubelogin (bundled in the satellite image) exchanges the pod's SA token for a short-lived Microsoft Entra token. [satellite-on-aks.md]
- Authorization: a read-only ClusterRole bound to the managed identity on each cluster. [satellite-on-aks.md]
- Cluster access: one Kubernetes integration per cluster. Each kubeconfig holds only the API server address and CA cert (no secrets). [satellite-on-aks.md]
- No Kubernetes token, client secret or certificate is stored. [satellite-on-aks.md]

### 3.2 Prerequisites and values to collect

| Value | Example |
|---|---|
| Ingest token secret | `resolve-satellite-token` |
| Namespace | `resolve-satellite` |
| Service account | `resolve-satellite` |
| `CLIENT_ID` (managed identity client ID) | `33839395-844b-4ffa-8c32-edac4bc28580` |
| API server URL | `https://prod-eastus-dns-1a2b3c4d.hcp.eastus.azmk8s.io:443` |
| CA certificate (base64) | `LS0tLS1CRUdJTi...` |

- Namespace and service account are bound into the federated credential. Choose them before creating the identity. [satellite-on-aks.md]
- Commands to read the API server URL and CA: `kubectl config view --raw --kubeconfig <(az aks get-credentials -g CLUSTER_RESOURCE_GROUP -n CLUSTER_NAME --file -) -o jsonpath='{.clusters[0].cluster.server}{"\n"}{.clusters[0].cluster.certificate-authority-data}{"\n"}'`. [satellite-on-aks.md]

### 3.3 Kubeconfig per cluster

- Each kubeconfig names one cluster and runs kubelogin. Each cluster needs a **different user name** because the Satellite caches tokens by user name. [satellite-on-aks.md]
- Exec block (verbatim fields):
  - `command: kubelogin`
  - `args: [get-token, --login, workloadidentity, --server-id, 6dae42f8-4368-4678-94ff-3960e28e3630]`
  - `interactiveMode: Never`
  - `apiVersion: client.authentication.k8s.io/v1beta1`
- `6dae42f8-4368-4678-94ff-3960e28e3630` is the AKS Microsoft Entra server application ID, "the same for every AKS cluster". [satellite-on-aks.md]

### 3.4 Helm values for AKS

```yaml
ingest:
  tokenSecretName: resolve-satellite-token
clusterName: prod-eastus
environment: production
serviceAccount:
  create: true
  name: resolve-satellite
  annotations:
    azure.workload.identity/client-id: CLIENT_ID
podLabels:
  azure.workload.identity/use: "true"
integrations:
  aks-prod-eastus:
    type: kubernetes
    create: true
    secret:
      kubeconfig: |
        # contents of kubeconfig-prod-eastus.yaml
  aks-prod-westus:
    type: kubernetes
    create: true
    secret:
      kubeconfig: |
        # contents of kubeconfig-prod-westus.yaml
```
[satellite-on-aks.md]

- Install: `helm upgrade --install resolve-satellite oci://registry-1.docker.io/resolveaihq/satellite-chart -n resolve-satellite --create-namespace -f resolve-values.yaml`. [satellite-on-aks.md]
- `kubeconfig` can instead be referenced with `secretName` (Secret created by your tooling). [satellite-on-aks.md]
- Helm values table (AKS page):
  - `serviceAccount.name`: must match the federated credential subject.
  - `serviceAccount.annotations."azure.workload.identity/client-id"`: managed identity client ID.
  - `podLabels."azure.workload.identity/use"`: `"true"`, so the workload identity webhook configures the pod.
  - `integrations.<name>.type`: `kubernetes`, one per cluster.
  - `integrations.<name>.secret.kubeconfig`, or `secretName` for an existing Secret. [satellite-on-aks.md]
- Kubeconfig fields table: `users[].name` unique per cluster; `users[].user.exec.command` = `kubelogin`; `args` = `get-token --login workloadidentity --server-id 6dae42f8-4368-4678-94ff-3960e28e3630`; `interactiveMode` = `Never`. [satellite-on-aks.md]

### 3.5 Resource setup (not created by Helm)

1. **AKS clusters.** Host cluster: OIDC issuer and workload identity enabled. Every cluster read: Microsoft Entra ID integration enabled. Local accounts can be disabled. Command: `az aks update -g HOST_CLUSTER_RESOURCE_GROUP -n HOST_CLUSTER --enable-oidc-issuer --enable-workload-identity`. [satellite-on-aks.md]
2. **Managed identity.** `az identity create -g RESOURCE_GROUP -n resolve-satellite -l LOCATION`. `CLIENT_ID` goes to Helm. `OBJECT_ID` (principalId) is the user name Kubernetes RBAC sees. [satellite-on-aks.md]
3. **Federated credential.** `az identity federated-credential create` with issuer = host cluster OIDC issuer URL, subject `system:serviceaccount:resolve-satellite:resolve-satellite`, audience `api://AzureADTokenExchange`. Only a pod with this SA, in this namespace, on this cluster can use the identity. [satellite-on-aks.md]
4. **Kubernetes RBAC.** Apply on each cluster read (including host). Subject `kind: User`, `name: OBJECT_ID`, `apiGroup: rbac.authorization.k8s.io`. Read only, no Secrets. [satellite-on-aks.md]
5. **Ingest token.** Generate in "Resolve UI > Admin > Tokens", store in K8s Secret (Secret Management). [satellite-on-aks.md]
6. **Network.** Outbound HTTPS from host to Resolve SaaS. Pod must reach every API server. Private clusters: route to private endpoint (VNet peering and private DNS). [satellite-on-aks.md]

### 3.6 Full ClusterRole (verbatim rules, `resolve-satellite-reader`)

| apiGroup | Resources | Verbs |
|---|---|---|
| `""` (core) | `configmaps`, `endpoints`, `events`, `namespaces`, `nodes`, `persistentvolumeclaims`, `persistentvolumes`, `pods`, `pods/log`, `services` | `get`, `watch`, `list` |
| `discovery.k8s.io` | `endpointslices` | `get`, `watch`, `list` |
| `batch` | `jobs`, `cronjobs` | `get`, `watch`, `list` |
| `apps` | `deployments`, `statefulsets`, `daemonsets`, `replicasets` | `get`, `watch`, `list` |
| `storage.k8s.io` | `storageclasses` | `get`, `watch`, `list` |
| `autoscaling` | `horizontalpodautoscalers` | `get`, `list`, `watch` |
| `apiextensions.k8s.io` | `customresourcedefinitions` | `get`, `list`, `watch` |
| `argoproj.io` | `rollouts` | `get`, `list`, `watch` |
| `networking.istio.io` | `*` | `get`, `list`, `watch` |
| `keda.sh` | `scaledobjects` | `get`, `list`, `watch` |

[satellite-on-aks.md]

- The ClusterRole is named `resolve-satellite-reader`, bound by ClusterRoleBinding `resolve-satellite-reader`. [satellite-on-aks.md]
- Built-in role "Azure Kubernetes Service RBAC Reader" is "not enough on its own" (excludes cluster-scoped resources like nodes, PVs, storage classes, CRDs). Azure RBAC clusters still evaluate Kubernetes RBAC, so this binding works there too. [satellite-on-aks.md]
- The AKS ClusterRole includes `keda.sh/scaledobjects` and `networking.istio.io/*`. The standard Satellite page lists KEDA nowhere. [satellite-on-aks.md, resolve-satellite.md]

### 3.7 Azure roles and Entra (for AKS identity)

- Create identity, federated credential and RBAC as above. Azure RBAC role assignments "can take a few minutes to take effect." [satellite-on-aks.md]
- Delete: `helm uninstall resolve-satellite -n resolve-satellite`. Then `kubectl delete clusterrolebinding,clusterrole resolve-satellite-reader` on each cluster and `az identity delete -g RESOURCE_GROUP -n resolve-satellite`. [satellite-on-aks.md]

### 3.8 Verification and troubleshooting (AKS)

- Pod: `kubectl get pods -n resolve-satellite`. Expected Running and ready. [satellite-on-aks.md]
- Logs: `Resolve Satellite Tool Request` entries with `"result":"success"` per Kubernetes integration. [satellite-on-aks.md]
- UI: Admin > Satellites, status Connected, each K8s integration healthy. [satellite-on-aks.md]
- "No AZURE_ variables in the pod": missing `podLabels` label, missing SA annotation, or workload identity not enabled on host. Restart the pod after fixing. Check with `kubectl exec ... -- env | grep '^AZURE_'`. [satellite-on-aks.md]
- kubelogin federated credential error: subject mismatch (must be `system:serviceaccount:<namespace>:<service account>`), issuer mismatch (must be host cluster OIDC issuer URL). [satellite-on-aks.md]
- Forbidden on nodes: check user with `kubectl --kubeconfig /etc/secrets/aks-prod-westus/kubeconfig auth whoami` inside the pod. Causes: ClusterRoleBinding missing, only Azure RBAC Reader assigned, or role assignment still propagating. [satellite-on-aks.md]
- Timeouts to one cluster: egress to that API server, or route to private endpoint. [satellite-on-aks.md]

### 3.9 Adding a cluster

1. Apply RBAC ClusterRole and binding on the new cluster.
2. Create a kubeconfig with a new user name.
3. Add a `kubernetes` integration to values and `helm upgrade`.
The federated credential does not change (it belongs to the host). [satellite-on-aks.md]

---

## 4. DNS Tap

### 4.1 What it is

- DNS Tap: open-source protocol that streams DNS query and response logs to a TCP endpoint. [dns-tap.md]
- Satellite uses it to build a runtime dependency map: each pod-to-pod DNS resolution is logged. Used to: build a live dependency graph, surface upstream and downstream relationships in investigations, detect when a service goes down and others are affected. [dns-tap.md]
- "This visibility is critical if you don't have full APM or tracing coverage." (vendor-stated). [dns-tap.md]
- Push model: "does not introduce any observable latency or load" (vendor claim). [dns-tap.md]
- Dependency map: built from real traffic. Calling and target services identified from DNS requests. Overlaid with Kubernetes data and tracing. Example: serviceA queries `checkout.service.cluster.local`, resolves to checkout pod, so a dependency is registered. [dns-tap.md]

### 4.2 Setup steps

1. **Get the Satellite cluster IP.** `kubectl get service <your satellite name>`. [dns-tap.md]
   - Or set a static IP: check the cluster IP allocation docs first, then set `dnstap.staticIP`. [dns-tap.md]
2. **Enable in values.** `dnstap: {enabled: true, staticIP: <your resolve satellite IP>}` (example `172.20.0.42`), with `ingest.token`, `clusterName`, `environment`. Install or upgrade the chart. [dns-tap.md]
3. **Point CoreDNS at the Satellite.** Add one line to the CoreDNS Corefile: `dnstap tcp://<your resolve satellite IP>:4444 full`. Port 4444. [dns-tap.md]

Platform-specific CoreDNS steps:

- **Kubernetes (generic):** ConfigMap `Corefile`, add the `dnstap` line (example full Corefile with `errors`, `health { lameduck 5s }`, `ready`, `kubernetes cluster.local in-addr.arpa ip6.arpa { pods insecure; fallthrough in-addr.arpa ip6.arpa }`, `dnstap`, `prometheus :9153`, `forward . /etc/resolv.conf`, `cache 30`, `loop`, `reload`, `loadbalance`). [dns-tap.md]
- **Amazon EKS, Console:** EKS console, cluster, Add-ons tab, CoreDNS, Edit, Optional configuration settings, paste the full Corefile plus the `dnstap` line. "Do not remove or replace any required settings." [dns-tap.md]
- **Amazon EKS, Terraform:** `terraform-aws-modules/eks/aws`, `cluster_addons.coredns.configuration_values = jsonencode({ corefile = <<EOF ... EOF })`. `addon_version = "<latest-version>"` placeholder. [dns-tap.md]
- **Azure AKS:** ConfigMap `coredns-custom` with key `dnstap.override` whose value is `dnstap tcp://<your resolve satellite IP>:4444 full`. [dns-tap.md]

### 4.3 FAQ

- DNS Tap "logs contain all DNS queries and responses ... as well as the requester's IP and port". [dns-tap.md]
- Performance: "No, the Satellite receives data via a non-intrusive push model". [dns-tap.md]
- Video overview link: `youtube.com/watch?v=rJ3vUUi_FG8` (not read). [dns-tap.md]

- Security note on this page: "Never store credentials in plaintext... Always use Kubernetes secrets". Applies to the ingest token in values. [dns-tap.md]

---

## 5. Git integration

### 5.1 Purpose and the two choices

- The Git integration connects Resolve to the codebase to query code during investigations, pull evidence, and propose code changes for review. [git.md]
- Two independent choices [git.md]:
  1. **Where Git commands run:** Git on Cloud (Resolve-managed) or Git on Satellite (Kubernetes or ECS).
  2. **How Resolve authenticates:** `github` (Resolve's App for GitHub), `ghe` (BYO GitHub App), or `token` (PAT). All three work on Cloud and on Satellite.
- One integration can hold several auth configs side by side under `authConfigs` (e.g. `github` for github.com, `ghe` for on-prem GHE, `token` for GitLab). [git.md, git-on-satellite.md]

| Area | Git on Cloud | Git on Satellite | Source |
|---|---|---|---|
| Where Git commands run | Resolve-managed cloud | A Satellite worker in your environment | `git.md` |
| Who operates | Resolve | Your team | `git.md` |
| Repo reachability | Reachable from Resolve cloud | Reachable from Satellite, incl. private networks and air-gapped instances | `git.md` |
| Storage location | "Resolve-managed persistent storage" | Volume on Satellite: PVC (K8s) or EFS (ECS) | `git.md` |

- The Kubernetes Satellite stores repos on `gitVolume` (PVC recommended for production). ECS uses EFS. "Both are functionally identical." [git.md]
- Git on Satellite is used for: private repos, in-cluster data residency, custom networking and cluster-level security controls. For the fastest setup: Git on Cloud. [git-on-satellite.md, git-on-cloud.md]
- Git on Cloud is used when you want the fastest setup path, or cannot deploy a Satellite. Prereq: repos reachable from Resolve cloud. [git-on-cloud.md]
- Git on Satellite prereqs: Satellite deployed; repo hosts reachable from Satellite pods; K8s secret management; Helm for Satellite updates. [git-on-satellite.md]

Git on Satellite capabilities [git-on-satellite.md]:
- Clone and sync multiple repositories.
- Search repository files and directories; read file contents and git history.
- Analyze commits, diffs and blame.
- Write tools (PR/MR, branch, revert, workflow runs) when writes are on.

Git commands run by the integration [git-on-satellite.md]:
- Network: `git clone`, `git fetch`.
- Local read-only: history, diffs, file inspection.
- File system and text processing tools used in code analysis.
- Write tools when on.

Code residency statement: "Repositories are cloned and managed in your environment. Code stays in your infrastructure, except for investigation snippets that are sent when needed for analysis." [git-on-satellite.md]

### 5.2 Auth types

| Auth type | Who it is for | Notes | Source |
|---|---|---|---|
| `github` | github.com via ResolveAI's App for GitHub | One-click install, no app credentials, no private key, no base URL. Works only against github.com. Tokens managed by Resolve through App installation metadata. | `git.md`, `git-on-satellite.md` |
| `ghe` | Customer-owned GitHub App on any variant (github.com, GHE Cloud, GHE Server) | Provide App ID, installation ID, private key, API base URL. Air-gapped GHE Server reachable only from inside the network. | `git.md`, `git-on-satellite.md` |
| `token` | GitLab, Bitbucket, Azure DevOps, self-hosted Git, or GitHub via PAT | Username and PAT. Used when an app install is impossible (locked-down org, individual-account repos). | `git.md`, `git-on-satellite.md` |

Decision table (from `git.md`):

| Your setup | Pick | Why |
|---|---|---|
| Standard github.com, no policy on which App | `github` | One-click install, no app credentials |
| github.com, but compliance, audit or scoped permissions require a customer-owned app | `ghe` | Customer operates the app, controls permissions, rotates keys. Base URL `https://api.github.com` |
| GitHub Enterprise Cloud (`*.ghe.com`) | `ghe` | Resolve's App is github.com-only |
| GHE Server reachable from Resolve cloud | `ghe` on Cloud | `baseUrl` points at `/api/v3` |
| GHE Server only reachable from inside the network | `ghe` on Satellite | Code never leaves the network |
| GitLab, Bitbucket, Azure DevOps, self-hosted, GitHub via PAT | `token` | App auth does not apply |
| Mixed providers | Several auth configs in one integration | `github` + `ghe` + `token` can coexist |

Matching rules [git-on-satellite.md]:
- `connection.authConfigs.<name>` must match the credential key exactly: `tokenAuthCredentials.<name>` for `type: token`, `gheAuthCredentials.<name>` for `type: ghe`.
- `trustedCertificateOverrides.<name>` uses the same key.
- `tokenAuthRemoteURLs` on an auth config defines which repos use it. `tokenAuthCredentials.<name>` gives the username/token.
- `ghe.{baseUrl, appId, installationId}` points at the instance and installation. Repos are discovered from the installation (no `tokenAuthRemoteURLs` needed).
- The `github` type needs no secret entry (tokens are managed by Resolve from installation metadata).

Repository URL formats: HTTPS only. Examples: `https://github.com/org/repo.git`, `https://gitlab.com/...`, `https://bitbucket.org/...`, `https://github.company.com/...`. SSH URLs are not supported. [git-on-satellite.md]

### 5.3 Tools

Read tools (both Cloud and Satellite) [git.md]:
- Clone, fetch, search repositories and read files.
- Read commit history, diffs and blame.
- Read pull or merge requests, including comments and review threads.
- Read pipelines and CI status.

Read capabilities that depend on auth [git-on-satellite.md, git-on-cloud.md]:
- Reading PR data and PR check status and GitHub Actions workflow runs: works with `github` or `ghe` auth (with recommended App permissions), and with `token` auth against GitHub repos if the token has `Actions: Read`, `Pull requests: Read`, `Checks: Read`, `Contents: Read`, `Metadata: Read`.

Write tools [git.md]:

| Tool | Providers |
|---|---|
| Commit changes to a branch and open a pull or merge request | GitHub, GitLab |
| Update a PR or MR title and description | GitHub, GitLab |
| Reply to, resolve, or reopen review threads | GitHub, GitLab |
| Revert a commit | GitHub opens a PR. Other providers get a pushed branch with the revert |
| Run, retry or cancel GitHub Actions workflows, and create a branch | GitHub (see App for GitHub) |

- Write tools need the credentials to have write access on the host, and `disableWrites` must not be `true`. [git.md]
- With `github` or `ghe` auth, writes are on unless `disableWrites: true`. With token-only auth, set `disableWrites: false`. [git.md, git-on-cloud.md]
- Write tools run with the integration's credentials. Only GitHub can run a write as the approver's own account, using the Resolve-managed app on github.com. [git.md]
- Per-tool permission is set in Tool permissions (`tool-permissions.md`, not in R3). [git.md]

Minimum Satellite version per write tool [git-on-satellite.md]:

| Write tool | Minimum Satellite |
|---|---|
| Run or cancel GitHub Actions workflow runs | `v1.1.28` |
| Retry a workflow run, create a branch | `v1.1.48` |
| Pull or merge request tools, revert a commit | `v1.1.56` |

Overall: "upgrade it to `v1.1.56` or later" for write tools on a Satellite-run connection. [app-for-github.md, git.md]

### 5.4 `disableWrites` and related connection fields

| Field | Values | Behaviour | Source |
|---|---|---|---|
| `connection.disableWrites` | `true` | Read-only. Turns off all write tools | `git-on-satellite.md`, `git-on-cloud.md` |
| | `false` | Write tools allowed (if the version and credentials allow) | |
| | omitted | Default depends on auth: `github` or `ghe` present → writes enabled (`false`). Token-only → read-only (`true`) | |
| `connection.gitSSLNoVerify` | `true` | Disables SSL verification. Docs warn: "weakens transport security. Prefer `trustedCertificateOverrides`" | `git-on-satellite.md` |
| `connection.disabledSubcommands` | list, e.g. `["config", "remote"]` | Blocks listed `git <subcommand>` operations. Command validation enforces path safety and blocked subcommands | `git-on-satellite.md`, `git-on-cloud.md` |
| `connection.commitSigningEmail` | email | Requires `commitSigningPrivateKey` in the secret | `git-on-satellite.md` |

Ways to get read-only: `disableWrites: true`, or token-only auth with `disableWrites` omitted (default). Also use `disabledSubcommands` to block specific git commands. [git-on-satellite.md, git.md]

### 5.5 Access tokens (PAT) for `token` auth

Two flavours, for every provider [git.md]:
- **Write (recommended):** Resolve investigates and can use write tools (push a branch, open a PR/MR). Requires write scopes on the token AND `disableWrites: false`.
- **Read-only (restricted):** clone, commits, branches, PR/MR, pipelines/CI, metadata. Cannot open PRs/MRs. Technical default for token-only (`disableWrites: true`). Choose only if policy requires investigate-only.

**GitHub, fine-grained token (recommended)** [git.md]:
1. Settings > Developer settings > Personal access tokens > Fine-grained tokens > Generate new token. Set name and expiration.
2. Choose resource owner and repositories.
3. Repository permissions:
   - **Read and write**: Contents, Pull requests (enables PR creation). Read-only if investigation only.
   - **Read-only**: Metadata (mandatory), Checks, Commit statuses, Deployments, Discussions, Issues, Merge queues.
   - **Actions**: Read-only (read runs and definitions), or Read and write (dispatch, retry, cancel).
4. If the org uses SSO, authorize the token for SSO.
5. Generate and copy.

**GitHub, classic token** [git.md]:
- Scopes: `repo` for private repos; `public_repo` for public-only workflows. Authorize SSO if required.
- Warning: classic PATs with `repo` are "broad". Prefer fine-grained.

**GitLab** [git.md]. Two independent controls. Effective access = intersection of token scopes and the owner's role.
- Merge-request creation (write, recommended):
  - Scope: `api` ("the only read-write API scope"). `write_repository` alone is "not sufficient". It does not support API auth and cannot create a merge request.
  - Owner role: at least **Developer** on the connected projects or groups.
  - Set `disableWrites: false`.
- Read-only (restricted):
  - Scopes: `read_repository` (clone/fetch over HTTPS) AND `read_api` (MRs, pipelines, jobs, commits, metadata). Both are required.
  - Owner role: at least **Reporter** (Guest cannot read code on private projects).
  - Keep `disableWrites: true`.
- Classic GitLab PATs are not per-repo. Use project or group access tokens, or fine-grained PATs, to limit blast radius.
- A GitLab project with the "Reject unverified users" push rule needs the pushing account as signing account. [git.md]

**Other providers** [git.md]:
- Read-only: Bitbucket Repositories: Read, Pull requests: Read, Pipelines: Read. Azure DevOps Code (Read), Build (Read).
- Write (remediation): add the provider's repository-write and pull-request-write scopes.

### 5.6 Commit signing (Git feature, overview)

- Purpose: Resolve signs the commits it creates (including reverts) with an SSH key. Hosts show them as verified. One signing key and one committer email per Git connection, shared by all auth configs. Signing does not replace authentication. If signing fails, Resolve stops before pushing. [git.md]
- Step 1: `ssh-keygen -t ed25519 -f resolve-commit-signing` (empty passphrase). Existing key: `ssh-keygen -y -P '' -f path/to/private-key` prints the public key only if the key has no passphrase. [git.md]
- Step 2: register the public key on a dedicated machine account.
  - GitHub: Settings > SSH and GPG keys > New SSH key, Key type **Signing Key**. The default "Authentication Key" cannot verify commits.
  - GitLab: user settings, Usage type **Signing**.
  - Use the same verified email on each host the connection writes to. [git.md]
- Step 3: configure the connection. Cloud: see 5.7. Satellite K8s: see 5.8. ECS: see 2.13. [git.md]
- Security note: anyone with the private key can sign commits as the signing account. [git.md]

### 5.7 Git on Cloud: setup

Connection screen: `https://agent.resolve.ai/integrations/git/edit`. [git-on-cloud.md]

**Option 1, GitHub managed auth (recommended)** [git-on-cloud.md]:
1. Open Git Integrations.
2. Create a **Cloud** Git connection.
3. Select **GitHub** auth.
4. Complete the GitHub authorization/install flow.
5. Select repositories.
6. Verify health check and repository listing.

**Option 2, BYO GitHub App (GHE)** [git-on-cloud.md]:
- Instance must be reachable from Resolve cloud.
- Capture four values: API base URL (`https://api.github.com` for github.com, or `https://ghe.your-company.com/api/v3` for GHE Server), App ID, installation ID (from `.../settings/installations/<id>`), private key (PEM).
- Create a Cloud connection, select **GHE** auth, fill in the four fields, save, verify.

**Option 3, token auth** [git-on-cloud.md]:
1. Create a provider PAT with required scopes.
2. Create a Cloud connection, select **Token** auth.
3. Provide: connection name, username, token, repository HTTPS URLs.
4. Verify.

Connection schemas (Cloud JSON) [git-on-cloud.md]:

```json
{"connection": {"authConfigs": {"githubApp": {"type": "github"}}}}
```

```json
{"connection": {
  "authConfigs": {"myGheApp": {"type": "ghe", "ghe": {"baseUrl": "https://ghe.your-company.com/api/v3", "appId": "12345", "installationId": "67890"}}},
  "gheAuthCredentials": {"myGheApp": {"privateKey": "-----BEGIN RSA PRIVATE KEY-----\n...\n-----END RSA PRIVATE KEY-----\n"}}}}
```

```json
{"connection": {
  "authConfigs": {"prodGithubToken": {"type": "token", "tokenAuthRemoteURLs": ["https://github.com/org/repo-a.git", "https://github.com/org/repo-b.git"]}},
  "tokenAuthCredentials": {"prodGithubToken": {"username": "your-username", "token": "your-token"}}}}
```

- The GHE shape also works for github.com (`baseUrl: https://api.github.com`) and GHE Cloud. [git-on-cloud.md]

**Sign commits on Cloud** [git-on-cloud.md]:
- Open the Cloud connection. Under **Advanced behavior**, turn on **Sign commits**. Enter **Committer email** (verified on the signing account). Paste the private key file contents into **Private SSH signing key**. Save.
- Verify: ask Resolve to open a PR/MR with a small change in a test repo. Expect **Verified**. If **Unverified**, check signing key registration and verified email.
- Rotate: register new public key, paste new private key, save. When editing other fields, leave this field blank to keep the saved key.
- Turn off: turn off **Sign commits** and save.

### 5.8 Git on Satellite (Kubernetes): setup

**Option 1, GitHub auth** [git-on-satellite.md]:
- Values: `integrations.gitGithub` with `type: git`, `create: true`, `connection.authConfigs.githubApp.type: "github"`. Plus `gitVolume.type: persistentVolumeClaim`.
- Deploy with `helm upgrade --install resolve-satellite oci://registry-1.docker.io/resolveaihq/satellite-chart --values resolve-values.yaml`.
- In UI, open the Git integration, click **Install GitHub App**. Complete GitHub authorization and pick repos. Verify health check and listing.

**Option 2, BYO GHE** [git-on-satellite.md]:
- Values: `integrations.gitGhe`, `type: git`, `create: true`, `secretName: git-credentials`, `connection.authConfigs.myGheApp` with `type: "ghe"` and `ghe: {baseUrl: "https://ghe.your-company.com/api/v3", appId: "12345", installationId: "67890"}`. Plus `gitVolume` PVC.
- Secret: `gheAuthCredentials.myGheApp.privateKey` (PEM). Self-signed GHE: add `trustedCertificateOverrides.<authConfigName>`.
- Full BYO walkthrough is in `app-for-github.md` (section 6).

**Mixed auth example** (`gitMulti`) [git-on-satellite.md]:
- `githubCloud: {type: "github"}`, `myGheApp: {type: "ghe", ghe: {...}}`, `gitlabToken: {type: "token", tokenAuthRemoteURLs: ["https://gitlab.com/your-group/repo-a.git"]}`.
- Secret: `gheAuthCredentials` (keyed by auth name, `privateKey`) and `tokenAuthCredentials` (keyed, `username`, `token`).

**Option 3, token auth** [git-on-satellite.md]:
- Step 2 secret (single org): `tokenAuthCredentials.githubToken.{username, token}`. Optional `trustedCertificateOverrides.githubToken` (PEM).
- Step 2 secret (multi-org): keys `githubOrgOneToken`, `githubOrgTwoToken`, `gitlabToken`, each with `username` and `token`. Cert override for GitLab only if custom or self-signed.
- Step 3 values: `integrations.gitToken` with `authConfigs.githubToken.type: "token"` and `tokenAuthRemoteURLs` list. Multi-org example: `githubOrgOneToken`, `githubOrgTwoToken`, `gitlabToken` with repo URLs for each.
- Apply: `kubectl apply -f git-credentials.yaml`, then `helm upgrade --install ...`.

**Storage** [git-on-satellite.md]:

| Type | Values | Notes |
|---|---|---|
| `emptyDir` (default) | `gitVolume.type: emptyDir`, `emptyDir.sizeLimit: 10Gi` | Ephemeral. Full re-clone after pod restart |
| `persistentVolumeClaim` (production) | `accessModes: [ReadWriteOnce]`, `resources.requests.storage: 100Gi` (example) | Persists across restarts. Better for large repos |

- Disk sizing: "total repo size × 1.5 to 2.0" (practical baseline). [git-on-satellite.md]
- "Use PVC for production. Use `emptyDir` only when re-cloning after restarts is acceptable." [git-on-satellite.md]

**Custom SSL certificates** [git-on-satellite.md]:
- Secret key `trustedCertificateOverrides` with the same auth-config key as `tokenAuthCredentials`. PEM content.

**Connection fields (Schema Reference)** [git-on-satellite.md]:

```yaml
connection:
  authConfigs:
    <authName>:
      type: "token" | "github" | "ghe"
      tokenAuthRemoteURLs: ["..."]   # required for type: token
      ghe: {baseUrl, appId, installationId}  # required for type: ghe
  tokenAuthCredentials: {<authName>: {username, token}}
  gheAuthCredentials: {<authName>: {privateKey}}
  trustedCertificateOverrides: {<authName>: PEM}
  gitSSLNoVerify: false
  disableWrites: true
  disabledSubcommands: []
  commitSigningEmail: "git-signer@example.com"  # Requires commitSigningPrivateKey in the secret
```

- For Satellite, store `tokenAuthCredentials`, `gheAuthCredentials`, `trustedCertificateOverrides` and `commitSigningPrivateKey` in a K8s Secret (`secretName`), not inline. [git-on-satellite.md]

**Sign commits on Satellite (K8s)** [git-on-satellite.md]. Requires Satellite `v1.1.68` or later.
1. Put the private key in the Secret as `commitSigningPrivateKey`:
   - No Secret yet (typical with `github` auth): `kubectl -n <ns> create secret generic git-credentials --from-file=commitSigningPrivateKey=resolve-commit-signing`.
   - Existing Secret: `jq -n --rawfile key resolve-commit-signing '{data: {commitSigningPrivateKey: ($key | @base64)}}' | kubectl -n <ns> patch secret git-credentials --type merge --patch-file /dev/stdin`. Needs `jq`. Keeps other entries. GitOps or external secrets operators remove the key on sync unless it is added at the source.
2. In values, add `commitSigningEmail` under the Git integration's `connection`. Add `secretName` if a secret was created.
3. Apply: `helm upgrade resolve-satellite ... --namespace <ns> --values resolve-values.yaml`, then `kubectl -n <ns> rollout restart statefulset -l app.kubernetes.io/instance=resolve-satellite`. Restart so every replica loads the key.
4. Verify: a PR/MR from Resolve shows Verified. "Unverified" means the host did not recognise the signature.
- Rotate: register new public key on host, re-run the "existing secret" command with the new key, restart.
- Turn off: `kubectl -n <ns> patch secret git-credentials --type json -p '[{"op": "remove", "path": "/data/commitSigningPrivateKey"}]'`. Then remove `commitSigningEmail` and rerun the apply steps. If only one of the two settings is left, Resolve stops before pushing.

**How the Satellite path works** [git-on-satellite.md, accordion]:
1. Integrations Gateway resolves auth configs and prepares tool commands.
2. GitHub auth repo lists come from GitHub installation metadata refresh (works for `github` and `ghe`; `ghe` calls the configured `baseUrl`).
3. Token auth credentials and certs come from the secret-backed connection data.
4. GHE auth private key from `gheAuthCredentials` mints short-lived installation tokens against `baseUrl`.
5. Refresh uses `cloneOrFetch` with configured concurrency limits.
6. Read commands can run against specific refs using temporary worktrees.
7. Command validation enforces path safety and blocked subcommands.

**Refresh and sync cadence** [git-on-satellite.md]:
- "Repositories are refreshed during scheduled scrape/health workflows... typically every few minutes depending on your org scrape cadence." No fixed interval is given. UNCLEAR.

**Troubleshooting** [git-on-satellite.md]:
- Health check failures: verify token/username in secret; `gheAuthCredentials.<name>.privateKey` valid PEM; `authConfigs` keys match secret keys; reachability to repo host (and `ghe.baseUrl`); PEM validity of cert overrides.
- Clone failures: auth failed (token invalid or missing repo permissions); network timeout to host; disk pressure; URL not HTTPS.
- Refresh issues: credentials changed; host connectivity; storage headroom for fetch and submodule updates.
- Unexpected read-only: check `disableWrites` explicitly `true`; token-only defaults to read-only; check Satellite version against the write tool table.

**Rotate credentials** [git-on-satellite.md, FAQ]: generate new token; update Secret; `kubectl apply -f git-credentials.yaml`; `kubectl rollout restart statefulset/resolve-satellite` if needed.

**Git FAQ answers** [git-on-satellite.md, git-on-cloud.md, git.md]:
- Can ResolveAI modify repos? `github` or `ghe` auth with `disableWrites` omitted: writes enabled. Token-only with `disableWrites` omitted: read-only. PR creation and remediation still happen only through explicit user-invoked workflows.
- Can token auth use write tools? Yes, when `disableWrites: false`, token has write scopes, and the Satellite is recent enough.
- Token expiry: health checks and refresh fail for that auth config until credentials are updated.
- Multiple permission sets: use several auth configs, each with its own credentials and repo URL set.
- Adding repos: GitHub/GHE: grant more repos at install or update on the instance; they appear on next refresh. Token: add URLs under the right `tokenAuthRemoteURLs` and redeploy.
- Size limits: "no hardcoded per-repo size limits in docs-level config". Limits come from Satellite CPU, memory, network and storage.
- Frequency of sync: see above (UNCLEAR).
- SSH URLs: not supported.
- Difference between auth types: `github` works only against github.com; `ghe` works against any GitHub instance; `token` for any HTTPS Git host. All three can be read-only or write-enabled.

### 5.9 Git on ECS

- Same Git integration, with EFS as the volume (`EnableGitVolume=true`). Full ECS setup is in section 2. [satellite-on-ecs.md]
- GitHub App auth on ECS: no secret, set `type: github` in `IntegrationsConfig`, then click **Install GitHub App** in the UI. [satellite-on-ecs.md]
- Token auth on ECS: secret in Secrets Manager (`tokenAuthCredentials`) referenced by ARN in `secretName`. [satellite-on-ecs.md]
- Commit signing on ECS: section 2.13. [satellite-on-ecs.md]

---

## 6. App for GitHub

### 6.1 Overview

Three ways to connect GitHub [app-for-github.md]:
- **github.com via the Resolve-managed app.** Fastest path. One-click install. No app credentials.
- **Bring-your-own GitHub App.** GHE Cloud, GHE Server (on-prem), or github.com when you want to operate the app yourself.
- **Token auth.** Fine-grained or classic PAT for any GitHub variant, useful for mixed-provider setups. Details in `git.md`.

How it works [app-for-github.md]:
- GitHub issues a short-lived installation token per request. Users never manage PATs. Resolve handles token lifecycle and refresh.
- The agent pulls relevant code, commits and PRs during an investigation.
- Questions can span telemetry and codebase.
- When asked for a fix, Resolve proposes code changes and opens a PR for review. "It never merges."
- With write tools, Resolve can run, retry or cancel GitHub Actions workflows, create branches, and update PRs, so an investigation can carry through to deploy or rollback.

### 6.2 Read tools (App for GitHub)

- Read code, commit history, and diffs.
- Read PRs, including diffs, comments, review threads.
- Read GitHub Actions workflow runs and workflow definitions.
- Read check runs and commit statuses.
- Read issues, discussions, deployments and merge queues.
[app-for-github.md]

### 6.3 Write tools (App for GitHub)

- Run a GitHub Actions workflow.
- Retry a workflow run.
- Cancel a workflow run.
- Create a branch.
- Open a PR, or push changes to an existing PR's branch.
- Revert a commit.
- Update a PR's title and description.
- Reply to, resolve, or reopen PR review threads.
[app-for-github.md]

To turn on write tools: **Read and write** on Contents, Pull requests, and Actions. Satellite-run connections need `v1.1.56` or later. [app-for-github.md]

### 6.4 Shared or per-user authentication ("Runs as")

Each write tool that needs approval runs as one of [app-for-github.md, git.md]:
- **Resolve**: uses the GitHub App's own credentials. GitHub's audit log shows the app as the actor.
- **Approver**: uses the approver's own GitHub account. Audit log shows that person. The write can do only what both the app and the approver are allowed to do.

- Choose under **Runs as** for each tool in **Tool permissions** on the Git integration (`https://agent.resolve.ai/integrations/git/edit`).
- Approver runs work only with the Resolve-managed app on github.com.
- A write set to **Always allow** always runs as Resolve.
- Resolve records who requested and who approved each write. [app-for-github.md]

### 6.5 Connect via the Resolve-managed app (github.com)

Prerequisite: log in to ResolveAI first. [app-for-github.md]
1. Log in at `agent.resolve.ai`.
2. Open the Git Integration page `https://agent.resolve.ai/integrations/git/connect`.
3. Create a new integration. Add a **Name**, click **Install Application**.
4. In GitHub, pick all or a subset of repositories in the dropdown, click **Save**.

The Resolve-managed app requests the same permission set as the BYO app (6.6 step 3). [app-for-github.md]

### 6.6 Bring Your Own GitHub App

Applies to github.com, GHE Cloud and GHE Server (air-gapped instances need a Satellite). [app-for-github.md]

**Step 1.** Log in to the GitHub instance. Org main page > Settings > Developer settings > GitHub Apps. [app-for-github.md]

**Step 2.** New GitHub App:
- **GitHub App name**: e.g. `ResolveAI` (unique on the instance).
- **Homepage URL**: `https://resolve.ai/`.
- **Webhook**: uncheck **Active**. "Resolve does not consume GitHub webhooks." [app-for-github.md]

**Step 3. Repository permissions** [app-for-github.md]:
- **Read**: checks, commit statuses, deployments, discussions, issues, merge queues, metadata.
- **Read and write**: code (Contents), pull requests, actions.
- Repo selection (not permission level) is the lever to keep specific workflows out of reach.
- Granting only Read on code and pull requests keeps Resolve investigate-only: it cannot open PRs, and remediation fails at runtime.

Per-permission detail table:

| Permission | Access | What it enables |
|---|---|---|
| Actions | Read & write | Read: workflow runs and definitions. Write: run, retry, cancel workflow runs |
| Checks | Read | Check run results and PR check status |
| Commit statuses | Read | Commit-level CI status |
| Contents (code) | Read & write | Read: clone, file reads, history, diffs. Write: push the branch behind a proposed change |
| Deployments | Read | Deployment history, environment context |
| Discussions | Read | Repo discussions if referenced |
| Issues | Read | Issue context referenced in PRs or investigations |
| Merge queues | Read | Merge queue state on PRs |
| Metadata | Read | Mandatory base permission for any GitHub App |
| Pull requests | Read & write | Read: PR metadata, diffs, comments, file contents. Write: open PRs for review |

- Update note: Actions is now **Read and write**. If the app was installed before this change, accept the update prompt on the existing installation. No reinstall. [app-for-github.md]

**Step 4. Credentials** [app-for-github.md]:
- **App ID**: General tab.
- **Private key**: scroll to Private keys, click **Generate a private key**. A `.pem` downloads. GitHub will not show it again.

**Step 5. Install** [app-for-github.md]: from app settings, Install App, click **Install** next to the org. Choose **All repositories** or **Only select repositories**. Confirm the permission summary matches the full set (Read and write on code, PRs and actions; Read on checks, commit statuses, deployments, discussions, issues, merge queues, metadata). An older install may show narrower permissions (read-only on actions); accept the update prompt.

**Step 6. Installation ID and base URL** [app-for-github.md]:
- Installation ID: Profile picture > Settings > Applications > Configure. The trailing number of the URL. Example `https://github.com/organizations/<your-org>/settings/installations/84995228` gives `84995228`.
- API base URL:

| GitHub variant | Base URL |
|---|---|
| github.com | `https://api.github.com` |
| GitHub Enterprise Cloud (`your-org.ghe.com`) | `https://api.your-org.ghe.com` |
| GitHub Enterprise Server (v2.5+) | `https://github.your-company.com/api/v3` |

- Older GHE Server versions or custom base URLs: contact the GitHub admin. [app-for-github.md]

**Step 7. Configure the Resolve integration** [app-for-github.md]. Pick **SaaS** (instance reachable from the internet) or **Satellite** (inside your network).

SaaS (Cloud):
1. Open Git Integrations (`https://agent.resolve.ai/integrations/git/edit`).
2. Create a **Cloud** Git connection.
3. Select the **GHE** auth tab.
4. Fill in: **API base URL**, **App ID**, **Installation ID**, **Private key** (PEM contents).
5. Save and verify health check and repo listing.

Satellite (on-prem):
1. In Git integration, choose **On-prem**, click **Add GHE auth**. The UI's **Satellite Configuration for Git** form generates the values YAML and secret template.
2. Secret: `gheAuthCredentials.<authConfigName>.privateKey` (PEM), keyed by the auth config name.
   ```yaml
   stringData:
     gheAuthCredentials: |
       myGheApp:
         privateKey: |
           -----BEGIN RSA PRIVATE KEY-----
           ...
           -----END RSA PRIVATE KEY-----
   ```
3. Values:
   ```yaml
   integrations:
     gitGhe:
       type: git
       create: true
       secretName: git-credentials
       connection:
         authConfigs:
           myGheApp:
             type: "ghe"
             ghe:
               baseUrl: "https://github.your-company.com/api/v3"
               appId: "12345"
               installationId: "84995228"
   gitVolume:
     type: persistentVolumeClaim
   ```
4. `helm upgrade --install resolve-satellite oci://registry-1.docker.io/resolveaihq/satellite-chart --values resolve-values.yaml`.
5. Verify health check and repo listing.
- Self-signed GHE Server: add `trustedCertificateOverrides.<authConfigName>` to the secret. See `git-on-satellite.md`.
- Mixed auth in one integration: see `git-on-satellite.md`. [app-for-github.md]

### 6.7 Permission reference by capability

| Resolve capability | Permissions required |
|---|---|
| Repository read (clone, file reads, history, diffs) | Contents (Read), Metadata (Read) |
| Reading PR data (metadata, diffs, comments, file contents) | Pull requests (Read), Contents (Read), Metadata (Read) |
| Proposing code changes and opening PRs | Contents (Read & write), Pull requests (Read & write), Metadata (Read) |
| Reading GitHub Actions runs and definitions | Actions (Read) |
| Dispatching, retrying or cancelling workflow runs | Actions (Read & write) |
| Reading PR check status | Checks (Read), Pull requests (Read) |
| Commit statuses, deployments, discussions, issues, merge queue context | Matching read permission for each |

- A `403` or permission-denied error at runtime usually means a missing permission. Update the app's permissions on GitHub, accept the prompt on the existing installation, retry. [app-for-github.md]

### 6.8 App for GitHub FAQ (answers as stated)

- **What data does it look at?** Repo tree (paths and contents); PRs (open and merged), including diffs and review comments; commit metadata and diffs; repo metadata (default branch, topics, permissions); GitHub Actions workflow definitions and recent runs (statuses, conclusions, head SHAs); check runs and CI status for PRs; Issues and Discussions referenced as context. [app-for-github.md]
- **Does ResolveAI store source code?** "No. Source code is streamed from GitHub at runtime only and is not persisted or mirrored." Sole exception: small code snippets in investigations, saved in ResolveAI SaaS or sent to Slack. CONFLICT with `git.md` (see section 19). [app-for-github.md]
- **Can ResolveAI change my repos?** Yes, via write tools: open and update PRs, create branches, revert commits, run/retry/cancel workflow runs. Per-tool behaviour is in Tool permissions. The app cannot merge code or change repository settings. `disableWrites: true` on the connection blocks all write paths; read-only operations stay. [app-for-github.md]
- **Can Resolve deploy or roll back without asking?** Only if an admin sets workflow tools to **Always allow**. **Needs approval**: Resolve proposes the run and waits. **Blocked**: cannot run. [app-for-github.md]
- **How is workflow triggering enabled?** Give the app Read and write on Actions. Then set each workflow tool's permission in Tool permissions. [app-for-github.md]
- **How to turn workflow triggering off?** Three options: (1) block the workflow tools in Tool permissions, for the org or one team; (2) remove repositories from the app installation; (3) set Actions back to Read-only on a BYO app, or narrow the fine-grained PAT for token auth. Investigations keep read access to workflow runs and definitions either way. [app-for-github.md]
- **Whose identity do writes run under?** Each tool's **Runs as** setting. Resolve records requester and approver. [app-for-github.md]
- **GitHub IP allowlist?** Contact `help@resolve.ai` to manage the allowlist for ResolveAI to connect to the GitHub org. [app-for-github.md]


---

## 7. AWS

### 7.1 Purpose

- A temporary-access IAM role lets Resolve read metrics, logs and events for troubleshooting, with no long-lived credentials stored. [aws.md]
- The role is global and can be used across the regions you allow. [aws.md]
- With write tools on, Resolve can open AWS Support cases, scale ECS services and Auto Scaling groups, restart EC2 instances and RDS databases, and more. [aws.md]
- Private VPC or self-hosted logs: use the Satellite to proxy queries (section 7.8). [aws.md]

### 7.2 Read tools

- Query CloudWatch metrics.
- Search CloudWatch Logs, including Logs Insights queries.
- Search and read CloudWatch dashboards.
- Read RDS Performance Insights.
- Read text objects in S3 (log and config files).
- Run Athena SQL queries on S3 data (section 8).
- Run read-only AWS commands across AWS services. Examples: describe EC2 instances, ECS services, EKS clusters; look up CloudTrail events; read X-Ray traces; get Cost Explorer data. [aws.md]

### 7.3 Write tools

- Open an AWS Support case.
- Scale an ECS service or Auto Scaling group.
- Restart an EC2 instance or RDS database.
- Change a Lambda function's memory or timeout.
- Run other AWS commands that update resources.
[aws.md]

Rules for writes [aws.md]:
- Each action runs one command, once, in one of the connection's regions, using the write role.
- Resolve runs a command only if the write role's IAM policy allows it AND the connection's tool permissions allow it.
- Commands that remove resources (e.g. terminate an instance) are a separate tool with their own permission.
- Write tools through the Satellite: section 7.8.

### 7.4 Connect AWS: steps

In Resolve [aws.md]:
1. Log in to ResolveAI. Open the AWS Integration (`https://agent.resolve.ai/integrations/aws/connect`).
2. **Add Connection**.
3. **View Instructions** shows a guide with custom instructions for the account.

In AWS, read role [aws.md]:
1. Create IAM role `resolve-access-role`.
2. Trust relationship: target account (from Resolve UI). External ID: an ID of your choosing.
3. Attach managed policies:
   - `SecurityAudit`
   - `CloudWatchReadOnlyAccess`
   - `AmazonRDSReadOnlyAccess`
   - `IAMReadOnlyAccess`
4. Copy the Role ARN and the External ID into Resolve.

Sample trust policy (verbatim from the doc, with `<id>` as the External ID placeholder):
```json
{"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Principal": {"AWS": "arn:aws:iam::590183716134:root"}, "Action": "sts:AssumeRole", "Condition": {"StringEquals": {"sts:ExternalId": "<id>"}}}]}
```
[aws.md]

Optional write role [aws.md]:
1. Create a second role, e.g. `resolve-write-role`.
2. Same trust policy and same External ID as the read role. "Resolve sends one External ID for both roles."
3. Attach a policy with only the needed actions, limited by ARN.

| Task | CLI command | IAM permission |
|---|---|---|
| Open an AWS Support case (needs Business Support+) | `support create-case` | `support:CreateCase` |
| Scale an ECS service | `ecs update-service` | `ecs:UpdateService` |
| Scale an Auto Scaling group | `autoscaling update-auto-scaling-group` | `autoscaling:UpdateAutoScalingGroup` |
| Restart an EC2 instance | `ec2 reboot-instances` | `ec2:RebootInstances` |
| Restart an RDS database | `rds reboot-db-instance` | `rds:RebootDBInstance` |
| Change Lambda memory or timeout | `lambda update-function-configuration` | `lambda:UpdateFunctionConfiguration` |

[aws.md]
- Using the read role for writes is possible but "every read runs with write permissions". A separate role lets AWS refuse disallowed writes. [aws.md]

Resolve connection fields [aws.md]:

| Field | Meaning |
|---|---|
| Name | e.g. "Production AWS" |
| Region(s) | One or more target regions |
| External ID | Shared with the trust policy |
| Role ARN | The read role ARN |
| CloudWatch Log Group Allow List | Restricted list of log group names Resolve may query |
| Write role ARN (optional) | Empty = read-only connection |

### 7.5 Tool permissions (AWS commands)

- Set on the AWS integration (`https://agent.resolve.ai/integrations/aws/edit`), for the org or one team. "Until AWS moves into Tool permissions, this section appears as Command policy." [aws.md]
- "A connection without tool permissions can't run any write commands." [aws.md]

Command classes and the permissions available for each [aws.md]:

| Class | Examples | Permissions |
|---|---|---|
| Read | `describe-instances`, `get-metric-data` | Always allow, or Blocked |
| Write | `update-service`, `update-auto-scaling-group` | Blocked, Needs approval, or Always allow |
| Destructive | `terminate-instances`, `delete-bucket` | Blocked, Needs approval, or Always allow |

Rules [aws.md]:
- Add per-command rules under **Rules**. A rule matches `service:operation`, with `*` as a wildcard (e.g. `ec2:reboot-*`).
- Most specific rule wins. If two rules match equally, the less permissive one wins.
- Rules can only block reads.
- Only a rule naming the exact operation can make a destructive command more permissive than its class.
- **Test a command** box shows what Resolve would do with a given command.

### 7.6 CloudWatch alarms as an alert source

- Once connected, Resolve ingests CloudWatch alarm state transitions as alerts. [aws.md]
- Setup: confirm alarms in Investigations > Alerts; in the team's Alerts configuration, create a filter (severity, alarm name, service); open the saved filter, enable **auto-investigate**, pick a mode (**Triage**, **Adaptive**, or **Always deep investigate**). [aws.md]
- For automatic replies in Slack or MS Teams: add the channel and set its channel type to **Alert**. [aws.md]
- Full filter and mode docs are in `auto-investigations.md` and `alert-investigation-modes.md` (not in R3). [aws.md]

### 7.7 Athena and other S3 notes

- Athena is a separate integration step (section 8). [aws.md]

### 7.8 CloudWatch through the Satellite

- Use when the AWS resources are in a private VPC that Resolve cannot reach. Satellite must already be installed. [aws.md]
- Kubernetes Secret (static keys): `accessKeyId`, `secretAccessKey`, with CloudWatch read access. Name `cloudwatch-resolve-credentials`. [aws.md]
- Values:
  ```yaml
  integrations:
    cloudwatchOnPrem:
      type: cloudwatch
      create: true
      secretName: "cloudwatch-resolve-credentials"
      connection:
        region: us-east-1
        logGroupName: "/aws/lambda/my-function"   # optional
  ```
  [aws.md]
- Apply with `helm upgrade --install resolve-satellite oci://... --values resolve-values.yaml`. [aws.md]
- Write tools through the Satellite: Satellite **v1.1.65** or later, with the write role set as `writeRoleArn` in the Satellite configuration. [aws.md]
- CONFLICT / UNCLEAR: the main AWS flow avoids long-lived credentials (role assumption with External ID). The Satellite path uses static access keys in a Secret. The doc does not describe role assumption for the Satellite path. See section 19.

---

## 8. AWS Athena

### 8.1 Purpose

- Query data with Athena: CloudTrail audit logs, VPC Flow Logs, ALB access logs, and other operational data in S3. [aws-athena.md]
- AWS has no read-only Athena managed policy. A custom inline policy is needed on the Resolve IAM role. [aws-athena.md]

### 8.2 Inline policy (verbatim)

Attach to `resolve-access-role` [aws-athena.md]:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {"Sid": "AthenaQueryAccess", "Effect": "Allow",
     "Action": ["athena:StartQueryExecution","athena:GetQueryExecution","athena:GetQueryResults","athena:StopQueryExecution","athena:ListDatabases","athena:ListDataCatalogs","athena:ListTableMetadata","athena:ListWorkGroups","athena:GetWorkGroup"],
     "Resource": "*"},
    {"Sid": "GlueReadOnly", "Effect": "Allow",
     "Action": ["glue:GetDatabase","glue:GetDatabases","glue:GetTable","glue:GetTables","glue:GetPartitions"],
     "Resource": "*"},
    {"Sid": "AthenaQueryResultsAccess", "Effect": "Allow",
     "Action": ["s3:GetBucketLocation","s3:GetObject","s3:ListBucket","s3:PutObject","s3:ListMultipartUploadParts","s3:AbortMultipartUpload","s3:ListBucketMultipartUploads"],
     "Resource": ["arn:aws:s3:::aws-athena-query-results-*","arn:aws:s3:::aws-athena-query-results-*/*"]}
  ]
}
```

Notes from the doc [aws-athena.md]:
- Athena actions allow read-only SQL and database/table discovery. Resolve enforces that only `SELECT`, `SHOW`, `DESCRIBE`, `EXPLAIN` run.
- Glue read-only actions are needed because Athena uses the Glue Data Catalog for table metadata.
- `s3:PutObject` is scoped to the Athena query-results bucket only. Adjust the ARN if the results bucket uses another naming pattern.

### 8.3 Workgroup

- The Athena workgroup (typically `primary`) must have a **default query results S3 location**. Without it, queries fail. [aws-athena.md]
- Console: Amazon Athena > Workgroups > select workgroup > Edit > set Query result location (example `s3://aws-athena-query-results-ACCOUNT_ID-REGION/`) > Save. [aws-athena.md]

### 8.4 Safety guardrails

- IAM role permissions are read-only for Athena execution. [aws-athena.md]
- Read-only SQL only: `SELECT`, `SHOW`, `DESCRIBE`, `EXPLAIN`. DDL and DML (`CREATE`, `DROP`, `INSERT`, etc.) blocked. [aws-athena.md]
- 60-second timeout: queries running longer are cancelled. [aws-athena.md]
- 100 GB scan limit: queries scanning more are cancelled. [aws-athena.md]
- 1,000 row result limit. [aws-athena.md]

### 8.5 Gap

- UNCLEAR: the S3 read permissions (`s3:GetObject`, `s3:ListBucket`) are scoped to the results bucket only. The doc does not say how Athena reads the source data bucket that holds CloudTrail, VPC Flow or ALB logs. See section 19.

---

## 9. GCP

### 9.1 Read tools

- Search Cloud Logging log entries and list log names.
- Query Cloud Monitoring metrics, including PromQL and MQL. List a project's metrics and label values.
- List and get Cloud Trace traces.
- List Error Reporting error groups.
- List alerting policies and alerts.
- List dashboards and read their widgets and queries.
- List and get Personalized Service Health incidents.
- Run BigQuery queries, and list datasets, tables and table schemas.
- Run read-only gcloud commands across Google Cloud services. Only on a GCP connection deployed on the Satellite with `cli.enabled: true` (Option 3).
[gcp.md]

Note: a GCP connection has one Project ID for metrics, alerts and dashboards. Log search uses `resourceNames`. [gcp.md]

### 9.2 Three authentication options

#### Option 1: Service Account (SA) key

Prerequisites: permission to create a service account in Google Cloud; permission to create an integration in Resolve. [gcp.md]

In Google Cloud:
1. Create a service account (`https://console.cloud.google.com/iam-admin/serviceaccounts/create`).
2. Grant `roles/logging.viewer` on the projects, folders or organizations whose logs you want. A folder or org grant covers child projects. For metrics, alerts and dashboards, also grant `roles/monitoring.viewer` on the SA's project.
3. Create a private key, type **JSON**, copy it.

In Resolve:
4. Integrations > **GCP** (`https://agent.resolve.ai/integrations/gcp/connect`) > **Add Connection**. Name (e.g. `GCP Prod`), environments (e.g. `production`, `staging`).
5. Resource Names: `projects/PROJECT_ID`, `folders/FOLDER_ID`, `organizations/ORG_ID`, or a specific log bucket view. A folder or org entry covers every log project under it, including future ones (log search only).
6. **Authentication**: choose **Service Account Key**, paste the whole JSON into *Service Account Key JSON*. Save. Verify with **Check Health**.

[gcp.md]

#### Option 2: Workload Identity Federation (AWS to GCP)

- Resolve's workload runs on AWS and authenticates to the GCP project with its AWS identity. No long-lived private key. Resolve stores only the federation config JSON and the project ID. Recommended if static SA keys are disallowed. [gcp.md]

In Google Cloud [gcp.md]:
1. Create a Workload Identity Pool (IAM & Admin > Workload Identity Federation) or reuse one.
2. Add an AWS provider. Resolve support provides the AWS account ID and IAM role ARN to trust.
3. Create or choose an SA to impersonate. Grant `roles/logging.viewer` (log scope) and `roles/monitoring.viewer` on the Project ID's project.
4. Grant the pool principal `roles/iam.workloadIdentityUser` on that SA.
5. From the provider page, **Download config**. The JSON has `"type": "external_account"`. Note the GCP Project ID.

In Resolve [gcp.md]:
6. Add the GCP connection (as Option 1, steps 4 to 5).
7. **Authentication**: choose **Workload Identity Federation**. Paste the JSON into *Workload Identity Config JSON*, enter **Project ID**. Save, Check Health.

#### Option 3: Workload Identity Federation (Satellite Kubernetes Service Account)

- The Satellite pod mints GCP tokens inside the cluster, as its KSA, via WIF with Kubernetes. No GCP SA key anywhere. No external identity trusted in the org. No secret material leaves the cluster. [gcp.md]
- Works with GKE (issuer URLs public, including private clusters) and other clusters whose OIDC issuer GCP can reach. [gcp.md]
- Only the credential-config-file method is supported. GKE metadata-server auto-discovery (plain ADC with no config) is not. [gcp.md]
- Prerequisites: permission to create a WIF pool; a running Satellite in a K8s cluster; access to Helm values. [gcp.md]

In the cluster [gcp.md]:
1. Find the KSA name and namespace. Default: the Helm chart creates an SA named after the release. Command: `kubectl get statefulset -n SATELLITE_NAMESPACE -l app.kubernetes.io/name=satellite -o jsonpath='{.items[0].spec.template.spec.serviceAccountName}'`.
2. Get the OIDC issuer URL: `kubectl get --raw /.well-known/openid-configuration | jq -r .issuer`.

In Google Cloud [gcp.md]:
3. Create the pool and provider. `gcloud iam workload-identity-pools create resolve-satellite-pool --location=global`, then `gcloud iam workload-identity-pools providers create-oidc resolve-satellite-provider --location=global --workload-identity-pool=resolve-satellite-pool --issuer-uri=ISSUER_URL_FROM_STEP_2 --attribute-mapping="google.subject=assertion.sub"`.
4. Grant `roles/logging.viewer` (log scope) to the federated principal, and `roles/monitoring.viewer` on the `projectId` project. Principal:
   `principal://iam.googleapis.com/projects/PROJECT_NUMBER/locations/global/workloadIdentityPools/resolve-satellite-pool/subject/system:serviceaccount:SATELLITE_NAMESPACE:SATELLITE_KSA_NAME`
   Alternative: grant a GCP SA and add `--service-account=THAT_GSA_EMAIL` in step 5.
5. Generate the credential config:
   ```
   gcloud iam workload-identity-pools create-cred-config \
     projects/PROJECT_NUMBER/locations/global/workloadIdentityPools/resolve-satellite-pool/providers/resolve-satellite-provider \
     --credential-source-file=/var/run/secrets/resolve-gcp-wif/token \
     --credential-source-type=text \
     --output-file=credential-config.json
   ```
   The `--credential-source-file` must match the mount path in step 6.

In Satellite Helm values [gcp.md]:
6. Projected token volume (top-level `volumes` and `volumeMounts`):
   ```yaml
   volumes:
     - name: gcp-wif-token
       projected:
         sources:
           - serviceAccountToken:
               path: token
               expirationSeconds: 3600
               audience: https://iam.googleapis.com/projects/PROJECT_NUMBER/locations/global/workloadIdentityPools/resolve-satellite-pool/providers/resolve-satellite-provider
   volumeMounts:
     - name: gcp-wif-token
       mountPath: /var/run/secrets/resolve-gcp-wif
       readOnly: true
   ```
   The token audience is the full provider resource name, prefixed with `https://iam.googleapis.com/`.
7. Integration:
   ```yaml
   integrations:
     gcp:
       type: gcp
       create: true
       connection:
         projectId: YOUR_PROJECT_ID          # used for metrics, alerts, dashboards API calls
         cli:
           enabled: true                     # optional: read-only gcloud commands with this identity's IAM permissions
         resourceNames:                      # log containers; folder/org entry covers all log projects under it
           - folders/YOUR_FOLDER_ID
         workloadIdentityConfigJson: |
           {
             "type": "external_account",
             "audience": "//iam.googleapis.com/projects/PROJECT_NUMBER/locations/global/workloadIdentityPools/resolve-satellite-pool/providers/resolve-satellite-provider",
             "subject_token_type": "urn:ietf:params:oauth:token-type:jwt",
             "token_url": "https://sts.googleapis.com/v1/token",
             "credential_source": {"file": "/var/run/secrets/resolve-gcp-wif/token"}
           }
   ```
   The config file "contains no secret material", so it is safe in Helm values.
8. Apply volume and integration changes together in one `helm upgrade`. The connection appears in Integrations once the Satellite registers it. Verify with **Check Health**.

Warning [gcp.md]: `workloadIdentityConfigJson` must reach the Satellite as a **string**; use the `|` block scalar. Do not deliver it as a raw JSON file in a Kubernetes Secret. The Satellite parses mounted secret files as YAML, so a bare JSON file becomes an object, and GCP auth is "silently skipped (all calls fail with 401)".

### 9.3 Project scope summary

- `resourceNames` (log search): `projects/`, `folders/`, `organizations/`, or a log bucket view. Folder and org entries include future child projects.
- `projectId` (metrics, alerts, dashboards, BigQuery context): one project per connection.
- `cli.enabled` (Satellite only): read-only gcloud commands. [gcp.md]

---

## 10. Azure

### 10.1 Scope and tools

- Read-only access to Azure Monitor logs and metrics, Application Insights telemetry, alerts, and Microsoft Entra sign-in and audit logs. Azure Commercial Cloud only. [azure.md]
- Read tools:
  - Run KQL queries on Log Analytics workspaces.
  - Query Azure Monitor metrics and list the metrics a resource publishes.
  - List Azure Monitor alerts, and metric and log search alert rules.
  - List resources and get a resource's configuration.
  - List shared dashboards and workbooks, and read the queries behind them.
[azure.md]

### 10.2 Prerequisites

- In Microsoft Entra: Application Developer, Cloud Application Administrator, or Application Administrator (to create an app registration and client secret). [azure.md]
- In Azure: Owner, User Access Administrator, or Role Based Access Control Administrator on each subscription or resource group granted. [azure.md]

### 10.3 Azure steps

1. Create the app registration: Microsoft Entra ID > App registrations > New registration. Choose **Accounts in this organizational directory only**. Leave the redirect URI empty. Copy the **Directory (tenant) ID** and **Application (client) ID** from Overview. [azure.md]
2. Create the client secret: Certificates & secrets > Client secrets > New client secret. Copy the **Value**, not the **Secret ID**. Shown once. [azure.md]
3. Grant roles on each subscription or resource group: Access control (IAM) > Add > Add role assignment.
   - **Monitoring Reader**: Azure Monitor metrics and alerts.
   - **Log Analytics Reader**: log queries and Application Insights telemetry.
   - Warning: Log Analytics workspaces are often in another subscription. Grant Log Analytics Reader on the workspace subscription too, or log queries come back empty. [azure.md]

### 10.4 Connect: Resolve UI

- Integrations > **Azure** (`https://agent.resolve.ai/integrations/azure/connect`) > **Add Connection**. Name (e.g. `Azure Prod`), environments. [azure.md]
- Fields [azure.md]:
  - Directory (tenant) ID, Application (client) ID.
  - Client Secret: the Value from step 2.
  - Subscription IDs: from the Subscriptions page.
  - Optional **Resource Groups**: narrows reads to named groups in the first subscription. Set when roles were granted at resource-group scope.
  - Optional **Log Analytics workspace IDs**: workspaces to search, including any holding Entra sign-in and audit logs.
- Save, then **Check Health**. [azure.md]

### 10.5 Connect: Satellite

- Use when Azure data is behind a private network, or the client secret must not leave the environment. "Only the tenant, client and subscription identifiers reach ResolveAI." [azure.md]
- Secret `azure-credentials`, key `clientSecret`. [azure.md]
- Values:
  ```yaml
  integrations:
    azure-main:
      type: azure
      create: true
      secretName: azure-credentials
      connection:
        tenantId: "<Directory (tenant) ID>"
        clientId: "<Application (client) ID>"
        subscriptionIds:
          - "<subscription id>"
        # resourceGroups: []
        # logAnalyticsWorkspaceIds: []
  ```
  [azure.md]
- Apply with `helm upgrade --install resolve-satellite ...`. Verify with **Check Health** on the Azure integration. [azure.md]

---

## 11. Kubernetes integration

- Gives read-only access to clusters through the Satellite. Resolve runs read-only `kubectl` commands inside the cluster. [kubernetes.md]
- Installing the Satellite in a cluster connects that cluster. No separate step. [kubernetes.md]
- Read tools [kubernetes.md]:
  - List and describe resources: pods, deployments, nodes, events.
  - Read container logs.
  - Show resource usage (`kubectl top`). Needs Metrics Server and the extra RBAC rule for `metrics.k8s.io` (`pods`, `nodes`; verbs `get`, `list`) in `customRbacRules`. [resolve-satellite.md]
- Namespace filter: `connection.namespaceIncludeList`. Audit logging: `connection.enableAuditLogging`. Team scoping: `integrationScopes`. [resolve-satellite.md]
- Multi-cluster: kubeconfig per cluster (section 1.6 and 1.13) or AKS (section 3). [resolve-satellite.md, satellite-on-aks.md]
- Standard RBAC is read-only: the Satellite "does not write to the Kubernetes API server". [resolve-satellite.md]

---

## 12. Grafana (on-prem)

### 12.1 Purpose and tools

- One Grafana integration covers all Grafana data sources (Loki, Prometheus, Tempo, etc.). Connect Grafana and "all its data sources are seamlessly integrated". [grafana-on-prem.md]
- Prerequisite: Satellite installed. [grafana-on-prem.md]
- Read tools [grafana-on-prem.md]:
  - Search dashboards and read their panels and queries.
  - List data sources and query metrics, logs, SQL, and Zabbix data sources.
  - Get an alert rule and its firing history.
  - List Grafana IRM alert groups, teams, users, schedules and shifts; get who is on call.
  - Read annotations as change events (deployments, config changes).

### 12.2 Service account token

- Create a service account in Grafana if none exists. [grafana-on-prem.md]
- Option 1, UI (recommended): Grafana docs "add a token to a service account". [grafana-on-prem.md]
- Option 2, API:
  1. Create the SA: `POST http://<grafana-instance>/api/serviceaccounts` with `Authorization: Bearer <auth-api-key>` and body `{"name":"resolve-service-account", "role":"Viewer", "isDisabled": false}`. Response includes the SA `id`.
  2. Create a token: `POST http://<grafana-instance>/api/serviceaccounts/<id>/tokens` with body `{"name":"resolve-access-key", "role":"Viewer"}`. Response: `{"id":1,"name":"resolve-access-key","key":"..."}`. The key is not shown again.
  - Grafana Enterprise may need extra RBAC permissions for some endpoints. Grafana Cloud can use a Bearer token. [grafana-on-prem.md]

### 12.3 Satellite configuration

1. Secret (key `token`, must be the top-level key):
   ```yaml
   apiVersion: v1
   kind: Secret
   type: Opaque
   metadata:
     name: grafana-resolve-access-token
   stringData:
     token: "<your grafana token>"
   ```
   Apply with `kubectl apply -f grafana-resolve-access-token.yml`. [grafana-on-prem.md]
2. Values:
   ```yaml
   integrations:
     grafanaIntegration:
       type: grafana
       create: true
       secretName: "grafana-resolve-access-token"
       connection:
         useGrafanaProxy: true
         url: "<your grafana URL>"
         linksDomainOverride: "<your grafana URL for external links>"   # optional
   ```
   [grafana-on-prem.md]
3. Deploy command as written in the doc: `helm upgrade --install oci://registry-1.docker.io/resolveaihq/satellite-chart --version <LatestChart> --values resolve-values.yaml --set image.tag=<LatestImage>`. The command gives no release name, unlike other pages ("resolve-satellite"). CONFLICT / doc gap. [grafana-on-prem.md]
4. The integration instance is created automatically after deploy. Check Grafana on the Integrations page. [grafana-on-prem.md]

Other Grafana config in R3 (resolve-satellite.md example, different key set): `integrations.grafanaOnPrem` with `connection.url`, `connection.alertScrapingEnabled: true` (ingests Grafana AlertManager alerts), `domainAllowList`, `integrationScopes`. [resolve-satellite.md]

### 12.4 Alert webhook (Grafana to Resolve)

- Applies if Grafana manages the alerts. Direct AlertManager or Loki webhooks are set up in each platform's own guide. [grafana-on-prem.md]
- Steps [grafana-on-prem.md]:
  1. Open the Grafana integration in Resolve.
  2. Scroll to the **Webhooks** section. Click **Edit**.
  3. Click the **+** to add a webhook token. Click **Save**.
  4. In Grafana Cloud, add a webhook integration (contact point) with the instructions shown, and create a **Notification Policy**.
- UNCLEAR: step 4 is written for Grafana Cloud. The webhook URL and token format are not shown in R3. See section 19.
- Two alert paths exist: the webhook (above) and AlertManager scraping (`alertScrapingEnabled: true`, `resolve-satellite.md`). [grafana-on-prem.md, resolve-satellite.md]

---

## 13. Elasticsearch (on-prem)

### 13.1 Tools

- Search logs and other documents with Query DSL or ES|QL.
- Get a document by ID.
- Query metrics.
- Search APM spans, get traces, and aggregate spans over time.
- List indices, and get their mappings and shards.
[elasticsearch-on-prem.md]

### 13.2 Create a read-only API key

Prerequisite: a service account (Elastic docs link). Then an API key with read-only permissions. [elasticsearch-on-prem.md]

Option 1, UI (recommended) [elasticsearch-on-prem.md]:
1. Stack Management > API Keys > **Create API Key**.
2. Name, e.g. `resolve-api-access`.
3. Under **Control security privileges**, add this role descriptor:
   ```json
   {"resolveai-role": {
     "cluster": ["cluster:monitor/main", "cluster:monitor/stats", "cluster:monitor/state"],
     "indices": [{"names": ["*"], "privileges": ["read", "view_index_metadata", "monitor"]}]
   }}
   ```

Option 2, REST API [elasticsearch-on-prem.md]:
- `PUT https://[ELASTIC_HOSTNAME]:9200/_security/api_key` with basic auth `elastic:ELASTIC_PASSWORD`, body `{"name":"resolve-ai-api-access"}`.
- The response includes `"encoded"`: the token to copy. Cannot be retrieved later.
- The example body contains only `name`, with no role descriptor. UNCLEAR whether the REST-created key is read-only. The doc's read-only statement is for the UI path. The example command is also malformed (missing closing quote and brace). See section 19.

### 13.3 Satellite configuration

1. Secret, with the API key as top-level key `token`:
   ```yaml
   apiVersion: v1
   kind: Secret
   type: Opaque
   metadata:
     name: elasticsearch-resolve-access-token
   stringData:
     token: "<your elasticsearch API Key>"
   ```
   "the structure of the secret is important". [elasticsearch-on-prem.md]
2. Values:
   ```yaml
   integrations:
     elasticsearchIntegration:
       type: elasticsearch
       create: true
       secretName: "elastic-resolve-access-token"
       connection:
         url: "<your elastic server>"
   ```
   Note: the secret name in the Secret example is `elasticsearch-resolve-access-token`, but `secretName` here is `elastic-resolve-access-token`. CONFLICT (name mismatch in the same page). [elasticsearch-on-prem.md]
3. Deploy command: `helm upgrade --install oci://registry-1.docker.io/resolveaihq/satellite-chart --version <LatestChart> --values resolve-values.yaml --set image.tag=<LatestImage>`. No release name is given. [elasticsearch-on-prem.md]
4. An integration instance is created automatically. Verify on the Integrations page, Elasticsearch. [elasticsearch-on-prem.md]

Other Elasticsearch config (resolve-satellite.md example): `connection.url` plus `connection.indexAllowList` (list of index patterns, e.g. `application-logs-*`, `system-logs-*`), which limits index access for log queries. [resolve-satellite.md]


---

## 14. Temporal

### 14.1 How it works

- Resolve runs Temporal CLI commands against the Temporal frontend over gRPC. [temporal.md]
- Commands run from the **Satellite** in every case. The Satellite is required even for Temporal Cloud. [temporal.md]
- Three auth modes: Temporal Cloud (API key over TLS), mTLS (client certificate, Cloud or self-hosted), self-hosted with no auth (plaintext gRPC inside the network). [temporal.md]

### 14.2 Read tools

- List and describe workflows, task queues, schedules and namespaces.
- Show workflow event history.
- Count workflows matching a query.
- Get a running workflow's stack trace.
[temporal.md]

### 14.3 Write tools

- Cancel a workflow.
- Pause or unpause a schedule.
- Terminate a workflow.
- Reset a workflow.
[temporal.md]

- Turn on with `allowWrites` on the connection. "Resolve writes only to connections that set it, and only to the namespaces listed on that connection." [temporal.md]
- Permissions per tool: Tool permissions (`tool-permissions.md`, not in R3). [temporal.md]

### 14.4 Temporal Cloud (API key)

Prerequisites [temporal.md]:
- Satellite `v1.1.35+` with egress to Temporal Cloud (example `*.tmprl.cloud:7233`).
- Temporal Cloud API key. Needs read access to the namespaces; write access only if write tools are on.
- gRPC endpoint: `<namespace>.<account>.tmprl.cloud:7233`.
- Namespaces in form `<namespace>.<account>`.

Values [temporal.md]:
```yaml
integrations:
  temporalIntegration:
    type: temporal
    create: true
    connection:
      address: <temporal-cloud-grpc-endpoint>
      namespaces:
        - <namespace>.<account>      # first entry is the default namespace
      apiKey: <temporal-cloud-api-key>   # enables TLS + API-key authentication
      allowWrites: true              # optional: turns on write tools
```

| Field | Required | Description |
|---|---|---|
| `address` | Yes | Temporal Cloud gRPC endpoint |
| `namespaces` | Yes (min 1) | Namespaces Resolve may target. First is default |
| `apiKey` | Yes (Cloud) | Enables TLS and API-key auth |
| `allowWrites` | No | Write tools. Needs Satellite `v1.1.52`+ and write access to the namespaces |

- "The API key is stored encrypted and is used only to authenticate Resolve's requests to Temporal." TLS turns on automatically when an API key is present. [temporal.md]
- Apply the config and restart the Satellite. [temporal.md]
- CONFLICT / UNCLEAR: the example puts `apiKey` inline in the values file. The Satellite pages recommend Kubernetes Secrets for credentials (`resolve-satellite.md`). The doc does not say where the "encrypted" key is stored. See section 19.

### 14.5 Self-hosted (no auth)

- Satellite must reach the Temporal frontend (example `temporal-frontend.temporal.svc.cluster.local:7233`). [temporal.md]
- No API key. Values: `address`, `namespaces` (first = default), `allowWrites` (optional). [temporal.md]
- Restart the Satellite after applying. [temporal.md]

### 14.6 mTLS (client certificate)

- Use for a Temporal frontend that requires mutual TLS. Works for Temporal Cloud (certificate auth) and self-hosted. Satellite `v1.1.36+`. [temporal.md]
- Do NOT also set `apiKey`. API-key and mTLS auth are mutually exclusive. [temporal.md]
- Needs a client certificate and private key (PEM) from a CA the frontend trusts. Plus the server CA (PEM) if private CA. [temporal.md]
- Values, with secret-mounted files (recommended; the private key never leaves the Satellite):
  ```yaml
  integrations:
    temporalIntegration:
      type: temporal
      create: true
      connection:
        address: <temporal-grpc-endpoint>
        namespaces:
          - <namespace>
        remoteConfigKey: temporalIntegration   # selects the client-cert config
        tlsServerName: <server-name>           # optional SNI override
        allowWrites: true
      httpAgentClientCertPath: /etc/secrets/temporal/client.crt
      httpAgentClientKeyPath: /etc/secrets/temporal/client.key
      httpAgentCertificatePath: /etc/secrets/temporal/ca.crt   # only if private CA
  ```
  [temporal.md]
- Inline PEM via `httpAgentClientCert`, `httpAgentClientKey`, `httpAgentCertificate` is also supported. [temporal.md]
- TLS turns on automatically when a client cert is present. [temporal.md]
- Field notes: `remoteConfigKey` is required and "selects the Satellite client-cert config (`httpAgentClient*`) to present over mTLS." `tlsServerName` optional. [temporal.md]

### 14.7 Verify and troubleshoot

- Health check is two steps: (1) liveness: Temporal CLI available on the Satellite; (2) connectivity: Satellite reaches Temporal for the first configured namespace, using the configured auth. Both must pass. [temporal.md]

| Symptom | Likely cause | Resolution |
|---|---|---|
| Auth or connectivity fails (Cloud) | Bad or expired API key, wrong endpoint, no egress | Check key, `address`, egress to Temporal Cloud |
| mTLS handshake fails | Wrong or expired client cert or key, Temporal does not trust the CA | Check cert/key and CA trust. Set `tlsServerName` if the cert name differs from the address host |
| Health check fails at connectivity | Satellite cannot reach frontend | Check `address` and network policy for gRPC |
| `Namespace '<name>' is not allowed for this integration` | Namespace not in config | Add it to `namespaces` |
| `Temporal writes are not enabled in this satellite's configuration for this connection` | `allowWrites` not set | Set `allowWrites: true` and restart the Satellite |

[temporal.md]

---

## 15. MCP integrations (Resolve as MCP client)

### 15.1 Transports

- Streamable HTTP (MCP spec 2025-03-26). [mcp-integrations.md]
- HTTP with SSE (MCP spec 2024-11-05). [mcp-integrations.md]

### 15.2 Server requirements (JSON-RPC methods)

The server MUST implement two methods [mcp-integrations.md]:

**`tools/list`**: discovery.
- Called on first connect and "periodically thereafter". If it fails or returns an empty list, the integration appears unhealthy and no tools are available. [mcp-integrations.md]
- Fields Resolve uses [mcp-integrations.md]:
  - `name` (required): unique identifier.
  - `description` (required): injected into agent prompts to choose tools.
  - `inputSchema` (recommended): JSON Schema. Defaults to empty object if omitted.
- Read/write classification uses the `readOnlyHint` and `destructiveHint` annotations. `title` and `outputSchema` are accepted but unused.

**`tools/call`**: invocation. Request: `{"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "get_weather", "arguments": {"location": "New York"}}}`. Response must follow the standard MCP `tools/call` format. [mcp-integrations.md]

### 15.3 Hosting

- MCP servers must be remotely hosted to integrate. [mcp-integrations.md]
- Provider-hosted: examples Linear MCP, Atlassian MCP. Resolve keeps an **allowlist of trusted MCP servers**. Adding one needs support. [mcp-integrations.md]
- Self-hosted: run in your environment and connect through the Satellite. [mcp-integrations.md]

### 15.4 Authentication methods

| Method | `authMethod` value | Description |
|---|---|---|
| Token | `token` | `Authorization: Bearer <token>` |
| OAuth | `oauth` | OAuth 2.0 flow. Public MCP integrations only. Use a service account for shared org access |
| OIDC | `oidc` | Client credentials with an external OIDC provider (e.g. Microsoft Entra) |
| Custom | `custom` | Custom header name and value |
| None | `none` | No auth |

- `authMethod` must be one of `token`, `oauth`, `oidc`, `custom`, `none`. If omitted, defaults to `token`. [mcp-integrations.md]
- Satellite Helm enum (in the reference) is `token, oidc, custom, none`. `oauth` is configured only in the UI. [mcp-integrations.md]

### 15.5 Tool permissions and read/write detection

- Resolve checks whether each tool reads or writes at connect time, and again when the server changes the tool. Result is visible and editable under Tool permissions on the MCP integration (`https://agent.resolve.ai/integrations/mcpIntegration/edit`). [mcp-integrations.md]
- Write tools "let Resolve perform actions in your integrations, such as creating a ticket". [mcp-integrations.md]
- Permissions reference: `tool-permissions.md` (not in R3). [mcp-integrations.md]

### 15.6 Public MCP integrations

- Connect at `https://agent.resolve.ai/integrations/mcpIntegration/connect`. [mcp-integrations.md]
- Example: Devin, server `https://mcp.devin.ai/mcp`. [mcp-integrations.md]
  - Org-scoped service-user key: **Token** (`token`). Sent as `Authorization: Bearer <key>`.
  - Enterprise or personal key: Devin also needs an `X-Org-Id` header. The token method sends only `Authorization`, so use **Custom** (`custom`) with both headers:
    ```
    Authorization: Bearer <key>
    X-Org-Id: <Devin org id>
    ```
  - Use a service-user key (`cog_...`) rather than a legacy `apk_` key if agents should open Devin sessions, not only read wiki docs.
- Devin's guide: `docs.devin.ai/work-with-devin/devin-mcp`. [mcp-integrations.md]

### 15.7 Self-hosted in the VPC (Satellite)

Full config reference [mcp-integrations.md]:
```yaml
integrations:
  <integration-name>:
    type: mcpIntegration
    create: true
    connection:
      mcpServerUrl: <string>          # required. e.g. http://mcp-server.internal:8000/sse or .../mcp
      authMethod: <enum>              # token | oidc | custom | none. Default: token
      token: <string>                 # required when authMethod is "token" (no "Bearer " prefix)
      toolCallTimeoutMs: <number>     # optional. default 30000, max 300000
      oidcAuthData:                   # required when authMethod is "oidc"
        clientId: <string>
        clientSecret: <string>
        externalOidcProviderUrl: <string>   # token endpoint URL
        externalOidcParameters:       # optional
          microsoftEntraApplicationId: <string>
          scope: <string>
          audience: <string>
      customAuthData:                 # required when authMethod is "custom"
        headerName: <string>          # e.g. Authorization, X-API-Key
        authSchema: <string>          # JSONPath to the header value, e.g. $.token
    secret:                           # inline secrets: Helm creates a K8s Secret
      <key>: <value>
    secretName: <string>              # or: an existing K8s Secret
```

- Secret methods: `secret:` (Helm creates and mounts the Secret; simplest) or `secretName:` (existing Secret, e.g. from Vault or External Secrets Operator). Do not use both. If neither, no secrets are available at runtime. [mcp-integrations.md]
- Mechanics: Helm creates a K8s Secret from `secret:`, mounts it as files at `/etc/secrets/<integration-name>/`, and each key becomes a file. At runtime the secrets are merged into the connection object as top-level properties, so `$.token` resolves to the `token` key. [mcp-integrations.md]
- Path note: `resolve-satellite.md` says `/etc/secrets/<secret-name>/`. This page says `<integration-name>`. See section 19.

Auth examples [mcp-integrations.md]:
- **Token**: `authMethod: token`, `token: "my-secret-token-value"`. Satellite sends `Authorization: Bearer <token>`.
- **OIDC (client credentials)**: `authMethod: oidc`, `oidcAuthData` with `clientId`, `clientSecret`, `externalOidcProviderUrl: "https://login.microsoftonline.com/{tenant-id}/oauth2/v2.0/token"`, `externalOidcParameters` (`microsoftEntraApplicationId`, `scope` for non-Microsoft, `audience`). Satellite gets and refreshes tokens automatically (`client_credentials`).
- **Custom**: `authMethod: custom`, `customAuthData: {headerName: Authorization, authSchema: "$.token"}`, and `secret: {token: "Bearer my-secret-token-value"}`.
- **OAuth**: UI only for publicly accessible servers. OAuth flow (authorization, exchange, refresh) is automatic. No Satellite config.
- **None**: `authMethod: none`.

Deployment notes [mcp-integrations.md]:
1. `helm upgrade` after changing values.
2. Ensure the pod restarts: "the K8s Secret and ConfigMap are only re-mounted on pod restart". CONFLICT with `resolve-satellite.md` (see section 19).
3. Integration appears on the MCP Integrations page and should be healthy.

---

## 16. Integrations overview, environment matching, onboarding

### 16.1 Integrations overview

- ResolveAI integrates with the stack to query logs, metrics, traces, dashboards, code, infrastructure changes and more. This data powers every alert investigation. [integrations.md]
- Benefits (as stated): auto-investigate alerts with metrics, logs and dashboards; generate working theories with evidence; surface related anomalies and change events; reduce tool switching. [integrations.md]
- "Resolve only needs read-only access to ingest this data." (scoped to observability tools; write tools exist for other integrations, see sections 5, 7, 14). [integrations.md]
- Setup typically: an API token, the data source URL, and a list of environments or dashboards to include. [integrations.md]

### 16.2 Environment matching (rule)

- Data is grouped by environment. The environment name (e.g. `production`, `staging`, `us-west`) must match across the Satellite and observability tools. If names differ, Resolve cannot link alerts, logs and dashboards during investigations. [integrations.md]
- Satellite side: `environment` in values (section 1.3), and the Datadog example "match this environment name exactly with each integration". [resolve-satellite.md]
- GCP and Azure: each connection has an environments list (e.g. `production`, `staging`). [gcp.md, azure.md]

### 16.3 Connect an Integration (onboarding guide, part 2 of 5)

- Guided tour: Resolve Overview, then Connect an Integration, then Team Knowledge, Auto Investigations, Tuning Accuracy. [connect-an-integration.md]
- Prerequisites: a ResolveAI account; access credentials for primary tools (Grafana, Datadog, AWS, etc.); permission to create API tokens or service accounts. [connect-an-integration.md]
- Step 1, name the org: after logging in and selecting **Set up ResolveAI for your environment**. Colleagues with the same email domain can auto-join once the org exists. [connect-an-integration.md]
- Step 2, connect integrations. Recommended order [connect-an-integration.md]:
  1. Observability: logs, metrics, dashboards, traces, alerts.
  2. Code: Git integration.
  3. Infrastructure: AWS, GCP, Kubernetes.
  4. Knowledge: Confluence, Notion.
  5. Chat: Slack, MS Teams.
- Step 3, configure: name (e.g. `prod-grafana`) and connection details (instance URL, API token or OAuth). Deeper detail in the Integration Reference (`setup-and-integrations`, not in R3). [connect-an-integration.md]
- Step 4, start: once integrations show a green checkmark, click **Ask your first question**. Sample prompts: "What integrations are configured?", "Show me the most important services and their dependencies", "What were the most recent deployments?". [connect-an-integration.md]
- Pro tips: connect at least two integrations (e.g. Code plus Telemetry) to get the strongest insights, such as linking performance spikes to recent commits. Use descriptive names. Start with primary logging and monitoring. [connect-an-integration.md]
- Troubleshooting: connection failures (check API permissions and URL accessibility); missing tools (scroll the full list or ask for a custom integration). [connect-an-integration.md]

---

## 17. Workflows and extensibility (index only)

- `workflows-and-extensibility.md` lists two pages: Alert Webhooks (`alert-webhooks.md`, forward alerts from any source) and Temporal (section 14). [workflows-and-extensibility.md]
- Its intro says Resolve can be extended "to forward alerts from any source, connect orchestration platforms, and query Resolve over the REST API." No REST API details are in R3. [workflows-and-extensibility.md]

---

## 18. Numbers, limits and defaults (all R3 pages)

| Item | Value | Type | Source |
|---|---|---|---|
| Satellite CPU | 1 core | Requirement | `resolve-satellite.md` |
| Satellite memory | 8 GB | Requirement | `resolve-satellite.md` |
| Satellite base storage | 1 GB | Requirement | `resolve-satellite.md` |
| K8s collection interval | 5 min or 10 min (CONFLICT) | Default, configurable via ResolveAI contact | `resolve-satellite.md` |
| K8s namespace concurrency | 10 threads (configurable) | Default | `resolve-satellite.md` |
| Sharded poll size | 1 to 2 MiB per shard | Vendor claim | `resolve-satellite.md` |
| Request rate to K8s API | about 25 req/s | Vendor claim | `resolve-satellite.md` |
| Assumed cluster size | 1000 namespaces, 400 nodes, 10,000 pods | Vendor assumption | `resolve-satellite.md` |
| Long-lived Satellite connection | 30+ minutes | Stated | `resolve-satellite.md` |
| Resolve egress IP block | `18.97.138.16/29` (8 IPs) | Stated | `resolve-satellite.md` |
| DNS Tap listener port | 4444 | Config | `dns-tap.md` |
| ECS health endpoint | `:13131/live` (HTTP 200) | Stated | `satellite-on-ecs.md` |
| ECS default CPU | 1024 (1 vCPU) | Default | `satellite-on-ecs.md` |
| ECS default memory | 8192 MB | Default | `satellite-on-ecs.md` |
| ECS default DesiredCount | 1 | Default | `satellite-on-ecs.md` |
| ECS default LogLevel | `info` | Default | `satellite-on-ecs.md` |
| EFS storage cost | about $0.30/GB/month (Standard) | Vendor-stated | `satellite-on-ecs.md` |
| EFS access point UID/GID | 1000 | Stated | `satellite-on-ecs.md` |
| EFS mount targets wait | 2 to 3 minutes | Stated | `satellite-on-ecs.md` |
| Git emptyDir default size | 10Gi | Default | `git-on-satellite.md` |
| Git disk sizing | repo size × 1.5 to 2.0 | Practical baseline | `git-on-satellite.md` |
| Git size limits | none in docs-level config | Stated | `git-on-satellite.md` |
| Git commit signing minimum | Satellite v1.1.68 | Version | `git-on-satellite.md`, `satellite-on-ecs.md` |
| Git write-tool minimums | v1.1.28 / v1.1.48 / v1.1.56 | Version | `git-on-satellite.md` |
| GitLab token role for MR write | Developer | Stated | `git.md` |
| GitLab token role for read | Reporter | Stated | `git.md` |
| GitLab write scope | `api` (`write_repository` not sufficient) | Stated | `git.md` |
| GitLab read scopes | `read_repository` and `read_api` (both) | Stated | `git.md` |
| GitHub classic PAT scope | `repo` (private), `public_repo` (public-only) | Stated | `git.md` |
| AWS write-role example | `resolve-write-role` | Example name | `aws.md` |
| AWS Support actions | Business Support+ required | Stated | `aws.md` |
| Athena query timeout | 60 seconds | Guardrail | `aws-athena.md` |
| Athena scan limit | 100 GB | Guardrail | `aws-athena.md` |
| Athena result cap | 1,000 rows | Guardrail | `aws-athena.md` |
| MCP tool call timeout | default 30000 ms, max 300000 ms | Default and max | `mcp-integrations.md` |
| Temporal write minimum | Satellite v1.1.52 | Version | `temporal.md` |
| Temporal Cloud minimum | Satellite v1.1.35 | Version | `temporal.md` |
| Temporal mTLS minimum | Satellite v1.1.36 | Version | `temporal.md` |
| Satellite write-tools via AWS | v1.1.65 | Version | `aws.md` |
| Datadog supported sites | datadoghq.com, datadoghq.eu, us3.datadoghq.com, us5.datadoghq.com, ddog-gov.com | Stated | `satellite-on-ecs.md` |
| Satellite StatefulSet switch | v1.1.0 | Version | `resolve-satellite.md` |
| Azure Commercial only | Yes | Scope | `azure.md` |
| Audit tag | `"audit": true` | Log field | `resolve-satellite.md` |
| Kubelogin server app ID (AKS) | `6dae42f8-4368-4678-94ff-3960e28e3630` | Constant from doc | `satellite-on-aks.md` |
| AKS federated audience | `api://AzureADTokenExchange` | Constant from doc | `satellite-on-aks.md` |
| GCP token expiration (projected) | 3600 s | Example | `gcp.md` |
| GHE API base URL (GHE Server) | `/api/v3`, v2.5+ | Stated | `app-for-github.md` |
| GHE API base URL (Cloud) | `https://api.<org>.ghe.com` | Stated | `app-for-github.md` |

---

## 19. Contradictions and unclear points

### 19.1 Contradictions (CONFLICT)

1. **Kubernetes collection interval.** `resolve-satellite.md` gives "every 10 minutes (configurable)" in the data-sources FAQ, "Polling interval is 10 minutes (configurable)" in the performance FAQ, and "Kubernetes API reads occur every **5 minutes by default**" in the "How often" FAQ.
2. **Config reload.** `resolve-satellite.md`: the Satellite detects config changes through a file watcher, "no manual restarts required". `mcp-integrations.md`: Secrets and ConfigMaps "are only re-mounted on pod restart"; "ensure the satellite pod restarts". `temporal.md`: "Apply the updated configuration and restart the Resolve Satellite". `satellite-on-aks.md`: "Restart the pod after fixing the values".
3. **Secret mount directory.** `resolve-satellite.md`: `/etc/secrets/<secret-name>/`. `mcp-integrations.md`: `/etc/secrets/<integration-name>/`. `satellite-on-aks.md` uses `/etc/secrets/aks-prod-westus/kubeconfig`, where `aks-prod-westus` is the integration key (and the secret is inline).
4. **Standard ClusterRole content.** `resolve-satellite.md` lists Core, Workload controllers and CRDs (ArgoRollout, istioVirtualService, istioGateway), but its FAQ says Jobs and PVCs are collected. Jobs and PVCs are not in the category list. The AKS ClusterRole (`satellite-on-aks.md`) also adds KEDA `scaledobjects` and `networking.istio.io/*`, which the standard page does not mention. Verbs for the standard role are not stated.
5. **Whether source code is persisted.** `app-for-github.md`: "Source code is streamed from GitHub at runtime only and is not persisted or mirrored on ResolveAI's servers." `git.md`: Git on Cloud storage location is "Resolve-managed persistent storage". `git-on-cloud.md` does not say whether clones persist. The GitHub App FAQ scope is the GitHub App path; the Git on Cloud table is the general Git path. Scope is not stated clearly.
6. **Credentials and long-lived keys.** `aws.md` says the main AWS flow avoids long-lived credentials. The Satellite CloudWatch path uses static `accessKeyId` and `secretAccessKey` in a Secret, with no role-assumption path described.
7. **Temporal API key placement.** `temporal.md` examples put `apiKey` inline in values, while `resolve-satellite.md` and `git-on-satellite.md` say to keep credentials in Kubernetes Secrets. `temporal.md` says the key is "stored encrypted" without naming where.
8. **Elasticsearch secret name.** `elasticsearch-on-prem.md` creates Secret `elasticsearch-resolve-access-token`, but its values reference `secretName: "elastic-resolve-access-token"`.
9. **Helm deploy command.** `grafana-on-prem.md` and `elasticsearch-on-prem.md` give `helm upgrade --install oci://...` with no release name. Other pages use `resolve-satellite`.
10. **Grafana webhook steps.** `grafana-on-prem.md` describes the webhook setup in Grafana Cloud terms, for an on-prem integration.
11. **Read-only claim scope.** `integrations.md` says "Resolve only needs read-only access" for observability data. Write tools exist for AWS, Git, GitHub, Temporal and MCP. Not a contradiction if the claim is read as observability-only.
12. **Secret manager list.** `resolve-satellite.md` names AWS Secrets Manager, Azure Key Vault, HashiCorp Vault. `git-on-satellite.md` names those three plus Google Secret Manager.

### 19.2 Unclear (UNCLEAR)

- Git on Satellite refresh cadence: "every few minutes depending on your org scrape cadence". No number. (`git-on-satellite.md`)
- Whether a Kubernetes read runs a live `kubectl` command at query time (`kubernetes.md`: "runs read-only kubectl commands inside your cluster") or reads the watch cache (`resolve-satellite.md`). Both are described; the relation is not explained.
- How replicas share `gitVolume` when the PVC example uses `ReadWriteOnce` and the chart uses StatefulSets with `replicas` > 1. (`git-on-satellite.md`, `resolve-satellite.md`)
- Athena: S3 read permission on the source data bucket is not in the policy (`aws-athena.md`). Results bucket only.
- Grafana webhook URL and token format: not shown. (`grafana-on-prem.md`)
- Elasticsearch REST example key: unclear whether a key created with only `name` is read-only. The doc gives no role descriptor for that path. Example command is malformed. (`elasticsearch-on-prem.md`)
- MCP `oauth` `authMethod` is in the reference table but not in the Helm enum. OAuth is UI-only. (`mcp-integrations.md`)
- Azure Satellite path: the client secret is read from Secret key `clientSecret`. The mount directory for that Secret is not stated. (`azure.md`)
- Resource names for GCP in the Satellite path: `resourceNames` says "log containers" and does not give required format beyond the examples. (`gcp.md`)
- Tool permissions for each write tool: deferred to `tool-permissions.md` (not in R3).
- "Claimed" outcomes and customer results: none in R3.

### 19.3 Minor doc issues (for reference)

- `dns-tap.md` says "Install the help chart" (likely "Helm chart").
- `elasticsearch-on-prem.md` REST example: `-d '{"name":"resolve-ai-api-access"}` is missing its closing quote, and `curl -k` is used without a note.
- `satellite-on-ecs.md` CLI Helm sample for "Update to New Version" includes a `# ... other parameters remain the same` comment inside a shell command. It will not run as written.
- `aws.md` sample trust policy uses Resolve's AWS account ID `590183716134` as the principal. This is the doc's value. Reproduced here as stated.

---

## 20. Coverage check

- Files in the R3 folder: 20. All 20 were read in full: `app-for-github`, `aws-athena`, `aws`, `azure`, `connect-an-integration`, `dns-tap`, `elasticsearch-on-prem`, `gcp`, `git-on-cloud`, `git-on-satellite`, `git`, `grafana-on-prem`, `integrations`, `kubernetes`, `mcp-integrations`, `resolve-satellite`, `satellite-on-aks`, `satellite-on-ecs`, `temporal`, `workflows-and-extensibility`.
- Not read: none.
- Not in R3 but linked (not captured): listed in section 0.2.
- Marketing-site (SR*, ST*) pages: none in R3.
- Fine-grained per-tool permission rules, the Integration Reference schema (`reference-schema.md`), alert webhook payloads, and Secret Management guide are not in this folder and are not covered here.
