# Deployment, networking, secrets, redaction, data handling, encryption, compliance and sandboxing

Scope: deployment models; in-network gateways (Resolve Satellite on Kubernetes, AKS and ECS, DNS Tap, Traversal Connector, Traversal Processor, Traversal PrivateLink); networking and egress; secret management; sensitive-data redaction; data handling, retention and privacy; LLM data policy; encryption; compliance and certifications; sandboxing and prompt-injection defences. Covers both Resolve AI ("Resolve") and Traversal ("Traversal") with every detail kept, merged and de-duplicated; conflicts are kept and flagged in Part C.

Citation keys. `(R: resolve-NN ... )` cites a file in `docs/product/research/` whose name begins `resolve-NN-`; `(T: traversal-NN ... )` cites `traversal-NN-`. The source-page name in the research file is given after `/`, e.g. `(R: resolve-03 §1.6 / resolve-satellite.md)`. Primary files: R3 = `resolve-03-satellite-infra-code-integrations.md`, R2 = `resolve-02-governance-security-surfaces.md`, T3 = `traversal-03-architecture-setup-security.md`. Vendor claims are marked **[vendor claim]**. `UNCLEAR` and `CONFLICT` follow the source files' own markers; the full list is in Part C.

---

## Part A — Capability tree

## A1. Deployment models

### A1.1 Resolve deployment forms

#### A1.1.1 Cloud-hosted multi-tenant SaaS

- **Resolve:** logically isolated multi-tenant cloud at `agent.resolve.ai`; "content encrypted at rest" (multi-tenant). (R: resolve-05 §4.7 / enterprise.html.txt; R: resolve-06 §6.4 / security.html.txt)
- Multi-tenant is described as "Secure multi-tenant environment with satellite deployment for increased data access controls". (R: resolve-06 §6.4 / security.html.txt)
- Hosting by plan: Standard and Enterprise are "Hosted in ResolveAI's cloud"; Custom is "Single-tenant or your VPC". (R: resolve-05 §5.6 / pricing.html.txt)
- Data isolation: "Data isolated to your organization." (R: resolve-05 §4.6 / enterprise.html.txt)
- "Your data is never combined with other customers' data." (R: resolve-06 §6.2 / security.html.txt)

#### A1.1.2 Single tenant (dedicated)

- **Resolve:** "a dedicated AWS account run by ResolveAI, with your KMS keys". (R: resolve-05 §4.7 / enterprise.html.txt)
- Security page wording: "Single tenant cloud deployment with bring your own keys for added security." Action: "Contact us". (R: resolve-06 §6.4 / security.html.txt)
- Custom plan only (pricing). Includes "Single-tenant deployment", "Use your own encryption keys", "Deploy in your VPC", "Data residency", "Forward-deployed engineers". (R: resolve-05 §5.5 / pricing.html.txt)
- Tenancy summary: "shared multi-tenant with satellite, or dedicated single tenant with BYOK." (R: resolve-06 §11 / security.html.txt)
- **CONFLICT (single-tenant availability by plan):** the enterprise page lists "your KMS keys" for single tenant, while the pricing page puts single tenant only in Custom. (R: resolve-05 §13 item 5)

#### A1.1.3 "Your cloud, ResolveAI managed" (content in your VPC)

- Printed as "content stays in your VPC". (R: resolve-05 §4.7 / enterprise.html.txt)
- Architecture summary: "Your cloud, ResolveAI managed (content in your VPC)". (R: resolve-05 §12 / enterprise.html.txt, product__custom-agents.html.txt)

#### A1.1.4 "Your cloud, customer managed"

- Printed as "no standing ResolveAI access". (R: resolve-05 §4.7 / enterprise.html.txt)
- Summary: "your cloud, customer managed" (no standing access). (R: resolve-05 §12)

#### A1.1.5 Self-hosted

- "Can I run Resolve fully self-hosted? Talk to us. We support several deployment models depending on your environment." (R: resolve-05 §3 / product__custom-agents.html.txt)
- Summary lists "self-hosted on request". (R: resolve-05 §12)

#### A1.1.6 Plan-to-deployment map (Resolve)

| Plan | Hosting (pricing page) | Single tenant | Customer-managed keys | Data residency | Forward-deployed engineers | Source |
|---|---|---|---|---|---|---|
| Standard | ResolveAI's cloud | no | not included | not included | not included | (R: resolve-05 §5.6 / pricing.html.txt) |
| Enterprise | ResolveAI's cloud | no | not included | not included | not included | (R: resolve-05 §5.6) |
| Custom | Single-tenant or your VPC | yes | included (inferred) | included (inferred) | included (inferred) | (R: resolve-05 §5.6) |

- **CONFLICT:** the enterprise page lists "Customer-managed keys" and "Data residency and retention controls" as enterprise security features, while the pricing matrix marks them absent from Enterprise. (R: resolve-05 §4.6, §13 item 5)
- **CONFLICT:** the enterprise page lists four deployment models including "Your cloud, customer managed" and "Your cloud, ResolveAI managed", while pricing says only Custom is "Single-tenant or your VPC". (R: resolve-05 §13 item 6)

#### A1.1.7 Resolve in-network tier

- "Two tiers: Resolve cloud (investigations, models, guardrails) plus an in-network component, the Satellite, for on-premises tools and Kubernetes." (R: resolve-05 §12)
- Satellite described as "a containerized agent deployed in customer clusters to access local telemetry, enforce data redaction and proxy observability queries." (R: resolve-02 §3.4 / security-and-administration.md)
- Satellite behaviour (FAQ): scrapes Kubernetes APIs and DNS Tap; proxies queries to observability backends; applies redaction policies before transmitting data to the Resolve cloud. (R: resolve-02 §3.4)

### A1.2 Traversal deployment options

#### A1.2.1 Summary of the three options

| Option | Summary | Source |
|---|---|---|
| SaaS (multi-tenant) | "Get going in minutes" on Traversal's cloud; connects to observability providers over encrypted connections, cloud or self-hosted. | (T: traversal-03 §1.1.2 / architecture__intro.md) |
| Single-tenant SaaS | Dedicated, isolated deployment fully owned, managed and operated by Traversal, in its own dedicated cloud account separate from multi-tenant SaaS. | (T: traversal-03 §1.1.2) |
| BYOC (Bring Your Own Cloud) | Dedicated, single-tenant, fully managed deployment in the customer's own cloud account (AWS only, per the BYOC page). | (T: traversal-03 §1.1.2 / architecture__byoc.md) |

- Intro principles: Traversal does not install anything on the customer's hosts, applications or production services. The optional Connector and Processor are services the customer deploys and manages. (T: traversal-03 §1.1.1)
- Helm charts are published for both Connector and Processor, so Kubernetes is the easiest path. (T: traversal-03 §1.1.1)
- Connector and Processor run in any environment: AWS, GCP, Azure, OCI or on-prem. The Connector can also run as a container on any container runtime. (T: traversal-03 §1.1.1)
- Traversal "maintains a SOC 2 Type II attestation covering all deployment options". (T: traversal-03 §1.1.1 / architecture__intro.md)
- **Traversal [vendor claim] other deployments:** "Private, on-premises deployments" and BYOM/BYOK options (see A7). (T: traversal-05 §8.2)

#### A1.2.2 SaaS (multi-tenant) details

- Connector and Processor to Traversal SaaS travel over the public internet, secured with mTLS; both sides authenticate with certificates; all traffic encrypted in transit. (T: traversal-03 §1.1.3 / architecture__intro.md)
- Diagram: users, Connector and Processor reach Traversal's cloud environment in **AWS us-west-2**, which calls LLM providers and external subprocessors. (T: traversal-03 §1.1.3)
- Feature cards [vendor claim]: tenant isolation (separated by organization, with access controls and privacy safeguards); zero data retention on LLM calls under zero-data-retention agreements; secure access to private sources via the Connector; minimal egress via the Processor; "Data redaction: customer-configured redaction and obfuscation 'at the edge'"; SSO sign-in so the customer's SSO and MFA policies apply. (T: traversal-03 §1.1.3)
- Tenant isolation by deployment: SaaS = logical isolation; single-tenant SaaS and BYOC = dedicated infrastructure. (T: traversal-03 §8.3)

#### A1.2.3 Single-tenant SaaS details

- Dedicated, isolated deployment in its own dedicated cloud account, exclusive to the organization. Owned, managed and operated by Traversal; the customer has no cloud account to provision. (T: traversal-03 §1.1.4)
- Runs in a dedicated Traversal-owned AWS account, separate from the shared account for multi-tenant SaaS. (T: traversal-03 §1.1.4 / architecture__single-tenant-saas.md)
- Reachable at a dedicated domain, which can be a domain the customer delegates to Traversal. (T: traversal-03 §1.1.4)
- Region: "the AWS region you choose". (T: traversal-03 §1.1.4)
- Compute: services, data stores, data pipelines, agentic workflows and applications run on dedicated cloud instances and managed cloud services, within Traversal's own AWS account(s). (T: traversal-03 §1.1.4)
- Networking default: public internet with TLS, all traffic encrypted in transit. PrivateLink is an optional add-on, on request. (T: traversal-03 §1.1.4, §1.4)
- AI models: frontier LLMs power the AI SRE agent; calls routed through Traversal's managed default under ZDR agreements with LLM providers. (T: traversal-03 §1.1.4)
- Access control: users sign in with SSO through their IdP. No VPN or cross-account bridge for Traversal operators; operator access goes directly to Traversal's own cloud account through internal access controls. Requires SSO with second-factor authentication and is audited. (T: traversal-03 §1.1.4)
- Telemetry: system telemetry and usage/billing data flow to Traversal's internal observability and usage metering, sent over HTTPS to authenticated endpoints. (T: traversal-03 §1.1.4)
- Data security: all databases, NAS volumes and buckets dedicated to the organization. Encryption at rest **AES-256**, in transit **TLS 1.3**. (T: traversal-03 §1.1.4; T: traversal-02 §58 / changelog [58])
- Network security: service-to-service traffic TLS-encrypted. External ingress from Connectors and Processors, including telemetry, uses **mTLS by default**. Dedicated ingress at the customer's domain. (T: traversal-03 §1.1.4)
- Operations: Traversal monitors, tunes and deploys updates the same way as other options. (T: traversal-03 §1.1.4)
- Intro feature cards: dedicated environment; dedicated resources (all compute, storage, data stores and encryption keys exclusive and never shared); dedicated domain; optional PrivateLink; data redaction; fully managed (operator access audited; no cloud account to provision). (T: traversal-03 §1.1.4)
- Changelog [58]: "A dedicated single-tenant Traversal instance in an isolated, Traversal-operated AWS account. Own domain. No infrastructure shared with another customer. **SSO required**." (T: traversal-02 §58 / changelog.md)
- Single-tenant SaaS and BYOC use the organization's dedicated API endpoint instead of the base URL. (T: traversal-02 §API overview / api__overview.md; T: traversal-01 §MCP)
- Single-tenant or BYOC MCP endpoint: organization API URL plus `/mcp/` (trailing slash), which differs from the SaaS URL `https://api.traversal.com/mcp`. (T: traversal-01 §11 C5 / mcp.md)

#### A1.2.4 BYOC details

- Deployed fully managed and operated by Traversal inside a separate, dedicated cloud account the customer owns, for example a separate AWS account in the customer's AWS organization. (T: traversal-03 §1.1.5 / architecture__byoc.md)
- Cloud: **AWS only**. Compute runs on cloud instances (EKS-on-EC2) and managed services. (T: traversal-03 §1.1.5)
- Customer's private sources are reached via the Connector, plus dedicated PrivateLink service endpoints to cross the VPC boundary. (T: traversal-03 §1.1.5)
- "Apart from system and usage telemetry, the BYOC deployment does not talk to Traversal's SaaS. Stored data stays in the customer's cloud account. Data leaves the environment only to services the customer configures (LLM provider unless Bedrock, Slack, integrated tools)." (T: traversal-03 §1.1.5)
- Web app and auth: "Traversal's web application and authentication are currently handled by external providers outside of the BYOC deployment. We plan to offer a private option for those services." (T: traversal-03 §1.1.5 / architecture__byoc.md)
- AI models: customer chooses: cloud-hosted LLM providers directly, a private gateway, or fully hosted in the customer's AWS account with **Amazon Bedrock**. (T: traversal-03 §1.1.5)
- Intro feature cards: dedicated environment; dedicated resources (compute, storage, encryption keys and agentic runtime exclusive); private networking via PrivateLink; "Private LLM routing: Options for BYOK, LLM gateways, and private inference endpoints". (T: traversal-03 §1.1.5 / architecture__intro.md)
- Operator access: Tailscale-based VPN limited to authorized Traversal personnel, SSO with two-factor authentication. (T: traversal-03 §1.1.5)
- Diagram: BYOC environment inside the customer's AWS organization; sends system telemetry to Traversal's cloud; approved operators reach it through a Tailscale management VPN. (T: traversal-03 §1.1.5)
- Deployment steps (ordered) and customer steps are in A2.9 and A3.3.

#### A1.2.5 Traversal responsibility matrix (intro page; the only page with values)

Columns: SaaS | Single-tenant SaaS | BYOC. Values `Traversal`, `Shared`, `You`. (T: traversal-03 §1.2.1 / architecture__intro.md)

| Component | SaaS | Single-tenant SaaS | BYOC |
|---|---|---|---|
| Provision the cloud account | Traversal | Traversal | You |
| Compute and storage quotas | Traversal | Traversal | Shared |
| VPC, networking, firewall | Traversal | Traversal | Traversal |
| Network egress allowlisting | Traversal | Traversal | Shared |
| Provisioning IAM role for Traversal | (blank) | (blank) | You |
| Revoke Traversal's infrastructure access | (blank) | (blank) | You |
| Traversal personnel access and offboarding | Traversal | Traversal | Traversal |
| Data encryption at rest and in transit | Traversal | Traversal | Traversal |
| Secrets management | Traversal | Traversal | Traversal |
| Application-level authentication and authorization | Shared | Shared | Shared |
| Revoke credentials granted to Traversal integrations | You | You | You |
| Cloud audit logging (CloudTrail) | Traversal | Traversal | You |
| Cloud account security monitoring | Traversal | Traversal | You |
| Platform health monitoring and on-call response | Traversal | Traversal | Traversal |
| Identity provider sign-in monitoring | You | You | You |
| Source data sovereignty and governance | You | You | You |
| Governance on Traversal indexed data | Traversal | Traversal | Traversal |
| Platform backups and recovery | Traversal | Traversal | Traversal |
| Account-level and cross-region recovery requirements | Traversal | Traversal | You |
| Choose where inference runs | Traversal | Traversal | You |
| Configure model routes and agent guardrails | Traversal | Traversal | Traversal |
| Deploy, maintain and operate Traversal | Traversal | Traversal | Traversal |
| Configure users, roles and data/service integrations | You | You | You |
| Use Traversal to investigate and resolve your incidents | You | You | You |
| Cloud account and infrastructure costs | Traversal | Traversal | You |

- The header line of the source reads "Traversal Traversal Shared Shared You You", which appears to be a colour legend rather than values. (T: traversal-03 §1.2.1)
- Single-tenant and BYOC pages carry the same rows with **empty owner cells** in the export. (T: traversal-03 §1.2.2, §1.2.3; C11)
- BYOC responsibility rows from the BYOC page (labels only): deploy and operate the Connector and Processor; enable Amazon Bedrock model access and quotas, if used; licensing costs of Traversal; metering-based invoices for usage. (T: traversal-03 §1.2.3)
- **CONFLICT (BYOC networking):** the intro table gives "VPC, networking, firewall = Traversal" for BYOC, while the BYOC page's networking rows are unassigned in the export. (T: traversal-03 §1.2.1 note)

#### A1.2.6 Traversal deployment process (BYOC)

- Traversal deploy steps: (1) provision a new, dedicated AWS account attached to the organization, for Traversal; (2) deploy the Traversal BYOC CloudFormation template into the account, which initializes a provisioning IAM role used by Traversal; (3) provide the AWS account ID and IAM role ARN from the stack outputs to Traversal; (4) Traversal deploys its platform and provides an access endpoint, typically `https://<customer>.traversal.com`. (T: traversal-03 §1.3.7 / architecture__byoc.md)
- Customer steps after initial deployment: (1) deploy the Connector for access to private telemetry and data sources; (2) work with Forward Deployed Engineers to establish PrivateLink endpoints between the environment and the BYOC deployment. (T: traversal-03 §1.3.7)
- Operations: Traversal monitors, tunes and deploys updates to BYOC the same way as SaaS. (T: traversal-03 §1.3.7)

### A1.3 Traversal connectivity summary for single-tenant

- Default: same as multi-tenant SaaS (TLS over internet; mTLS for Connector and Processor ingress). (T: traversal-03 §1.4)
- Optional PrivateLink on request. (T: traversal-03 §1.4; setup__privatelink.md)

---

## A2. In-network gateways

### A2.1 Resolve Satellite on Kubernetes (Helm)

#### A2.1.1 What the Satellite is and does

- A lightweight agent inside the customer's infrastructure. It proxies queries to observability systems and streams results back to Resolve through encrypted channels. Credentials stay behind the firewall. (R: resolve-03 §1.1 / resolve-satellite.md)
- Reads the Kubernetes API server in read-only mode and builds a model of the cluster (pods, services, deployments, jobs and more across configured namespaces). (R: resolve-03 §1.1)
- Dependency discovery: uses DNS Tap to see service-to-service DNS queries; no app instrumentation. (R: resolve-03 §1.1 / dns-tap.md)
- Scaling: a single Satellite is "sufficient for most deployments". Replicas do not coordinate; Resolve's backend load-balances across replicas. Multiple replicas give HA and allow rolling upgrades. (R: resolve-03 §1.1)
- Scaling FAQ: "The satellite architecture supports horizontal scaling through multiple replicas." No numeric limits. (R: resolve-03 §1.1)
- One Satellite can connect to multiple Kubernetes clusters if the kubeconfig is supplied within the secret value. For AKS, the AKS guide applies instead. (R: resolve-03 §1.1)
- Satellite is "read-only" and streams over "encrypted channels". (R: resolve-05 §12 / integrations__kubernetes.html.txt)
- "Zero impact on your API servers"; "supports both vertical and horizontal scaling"; "load balancing managed automatically by Resolve AI's backend". (R: resolve-05 §7.2)
- Kubernetes RBAC: "fully read-only mode, with get, list, and watch scoped to the resource types and namespaces you allow". "No exec, create, delete, or patch permissions are required." (R: resolve-05 §7.3)

#### A2.1.2 Deployment options

| Deployment | Compute | Source |
|---|---|---|
| Kubernetes, Helm chart `resolveaihq/satellite-chart` | Any K8s cluster | (R: resolve-03 §1.2 / resolve-satellite.md) |
| Azure AKS with Microsoft Entra Workload ID | Satellite pod in one AKS host cluster | (R: resolve-03 §1.2 / satellite-on-aks.md) |
| AWS ECS Fargate (CloudFormation) | ECS Fargate service | (R: resolve-03 §1.2 / satellite-on-ecs.md) |
| CDK8s | Helm chart wrapped by a cdk8s `Helm` construct | (R: resolve-03 §1.2) |

- Chart: `hub.docker.com/r/resolveaihq/satellite-chart/tags`; image `hub.docker.com/r/resolveaihq/satellite/tags`. OCI reference `oci://registry-1.docker.io/resolveaihq/satellite-chart`. (R: resolve-03 §1.2)
- Sidecar image (separate namespace): `clouddatalabs/security-sidecar`, tag example `v13`. (R: resolve-02 §4.6)

#### A2.1.3 Install (Kubernetes), step by step

Prerequisites: `kubectl` cluster access; Helm 3.x; admin access to ResolveAI to create ingest tokens. (R: resolve-03 §1.3)

1. **Create ingest token.** Admin opens `https://agent.resolve.ai/admin/tokens` ("Admin > Tokens"), clicks **Create Ingest Token**, names it (example `production-main-cluster`), clicks **Create ingest token**, copies it immediately. (R: resolve-03 §1.3)
2. **Configure the token.** Production: store in a Kubernetes Secret or an external secrets manager (AWS Secrets Manager, Azure Key Vault, HashiCorp Vault). Dev only: inline `ingest.token` in values ("no additional security"). (R: resolve-03 §1.3)
3. **Install:** `helm install resolve-satellite oci://registry-1.docker.io/resolveaihq/satellite-chart --values resolve-values.yaml`. (R: resolve-03 §1.3)
4. **Label workaround.** If an admission controller rejects pods for missing labels, add `podLabels:` (map), e.g. `team: your-team-name`. (R: resolve-03 §1.3)
5. **Check permissions.** `kubectl describe clusterrole resolve-satellite`. (R: resolve-03 §1.3)
6. **Verify.** UI: Kubernetes Integrations (`https://agent.resolve.ai/integrations/kubernetes/connect`). (R: resolve-03 §1.3)
- Site-page variant: Ingest tokens are created in the Resolve UI under "Ingest Tokens". Setup has four steps: generate token; create `resolve-values.yaml` with ingest token, cluster name, environment; run `helm install`; verify on the Kubernetes Integrations page. (R: resolve-05 §7.2, §7.3)

Minimum values (Required Values):

| Key | Required | Meaning |
|---|---|---|
| `ingest.token` | Yes (dev) / use secret in prod | Token from step 1 |
| `clusterName` | Yes | Global identifier, e.g. `prod-main` |
| `environment` | Yes | e.g. `production`, `staging`, `qa`. Must match exactly on each integration (e.g. Datadog) |

(R: resolve-03 §1.3)

#### A2.1.4 CDK8s install

- "You cannot directly edit YAML files or run Helm commands when using CDK8s." (R: resolve-03 §1.4)
- Example construct: `new Helm(chart, 'resolve-satellite', { chart: 'oci://registry-1.docker.io/resolveaihq/satellite-chart', namespace: 'resolve', createNamespace: true, releaseName: 'resolve-satellite', values: { ingest: { tokenSecretName: 'satellite-token' }, clusterName: 'prod-cluster', environment: 'production' } })`. (R: resolve-03 §1.4)
- CDK8s example uses `ingest.tokenSecretName`; Helm example uses `ingest.token`. (R: resolve-03 §1.4)

#### A2.1.5 Kubernetes ClusterRole (standard Satellite)

- Named `resolve-satellite`. Categories given (not YAML):

| Category | Resources listed in `resolve-satellite.md` | Source |
|---|---|---|
| Core Resources | ConfigMaps, Events, Namespaces, Nodes, Pods, Services | (R: resolve-03 §1.5) |
| Workload Controllers | DaemonSets, Deployments, ReplicaSets, StatefulSets | (R: resolve-03 §1.5) |
| CRDs | ArgoRollout, istioVirtualService, istioGateway | (R: resolve-03 §1.5) |
| Storage (site page) | PersistentVolumes, PersistentVolumeClaims, StorageClasses | (R: resolve-05 §7.3) |
| Batch (site page) | Jobs, CronJobs | (R: resolve-05 §7.3) |

- **CONFLICT (minor):** FAQ says Jobs and PVCs are collected, but they are not in the category list. (R: resolve-03 §1.5; §19.1 item 4)
- Verbs are not stated for the standard ClusterRole in R3. The AKS ClusterRole states them (A2.2.6). (R: resolve-03 §1.5)
- Standard RBAC is read-only: the Satellite "does not write to the Kubernetes API server". (R: resolve-03 §11)

#### A2.1.6 Data sources and collection cadence

- Two primary sources: the Kubernetes API Server and DNS Tap. (R: resolve-03 §1.6)
- Kubernetes API collects from Pods, Services, Deployments, Jobs, ConfigMaps, Events, Nodes, PVCs and CRDs. Uses Watch API with caching and concurrency. (R: resolve-03 §1.6)
- Namespace concurrency: 10 threads ("contact us to configure"). (R: resolve-03 §1.6)
- CRDs: popular CRDs (ArgoRollout, IstioVirtualService, IstioGateway) ingested. Custom CRDs need contact with ResolveAI. (R: resolve-03 §1.6)
- **CONFLICT (collection interval), three statements in one file:** "every 10 minutes (configurable)" (data-sources accordion); "Polling interval is 10 minutes (configurable)" (performance accordion); "Kubernetes API reads occur every **5 minutes by default**" ("How often" accordion). Changing the interval requires contacting ResolveAI. (R: resolve-03 §1.6, §19.1 item 1)
- Performance numbers [vendor claim] (performance-impact accordion): assumed cluster size Namespaces ~1000, Nodes 400, Pods 10,000; polling interval 10 min; each poll sharded, ~1 to 2 MiB per shard; concurrency limit 10 (configurable), ~25 requests per second; "There should not be any observable load or latency on your system." (R: resolve-03 §1.6)
- DNS Tap: open-source DNS log monitoring, captures service-to-service DNS (e.g. CoreDNS), push model (no polling). (R: resolve-03 §1.6)
- Read-only answer: "No. It is read-only and leverages the Kubernetes watch cache." (R: resolve-03 §1.6)
- Site-page limits claim: "Raw cluster data is never stored or retained by Resolve AI." Data read: pod status, deployment events, node conditions, ConfigMaps, jobs, custom resources, namespace config, service topology. (R: resolve-05 §7.3, §12)
- Kubernetes investigation patterns (site): CrashLoopBackOff, OOMKill, failed readiness probe; deployment change correlation; node and resource pressure; automatic service dependency mapping via DNS-level visibility; workload health (replica counts, HPA events, restarts, job failures). (R: resolve-05 §7.3)
- Namespace scoping: `namespaceIncludeList` in the Satellite values (e.g. production, staging, monitoring). (R: resolve-05 §7.3; R: resolve-03 §1.9)

#### A2.1.7 Connectivity

- Protocol: bidirectional gRPC over HTTP/2.0 streaming to the Resolve server. Long-lived connections "spanning over 30 minutes". (R: resolve-03 §1.7)
- "All communication between the Satellite and Resolve's backend is over HTTP/2.0 with encryption." Token authentication verifies every request. (R: resolve-03 §1.7)
- Proxy: if the proxy supports long-lived HTTP/2.0 streaming, it works. Otherwise allowlist the static Resolve IP. (R: resolve-03 §1.7)
- Allowlist CIDR: `18.97.138.16/29` (8 IPs). (R: resolve-03 §1.7, §18)
- Satellite makes HTTP requests to local on-prem integrations and to Kubernetes. (R: resolve-03 §1.7)
- Outbound HTTPS required from the host cluster to Resolve SaaS (AKS guide). (R: resolve-03 §1.7 / satellite-on-aks.md)
- Site pages: "Connects to a cluster through a secure, encrypted channel. Your credentials stay inside your infrastructure at all times." (R: resolve-05 §7.2)

#### A2.1.8 Resource requirements

| Resource | Value | Source |
|---|---|---|
| CPU | 1 core | (R: resolve-03 §1.8 / resolve-satellite.md FAQ) |
| Memory | 8 GB | (R: resolve-03 §1.8) |
| Storage | 1 GB base, plus Git storage | (R: resolve-03 §1.8) |

- "The satellite keeps most working data in memory. Storage is used for container images and temporary file sources, as well as code repositories cloned by the Git integration." (R: resolve-03 §1.8)
- ECS defaults match: Cpu 1024 (1 vCPU), Memory 8192 MB. (R: resolve-03 §2.4)

#### A2.1.9 Integrations pattern (Satellite-managed)

- Every integration is declared under `integrations:` in `resolve-values.yaml`. Credentials live in Kubernetes Secrets. (R: resolve-03 §1.9)
- Four-step pattern: create a K8s Secret with credentials; reference it in values; set connection parameters; `helm upgrade`. (R: resolve-03 §1.9)
- Each integration entry: `type`, `create: true`, `secretName` or `secret`, `connection`. (R: resolve-03 §1.9)
- Secrets must be referenced by `secretName` (existing Secret) or an inline `secret:` block (Helm creates it). "Do not use both `secret:` and `secretName:` for the same integration. If neither is provided, no secrets are available at runtime." (R: resolve-03 §1.9 / mcp-integrations.md)
- Kubernetes integration included by default (the chart creates an in-cluster `k8s` integration). Defining a `kubernetes` integration skips the default. (R: resolve-03 §1.9)
- Hot reload: "The Satellite automatically detects configuration changes through a built-in file watcher, no manual restarts required." **CONFLICT:** `mcp-integrations.md` says K8s Secrets and ConfigMaps "are only re-mounted on pod restart"; `temporal.md` says "restart the Resolve Satellite"; `satellite-on-aks.md` says "Restart the pod after fixing the values". Site page says the Helm chart has a file watcher. (R: resolve-03 §1.9, §19.1 item 2; R: resolve-02 §5.4)
- Secret mount directory: `resolve-satellite.md` says `/etc/secrets/<secret-name>/`; `mcp-integrations.md` says `/etc/secrets/<integration-name>/`; **CONFLICT** and **UNCLEAR** which key the directory uses. (R: resolve-03 §1.9, §19.1 item 3)

**Integration scoping by team (`integrationScopes`):**
- Sibling of `connection` (not inside it). Keys are Resolve team IDs (visible in `/teams/<teamId>`). Entries support `enabled: true` or `enabled: false`. (R: resolve-03 §1.9)
- When configured: Helm manages per-team enable/disable. Teams set `false` cannot use the integration. Teams set `true`, and teams not listed, are enabled by default. The UI locks those controls. Team-specific connection overrides remain editable and are preserved across Satellite re-registration. (R: resolve-03 §1.9)
- To return control to the UI: remove the `integrationScopes` block and run `helm upgrade`; the UI uses the last stored scoped settings as its starting point. (R: resolve-03 §1.9)

**Integration blocks (keys as written):**

| Integration | type | Keys under `connection` | Source |
|---|---|---|---|
| Kubernetes | `kubernetes` | `namespaceIncludeList` (comma-separated string, e.g. `"production,staging,monitoring"`), `enableAuditLogging`, `contextName`, `environment` (multi-cluster) | (R: resolve-03 §1.9 / resolve-satellite.md) |
| Prometheus | `prometheus` | `url`, `serviceMapEnabled` | (R: resolve-03 §1.9) |
| Grafana (alerts) | `grafana` | `url`, `alertScrapingEnabled` | (R: resolve-03 §1.9) |
| Elasticsearch | `elasticsearch` | `url`, `indexAllowList` (e.g. `application-logs-*`, `system-logs-*`) | (R: resolve-03 §1.9) |
| Datadog | `datadog` | `site` (e.g. `datadoghq.com`), `redactionConfig.enabled`, `redactionConfig.targetJsonPaths` | (R: resolve-03 §1.9) |
| Splunk | `splunk` | `url`; certificate keys at integration level | (R: resolve-03 §1.9, §1.10) |
| Grafana (on-prem, full) | `grafana` | `url`, `useGrafanaProxy: true`, `linksDomainOverride` | (R: resolve-03 §1.9 / grafana-on-prem.md) |
| Git | `git` | `authConfigs`, `disableWrites`, etc. | (R: resolve-03 §1.9, §5) |
| CloudWatch | `cloudwatch` | `region`, `logGroupName` (optional) | (R: resolve-03 §1.9 / aws.md) |
| Azure | `azure` | `tenantId`, `clientId`, `subscriptionIds` (list), optional `resourceGroups`, `logAnalyticsWorkspaceIds` | (R: resolve-03 §1.9) |
| GCP | `gcp` | `projectId`, `cli.enabled`, `resourceNames`, `workloadIdentityConfigJson` | (R: resolve-03 §1.9) |
| Temporal | `temporal` | `address`, `namespaces`, `apiKey`, `allowWrites`, `remoteConfigKey`, `tlsServerName` | (R: resolve-03 §1.9) |
| MCP | `mcpIntegration` | `mcpServerUrl`, `authMethod`, `token`, `toolCallTimeoutMs`, `oidcAuthData`, `customAuthData` | (R: resolve-03 §1.9) |

- The two Grafana blocks (alert scraping and on-prem full) share the name `grafana`; use the one matching the setup. (R: resolve-03 §1.9)

#### A2.1.10 Satellite security controls

- **Encrypted communication:** HTTP/2.0 with encryption; token authentication on every request; 30+ minute connections. (R: resolve-03 §1.10)
- **Secret storage:** integration credentials stay in Kubernetes Secrets or a secrets manager inside the cluster; raw values never leave the infrastructure. Production recommendation: K8s Secrets with etcd encryption at rest, or AWS Secrets Manager, HashiCorp Vault, Azure Key Vault. Rotate with secret updates, no downtime. (R: resolve-03 §1.10)
- **`configOverride`** (default `false`):
  - `false`: all changes need Helm updates. Enforces GitOps. "No remote configuration tampering is possible."
  - `true`: admins can edit integration settings in the Resolve web UI. Docs say this is for testing and development, "not recommended for production." When disabled, the edit-config option is not shown in the UI. (R: resolve-03 §1.10)
- **`domainAllowList`** (array of domains, wildcards like `*.example.com`): validates every HTTP request URL before execution; throws an error if the domain is not allowed. Empty or undefined = all domains permitted (default). Applies to HTTP-based integrations. Example under `grafanaOnPrem` `connection`: `domainAllowList: [yourteam.grafana.com, "*.yourcompany.com"]`. (R: resolve-03 §1.10)
- **Audit logging** (`connection.enableAuditLogging: true`): records request method, URL, request body, response status code, integration key, success/failure for every HTTP request to external integrations. Every record tagged `"audit": true`. View: `kubectl logs statefulset/resolve-satellite --tail=100 | grep '"audit":true'`. (R: resolve-03 §1.10)
- **Sensitive data redaction** (`connection.redactionConfig`): `enabled: true` and `targetJsonPaths`; values at those paths are masked before transmission. Example: `$.tags.user_email`, `$.attributes.customer_name` (Datadog). Full guide in Sensitive Data Redaction (A5). (R: resolve-03 §1.10)
- **HTTPS certificates:** `httpAgentCertificate` (CA cert to verify server), `httpAgentClientCert` (client cert for mTLS), `httpAgentClientKey` (client private key). Each can be raw content or a file path. File-path keys: `httpAgentCertificatePath`, `httpAgentClientCertPath`, `httpAgentClientKeyPath`, at integration level (next to `secretDir` and `connection`). (R: resolve-03 §1.10)
- **Non-root (recommended):** top-level `podSecurityContext`: `runAsNonRoot: true`, `runAsUser: 1000`, `runAsGroup: 1000`, `fsGroup: 1000`. Top-level `securityContext`: `allowPrivilegeEscalation: false`, `capabilities.drop: [ALL]`. `fsGroup` makes the Git volume readable by the non-root user. (R: resolve-03 §1.10)
- Security FAQ "Strong encryption and SSO support". (R: resolve-02 §3.1)

#### A2.1.11 Helm values reference (Satellite)

| Key | Type or example | Notes | Source |
|---|---|---|---|
| `ingest.token` | string | Inline token (dev only) | (R: resolve-03 §1.11) |
| `ingest.tokenSecretName` | string | Secret name holding token | (R: resolve-03 §1.11) |
| `ingest.providerSecretName` | string | Secrets Store CSI path (`/mnt/secrets-store/<name>`) | (R: resolve-02 §5.3) |
| `externalSecretsStore.secretProviderClass` | string | `resolve-satellite-secrets` (example) | (R: resolve-02 §5.3) |
| `clusterName` | string | e.g. `prod-main` | (R: resolve-03 §1.11) |
| `environment` | string | Must match integration environments exactly | (R: resolve-03 §1.11, §16.2) |
| `podLabels` | map | Admission labels; AKS needs `azure.workload.identity/use: "true"` | (R: resolve-03 §1.11) |
| `serviceAccount.create` | bool | `true` in AKS example | (R: resolve-03 §1.11) |
| `serviceAccount.name` | string | Must match federated credential subject | (R: resolve-03 §1.11) |
| `serviceAccount.annotations."azure.workload.identity/client-id"` | string | Managed identity client ID | (R: resolve-03 §1.11) |
| `customRbacRules` | list of `{apiGroups, resources, verbs}` | Example for `metrics.k8s.io` pods and nodes, verbs `get`, `list` (needs Metrics Server) | (R: resolve-03 §1.11, §11) |
| `integrations.<name>` | object | `type`, `create`, `secretName`, `secret`, `connection`, `integrationScopes` | (R: resolve-03 §1.11) |
| `integrations.<name>.integrationScopes.<teamId>.enabled` | bool | Team enable state | (R: resolve-03 §1.11) |
| `gitVolume.type` | `emptyDir` or `persistentVolumeClaim` | Git clone volume | (R: resolve-03 §1.11) |
| `gitVolume.emptyDir.sizeLimit` | `10Gi` (default) | Ephemeral | (R: resolve-03 §1.11) |
| `gitVolume.persistentVolumeClaim.spec.accessModes` | `ReadWriteOnce` (example) | | (R: resolve-03 §1.11) |
| `gitVolume.persistentVolumeClaim.spec.resources.requests.storage` | `100Gi` (example) | | (R: resolve-03 §1.11) |
| `dnstap.enabled` | bool | `true` to enable | (R: resolve-03 §1.11, §4) |
| `dnstap.staticIP` | IP | Satellite IP, example `172.20.0.42` | (R: resolve-03 §1.11) |
| `podSecurityContext` / `securityContext` | object | Top-level | (R: resolve-03 §1.10) |
| `volumes` / `volumeMounts` | list | Top-level, used for projected KSA token (GCP) | (R: resolve-03 §1.11, §9.2) |
| `image.tag` | string | Set with `--set image.tag=<LatestImage>` in some guides | (R: resolve-03 §1.11) |
| `configOverride` | bool, default `false` | See A2.1.10 | (R: resolve-03 §1.11) |
| `integrations.<name>.secretDir` | path | Used in Splunk example | (R: resolve-03 §1.11) |
| `sidecarProxy.*` | object | See A2.4 | (R: resolve-02 §4.6) |
| `httpApiClientProxyUrl` | URL, e.g. `http://localhost:8080` | Points Satellite HTTP at sidecar | (R: resolve-02 §4.6) |

Kubernetes Secret key names the docs require:

| Secret key | Used by | Source |
|---|---|---|
| `kubeconfig.yaml` | Kubernetes integration with kubeconfig | (R: resolve-03 §1.11) |
| `kubeconfig` (inline) | AKS per-cluster integration (`secret.kubeconfig`) | (R: resolve-03 §1.11) |
| `token` (top-level key) | Grafana SA token; Elasticsearch API key | (R: resolve-03 §1.11, §12.3, §13.3) |
| `clientSecret` | Azure app registration secret | (R: resolve-03 §1.11) |
| `accessKeyId`, `secretAccessKey` | CloudWatch via Satellite (static AWS keys) | (R: resolve-03 §1.11, §7.8) |
| `apiKey`, `appKey` | Datadog (AWS Secrets Manager JSON form) | (R: resolve-03 §1.11, §2.6) |
| `commitSigningPrivateKey` | Git commit signing | (R: resolve-03 §1.11) |
| `tokenAuthCredentials`, `gheAuthCredentials`, `trustedCertificateOverrides` | Git | (R: resolve-03 §1.11) |
| `apiToken` | Logz.io example | (R: resolve-02 §5.4) |

#### A2.1.12 Upgrades, rollback, versions

- Since Satellite v1.1.0 the Satellite uses StatefulSets (not Deployments) so PVC templates work. PVCs are disabled by default. (R: resolve-03 §1.12)
- Upgrade latest: `helm upgrade resolve-satellite oci://registry-1.docker.io/resolveaihq/satellite-chart --values resolve-values.yaml`. Specific chart version: add `--version <chart-version>`. (R: resolve-03 §1.12)
- Verify: `kubectl get pods -l app.kubernetes.io/name=satellite`; `kubectl describe pod resolve-satellite-0 | grep Image:`. (R: resolve-03 §1.12)
- Rollback: `helm rollback resolve-satellite`; "rolling back to the previous version takes a single command". (R: resolve-03 §1.12; R: resolve-05 §7.2)
- Rolling upgrades: zero downtime claimed. (R: resolve-03 §1.12; R: resolve-05 §12)

Version gates:

| Feature | Minimum Satellite version | Source |
|---|---|---|
| StatefulSet and PVC templates | v1.1.0 | (R: resolve-03 §1.12) |
| Git write: run or cancel GitHub Actions runs | v1.1.28 | (R: resolve-03 §1.12 / git-on-satellite.md) |
| Git write: retry a workflow run, create a branch | v1.1.48 | (R: resolve-03 §1.12) |
| Git write: pull or merge request tools, revert a commit | v1.1.56 | (R: resolve-03 §1.12, §5.3) |
| Git commit signing | v1.1.68 | (R: resolve-03 §1.12) |
| Temporal (Cloud API key) | v1.1.35 | (R: resolve-03 §1.12) |
| Temporal (mTLS) | v1.1.36 | (R: resolve-03 §1.12) |
| Temporal write tools (`allowWrites`) | v1.1.52 | (R: resolve-03 §1.12) |
| AWS write tools via Satellite | v1.1.65 | (R: resolve-03 §1.12) |
| Redaction `redactFieldNames` | newer than v1.1.61 | (R: resolve-02 §4.5) |

- Current Satellite version is not stated in the sources. (R: resolve-02 §16)

#### A2.1.13 Troubleshooting and FAQ (Satellite)

- Verify connection via the UI page "Kubernetes Integrations". (R: resolve-03 §1.13)
- FAQ: "Does it work with our internal proxy?" (see A3.1); "How do I handle PII data?" (points to Sensitive Data Redaction); multiple clusters (one kubeconfig per secret value). (R: resolve-03 §1.13)
- No health port is given for the Kubernetes Satellite. The ECS guide uses `:13131/live`. (R: resolve-03 §1.13)

### A2.2 Resolve Satellite on Azure AKS (Workload Identity)

#### A2.2.1 Architecture

- Satellite pod, installed with Helm, in one AKS cluster (the host cluster). (R: resolve-03 §3.1)
- Identity: user-assigned managed identity federated with the Satellite's Kubernetes service account. (R: resolve-03 §3.1)
- Auth: kubelogin (bundled in the satellite image) exchanges the pod's SA token for a short-lived Microsoft Entra token. (R: resolve-03 §3.1)
- Authorization: read-only ClusterRole bound to the managed identity on each cluster. (R: resolve-03 §3.1)
- One Kubernetes integration per cluster; each kubeconfig holds only API server address and CA cert. "No Kubernetes token, client secret or certificate is stored." (R: resolve-03 §3.1)

#### A2.2.2 Values to collect

| Value | Example |
|---|---|
| Ingest token secret | `resolve-satellite-token` |
| Namespace | `resolve-satellite` |
| Service account | `resolve-satellite` |
| `CLIENT_ID` (managed identity client ID) | `33839395-844b-4ffa-8c32-edac4bc28580` |
| API server URL | `https://prod-eastus-dns-1a2b3c4d.hcp.eastus.azmk8s.io:443` |
| CA certificate (base64) | `LS0tLS1CRUdJTi...` |

- Namespace and service account are bound into the federated credential; choose before creating the identity. (R: resolve-03 §3.2)
- Read API server URL and CA: `kubectl config view --raw --kubeconfig <(az aks get-credentials -g CLUSTER_RESOURCE_GROUP -n CLUSTER_NAME --file -) -o jsonpath='{.clusters[0].cluster.server}{"\n"}{.clusters[0].cluster.certificate-authority-data}{"\n"}'`. (R: resolve-03 §3.2)

#### A2.2.3 Kubeconfig per cluster

- Each kubeconfig names one cluster and runs kubelogin. Each cluster needs a **different user name** because the Satellite caches tokens by user name. (R: resolve-03 §3.3)
- Exec block: `command: kubelogin`; `args: [get-token, --login, workloadidentity, --server-id, 6dae42f8-4368-4678-94ff-3960e28e3630]`; `interactiveMode: Never`; `apiVersion: client.authentication.k8s.io/v1beta1`. (R: resolve-03 §3.3)
- `6dae42f8-4368-4678-94ff-3960e28e3630` is the AKS Microsoft Entra server application ID, "the same for every AKS cluster". (R: resolve-03 §3.3)
- Fields: `users[].name` unique per cluster; `users[].user.exec.command` = `kubelogin`. (R: resolve-03 §3.4)

#### A2.2.4 Helm values for AKS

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
(R: resolve-03 §3.4 / satellite-on-aks.md)

- Install: `helm upgrade --install resolve-satellite oci://registry-1.docker.io/resolveaihq/satellite-chart -n resolve-satellite --create-namespace -f resolve-values.yaml`. (R: resolve-03 §3.4)
- `kubeconfig` may instead use `secretName` (Secret made by your tooling). (R: resolve-03 §3.4)

#### A2.2.5 Resource setup (not created by Helm)

1. **AKS clusters:** host cluster has OIDC issuer and workload identity enabled; every cluster read has Microsoft Entra ID integration enabled; local accounts can be disabled. Command: `az aks update -g HOST_CLUSTER_RESOURCE_GROUP -n HOST_CLUSTER --enable-oidc-issuer --enable-workload-identity`. (R: resolve-03 §3.5)
2. **Managed identity:** `az identity create -g RESOURCE_GROUP -n resolve-satellite -l LOCATION`. `CLIENT_ID` goes to Helm. `OBJECT_ID` (principalId) is the user name Kubernetes RBAC sees. (R: resolve-03 §3.5)
3. **Federated credential:** `az identity federated-credential create`; issuer = host cluster OIDC issuer URL; subject `system:serviceaccount:resolve-satellite:resolve-satellite`; audience `api://AzureADTokenExchange`. Only a pod with this SA, in this namespace, on this cluster can use the identity. (R: resolve-03 §3.5)
4. **Kubernetes RBAC:** apply on each cluster read (including host). Subject `kind: User`, `name: OBJECT_ID`, `apiGroup: rbac.authorization.k8s.io`. Read only, no Secrets. (R: resolve-03 §3.5)
5. **Ingest token:** generate in "Resolve UI > Admin > Tokens", store in a K8s Secret. (R: resolve-03 §3.5)
6. **Network:** outbound HTTPS from host to Resolve SaaS; pod must reach every API server; private clusters need route to private endpoint (VNet peering and private DNS). (R: resolve-03 §3.5)

#### A2.2.6 Full ClusterRole (`resolve-satellite-reader`)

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

(R: resolve-03 §3.6 / satellite-on-aks.md)

- Bound by ClusterRoleBinding `resolve-satellite-reader`. (R: resolve-03 §3.6)
- Built-in role "Azure Kubernetes Service RBAC Reader" is "not enough on its own" (excludes cluster-scoped resources like nodes, PVs, storage classes, CRDs). Azure RBAC clusters still evaluate Kubernetes RBAC. (R: resolve-03 §3.6)
- **CONFLICT:** AKS role includes KEDA `scaledobjects` and `networking.istio.io/*`, which the standard page does not mention. (R: resolve-03 §3.6)

#### A2.2.7 Azure roles and Entra

- Azure RBAC role assignments "can take a few minutes to take effect." (R: resolve-03 §3.7)
- Delete: `helm uninstall resolve-satellite -n resolve-satellite`; then `kubectl delete clusterrolebinding,clusterrole resolve-satellite-reader` on each cluster; then `az identity delete -g RESOURCE_GROUP -n resolve-satellite`. (R: resolve-03 §3.7)

#### A2.2.8 Verification and troubleshooting (AKS)

- Pod: `kubectl get pods -n resolve-satellite`, expected Running and ready. (R: resolve-03 §3.8)
- Logs: `Resolve Satellite Tool Request` entries with `"result":"success"` per Kubernetes integration. (R: resolve-03 §3.8)
- UI: Admin > Satellites, status Connected. (R: resolve-03 §3.8)
- "No AZURE_ variables in the pod": missing `podLabels` label, missing SA annotation, or workload identity not enabled on host. Restart the pod after fixing. Check with `kubectl exec ... -- env | grep '^AZURE_'`. (R: resolve-03 §3.8)
- kubelogin federated credential error: subject must be `system:serviceaccount:<namespace>:<service account>`; issuer must be host cluster OIDC issuer URL. (R: resolve-03 §3.8)
- Forbidden on nodes: check user with `kubectl --kubeconfig /etc/secrets/aks-prod-westus/kubeconfig auth whoami`. Causes: ClusterRoleBinding missing, only Azure RBAC Reader assigned, or propagation. (R: resolve-03 §3.8)
- Timeouts to one cluster: egress to that API server, or private endpoint route. (R: resolve-03 §3.8)

#### A2.2.9 Adding a cluster (AKS)

1. Apply RBAC ClusterRole and binding on the new cluster. 2. Create kubeconfig with a new user name. 3. Add a `kubernetes` integration to values and `helm upgrade`. The federated credential does not change (it belongs to the host). (R: resolve-03 §3.9)

### A2.3 Resolve Satellite on AWS ECS Fargate

#### A2.3.1 Architecture

- Compute: ECS Fargate. Networking: runs in your VPC with configured subnets and security groups. Storage: optional EFS volume for Git. Secrets: AWS Secrets Manager. Logging: CloudWatch Logs. Deploy with CloudFormation template `satellite.yaml`. (R: resolve-03 §2.1)

#### A2.3.2 Template download and version pinning

- Launch Stack URL: `https://console.aws.amazon.com/cloudformation/home#/stacks/create?stackName=resolve-satellite&templateURL=https://resolve-satellite-cloudformation.s3.us-east-2.amazonaws.com/releases/latest/satellite.yaml`. (R: resolve-03 §2.2)
- CLI download: `https://resolve-satellite-cloudformation.s3.us-east-2.amazonaws.com/releases/latest/satellite.yaml`. (R: resolve-03 §2.2)
- Pin a version by replacing `latest`, e.g. `releases/v1.1.22/satellite.yaml`. Launch Stack uses latest. (R: resolve-03 §2.2)

#### A2.3.3 Resources the template does NOT create

- Ingest token secret (Secrets Manager ARN); ECS task execution role and task role (can be same); ECS cluster (must exist); security group; subnets (minimum 2 recommended for HA); VPC with DNS support and DNS hostnames both enabled. (R: resolve-03 §2.3)

#### A2.3.4 CloudFormation parameters

Required:

| Parameter | Description |
|---|---|
| `IngestTokenSecretArn` | ARN of ingest token secret |
| `ExecutionRoleArn` | ARN of ECS task execution role |
| `TaskRoleArn` | ARN of ECS task role (can equal execution role) |
| `EcsClusterArn` | ARN of ECS cluster |
| `SecurityGroupId` | Security group ID for satellite tasks |
| `SubnetIds` | Comma-separated subnet IDs |
| `SatelliteName` | Name for this satellite instance |

Optional:

| Parameter | Default | Description |
|---|---|---|
| `Image` | `resolveaihq/satellite` | Container image repository |
| `ImageTag` | `latest` | Image tag (docs do not recommend pinning; update example uses `ImageTag=v1.2.3`) |
| `LogLevel` | `info` | `debug`, `info`, `warn`, `error` |
| `Cpu` | `1024` | CPU units (1024 = 1 vCPU) |
| `Memory` | `8192` | MB |
| `DesiredCount` | `1` | Number of tasks |
| `AssignPublicIp` | `DISABLED` | `ENABLED` for public subnets without NAT |
| `EnableGitVolume` | `false` | Enable EFS volume for Git |
| `IntegrationsConfig` | `""` | YAML configuration for integrations |

(R: resolve-03 §2.4)

EFS parameters:

| Parameter | Required | Default | Description |
|---|---|---|---|
| `VpcId` | Yes when Git volume on | none | VPC ID for EFS security group (step-1 table: only if `EnableGitVolume=true`) |
| `EfsPerformanceMode` | No | `generalPurpose` | EFS performance mode |
| `EfsThroughputMode` | No | `bursting` | EFS throughput mode |

(R: resolve-03 §2.4)

Example deploy (Git with GitHub App):

```
aws cloudformation deploy --template-file satellite.yaml --stack-name resolve-satellite --region us-east-1 \
  --parameter-overrides IngestTokenSecretArn=... ExecutionRoleArn=... TaskRoleArn=... \
  EcsClusterArn=arn:aws:ecs:us-east-1:123456789:cluster/resolve-satellite-cluster \
  SecurityGroupId=sg-0a1b2c3d SubnetIds=subnet-abc123,subnet-def456 SatelliteName=my-satellite \
  EnableGitVolume=true VpcId=vpc-12345678 IntegrationsConfig="git: ..."
```
(R: resolve-03 §2.4)

#### A2.3.5 IAM roles (created manually)

- Trust policy: `Principal.Service: ecs-tasks.amazonaws.com`, `Action: sts:AssumeRole`, version `2012-10-17`. (R: resolve-03 §2.5)
- Managed policy: `arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy`. (R: resolve-03 §2.5)
- Inline policy, Secrets Manager: action `secretsmanager:GetSecretValue`; resource `arn:aws:secretsmanager:REGION:ACCOUNT_ID:secret:resolve/satellite/*`. (R: resolve-03 §2.5)
- Inline policy, EFS (only with Git): `elasticfilesystem:ClientMount`, `elasticfilesystem:ClientWrite`; resource `arn:aws:elasticfilesystem:REGION:ACCOUNT_ID:file-system/*`. (R: resolve-03 §2.5)
- Separate execution and task roles allowed (execution = image pull, secrets, logs; task = EFS). (R: resolve-03 §2.5)
- CLI sample names the role `resolveSatelliteRole` and inline policies `SecretsManagerAccess` and `EFSAccess`; CLI resource uses `arn:aws:secretsmanager:*:*:secret:resolve/satellite/*`. (R: resolve-03 §2.5)
- Secret name prefix `resolve/satellite/` is required for the policy to read secrets. (R: resolve-03 §2.5)

#### A2.3.6 Secrets (AWS Secrets Manager)

- Ingest token (required): plaintext, no JSON. Name example `resolve/satellite/ingest-token`. Generated in "Resolve UI > Admin > Tokens". (R: resolve-03 §2.6)
- Git credentials (token auth only): JSON `{"tokenAuthCredentials": {"myrepos": {"username": "...", "token": "..."}}}`. Name example `resolve/satellite/git-credentials`. (R: resolve-03 §2.6)
- Datadog (optional): JSON `{"apiKey": "...", "appKey": "..."}`. Name example `resolve/satellite/datadog-credentials`. (R: resolve-03 §2.6)

#### A2.3.7 Network

- VPC: `enableDnsSupport: true`, `enableDnsHostnames: true`. Internet access required to reach Resolve SaaS. (R: resolve-03 §2.7)
- Subnets: minimum 2; private with NAT, or public with auto-assign public IP. (R: resolve-03 §2.7)
- Security group egress: HTTPS 443 to Resolve SaaS; HTTPS 443 to integration endpoints; NFS 2049 to EFS security group (when Git uses EFS). (R: resolve-03 §2.7)

#### A2.3.8 Names

- Cluster must exist (example `resolve-satellite-cluster`). Service name pattern `resolve-satellite-<SatelliteName>`; stack output `ServiceName`. Container name `satellite`. (R: resolve-03 §2.8)

#### A2.3.9 Git volume (EFS), when `EnableGitVolume=true`

1. EFS filesystem: encrypted, `generalPurpose` performance mode. 2. EFS security group: NFS 2049 from satellite tasks. 3. EFS access point: path `/git`, POSIX UID/GID `1000`. 4. Mount targets: one per subnet (2 to 3 minutes to become available). (R: resolve-03 §2.9)

- Mount path inside container: `/integrationData/git`. (R: resolve-03 §2.9)
- EFS has `DeletionPolicy: Retain`; delete manually after stack deletion. (R: resolve-03 §2.9)
- Cost [vendor-stated]: EFS Standard about $0.30/GB/month; no provisioned capacity; bursting throughput at no extra cost. (R: resolve-03 §2.9)

#### A2.3.10 ECS integrations config

- `IntegrationsConfig` takes YAML; all credentials in Secrets Manager. (R: resolve-03 §2.10)
- Git (GitHub App): `git: {type: git, create: true, connection: {authConfigs: {myrepos: {type: github}}}}`; no secret; install GitHub App in UI. (R: resolve-03 §2.10)
- Git (token): adds `secretName` (ARN) and `authConfigs.myrepos` with `type: token` and `tokenAuthRemoteURLs`. (R: resolve-03 §2.10)
- Datadog: `type: datadog`, `create: true`, `secretName` (ARN), `connection.site`. Supported sites: `datadoghq.com`, `datadoghq.eu`, `us3.datadoghq.com`, `us5.datadoghq.com`, `ddog-gov.com`. (R: resolve-03 §2.10)
- Other types named (no details in R3): Grafana, Prometheus, Loki, Elasticsearch, Splunk, Kubernetes, AWS CloudWatch. (R: resolve-03 §2.10)

#### A2.3.11 ECS verification

1. `aws ecs list-tasks --cluster ... --service-name ... --desired-status RUNNING`; expect `lastStatus: RUNNING`. 2. Logs (stack output `LogGroupName`; `aws logs tail $LOG_GROUP --follow`): expected messages `Satellite starting...`, `Connected to Resolve SaaS`, `Integration [name] initialized`, `Health check passed`. 3. UI: Admin > Satellites, status "Connected". 4. Health: `curl http://$TASK_IP:13131/live` from same VPC; expect HTTP 200 on port 13131. 5. EFS mount: enable ECS Exec (`aws ecs update-service --enable-execute-command`), exec in, `df -h | grep /integrationData/git`. (R: resolve-03 §2.11)

#### A2.3.12 ECS updates, deletion, troubleshooting

- Update version: `ImageTag=v1.2.3` via `aws cloudformation deploy`. Rolling update zero downtime if `DesiredCount` > 1. (R: resolve-03 §2.12)
- Add Git later: `EnableGitVolume=true`, `VpcId`, `IntegrationsConfig`; creates EFS and restarts the task. (R: resolve-03 §2.12)
- Delete: `aws cloudformation delete-stack`; IAM roles and secrets are not deleted by the stack (use `aws secretsmanager delete-secret --force-delete-without-recovery` and `aws iam delete-role`). (R: resolve-03 §2.12)
- Troubleshooting: task stops from PENDING (bad Secrets ARN, IAM missing Secrets Manager access, image pull failure, no NAT/IGW route); `Failed to mount EFS` or health check never passes (mount targets not ready 2 to 3 min, NFS blocked, role lacks `ClientMount`/`ClientWrite`, VPC DNS not enabled); not connected (invalid ingest token, HTTPS to Resolve SaaS blocked); OOM (increase `Memory`, check Container Insights); integration queries fail (secret format, egress 443, token-auth key names matching `authConfigs` keys). (R: resolve-03 §2.12)

#### A2.3.13 ECS Git commit signing

- Requires `v1.1.68`+. Store `commitSigningPrivateKey` in the Git secret (Secrets Manager). Add `commitSigningEmail` under git `connection`. Apply by updating the CloudFormation stack; tasks read the secret at start. (R: resolve-03 §2.13)
- Rotate: `aws ecs update-service --cluster resolve-satellite-cluster --service resolve-satellite-my-satellite --force-new-deployment`. (R: resolve-03 §2.13)
- Turn off: remove `commitSigningPrivateKey` from the secret, then remove `commitSigningEmail` and update the stack; keep that order. Resolve stops before pushing if only one of the two is left. (R: resolve-03 §2.13)

### A2.4 Sidecar secret resolution and response redaction ("Security Sidecar")

- Lightweight HTTP proxy container in the same pod as the Satellite. Public image `clouddatalabs/security-sidecar` (different namespace from `resolveaihq/...`). (R: resolve-02 §4.6)
- Capabilities: (1) secret resolution into HTTP headers before requests leave the pod, "so the Satellite process never sees raw API keys"; (2) response redaction of credit cards, emails, SSNs and so on before the Satellite processes responses; (3) auditable redaction logic: source available; request access at `help@resolve.ai`. (R: resolve-02 §4.6)
- Secret resolution mechanics: Satellite sends outbound HTTP through the sidecar; sidecar detects headers containing the `$.load.` prefix; resolves value from a Kubernetes secret (env var or mounted file); replaces placeholder; forwards. Example placeholder `$.load.DATADOG_API_KEY`. (R: resolve-02 §4.6)
- Response redaction: applied to response bodies on return path with the same patterns as the built-in list; enabled by default; controlled by the `ENABLE_REDACTION` environment variable (Helm value `enableRedaction: "true"`). **UNCLEAR:** whether `additionalRegexPatterns` / `redactFieldNames` also apply on the sidecar path. (R: resolve-02 §4.6)
- Prerequisites: Satellite installed; at least one on-prem integration configured through the Satellite.
- Install steps:
  1. Values: `httpApiClientProxyUrl: "http://localhost:8080"` and `sidecarProxy` block: `enableRedaction: "true"`; `container.image.repository: clouddatalabs/security-sidecar`, `tag: v13`, `pullPolicy: Always`; resources limits and requests `cpu: 1`, `memory: 8Gi`.
  2. Secrets via `sidecarProxy.secretsConfig.secretKeyRefs`: each entry maps a Kubernetes secret key to an env var name that must match a `$.load.<name>` placeholder. Example: `DATADOG_API_KEY` from secret `datadog-resolve-token`, key `apiKey`; `DATADOG_APP_KEY` from key `appKey`. Advanced: mount secret as files: `sidecarProxy.secretsConfig.mountPath: "/etc/secrets"` and `secretMounts[].name` / `mountPath`; add top-level `volumes` entry whose name is `sidecar-<secretMounts[].name>`. Secret keys must match the `$.load` placeholders exactly. Reason: avoids secrets in `kubectl describe pod`; suits external CSI drivers.
  3. Apply: `helm upgrade --install resolve-satellite oci://registry-1.docker.io/resolveaihq/satellite-chart --values resolve-values.yaml`.
  4. Verify: pod has two containers `satellite` and `sidecar-proxy`; `kubectl logs <pod> -c sidecar-proxy`.
- Full example: values with `ingest.token`, `clusterName: prod-main`, `environment: production`, sidecar block, `secretsConfig`, and `datadogOnPrem` integration (`type: datadog`, `secretName: datadog-resolve-token`, `connection: { site: datadoghq.com, serviceMapEnabled: true, redactionConfig: { enabled: true } }`). (R: resolve-02 §4.6)
- Sidecar `resources`: cpu 1, memory 8Gi (limits and requests). Helm default and version pinning: tag `v13`. (R: resolve-02 §4.6)

### A2.5 Satellite on-prem integrations: Grafana, Elasticsearch, CloudWatch, Azure (credentials and connectivity)

- Grafana on-prem prerequisite: Satellite installed. Service-account token creation (UI or API `POST /api/serviceaccounts` with body `{"name":"resolve-service-account", "role":"Viewer", "isDisabled": false}` then `POST /api/serviceaccounts/<id>/tokens` with body `{"name":"resolve-access-key", "role":"Viewer"}`; key not shown again). Grafana Enterprise may need extra RBAC; Grafana Cloud can use Bearer token. (R: resolve-03 §12.2)
- Grafana Satellite secret: `grafana-resolve-access-token`, key `token` (top-level). Values: `grafanaIntegration` `type: grafana`, `secretName: "grafana-resolve-access-token"`, `connection.useGrafanaProxy: true`, `url`, optional `linksDomainOverride`. (R: resolve-03 §12.3)
- Grafana webhook: Open Grafana integration > Webhooks > Edit > **+** to add webhook token > Save; Grafana Cloud: add webhook contact point and Notification Policy. **UNCLEAR:** webhook URL and token format not shown. (R: resolve-03 §12.4)
- Elasticsearch read-only API key: Stack Management > API Keys > Create API Key; name `resolve-api-access`; role descriptor `resolveai-role` with cluster privileges `cluster:monitor/main`, `cluster:monitor/stats`, `cluster:monitor/state` and index privileges `read`, `view_index_metadata`, `monitor` on `*`. REST alternative `PUT https://[ELASTIC_HOSTNAME]:9200/_security/api_key` with body `{"name":"resolve-ai-api-access"}` (no role descriptor; **UNCLEAR** if read-only; example malformed; `curl -k`). (R: resolve-03 §13.2)
- Elasticsearch Satellite secret: API key as top-level `token`; secret name `elasticsearch-resolve-access-token` but values reference `elastic-resolve-access-token` (**CONFLICT**). (R: resolve-03 §13.3)
- CloudWatch via Satellite: Kubernetes Secret `cloudwatch-resolve-credentials` with `accessKeyId` and `secretAccessKey` (static keys); values `cloudwatchOnPrem`, `type: cloudwatch`, `region`, optional `logGroupName`. Write tools via Satellite need `v1.1.65`+ and `writeRoleArn` in Satellite config. (R: resolve-03 §7.8)
- **CONFLICT:** the main AWS flow avoids long-lived credentials (role assumption with External ID); the Satellite path uses static keys; no role-assumption path is described for Satellite. (R: resolve-03 §7.8, §19.1 item 6)
- Azure via Satellite: Secret `azure-credentials`, key `clientSecret`; `type: azure`; `tenantId`, `clientId`, `subscriptionIds`. "Only the tenant, client and subscription identifiers reach ResolveAI." Secret mount directory **UNCLEAR**. (R: resolve-03 §10.5, §19.2)
- Kubernetes Satellite integration reads kubeconfig from `kubeconfig.yaml`. (R: resolve-03 §1.11)

### A2.6 DNS Tap (dnstap)

- Open-source protocol streaming DNS query and response logs to a TCP endpoint. Satellite uses it to build a runtime dependency map: each pod-to-pod DNS resolution logged. Used to build live dependency graph, surface upstream and downstream relationships, detect services going down and affected services. (R: resolve-03 §4.1 / dns-tap.md)
- "This visibility is critical if you don't have full APM or tracing coverage." [vendor claim]. Push model: "does not introduce any observable latency or load" [vendor claim]. (R: resolve-03 §4.1)
- Dependency map built from real traffic; calling and target services identified from DNS requests, overlaid with Kubernetes data and tracing. (R: resolve-03 §4.1)
- Setup:
  1. Get Satellite cluster IP: `kubectl get service <your satellite name>`; or set static IP (`dnstap.staticIP`).
  2. Values: `dnstap: {enabled: true, staticIP: <resolve satellite IP>}` (example `172.20.0.42`), with `ingest.token`, `clusterName`, `environment`. Install/upgrade.
  3. CoreDNS Corefile: add one line `dnstap tcp://<your resolve satellite IP>:4444 full`. Port **4444**. (R: resolve-03 §4.2)
- Platform specifics: Kubernetes generic (ConfigMap `Corefile`; example full Corefile with `errors`, `health { lameduck 5s }`, `ready`, `kubernetes cluster.local in-addr.arpa ip6.arpa { pods insecure; fallthrough in-addr.arpa ip6.arpa }`, `dnstap`, `prometheus :9153`, `forward . /etc/resolv.conf`, `cache 30`, `loop`, `reload`, `loadbalance`); Amazon EKS console (Add-ons > CoreDNS > Edit > Optional configuration settings; "Do not remove or replace any required settings"); EKS Terraform (`terraform-aws-modules/eks/aws`, `cluster_addons.coredns.configuration_values = jsonencode({ corefile = <<EOF ... EOF })`, `addon_version = "<latest-version>"` placeholder); Azure AKS (ConfigMap `coredns-custom`, key `dnstap.override`, value `dnstap tcp://<your resolve satellite IP>:4444 full`). (R: resolve-03 §4.2)
- FAQ: DNS Tap logs contain all DNS queries and responses plus requester IP and port. Push model, no performance impact. (R: resolve-03 §4.3)
- Security note: "Never store credentials in plaintext... Always use Kubernetes secrets." (R: resolve-03 §4.3)
- Minor doc issue: "Install the help chart" (likely Helm). (R: resolve-03 §19.3)

### A2.7 Traversal Connector

#### A2.7.1 Architecture

- Pull-based, outbound-only. The Connector initiates a persistent, bidirectional, encrypted tunnel to the **Edge Controller** in Traversal's SaaS control plane or in the customer's BYOC deployment. No inbound firewall rules needed. (T: traversal-03 §1.1.6 / architecture__connector.md)
- Components: Internal services (customer environment; data sources and APIs over private network); Traversal Connector (customer environment; initiates outbound tunnel; executes HTTP requests against internal services); Edge Controller (Traversal SaaS control plane or BYOC; receives tunnel; dispatches requests on behalf of the platform). (T: traversal-03 §1.1.6)
- Tunnel is **outbound mTLS**: Connector authenticates with client certificate and verifies controller with a trusted CA certificate. Can optionally go through a PrivateLink service endpoint. (T: traversal-03 §1.1.6)
- Flow: platform → tunnel → Connector → internal service over HTTP/HTTPS → response back along same path. (T: traversal-03 §1.1.6)
- Only listening port: internal health-check endpoint for orchestrator readiness; does not listen for external traffic. (T: traversal-03 §1.1.6)
- Destination control: organization administrators configure the integration destinations the Connector calls; network controls decide which HTTP(S) destinations it can reach, including redirect targets. (T: traversal-03 §1.1.6)
- Forward proxy: can connect to Edge Controller through an HTTP CONNECT proxy. (T: traversal-03 §1.1.6)
- Only external connection besides the tunnel: `telemetry.<deployment_name>.traversal.com` for its own OTLP metrics, traces and logs. No customer data in telemetry; only tunnel status, request latency and error rates. (T: traversal-03 §1.1.6)
- **UNCLEAR (telemetry host):** architecture page says `telemetry.<deployment_name>.traversal.com`; install commands use `telemetry.<base-domain>`; egress lists use `telemetry.traversal.com`. (T: traversal-03 §10 C5)
- Product description: "A lightweight, outbound-only service deployed in the customer environment to reach private data sources (databases, internal APIs, on-prem observability) with no inbound access. Opens a single encrypted outbound tunnel. No inbound firewall rules. Nothing in the network is exposed or listening for external traffic." (T: traversal-02 §78 / changelog.md)
- Blog: "connects to data sources through outbound-only, mutually authenticated connections"; customers manage mTLS certificates and monitor connectivity, data flow and component health. (T: traversal-07 §Launch 4 / blog__built-for-the-enterprise...)

#### A2.7.2 Prerequisites

- Organization admin access in web app. Kubernetes cluster with **Helm 3.14 or later**, or a host with Docker or another container runtime. `openssl` **1.1.1 or newer** (for `-addext`). Outbound from Connector to Edge Controller and to telemetry endpoint, both on **port 443**. Helm command creates `traversal` namespace (`--create-namespace`). (T: traversal-03 §2.1)

#### A2.7.3 Setup in web app (three steps)

Navigation: profile (bottom of left nav) > **Settings** > **Infrastructure** > **Connectors** > **Add connector**.

1. **Enter details:** name and description; app assigns a connector ID (UUID) shown as `<id>`. (T: traversal-03 §2.2)
2. **Generate key and certificate.** Private key and CSR generated on the customer's machine; key never leaves the environment. Commands:
   - `openssl ecparam -name prime256v1 -genkey -noout -out traversal-connector-<id>.key`
   - `openssl req -new -key traversal-connector-<id>.key -out traversal-connector-<id>.csr -subj "/" -addext "subjectAltName=URI:spiffe://traversal.com/tenant/<org_id>/<org_name>"`
   - SAN is a SPIFFE URI identifying the organization; control plane uses it to identify the sender of every request. Check: `openssl req -in traversal-connector-<id>.csr -noout -text | grep -A1 "Subject Alternative Name"`. Upload the `.csr` only; do not upload or share the `.key`; app signs and returns `client.crt` and the CA chain. (T: traversal-03 §2.2)
   - CSR rules enforced: PEM format, 64 KiB or smaller; NIST P-256 (`prime256v1`) EC key, RSA rejected; SHA-256, SHA-384 or SHA-512 signature; empty subject (`-subj "/"`); exactly one extension, a single SAN URI matching the one the app shows. (T: traversal-03 §2.2)
   - Certificates valid **one year**. A connector can have **up to two active certificates** at a time. (T: traversal-03 §2.2)
3. **Deploy:** download `client.crt`; app generates the install command with chart or image version pinned. Status: **Waiting for connection**, **Offline** or **Online**. Ready when **Online**. If Traversal provided a pre-built values file, follow its instructions. (T: traversal-03 §2.2)

#### A2.7.4 Install: Helm (recommended)

- Chart: public OCI artifact `oci://registry-1.docker.io/traversalext/traversal-connector-charts`. Inspect: `helm pull oci://registry-1.docker.io/traversalext/traversal-connector-charts --version <version> --untar`. (T: traversal-03 §2.3)
- Image: `traversalext/traversal-connector` on Docker Hub, **public**; multi-platform `linux/amd64` and `linux/arm64`. Source: GitHub `InteractionLabs/traversal-connector` (open source). Override `image.repository` and `image.pullSecrets` for a mirror or private registry. No Docker Hub token or values file needed. (T: traversal-03 §2.3)
- Command form:

```bash
helm upgrade --install connector-<id> \
  oci://registry-1.docker.io/traversalext/traversal-connector-charts \
  --version <version> \
  --namespace traversal --create-namespace \
  --set-file controllerTLS.certPEM=./client.crt \
  --set-file controllerTLS.keyPEM=./traversal-connector-<id>.key \
  --set-string connectorID=<id> \
  --set-string envName=<name> \
  --set-string controllerURL=https://edge.<base-domain> \
  --set-string pipes.trustedRoots.current=<value-from-the-app> \
  --set-string pipes.capabilityIssuer=<value-from-the-app> \
  --set-string otel.protocol=http/json \
  --set-string otel.metricsEndpoint=https://telemetry.<base-domain>/v1/metrics \
  --set-string otel.tracesEndpoint=https://telemetry.<base-domain>/v1/traces \
  --set-string otel.logsEndpoint=https://telemetry.<base-domain>/v1/logs
```
(T: traversal-03 §2.3)

- Chart **0.10+** requires `pipes.*` trust values. Chart **0.10.3+** mounts cert and key from a Kubernetes Secret as files; needs connector image 0.10.3+; if `image.tag` overridden must match app version. `podSecurityContext.fsGroup` must stay set (chart default **`65532`**). GitOps (Argo CD, Flux) and internal Helm mirrors supported. Pod connects within a few seconds; readiness probe gates traffic until connected. (T: traversal-03 §2.3)

#### A2.7.5 Install: Docker

```bash
docker run --rm \
  -e ENV_NAME=<name> \
  -e TRAVERSAL_CONTROLLER_URL=https://edge.<base-domain> \
  -e TRAVERSAL_CONNECTOR_ID=<id> \
  -e OTEL_EXPORTER_OTLP_PROTOCOL=http/json \
  -e OTEL_EXPORTER_OTLP_METRICS_ENDPOINT=https://telemetry.<base-domain>/v1/metrics \
  -e OTEL_EXPORTER_OTLP_TRACES_ENDPOINT=https://telemetry.<base-domain>/v1/traces \
  -e OTEL_EXPORTER_OTLP_LOGS_ENDPOINT=https://telemetry.<base-domain>/v1/logs \
  --user "$(id -u):$(id -g)" \
  -e TLS_DIR=/etc/traversal-tls \
  --mount type=bind,src="$PWD/client.crt",dst=/etc/traversal-tls/tls.crt,readonly \
  --mount type=bind,src="$PWD/traversal-connector-<id>.key",dst=/etc/traversal-tls/tls.key,readonly \
  -e TRAVERSAL_CAPABILITY_ROOTS=<value-from-the-app> \
  -e TRAVERSAL_CAPABILITY_ISSUER=<value-from-the-app> \
  -p 8080:8080 \
  traversalext/traversal-connector:v<version>
```
(T: traversal-03 §2.4)

- Version 0.10+ requires `TRAVERSAL_CAPABILITY_*`. Run from the directory holding `client.crt` and key; missing file fails with `bind source path does not exist`. `--user` maps the container user to the host user; breaks on rootless Docker and Podman. Podman: add `--userns=keep-id`; Podman on SELinux (Fedora, RHEL): add `,relabel=private` to both `--mount` options; rootless Docker: replace `--user` with `--user 0:0`. Health endpoints `/healthz` and `/readyz` on `HTTP_PORT` (default 8080). Connector reads files at startup; restart after replacing them. (T: traversal-03 §2.4)
- **CONFLICT (health port):** sample publishes `8080:8080` to the host, while architecture says the only listening port is internal health-check and "does not listen on any ports for external traffic". (T: traversal-03 §2.4, §10 C14)

#### A2.7.6 Connector configuration reference

Required:

| Helm value | Env var | Description |
|---|---|---|
| `envName` | `ENV_NAME` | Short environment label (e.g. `acme-prod`); tags metrics, logs, traces |
| `connectorID` | `TRAVERSAL_CONNECTOR_ID` | Connector UUID, **must be lower-case UUID**; sent on every request as `X-Traversal-Connector-ID` |
| `controllerURL` | `TRAVERSAL_CONTROLLER_URL` | `https://edge.<base-domain>`, no extra path |
| `controllerTLS.certPEM` and `keyPEM` | `TLS_DIR` | Client cert and key; from chart 0.10.3 stored in a Secret mounted at `/etc/traversal-tls/controller`; `TLS_DIR` holds `tls.crt` and `tls.key`; leaf cert first then intermediates |
| `controllerTLS.existingSecret` | n/a | Secret with `tls.crt`, `tls.key`, optional `ca.crt`; chart fails to render if neither form set |
| `pipes.trustedRoots.current` (or `pipes.capabilityKeys`), `pipes.capabilityIssuer` | `TRAVERSAL_CAPABILITY_ROOTS` (or `TRAVERSAL_CAPABILITY_KEYS`), `TRAVERSAL_CAPABILITY_ISSUER` | Capability trust values; required from chart/image 0.10 |
| `otel.metricsEndpoint`, `tracesEndpoint`, `logsEndpoint` | `OTEL_EXPORTER_OTLP_METRICS_ENDPOINT`, `..._TRACES_ENDPOINT`, `..._LOGS_ENDPOINT` | OTLP endpoints for Connector's own telemetry; required unless telemetry disabled |

(T: traversal-03 §2.5.1)

Optional:

| Helm value | Env var | Default | Description |
|---|---|---|---|
| `replicaCount` | n/a | `5` | Replicas |
| n/a | `ENV_LEVEL` | `production` | `production` or `development`; switches log format (text/JSON) and dev/release mode; in `development`, telemetry and `https://` requirements relaxed; does **not** change log verbosity |
| `proxyURL` | `EGRESS_PROXY_URL` | none | HTTP forward proxy to control plane; must start `http://`; must not intercept TLS (uses CONNECT) |
| `controllerTLS.caPEM` | `ca.crt` in `TLS_DIR` | system trust | CA for control plane if private CA |
| n/a | `HTTP_PORT` | `8080` | Health-check port |
| n/a | `REQUEST_TIMEOUT` | `60s` | Per-request timeout |
| `maxRequestBodySizeMB` | `MAX_REQUEST_BODY_SIZE_MB` | `32` | Max request body sent upstream |
| `maxResponseBodySizeMB` | `MAX_RESPONSE_BODY_SIZE_MB` | `32` | Max upstream response; applies only to responses from hosts covered by a redaction rule (buffered) |
| `maxDecodedResponseBodySizeMB` | `MAX_DECODED_RESPONSE_BODY_SIZE_MB` | `256` | Max response after decompression; same scope |
| `terminationGracePeriodSeconds` | `TRAVERSAL_TERMINATION_GRACE_PERIOD_SECONDS` | `45` | Whole seconds, **16 to 86400**; drain = value minus 15 s |
| n/a | `TRAVERSAL_PIPES_DRAIN_GRACE` | `30s` | Sets drain time directly; can only shorten; shorter wins |
| `podDisruptionBudget.enabled` | n/a | `true` | `false` renders no PDB |
| `podDisruptionBudget.maxUnavailable` | n/a | `25%` | Rounded up; use `minAvailable` instead to set a minimum |
| `topologySpreadConstraints` | n/a | none | Passed to pod spec |
| `disableTelemetry` | `TRAVERSAL_DISABLE_TELEMETRY` | `false` | Drops endpoints and removes forwarder. Warning: "highly discouraged"; Traversal's only view; support limited |

- Connector refuses a covered response that exceeds a limit instead of forwarding it. (T: traversal-03 §2.5.2)
- Removed since 0.10.0 (no effect): `MAX_TUNNELS_ALLOWED`, `MAX_CONCURRENT_REQUESTS`, `RECONNECT_INTERVAL`, `MAX_BACKOFF_DELAY`, `TLS_SERVER_NAME`. Replaced by `TRAVERSAL_TUNNELS_COUNT` (default **2**, max **8**), `TRAVERSAL_PIPES_MAX` (default **200**), `TRAVERSAL_PIPES_MAX_STREAMS` (default **100**). (T: traversal-03 §2.5.2)

Upstream TLS (internal services):

| Helm value | Env var | Default | Description |
|---|---|---|---|
| `upstreamTLS.caPEM` | `UPSTREAM_TLS_CA_BASE64` | system trust | PEM CA base64-encoded; from chart 0.10.3 mounted as file with `UPSTREAM_TLS_CA_FILE` |
| `upstreamTLS.existingSecret` | n/a | none | Secret with key `ca.crt`; pod won't start until it exists |
| `upstreamTLS.caFile` | `UPSTREAM_TLS_CA_FILE` | none | Path in container; mutually exclusive with base64 variable |
| n/a | `UPSTREAM_TLS_VERIFY` | `true` | Verify upstream TLS certs |

Supplied CA is added to system trust roots. (T: traversal-03 §2.5.3)

#### A2.7.7 Connector telemetry

- Connector reports its own metrics, traces and logs over OTLP. Logs also always go to stdout. Endpoints must be `https://` with a host; plain `http://` only for loopback (Helm forwarder uses this). Connector **exits at startup** if an endpoint is unset or invalid, unless telemetry disabled or `ENV_LEVEL=development`. (T: traversal-03 §2.6)
- `OTEL_SERVICE_NAME` default `traversal-connector`. `OTEL_EXPORTER_OTLP_PROTOCOL`: empty (chart default `http/json`), `grpc` or `http/protobuf` = gRPC, `http/json` or empty = HTTP; gRPC endpoints `https://host:port`; HTTP endpoints include the signal path. Helm key `otel.protocol`. **Chart 0.11.0+ defaults to `http/json`** (HTTPS on 443). Earlier charts defaulted to `grpc` on port **4317**. Chart fails to render if endpoint has no path and protocol is not gRPC. (T: traversal-03 §2.6)
- Helm forwarder (Alloy sidecar): default on in Kubernetes; buffers and retries; authenticates with `controllerTLS` identity; no own credentials; none outside Kubernetes. Helm keys: `otel.sidecar.enabled` (`true`; `false` exports directly), `otel.sidecar.image` (`traversalext/alloy`; override repository for mirror), `otel.sidecar.resources` (50m CPU; 128–256Mi memory). (T: traversal-03 §2.6)
- Health status "no data" causes: forwarder enabled but not running; telemetry cannot reach Traversal. (T: traversal-03 §2.6 / setup__connector-troubleshooting.md)

#### A2.7.8 Connector network controls and shutdown

- Restrict egress with the environment's network controls. Kubernetes `NetworkPolicy` can restrict by pod, namespace or IP CIDR, only if the cluster's network plugin enforces it. **`NetworkPolicy` cannot match DNS names**; hostname rules need an FQDN-aware policy, egress gateway or firewall. (T: traversal-03 §1.1.6, §2.8)
- AWS EC2 with IMDS enabled: require **IMDSv2** and set hop limit to **`1`**. Connector does not depend on AWS or IMDS. (T: traversal-03 §2.8)
- On stop (drain, eviction, rollout): stops accepting new pipes; tells clients on each open pipe to stop sending; Traversal routes next request to another replica. Closes idle pipes at once; waits only for in-flight requests. Requests still running when the drain ends are cut. (T: traversal-03 §2.9)
- Drain = `terminationGracePeriodSeconds` − 15; default 45 gives 30 s drain. (T: traversal-03 §2.9)
- Kubernetes 1.29+: telemetry forwarder runs as native sidecar. (T: traversal-03 §2.9)
- PDB: default 25% max unavailable rounded up; with 5 replicas, 2 can be down; with 1–3 replicas, 1 can be down. Kubernetes 1.27+: `podDisruptionBudget.unhealthyPodEvictionPolicy` defaults to `AlwaysAllow`. Upgrading to chart 0.12.0+ rolls the pods and applies these defaults. (T: traversal-03 §2.9)
- Docker: stop timeout at least **16 s** (`docker run --stop-timeout`, default 10) and `TRAVERSAL_TERMINATION_GRACE_PERIOD_SECONDS` set to same; Connector refuses to start if the variable is below 16. (T: traversal-03 §2.9)
- Changelog [1]: from connector **0.12.0**, a stopping Connector waits only for requests in flight; idle connector stops at once; Traversal routes new requests to another replica. (T: traversal-02 §1 / changelog.md)
- Changelog [5]: from connector **0.11.0**, telemetry over OTLP/HTTP on port 443, the port the connector already uses for the edge controller. (T: traversal-02 §5)

#### A2.7.9 Connector redaction (install side)

- Set `redaction.enabled` and supply rules in exactly one of: inline `redaction.rulesContent` (chart manages ConfigMap); `redaction.existingConfigMap`; `redaction.existingSecret` (chart 0.9+). Key must be **`redaction-rules.toml`**; mounted at `/etc/traversal/redaction-rules.toml`. `redaction.reloadInterval` default **`10s`**. Docker: `REDACTION_RULES_FILE=/etc/traversal/redaction-rules.toml` with read-only bind mount; `REDACTION_RELOAD_INTERVAL` default `10s`. (T: traversal-03 §2.7)
- Rule format and behaviour: A5.2.

#### A2.7.10 Release verification (Connector)

- Images signed with **Cosign**. Public key `https://raw.githubusercontent.com/InteractionLabs/traversal-connector/${VERSION}/cosign.pub`. Verify: `docker buildx imagetools inspect "${IMAGE}:${VERSION}"` for digest; `cosign verify --key cosign.pub "${IMAGE}@${DIGEST}"`. Chart checksum from `traversal-connector-charts-<version>.tgz` and `.sha256` (GitHub releases); `sha256sum --check` (macOS: `shasum -a 256 --check`). Images include platform SPDX SBOM and build provenance attestations, inspected via `docker buildx imagetools inspect ... --format '{{ json .SBOM }}'` and `.Provenance`. (T: traversal-03 §2.10)

#### A2.7.11 Connector health and troubleshooting

- Health page: profile > Settings > Infrastructure > Connectors > open connector > info icon next to status > **Connector health**. (T: traversal-03 §2.11)
- Status and metrics: **Online** (connected and working); **Waiting for connection** (never connected; normal right after deploy); **Offline** (connected before, has dropped); **Active tunnels** (`0` = not connected); **Requests (last hour)** and **% successful**. "Online doesn't mean healthy." Several integrations failing together points at the connector. (T: traversal-03 §2.11.1)
- Common issues (T: traversal-03 §2.11.2):
  - Sudden failures, `NO_ACTIVE_TUNNEL` or 503 across integrations: no active tunnel; check Offline and pods; run more than one replica; keep on latest version; contact Traversal if healthy but errors continue.
  - Stuck on Waiting for connection: outbound blocked (HTTPS/mTLS to controller on 443; telemetry on 443; OTLP/gRPC on 4317 for those configured that way); proxy/DNS/firewall/PrivateLink route not set up (`proxyURL` / `EGRESS_PROXY_URL`); wrong `controllerURL` (no extra path); connector ID wrong or truncated.
  - Changed to Offline after working: certificate expired (one-year; regenerate key and CSR, redeploy); changed cert but pods kept old one (restart pods); deploy or GitOps sync pruned something; network/firewall change.
  - Online but one integration failing: certificate error from internal system (add CA via `upstreamTLS.caPEM` / `upstreamTLS.existingSecret` or `UPSTREAM_TLS_CA_BASE64` / `UPSTREAM_TLS_CA_FILE`); redaction rule covers host and response refused (raise `MAX_RESPONSE_BODY_SIZE_MB` / `MAX_DECODED_RESPONSE_BODY_SIZE_MB`, or narrow rule `hosts`); update after upgrade break.
  - Health status shows no data: Helm forwarder enabled but not running (or `otel.sidecar.enabled=false`); telemetry cannot reach Traversal.
  - Pod stuck in `ContainerCreating`: `FailedMount` naming the upstream CA Secret: `upstreamTLS.existingSecret` missing or lacks key `ca.crt`.
  - Won't start / keeps restarting: cert or key missing or malformed; cert/key unreadable (check `existingSecret` keys `tls.crt`, `tls.key`, and `fsGroup`); controller URL or connector ID missing; capability trust values missing (0.10+); telemetry endpoints unset or not `https://`; **redaction rules file invalid or unreadable (connector refuses to run unredacted)**; wrong CPU architecture; registry cannot pull image (set `image.pullSecrets` or mirror; pin digest if policy).
- Helm render errors: `image.tag ... is older than this chart supports`; `podSecurityContext.fsGroup is required` (default `65532`); `otel.<signal>Endpoint needs a path` (chart 0.11.0+ sends OTLP/HTTP by default; gRPC endpoints `https://<host>:4317` need path form or `--set-string otel.protocol=grpc`); `terminationGracePeriodSeconds must be at least 16`, `must be at most 86400`, or `must be a whole number of seconds, 16 to 86400` (chart 0.12.0+). (T: traversal-03 §2.11.3)
- Support: `support@traversal.com`; include connector name and ID, health status, image digest and chart version. (T: traversal-03 §2.11.3)

### A2.8 Traversal Processor

#### A2.8.1 What it is

- Telemetry ingestion and processing service. Receives telemetry, extracts and indexes structured data into the platform. **Today accepts log data only**. (T: traversal-03 §1.1.7 / setup__processor.md)
- Ingest protocols: HTTP endpoints, OTLP over gRPC and HTTP, Splunk HEC endpoint; optional SQS adapter sidecar. (T: traversal-03 §1.1.7)
- Scales horizontally; no coordination across instances. Sends extracted data to Traversal over **mTLS**. Ships as container image deployed with Helm chart. (T: traversal-03 §1.1.7)
- Changelog (0.4.0): "Datums sink replaces Kinesis". (T: traversal-03 §3.17)
- Product: "Traversal Processor: turns high-volume logs into structured, searchable signals and is tuned as data volume changes." Both Connector and Processor are deployed and managed from the web UI; guided flow from sizing to deployment. (T: traversal-07 §Launch 4)
- Product changelog [79]: "The Traversal Processor runs alongside the Connector and **redacts** sensitive data (PII, secrets, customer identifiers, or any defined fields) before it leaves the network." (T: traversal-02 §79)

#### A2.8.2 Prerequisites

- Kubernetes cluster and Helm **3.14 or later**. An **existing `traversal` namespace**: the install command does **not** create it (run `kubectl create namespace traversal`). `openssl` for key and CSR. **Organization admin** role. Outbound from cluster to Traversal endpoints; registry access; image pull access before deploy. (T: traversal-03 §3.1)

#### A2.8.3 Images and registries

- Processor image `traversalext/traversal-processor` on Docker Hub, **private**. Chart `oci://registry-1.docker.io/traversalext/traversal-processor-charts`, **public**. Telemetry forwarder `traversalext/alloy` public. SQS adapter `traversalext/traversal-processor-sqs-adapter` private. Processor multi-platform `linux/amd64`, `linux/arm64`. (T: traversal-03 §3.2)
- Pull secret: `kubernetes.io/dockerconfigjson` Secret in release namespace, referenced as `image.pullSecrets: [{name: <pull-secret>}]`; covers processor, forwarder and SQS adapter. Internal mirror: `image.repository` and `image.pullSecrets`. (T: traversal-03 §3.2)

#### A2.8.4 Setup in web app

Navigation: profile > Settings > Infrastructure > Processors > **Add processor**. If Processors not visible, contact a Traversal representative.

1. **Details:** name; app shows the Processor ID, set by the install command as `traversalProcessor.dynamicConfig.deploymentId`.
2. **Certificate:** `openssl ecparam -name prime256v1 -genkey -noout -out <key-file>` and `openssl req -new -key <key-file> -out <csr-file> -subj "/" -addext "subjectAltName=URI:spiffe://traversal.com/tenant/<org-id>/<org-name>"`. Same CSR rules as Connector. Upload `.csr`; save returned certificate next to `.key`.
3. **Size:** `normal` or `large`; app recommends one.
4. **Deploy:** run `helm install` from the directory holding cert and key; app shows **Online** or **Offline** and allows re-check. (T: traversal-03 §3.3)

#### A2.8.5 Install and upgrade

```bash
helm install processor-<processor-id> \
  oci://registry-1.docker.io/traversalext/traversal-processor-charts \
  --version <version> \
  --namespace traversal \
  --set traversalProcessor.baseDomain=<base-domain> \
  --set traversalProcessor.account.id=<organization-id> \
  --set traversalProcessor.dynamicConfig.deploymentId=<processor-id> \
  --set traversalProcessor.size=normal \
  --set replicaCount=<replicas> \
  --set-file traversalProcessor.mtls.certPEM=./<certificate-file>.crt \
  --set-file traversalProcessor.mtls.keyPEM=./<key-file>
```
(T: traversal-03 §3.4)

- App upgrade command uses `helm upgrade` with **`--reset-then-reuse-values`** (new chart defaults including image versions, then user's values re-applied). Earlier app commands used `--reuse-values`, which keeps first-installed chart's image defaults; check pod images and rerun if older. Replacing the certificate moves the processor to the chart version in the command. (T: traversal-03 §3.4)
- Values file: `-f <your-values-file>.yaml` replaces `--set` flags; required values still apply. Health endpoint `/health` on `healthPort` (default **3001**). GitOps and internal Helm mirror supported. (T: traversal-03 §3.4)

#### A2.8.6 Ports and connectivity

| Default port | Protocol and purpose | Endpoint |
|---|---|---|
| `3000` | Native HTTP ingest; also Splunk HEC | `POST /batches/ndjson` (NDJSON logs); `GET /ping` |
| `3001` | Dedicated plain-HTTP health (`healthPort`) | `GET /health` |
| `4317` | OTLP over gRPC (HTTP/2) | `opentelemetry.proto.collector.logs.v1.LogsService/Export` |
| `4318` | OTLP over HTTP | `POST /v1/logs` |

(T: traversal-03 §3.5)

- Port 3000 is HTTP only (not gRPC or WebSocket). Processor TLS enables HTTPS on both HTTP ingest ports (3000 and 4318); health server stays plain HTTP; gRPC listener stays plaintext HTTP/2. (T: traversal-03 §3.5)
- Chart creates a **`ClusterIP`** Service by default and **no Ingress**. (T: traversal-03 §3.5)
- Ingress requirements: native HTTP or OTLP HTTP: HTTP-capable ingress, preserve paths and POST bodies; OTLP gRPC: gRPC/HTTP2-capable ingress or L4/TCP LB; backend plaintext HTTP/2 (terminate TLS upstream if required; TCP passthrough does not add TLS); health server keep internal (HTTP even when TLS enabled). "The processor relies on network controls to restrict ingestion." (T: traversal-03 §3.5)
- Connectivity tests: `curl --fail-with-body -i "http://${PROCESSOR_HOST}:3000/ping"`; `:3001/health`; `:4318/v1/logs` with body `{"resourceLogs":[]}`. Expected HTTP 200; `/ping` returns `{"service":"traversal-processor"}`; `/health` returns `{"status":"healthy","service":"traversal-processor"}`. gRPC test with grpcurl (`-plaintext`, `OTEL_PROTO_VERSION` default **`v1.7.0`**); server reflection **not** enabled. These send no log records; they check reachability and protocol only. (T: traversal-03 §3.5)

#### A2.8.7 Required values, mTLS and TLS

- Most keys under `traversalProcessor`; top-level exceptions: `replicaCount`, `image.*`, `resources`, `service`, `healthPort`, probes, scheduling, `pdb`, `extraEnv`, `extraEnvFrom`, `extraVolumes`, `extraVolumeMounts`, `envFiles`. (T: traversal-03 §3.6)
- `traversalProcessor.account.id`: organization UUID. `traversalProcessor.baseDomain`: e.g. `traversal.com`; chart derives ingest, configuration and telemetry URLs; domain only (no scheme, port, path or `ingest.` prefix; rejected). `traversalProcessor.dynamicConfig.deploymentId`: "Required in practice"; without it: no config fetch, no redaction, no dynamic fields, shows **Offline**. `traversalProcessor.mtls.*`: "Required in practice" (chart fails to render without an mTLS source). (T: traversal-03 §3.6)
- mTLS sources (exactly one): inline PEM (`mtls.certPEM` and `keyPEM`; use `--set-file`; chart base64-encodes and renders Secret); inline base64 (`mtls.certBase64` and `keyBase64`); existing Secret (`mtls.existingSecret` with keys `cert.pem` and `key.pem`; cert-manager writes `tls.crt`/`tls.key`, copy them); files (`mtls.certFile` and `keyFile`, PEM paths in container; mount via `extraVolumes`/`extraVolumeMounts`, CSI or init container; forwarder must also mount them). (T: traversal-03 §3.6)
- Inline PEM, base64 and existingSecret: mounted read-only in processor and forwarder; private key never placed in env; forwarder reads files from chart 0.10.0. A base64 field containing PEM (or PEM field containing base64) fails install. Unrecognized keys directly under `traversalProcessor` produce an advisory note from 0.7.0; nested typos not checked. (T: traversal-03 §3.6)
- TLS for ingestion: default plain HTTP on 3000 and 4318. Configure in `traversalProcessor.tls`; exactly one source: PEM files (`tls.enabled: true`, `certFile`, `keyFile`, e.g. `/etc/tls/tls.crt`, `/etc/tls/tls.key`); inline PEM (`certPEM`, `keyPEM`; chart base64-encodes, creates Secret, mounts read-only); inline base64 (`certB64`, `keyB64`). Install fails if more than one source, half a pair, `certB64`/`keyB64` contains PEM, or `certPEM`/`keyPEM` contains base64. Applies to both HTTP ingest listeners; not OTLP gRPC. (T: traversal-03 §3.9)
- **UNCLEAR / CONFLICT (key names):** `traversalProcessor.tls` uses `certB64`/`keyB64` while `traversalProcessor.mtls` uses `certBase64`/`keyBase64`; both spellings appear in the changelog; interchangeability not stated. (T: traversal-03 §10 C13)

#### A2.8.8 Endpoints and derived URLs

| Endpoint | Resolves to (from `baseDomain`) | Source |
|---|---|---|
| Ingest | `https://ingest.<baseDomain>/v2/datums` | (T: traversal-03 §3.7) |
| Configuration | `https://ingest.<baseDomain>:8443/v1/config` (only when `baseDomain` and `dynamicConfig.deploymentId` both set) | (T: traversal-03 §3.7) |
| Telemetry | `https://telemetry.<baseDomain>/v1/{signal}` (chart 0.11.0+). Earlier: `https://telemetry.<baseDomain>:4317` with forwarder on | (T: traversal-03 §3.7) |

- Explicit endpoint overrides derived one. Own collector: set all three of `traversalProcessor.observability.otel.metricsEndpoint`, `tracesEndpoint`, `logsEndpoint` as full URLs with signal path (chart 0.11.0+). Different ingest hostname: `traversalProcessor.traversalIngestion.endpoint` (setting only this leaves telemetry on Traversal's hosted endpoints). Telemetry through forward proxy: `traversalProcessor.observability.otel.forwardProxy`. Install output lists every resolved endpoint. Port **8443** needed for configuration fetch. (T: traversal-03 §3.7)
- Upgrading with own telemetry endpoints: must be full URLs with signal path; gRPC `host:port` endpoint fails render on 0.11.0. Port 443 alone may not be enough (config fetch uses 8443 when `dynamicConfig.deploymentId` set). (T: traversal-03 §3.14)
- **CONFLICT (8443):** processor page says config fetched on 8443 and "Opening 443 alone may not be enough"; BYOC egress list and security allowlisting do not mention 8443. (T: traversal-03 §10 C6)

#### A2.8.9 Sizing and throughput

| Size | Resources per pod | Recommended node | Guideline throughput per pod [vendor-measured] |
|---|---|---|---|
| `normal` | ~3 vCPU / 4 GiB | AWS `c8g.xlarge` | ~40,000 records/s, ~150 MB/s |
| `large` | ~7 vCPU / 8 GiB | AWS `c8g.2xlarge` | ~80,000 records/s, ~300 MB/s |

- `traversalProcessor.size` requires chart 0.4.0+. Scale up `normal` → `large`; scale out via `replicaCount`. Pin with `nodeSelector` for mixed node families. Throughput measured with ~4 KB average records, ~40% cluster compression, redaction disabled; vendor says validate against own traffic. Default `size` and default `replicaCount` not stated. (T: traversal-03 §3.8)
- SQS footprint: `normal` + adapter = **6 cores / 5 GiB** (sized for `c8g.2xlarge`); `large` + adapter = **11 cores / 11 GiB** (`c8g.4xlarge`). (T: traversal-03 §3.10)

#### A2.8.10 Log ingestion from Amazon SQS

- Off by default; chart **0.5.0+**. A sidecar in the same pod polls the queue and hands batches to the processor over loopback; no inbound path needed. Config: `traversalProcessor.sqsAdapter.enabled: true`, `queueUrl`, `region`. Every replica polls the same queue. (T: traversal-03 §3.10)
- Message format: NDJSON, one JSON object per line; one message may hold many lines. If wrapped: `traversalProcessor.sqsAdapter.ndjsonPayloadPath` as `|`-delimited path (e.g. `content|lines_str`). `indexStrategy` and `timestampStrategy` same as JSON ingest API. (T: traversal-03 §3.10)
- AWS permissions: `sqs:ReceiveMessage`, `sqs:DeleteMessage`, `sqs:GetQueueAttributes`, `sqs:ChangeMessageVisibility`. (T: traversal-03 §3.10)
- Credential routes (exactly one): EKS Pod Identity (`serviceAccount.create: true`, `serviceAccount.name`, create pod identity association, leave `serviceAccount.roleArn` unset; detected by `eks-pod-identity-agent` DaemonSet in `kube-system`); IRSA (`serviceAccount.create: true`, `serviceAccount.roleArn`); Kubernetes Secret for non-EKS (`traversalProcessor.sqsAdapter.existingCredentialsSecret` with `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, optional `AWS_SESSION_TOKEN`). (T: traversal-03 §3.10)
- Networking: without SQS interface endpoint, calls from private subnets go through NAT, billed per GB both directions. For VPC/PrivateLink endpoints set `traversalProcessor.sqsAdapter.endpointUrl`; empty = standard SQS from `region`. Adapter image 0.1.0 (chart 0.5.0), 0.1.1 (chart 0.9.1). (T: traversal-03 §3.10, §12.2)

#### A2.8.11 Splunk HEC endpoint

- Always on at port 3000; no chart config; requires chart **0.8.2+**. Paths: `POST /services/collector`, `POST /services/collector/event`, `GET /services/collector/health`, `GET /services/collector/health/1.0` (Vector's `splunk_hec_logs` sink checks this). Sender destination: `http://<processor>:3000/services/collector`. (T: traversal-03 §3.11)
- Supported senders: any HEC-format sender including Vector `splunk_hec_logs`, Splunk Edge Processor, Splunk Ingest Processor. **Not supported**: Splunk universal and heavy forwarders (S2S, raw TCP, syslog); route via **Cribl Stream** or **Vector**. (T: traversal-03 §3.11)
- **Auth:** accepts `Authorization: Splunk <token>`, basic auth with token as password, and `token` query parameter; also accepts requests with no token. **Tokens are not validated and senders are not authenticated**; restrict ingest port by network. (T: traversal-03 §3.11)
- Batches: concatenated JSON, whitespace/newline-separated, or single top-level JSON array; max **10,000 events** per batch. (T: traversal-03 §3.11)
- Response codes: accepted 200 `{"text":"Success","code":0}`; some events invalid 200 with `code: 0` and `invalid_events` = dropped count; no valid events 400 `code: 6`; unreadable body 400 `code: 6`; empty body 400 `code: 5`; more than 10,000 events 413 `code: 10`; processor busy 503 `code: 9` (sender should retry). Mixed batches: valid ingested, success returned; senders should **not** retry (duplicates). (T: traversal-03 §3.11)
- Field mapping: `event` object → top-level fields; `event` string or number → `_raw`; `time` → log timestamp; `index` → index; `host`, `source`, `sourcetype` → same-name fields; `fields` merged; metadata keys win over same-name keys inside `event`. Index missing → **`splunk-hec`**. Timestamp: `time` as Unix epoch s/ms/µs/ns, fractional supported; missing or unreadable → timestamped on arrival, unreadable value preserved in `time` field. Index and timestamp handling set per deployment in Traversal's published config, not Helm. (T: traversal-03 §3.11)
- Unsupported: `/services/collector/raw` and `/services/collector/ack` return **404**. (T: traversal-03 §3.11)

#### A2.8.12 Redaction on the Processor

- No rules file to mount. Rules arrive only via Traversal's published configuration; requires `dynamicConfig.deploymentId`; not available with static `traversalProcessor.fields`. Redaction off until rules configured. Rule changes take effect on next config refresh without restart. Rule `type` must be `regex-structured-data`; a bad key, unsupported `type` (e.g. `regex`), or non-compiling pattern rejects the whole configuration revision; new pod fails to start; running pod keeps last good config. (T: traversal-03 §3.12)
- Upgrading from chart before 0.8.0 with `traversalProcessor.redaction` set: read 0.8.0 changelog first. (T: traversal-03 §3.12)
- Full rule format: A5.2.

#### A2.8.13 Field statistics

- Off by default; Traversal enables per deployment; requires processor image **0.9.0+**. Each pod sends stats to the ingest endpoint **once an hour**. Per string field: path, count of logs carrying it, and a **HyperLogLog** sketch of values (estimates distinct count; values not contained). Fields changed by a redaction rule left out that hour. Non-string fields not measured. Memory cap **20 MiB** (`normal`), **36 MiB** (`large`). Used by Traversal to choose fields to cluster logs on. (T: traversal-03 §3.13)

#### A2.8.14 Processor telemetry forwarding

- Processor reports own metrics, traces and logs to Traversal over OTLP; separate from log data. Default: forwarder container (Alloy) buffers and retries; authenticates with mTLS identity; no own credentials; requires chart **0.4.1+**. Chart 0.10.1+ on Kubernetes **1.29+**: native sidecar under `spec.initContainers`; processor starts after forwarder ready; forwarder stops after processor exits. `helm template` needs `--kube-version`. (T: traversal-03 §3.14)
- Keys: `traversalProcessor.observability.otel.sidecar.enabled` (`true`; `false` exports directly); `sidecar.native` (`true`; `false` if admission policy requires all containers in `spec.containers`); `sidecar.image` (`traversalext/alloy`); `sidecar.resources` (50m CPU; 128–256Mi); `forwardProxy` (none); `otel.enabled` (disabling sets false; stops all telemetry export and removes forwarder). (T: traversal-03 §3.14)
- Port 443 only networks: chart **0.11.0+** sends OTLP/HTTP to `https://telemetry.<baseDomain>/v1/{signal}` on **443**; earlier charts used OTLP/gRPC on 4317 from forwarder. Pre-0.11 workaround: `sidecar.enabled: false` (no buffering; interruptions can drop telemetry). (T: traversal-03 §3.14)
- Do not disable telemetry; Traversal's only view. (T: traversal-03 §3.14)

#### A2.8.15 Startup logs, log level, throughput logs

- Startup logging (chart 0.9.1+): `kubectl logs <pod> | grep startup_section`. Lines include endpoints, config source, overridden settings. **Credentials never logged**; certs and keys reported by source only; proxies as `set` or `unset`. (T: traversal-03 §3.15)
- `config` line: `config_source` = `remote_endpoint` or `local_args` (static `traversalProcessor.fields`). A failed first config fetch is fatal (crash-loop). `overrides` line lists settings supplied via environment by variable name and source; never values. (T: traversal-03 §3.15)
- `traversalProcessor.logLevel` (chart 0.9.1+; default empty → `info`; `debug` logs each batch and per-request details). (T: traversal-03 §3.15)
- Throughput logging: `traversalProcessor.logThroughput: true` (off by default); each pod logs `processor throughput` every minute, followed by lines listing top sender IP addresses. Throughput logs contain rates, health values and sender IPs; no account, deployment, config or log content. Signals: `records_per_sec=0` (no data last minute); `http_responses_429`, `http_responses_503`, `grpc_errors` rising (at capacity; raise `replicaCount` or `size`); `output_errors` rising or memory growing while `records_per_sec` steady (cannot send to Traversal fast enough; check path including proxy). (T: traversal-03 §3.15)

#### A2.8.16 Processor status and troubleshooting

- Labels (Settings > Infrastructure > Processors): **Online** (healthy and sending); **Offline** (Traversal not receiving health reports); **Receiving data**; **Not receiving data** (up, no logs arriving); **Processing failed** (logs arriving but unreadable); **Backpressure** (more data than can keep up); **Volume (4h)**; **% accepted**, **% deferred**. (T: traversal-03 §3.16.1)
- Shows Offline: certificate missing or expired (row shows expiry date; regenerate key and CSR; redeploy); last health report older than **15 minutes**; static config (`traversalProcessor.fields` used because `deploymentId` unset) sends **no health reports**, so it shows Offline even when working; check `baseDomain`, `account.id`, `deploymentId`, 0.4.0 layout moves; crash-loop = failed first fetch. (T: traversal-03 §3.16.2)
- Not receiving data: log source not sending; wrong address/port for format (native JSON over HTTP, OTLP gRPC, OTLP HTTP, Splunk HEC). Processing failed: payload format doesn't match port. Backpressure or % deferred climbing: scale up (`normal` → `large`), scale out (`replicaCount`), filter or sample at source. Volume low, nothing deferred: oversized OTLP batches rejected silently; smaller batches; enable throughput logging. Redaction doesn't apply: set `dynamicConfig.deploymentId`; `config_source` should be `remote_endpoint`; bad rule rejects revision. `helm pull` returns 401: `helm registry logout` and `docker logout`. Pod can't pull image: pull secret must exist in release namespace. (T: traversal-03 §3.16.2)
- Two cases "usually on our side": intermittent 401s with valid certificate (retry batches, then contact); CloudWatch subscription ingest with no data. (T: traversal-03 §3.16.2)

#### A2.8.17 Processor changelog (chart versions, condensed)

| Chart | Changes | Image defaults and requirements |
|---|---|---|
| 0.10.1 | Forwarder starts before processor on K8s 1.29+ (native sidecar). Set `sidecar.native: false` if admission policy needs `spec.containers` | Processor image 0.9.0 |
| 0.10.0 | mTLS key removed from forwarder environment (forwarder reads files). **Field statistics** added (values not sent; redacted fields excluded). Forwarder image `traversalext/alloy` **v1.21.3** (earlier v1.18.0), with security fixes | Processor 0.9.0 |
| 0.9.1 | Startup configuration logging; overridden settings logging; throughput logging improvements; `logLevel` added (default info); forwarder exec liveness/readiness probes; SQS adapter image 0.1.1 | Requires processor 0.8.0 |
| 0.8.2 | **Splunk HEC endpoint** at `/services/collector`; gzip-compressed OTLP accepted; `logThroughput` added (off by default) | Requires processor 0.7.2 |
| 0.8.1 | More efficient configuration delivery | Processor 0.7.1 |
| 0.8.0 | **Redaction rules move to processor configuration**; chart removes `traversalProcessor.redaction` and the rendered ConfigMap. Rule changes take effect without restart. **WARNING:** if values set `traversalProcessor.redaction`, contact Traversal first; upgrade removes mounted rules file and **no data redacted until rules moved** | Requires processor 0.7.0 |
| 0.7.0 | `traversalProcessor.baseDomain` added; chart derives URLs; explicit endpoints override; install output lists endpoints and advisory notes (notes never fail install) | Processor 0.6.0 |
| 0.6.0 | `mtls.certPEM`/`keyPEM` (and ingest `tls.certPEM`/`keyPEM`) accept PEM directly; install-time encoding validation; mTLS key removed from pod env; **operational counters** reported with each configuration fetch (counters and identifiers only). Upgrade restarts processor once | Processor 0.6.0 |
| 0.5.0 | **Log ingestion from Amazon SQS** (off by default). Backpressure instead of memory growth when output latency spikes | Processor 0.5.0; SQS adapter 0.1.0 |
| 0.4.1 | **Telemetry forwarder sidecar** (Alloy), on by default; fails to render without mTLS source. `mtls.existingSecret` added. Self-reported metrics can egress via forward proxy | Processor 0.4.0 |
| 0.4.0 | **Reorganized values layout** (K8s settings top level; processor settings under `traversalProcessor`); `traversalIngestion.endpoint`; **size presets**; **Datums sink replaces Kinesis** | Processor 0.4.0 |
| 0.2.1 | Client cert delivered as read-only file from Secret, not env var | Processor 0.2.6 |

(T: traversal-03 §3.17)

- Traversal changelog [52]: Processor 0.4.0 "rebuilt ingest and processing engine"; more detailed `processor.*` metrics. (T: traversal-02 §52)

### A2.9 Traversal PrivateLink

- Connects customer VPCs to Traversal's dedicated deployments over the AWS private network, with no public IPs, internet gateways or VPC peering. Applies to single-tenant SaaS and BYOC. (T: traversal-03 §4.1 / setup__privatelink.md)
- Four endpoint services: **`api`**, **`app`** (web application), **`edge`** (Connector), **`ingest`** (Processor). Service name form `com.amazonaws.vpce.<region>.vpce-svc-xxxxxxxxxxxxxxxxx`. (T: traversal-03 §4.1)
- Traversal publishes CloudFormation template creating one VPC Interface Endpoint per service with customer-supplied security groups. Security group rule: inbound **HTTPS (443)** from the CIDRs that must reach that service. Traversal hostnames resolve to private IPs inside authorized VPCs only. Wildcard server certificate issued by the customer's own CA for a domain the customer owns. (T: traversal-03 §4.1)
- Traversal shares (secure channel): endpoint service names (one per service); Route53 private hosted zone ID and its four nameservers; subdomain resolving Traversal endpoints (e.g. `traversal.<your-company>.com`). Customer needs: AWS account and VPC for interface endpoints; subnet IDs (one per AZ recommended); CIDR ranges of every client network; a parent zone with NS record ability. (T: traversal-03 §4.2)
- Steps: (1) delegate subdomain via NS record on parent zone to the four nameservers; (2) deploy `https://templates.traversal.com/traversal-privatelink-consumer.yaml` in the account and region of endpoints (parameters: four `*EndpointServiceName` values, VPC ID, subnet IDs, client CIDRs; outputs `ApiEndpointDnsName`, `AppEndpointDnsName`, `EdgeEndpointDnsName`, `IngestEndpointDnsName`); (3) associate each authorized VPC with private hosted zone: `aws route53 associate-vpc-with-hosted-zone --hosted-zone-id <hosted-zone-id> --vpc VPCRegion=<region>,VPCId=<vpc-id>`; (4) send four `*EndpointDnsName` outputs to Traversal, which creates CNAMEs. (T: traversal-03 §4.3)
- Multi-VPC: repeat; each VPC needs own four interface endpoints and hosted-zone association. DNS-only VPC (e.g. an admin VPC): no interface endpoints; share VPC IDs; run association command. (T: traversal-03 §4.3–4.4)
- DNS model: private Route53 hosted zone; CNAMEs to Interface Endpoint DNS names; not resolvable from public internet. (T: traversal-03 §4.5)
- PrivateLink references: Processor ingest over PrivateLink (Processor Endpoints); BYOC "establish PrivateLink endpoints" is a Forward Deployed Engineer task; Connector tunnel optionally via PrivateLink service endpoint; "PrivateLink route not set up" listed as a cause of Waiting for connection. (T: traversal-03 §4.6)
- Changelog [77]: PrivateLink "traffic stays on the AWS backbone and does not cross the public internet"; with outbound-only Connector gives "a fully private data path with no public endpoints". (T: traversal-02 §77)
- Resolve: no PrivateLink feature documented in R2/R3/R5 sources; private connectivity is via the Satellite (A2.1). (R: resolve-03 passim; R: resolve-06 §6.4)

---

## A3. Networking and egress

### A3.1 Resolve networking

- Satellite to Resolve: outbound only, bidirectional gRPC over HTTP/2 streaming; no inbound. Long-lived connections "spanning over 30 minutes". (R: resolve-03 §1.7)
- Proxies: if the proxy supports long-lived HTTP/2 streaming it works; otherwise allowlist the static Resolve IP block **`18.97.138.16/29`** (8 IPs). (R: resolve-03 §1.7, §18)
- Satellite makes HTTP requests to local on-prem integrations and to Kubernetes. (R: resolve-03 §1.7)
- AKS: outbound HTTPS from host cluster to Resolve SaaS; pod must reach every API server; private clusters via private endpoint (VNet peering and private DNS). (R: resolve-03 §3.5)
- ECS: VPC DNS support and hostnames enabled; internet access to Resolve SaaS; security group HTTPS 443 to Resolve SaaS and to integration endpoints; NFS 2049 to EFS SG when Git uses EFS. (R: resolve-03 §2.7)
- Cloud integrations are queried from Resolve's cloud; for private VPC or self-hosted tools, the Satellite proxies queries ("Private VPC or self-hosted logs: use the Satellite to proxy queries."). (R: resolve-03 §7.1)
- Customer network policy can block Resolve; the fix is to allow the ResolveAI cloud or the Satellite egress IP ("Connection times out: network policy blocks Resolve"). (R: resolve-04 §ClickHouse, Verify / clickhouse.md)
- GitHub IP allowlist: contact `help@resolve.ai` to manage the allowlist so ResolveAI can connect to the GitHub org. (R: resolve-03 §6.8 / app-for-github.md)
- Customer domain allowlisting on Satellite: `domainAllowList` (A2.1.10). (R: resolve-03 §1.10)
- Satellite Git network: `git clone`, `git fetch` over HTTPS only; SSH URLs not supported. (R: resolve-03 §5.1, §5.2)

### A3.2 Traversal SaaS allowlisting (multi-tenant only)

Source: (T: traversal-03 §5 / responsible-use__security.md). IPs "are expected to remain stable, but may change due to infrastructure maintenance operations. Traversal does not guarantee IP address permanence."

Direct integrations (SaaS only, not via Connector) — add to service-side allowlists:

| IP address |
|---|
| `50.112.45.78` |
| `35.162.155.1` |
| `52.43.83.98` |

Connector (SaaS only) connects to `edge.traversal.com`; exports telemetry to `telemetry.traversal.com`:

| `edge.traversal.com` | IP |
|---|---|
| | `44.254.181.73` |
| | `16.148.183.36` |
| | `54.71.194.238` |

| `telemetry.traversal.com` | IP |
|---|---|
| | `184.33.54.68` |
| | `44.230.130.223` |
| | `100.22.80.68` |

- Telemetry port: **443** by default from Connector **0.11.0**; earlier versions and OTLP/gRPC-configured connectors use **4317**. If restricting by port, allow the port named in the telemetry endpoint. (T: traversal-03 §5.2)

Processor (SaaS only) sends to `ingest.traversal.com`; exports telemetry to `telemetry.traversal.com`:

| `ingest.traversal.com` | IP |
|---|---|
| | `52.13.31.181` |
| | `16.146.208.114` |
| | `44.241.232.92` |

- `telemetry.traversal.com` IPs are the same three as the Connector list. Processor telemetry port 443 from chart **0.11.0**; earlier charts use 4317 when the default forwarder is on. (T: traversal-03 §5.3)
- The IP lists **do not apply** to single-tenant SaaS and BYOC. (T: traversal-03 §5.4)
- Other egress endpoints named in setup pages: Connector HTTPS/mTLS to controller URL and telemetry endpoint on 443; Processor outbound to ingest, telemetry and config endpoints (8443 note A2.8.8). (T: traversal-03 §5.5)
- Open gap: edge/ingest/telemetry IPs for single-tenant and BYOC not given. (T: traversal-03 §11.5)

### A3.3 Traversal BYOC network

#### A3.3.1 VPC and subnets

- Entire BYOC environment in a dedicated VPC, across multiple availability zones, in **private subnets**. (T: traversal-03 §1.3.1)
- Dedicated **`/20`** block for the VPC (page calls it a "Class A CIDR block" — terminology mismatch, `/20` is not Class A). (T: traversal-03 §1.3.1, §10 C12)
- At least **three `/22`** private subnets, one per distinct AZ. Public subnets, when used, are **`/24`** and fit within the remaining `/22`. (T: traversal-03 §1.3.1)

#### A3.3.2 Ingress (through PrivateLink service endpoints)

- No inbound connections from the public internet by default; access routed through the customer's private network. (T: traversal-03 §1.3.2)
- Required inbound: users to Traversal web application and API; Connector to Edge Controller in BYOC; Processor to BYOC data ingest endpoint (if deployed). (T: traversal-03 §1.3.2)
- Slack integration: inbound webhooks from Slack to the Traversal API in BYOC must be allowed, typically `https://slack.<customer>.traversal.com`. (T: traversal-03 §1.3.2)

#### A3.3.3 Egress (must be allowed)

| Destination | Purpose |
|---|---|
| `login.traversal.com`, `*.auth0.com` | Authentication |
| `telemetry.traversal.com` | Usage telemetry; and system telemetry unless kept in-environment |
| `*.rudderstack.com` | User telemetry |
| `*.pagerduty.com` | Monitoring and alerting |
| `api.sendgrid.com` | Transactional email |
| `*.tailscale.com` | Operational VPN (required for upgrades, maintenance, support) |
| `*.okta.com` | Authentication of Traversal operators with Traversal's IdP |
| `*.letsencrypt.org` | SSL/TLS certificate issuance |
| `*.github.com`, `*.githubusercontent.com` | Pulling platform repos (deploy and upgrades) |
| `*.ghcr.io`, `*.docker.io`, `*.cloudflare.docker.com` | Third-party Docker images and Docker Hub layers |
| `*.pypi.org`, `files.pythonhosted.org` | Python dependencies |
| `*.slack.com` | Traversal Slack app (if configured) |
| `api.anthropic.com` and/or `api.openai.com` | LLM providers, if not using Bedrock |

(T: traversal-03 §1.3.3 / architecture__byoc.md)

- AWS service APIs (EKS, EC2, S3, ECR, STS, Bedrock if used): allow outbound HTTPS to `*.amazonaws.com` and `*.api.aws`, or provision VPC endpoints for the services. (T: traversal-03 §1.3.3)
- End-user reachability: `<customer>.traversal.com` and `api.<customer>.traversal.com`; `login.traversal.com` and `*.auth0.com`; `*.rudderstack.com`. (T: traversal-03 §1.3.3)
- Tailscale and Okta domains are for Traversal operators' access, not customers' users. (T: traversal-03 §1.3.3)
- **UNCLEAR:** the BYOC egress list does not include port 8443 for Processor configuration fetch. (T: traversal-03 §10 C6)

### A3.4 Traversal Connector and Processor network controls

- Connector: Kubernetes `NetworkPolicy` per pod, namespace or IP CIDR, only when plugin enforces; **NetworkPolicy cannot match DNS names**; hostname rules need FQDN-aware policy, egress gateway or firewall. (T: traversal-03 §1.1.6, §2.8)
- Connector forward proxy: `proxyURL` / `EGRESS_PROXY_URL`; `http://` scheme; must not intercept TLS (uses CONNECT). (T: traversal-03 §2.5.2)
- Processor: "relies on network controls to restrict ingestion"; Splunk HEC tokens not validated, so restrict the ingest port by network. (T: traversal-03 §3.5, §3.11)
- Processor ingress through ingress controller or LB; `ClusterIP` service, no Ingress by default. (T: traversal-03 §3.5)
- SQS: VPC interface endpoints via `sqsAdapter.endpointUrl`; otherwise NAT. (T: traversal-03 §3.10)
- Processor telemetry through forward proxy: `observability.otel.forwardProxy`. (T: traversal-03 §3.14)
- Connector only listening port is the health endpoint (see A2.7.5 CONFLICT). (T: traversal-03 §1.1.6)
- Connector Helm forwarder default-on in Kubernetes; no forwarder outside Kubernetes. (T: traversal-03 §2.6)

### A3.5 Traversal integration network access ("Network Access Needed")

- Where a service endpoint is not reachable from the internet, the integration is connected through a Traversal Connector deployed in a network that can reach it. In the form the user selects the connector under **Network Access Needed** (wording on most pages) or **Network Access** (MCP). (T: traversal-04 §0.3 / integrations)
- The Connector changes the network the calls come from, not how Traversal authenticates. (T: traversal-04 §0.3 / azure-resource-manager)
- Connector required for: Kubernetes (API endpoint reachable and certificate validated with upstream trust configuration); GitHub/GitLab private or self-hosted; ClickHouse "not reachable from the internet" tip; VictoriaMetrics (tell representative); Grafana, Prometheus, Mimir, Loki, Elasticsearch, OpenSearch, Splunk, Tempo, Alertmanager, Sentry, ServiceNow, Jira, Confluence, AppDynamics, Azure Resource Manager, Azure DevOps (per "Connector: Yes" in each page). (T: traversal-04 §0.3 and each integration's "Connector" bullet)
- Connector "not mentioned" for: AWS Account, CloudWatch, Coralogix, Datadog, FireHydrant, incident.io, Linear, Microsoft Teams, MotherDuck, Notion, PagerDuty, Slack, ThousandEyes. (T: traversal-04 §0.3)
- MCP servers: Network Access = connector or **Public internet** (shown when org has a connector); pick connector if server or OAuth token endpoint is not public. (T: traversal-04 MCP settings table)
- Kubernetes integration: a Connector must reach the API endpoint; the Connector validates the API server's TLS certificate using upstream trust configuration (private CA added there). (T: traversal-04 §Kubernetes)

---

## A4. Secret management and credential handling

### A4.1 Resolve secret management (Satellite)

Source: (R: resolve-02 §5 / secret-management.md), (R: resolve-03 §1.10, §1.11, §19).

- Secret types: (1) **Ingest token** authenticates the Satellite to the Resolve backend over an encrypted channel. (2) **Integration tokens** authenticate with on-premises data sources (Grafana, Elasticsearch, Splunk, etc.). (R: resolve-02 §5.1)
- Mounted as files at `/etc/secrets/<secret-name>/` (per the Satellite page; see A2.1.9 CONFLICT). "Raw secret values are never exposed to Resolve's Cloud and stay inside the Satellite deployment." (R: resolve-02 §5.1)
- Practice stated: use Kubernetes Secrets and encrypt etcd at rest. (R: resolve-02 §5.1)
- Production recommendation (note box): secret management approved by security team; K8s Secrets with etcd encryption at rest; or integrate HashiCorp Vault, AWS Secrets Manager, Azure Key Vault or Google Secret Manager through **External Secrets Operator**. (R: resolve-02 §5.1)
- Secret-manager list conflict: resolve-satellite.md names AWS Secrets Manager, Azure Key Vault, HashiCorp Vault; git-on-satellite.md adds Google Secret Manager. (R: resolve-03 §19.1 item 12)
- Ingest token via Kubernetes Secret: `kubectl create secret generic resolve-satellite-token --from-literal=token=<your-resolve-satellite-token>`; values `ingest.tokenSecretName: resolve-satellite-token`, `clusterName`, `environment`. Best practice: cluster admin applies the values file; do not check it into version control. The Satellite reads token from secret at runtime. (R: resolve-02 §5.2)
- Ingest token with external secrets manager: prerequisites Secrets Store CSI Driver and a secret named `resolve-satellite-token` in the secrets manager holding the token. `SecretProviderClass` (`apiVersion: secrets-store.csi.x-k8s.io/v1`, `kind: SecretProviderClass`, name `resolve-satellite-secrets`, `spec.provider: <your-provider>` e.g. aws, azure, gcp, vault). Values: `ingest.providerSecretName: resolve-satellite-token` and `externalSecretsStore.secretProviderClass: resolve-satellite-secrets`. Token mounts from `/mnt/secrets-store/resolve-satellite-token`; secret must hold token as plain text or as JSON with a `token` key. (R: resolve-02 §5.3)
- Integration tokens: `kubectl create secret generic <secret-name> --from-literal=token="<your-api-token>"`; key names differ by integration (e.g. Logz.io `apiToken`). Multiple credentials: multiple `--from-literal` flags. Values: `integrations.<name>` with `type`, `create: true`, `secretName`, `connection`. (R: resolve-02 §5.4)
- Helm chart file watcher detects integration changes; no manual restart (see A2.1.9 CONFLICT). (R: resolve-02 §5.4)
- Commands: `kubectl get secret <secret-name>`; read value: `kubectl get secret <secret-name> -o jsonpath='{.data.<key>}' | base64 -d` (page warns to be careful). Secret resource: `apiVersion: v1`, `kind: Secret`, `type: Opaque`, base64 `data`. (R: resolve-02 §5.5)
- Kubernetes secret `stringData` accepts plain text which is base64-encoded automatically. (R: resolve-05 §7.2)
- MCP secret methods: `secret:` (Helm creates and mounts; simplest) or `secretName:` (existing Secret e.g. from Vault or External Secrets Operator); not both; if neither, no secrets at runtime. Helm creates a K8s Secret from `secret:`, mounts it as files at `/etc/secrets/<integration-name>/`, each key becomes a file, merged at runtime into the connection object as top-level properties (so `$.token` resolves to `token`). (R: resolve-03 §15.7)
- Secrets per integration (Satellite): see A2.1.11 Secret key table. Git tokens: `tokenAuthCredentials`, `gheAuthCredentials`, `trustedCertificateOverrides`, `commitSigningPrivateKey`; "For Satellite, store ... in a K8s Secret (`secretName`), not inline." (R: resolve-03 §5.8)
- Secrets-at-rest on ECS: AWS Secrets Manager (prefix `resolve/satellite/`). (R: resolve-03 §2.5–2.6)
- Sidecar secret resolution: `$.load.<NAME>` placeholders resolved from K8s secret env var or mounted file; "the Satellite process never sees raw API keys" (A2.4). (R: resolve-02 §4.6)
- Kubernetes secret read commands and rotation: Git rotate credentials: generate new token; update Secret; `kubectl apply -f git-credentials.yaml`; `kubectl rollout restart statefulset/resolve-satellite` if needed. (R: resolve-03 §5.8)
- Kubernetes Satellite values for kubeconfig: Secret key `kubeconfig.yaml`; AKS inline `secret.kubeconfig`. Kubeconfig holds only API server address and CA for AKS (no tokens). (R: resolve-03 §3.1)
- Non-Kubernetes secret store for ECS: `IntegrationsConfig` takes YAML; all credentials in Secrets Manager. (R: resolve-03 §2.10)
- Resolve credentials for write tools: "Write credentials are stored encrypted and used only by the execution engine, and only after approval" and "never passed to the agent." (R: resolve-07 §blog delegate-oncall-workload-to-agents; R: resolve-07 §blog building-agents-you-can-trust)
- Resolve credentials storage in integration: GCP service account key is "stored securely within your Resolve AI integration configuration" (site); Datadog API credentials "stored securely within your infrastructure and never transmitted to Resolve AI's cloud" (site, but UI setup pastes keys). **CONFLICT** — see Part C. (R: resolve-05 §13 item 7; R: resolve-05 §7.4)
- Resolve Azure: client secret "Shown once" in Entra. (R: resolve-03 §10.3)

### A4.2 Resolve credential scoping and "Runs as"

- Integration credential default: action runs with integration's shared credentials. (R: resolve-02 §1.10)
- GitHub App exception: action needing approval can run as the approver (their own GitHub account). Approver signs in via GitHub standard OAuth at first approval (opens Resolve in browser from Slack/Teams). Resolve gets a GitHub App user token for the approver, **stored encrypted for at most 8 hours**; no refresh tokens. If approver not connected, action does not run; **Resolve never falls back to shared credentials**. If GitHub refuses approver, nothing changes and request recorded denied. An action whose tool is **Always allow** always uses shared credentials. Per-user credentials work on **github.com only**. (R: resolve-02 §1.10)
- Runs-as in audit: `credential_used` = `shared` or `user`. (R: resolve-02 §1.10, §2.3)
- Approver runs work only with the Resolve-managed app on github.com; a write set to **Always allow** always runs as Resolve. Resolve records who requested and who approved each write. (R: resolve-03 §6.4)
- Runs as options: **Resolve** (GitHub App's own credentials; audit log shows app as actor) or **Approver** (approver's account; write can only do what both app and approver allow). Choose under **Runs as** per tool in Tool permissions. (R: resolve-03 §6.4)
- Per-user GitHub approval requirement: approver must have connected GitHub. (R: resolve-02 §1.10)
- AWS: write role separate from read role; "Resolve sends one External ID for both roles". Using read role for writes means "every read runs with write permissions". (R: resolve-03 §7.4)
- Azure write-capability: none documented. (R: resolve-03 §10)
- Credential rule: "Investigations need only read access." Customers scope API keys to minimum: read-only for investigation, write only for integrations used with write tools. (R: resolve-02 §3.2, §3.6)
- Credentials: "every integration uses customer-provided credentials: API keys, OAuth or service accounts. The customer sets what they can access and can revoke at any time." (R: resolve-02 §3.2)

### A4.3 Traversal credential and certificate handling

- Connector private key and CSR generated on the customer's machine; "the key never leaves the environment". Only the `.csr` is uploaded. (T: traversal-03 §2.2)
- CSR rules: NIST P-256 EC key only; SHA-256/384/512; empty subject; one SAN URI (SPIFFE, `spiffe://traversal.com/tenant/<org_id>/<org_name>`). (T: traversal-03 §2.2)
- Certificate validity one year; up to two active certificates per connector. Rotate by regenerating key and CSR in app and redeploying. (T: traversal-03 §2.2, §2.11.2)
- Processor mTLS sources: inline PEM, inline base64, existing Secret (`cert.pem`/`key.pem`), or file paths; the private key is never placed in env (chart 0.6.0+, forwarder reads files from 0.10.0). (T: traversal-03 §3.6; changelog 0.6.0, 0.10.0)
- Processor certificate delivered as read-only file from a Secret, not env var (chart 0.2.1+). (T: traversal-03 §3.17)
- Processor redaction rules and config fetched from Traversal; "Credentials never logged" in startup logs; proxies logged only as `set`/`unset`. (T: traversal-03 §3.15)
- Connector "stateless"; no credential persistence stated. (T: traversal-03 §1.1.6)
- Connector upstream TLS CA for internal systems: `upstreamTLS.caPEM` / `UPSTREAM_TLS_CA_BASE64` / existing Secret key `ca.crt` / `UPSTREAM_TLS_CA_FILE`. (T: traversal-03 §2.5.3)
- Splunk HEC tokens: not validated (A2.8.11). (T: traversal-03 §3.11)
- SQS credentials: EKS Pod Identity, IRSA, or Secret with `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, optional `AWS_SESSION_TOKEN` (exactly one route). (T: traversal-03 §3.10)
- Integration credentials (Traversal): per-integration auth; examples: AppDynamics OAuth client with Client ID format `<apiClientName>@<accountName>`, Client Secret shown once; Dynatrace API token / OAuth client, Account URN; Azure Workload Identity Federation (no secret, "short-lived token per API call (expires within minutes). No password, API key or secret is shared or stored"); GitLab project/group/personal access tokens; GitHub App or PAT; ServiceNow OAuth client; Notion internal integration token (`secret_`). (T: traversal-04 integrations)
- Traversal: "Credentials stored securely"; Slack tokens stored securely. (T: traversal-01 §Slack/Teams data)
- Traversal: Teams "credentials stored securely". (T: traversal-01 Teams)
- Traversal Connector and Processor image signing with Cosign; SBOM and provenance (A2.7.10). (T: traversal-03 §2.10)
- Traversal service account API keys: created in web app, shown once; "copy token into a secret manager". Secret manager examples: 1Password, AWS Secrets Manager, Vault. (T: traversal-02 §98; T: traversal-03 §9.3.2)
- Traversal MCP OAuth: "Access and refresh tokens are stored encrypted and refreshed automatically". (T: traversal-04 integrations, Generic OAuth 2.0)
- Resolve guidance (not a Traversal control): "never store credentials in plaintext in config files or source control; keep the token in the CI secret store" (Teams API). (R: resolve-02 §10.2)
- Resolve DNS Tap guidance: "Never store credentials in plaintext... Always use Kubernetes secrets." (R: resolve-03 §4.3)
- Kubernetes Satellite default: Kubernetes integration uses in-cluster ServiceAccount; site "Connect any Kubernetes-conformant cluster through a Traversal Connector using ServiceAccount credentials, or use the AWS EKS setup with short-lived, cross-account authentication." (T: traversal-02 / changelog.md, Kubernetes entry)

### A4.4 Traversal operator and customer-side secret rules

- Traversal: "Secrets management: Traversal" in SaaS, single-tenant and BYOC (responsibility matrix). (T: traversal-03 §1.2.1)
- Revoke credentials granted to Traversal integrations: "You" in all deployments. (T: traversal-03 §1.2.1)
- Customer responsibility: "Audit and rotate credentials regularly." (R: resolve-02 §3.6)

---

## A5. Sensitive-data redaction

### A5.1 Resolve Sensitive Data Redaction

Source: (R: resolve-02 §4 / sensitive-data-redaction.md) unless noted.

#### A5.1.1 Purpose and categories

- Purpose: ensure sensitive data in logs or traces does not reach ResolveAI storage. (R: resolve-02 §4.1)
- Categories named: PII, customer-identifiable information (CII), cardholder data (CHD). Stated relevance: PCI, DSS, GDPR. (R: resolve-02 §4.1)
- Data subject to redaction: logs (entire raw log messages); spans/traces (attributes and tags); metrics (all metric names and label values). (R: resolve-02 §4.2)

#### A5.1.2 Three options

1. **Cloud**: advanced settings on a cloud-based integration page (example Datadog). Turn on **Redaction Config** in the integration's settings. Default: redacts "all JSON paths listed in the 'Supported data types and observability platforms' section" (section not in the page — UNCLEAR). Extra custom target JSON paths can be added; example `$.data[*].attributes.spans[*].mytags..*`. (R: resolve-02 §4.4)
2. **Satellite**: redaction with standard regexes in `redactionConfig` in Helm values. (R: resolve-02 §4.1, §4.5)
3. **Sidecar**: deployed alongside the Satellite to customise redaction logic (security sidecar; A2.4). (R: resolve-02 §4.1, §4.6)
- The approach depends on the integration (on-prem or cloud observability tool). (R: resolve-02 §4.1)
- Option-naming conflict: the option 2 heading reads "On-Prem Redaction from Satellite Sidecar" while the Security Sidecar is a separate proxy. (R: resolve-02 §15 item 8)

#### A5.1.3 Built-in patterns (10, regex-based, two groups)

| Group 1 | Group 2 |
|---|---|
| Email | Card expiration date |
| Phone number | SSN |
| DOB | EIN |
| Credit card number | IP Address |
| Bank account | US street address |

- The page does not name secrets or tokens as built-in patterns; the security FAQ says "PII, secrets, tokens". **CONFLICT** (R: resolve-02 §4.3, §15 item 6).
- When redaction is enabled, built-in patterns always apply (Satellite section). (R: resolve-02 §4.3)
- No regex text, locale or per-country scope given for SSN, EIN or DOB. (R: resolve-02 §16)
- Site claim: "No PII, PHI, or sensitive data. Minimal data required to deliver value - redaction is quick and easy." (R: resolve-05 §7.1)

#### A5.1.4 Satellite redaction configuration

Enable (`resolve-values.yaml`): integration block with `connection.redactionConfig.enabled: true`. Example in source uses `type: grafana` with `region`, `accessKeyId`, `secretAccessKey` (AWS-style fields; likely example error, **UNCLEAR**). (R: resolve-02 §4.5)

Custom patterns:

```yaml
integrations:
  opensearchIntegration:
    type: opensearch
    create: true
    secretName: <name-from-your-secret-manager>
    connection:
      url: <string>
      redactionConfig:
        enabled: true
        additionalRegexPatterns:
          - "[Aa]pi[Kk]ey=[A-Za-z0-9]+"
        redactFieldNames:
          - "authorization"
          - "http.request.header.*"
```
(R: resolve-02 §4.5)

| Field | Description |
|---|---|
| `additionalRegexPatterns` | Regex applied in addition to built-ins. Each match replaced with `*redacted*` |
| `redactFieldNames` | Field names whose whole value becomes `*redacted*`. **Requires Satellite newer than v1.1.61** |

- `additionalRegexPatterns`: JavaScript regex syntax; **case sensitive**; leading `(?i)` invalid (use `[Aa]`); a non-compiling pattern is skipped and the Satellite logs `Invalid regex pattern`. (R: resolve-02 §4.5)
- `redactFieldNames`: matching **not** case sensitive; a name matches the end of a field's dotted path at any depth (`authorization` matches `request.headers.authorization`); matches whole path segments (`id` matches `user.id`, not `user_id`); end with `.*` to cover all fields under it (`http.request.header.*`); `*` not supported elsewhere; use field names, not JSON paths (`$.user.id` rejected). (R: resolve-02 §4.5)
- Verify: web app integrations page; an automatically created integration based on the configuration shows whether redaction is enabled. Redeploy triggers automatic redaction. (R: resolve-02 §4.5)
- Datadog Satellite example: `redactionConfig.targetJsonPaths` `$.tags.user_email`, `$.attributes.customer_name`. (R: resolve-03 §1.10)
- Satellite redaction: "Sensitive values are redacted at the Satellite before transmission." (R: resolve-05 §7.2)
- Satellite FAQ: "How do I handle PII data?" points to Sensitive Data Redaction. (R: resolve-03 §1.13)
- Redaction "applied before transmitting data to the Resolve cloud" (Satellite FAQ). (R: resolve-02 §3.4)

#### A5.1.5 Security Sidecar response redaction

- Response bodies redacted on the return path using built-in patterns; `ENABLE_REDACTION` env (Helm `enableRedaction: "true"`). **UNCLEAR:** whether custom patterns and `redactFieldNames` apply on the sidecar path. (R: resolve-02 §4.6)

#### A5.1.6 Scope of redaction in product claims

- Datadog: "Configurable JSON path redaction masks PII and sensitive field values before data is used in investigations." (R: resolve-05 §7.4)
- Enterprise: "Personal data redacted." (R: resolve-05 §4.6)
- Security page: "Data redacted before it leaves." (R: resolve-06 §6.2, §6.7)
- Customer-tier gate: "Custom data retention, PII redaction" is **not included** in Standard; **included** in Enterprise and Custom. (R: resolve-05 §5.6)
- Tier note: pricing matrix lists "Custom data retention, PII redaction" as included in Enterprise and Custom, not Standard. The enterprise page lists "Personal data redacted" as a control. (R: resolve-05 §5.6, §4.6)

### A5.2 Traversal redaction

Source: (T: traversal-03 §6 / setup__redaction.md) unless noted.

#### A5.2.1 Overview

- Regex-based pipeline that rewrites sensitive text before forwarding to Traversal. Connector and Processor apply rules to different data, with different formats. (T: traversal-03 §6.1)

| | Connector | Processor |
|---|---|---|
| Redacts | Upstream responses to Traversal's requests | Values in log records |
| Rule format | Top-level `version` and `[[rules]]` | `[redaction]` table with `[[redaction.rules]]` |
| Supply | Rules file that the customer mounts | Configuration Traversal publishes |
| Rule `type` | **Required**: `regex` or `regex-structured-data` | Optional: only `regex-structured-data` |
| Host filtering | Yes (`hosts`) | No |

(T: traversal-03 §6.1)

- **Do not copy a rules file between components.** Processor-shaped file loaded by the Connector silently loads zero rules; Connector-shaped rule (with `hosts`) in Processor config rejects the whole configuration. (T: traversal-03 §6.1)
- Rules applied in order; each output feeds the next. (T: traversal-03 §6.1)
- Engines: Connector uses **Go RE2**; Processor uses **Rust `regex` crate**. Neither supports lookahead, lookbehind or backreferences. (T: traversal-03 §6.1)
- Replacement: `$1` or `${name}` expands capture groups; Processor: write `$$` for a literal `$`. (T: traversal-03 §6.1)

#### A5.2.2 Connector rules file

```toml
version = "v1"

# Optional. Fallback replacement for rules that omit their own.
# Defaults to [REDACTED].
default_replacement = "[REDACTED]"

[[rules]]
name    = "email"
type    = "regex"
pattern = '[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,6}'
hosts   = ['api\.example\.com']

[[rules]]
name          = "card-number"
type          = "regex-structured-data"
pattern       = '\b\d{16}\b'
replacement   = "[CARD]"
hosts         = ['api\.example\.com']
redact_fields = ["payment|card|number"]
```
(T: traversal-03 §6.2)

| Field | Required | Description |
|---|---|---|
| `version` | No | Informational only; use `"v1"` |
| `default_replacement` | No | Fallback for rules without `replacement`; default `[REDACTED]` |
| `rules[].name` | Yes | Label; appears in logs and metrics |
| `rules[].type` | Yes | `regex` or `regex-structured-data`. **No default**; missing or unknown type rejects whole file |
| `rules[].pattern` | Yes | RE2 regex; all matches replaced |
| `rules[].replacement` | No | Falls back to `default_replacement` |
| `rules[].hosts` | No | Hostname regex allowlist (A5.2.5) |
| `rules[].redact_fields` | No | Field path allowlist; `regex-structured-data` only |
| `rules[].skip_fields` | No | Field path denylist; `regex-structured-data` only |

- **Warning:** the Connector ignores unknown keys in a local rules file without error. Typo `host =` instead of `hosts =` makes the rule apply to **every host**. (T: traversal-03 §6.2.1)

Rule types:
- `regex`: runs over raw response bytes; ignores JSON structure. (T: traversal-03 §6.2.2)
- `regex-structured-data`: parses JSON; matches pattern against object keys and string values; numbers matched on their text and become strings after a match; booleans and `null` untouched; applies only to JSON content type (other types skip the rule; response not refused); incomplete JSON document refused. (T: traversal-03 §6.2.2)
- Order: within each type, file order. For JSON responses, `regex-structured-data` rules run first, then `regex`. For other content types, only `regex` rules run. (T: traversal-03 §6.2.2)

#### A5.2.3 Which Connector responses are redacted

- Only responses from hosts covered by at least one rule are buffered and redacted; others stream through unchanged. (T: traversal-03 §6.3)

#### A5.2.4 Connector refusal conditions

The Connector **refuses** a covered response rather than forwarding it unredacted when it: (1) uses an encoding other than `identity` or `gzip`, or a non-text content type (image, binary); supported: text, JSON, XML, YAML, JavaScript, form data, NDJSON; a missing content type is also supported; (2) is an SSE stream, gRPC response, or WebSocket upgrade; (3) is a `206` partial response; (4) exceeds `MAX_RESPONSE_BODY_SIZE_MB` or `MAX_DECODED_RESPONSE_BODY_SIZE_MB`; (5) has a JSON content type but is not one complete JSON document, when a `regex-structured-data` rule covers its host. (T: traversal-03 §6.4)

#### A5.2.5 Host filtering (Connector only)

- `hosts` entries are **regular expressions**, not globs; a rule applies when any entry matches the **entire** hostname. (T: traversal-03 §6.5)

| `hosts` | Matches |
|---|---|
| `['api\.example\.com']` | Only `api.example.com` |
| `['api\.example\.com', 'logs\.example\.com']` | Either listed host |
| `['([^.]+\.)*example\.com']` | `example.com` and subdomains, not `otherexample.com` |
| `['.*']` | Every hostname |

- Checked against the hostname in the request URL, not a `host` field in body. Applies to both rule types. Use single-quoted TOML strings for backslashes; escape dots; no scheme, port or path. Matching case-insensitive; ignores request port; strips trailing dot; IDN: punycode. (T: traversal-03 §6.5)
- **Omitted `hosts` or `hosts = []` matches every hostname.** An empty list does **not** disable a rule; the Connector logs a warning and buffers every response. Use `hosts = ['.*']` to make all-host scope explicit. (T: traversal-03 §6.5)
- `hosts` is an **allowlist, not a denylist**; to leave a destination unredacted no rule may match it. (T: traversal-03 §6.5)

#### A5.2.6 Field filtering (Connector)

- `redact_fields` and `skip_fields` apply to `regex-structured-data` only; on `regex` rules the Connector ignores them and logs a warning. (T: traversal-03 §6.6)
- Entries are exact field paths; nested keys separated by `|` (e.g. `payment|card|number`); not regexes or globs; an entry matches that field and everything beneath it. (T: traversal-03 §6.6)
- `redact_fields` is an allowlist; **empty list matches nothing** so the rule never fires. `skip_fields` is a denylist; if a field matches both, `skip_fields` wins. (T: traversal-03 §6.6)

#### A5.2.7 Connector reload and failure behaviour

- Checks file every **10 seconds** by default (`redaction.reloadInterval` / `REDACTION_RELOAD_INTERVAL`); reloads on content change; no restart. (T: traversal-03 §6.7)
- Invalid file on reload: keeps last valid rules; logs a warning. **After three consecutive failed reloads, the Connector exits.** (T: traversal-03 §6.7)
- At startup, unreadable or invalid file stops the Connector from starting (never runs unredacted). (T: traversal-03 §6.7; §2.11.2)

#### A5.2.8 Processor rules

- Rules published by Traversal as part of configuration; no file to mount; contact Traversal to change; off until configured; requires `traversalProcessor.dynamicConfig.deploymentId`. (T: traversal-03 §6.8)

```toml
[redaction]
# Optional. Fallback replacement for rules that omit their own.
# Defaults to [REDACTED].
default_replacement = "[REDACTED]"

[[redaction.rules]]
name    = "email"
pattern = '[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,6}'

[[redaction.rules]]
name          = "card-number"
pattern       = '\b\d{16}\b'
replacement   = "[CARD]"
redact_fields = ["body", "attributes|message"]
```
(T: traversal-03 §6.8)

| Field | Required | Description |
|---|---|---|
| `default_replacement` | No | Default `[REDACTED]` |
| `rules[].name` | Yes | Label |
| `rules[].pattern` | Yes | Regex; all matches replaced |
| `rules[].replacement` | No | Falls back to `default_replacement` |
| `rules[].type` | No | Only `regex-structured-data` (default); `regex` **rejected** |
| `rules[].redact_fields` | No | Field path allowlist |
| `rules[].skip_fields` | No | Field path denylist |

- No `hosts` on Processor rules. Redacts string and number **values**, **not keys**; booleans and `null` untouched. Field paths are full paths with `|`, exact match, no wildcards; OTLP attributes under `attributes|...`; example `log|data|message`. If both filters set, both must pass; rules with neither apply to every value. (T: traversal-03 §6.8)
- **Invalid rules:** unrecognized key (e.g. `hosts`), unsupported `type`, or non-compiling pattern rejects the **entire configuration**; new pod fails to start; running pod keeps last good config. A misspelled key on `[redaction]` itself (e.g. `default_replacment`) is **silently ignored**. (T: traversal-03 §6.8)
- Refresh: every **60 seconds** plus up to **10 seconds** jitter. Rule changes take effect on next config refresh without restart. (T: traversal-03 §3.12, §6.8)
- Processor redaction field-path edge cases beyond `|` not given. (T: traversal-03 §11.6)

#### A5.2.9 Redaction and buffering

- Covered responses buffered in memory by Connector; "no data persistence" statement still holds (buffered, not stored or logged). (T: traversal-03 §6.10)

#### A5.2.10 Redaction in product claims (Traversal)

- Feature cards: "Data redaction: customer-configured redaction and obfuscation 'at the edge'." (T: traversal-03 §1.1.3)
- Changelog [79]: Processor "redacts sensitive data (PII, secrets, customer identifiers, or any defined fields) before it leaves the network." (T: traversal-02 §79)
- Redaction Processor claims in changelog; no detector list beyond the regex examples. (T: traversal-03 §11.6)
- Connector redaction needs `redaction.enabled` and a rules file in one of the three supply forms (A2.7.9); the Connector's own docs do not describe a default rule set. (T: traversal-03 §2.7)
- Traversal "Data redaction" for Traversal Processor: "Redaction is off until rules are configured." (T: traversal-03 §3.12)
- Traversal "PII handling": LLM evaluation run on production incidents "with privacy controls and PII handling". (T: traversal-08 §LLM benchmarking)
- Traversal blog: "Production telemetry routinely contains PII, credentials, internal IPs and SQL queries." (T: traversal-07 §11)
- Traversal Slack/Teams: data in Slack and Teams used only to deliver described features. (T: traversal-01 §Slack, §Teams)


---

## A6. Data handling, retention and privacy

### A6.1 Resolve data handling and retention

- Stored: "only the minimum data needed for investigations." Raw telemetry (logs, traces, metrics) is queried live and not retained. Summaries and metadata "may be cached for investigation continuity", stored securely in customer-specific environments. (R: resolve-02 §3.3)
- Shared data: "No." Customer data is siloed. Learning signals (example: improving log-parsing prompts) are generalized and stripped of sensitive information before reuse. (R: resolve-02 §3.3)
- Raw data never retained (site statements, vendor claims):
  - Kubernetes: "Raw cluster data is never stored or retained by Resolve AI." (R: resolve-05 §7.3)
  - Datadog: "does not store raw Datadog data. Queries run during active investigations." (R: resolve-05 §7.4)
  - AWS: "raw AWS data is never retained outside of active investigations." (R: resolve-05 §7.5)
  - GCP: "raw log data is never retained outside of active investigations." (R: resolve-05 §12)
  - Security page: "We don't store or persist your raw data." (R: resolve-06 §6.2)
- App for GitHub: "Source code is streamed from GitHub at runtime only and is not persisted or mirrored on ResolveAI's servers." Sole exception: small code snippets in investigations, saved in ResolveAI SaaS or sent to Slack. (R: resolve-03 §6.8)
- **CONFLICT:** `git.md` lists Git on Cloud storage as "Resolve-managed persistent storage" and `git-on-cloud.md` does not say whether clones persist. (R: resolve-03 §5.1 table, §19.1 item 5)
- Audit log retention: "Events are kept **30 days** on the Audit Logs API" (everything, including action and tool-permission events). Integration Access Logs are not retained by Resolve; available only from the Satellite. For longer retention export to a SIEM. (R: resolve-02 §2.5, §2.6, §2.7)
- Satellite replica metadata: retained **30 days** after last observation; `lastSeenAt` checkpoint about every 5 minutes. (R: resolve-02 §12.3)
- Action History retention: not stated. (R: resolve-02 §15 item 27, §16)
- Apps data: data captured at build time is visible to everyone; retention period not stated. (R: resolve-01 §Apps data)
- Summaries and learnings: Hivemind "stores learnings"; the exact store list is not given. (R: resolve-06 §11)
- Feedback (👍 / 👎) recorded for ResolveAI quality review; "Not automatically converted into long-term memory." Org-specific memory comes from connected and curated Team Knowledge. (R: resolve-02 §11.1)
- Team knowledge, eval cases and incident knowledge that feeds Hivemind are stored by Resolve. (R: resolve-05 §12)
- GCP service-account key "is stored securely within your Resolve AI integration configuration" (site statement; see A4.1). (R: resolve-05 §13 item 7)
- Data residency and retention controls: listed as enterprise features; "Custom data retention" in Enterprise and Custom plans; retention periods in days not stated. (R: resolve-05 §4.6, §5.5, limits list)
- "Telemetry ages out within weeks" appears in SRE-1 context (site); blog says data residency, retention periods and whether telemetry is copied into Resolve are **not stated**. (R: resolve-05 §12 Telemetry row; R: resolve-07 §blog ResolveAI-now-in-Amazon-CloudWatch-Omni)
- Resolve data residency: "Data residency, retention periods, and whether telemetry is copied into Resolve. Not stated." (R: resolve-07 gaps list)
- Resolve analysis / Teams data: "Only what the person asking can see"; Teams reads only channels/chats where installed. (R: resolve-02 §11.2)
- Teams: "No file contents. For SharePoint or OneDrive attachments, only the file name and link." (R: resolve-02 §11.2)
- Resolve Teams Graph: `User.ReadBasic.All` reads basic profile (name, email) only; cannot read messages, files or calendar. (R: resolve-02 §11.3)
- Resolve MCP outputs: `read_file` reads "a file path Resolve returned". (R: resolve-02 §12.1)
- Resolve "Personal data redacted" as enterprise control (A5.1.6). (R: resolve-05 §4.6)
- Resolve says: "Data isolated to your organization." (R: resolve-05 §4.6)
- Resolve: "Customer data is siloed." (R: resolve-02 §3.3)

### A6.2 Traversal data handling and retention

#### A6.2.1 Per component

| Component | Data handling | Source |
|---|---|---|
| Connector | No storage, caching or logging of request or response data. Stateless ("stateless, transient forwarding"). Redaction-covered responses buffered in memory. | (T: traversal-03 §1.1.6, §8.8, §6.10) |
| Connector telemetry | Tunnel status, request latency, error rates; no customer data. | (T: traversal-03 §1.1.6, §8.8) |
| Processor | Extracts and indexes log data; sends to Traversal over mTLS. Field stats send string-field path, count and HyperLogLog sketch; no values. | (T: traversal-03 §8.8, §3.13) |
| Processor telemetry | Counters and identifiers only (operational counters since chart 0.6.0). | (T: traversal-03 §8.8; changelog 0.6.0) |
| Throughput logs | Rates, health values and sender IPs; no account, deployment, config or log content. | (T: traversal-03 §3.15) |
| BYOC usage telemetry | "Usage telemetry never contains customer data." List "may change at any time." | (T: traversal-03 §1.3.4) |

- Usage telemetry always collected regardless of system-telemetry setting: client-side user analytics (web app events), server-side user analytics (user events and feedback signals such as thumbs up/down), usage data (investigations initiated, follow-ups, activity of Traversal workers). (T: traversal-03 §1.3.4)
- System telemetry: metrics, logs and traces about the deployment; default sent to Traversal's centralized observability outside the environment; some attributes can be redacted or filtered before leaving; opt-out keeps system telemetry in-environment, but alerts derived must still egress to **PagerDuty**. (T: traversal-03 §1.3.4)
- Processor data retention period: not stated in the setup pages. Observability data "retained only as needed to provide services... in accordance with your customer agreement." (T: traversal-03 §8.2)
- Customer data: "not used for cross-customer training, model improvement or service optimization. 'Unless otherwise agreed' for identifiable data." (T: traversal-03 §8.2)
- In-context processing only for the originating customer; investigation data does not leave context except to sub-processors needed to provide the service. (T: traversal-03 §8.2)
- Traversal Flex: "often keeps months of history and the high-volume streams that indexed retention drops, so investigations can reach evidence from before the indexed window." (T: traversal-02 §Flex, changelog)
- Traversal product feature "Find retention candidates": lists indexes whose retention exceeds how far back investigations look. (T: traversal-05 §Data tools)
- Traversal Connector: no stored request/response. Data egress: "what leaves, if anything does, is that same fraction, not the raw volume" (Causal Indexer distillation claim). (T: traversal-07 §Egress)
- Traversal Knowledge Bank: "mostly auto-discovered"; stored runbooks, docs, past incidents. (T: traversal-09 §Knowledge Bank)
- Traversal Workers durable state: message history, evidence, analysis results and sandbox assignment stored in a durable ledger so an activity can rebuild after restart. (T: traversal-09 §1.3)
- Retention period for Slack and Teams data: "see the privacy policy" (linked); no period stated. (T: traversal-01 §Slack, §Teams, §11.3)
- Traversal analytics retention: not stated; no role restriction on who sees usage. (T: traversal-05 §Analytics)
- Traversal "No retention periods" gap statements: no retention periods, no data-training policy, no SSO/MFA statements on site pages. (T: traversal-05 §11)
- Generic retention advice ("7 days full, 30 days hourly, 1 year daily aggregates") is from the instrumentation post and is not a Traversal feature. (T: traversal-08 §sampling)
- Customer telemetry: "Telemetry stays inside the customer's environment under BYOC or on-prem." (T: traversal-05 §8.4)

#### A6.2.2 Deployment-scoped data location

- SaaS: data in Traversal cloud (AWS us-west-2 diagram). (T: traversal-03 §1.1.3)
- Single-tenant SaaS: all databases, NAS volumes and buckets dedicated to the org; encryption AES-256 at rest, TLS 1.3 in transit. (T: traversal-03 §1.1.4)
- BYOC: all data stored in databases, NAS volumes and buckets remains in the dedicated AWS account. Data leaves only to services the customer configures (LLM provider unless Bedrock, Slack, integrated tools). (T: traversal-03 §1.3.6, §1.1.5)
- Source data sovereignty and governance: customer responsibility in all deployments. (T: traversal-03 §1.2.1)
- Governance on Traversal indexed data: Traversal in all deployments. (T: traversal-03 §1.2.1)
- Platform backups and recovery: Traversal in all deployments; account-level and cross-region recovery: Traversal (SaaS/single-tenant), customer (BYOC). (T: traversal-03 §1.2.1)

#### A6.2.3 Privacy roles, GDPR and transfers

- Traversal, Inc. is US-headquartered. (T: traversal-03 §8.7)
- Customer Data: customer organization is **controller**, Traversal is **processor**; the customer agreement governs. (T: traversal-03 §8.7)
- Account, usage and business contact data: Traversal is **controller** (privacy policy governs). (T: traversal-03 §8.7)
- EU representative: Ria Pardeep (Workstreet), Hanover, Germany, `ria@workstreet.com`. UK representative: Rebecca Sham (Workstreet), Edinburgh, Scotland, `rebecca@workstreet.com`. (T: traversal-03 §8.7)
- Data-subject rights: access, correct, delete, restrict, port, object; withdraw consent. Customer Data: contact the customer organization. Other personal data: `support@traversal.com` or EU/UK representative. (T: traversal-03 §8.7)
- Supervisory authority local; in the UK the Information Commissioner's Office (ICO). (T: traversal-03 §8.7)
- International transfers: processing in the US; EEA, Swiss and UK transfers rely on the European Commission's **Standard Contractual Clauses** and the **UK International Data Transfer Addendum**. (T: traversal-03 §8.7)
- DPA and sub-processor list: via Trust Center or `support@traversal.com`. Privacy policy: `traversal.com/legal/privacy-policy`. (T: traversal-03 §8.7)
- Traversal "Customer data is not used to train models for others"; "Customer data is never shared with or used to train models for anyone else." (T: traversal-09 §Autoresearch, §13.3)
- Traversal Slack: "We do not use Slack data to train LLMs." Teams: "We do not use Teams data to train LLMs." (T: traversal-01 §Slack, §Teams)
- Traversal Slack: Traversal reads only conversation context; no write or data-plane access to connected systems. (T: traversal-03 §8.5)
- Traversal Notion: "Traversal reads only what is shared with it." (T: traversal-03 §8.4)
- Traversal Teams restricted visibility: in hosted orgs a Worker in a group chat, meeting chat or private channel is visible only to chat members; **BYOC does not restrict these yet**. (T: traversal-01 §Teams)

### A6.3 Resolve privacy roles

- Resolve privacy-role content (controller/processor, DPA, sub-processors) is not in the source set; the GDPR statement is a compliance claim (see A10). (R: resolve-01 about-resolve-ai)
- Resolve: data-subject, controller/processor roles: not stated in source set. (R: resolve-02 §16 gaps) — keep as gap.
- Resolve: "Customer-managed keys" and "Data residency" tier-gated (A1.1.6). (R: resolve-05 §5.6)

---

## A7. LLM data policy and model hosting

### A7.1 Resolve LLM data policy

- "Resolve does not train on customer data." (R: resolve-01 §about-resolve-ai)
- "We never train any model on customer data." (2024 architecture post). (R: resolve-08 blog how-we-built-resolve-ai)
- "Your data never trains models for anyone else." (R: resolve-05 §4.6 enterprise; R: resolve-06 product overview)
- Security page: "Your data isn't used to train models for others." Exclusive fine-tuning: "Models are tailored specifically to your data and needs." (R: resolve-06 §6.2)
- "No external training: your data is not used to train models for others." (R: resolve-05 enterprise and home pages)
- **CONFLICT / UNCLEAR:** the 2026 posts describe post-trained models built with RL; the vendor's DIY analysis lists "Post-training model..." on production investigations; whether customer data is used for Resolve's own SRE-1 training is not explicitly described. Not stated whether SRE-1 is fine-tuned per customer. (R: resolve-08 §B2 item 1 / Part C; R: resolve-05 §11; R: resolve-06 §12 item 4)
- Model strategy: managed frontier models plus domain-specialized, post-trained models; "the best model is chosen per task"; continuous evals when new frontier models ship. (R: resolve-07 §blog agents-to-run-and-fix-your-software)
- Two-tier: "Resolve AI combines custom and frontier AI models." (R: resolve-09 §Jason Forget)
- Model naming: "Resolve Pro for everyday workloads, and Resolve Pro Fast for incidents and paging alerts"; "Resolve SRE-1, trained by ResolveAI Labs for production work, is coming soon" (pricing). (R: resolve-05 §11 pricing)
- SRE-1: "a 27B model built on open weights, trained by a team of 16 AI researchers over a final run of 7.4 days on up to 512 GPUs"; base named "open-weights base Qwen3.8-27B"; RL post-trained; "our first model, a 27B dense model, post-trained with reinforcement learning on open weights." [vendor claims] (R: resolve-09 §SRE-1; R: resolve-08 §SRE-1)
- SRE-1 training environments: live incidents, incident replays, synthetic environments (agent teams, simulated traffic, fake vendors), licensed vendor systems, offline synthesis from saved evidence. (R: resolve-05 §12 labs__sre-1)
- "Frontier models have never trained on production. We trained SRE-1 in simulated production environments." [vendor claim] (R: resolve-06 §overview)
- Model routing: "routes every step to the best fit for quality, latency, and cost" (pricing); "many investigators chasing hypotheses at once, each on the model that fits its job" (Omni). (R: resolve-05 §12)
- **CONFLICT (model choice):** `home.html.txt` says Resolve "picks the best model for every task"; the pricing FAQ says "You choose a model family for each alert rule, chat or task." (R: resolve-05 §13 item 1)
- LLM provider names: not stated in the Resolve sources. (R: resolve-06 §11 "No names or sizes beyond SRE-1")
- Tenancy and keys: Dedicated single-tenant cloud "with bring your own keys" (BYOK); shared multi-tenant with satellite. (R: resolve-06 §6.4, §11)
- Dedicated deployment: cloud provider, region and BYOK details not in folder. (R: resolve-06 §12 gap)
- Resolve "No external training" statement reads "your data is not used to train models for others" — not a statement that Resolve never trains on customer data for its own models in every case. (R: resolve-05 §11)
- Resolve blog: "Data is pulled only as needed for a task and always resides in the tools that were chosen for the task." (R: resolve-08 blog how-we-built-resolve-ai)
- Resolve LLM invocation details (inference location, subprocessors): not stated; "Can I run Resolve fully self-hosted? Talk to us." (R: resolve-05 §3)

### A7.2 Traversal LLM data policy and model hosting

- Traversal default SaaS: frontier LLMs power the AI SRE agent; calls under ZDR agreements with LLM providers ("zero data retention", vendor claim); provider names not listed. (T: traversal-03 §1.1.3, §1.1.4, §11.5)
- Single-tenant default: calls routed through Traversal's managed default under ZDR agreements. (T: traversal-03 §1.1.4)
- BYOC models: customer chooses cloud-hosted LLM providers directly, a private gateway, or Bedrock hosted in the customer's AWS account. The customer is responsible for "choose where inference runs" and "enable Amazon Bedrock model access and quotas". (T: traversal-03 §1.1.5, §1.2.3)
- BYOC egress: `api.anthropic.com` and/or `api.openai.com` if not Bedrock. (T: traversal-03 §1.3.3)
- BYOM (bring your own model): "Run Traversal with your preferred LLMs, including self-hosted or customer-managed models, to meet performance, cost, and data-control requirements." (T: traversal-05 §8.2)
- BYOK: "or with your own LLM keys (BYOK)"; BYOK named but not defined in the folder. (T: traversal-07 §Launch 7; T: traversal-03 §11.5)
- Reasoning location: "that reasoning happens in your environment, not a third-party cloud" (BYOM). (T: traversal-09 §17.1)
- Post-trained models: Traversal "can post-train open-weight models on their own production environment, where they permit it"; "Any model post-trained on a customer's data serves only that customer." Vendor claim: "frontier-grade accuracy at roughly 1/20th the inference cost". (T: traversal-09 §13.3)
- Post-trained open-weight models per customer, served only to that customer. (T: traversal-09 §18 / SDLC post)
- Customer data never shared with or used to train models for anyone else; Autoresearch feeds improvements back into the agent. (T: traversal-09 §13.2)
- Traversal training policy: the folder does not state whether Traversal trains on customer data beyond these statements. (T: traversal-05 §8.4)
- Traversal Slack/Teams: "We do not use Slack data to train LLMs" / Teams similarly. (T: traversal-01 §Slack, §Teams)
- BYOC evaluation criterion: "Data never leaves your environment; no egress to a vendor endpoint for inference." (T: traversal-07 §11 six criteria)
- BYOC latency: "no round-trip to an external inference endpoint, so BYOC adds none." (T: traversal-07 §11)
- Model vendors "may retain data for fine-tuning; the inference endpoint is a new exposure point" (the BYOC page's risk statement). (T: traversal-07 §11)
- Post-training per customer vs shared: Traversal's own statement "Traversal can post-train open-weight models on their own production environment". (T: traversal-09 §13.3)
- Traversal Lightning and Ultra modes; model used: GPT-6.1 Sol, GPT-6 Astra are *comparison* baselines, not Traversal's providers. (T: traversal-09 §13.1)

---

## A8. Encryption

### A8.1 Resolve encryption

- Encryption at rest: **AES-256**. Encryption in transit: **TLS 1.2+** between customer environment, Satellite and Resolve cloud. (R: resolve-02 §3.5)
- "Strong encryption and SSO support." (R: resolve-02 §3.1)
- Satellite channel: HTTP/2.0 with encryption; token authentication on every request. (R: resolve-03 §1.10)
- Sidecar: response redaction on return path; secret resolution in-pod. (R: resolve-02 §4.6)
- "Everything encrypted in transit and at rest" (Omni marketplace page). "content encrypted at rest" (multi-tenant). "your KMS keys" (single tenant). Customer-managed keys in the Custom plan. (R: resolve-05 §12, §4.7, §5.6)
- Dedicated: "bring your own keys" (BYOK). (R: resolve-06 §6.4)
- Secrets stored in Kubernetes Secrets with etcd encryption at rest (recommended). (R: resolve-02 §5.1)
- EFS (Git volume) encrypted at rest; `generalPurpose` mode. (R: resolve-03 §2.9)
- Temporal Cloud API key: "stored encrypted and used only to authenticate Resolve's requests." Storage location not stated. (R: resolve-03 §14.4)
- Write credentials encrypted, used only after approval. (R: resolve-07 §blog delegate-oncall-workload)
- GitHub approver user token: encrypted, at most 8 hours, no refresh tokens. (R: resolve-02 §1.10)
- Encrypted private keys for ClickHouse (`-v2 aes-256-cbc` option; `privateKeyPassphrase` for encrypted keys). (R: resolve-04 §ClickHouse)
- mTLS on Satellite HTTP (`httpAgentClientCert` / `httpAgentClientKey`) and Temporal mTLS. (R: resolve-03 §1.10, §14.6)
- Customer-managed encryption keys: Custom plan only (pricing); "inferred". (R: resolve-05 §5.6)
- Resolve Slack/Teams data encryption: not stated in the source set.

### A8.2 Traversal encryption

- Single-tenant and BYOC: encryption at rest **AES-256**; in transit **TLS 1.3**. (T: traversal-03 §1.3.6, §1.1.4, §12.2; changelog [58])
- SaaS: "all traffic encrypted in transit"; both Connector and Processor authenticate with certificates (mTLS) over the public internet. (T: traversal-03 §1.1.3)
- Single-tenant internal: "service-to-service traffic TLS-encrypted". External ingress from Connectors and Processors incl. telemetry uses **mTLS by default**. (T: traversal-03 §1.1.4)
- Connector tunnel: outbound mTLS; client certificate ECDSA P-256 (`prime256v1`); SAN SPIFFE identity. (T: traversal-03 §1.1.6, §2.2)
- Connector cert validity one year; up to two active. (T: traversal-03 §2.2)
- Processor ingest HTTPS on 3000/4318 when TLS enabled; health server plain HTTP; OTLP gRPC plaintext HTTP/2 unless terminated upstream. (T: traversal-03 §3.5, §3.9)
- Splunk HEC: token-based but not validated; plain HTTP in examples. (T: traversal-03 §3.11)
- Telemetry: HTTPS to authenticated endpoints. (T: traversal-03 §1.3.4)
- Browser sign-in: HTTPS-only cookies with strict same-site; PKCE; CSRF protection. (T: traversal-03 §7.8)
- Slack: "encrypted in transit; tokens stored securely; Slack signature verification enforced on every request." Teams: "Transport encrypted; credentials stored securely; inbound requests validated against Microsoft-signed tokens." (T: traversal-01 §Slack, §Teams)
- Traversal MCP OAuth tokens "stored encrypted and refreshed automatically". (T: traversal-04 §MCP)
- Encryption keys: single-tenant "all compute, storage, data stores and encryption keys exclusive and never shared"; BYOC "encryption keys ... exclusive". (T: traversal-03 §1.1.4, §1.1.5)
- Traversal product claim: "Connections use encrypted channels, tokens or API key authentication, and support private network connectivity." (T: traversal-05 §Security page)
- Traversal Connector image integrity: Cosign signatures; SBOM and provenance attestations. (T: traversal-03 §2.10)
- Traversal Processor: "Customer-managed keys" not offered in sources; Dedicated: "encryption keys exclusive". (T: traversal-03 §1.1.4)
- Traversal Tailscale operator VPN and Okta-based operator SSO with 2FA. (T: traversal-03 §1.1.5)

---

## A9. Least privilege, write controls and operator access (security boundary)

Detailed tool-permission and governance rules are specified elsewhere; the security-relevant facts are recorded here.

### A9.1 Resolve

- Read-only default for observability integrations; "Investigations need only read access." Write tools only where credentials and tool permissions allow. (R: resolve-02 §1.9, §3.2)
- Each tool permission: Blocked / Needs approval / Always allow; "Resolve never requests a tool that is Blocked"; approval covers only the one change shown; permissions re-checked at approval and before run. (R: resolve-02 §1.2, §1.8)
- Every action recorded in Action History (admins only, `agent.resolve.ai/admin/actions`). (R: resolve-02 §1.12)
- Resolve "can change only what the integration's credentials allow." (R: resolve-02 §1.11)
- Temporal writes only to connections with `allowWrites`, and only to namespaces listed. (R: resolve-03 §14.3)
- AWS write role: "Each action runs one command, once, in one of the connection's regions, using the write role." Resolve runs a command only if the write role IAM policy allows it AND tool permissions allow. Removal-type commands are separate tools with their own permission. Using read role for writes means "every read runs with write permissions". (R: resolve-03 §7.3, §7.4)
- AWS command classes: Read (Always allow or Blocked); Write (Blocked, Needs approval, Always allow); Destructive (Blocked, Needs approval, Always allow). Rules `service:operation` with `*`. Most specific wins; equal → less permissive. Rules can only block reads. Only exact-name rule can make destructive command more permissive than class. (R: resolve-03 §7.5)
- AWS: "A connection without tool permissions can't run any write commands." (R: resolve-03 §7.5)
- GitHub: "Granting only Read on code and pull requests keeps Resolve investigate-only: it cannot open PRs, and remediation fails at runtime." Repo selection is the lever. "The app cannot merge code or change repository settings." (R: resolve-03 §6.6, §6.8)
- GitHub: "It never merges." (R: resolve-03 §6.1)
- Workflow dispatch default: "Always allow" makes Resolve run deploy/rollback without asking; "Needs approval" proposes and waits; "Blocked" cannot run. (R: resolve-03 §6.8)
- Teams "Delete its own messages. A person must approve each deletion." (R: resolve-02 §11.2)
- Slack: "Resolve can always read the thread it was mentioned in and send and edit its own messages." (R: resolve-02 §1.3)
- Customer responsibilities: scope keys to minimum; audit and rotate credentials; review Action History. (R: resolve-02 §3.6)
- Admin roles: Member and Admin; admin-only: configure redaction rules, manage ingest tokens, add and manage integrations. (R: resolve-02 §6.2)
- Sign-in enforcement and SCIM controls: see identity spec (not repeated). (R: resolve-02 §7, §8)
- Operator access (Resolve): not described in sources. (R: resolve-02 §16 gap)

### A9.2 Traversal

- Read-only by default; writes only with a write-scope token or change-capable MCP tool. "Each integration page lists the exact scope or role required." (T: traversal-03 §8.4)
- Exceptions to read-only: Slack and Microsoft Teams, where Traversal posts findings. (T: traversal-03 §1.1.1)
- Writes rejected by default for customer code repos; "write only if explicitly granted". (T: traversal-03 §8.4)
- Traversal product write actions listed in site pages (PRs, merge/dismiss, Alert Worker threshold change after approval, rollbacks, IP blocking, service restarts for Cloudways) "not reconciled with read-only". (T: traversal-05 §8.3)
- Kubernetes RBAC guidance for Traversal: do not grant secrets, `pods/exec`, port forwarding, write verbs, wildcards or impersonation. (T: traversal-04 §Kubernetes)
- Traversal Kubernetes: read-only kubectl investigations; "Traversal will not run those anyway." (T: traversal-04 §Kubernetes)
- Traversal Slack app scopes: no write or data-plane access to connected systems. (T: traversal-03 §8.5)
- Traversal Knowledge Bank: Confluence, Notion, Jira, Linear, ServiceNow access; Notion reads only shared pages. (T: traversal-03 §8.4)
- Traversal AWS managed policy `AIDevOpsAgentAccessPolicy` (AWS managed) attached by CloudFormation; "Review the policy before deploying." Secrets-related services are not assumed inaccessible. (T: traversal-04 §AWS)
- Traversal Azure: Microsoft Entra Workload Identity Federation; short-lived token per API call; no password, API key or secret shared or stored. (T: traversal-04 §Azure Resource Manager)
- Traversal query limits: "Which query types are permitted and what rate limits apply are configured by you." (T: traversal-05 §8.3)
- Traversal Teams: RSC default; tenant-wide application permissions optional. (T: traversal-03 §8.6)
- Traversal access restriction per connection: Open vs Restricted; Workers stop using a restricted connection unless their service account is selected. (T: traversal-03 §9.4)
- Traversal "Customer responsibility: Configure users, roles and data/service integrations." (T: traversal-03 §1.2.1)

### A9.3 Operator access (Traversal)

- Operator access SaaS: "Traversal personnel access and offboarding: Traversal". (T: traversal-03 §1.2.1)
- Single-tenant: no VPN or cross-account bridge; operator access goes directly to Traversal's own cloud account through internal access controls; SSO with second factor; audited. (T: traversal-03 §1.1.4)
- BYOC: deployment and operational access through **cross-account IAM AssumeRole** scoped to the dedicated account; operator access via Tailscale-based VPN limited to authorized personnel; SSO with two-factor. (T: traversal-03 §1.3.5)
- Traversal roles in the account use temporary AWS credentials that expire after **one hour**. (T: traversal-03 §1.3.5, §12.2)
- Trust and permission policies reviewable in the BYOC CloudFormation template (`https://templates.traversal.com/traversal-deploy-bootstrap.yaml`) before deploy. (T: traversal-03 §1.3.5)
- CloudTrail in the customer's account records each session Traversal starts and API calls. Customer runs CloudTrail and security tooling (examples GuardDuty, Security Hub, AWS Config). (T: traversal-03 §1.3.5)
- Revocation: delete Traversal's IAM roles, or deny with a service control policy. Deleting CloudFormation stacks leaves the roles in place; delete roles directly. Without access Traversal cannot upgrade, support or recover the deployment. (T: traversal-03 §1.3.5)
- Operator IdP: Okta (per BYOC egress list). (T: traversal-03 §7.9)
- BYOC: "Traversal's web application and authentication are currently handled by external providers outside the BYOC deployment." (T: traversal-03 §1.1.5)
- BYOC restriction gap: Teams group chat Worker visibility not restricted in BYOC. (T: traversal-01 §Teams)
- Traversal integration credentials revocation: "You" in all deployment types. (T: traversal-03 §1.2.1)

---

## A10. Compliance and certifications

### A10.1 Resolve

- "ResolveAI is SOC2 Type 2, HIPAA, and GDPR compliant." [vendor claim, FAQ] (R: resolve-02 §3.1)
- Trust Center: `https://trust.resolve.ai/` (request details). (R: resolve-02 §3.1)
- Security page: "designed to meet stringent compliance standards, starting with SOC 2 Type II certification, GDPR, and HIPAA." Only SOC 2 Type II called a certification; GDPR and HIPAA described as design targets. (R: resolve-06 §6.3)
- "We are committed to expanding our compliance framework by collaborating closely with customers." (R: resolve-06 §6.3)
- Blog wording: "SOC 2, GDPR, and HIPAA aligned" and "SOC 2 Type II, GDPR and HIPAA" listed as criteria for buyers, "not as Resolve certifications". (R: resolve-07 blogs; R: resolve-08 blog how-to-evaluate-an-ai-sre)
- **CONFLICT:** FAQ states "compliant" and "certified" in the Trust Center; site says "designed to meet"; blogs say "aligned". (R: resolve-02 §3.1; R: resolve-06 §6.3; R: resolve-07 contradictions list)
- Not stated for Resolve: SOC 2 report date and scope; GDPR and HIPAA artifacts; BAA process; pen-test cadence; audit report availability. (R: resolve-06 §12; R: resolve-02 §16 "Security FAQ: certifications are vendor claims; no audit report dates or scope.")
- Resolve claims "Security and compliance (vendor claims): Resolve does not train on customer data. Data is encrypted in transit and at rest. Controls support SOC 2, GDPR, and HIPAA requirements." (R: resolve-01 §about-resolve-ai)
- Security buyers checklist (Resolve blog): SOC 2 Type II, GDPR, HIPAA; audit trail for actions. Listed as criteria. (R: resolve-08 blog how-to-evaluate-an-ai-sre)
- Security control claims: "Every call audited"; "SAML SSO, RBAC, admin controls"; "Access scoped by team and repository". (R: resolve-05 §4.6)
- Resolve enterprise security content is vendor-claimed; no third-party audit named. (R: resolve-06 §12)

### A10.2 Traversal

- SOC 2 Type II attested ("maintains SOC 2 Type II attestation covering all deployment options") [vendor claim; report via Trust Center]. (T: traversal-03 §1.1.1, §8.1)
- GDPR: "aligns with" / "Aligned". HIPAA: "Aligned (BAA required for PHI)". (T: traversal-03 §8.1)
- Regular third-party penetration testing [vendor claim]. (T: traversal-03 §8.1)
- Trust Center `https://trust.traversal.com/` with compliance reports, DPA and sub-processor list. (T: traversal-03 §8.1)
- Security contact: `security@traversal.com`. (T: traversal-03 §8.1)
- Site: "Traversal maintains a SOC 2 Type II attestation, aligns with GDPR and HIPAA requirements, and undergoes regular third-party penetration testing." (T: traversal-05 §8.1)
- Blog: "BYOC 'narrows your trust boundary but does not replace contracts': SOC 2 attests only to the vendor's environment, and HIPAA still needs a Business Associate Agreement." (T: traversal-07 §11)
- Gaps: penetration-test cadence, scope and report availability; HIPAA BAA process; Trust Center contents; sub-processor list. (T: traversal-03 §11.5; T: traversal-05 §11)
- Blog: "Enterprise requirements the post names (for a buyer to check): access controls, audit logging, data residency, legal and security sign-off. Traversal's own controls are not listed." (T: traversal-10 §Security)
- Traversal "Fortune 100" deployments: "Traversal is deployed inside Fortune 100 environments (including American Express and PepsiCo)" [vendor claim, unnamed deployment mode]. (T: traversal-09 §17.3)

---

## A11. Sandboxing, prompt-injection defences and query guardrails

### A11.1 Resolve

- Agent runtime: "runs in the cloud in a sandboxed filesystem that persists across restarts. Tasks, memory and intermediate files persist when idle; the agent goes to standby and resumes." (R: resolve-07 §blog background-agents)
- Durable tasks survive restarts; "a persistent cloud lifecycle that stands by when idle, a sandboxed filesystem so nothing in flight is lost, and memory that self-compacts over time." (R: resolve-09 §webinar how-to-run-prod-with-background-agents)
- Sandbox technology not named. (R: resolve-07 §Part C; R: resolve-09)
- Action layer: "policy engine enforced in code outside the agent; tool arguments fixed when the action is filed; Action History; approval card in Slack, Teams or web app; retries only for unapplied actions." (R: resolve-05 §12, product__actions)
- Write credentials: "stored encrypted and used only by the execution engine, and only after approval" and "never passed to the agent." (R: resolve-07 §blog delegate-oncall-workload; §blog building-agents-you-can-trust)
- Policy layer: every action sorted into **Autonomous**, **Approved** or **Observed**; each agent needs its own identity; permissions scoped both for the agent and "on behalf of the engineer who invoked them"; least-privilege, revocable credentials with reads and writes on separate rails. [blog claim] (R: resolve-08 blog six-reasons-diy-agents-fail)
- Users define what runs autonomously and what needs approval; permissions "scoped across org, team, and individual levels." (R: resolve-07 §blog agents-to-run)
- Verifier: "checks every hypothesis against production evidence before anything is reported." (R: resolve-05 §12)
- Read-only by default: "mitigations need approval unless policy says Always allow"; Omni integration read-only; autonomous remediation described in future tense on the labs page. (R: resolve-05 §12)
- Guardrails video: "No security or compliance details beyond access and attribution." (R: resolve-09 §guardrails-and-governance)
- Prompt-injection defences: **not documented** in the Resolve source set (no mention of prompt injection in any Resolve file). (R: all resolve-0* files, keyword search)
- Query guardrails (Athena, Resolve): read-only SQL only (`SELECT`, `SHOW`, `DESCRIBE`, `EXPLAIN`); DDL/DML blocked; 60-second timeout; 100 GB scan limit; 1,000 row result limit. IAM role for Athena read-only; Glue read-only actions. (R: resolve-03 §8.2, §8.4)
- Splunk / Elasticsearch: `indexAllowList` limits index access for log queries. (R: resolve-03 §13.3)
- Resolve Satellite: "Query only the data needed for an investigation"; "Limit access to specific roles, environments, or namespaces"; "Customize metadata scraping frequency." (R: resolve-06 §6.5)
- Resolve Satellite "Scrape frequency customizable" and namespaces restrictable. (R: resolve-06 §6.5)

### A11.2 Traversal

- Every Worker "runs sandboxed, with fine-grained role-based access controls, isolated credentials, and protections against prompt injection, on durable execution workflows built on Temporal" [vendor claim]. (T: traversal-09 §13.2 / enterprise controls)
- Enterprise controls: policies define which actions each Worker can take, in which systems, "with human-in-the-loop approval wherever teams want it"; "The platform enforces the policies itself." (T: traversal-09 §13.2)
- Safety ordering: rollback before any fix; fixes tested in staging before production; Worker confirms recovery before closing the job. (T: traversal-09 §13.2)
- Audit logs record every action with reasoning and evidence. (T: traversal-09 §13.2)
- "Role-based access, action controls, sandboxing, audit logs, and usage limits" built in; teams control "how much it costs". (T: traversal-09 §13.2)
- Traversal Workers run sandboxed with isolated credentials and prompt-injection protection (also cited in the SDLC post). (T: traversal-09 SDLC blog)
- Sandboxing, isolated credentials, prompt-injection protections (listed in the Workers capability summary). (T: traversal-09 synthesis list)
- Durable execution on Temporal; sandbox technology not named. (T: traversal-09 §1.6)
- Durable workflow model: the harness is a workflow; each model call and tool call is an activity; delegated work is a child workflow with its own ID, budget and cancellation; state in a durable ledger including "sandbox assignment". (T: traversal-09 §1.3)
- Stop does: cancel in-flight work; propagate cancellation to sub-agents; **release the sandbox**; close the transcript; notify watchers; finalize. (T: traversal-09 §1.5)
- Sub-agent containment: "A parent that stops takes its children with it, so no orphaned work writes into a shared sandbox." (T: traversal-09 §1.5)
- Retry safety: a retry clears partly-written rows before rebuilding. (T: traversal-09 §1.3)
- Repository checkouts run in an **ephemeral agent sandbox**; access limited to repositories allowed by the GitHub integration; customer repository writes rejected. (T: traversal-02 §GitHub, changelog; T: traversal-03 §8.4)
- "Traversal may check out an allowed repo in an ephemeral sandbox for wider code search. Writes rejected by default; write only if explicitly granted." (T: traversal-03 §8.4)
- Repository checkouts use read-only Git for clone and remote references; a guarded set of read-only GitHub operations covers PRs, issues, workflows, releases. (T: traversal-04 §GitHub, §GitLab)
- Kubernetes investigations: scoped read-only; RBAC guidance above; no secrets or exec. (T: traversal-04 §Kubernetes)
- Prompt injection: Traversal states protections; mechanism not described in the sources. (T: traversal-09 §18 gap)
- Traversal Slack: "Slack signature verification enforced on every request." (T: traversal-01 §Slack)
- Traversal Teams: "inbound requests validated against Microsoft-signed tokens." (T: traversal-01 §Teams)
- Traversal AI "distinct agent identity": "read-only and least privilege with a distinct agent identity" is a requirement Traversal answers; mechanism not described. (T: traversal-09 §17.4)
- Traversal Connector: "Connector refuses to run unredacted" on invalid redaction file. (T: traversal-03 §2.11.2)
- Traversal Connector: refuses covered responses it cannot redact. (T: traversal-03 §6.4)

### A11.3 Query and data-access guardrails (both)

- Resolve Athena: see A11.1.
- Traversal: "Query limits you control: Which query types are permitted and what rate limits apply are configured by you." (T: traversal-05 §8.3)
- Traversal Splunk HEC: max 10,000 events per batch; 413 above. (T: traversal-03 §3.11)
- Traversal Connector request body max 32 MB; response max 32 MB (covered) / 256 MB decoded. (T: traversal-03 §2.5.2)
- Traversal Connector request timeout 60s. (T: traversal-03 §2.5.2)
- MCP tool call timeout: Traversal MCP settings "Tool Call Timeout (ms, under Advanced; default 30,000 ms)" (T: traversal-04 §MCP); Resolve MCP `toolCallTimeoutMs` default 30,000 ms, max 300,000 ms (R: resolve-03 §15.7).

---

## A12. Compliance, certification and trust-artifact index (cross-reference)

- Resolve Trust Center `https://trust.resolve.ai/` ("request details"). (R: resolve-02 §3.1)
- Traversal Trust Center `https://trust.traversal.com/` (compliance reports, DPA, sub-processor list). (T: traversal-03 §8.1)
- Traversal security contact `security@traversal.com`; Resolve support `help@resolve.ai`; Traversal support `support@traversal.com`. (R: resolve-02; T: traversal-03 §8.1)
- Sidecar source-code access request (customisable redaction logic): `help@resolve.ai`. (R: resolve-02 §4.6)
- Privacy policies: Traversal `traversal.com/legal/privacy-policy`. Resolve privacy policy linked (not in sources). (T: traversal-03 §8.7; R: resolve-02 §11.1)

---

## Part B — Side-by-side comparison table

Legend: "—" = not documented in the sources. Vendor claims are in the cited feature bullets above.

| # | Feature | Resolve | Traversal |
|---|---|---|---|
| 1 | Multi-tenant SaaS | Yes, "logically isolated", encrypted at rest (A1.1.1) | Yes, "logical isolation" (A1.2.2) |
| 2 | Single-tenant dedicated | Custom plan; dedicated AWS account run by Resolve with KMS keys (A1.1.2) | Dedicated Traversal-owned AWS account; SSO required; own domain (A1.2.3) |
| 3 | BYOC (customer account) | "Your cloud, ResolveAI managed" (content in your VPC) (A1.1.3) | BYOC, AWS only; Traversal-operated in customer account (A1.2.4) |
| 4 | Customer-operated / self-hosted | "Your cloud, customer managed" (no standing access); self-hosted on request (A1.1.4–A1.1.5) | "Private on-premises" in marketing and blogs; not in architecture pages (A1.2.1; Part C C-T8) |
| 5 | In-network component | Satellite: Helm on K8s; AKS; ECS Fargate; CDK8s (A2.1–A2.3) | Connector (tunnel to Edge Controller) and Processor (log ingest) (A2.7–A2.8) |
| 6 | In-network data path | Satellite proxies queries; streams results over gRPC/HTTP2 (A2.1.1) | Connector executes HTTP requests from the Edge; Processor sends indexed logs over mTLS (A2.7.1, A2.8.1) |
| 7 | Inbound firewall rules | Not stated (outbound HTTP/2 streams) | None needed; Connector outbound only; BYOC needs inbound from users, Connector and Processor via PrivateLink (A3.3.2) |
| 8 | Egress allowlist | Static `18.97.138.16/29` or proxy with long-lived HTTP/2 (A3.1) | SaaS: named IP lists (A3.2). BYOC: domain allowlist (A3.3.3) |
| 9 | Private connectivity | Satellite (no PrivateLink documented) | AWS PrivateLink: api, app, edge, ingest (A2.9) |
| 10 | Component identity | Ingest token (Admin > Tokens) | Connector cert with SPIFFE URI SAN; Processor mTLS cert (A2.7.3, A2.8.4) |
| 11 | Secret storage | K8s Secret, Secrets Store CSI, Vault, AWS Secrets Manager, Azure Key Vault, Google Secret Manager via ESO (A4.1) | mTLS keys as files or Secret; SQS creds via Pod Identity/IRSA/Secret (A4.3) |
| 12 | Redaction location | Satellite `redactionConfig`; Datadog cloud JSON paths; Security Sidecar response redaction (A5.1) | Connector: host-scoped rules on upstream responses; Processor: field-scoped rules on log values (A5.2) |
| 13 | Redaction rule source | Helm values per integration; custom regex; field names (A5.1.4) | Connector TOML file mounted by customer; Processor rules published by Traversal (A5.2.2, A5.2.8) |
| 14 | Built-in redaction | 10 regex families (email, phone, DOB, card, bank account, card expiry, SSN, EIN, IP, US street) (A5.1.3) | None documented; customer rules only (A5.2) |
| 15 | Redaction failure mode | Invalid regex skipped with log message (A5.1.4) | Connector refuses covered response; invalid Processor config rejected, last good kept (A5.2.4, A5.2.8) |
| 16 | Encryption at rest | AES-256 (A8.1) | AES-256 for single-tenant and BYOC; SaaS not stated numerically (A8.2) |
| 17 | Encryption in transit | TLS 1.2+; HTTP/2 encryption to Satellite (A8.1) | TLS 1.3 for single-tenant and BYOC; mTLS for ingress (A8.2) |
| 18 | Customer-managed keys | Custom plan; BYOK on dedicated (A8.1) | "Dedicated encryption keys" for single-tenant and BYOC; BYOK for LLM keys named (A8.2, A7.2) |
| 19 | SOC 2 | Type II, claimed "compliant" (FAQ), "certification" (site), "aligned" (blogs) (A10.1) | Type II attested, covers all deployment options (A10.2) |
| 20 | GDPR | "Compliant" (FAQ); "designed to meet" (site) (A10.1) | "Aligned" (A10.2) |
| 21 | HIPAA | "Compliant" (FAQ); "designed to meet" (site) (A10.1) | "Aligned (BAA required for PHI)" (A10.2) |
| 22 | Third-party pen test | Not stated | "Regular third-party penetration testing" (vendor claim) (A10.2) |
| 23 | Trust center | trust.resolve.ai | trust.traversal.com (reports, DPA, sub-processors) |
| 24 | Training on customer data | "Does not train on customer data"; "never trains models for anyone else" (A7.1) | Not used for cross-customer training; per-customer post-trained models (A7.2) |
| 25 | LLM provider named | Not named (SRE-1 own model; frontier models used) (A7.1) | Not named except BYOC egress domains for Anthropic/OpenAI (A7.2) |
| 26 | Zero-data-retention on LLM calls | Not stated | ZDR agreements with LLM providers (vendor claim) (A7.2) |
| 27 | Model choice | Per alert rule, chat or task (pricing) vs automatic routing (home) — CONFLICT (A7.1) | Customer chooses inference location in BYOC (A7.2) |
| 28 | Raw telemetry retention | Not persisted, queried live (vendor claim) (A6.1) | Connector stores nothing; Processor indexes logs; period per customer agreement (A6.2) |
| 29 | Summaries / learnings | Summaries and metadata may be cached; Hivemind stores learnings (A6.1) | Knowledge Bank auto-discovered; durable Worker ledger (A6.2) |
| 30 | Audit log retention | 30 days on API; export windows max 7 days (A6.1) | Not stated; customer CloudTrail in BYOC (A9.3) |
| 31 | Telemetry sent to vendor | Satellite queries live and redacts before transmission (A2.1, A5.1) | Connector telemetry: status, latency, errors; Processor counters (A6.2) |
| 32 | Read-only default | Yes; writes need credentials and tool permission (A9.1) | Yes; write-scope token or change-capable MCP tool (A9.2) |
| 33 | Write approval | Blocked / Needs approval / Always allow per tool; approval per single change (A9.1) | Per-Worker action policies; HITL where configured (A11.2) |
| 34 | Runs-as / identity | Shared credentials, or approver (GitHub only); never falls back to shared (A4.2) | Worker's service account; restricted connections (A9.2) |
| 35 | Sandbox | Sandboxed filesystem; persists across restarts (A11.1) | Sandboxed Workers; ephemeral repo checkout sandbox; sandbox released on stop (A11.2) |
| 36 | Prompt-injection defence | Not documented | "Protections against prompt injection" (vendor claim; mechanism not described) (A11.2) |
| 37 | Query guardrails | Athena SELECT-only, 60 s, 100 GB, 1,000 rows; Satellite index allowlist (A11.1) | Customer-set query types and rate limits; Splunk HEC batch 10,000 (A11.3) |
| 38 | Operator access | Not documented | BYOC: cross-account AssumeRole, 1-hour creds, Tailscale VPN, SSO + 2FA; single-tenant: direct, SSO + 2FA, audited (A9.3) |
| 39 | Revocation | Ingest tokens and integration tokens: customer revokes; GitHub token ≤ 8 h (A4) | Revoke Traversal IAM roles (BYOC); integration credentials revocable by customer (A9.3) |
| 40 | Health endpoints | ECS `:13131/live`; K8s none stated (A2.1.13, A2.3.11) | Connector `/healthz`, `/readyz` :8080; Processor `/ping`, `/health` :3000/:3001 (A2.7.5, A2.8.6) |
| 41 | Resource sizing | Satellite 1 vCPU / 8 GB; ECS default | Processor normal (3 vCPU/4 GiB) or large (7 vCPU/8 GiB) (A2.8.9) |
| 42 | Upgrade and rollback | Helm upgrade; `helm rollback`; rolling | Helm upgrade with `--reset-then-reuse-values`; PDB defaults; drain (A2.7.8, A2.8.5) |
| 43 | Collection cadence | K8s 5 or 10 min (conflict); changes by contacting Resolve (A2.1.6) | Telemetry push; no polling documented (A2.8.1) |
| 44 | Dependency discovery | DNS Tap port 4444 (A2.6) | Not documented |
| 45 | Repo access in-network | Git on Satellite (PVC/EFS); code stays in your environment except snippets (A4.2, A6.1) | Connector for private repo hosts; ephemeral checkout (A3.5, A11.2) |
| 46 | Egress blocklist test | "network policy blocks Resolve" troubleshooting (A3.1) | Connector: `NetworkPolicy` cannot match DNS names (A3.4) |
| 47 | Certificate lifetime | Not stated | 1 year; max 2 active (A2.7.3) |
| 48 | Image supply chain | Not documented | Cosign signed; SBOM and provenance (A2.7.10) |
| 49 | Data isolation | "Data isolated to your organization"; "never combined with other customers' data" (A6.1) | Logical (SaaS) or dedicated (single-tenant/BYOC) (A1.2.2) |
| 50 | Governance of integration access | Per-team `integrationScopes` on Satellite; team overrides (A2.1.9) | Restricted connections per user/group/service account (A9.2) |

---

## Part C — Contradictions and unknowns

### C.1 Contradictions (both versions kept)

| ID | Topic | Version A | Version B | Pages |
|---|---|---|---|---|
| C-R1 | Satellite collection interval | "every 10 minutes (configurable)" (data sources); "Polling interval is 10 minutes" (performance) | "Kubernetes API reads occur every **5 minutes by default**" | resolve-03 §1.6, §19.1 item 1 |
| C-R2 | Satellite config reload | Built-in file watcher, "no manual restarts required" (resolve-satellite.md); Helm chart file watcher (resolve-02 §5.4) | Secrets and ConfigMaps "only re-mounted on pod restart" (mcp-integrations.md); "restart the Resolve Satellite" (temporal.md); "Restart the pod after fixing" (satellite-on-aks.md) | resolve-03 §1.9, §19.1 item 2; resolve-02 §5.4 |
| C-R3 | Secret mount directory | `/etc/secrets/<secret-name>/` (resolve-satellite.md) | `/etc/secrets/<integration-name>/` (mcp-integrations.md); AKS uses `/etc/secrets/aks-prod-westus/kubeconfig` | resolve-03 §1.9, §19.1 item 3 |
| C-R4 | Standard ClusterRole content | Core, workload controllers, CRDs (ArgoRollout, istioVirtualService, istioGateway); FAQ says Jobs and PVCs collected | AKS role adds PVs, storageclasses, endpoints, KEDA `scaledobjects`, `networking.istio.io/*`; site lists Batch and Storage categories | resolve-03 §1.5, §3.6, §19.1 item 4; resolve-05 §7.3 |
| C-R5 | Source code persistence | "Source code is streamed ... not persisted or mirrored" (app-for-github) | Git on Cloud storage "Resolve-managed persistent storage" (git.md); cloud clones persistence not stated | resolve-03 §6.8, §5.1, §19.1 item 5 |
| C-R6 | CloudWatch credentials | "temporary, assumed-role credentials ... no long-lived credentials are stored" (AWS integration, site/aws.md main flow) | Satellite CloudWatch path uses static `accessKeyId` / `secretAccessKey` in a Secret; no role-assumption path described | resolve-03 §7.8, §19.1 item 6; resolve-05 §7.5 |
| C-R7 | Temporal API key placement | Example puts `apiKey` inline in values; "stored encrypted" | Satellite pages recommend K8s Secrets for credentials; storage location of "encrypted" key not stated | resolve-03 §14.4, §19.1 item 7 |
| C-R8 | Elasticsearch secret name | Secret `elasticsearch-resolve-access-token` | `secretName: "elastic-resolve-access-token"` | resolve-03 §13.3, §19.1 item 8 |
| C-R9 | Satellite Helm deploy command | Other pages use release name `resolve-satellite` | Grafana and Elasticsearch pages: `helm upgrade --install oci://...` with no release name and `--set image.tag` | resolve-03 §12.3, §13.3, §19.1 item 9 |
| C-R10 | Grafana webhook steps | Steps described for Grafana Cloud notification policy | Integration is on-prem; webhook URL and token format not shown | resolve-03 §12.4, §19.1 item 10 |
| C-R11 | Redaction built-in patterns | Security FAQ: regex redaction for "PII, secrets, tokens" | Redaction page built-in list covers PII-type patterns only (10); no secret or token pattern | resolve-02 §3.3, §4.3, §15 item 6 |
| C-R12 | Redaction default cloud list | Option 1: default JSON-path list "listed in the 'Supported data types...' section above" | That section is not in the page | resolve-02 §4.4, §15 item 7 |
| C-R13 | Redaction option naming | Option 2 = Satellite (standard regexes), option 3 = Sidecar (customise) | Option 2 heading reads "On-Prem Redaction from Satellite Sidecar" | resolve-02 §4.1, §15 item 8 |
| C-R14 | Sidecar redaction switch | Helm `sidecarProxy.enableRedaction: "true"` | Text: "controlled by the `ENABLE_REDACTION` environment variable" | resolve-02 §4.6, §15 item 9 |
| C-R15 | Redaction example fields | Example for `type: grafana` uses `region`, `accessKeyId`, `secretAccessKey` | Likely AWS-style example error | resolve-02 §4.5, §15 item 10 |
| C-R16 | Resolve compliance status | FAQ: "ResolveAI is SOC2 Type 2, HIPAA, and GDPR compliant." | Site: "designed to meet ... starting with SOC 2 Type II certification, GDPR, and HIPAA"; blogs: "aligned"; buyer checklist items "not as Resolve certifications" | resolve-02 §3.1; resolve-06 §6.3; resolve-07, resolve-08 |
| C-R17 | Read-only claim | Security: "No write access: Your data remains unchanged." | Issues and on-call pages: agent opens fix PRs, "applies the fix itself where you allow it", rolls back deploys | resolve-06 §6.2, §12 item 2 |
| C-R18 | Raw data persistence | "We don't store or persist your raw data." | Hivemind stores learned knowledge persisting across agents; store list not given | resolve-06 §12 item 3 |
| C-R19 | Fine-tuning | "Exclusive Fine-Tuning: Models are tailored specifically to your data." | SRE-1 described as "our own model" trained in simulated environments; per-customer fine-tuning not stated | resolve-06 §12 item 4 |
| C-R20 | Training on customer data | 2024: "We never train any model on customer data." | 2026 posts: post-trained models built with RL in "environments" and "our own production" (SRE-1); DIY analysis lists post-training on production investigations; whether customer data trains Resolve's own models is not explicit | resolve-08 contradictions item 1; resolve-05 §11 |
| C-R21 | Model choice | "picks the best model for every task" (home) and "routes every step to the best fit" (pricing) | "You choose a model family for each alert rule, chat or task" (pricing FAQ) | resolve-05 §13 item 1 |
| C-R22 | SRE-1 availability | Introduced 18 Nov 2026 with results (about-us, labs) | "coming soon" with no rate (pricing, Nov 2026) | resolve-05 §13 item 2 |
| C-R23 | Customer-managed keys and residency | Enterprise page lists "Customer-managed keys" and "Data residency and retention controls" | Pricing matrix marks both absent from Enterprise (Custom only) | resolve-05 §4.6, §5.6, §13 item 5 |
| C-R24 | Single-tenant availability | Enterprise page: single-tenant with "your KMS keys" | Pricing: single tenant only in Custom | resolve-05 §13 item 5 |
| C-R25 | Deployment models | Enterprise: four models including "Your cloud, customer managed" | Pricing: Standard and Enterprise "Hosted in ResolveAI's cloud"; only Custom "Single-tenant or your VPC" | resolve-05 §13 item 6 |
| C-R26 | Credentials location | Enterprise: "Credentials stay in your environment." Datadog: "stored securely within your infrastructure and never transmitted" | Datadog setup has user paste API and App keys into the Resolve UI; GCP SA key "stored ... within your Resolve AI integration configuration" | resolve-05 §13 item 7 |
| C-R28 | Integration access logs in audit | Audit intro lists three kinds in audit stream | FAQ: Integration Access Logs "only available directly from the Resolve Satellite" | resolve-02 §2.1, §2.8, §15 item 5 |
| C-R29 | SSO protocol claim | Security FAQ: "SAML and OIDC-based SSO" | All setup pages are SAML 2.0 | resolve-02 §3.5, §15 item 4 (identity area) |
| C-R30 | Satellite version gating | `redactFieldNames` needs Satellite newer than v1.1.61 | Current Satellite version not stated | resolve-02 §4.5, §16 |
| C-T1 | Connector telemetry host | `telemetry.<deployment_name>.traversal.com` (architecture) | `telemetry.<base-domain>` (install); `telemetry.traversal.com` (egress lists) | traversal-03 §10 C5 |
| C-T2 | Processor config port 8443 | Config fetched from `ingest.<baseDomain>:8443`; "443 alone may not be enough" | BYOC egress and SaaS allowlists do not mention 8443 | traversal-03 §10 C6 |
| C-T3 | BYOC web app and PrivateLink | BYOC page: web app and auth "handled by external providers outside" | PrivateLink exposes an `app` endpoint; BYOC ingress includes users reaching the web app via PrivateLink | traversal-03 §10 C7 |
| C-T4 | Connector listening ports | Only internal health endpoint; "does not listen on any ports for external traffic" | Docker sample publishes `8080:8080` to the host | traversal-03 §10 C14 |
| C-T5 | BYOC VPC sizing wording | "dedicated `/20` Class A CIDR block" | `/20` is not Class A (Class A is `/8`); `/20` is operative | traversal-03 §10 C12 |
| C-T6 | Processor TLS key names | `tls.certB64` / `keyB64` and `tls.certPEM` / `keyPEM` | `mtls.certBase64` / `keyBase64`; both spellings appear in changelog; interchangeability not stated | traversal-03 §10 C13 |
| C-T7 | Responsibility-matrix values | Intro table values for all three options | Single-tenant and BYOC pages show empty owner cells in the export | traversal-03 §10 C11 |
| C-T8 | Deployment options offered | Architecture pages list SaaS, single-tenant and BYOC only | Blogs and site list "private on-premises" / "flexible on-premise deployments"; the SRE blog says "Neither post states that Traversal offers SaaS" | traversal-03 §1.1.2; traversal-08 synthesis item 9; traversal-10 contradictions item 5; traversal-05 §8.2 |
| C-T9 | "No agents, no sidecars" vs deployed components | "Agentless, sidecarless, read-only" (marketing) | Connector and Processor are deployed in the customer environment; Processor uses a forwarder sidecar (Alloy) by default | traversal-07 contradictions item 5; traversal-03 §2.6, §3.14 |
| C-T10 | Read-only vs write actions | "Read-only access, always. No sidecars or pod injections." (site) | Write actions listed on site: PRs, "Merge anyway", "Dismiss", rollbacks, IP blocking, service restarts (Cloudways); Alert Worker threshold change after approval | traversal-05 §8.1, §8.3 |
| C-T11 | Rollback autonomy | Safe-automation post: state-dependent remediation incl. rollback behind a human gate | SDLC post: Deployment & Patch Workers roll back and "fix and verify" on their own, with approval "where teams configure it" | traversal-09 §Contradictions item 3 |
| C-T12 | BYOM vs BYOK | "BYOC or with your own LLM keys (BYOK)" | Other posts: BYOM (own model) | traversal-07 contradictions item 4 |
| C-T13 | Traversal training policy | "Customer data is not used to train models for others" | Rootly comparison asks customers to "Confirm data residency and training policy"; folder does not state Traversal's own training policy beyond these | traversal-09 §13.2; traversal-05 §8.4 |
| C-T14 | BYOC connectivity model | Best practice: egress-only pull connectivity (BYOC explainer) | Traversal's own BYOC connection model not stated (gap); architecture pages describe Connector outbound tunnel and BYOC VPN | traversal-09 §19.1; traversal-03 §1.3 |
| C-T15 | Telemetry port | Connector 0.11.0+ uses 443 | Earlier charts and OTLP/gRPC use 4317 (version-dependent, not a contradiction; both kept) | traversal-03 §5.2; traversal-02 changelog [5] |
| C-T16 | Traversal Teams visibility in BYOC | Hosted orgs: group-chat Worker visible only to members | BYOC does not restrict these yet (known gap) | traversal-01 §Teams |
| C-T17 | Slack/Teams data handling claim | "We do not use Slack data to train LLMs" | Retention per privacy policy; no period stated | traversal-01 §Slack, §Teams |
| C-T18 | Accuracy and benchmark denominators | "82%+" enterprise average; Fortune 100 82%; crypto 75% projected; Ultra 82% vs 72% default | Different measures; not reconciled | traversal-09 §Contradictions item 4 (not this area; kept for reference) |

### C.2 Unknowns and gaps (not filled from general knowledge)

Resolve:
- Satellite collection interval default (5 vs 10 min) and whether it can be changed by admins (C-R1).
- Satellite current version; release cadence; support windows (resolve-02 §16; resolve-03 §1.12).
- Standard Satellite ClusterRole verbs (resolve-03 §1.5).
- Satellite Helm chart reference and integration connection parameters beyond the examples (`reference-schema.md`, not in source set) (resolve-03 §0.2).
- Secret Management and Sensitive Data Redaction full guides (not in R3; R2 covers them).
- "Git on Satellite" refresh cadence ("every few minutes depending on org scrape cadence") (resolve-03 §5.8, UNCLEAR).
- How replicas share `gitVolume` with `ReadWriteOnce` PVC (resolve-03 §19.2).
- Athena: S3 read permission on the source data bucket not in the policy (resolve-03 §8.5).
- Elasticsearch REST key read-only status (resolve-03 §13.2).
- Grafana webhook URL and token format (resolve-03 §12.4).
- MCP `oauth` authMethod in Helm enum (resolve-03 §15.4).
- Azure Satellite secret mount directory (resolve-03 §19.2).
- GCP `resourceNames` format beyond examples (resolve-03 §19.2).
- Integration Access Logs retention (not given) and field catalogue beyond notable fields (resolve-02 §16).
- Action History retention and export (resolve-02 §16).
- SOC 2 report dates and scope; GDPR and HIPAA artifacts; BAA process; pen-test cadence and report availability (resolve-06 §12; resolve-02 §16).
- Dedicated deployment: cloud provider, region, BYOK details (resolve-06 §12).
- Data residency and retention periods (days): not stated (resolve-07 contradictions list; resolve-05 limits list).
- Whether telemetry is copied into Resolve (resolve-07 gaps list).
- LLM provider names and subprocessors (resolve-06 §11).
- Prompt-injection defences: not documented (no Resolve source mentions prompt injection).
- Sandbox technology for Resolve agents (resolve-07, resolve-09).
- Operator access and tenancy for Resolve (not documented).
- Teams/Slack data retention (not stated).
- Resolve privacy roles (controller/processor), DPA and sub-processor list (not in source set).
- Customer-managed keys and data residency: only Custom plan; details of implementation not given.
- Redaction: cloud default JSON-path list (missing section); sidecar behaviour for custom patterns; regex text and locale-specific scope for SSN, EIN, DOB (resolve-02 §16).
- Satellite: no DNS Tap or Satellite proxy throughput numbers beyond vendor claims.

Traversal:
- Processor data retention period (indexed logs) and deletion behaviour (not stated in setup pages).
- Processor default `size` and default `replicaCount` (traversal-03 §11.2).
- Processor `traversalIngestion.endpoint`, `observability.otel.enabled` default, `indexStrategy`/`timestampStrategy` values (traversal-03 §11.2).
- `/v2/datums` and config API request and response formats (traversal-03 §11.2).
- Connector image tags, release cadence and support windows (traversal-03 §11.1).
- Connector pipe definitions (traversal-03 §11.7).
- Sessions/token lifetimes for web app (traversal-03 §11.3, §7.8).
- Single-tenant and BYOC IP lists for edge/ingest/telemetry (traversal-03 §11.5).
- Zero data retention provider names (traversal-03 §11.5).
- BYOK definition (traversal-03 §11.5).
- BYOC on clouds other than AWS (traversal-03 §11.5).
- BAA process for HIPAA (traversal-03 §11.5).
- Pen-test cadence, scope and report availability (traversal-03 §11.5).
- Sub-processor list (on Trust Center; not reproduced).
- Sandbox technology for Workers (traversal-09 §1.6).
- Prompt-injection protection mechanism (traversal-09 §13.2, §18).
- Operator access on SaaS (not described beyond "Traversal" ownership).
- Traversal's "distinct agent identity" mechanism (traversal-09 §17.4).
- Traversal BYOC connection model (egress-only pull or not) and IAM roles (traversal-09 §19.1).
- Traversal retention for Slack and Teams data (traversal-01 §11.3).
- Traversal on-prem deployment mechanics, sizing, supported versions (traversal-05 §11; traversal-08).
- Traversal data residency: SaaS in US (us-west-2); EU or other regions not stated (traversal-03 §1.1.3).
- Trust Center contents (traversal-05 §8.4).
- Traversal Processor redaction detector list beyond regex examples; field-path edge cases (traversal-03 §11.6).
- Traversal "Customer-managed keys" in single-tenant: not stated (keys are dedicated; BYOK named only for LLMs).
- Sign-in and session security details beyond PKCE, HTTPS-only cookies (traversal-03 §7.8).


---

## Part D — Functional requirements

Each line is atomic and testable. Tag: `[R]` Resolve, `[T]` Traversal, `[R,T]` both.

### D.1 Deployment models

- **REQ-DEP-001** The product shall offer a multi-tenant SaaS deployment hosted in the vendor's cloud. [R,T]
- **REQ-DEP-002** The product shall offer a single-tenant deployment in a vendor-operated, dedicated cloud account. [R,T]
- **REQ-DEP-003** The product shall offer a bring-your-own-cloud deployment that runs inside a dedicated account in the customer's AWS organization. [T]
- **REQ-DEP-004** The BYOC deployment shall be limited to AWS. [T]
- **REQ-DEP-005** Resolve shall offer a deployment in which content stays in the customer's VPC ("your cloud, ResolveAI managed"). [R]
- **REQ-DEP-006** Resolve shall offer a deployment with no standing vendor access ("your cloud, customer managed"). [R]
- **REQ-DEP-007** Single-tenant and BYOC deployments shall use dedicated encryption keys not shared with other customers. [R,T]
- **REQ-DEP-008** Customer-managed encryption keys shall be available only on the Custom plan. [R]
- **REQ-DEP-009** Single-tenant deployments shall be reachable at a dedicated domain, which the customer may delegate to the vendor. [T]
- **REQ-DEP-010** A single-tenant or BYOC deployment shall be reachable through the organization's dedicated API endpoint, not the multi-tenant base URL. [T]
- **REQ-DEP-011** Single-tenant SaaS shall require SSO sign-in. [T]
- **REQ-DEP-012** Resolve shall make a Satellite deployable on Kubernetes using the Helm chart `resolveaihq/satellite-chart`. [R]
- **REQ-DEP-013** Resolve shall make the Satellite deployable on AKS with Microsoft Entra Workload Identity. [R]
- **REQ-DEP-014** Resolve shall make the Satellite deployable on AWS ECS Fargate from a CloudFormation template. [R]
- **REQ-DEP-015** Resolve shall make a CDK8s install path available that wraps the same Helm chart. [R]

### D.2 In-network gateways and installation

- **REQ-DEP-016** The Satellite shall deploy as a StatefulSet from Satellite v1.1.0 onward, with PVC templates disabled by default. [R]
- **REQ-DEP-017** Satellite replicas shall not coordinate with each other; the vendor backend shall load-balance across replicas. [R]
- **REQ-DEP-018** The Satellite shall require 1 CPU core and 8 GB memory as minimum resources. [R]
- **REQ-DEP-019** The Satellite shall keep working data in memory, using storage only for images, temporary file sources and cloned repositories. [R]
- **REQ-DEP-020** The Satellite shall run as non-root (UID/GID 1000) with privilege escalation disabled and all capabilities dropped when the recommended security context is applied. [R]
- **REQ-DEP-021** The Satellite shall read the Kubernetes API in read-only mode using get, list and watch verbs only. [R]
- **REQ-DEP-022** Satellite CRD ingestion shall cover ArgoRollout, Istio VirtualService and Istio Gateway; other CRDs shall require vendor enablement. [R]
- **REQ-DEP-023** One Satellite shall connect to multiple Kubernetes clusters when each cluster's kubeconfig is supplied in the secret value. [R]
- **REQ-DEP-024** On AKS, each cluster's kubeconfig shall use a unique user name and kubelogin with server ID `6dae42f8-4368-4678-94ff-3960e28e3630`. [R]
- **REQ-DEP-025** On AKS, the Satellite shall hold no Kubernetes token, client secret or certificate. [R]
- **REQ-DEP-026** The ECS task execution role shall be permitted to read only AWS Secrets Manager secrets under the `resolve/satellite/` prefix. [R]
- **REQ-DEP-027** On ECS, the Satellite shall expose a liveness endpoint on port 13131 at `/live` returning HTTP 200. [R]
- **REQ-DEP-028** The Satellite shall support rolling upgrades with `helm upgrade`, and rollback with `helm rollback`. [R]
- **REQ-DEP-029** The Satellite shall expose version-gated features only from the minimum versions listed for each feature (Git writes v1.1.28/v1.1.48/v1.1.56; signing v1.1.68; Temporal v1.1.35/36/52; AWS writes v1.1.65). [R]
- **REQ-DEP-030** The Connector shall initiate a persistent outbound mTLS tunnel to the Edge Controller and require no inbound firewall rules. [T]
- **REQ-DEP-031** The Connector shall listen on no port for external traffic other than its internal health-check endpoint. [T]
- **REQ-DEP-032** The Connector CSR shall use a NIST P-256 EC key; RSA keys shall be rejected. [T]
- **REQ-DEP-033** The Connector CSR shall have an empty subject, exactly one SAN URI in SPIFFE form matching the organization shown in the app, and a SHA-256/384/512 signature. [T]
- **REQ-DEP-034** A Connector certificate shall be valid for one year, and a connector shall hold at most two active certificates. [T]
- **REQ-DEP-035** The Connector shall send its connector ID as `X-Traversal-Connector-ID` on every request, and the ID shall be a lower-case UUID. [T]
- **REQ-DEP-036** The Connector shall refuse to start if the telemetry endpoints are unset or not `https://` (except loopback), unless telemetry is disabled or `ENV_LEVEL=development`. [T]
- **REQ-DEP-037** The Connector shall refuse to start when `TRAVERSAL_TERMINATION_GRACE_PERIOD_SECONDS` is below 16. [T]
- **REQ-DEP-038** The Connector shall drain for the grace period minus 15 seconds on stop, closing idle pipes at once and waiting only for in-flight requests. [T]
- **REQ-DEP-039** The Connector Helm chart shall default to five replicas, a 25% PDB `maxUnavailable`, and OTLP/HTTP on 443 from chart 0.11.0. [T]
- **REQ-DEP-040** The Connector shall default to two tunnels (max 8), 200 pipes and 100 streams per pipe. [T]
- **REQ-DEP-041** The Connector shall expose health at `/healthz` and `/readyz` on `HTTP_PORT` (default 8080). [T]
- **REQ-DEP-042** Connector images shall be signed with Cosign and shall ship SBOM and provenance attestations. [T]
- **REQ-DEP-043** The Processor shall ingest log data only, via HTTP on 3000, OTLP gRPC on 4317, OTLP HTTP on 4318, and Splunk HEC on 3000. [T]
- **REQ-DEP-044** The Processor install shall require an existing `traversal` namespace, which the install command does not create. [T]
- **REQ-DEP-045** The Processor shall show Offline when no health report arrives for 15 minutes, and shall send no health report when running with static config. [T]
- **REQ-DEP-046** The Processor shall require `traversalProcessor.dynamicConfig.deploymentId` to fetch configuration, rules and dynamic fields. [T]
- **REQ-DEP-047** The Processor shall treat a failed first configuration fetch as fatal (crash-loop). [T]
- **REQ-DEP-048** The Processor shall accept exactly one mTLS credential source and reject installs with more than one. [T]
- **REQ-DEP-049** The Processor shall default to a `ClusterIP` service with no Ingress. [T]
- **REQ-DEP-050** The Processor size presets shall be `normal` (~3 vCPU/4 GiB, ~40,000 records/s, ~150 MB/s per pod) and `large` (~7 vCPU/8 GiB, ~80,000 records/s, ~300 MB/s per pod). [T]
- **REQ-DEP-051** The Processor shall apply field statistics only at processor image 0.9.0 or later, send them hourly, and cap memory at 20 MiB (normal) or 36 MiB (large). [T]
- **REQ-DEP-052** The Processor shall send its own telemetry through a forwarder that buffers and retries, by default. [T]
- **REQ-DEP-053** The Processor shall reject a Splunk HEC batch of more than 10,000 events with HTTP 413 and code 10. [T]
- **REQ-DEP-054** The Processor HEC endpoint shall not validate tokens or authenticate senders; access shall be restricted by network. [T]
- **REQ-DEP-055** The Processor shall reject Splunk `/services/collector/raw` and `/services/collector/ack` with HTTP 404. [T]
- **REQ-DEP-056** The Processor shall accept SQS ingestion only from one credential route (Pod Identity, IRSA or a Secret) and shall require chart 0.5.0 or later. [T]
- **REQ-DEP-057** The Processor startup log shall report certificate and key sources by name and never their values. [T]
- **REQ-DEP-058** PrivateLink shall expose four endpoint services: `api`, `app`, `edge` and `ingest`. [T]
- **REQ-DEP-059** PrivateLink security groups shall permit inbound HTTPS on 443 only from the client CIDRs that must reach each service. [T]
- **REQ-DEP-060** PrivateLink DNS shall resolve Traversal hostnames to private IPs only in VPCs the customer authorizes. [T]

### D.3 Networking and egress

- **REQ-DEP-061** Satellite-to-vendor traffic shall use HTTP/2 with encryption and token authentication on every request. [R]
- **REQ-DEP-062** The Satellite shall keep long-lived streams open for over 30 minutes. [R]
- **REQ-DEP-063** A customer proxy that blocks long-lived HTTP/2 streams shall be bypassed by allowlisting `18.97.138.16/29`. [R]
- **REQ-DEP-064** The Satellite shall enforce `domainAllowList` on every HTTP request and throw an error for non-matching domains. [R]
- **REQ-DEP-065** When `enableAuditLogging` is true, the Satellite shall log method, URL, request body, status code, integration key and outcome for each external HTTP request, tagged `"audit": true`. [R]
- **REQ-DEP-066** Satellite audit records shall not contain authentication tokens from request headers. [R]
- **REQ-DEP-067** The Satellite collection interval shall be changed only through a vendor-side configuration change. [R]
- **REQ-DEP-068** DNS Tap shall receive DNS logs on TCP port 4444 from CoreDNS. [R]
- **REQ-DEP-069** The Connector shall make outbound connections only to the controller URL and telemetry endpoint on port 443 (plus 4317 for legacy gRPC telemetry). [T]
- **REQ-DEP-070** The Connector shall support an HTTP CONNECT forward proxy whose URL starts with `http://` and does not intercept TLS. [T]
- **REQ-DEP-071** The Connector shall validate upstream TLS certificates by default (`UPSTREAM_TLS_VERIFY=true`). [T]
- **REQ-DEP-072** The Connector shall trust a customer-supplied upstream CA added through `upstreamTLS` settings, in addition to the system roots. [T]
- **REQ-DEP-073** A Connector destination shall be permitted only when an organization administrator has configured it. [T]
- **REQ-DEP-074** The Connector shall not follow redirects to destinations that the network controls disallow. [T]
- **REQ-DEP-075** BYOC shall place the environment in a dedicated `/20` VPC across at least three `/22` private subnets in separate AZs. [T]
- **REQ-DEP-076** BYOC inbound access shall come only through the private network (PrivateLink or VPC endpoints), with no public-internet inbound by default. [T]
- **REQ-DEP-077** The BYOC network shall allow egress to the listed Traversal, AWS, Docker, PyPI, Slack and LLM-provider domains; the LLM-provider domains are needed only when Bedrock is not used. [T]
- **REQ-DEP-078** SaaS allowlisting shall use the published Traversal IP lists for direct integrations, Connector and Processor, and shall not treat them as permanent. [T]
- **REQ-DEP-079** Kubernetes NetworkPolicy shall not be relied on for hostname-based egress rules. [T]
- **REQ-DEP-080** IMDS on Connector EC2 hosts shall require IMDSv2 with a hop limit of 1. [T]
- **REQ-DEP-081** A Kubernetes integration reached through a Connector shall validate the API server certificate with the upstream trust configuration. [T]
- **REQ-DEP-082** An integration whose endpoint is not internet-reachable shall be connected through a Connector in a network that can reach it. [T]

### D.4 Secret management

- **REQ-DEP-083** Production ingest tokens shall be stored in a Kubernetes Secret or an external secret manager, not inline in values. [R]
- **REQ-DEP-084** Raw integration secret values shall never leave the customer's infrastructure. [R]
- **REQ-DEP-085** A Satellite integration shall not define both `secret` and `secretName`. [R]
- **REQ-DEP-086** A Satellite integration with neither `secret` nor `secretName` shall have no runtime secrets. [R]
- **REQ-DEP-087** Grafana and Elasticsearch tokens shall be stored under the top-level key `token` in their Kubernetes Secret. [R]
- **REQ-DEP-088** Secrets Store CSI tokens shall be mounted from `/mnt/secrets-store/<name>` and accept plain text or JSON with a `token` key. [R]
- **REQ-DEP-089** The sidecar shall replace `$.load.<NAME>` header placeholders with secret values before a request leaves the pod, so the Satellite process never sees the raw value. [R]
- **REQ-DEP-090** The sidecar shall require each secret key to match its `$.load` placeholder name exactly. [R]
- **REQ-DEP-091** Git commit signing keys shall be stored under `commitSigningPrivateKey` in the Git secret and shall be removed before `commitSigningEmail` when signing is turned off. [R]
- **REQ-DEP-092** Git commit signing shall stop before pushing when only one of the signing key or signing email is configured. [R]
- **REQ-DEP-093** Integration API keys that Resolve stores (for example the Temporal Cloud key) shall be stored encrypted. [R]
- **REQ-DEP-094** Write credentials shall be stored encrypted and used only by the execution engine after approval, never passed to the agent. [R]
- **REQ-DEP-095** Connector private keys shall be generated on the customer's machine; only the CSR shall be uploaded. [T]
- **REQ-DEP-096** The Processor shall keep the mTLS private key out of environment variables; it shall be mounted read-only. [T]
- **REQ-DEP-097** Traversal startup and config logs shall not log credentials; proxies shall be logged only as set or unset. [T]
- **REQ-DEP-098** Service-account API keys shall be shown in full only once at creation. [T]
- **REQ-DEP-099** A revoked Traversal service-account key shall stop working permanently; disabling an account shall be reversible without restoring revoked keys. [T]
- **REQ-DEP-100** Customers shall be able to revoke every integration credential given to Traversal at any time. [R,T]
- **REQ-DEP-101** The Connector shall refuse to run unredacted when its redaction rules file is invalid or unreadable. [T]

### D.5 Sensitive-data redaction

- **REQ-DEP-102** Resolve redaction shall cover log messages, span attributes and tags, and metric names and label values. [R]
- **REQ-DEP-103** Resolve redaction shall apply the 10 built-in regex families: email, phone, DOB, credit card, bank account, card expiry, SSN, EIN, IP address and US street address. [R]
- **REQ-DEP-104** Resolve custom regex patterns shall be case-sensitive JavaScript regex; a pattern that fails to compile shall be skipped and logged as `Invalid regex pattern`. [R]
- **REQ-DEP-105** Resolve redacted matches shall be replaced with `*redacted*`. [R]
- **REQ-DEP-106** Resolve field-name redaction shall match case-insensitively on whole dotted-path segments at the end of a field path. [R]
- **REQ-DEP-107** Resolve field-name redaction shall reject JSON paths (`$.`) and accept only field names with `.*` as the only wildcard. [R]
- **REQ-DEP-108** Resolve field-name redaction shall require Satellite v1.1.61 or later. [R]
- **REQ-DEP-109** Resolve shall apply redaction on the Satellite before data is transmitted to the Resolve cloud. [R]
- **REQ-DEP-110** Datadog cloud redaction shall mask values at configured JSON paths before data is used in investigations. [R]
- **REQ-DEP-111** Traversal Connector redaction rules shall carry an explicit `type` of `regex` or `regex-structured-data` on every rule, with no default. [T]
- **REQ-DEP-112** Traversal Connector rules shall match `hosts` as whole-hostname regular expressions against the request URL hostname. [T]
- **REQ-DEP-113** A Connector rule with an omitted or empty `hosts` list shall apply to every hostname. [T]
- **REQ-DEP-114** The Connector shall refuse any covered response that it cannot fully redact, including non-text encodings, SSE, gRPC, WebSocket, 206 partial responses, responses over the size limits, and incomplete JSON. [T]
- **REQ-DEP-115** The Connector shall reload its rules file every 10 seconds, keep the last valid rules on a failed reload, and exit after three consecutive failed reloads. [T]
- **REQ-DEP-116** The Connector `regex-structured-data` rules shall run before `regex` rules on JSON responses. [T]
- **REQ-DEP-117** Processor redaction rules shall apply to string and number values, not keys; booleans and null shall be left unchanged. [T]
- **REQ-DEP-118** A Processor configuration containing any invalid rule shall be rejected as a whole, and a running pod shall keep its last good configuration. [T]
- **REQ-DEP-119** Processor rules shall refresh every 60 seconds plus up to 10 seconds of jitter, without a restart. [T]
- **REQ-DEP-120** Processor redaction shall default the replacement to `[REDACTED]`. [T]
- **REQ-DEP-121** Processor rules shall not accept a `hosts` key and shall not accept `type = "regex"`. [T]

### D.6 Data handling, retention and privacy

- **REQ-DEP-122** Resolve shall query raw telemetry live during investigations and shall not persist raw logs, traces or metrics. [R]
- **REQ-DEP-123** Resolve may cache investigation summaries and metadata in customer-specific environments only. [R]
- **REQ-DEP-124** Resolve shall keep audit events, including action and tool-permission events, for 30 days on the audit API. [R]
- **REQ-DEP-125** Audit API queries shall cover a range of at most 7 days, default to the last 24 hours when no range is given, and page with 1 to 1000 entries. [R]
- **REQ-DEP-126** Audit API consumers shall paginate by `end_before` until it is absent and skip events already stored by `event_id`. [R]
- **REQ-DEP-127** Integration access logs shall be available only from the Satellite (stdout/stderr or OTLP) and not through the audit API. [R]
- **REQ-DEP-128** OTLP export of Satellite logs shall require both the logging flag and a receiver URL. [R]
- **REQ-DEP-129** Satellite replica metadata shall be retained for 30 days after last observation. [R]
- **REQ-DEP-130** Resolve shall stream source code from GitHub at runtime and shall not persist or mirror it, except for small snippets saved in investigations. [R]
- **REQ-DEP-131** Resolve feedback (thumbs up and down) shall not be converted into long-term memory automatically. [R]
- **REQ-DEP-132** Resolve shall keep customer data siloed and strip sensitive information from learning signals before reuse across customers. [R]
- **REQ-DEP-133** Traversal Connector shall not store, cache or log request or response bodies. [T]
- **REQ-DEP-134** Traversal Connector telemetry shall contain tunnel status, latency and error rates, and no customer data. [T]
- **REQ-DEP-135** Traversal Processor field statistics shall send string-field paths, counts and HyperLogLog sketches, and no values. [T]
- **REQ-DEP-136** Traversal Processor telemetry shall contain counters and identifiers only. [T]
- **REQ-DEP-137** Traversal throughput logs shall contain rates, health values and sender IPs, and no account, deployment, config or log content. [T]
- **REQ-DEP-138** Traversal usage telemetry shall never contain customer data. [T]
- **REQ-DEP-139** Traversal BYOC shall keep stored data in the customer's cloud account, sending only system and usage telemetry to Traversal. [T]
- **REQ-DEP-140** In a BYOC deployment, system telemetry may be kept in-environment, but alerts derived from it shall still egress to PagerDuty. [T]
- **REQ-DEP-141** Traversal shall use customer data only for the originating customer's investigations, except to sub-processors needed to provide the service. [T]
- **REQ-DEP-142** Traversal shall not use customer data for cross-customer training, model improvement or service optimization, unless otherwise agreed for identifiable data. [R,T]
- **REQ-DEP-143** Slack and Teams data shall be used only to deliver described Traversal features and shall not train LLMs. [T]
- **REQ-DEP-144** Under GDPR, the customer shall be controller and Traversal processor for customer data; Traversal shall be controller for account, usage and business contact data. [T]
- **REQ-DEP-145** EEA, Swiss and UK transfers from Traversal shall rely on the European Commission Standard Contractual Clauses and the UK International Data Transfer Addendum. [T]
- **REQ-DEP-146** Traversal shall provide a DPA and sub-processor list through its Trust Center or support. [T]
- **REQ-DEP-147** Traversal Teams group-chat Worker visibility shall be limited to chat members in hosted orgs; BYOC shall not restrict this yet (known gap). [T]
- **REQ-DEP-148** Traversal Notion access shall cover only pages shared with the integration. [T]
- **REQ-DEP-149** The Traversal Processor redaction layer shall apply before logs leave the customer network when rules are configured. [T]
- **REQ-DEP-150** Resolve shall record every requested action in Action History with the request, decision, approver and result. [R]

### D.7 LLM data policy and model hosting

- **REQ-DEP-151** Resolve shall not use one customer's data to train models for other customers. [R]
- **REQ-DEP-152** Resolve model selection shall be configurable per alert rule, chat or task, as stated on the pricing page (conflicts with the automatic-routing statement, C-R21). [R]
- **REQ-DEP-153** Traversal default LLM calls shall run under zero-data-retention agreements with the provider. [T]
- **REQ-DEP-154** Traversal BYOC shall let the customer choose inference: direct cloud LLM provider, private gateway, or Amazon Bedrock inside the customer account. [T]
- **REQ-DEP-155** Traversal BYOC shall require the customer to enable Bedrock model access and quotas when Bedrock is used. [T]
- **REQ-DEP-156** Traversal BYOM shall route reasoning to self-hosted or customer-managed models so reasoning stays in the customer environment. [T]
- **REQ-DEP-157** Traversal post-trained models shall be served only to the customer whose data trained them. [T]
- **REQ-DEP-158** Traversal Autoresearch shall not use one customer's data to train models for anyone else. [T]
- **REQ-DEP-159** BYOC shall not send inference requests to a vendor endpoint for inference; calls go to the customer-chosen provider. [T]

### D.8 Encryption

- **REQ-DEP-160** Resolve shall encrypt data at rest with AES-256. [R]
- **REQ-DEP-161** Resolve shall encrypt data in transit with TLS 1.2 or later between the customer environment, the Satellite and the Resolve cloud. [R]
- **REQ-DEP-162** Traversal single-tenant and BYOC shall encrypt data at rest with AES-256. [T]
- **REQ-DEP-163** Traversal single-tenant and BYOC shall encrypt data in transit with TLS 1.3. [T]
- **REQ-DEP-164** Traversal ingress from Connectors and Processors to single-tenant SaaS shall use mTLS by default. [T]
- **REQ-DEP-165** Traversal service-to-service traffic shall be TLS-encrypted in single-tenant deployments. [T]
- **REQ-DEP-166** Traversal Connector and Processor certificate keys shall use NIST P-256. [T]
- **REQ-DEP-167** Traversal browser sessions shall use PKCE, HTTPS-only cookies with strict same-site policy, and CSRF protection on state-changing requests. [T]
- **REQ-DEP-168** Resolve Satellite Kubernetes secrets shall be protected at rest by etcd encryption or an external secret manager. [R]
- **REQ-DEP-169** The Resolve Satellite Git volume shall be encrypted at rest when it is an EFS volume. [R]
- **REQ-DEP-170** Resolve approver GitHub user tokens shall be stored encrypted for no more than 8 hours with no refresh tokens. [R]
- **REQ-DEP-171** The Satellite shall accept mTLS client certificate, client key and CA certificate either inline (PEM) or by file path. [R]
- **REQ-DEP-172** Traversal Connector and Processor images shall be verifiable with Cosign against the published public key. [T]

### D.9 Compliance and certification

- **REQ-DEP-173** Resolve's compliance statements shall distinguish a SOC 2 Type II certification from GDPR and HIPAA alignment claims. [R]
- **REQ-DEP-174** Resolve shall state the scope and date of its SOC 2 report; the sources do not state these. [R]
- **REQ-DEP-175** Traversal shall maintain a SOC 2 Type II attestation covering every deployment option. [T]
- **REQ-DEP-176** Traversal shall require a Business Associate Agreement before it processes PHI. [T]
- **REQ-DEP-177** Traversal shall undergo regular third-party penetration testing. [T]
- **REQ-DEP-178** Traversal shall publish its compliance reports, DPA and sub-processor list through its Trust Center. [T]
- **REQ-DEP-179** Customer documents shall state that SOC 2 attests only to the vendor's environment and does not replace a customer's contract terms. [T]

### D.10 Sandboxing, approvals and prompt-injection defences

- **REQ-DEP-180** Resolve agents shall run in a sandboxed filesystem that persists across restarts and resumes after standby. [R]
- **REQ-DEP-181** Resolve shall never pass write credentials to the agent; the execution engine shall use them only after approval. [R]
- **REQ-DEP-182** Resolve shall classify each action as Blocked, Needs approval or Always allow, and shall never request a Blocked tool. [R]
- **REQ-DEP-183** Resolve shall re-check tool permission when an action is approved and again before it runs. [R]
- **REQ-DEP-184** An approval shall cover only the single change shown in the request. [R]
- **REQ-DEP-185** Resolve shall not run a user-attributed write when the approver has not connected GitHub; it shall not fall back to shared credentials. [R]
- **REQ-DEP-186** Resolve shall run a write as the approver only on github.com with the Resolve-managed app. [R]
- **REQ-DEP-187** Resolve shall record the requester and the approver for each approved write. [R]
- **REQ-DEP-188** A GitHub write set to Always allow shall run with shared credentials. [R]
- **REQ-DEP-189** Resolve's GitHub App shall not merge code or change repository settings. [R]
- **REQ-DEP-190** AWS writes shall run one command, once, in one of the connection's regions, using the write role, and only when the write role IAM policy and the tool permission both allow it. [R]
- **REQ-DEP-191** AWS command rules shall apply the most specific match; where two rules match equally, the less permissive rule shall win. [R]
- **REQ-DEP-192** A destructive AWS command shall become more permissive than its class only through a rule naming its exact operation. [R]
- **REQ-DEP-193** An AWS connection without tool permissions shall run no write commands. [R]
- **REQ-DEP-194** Resolve Athena queries shall be limited to `SELECT`, `SHOW`, `DESCRIBE` and `EXPLAIN`. [R]
- **REQ-DEP-195** Resolve Athena queries shall be cancelled after 60 seconds, after scanning 100 GB, or at 1,000 result rows. [R]
- **REQ-DEP-196** Resolve Athena IAM access shall be read-only except for writing query results to the results bucket. [R]
- **REQ-DEP-197** Resolve Temporal writes shall run only on connections that set `allowWrites` and only in listed namespaces. [R]
- **REQ-DEP-198** Resolve Teams message deletion shall require a person's approval for each deletion. [R]
- **REQ-DEP-199** Resolve Teams channel reads shall be limited to channels and chats where the app is installed and the asker is a member or asked from the thread. [R]
- **REQ-DEP-200** Resolve Action History shall be visible only to administrators. [R]
- **REQ-DEP-201** Every Traversal Worker shall run sandboxed with isolated credentials and role-based access controls. [T]
- **REQ-DEP-202** Traversal policies shall define which actions each Worker may take in which systems, and the platform shall enforce them. [T]
- **REQ-DEP-203** Traversal shall require human approval for actions where teams configure it. [T]
- **REQ-DEP-204** Traversal shall order remediation as rollback before any fix, and test fixes in staging before production. [T]
- **REQ-DEP-205** Traversal shall record every Worker action with its reasoning and evidence in the audit log. [T]
- **REQ-DEP-206** Traversal stop shall cancel in-flight work, propagate cancellation to sub-agents, release the sandbox, close the transcript and report the end reason. [T]
- **REQ-DEP-207** A Traversal sub-agent shall run as a child workflow with its own ID, budget and cancellation. [T]
- **REQ-DEP-208** A Traversal parent that stops shall stop its children so no orphaned work writes into a shared sandbox. [T]
- **REQ-DEP-209** A Traversal step retry shall clear the rows its failed attempt wrote before rebuilding. [T]
- **REQ-DEP-210** Traversal repository checkouts shall run in an ephemeral sandbox limited to repositories allowed by the integration. [T]
- **REQ-DEP-211** Traversal shall reject customer repository writes unless writes are explicitly granted. [T]
- **REQ-DEP-212** Traversal repository access shall use read-only Git operations for clone and remote references. [T]
- **REQ-DEP-213** Traversal Kubernetes access shall not be granted secrets, `pods/exec`, port forwarding, write verbs, wildcards or impersonation. [R,T]
- **REQ-DEP-214** Traversal Slack and Teams apps shall verify inbound requests (Slack signature; Microsoft-signed tokens). [T]
- **REQ-DEP-215** Traversal shall protect Workers against prompt injection. [T]
- **REQ-DEP-216** Resolve agents shall have documented prompt-injection defences (none is documented in the source set). [R]
- **REQ-DEP-217** Each Traversal agent shall use a distinct identity with least-privilege, read-only access by default. [T]

### D.11 Least privilege, write controls and operator access

- **REQ-DEP-218** Resolve integrations shall be read-only until write access is granted on the integration page. [R]
- **REQ-DEP-219** Traversal integrations shall be read-only by default; write actions require a write-scope token or change-capable MCP tool, except Slack and Teams posting. [T]
- **REQ-DEP-220** Resolve GitHub App permissions of Read-only on code and pull requests shall keep Resolve investigate-only. [R]
- **REQ-DEP-221** Traversal shall list the exact scope or role required on each integration page. [T]
- **REQ-DEP-222** Traversal BYOC operator access shall use a cross-account IAM AssumeRole scoped to the dedicated account, with temporary credentials lasting one hour. [T]
- **REQ-DEP-223** Traversal BYOC operator access shall use a Tailscale-based VPN limited to authorized personnel, with SSO and two-factor authentication. [T]
- **REQ-DEP-224** Traversal single-tenant operator access shall use SSO with a second factor, go directly to the dedicated account, and be audited. [T]
- **REQ-DEP-225** The customer shall be able to revoke Traversal's BYOC access by deleting the Traversal IAM roles or denying them with a service control policy. [T]
- **REQ-DEP-226** Traversal BYOC CloudFormation bootstrap template shall be published for review before deploy. [T]
- **REQ-DEP-227** Traversal BYOC CloudTrail shall record each session Traversal starts and each API call made. [T]
- **REQ-DEP-228** Traversal Slack app shall have no write or data-plane access into connected systems beyond posting results. [T]
- **REQ-DEP-229** Traversal Teams apps shall default to resource-specific consent; tenant-wide application permissions shall be optional. [T]
- **REQ-DEP-230** Traversal integration access shall be restricted per connection to selected users, groups and service accounts, with Workers and Chat accounts selected separately. [T]
- **REQ-DEP-231** Resolve Satellite `configOverride` shall default to `false`, so no remote configuration changes are possible unless enabled. [R]
- **REQ-DEP-232** Resolve Satellite `integrationScopes` shall disable an integration for listed teams while leaving unlisted teams enabled. [R]
- **REQ-DEP-233** The ECS template shall default `ImageTag` to `latest`, and a pinned version shall be an explicit override (for example `ImageTag=v1.2.3`). [R]

### Count

Requirements in Part D: REQ-DEP-001 through REQ-DEP-233. The brief asks for typically 60 to 200; the count is above that range because each deployment, network, redaction and sandbox behaviour is kept as its own testable line.
