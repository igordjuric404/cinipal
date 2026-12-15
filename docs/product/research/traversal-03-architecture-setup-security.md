# Traversal (AI SRE): Architecture, Setup, Security, Access and Identity

Group T3 research extract. Source: 18 pages in `/tmp/cinipal-research/groups/T3/` (docs.traversal.com, Mintlify export). Every fact carries its source file in brackets. Where a page is silent, the item is listed under "Gaps and unclear" rather than filled in. Vendor claims (throughput, certifications, "zero data retention") are marked as vendor claims.

Source files, short names used in brackets:
- `architecture__intro.md`, `architecture__single-tenant-saas.md`, `architecture__byoc.md`, `architecture__connector.md`
- `get-started__authentication.md`
- `responsible-use__security.md`, `responsible-use__data-privacy.md`
- `setup__connector.md`, `setup__connector-troubleshooting.md`
- `setup__processor.md`, `setup__processor-changelog.md`, `setup__processor-troubleshooting.md`
- `setup__privatelink.md`, `setup__redaction.md`, `setup__integration-access.md`, `setup__roles-and-groups.md`, `setup__service-accounts.md`

Every page carries the same frontmatter and a "Documentation Index" banner pointing at `https://docs.traversal.com/llms.txt`. That is site plumbing, not product content, and is not repeated below.

---

## 1. Architecture and deployment options

### 1.1 Deployment options overview

#### 1.1.1 Principles

- Traversal does not install anything on the customer's hosts, applications or production services. The optional Connector and Processor are services the customer deploys and manages [architecture__intro.md; responsible-use__security.md; responsible-use__data-privacy.md]
- Read-only by default. Traversal only reads from connected systems unless given write access, for example a token with write scope or an MCP tool that can change things. Exception: Slack and Microsoft Teams, where Traversal posts its findings [architecture__intro.md; responsible-use__security.md; responsible-use__data-privacy.md]
- Each integration page lists the exact scope or role required [responsible-use__security.md]
- Traversal publishes Helm charts for both Connector and Processor, so Kubernetes is the easiest path [architecture__intro.md]
- The Connector and Processor run in any environment: AWS, GCP, Azure, OCI or on-prem [architecture__intro.md]
- The Connector can also run as a container on any container runtime [architecture__intro.md; setup__connector.md]
- Traversal maintains a SOC 2 Type II attestation covering all deployment options [architecture__intro.md]

#### 1.1.2 Three deployment options

| Option | Summary | Source |
|---|---|---|
| SaaS (multi-tenant) | "Get going in minutes" on Traversal's cloud. Connects to observability providers over encrypted connections, whether cloud vendors or self-hosted. | [architecture__intro.md] |
| Single-tenant SaaS | Dedicated, isolated deployment fully owned, managed and operated by Traversal, in its own dedicated cloud account separate from multi-tenant SaaS. | [architecture__intro.md; architecture__single-tenant-saas.md] |
| BYOC (Bring Your Own Cloud) | Dedicated, single-tenant, fully managed deployment in the customer's own cloud account (AWS only, per the BYOC page). | [architecture__intro.md; architecture__byoc.md] |

#### 1.1.3 SaaS (multi-tenant) details

- Communication from Connector and Processor to Traversal SaaS travels over the public internet, secured with mTLS. Both sides authenticate with certificates; all traffic encrypted in transit [architecture__intro.md]
- Diagram: users, Connector and Processor reach Traversal's cloud environment in **AWS us-west-2**, which calls LLM providers and external subprocessors [architecture__intro.md]
- Feature cards (vendor claims):
  - Tenant isolation: data separated by organization, with access controls and privacy safeguards [architecture__intro.md]
  - Zero data retention: on LLM calls, under zero-data-retention agreements with LLM providers [architecture__intro.md]
  - Secure access: connect to private sources with the Connector [architecture__intro.md]
  - Minimal egress: reduce data leaving the environment with the Processor [architecture__intro.md]
  - Data redaction: customer-configured redaction and obfuscation "at the edge" [architecture__intro.md]
  - SSO sign-in: sign in through the IdP so the customer's SSO and MFA policies apply [architecture__intro.md]

#### 1.1.4 Single-tenant SaaS details

- Dedicated, isolated deployment in its own dedicated cloud account, exclusive to the organization. Owned, managed and operated by Traversal; the customer has no cloud account to provision [architecture__intro.md; architecture__single-tenant-saas.md]
- Runs in a dedicated Traversal-owned AWS account, separate from the shared account that powers multi-tenant SaaS [architecture__single-tenant-saas.md]
- Reachable at a dedicated domain, which can be a domain the customer delegates to Traversal [architecture__intro.md; architecture__single-tenant-saas.md]
- Region: "the AWS region you choose" [architecture__intro.md; architecture__single-tenant-saas.md]
- Compute: services, data stores, data pipelines, agentic workflows and applications run on dedicated cloud instances and managed cloud services, within Traversal's own AWS account(s) [architecture__single-tenant-saas.md]
- Networking default: public internet with TLS, all traffic encrypted in transit. PrivateLink is an optional add-on, on request [architecture__single-tenant-saas.md]
- AI models: frontier LLMs power the AI SRE agent; calls routed through Traversal's managed default under ZDR agreements with LLM providers [architecture__single-tenant-saas.md]
- Access control: users sign in with SSO through their IdP. No VPN or cross-account bridge for Traversal operators; operator access goes directly to Traversal's own cloud account through internal access controls. Requires SSO with second-factor authentication and is audited [architecture__single-tenant-saas.md]
- Telemetry: system telemetry and usage/billing data flow to Traversal's internal observability and usage metering, same as multi-tenant SaaS. Sent over HTTPS to authenticated endpoints [architecture__single-tenant-saas.md]
- Data security: all databases, NAS volumes and buckets dedicated to the organization. Encryption at rest **AES-256** and in transit **TLS 1.3** [architecture__single-tenant-saas.md]
- Network security: service-to-service traffic TLS-encrypted. External ingress from Connectors and Processors, including telemetry, uses **mTLS by default**. Dedicated ingress at the customer's domain [architecture__single-tenant-saas.md]
- Operations: Traversal monitors, tunes and deploys updates the same way as other options [architecture__single-tenant-saas.md]
- Intro feature cards: Dedicated environment; Dedicated resources (all compute, storage, data stores and encryption keys exclusive and never shared); Dedicated domain; Optional PrivateLink; Data redaction; Fully managed (operator access audited; no cloud account to provision) [architecture__intro.md]

#### 1.1.5 BYOC details

- Deployed fully managed and operated by Traversal inside a separate, dedicated cloud account the customer owns, for example a separate AWS account in the customer's AWS organization [architecture__byoc.md]
- Cloud: AWS only. Compute runs on cloud instances (EKS-on-EC2) and managed services [architecture__byoc.md]
- Customer's private sources are reached via the Connector, plus dedicated PrivateLink service endpoints to cross the VPC boundary [architecture__byoc.md]
- Apart from system and usage telemetry, the BYOC deployment does not talk to Traversal's SaaS. Stored data stays in the customer's cloud account. Data leaves the environment only to services the customer configures (LLM provider unless Bedrock, Slack, integrated tools) [architecture__byoc.md]
- Note on web app and auth: "Traversal's web application and authentication are currently handled by external providers outside of the BYOC deployment. We plan to offer a private option for those services." [architecture__byoc.md]
- AI models: the customer chooses at its discretion: cloud-hosted LLM providers directly, a private gateway, or fully hosted in the customer's AWS account with **Bedrock** [architecture__byoc.md]
- Intro feature cards: Dedicated environment; Dedicated resources (compute, storage, encryption keys and agentic runtime exclusive); Private networking via PrivateLink; **Private LLM routing: "Options for BYOK, LLM gateways, and private inference endpoints"** (BYOK is named only here) [architecture__intro.md]
- Telemetry: see section 1.3 (BYOC telemetry)
- Operator access: Tailscale-based VPN, limited to authorized Traversal personnel, SSO with two-factor authentication [architecture__byoc.md; architecture__intro.md]
- Diagram: BYOC environment inside the customer's AWS organization; sends system telemetry to Traversal's cloud; approved Traversal operators reach it through a Tailscale management VPN [architecture__intro.md; architecture__byoc.md]

#### 1.1.6 Connector architecture

- Pull-based, outbound-only model. The Connector initiates a persistent, bidirectional, encrypted tunnel to the **Edge Controller** in Traversal's SaaS control plane or in the customer's BYOC deployment [architecture__connector.md]
- No inbound firewall rules needed [architecture__connector.md]
- Components and where they run [architecture__connector.md]:

| Component | Runs in | Role |
|---|---|---|
| Internal services | Customer environment | Data sources and APIs queried over the private network |
| Traversal Connector | Customer environment | Initiates the outbound tunnel; executes HTTP requests against internal services |
| Edge Controller | Traversal SaaS control plane, or customer's BYOC deployment | Receives the tunnel; dispatches requests on behalf of the Traversal platform |

- Tunnel is **outbound mTLS**; the Connector authenticates with a client certificate and verifies the controller with a trusted CA certificate. The tunnel can optionally go through a PrivateLink service endpoint [architecture__connector.md]
- Requests flow platform → tunnel → Connector → internal service over HTTP/HTTPS → response back along the same path [architecture__connector.md]
- Only listening port: an internal health-check endpoint for the orchestrator's readiness checks. Does not listen for external traffic [architecture__connector.md]
- Destination control: organization administrators configure the integration destinations the Connector calls. Network controls decide which HTTP(S) destinations it can reach, including redirect targets [architecture__connector.md]
- Restricting egress: Kubernetes `NetworkPolicy` can restrict by pod, namespace or IP CIDR, only if the cluster's network plugin enforces it. **`NetworkPolicy` cannot match DNS names**; hostname rules need an FQDN-aware policy, egress gateway or firewall [architecture__connector.md]
- No data persistence: the Connector does not store, cache or log request or response data; described as "stateless, transient forwarding". (Note: redaction-covered responses are buffered in memory, see section 6.9) [architecture__connector.md; setup__redaction.md]
- Forward proxy: can connect to the Edge Controller through an HTTP CONNECT proxy [architecture__connector.md]
- Only external connection besides the tunnel: `telemetry.<deployment_name>.traversal.com` for its own OTLP metrics, traces and logs. No customer data in telemetry; only tunnel status, request latency and error rates [architecture__connector.md]

#### 1.1.7 Processor architecture (as described in setup pages)

- Telemetry ingestion and processing service. Receives telemetry, extracts and indexes structured data into the Traversal platform. **Today accepts log data only** [setup__processor.md]
- Ingest protocols: HTTP endpoints, OTLP over gRPC and HTTP, and a Splunk HEC endpoint. Plus an optional SQS adapter sidecar [setup__processor.md]
- Scales horizontally; no coordination across instances required [setup__processor.md]
- Sends what it extracts to Traversal over **mTLS** [setup__processor.md]
- Ships as a container image deployed with a Helm chart [setup__processor.md]

### 1.2 Responsibility matrix

#### 1.2.1 Combined matrix (from the overview page; the only page where values are rendered)

Columns: SaaS | Single-tenant SaaS | BYOC. Values: `Traversal`, `Shared`, `You`. Source: [architecture__intro.md].

| Component | SaaS | Single-tenant SaaS | BYOC |
|---|---|---|---|
| **Infrastructure** | | | |
| Provision the cloud account | Traversal | Traversal | You |
| Compute and storage quotas | Traversal | Traversal | Shared |
| VPC, networking, firewall | Traversal | Traversal | Traversal |
| Network egress allowlisting | Traversal | Traversal | Shared |
| **Security** | | | |
| Provisioning IAM role for Traversal | (blank) | (blank) | You |
| Revoke Traversal's infrastructure access | (blank) | (blank) | You |
| Traversal personnel access and offboarding | Traversal | Traversal | Traversal |
| Data encryption at rest and in transit | Traversal | Traversal | Traversal |
| Secrets management | Traversal | Traversal | Traversal |
| Application-level authentication and authorization | Shared | Shared | Shared |
| Revoke credentials granted to Traversal integrations | You | You | You |
| **Monitoring** | | | |
| Cloud audit logging (CloudTrail) | Traversal | Traversal | You |
| Cloud account security monitoring | Traversal | Traversal | You |
| Platform health monitoring and on-call response | Traversal | Traversal | Traversal |
| Identity provider sign-in monitoring | You | You | You |
| **Data** | | | |
| Source data sovereignty and governance | You | You | You |
| Governance on Traversal indexed data | Traversal | Traversal | Traversal |
| Platform backups and recovery | Traversal | Traversal | Traversal |
| Account-level and cross-region recovery requirements | Traversal | Traversal | You |
| **AI models** | | | |
| Choose where inference runs | Traversal | Traversal | You |
| Configure model routes and agent guardrails | Traversal | Traversal | Traversal |
| **Software** | | | |
| Deploy, maintain and operate Traversal | Traversal | Traversal | Traversal |
| Configure users, roles and data/service integrations | You | You | You |
| Use Traversal to investigate and resolve your incidents | You | You | You |
| **Billing** | | | |
| Cloud account and infrastructure costs | Traversal | Traversal | You |

The "(blank)" cells are rows the source shows as empty for SaaS and single-tenant SaaS; the source header line reads "Traversal Traversal Shared Shared You You", which appears to be a column-colour legend rather than values. [architecture__intro.md]

#### 1.2.2 Single-tenant SaaS responsibility table

Source [architecture__single-tenant-saas.md]. The Traversal/Customer cells are **empty in the export**; the page lists only the row labels:
- Infrastructure: cloud account, compute, storage and networking
- Security: data encryption at rest and in transit; Traversal personnel access and offboarding; application-level authentication and authorization; revoke credentials granted to Traversal integrations
- Monitoring: platform and cloud audit logging and security monitoring; identity provider sign-in monitoring
- Data: source data sovereignty and governance; governance on Traversal indexed data; backups and recovery
- AI models: model providers and routing, under zero-data-retention agreements
- Software: deploy, maintain and operate the deployment; configure users, roles and data/service integrations; use Traversal to investigate and resolve incidents

#### 1.2.3 BYOC responsibility table

Source [architecture__byoc.md]. Row labels only; the Traversal/Customer cells are **empty in the export**, so ownership for this page cannot be read from it. Rows:
- Infrastructure: provision and initialize a dedicated cloud account; management of compute and storage quotas
- Networking: VPC and networking infrastructure in the BYOC account; PrivateLink / VPC Service Endpoints; AWS service connectivity (egress allowlisting or VPC endpoints); firewall rules in the BYOC account
- Security: provisioning IAM role; revoke Traversal's access to the account; data encryption at rest and in transit; secrets management; application-level authentication and authorization
- Monitoring: AWS account audit logging (CloudTrail) and security monitoring; platform health monitoring and on-call response
- Data: source data sovereignty and governance; governance on Traversal indexed data; platform backups and recovery; account-level and cross-region recovery requirements
- AI models: choose where inference runs (LLM providers, private gateway or Bedrock); enable Amazon Bedrock model access and quotas, if used; configure model routes and agent guardrails
- Software: deploy the BYOC environment; maintain and operate it; **deploy and operate the Connector and Processor**; monitor and operate for availability; configure users, roles and data/service integrations; use the environment to investigate and resolve incidents
- Billing: cloud account and infrastructure costs; licensing costs of Traversal; metering-based invoices for usage

Note: the intro table gives "VPC, networking, firewall = Traversal" for BYOC, while the BYOC page's networking rows are unassigned in the export. Only the intro values are readable. [architecture__intro.md; architecture__byoc.md]

### 1.3 BYOC details

#### 1.3.1 Network: VPC and subnets

- Entire BYOC environment in a dedicated VPC, infrastructure across multiple availability zones, in private subnets [architecture__byoc.md]
- Requires a dedicated **`/20`** block for the VPC (the page calls it a "Class A CIDR block", which is a terminology mismatch; the size stated is /20) [architecture__byoc.md]
- At least **three `/22`** private subnets, one per distinct availability zone [architecture__byoc.md]
- Public subnets, when used, are **`/24`** and fit within the remaining `/22` [architecture__byoc.md]

#### 1.3.2 Network: ingress (must be allowed through PrivateLink service endpoints)

- No inbound connections from the public internet by default. Access routed through the customer's private network [architecture__byoc.md]
- Required inbound:
  - From users to Traversal's web application and API
  - From the Connector to the Edge Controller in the BYOC deployment
  - If deployed, from the Processor to the BYOC deployment's data ingest endpoint [architecture__byoc.md]
- If using the Slack integration: inbound webhooks from Slack to the Traversal API in BYOC must be allowed, typically `https://slack.<customer>.traversal.com` [architecture__byoc.md]

#### 1.3.3 Network: egress (must be allowed)

| Destination | Purpose | Source |
|---|---|---|
| `login.traversal.com`, `*.auth0.com` | Authentication | [architecture__byoc.md] |
| `telemetry.traversal.com` | Usage telemetry; and system telemetry unless kept in-environment | [architecture__byoc.md] |
| `*.rudderstack.com` | User telemetry | [architecture__byoc.md] |
| `*.pagerduty.com` | Monitoring and alerting | [architecture__byoc.md] |
| `api.sendgrid.com` | Transactional email | [architecture__byoc.md] |
| `*.tailscale.com` | Operational VPN (required for upgrades, maintenance, support) | [architecture__byoc.md] |
| `*.okta.com` | Authentication of Traversal operators with Traversal's IdP | [architecture__byoc.md] |
| `*.letsencrypt.org` | SSL/TLS certificate issuance | [architecture__byoc.md] |
| `*.github.com`, `*.githubusercontent.com` | Pulling platform repos (deploy and upgrades) | [architecture__byoc.md] |
| `*.ghcr.io`, `*.docker.io`, `*.cloudflare.docker.com` | Third-party Docker images and Docker Hub layers | [architecture__byoc.md] |
| `*.pypi.org`, `files.pythonhosted.org` | Python dependencies | [architecture__byoc.md] |
| `*.slack.com` | Traversal Slack app (if configured) | [architecture__byoc.md] |
| `api.anthropic.com` and/or `api.openai.com` | LLM providers, if not using Bedrock | [architecture__byoc.md] |

- AWS service APIs (EKS, EC2, S3, ECR, STS, Bedrock if used): either allow outbound HTTPS to `*.amazonaws.com` and `*.api.aws`, or provision VPC endpoints for the required services [architecture__byoc.md]
- End-user reachability required: `<customer>.traversal.com` and `api.<customer>.traversal.com`; `login.traversal.com` and `*.auth0.com`; `*.rudderstack.com` [architecture__byoc.md]
- Tailscale and Okta domains listed above are for Traversal operators' access, not the customer's users [architecture__byoc.md]

#### 1.3.4 Telemetry (BYOC)

- Two categories leave the BYOC deployment [architecture__byoc.md]:
  - **System telemetry**: metrics, logs and traces about the deployment; used to monitor and support it
  - **Usage telemetry**: used for product analytics, customer success and billing
- System telemetry default: sent to Traversal's centralized observability outside the environment. Some attributes can be redacted or filtered before leaving [architecture__byoc.md]
- Opt-out option: keep system telemetry and monitoring entirely in the environment. Alerts derived from that telemetry must still egress to **PagerDuty** [architecture__byoc.md]
- Usage telemetry always collected, regardless of system telemetry setting [architecture__byoc.md]:
  - Client-side user analytics (events from web app interactions)
  - Server-side user analytics (user events and feedback signals such as thumbs up/down)
  - Usage data (investigations initiated, follow-ups initiated, activity of Traversal workers)
- "Usage telemetry never contains customer data." The list "may change at any time" [architecture__byoc.md]
- Telemetry sent over HTTPS to authenticated endpoints [architecture__byoc.md]

#### 1.3.5 Access and key lifecycle (BYOC)

- Deployment and operational access is through a **cross-account IAM AssumeRole** scoped to the dedicated account [architecture__byoc.md]
- Operator access through a Tailscale-based VPN, limited to authorized Traversal personnel; SSO with two-factor authentication [architecture__byoc.md]
- Traversal's roles in the account use temporary AWS credentials that expire after **one hour** [architecture__byoc.md]
- Trust and permission policies are reviewable in the Traversal BYOC AWS CloudFormation template (`https://templates.traversal.com/traversal-deploy-bootstrap.yaml`) before deploy [architecture__byoc.md]
- CloudTrail in the customer's account records each session Traversal starts and API calls. Customer runs CloudTrail and security tooling (page names GuardDuty, Security Hub, AWS Config as examples) [architecture__byoc.md]
- Revocation: delete Traversal's IAM roles in the account, or deny them with a service control policy. **Deleting the CloudFormation stacks leaves the roles in place**, so delete the roles directly. Without access, Traversal cannot upgrade, support or recover the deployment [architecture__byoc.md]

#### 1.3.6 Data security (BYOC)

- All data stored in databases, NAS volumes and buckets remains in the dedicated AWS account [architecture__byoc.md]
- Encryption: provider encryption; AES-256 at rest, TLS 1.3 in transit [architecture__byoc.md]

#### 1.3.7 BYOC deployment process (ordered)

Traversal deploy steps [architecture__byoc.md]:
1. Provision a new, dedicated AWS account attached to the organization, for Traversal
2. Deploy the Traversal BYOC CloudFormation template into the account. This initializes a provisioning IAM role used by Traversal
3. Provide the AWS account ID and IAM role ARN from the stack outputs to Traversal
4. Traversal deploys its platform and provides an access endpoint, typically `https://<customer>.traversal.com`

Customer steps after the initial deployment [architecture__byoc.md]:
1. Deploy the Connector for access to private telemetry and data sources
2. Work with Forward Deployed Engineers to establish PrivateLink endpoints between the environment and the BYOC deployment

Operations: Traversal monitors, tunes and deploys updates to BYOC the same way as SaaS [architecture__byoc.md]

### 1.4 Single-tenant SaaS: connectivity summary

- Default: same as multi-tenant SaaS (TLS over internet, mTLS for Connector and Processor ingress) [architecture__intro.md; architecture__single-tenant-saas.md]
- Optional PrivateLink on request [architecture__single-tenant-saas.md; setup__privatelink.md]

---

## 2. Setup: Connector

Source: [setup__connector.md] unless noted.

### 2.1 Prerequisites

- Organization admin access in the web app [setup__connector.md]
- Kubernetes cluster with **Helm 3.14 or later**, or a host with Docker or another container runtime [setup__connector.md]
- `openssl` **1.1.1 or newer** (for `-addext`) on the machine that generates the key [setup__connector.md]
- Outbound from the Connector to the Edge Controller and to the telemetry endpoint, both on **port 443**. For IP allowlisting see section 5 [setup__connector.md]
- The Helm command creates the `traversal` namespace (`--create-namespace`) [setup__connector.md]

### 2.2 Setup in the web app (three steps)

Navigation: profile (bottom of left nav) → **Settings** → **Infrastructure** → **Connectors** → **Add connector** [setup__connector.md]

1. **Enter the details**: name and description. The app assigns a connector ID (UUID), shown as `<id>` [setup__connector.md]
2. **Generate the key and certificate**:
   - The private key and CSR are generated on the customer's machine, so the key never leaves the environment [setup__connector.md]
   - Commands:

```bash
openssl ecparam -name prime256v1 -genkey -noout -out traversal-connector-<id>.key

openssl req -new -key traversal-connector-<id>.key -out traversal-connector-<id>.csr \
  -subj "/" \
  -addext "subjectAltName=URI:spiffe://traversal.com/tenant/<org_id>/<org_name>"
```

   - SAN is a SPIFFE URI that identifies the organization; the control plane uses it to identify the sender of every request [setup__connector.md]
   - Check: `openssl req -in traversal-connector-<id>.csr -noout -text | grep -A1 "Subject Alternative Name"` [setup__connector.md]
   - Upload the `.csr` only. Do not upload or share the `.key`. The app signs it and returns `client.crt` and the CA chain [setup__connector.md]
   - **CSR rules enforced by the app** [setup__connector.md]:

| Rule |
|---|
| PEM format, 64 KiB or smaller |
| NIST P-256 (`prime256v1`) EC key; RSA rejected |
| SHA-256, SHA-384 or SHA-512 signature |
| Empty subject (`-subj "/"`) |
| Exactly one extension: a single SAN URI matching the one the app shows |

   - Certificates valid **one year**. A connector can have **up to two active certificates** at a time [setup__connector.md]
3. **Deploy**: download `client.crt`; the app generates the install command with the chart or image version pinned. Status shown: **Waiting for connection**, **Offline** or **Online**. Ready when **Online** [setup__connector.md]

- If Traversal provided a pre-built values file, follow its instructions instead [setup__connector.md]

### 2.3 Install: Helm (Kubernetes, recommended)

- Chart: public OCI artifact `oci://registry-1.docker.io/traversalext/traversal-connector-charts` [setup__connector.md]
- Inspect/vendor: `helm pull oci://registry-1.docker.io/traversalext/traversal-connector-charts --version <version> --untar`. The chart `values.yaml` documents every field [setup__connector.md]
- Image: `traversalext/traversal-connector` on Docker Hub, **public**; multi-platform `linux/amd64` and `linux/arm64` [setup__connector.md]
- Source: GitHub `InteractionLabs/traversal-connector` (open source) [setup__connector.md]
- Override `image.repository` and `image.pullSecrets` to use a mirror or private registry [setup__connector.md]
- No Docker Hub token or values file needed [setup__connector.md]

Command form (values in angle brackets come from the app's generated command) [setup__connector.md]:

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

- Chart **0.10 and later** requires the `pipes.*` trust values [setup__connector.md]
- Chart **0.10.3 and later** mounts cert and key from a Kubernetes Secret as files; needs connector image **0.10.3 or later**; if `image.tag` is overridden it must match the version the app shows [setup__connector.md]
- `podSecurityContext.fsGroup` must stay set; chart default **`65532`** [setup__connector.md]
- GitOps (Argo CD, Flux) and internal Helm registry mirrors are supported [setup__connector.md]
- Pod connects within a few seconds; readiness probe gates traffic until connected [setup__connector.md]

### 2.4 Install: Docker (any container runtime)

Command form [setup__connector.md]:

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

- Version 0.10+ requires the `TRAVERSAL_CAPABILITY_*` variables [setup__connector.md]
- Run from the directory holding `client.crt` and the key. Missing file → `docker run` fails with `bind source path does not exist` [setup__connector.md]
- `--user` maps the container user to the host user so it can read the key. Breaks on rootless Docker and Podman [setup__connector.md]
  - Podman (also aliased as `docker`): add `--userns=keep-id` [setup__connector.md]
  - Podman on SELinux host (Fedora, RHEL): add `,relabel=private` to both `--mount` options (Podman only) [setup__connector.md]
  - Rootless Docker: replace `--user` with `--user 0:0` [setup__connector.md]
- Health endpoints `/healthz` and `/readyz` on `HTTP_PORT` (default `8080`) [setup__connector.md]
- Note: the sample command publishes `8080:8080` to the host, which exposes the health port on the host network interface [setup__connector.md] (the security page says the only listening port is the internal health endpoint [architecture__connector.md])
- Connector reads files at startup; restart after replacing them [setup__connector.md]

### 2.5 Configuration reference (Connector)

#### 2.5.1 Required settings

| Helm value | Env var | Description | Source |
|---|---|---|---|
| `envName` | `ENV_NAME` | Short label for the environment (e.g. `acme-prod`). Tags metrics, logs, traces | [setup__connector.md] |
| `connectorID` | `TRAVERSAL_CONNECTOR_ID` | Connector UUID. **Must be lower-case UUID**; sent on every request as `X-Traversal-Connector-ID` header | [setup__connector.md] |
| `controllerURL` | `TRAVERSAL_CONTROLLER_URL` | `https://edge.<base-domain>`, no extra path | [setup__connector.md] |
| `controllerTLS.certPEM` and `controllerTLS.keyPEM` | `TLS_DIR` | Client cert and key. From chart 0.10.3, stored in a Secret mounted at `/etc/traversal-tls/controller`. `TLS_DIR` holds `tls.crt` and `tls.key`. Leaf cert first, then intermediates | [setup__connector.md] |
| `controllerTLS.existingSecret` | n/a | Alternative: Secret with `tls.crt`, `tls.key`, optional `ca.crt`. Chart fails to render if neither form is set | [setup__connector.md] |
| `pipes.trustedRoots.current` (or `pipes.capabilityKeys`), `pipes.capabilityIssuer` | `TRAVERSAL_CAPABILITY_ROOTS` (or `TRAVERSAL_CAPABILITY_KEYS`), `TRAVERSAL_CAPABILITY_ISSUER` | Capability trust values; required from chart/image **0.10** | [setup__connector.md] |
| `otel.metricsEndpoint`, `otel.tracesEndpoint`, `otel.logsEndpoint` | `OTEL_EXPORTER_OTLP_METRICS_ENDPOINT`, `..._TRACES_ENDPOINT`, `..._LOGS_ENDPOINT` | OTLP endpoints for the Connector's own telemetry. Required unless telemetry disabled | [setup__connector.md] |

#### 2.5.2 Optional settings

| Helm value | Env var | Default | Description | Source |
|---|---|---|---|---|
| `replicaCount` | n/a | `5` | Replicas | [setup__connector.md] |
| n/a | `ENV_LEVEL` | `production` | `production` or `development`. Switches log format (text/JSON) and dev/release mode. In `development`, telemetry and `https://` requirements relaxed. Does **not** change log verbosity | [setup__connector.md] |
| `proxyURL` | `EGRESS_PROXY_URL` | none | HTTP forward proxy to the control plane. Must start `http://`. Must not intercept TLS (uses CONNECT) | [setup__connector.md] |
| `controllerTLS.caPEM` | `ca.crt` in `TLS_DIR` | system trust | CA for control plane if private CA | [setup__connector.md] |
| n/a | `HTTP_PORT` | `8080` | Health-check port | [setup__connector.md] |
| n/a | `REQUEST_TIMEOUT` | `60s` | Per-request timeout | [setup__connector.md] |
| `maxRequestBodySizeMB` | `MAX_REQUEST_BODY_SIZE_MB` | `32` | Max request body the Connector sends upstream (MB) | [setup__connector.md] |
| `maxResponseBodySizeMB` | `MAX_RESPONSE_BODY_SIZE_MB` | `32` | Max upstream response (MB). Applies only to responses from hosts covered by a redaction rule (buffered) | [setup__connector.md] |
| `maxDecodedResponseBodySizeMB` | `MAX_DECODED_RESPONSE_BODY_SIZE_MB` | `256` | Max response after decompression. Same scope | [setup__connector.md] |
| `terminationGracePeriodSeconds` | `TRAVERSAL_TERMINATION_GRACE_PERIOD_SECONDS` | `45` | Whole seconds, **16 to 86400**. Drain = value minus 15 s | [setup__connector.md] |
| n/a | `TRAVERSAL_PIPES_DRAIN_GRACE` | `30s` | Sets drain time directly; can only shorten the grace-period drain. Shorter wins if both set | [setup__connector.md] |
| `podDisruptionBudget.enabled` | n/a | `true` | `false` renders no PDB | [setup__connector.md] |
| `podDisruptionBudget.maxUnavailable` | n/a | `25%` | Rounded up, so at least one replica can always be evicted. Use `minAvailable` instead to set a minimum | [setup__connector.md] |
| `topologySpreadConstraints` | n/a | none | Passed to pod spec | [setup__connector.md] |

- Connector refuses a covered response that exceeds a limit instead of forwarding it [setup__connector.md]
- **Removed since 0.10.0 (no effect)**: `MAX_TUNNELS_ALLOWED`, `MAX_CONCURRENT_REQUESTS`, `RECONNECT_INTERVAL`, `MAX_BACKOFF_DELAY`, `TLS_SERVER_NAME`. Replaced by `TRAVERSAL_TUNNELS_COUNT` (default **2**, max **8**), `TRAVERSAL_PIPES_MAX` (default **200**), `TRAVERSAL_PIPES_MAX_STREAMS` (default **100**) [setup__connector.md]

#### 2.5.3 Upstream TLS (for internal services)

| Helm value | Env var | Default | Description | Source |
|---|---|---|---|---|
| `upstreamTLS.caPEM` | `UPSTREAM_TLS_CA_BASE64` | system trust | PEM CA, base64-encoded for the variable. From chart 0.10.3, mounted as a file with `UPSTREAM_TLS_CA_FILE` set | [setup__connector.md] |
| `upstreamTLS.existingSecret` | n/a | none | Secret with key `ca.crt`. Pod won't start until it exists | [setup__connector.md] |
| `upstreamTLS.caFile` | `UPSTREAM_TLS_CA_FILE` | none | Path inside container. Mutually exclusive with base64 variable | [setup__connector.md] |
| n/a | `UPSTREAM_TLS_VERIFY` | `true` | Verify upstream TLS certs | [setup__connector.md] |

- The supplied CA is added to system trust roots [setup__connector.md]

### 2.6 Telemetry (Connector)

- Connector reports its own metrics, traces and logs to Traversal over OTLP. Logs also always go to stdout [setup__connector.md]
- Endpoints must be `https://` with a host. Plain `http://` only for loopback (the Helm forwarder uses this). The Connector **exits at startup** if an endpoint is unset or invalid, unless telemetry is disabled or `ENV_LEVEL=development` [setup__connector.md]

| Env var | Default | Description | Source |
|---|---|---|---|
| `OTEL_SERVICE_NAME` | `traversal-connector` | Service name on all signals | [setup__connector.md] |
| `OTEL_EXPORTER_OTLP_PROTOCOL` | empty (chart default `http/json`) | `grpc` or `http/protobuf` = gRPC; `http/json` or empty = HTTP. gRPC endpoints `https://host:port`; HTTP endpoints include the signal path | [setup__connector.md] |

- Helm key: `otel.protocol`. **Chart 0.11.0+ defaults to `http/json`** (HTTPS on 443). Earlier charts defaulted to `grpc` on port **4317** [setup__connector.md]
- Chart fails to render if an endpoint has no path and protocol is not gRPC [setup__connector.md]
- **Helm forwarder (sidecar)**: default on in Kubernetes. Buffers telemetry and retries; authenticates with the `controllerTLS` identity; no own credentials. No forwarder outside Kubernetes [setup__connector.md]

| Helm value | Default | Description | Source |
|---|---|---|---|
| `otel.sidecar.enabled` | `true` | Runs forwarder; `false` exports directly | [setup__connector.md] |
| `otel.sidecar.image` | `traversalext/alloy` | Override `repository` for a mirror | [setup__connector.md] |
| `otel.sidecar.resources` | 50m CPU; 128–256Mi memory | Requests and limits | [setup__connector.md] |

- **Disable telemetry**: `disableTelemetry: true` (Helm) or `TRAVERSAL_DISABLE_TELEMETRY=true` (env, default `false`). Drops endpoints and removes forwarder. Warning: "highly discouraged"; Traversal's only view into the Connector; support is limited without it [setup__connector.md]
- Health status "no data" causes: forwarder enabled but not running; telemetry cannot reach Traversal [setup__connector-troubleshooting.md]

### 2.7 Redaction (Connector install side)

- Set `redaction.enabled` and supply the rules in exactly one of three forms [setup__connector.md]:
  - Inline: `redaction.rulesContent` (chart creates and manages the ConfigMap)
  - Managed ConfigMap: `redaction.existingConfigMap`
  - Managed Secret (chart 0.9+): `redaction.existingSecret`
- With `existingConfigMap` or `existingSecret`, the key must be **`redaction-rules.toml`**; mounted at `/etc/traversal/redaction-rules.toml` [setup__connector.md]
- `redaction.reloadInterval` default **`10s`** [setup__connector.md]
- Docker: `REDACTION_RULES_FILE=/etc/traversal/redaction-rules.toml` with a read-only bind mount; `REDACTION_RELOAD_INTERVAL` default `10s` [setup__connector.md]
- Rule format and behavior: see section 6 [setup__redaction.md]

### 2.8 Network controls (Connector)

- Restrict egress with the environment's network controls. See section 5 for the destinations [setup__connector.md]
- Kubernetes: `NetworkPolicy` for pod/namespace/CIDR rules if the plugin enforces; hostname rules need the network plugin's policy or firewall [setup__connector.md]
- AWS EC2 with IMDS enabled: require **IMDSv2** and set the response hop limit to **`1`**. The Connector does not depend on AWS or IMDS [setup__connector.md]

### 2.9 Shutdown and evictions (Connector)

- On stop (node drain, eviction, rollout): stops accepting new pipes; tells clients on each open pipe to stop sending; Traversal routes the next request to another replica. Closes idle pipes at once; waits only for in-flight requests. An idle Connector stops immediately. Requests still running when the drain ends are cut [setup__connector.md]
- Drain = `terminationGracePeriodSeconds` − 15. Default 45 gives 30 s drain. Example: 135 gives 2 min [setup__connector.md]
- Kubernetes 1.29+: telemetry forwarder runs as a native sidecar, keeps running until the Connector exits [setup__connector.md]
- PDB: default 25% max unavailable, rounded up. With 5 replicas, 2 can be down; with 1–3 replicas, 1 can be down. Kubernetes **1.27+**: `podDisruptionBudget.unhealthyPodEvictionPolicy` defaults to `AlwaysAllow`. **Upgrading to chart 0.12.0 or later rolls the pods and applies these defaults** [setup__connector.md]
- Docker/other runtime: stop timeout at least **16 s** (`docker run --stop-timeout`, default 10) and `TRAVERSAL_TERMINATION_GRACE_PERIOD_SECONDS` set to the same. Connector refuses to start if the variable is below 16. Without it, drain is 30 s and the runtime may kill it first [setup__connector.md]

### 2.10 Release verification (Connector)

- Images signed with **Cosign**. Public key downloaded from `https://raw.githubusercontent.com/InteractionLabs/traversal-connector/${VERSION}/cosign.pub` [setup__connector.md]
- Verify: `docker buildx imagetools inspect "${IMAGE}:${VERSION}"` to get the digest; `cosign verify --key cosign.pub "${IMAGE}@${DIGEST}"` [setup__connector.md]
- Chart checksum: `traversal-connector-charts-<version>.tgz` and `.sha256` from GitHub releases; `sha256sum --check` (macOS: `shasum -a 256 --check`) [setup__connector.md]
- Images include platform-specific SPDX SBOM and build provenance attestations; inspect via `docker buildx imagetools inspect ... --format '{{ json .SBOM }}'` and `.Provenance` [setup__connector.md]

### 2.11 Connector troubleshooting

Source [setup__connector-troubleshooting.md]. Health page: profile → **Settings** → **Infrastructure** → **Connectors** → open connector → info icon next to status → **Connector health**.

#### 2.11.1 Status and metrics

| Status or metric | Meaning |
|---|---|
| **Online** | Connected and working |
| **Waiting for connection** | Never connected. Normal right after deploy; persistent means something blocks the first connection |
| **Offline** | Connected before, has since dropped |
| **Active tunnels** | Live connections; `0` means not connected |
| **Requests (last hour)**, **% successful** | Traffic volume and success share |

- "Online doesn't mean healthy": can show Online while success rate falls (it reaches Traversal but not something on the customer side)
- Several integrations on one connector failing together points at the connector

#### 2.11.2 Common issues

| Symptom | Causes and fixes |
|---|---|
| Sudden failures, `NO_ACTIVE_TUNNEL` or 503 across integrations | `NO_ACTIVE_TUNNEL` = edge controller has no active tunnel for the connector, doesn't say why. Check Offline status and pods. Run more than one replica; keep the connector on latest version; contact Traversal if healthy but errors continue |
| Stuck on Waiting for connection | Outbound blocked (HTTPS/mTLS to controller on 443; telemetry on 443; OTLP/gRPC telemetry on 4317 for those configured that way). Proxy/DNS/firewall/PrivateLink route not set up (`proxyURL` / `EGRESS_PROXY_URL`, must start `http://`, must not intercept TLS). Wrong `controllerURL` (no extra path). Connector ID wrong or truncated |
| Changed to Offline after working | Certificate expired (one-year validity; regenerate key and CSR in app, redeploy). Changed cert but pods kept old one (restart pods). Deploy or GitOps sync pruned something. Network/firewall change |
| Online but one integration keeps failing | Certificate error from an internal system: add CA via `upstreamTLS.caPEM` / `upstreamTLS.existingSecret` (Helm) or `UPSTREAM_TLS_CA_BASE64` / `UPSTREAM_TLS_CA_FILE` (Docker). A redaction rule covers the host and the response is refused (see the refusal list in section 6.9). Raise `MAX_RESPONSE_BODY_SIZE_MB` / `MAX_DECODED_RESPONSE_BODY_SIZE_MB`, or narrow the rule's `hosts`. Update the connector after an upgrade break |
| Health status shows no data | Helm forwarder enabled but not running (check pod, or `otel.sidecar.enabled=false`). Telemetry cannot reach Traversal (check OTLP settings, mTLS, proxy route) |
| Helm install or upgrade fails | Lists the render errors below |
| Pod stuck in `ContainerCreating` | `FailedMount` event naming the upstream CA Secret: `upstreamTLS.existingSecret` Secret does not exist or lacks key `ca.crt`. Create it or fix the name |
| Won't start, or keeps restarting | Cert or key missing or malformed; cert/key unreadable (log names file in `TLS_DIR`; check `existingSecret` keys `tls.crt` and `tls.key` and `fsGroup`); controller URL or connector ID missing; capability trust values missing (chart/image 0.10+); telemetry endpoints unset or not `https://`; redaction rules file invalid or unreadable (**connector refuses to run unredacted**); wrong CPU architecture; registry cannot pull image (set `image.pullSecrets` or mirror; pin a digest if policy requires) |

#### 2.11.3 Helm render error messages (chart 0.10.3+ / 0.11.0+ / 0.12.0+)

| Error text | Cause and fix |
|---|---|
| `image.tag ... is older than this chart supports` | Chart 0.10.3+ needs connector image 0.10.3+. Set `image.tag` to the app's version or remove override |
| `podSecurityContext.fsGroup is required` | Chart 0.10.3+ needs `fsGroup` (default `65532`) |
| `otel.<signal>Endpoint needs a path` | Chart 0.11.0+ sends OTLP/HTTP by default; gRPC-form endpoints (`https://<host>:4317`) need path form, or `--set-string otel.protocol=grpc` |
| `terminationGracePeriodSeconds must be at least 16`, `must be at most 86400`, or `must be a whole number of seconds, 16 to 86400` | Chart 0.12.0+ validates the value. Default 45 |

- Support contact: `support@traversal.com`; include connector name and ID, health status, image digest and chart version [setup__connector-troubleshooting.md]

---

## 3. Setup: Processor

Source: [setup__processor.md] unless noted. Navigation: profile → **Settings** → **Infrastructure** → **Processors** → **Add processor**. If **Processors** is not visible, contact a Traversal representative [setup__processor.md].

### 3.1 Prerequisites

- Kubernetes cluster and Helm **3.14 or later** [setup__processor.md]
- An **existing `traversal` namespace**. The install command does **not** create it; run `kubectl create namespace traversal` [setup__processor.md]
- `openssl` for the key and CSR [setup__processor.md]
- **Organization admin** role in Traversal [setup__processor.md]
- Outbound from cluster to Traversal endpoints, and access to the registries below. Image pull access must be set up before deploy [setup__processor.md]

### 3.2 Container images and registries

- Processor image: `traversalext/traversal-processor` on Docker Hub. **Private** [setup__processor.md]
- Chart: `oci://registry-1.docker.io/traversalext/traversal-processor-charts`: **public** [setup__processor.md]
- Telemetry forwarder image `traversalext/alloy`: public [setup__processor.md]
- SQS adapter image `traversalext/traversal-processor-sqs-adapter`: private [setup__processor.md]
- Processor image is multi-platform `linux/amd64` and `linux/arm64` [setup__processor.md]
- Pull secret: `kubernetes.io/dockerconfigjson` Secret in the release namespace, referenced as `image.pullSecrets: [{name: <pull-secret>}]`. Attaches to the pod, covering the processor, forwarder and SQS adapter [setup__processor.md]
- Internal mirror: `image.repository` and `image.pullSecrets` [setup__processor.md]

### 3.3 Setup in the web app (four steps plus deploy)

1. **Details**: name; the app shows the Processor ID, which the install command sets as `traversalProcessor.dynamicConfig.deploymentId` [setup__processor.md]
2. **Certificate**: generate key and CSR:

```bash
openssl ecparam -name prime256v1 -genkey -noout -out <key-file>
openssl req -new -key <key-file> -out <csr-file> -subj "/" \
  -addext "subjectAltName=URI:spiffe://traversal.com/tenant/<org-id>/<org-name>"
```

   - Same CSR rules as the Connector: NIST P-256, empty subject, exactly one SAN URI [setup__processor.md]
   - Upload the `.csr`; save the returned certificate next to the `.key` [setup__processor.md]
3. **Size**: `normal` or `large`; the app recommends one [setup__processor.md]
4. **Deploy**: run the `helm install` command from the directory holding the cert and key. The app then shows **Online** or **Offline** and lets you re-check [setup__processor.md]

### 3.4 Install and upgrade

Command form [setup__processor.md]:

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

- Upgrade command from the app uses `helm upgrade` with **`--reset-then-reuse-values`**: starts from the new chart's defaults (including image versions), then re-applies the user's values [setup__processor.md]
- Earlier app upgrade commands used `--reuse-values`, which keeps the first-installed chart's image defaults. Check pod images with `kubectl -n traversal get deployment processor-<processor-id> -o jsonpath='...'` and rerun the current upgrade command if older than the changelog defaults [setup__processor.md]
- Replacing the certificate also moves the processor to the chart version in the command [setup__processor.md]
- Pull the chart and read `values.yaml` for all fields; required fields marked there [setup__processor.md]
- GitOps (Argo CD, Flux) and internal Helm mirror supported [setup__processor.md]
- Health endpoint `/health` on `healthPort` (default **3001**) [setup__processor.md]
- If Traversal gave a values file: `-f <your-values-file>.yaml` replaces the `--set` flags; required values still apply [setup__processor.md]

### 3.5 Ports and connectivity

Default backend ports on the chart's Service. An ingress or LB can expose other external ports (e.g. 443) [setup__processor.md]

| Default port | Protocol and purpose | Endpoint |
|---|---|---|
| `3000` | Native HTTP ingest. Also serves Splunk HEC | `POST /batches/ndjson` (NDJSON logs); `GET /ping` (connectivity) |
| `3001` | Dedicated plain-HTTP health server (`healthPort`) | `GET /health` |
| `4317` | OTLP over gRPC (HTTP/2) | `opentelemetry.proto.collector.logs.v1.LogsService/Export` |
| `4318` | OTLP over HTTP | `POST /v1/logs` |

- Port 3000 is HTTP only, not gRPC or WebSocket [setup__processor.md]
- Processor TLS enables HTTPS on both HTTP ingest ports (3000 and 4318). Health server stays plain HTTP. The gRPC listener stays plaintext HTTP/2 [setup__processor.md]
- The chart creates a **`ClusterIP`** Service by default and **no Ingress**. Senders in-cluster use the Service directly [setup__processor.md]
- Ingress requirements [setup__processor.md]:

| Backend | Requirement |
|---|---|
| Native HTTP or OTLP HTTP | HTTP-capable ingress; preserve paths and POST bodies. HTTP to backend when TLS off, HTTPS when on |
| OTLP gRPC | gRPC/HTTP2-capable ingress, or L4/TCP LB. Backend is plaintext HTTP/2; terminate TLS upstream if required. A TCP passthrough LB does not add TLS |
| Health server | Keep internal; HTTP even when TLS enabled |

- "The processor relies on network controls to restrict ingestion" [setup__processor.md]

**Connectivity test commands** [setup__processor.md]:
- `curl --fail-with-body -i "http://${PROCESSOR_HOST}:3000/ping"`; `:3001/health`; `:4318/v1/logs` with body `{"resourceLogs":[]}`
- Expected: HTTP 200. `/ping` returns `{"service":"traversal-processor"}`; `/health` returns `{"status":"healthy","service":"traversal-processor"}`
- gRPC test with grpcurl: `grpcurl -plaintext -import-path "${OTEL_PROTO_DIR}" -proto opentelemetry/proto/collector/logs/v1/logs_service.proto -d '{"resourceLogs":[]}' "${PROCESSOR_HOST}:4317" opentelemetry.proto.collector.logs.v1.LogsService/Export`
- `OTEL_PROTO_VERSION` defaults to **`v1.7.0`**. Server reflection is **not** enabled, so `grpcurl list` does not work
- TLS-enabled: `https://` URLs, add `--cacert` for private CA. gRPC direct connections still use `-plaintext`
- These requests send no log records; they check reachability and protocol only and do not verify processing or delivery to Traversal [setup__processor.md]

### 3.6 Required values

Most keys sit under `traversalProcessor`. Top-level exceptions: `replicaCount`, `image.*`, `resources`, `service`, `healthPort`, probes, scheduling, `pdb`, `extraEnv`, `extraEnvFrom`, `extraVolumes`, `extraVolumeMounts`, `envFiles` [setup__processor.md]

| Key | What it is | Source |
|---|---|---|
| `traversalProcessor.account.id` | Organization ID (UUID); associates ingested logs with the org | [setup__processor.md] |
| `traversalProcessor.baseDomain` | Base domain, e.g. `traversal.com`. Chart derives ingest, configuration and telemetry URLs. Required unless `traversalProcessor.traversalIngestion.endpoint` is set. Domain only: no scheme, port, path or `ingest.` prefix (rejected) | [setup__processor.md] |
| `traversalProcessor.dynamicConfig.deploymentId` | Processor ID from the app. "Required in practice". Without it: no config fetch, no redaction, no dynamic fields, shows **Offline** | [setup__processor.md; setup__processor-troubleshooting.md] |
| `traversalProcessor.mtls.*` | Client cert and key the processor presents to Traversal. "Required in practice" (forwarder on by default; chart fails to render without an mTLS source) | [setup__processor.md] |

**mTLS sources** (exactly one) [setup__processor.md]:

| Option | Keys |
|---|---|
| Inline PEM | `traversalProcessor.mtls.certPEM` and `keyPEM` (use `--set-file`; chart base64-encodes and renders a Secret) |
| Inline base64 | `traversalProcessor.mtls.certBase64` and `keyBase64` |
| Existing Secret | `traversalProcessor.mtls.existingSecret`: Secret with keys `cert.pem` and `key.pem` (cert-manager writes `tls.crt`/`tls.key`; copy them) |
| Files | `traversalProcessor.mtls.certFile` and `keyFile`: PEM paths already in container; mount via `extraVolumes`/`extraVolumeMounts`, CSI or init container. Forwarder must also mount them or render fails |

- Inline PEM, inline base64 and `existingSecret`: mounted read-only in processor and forwarder; private key never placed in env. Forwarder reads files from chart 0.10.0 on (earlier charts passed as env vars) [setup__processor.md]
- A base64 field containing PEM, or a PEM field containing base64, fails the install with an error naming the correct field [setup__processor.md]
- Unrecognized keys directly under `traversalProcessor` produce an advisory note from chart 0.7.0; nested typos are not checked [setup__processor.md]

### 3.7 Optional configuration: endpoints

| Endpoint | Resolves to (from `baseDomain`) | Source |
|---|---|---|
| Ingest | `https://ingest.<baseDomain>/v2/datums` | [setup__processor.md] |
| Configuration | `https://ingest.<baseDomain>:8443/v1/config` (derived only when both `baseDomain` and `dynamicConfig.deploymentId` set) | [setup__processor.md] |
| Telemetry | `https://telemetry.<baseDomain>/v1/{signal}` (chart 0.11.0+). Earlier charts: `https://telemetry.<baseDomain>:4317` with forwarder on | [setup__processor.md] |

- An explicit endpoint overrides the derived one [setup__processor.md]
- Own collector: set all three of `traversalProcessor.observability.otel.metricsEndpoint`, `tracesEndpoint`, `logsEndpoint` as full URLs with signal path (chart 0.11.0+) [setup__processor.md]
- Different ingest hostname: `traversalProcessor.traversalIngestion.endpoint`. Setting only this leaves telemetry on Traversal's hosted endpoints [setup__processor.md]
- Telemetry can go through a forward proxy: `traversalProcessor.observability.otel.forwardProxy` [setup__processor.md]
- Install output lists every resolved endpoint [setup__processor.md]
- **Port 8443** is needed for configuration fetch. See contradiction C6 in section 10 [setup__processor.md; setup__processor-changelog.md]

### 3.8 Sizing and throughput

`traversalProcessor.size` selects a validated preset. Requires chart 0.4.0 or later [setup__processor.md]

| Size | Resources per pod | Recommended node | Guideline throughput per pod (vendor-measured) |
|---|---|---|---|
| `normal` | ~3 vCPU / 4 GiB | AWS `c8g.xlarge` | ~40,000 records/s, ~150 MB/s |
| `large` | ~7 vCPU / 8 GiB | AWS `c8g.2xlarge` | ~80,000 records/s, ~300 MB/s |

- Scale up: `normal` → `large`. Scale out: raise top-level `replicaCount` [setup__processor.md]
- Pin with `nodeSelector` for mixed node families [setup__processor.md]
- Throughput measured with ~4 KB average records, ~40% cluster compression, redaction disabled. Results vary with record size, cardinality, redaction and downstream latency. Vendor says validate against own traffic [setup__processor.md]
- Default `size` and default `replicaCount` are not stated in these pages [setup__processor.md]

### 3.9 TLS for the ingestion endpoint

- Default: plain HTTP on 3000 and 4318. Enable TLS for end-to-end encryption (e.g. LB or service mesh terminating and re-encrypting) [setup__processor.md]
- Configure in `traversalProcessor.tls`; provide exactly one credential source [setup__processor.md]

| Source | Keys |
|---|---|
| PEM files | `traversalProcessor.tls.enabled: true`, `certFile`, `keyFile` (e.g. `/etc/tls/tls.crt`, `/etc/tls/tls.key`) |
| Inline PEM | `traversalProcessor.tls.certPEM`, `keyPEM` (chart base64-encodes, creates Secret, mounts read-only) |
| Inline base64 | `traversalProcessor.tls.certB64`, `keyB64` |

- `--set-file traversalProcessor.tls.certPEM=server.crt` etc. [setup__processor.md]
- Install fails if more than one source set, if only half a pair set, if `certB64`/`keyB64` contains PEM, or if `certPEM`/`keyPEM` contains base64 [setup__processor.md]
- Applies to both HTTP ingest listeners; health port stays plain HTTP; does not enable TLS on OTLP gRPC [setup__processor.md]

### 3.10 Log ingestion from Amazon SQS

- Off by default. Requires chart **0.5.0+** [setup__processor.md]
- A sidecar in the same pod polls the queue and hands batches to the processor over loopback. No inbound path needed; no separate forwarder service [setup__processor.md]
- Config: `traversalProcessor.sqsAdapter.enabled: true`, `queueUrl`, `region` (example `https://sqs.us-west-2.amazonaws.com/...`) [setup__processor.md]
- Every replica polls the same queue; SQS divides messages; scale with `replicaCount` [setup__processor.md]
- Sidecar image `traversalext/traversal-processor-sqs-adapter`, private; `image.pullSecrets` covers it [setup__processor.md]
- Resource footprint on top of `size`: `normal` + adapter = **6 cores / 5 GiB** (sized for `c8g.2xlarge`); `large` + adapter = **11 cores / 11 GiB** (`c8g.4xlarge`) [setup__processor.md]
- **Message format**: NDJSON, one JSON object per line; one message may hold many lines [setup__processor.md]
- If payload is wrapped: `traversalProcessor.sqsAdapter.ndjsonPayloadPath` as `|`-delimited path, e.g. `content|lines_str` for `{"content": {"lines_str": "..."}}` [setup__processor.md]
- `indexStrategy` and `timestampStrategy` under `sqsAdapter`: same strategies as the JSON ingest API; empty = defaults [setup__processor.md]
- **AWS permissions needed**: `sqs:ReceiveMessage`, `sqs:DeleteMessage`, `sqs:GetQueueAttributes`, `sqs:ChangeMessageVisibility` [setup__processor.md]

| Credential route | When | Setting |
|---|---|---|
| EKS Pod Identity | EKS with Pod Identity agent | top-level `serviceAccount.create: true`, `serviceAccount.name`; create a pod identity association; leave `serviceAccount.roleArn` unset |
| IRSA | OIDC provider, no Pod Identity agent | `serviceAccount.create: true`, `serviceAccount.roleArn` |
| Kubernetes Secret | Non-EKS | `traversalProcessor.sqsAdapter.existingCredentialsSecret` with `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, optional `AWS_SESSION_TOKEN` |

- Exactly one route. Pod Identity is detected by the `eks-pod-identity-agent` DaemonSet in `kube-system` [setup__processor.md]
- Networking warning: without an SQS interface endpoint, calls from private subnets go through NAT, billed per GB in both directions. Private-DNS-less VPC/PrivateLink endpoints: set `traversalProcessor.sqsAdapter.endpointUrl`; empty = standard SQS resolved from `region` [setup__processor.md]

### 3.11 Splunk HEC

- Always on on the main ingest port (3000); no chart config; requires chart **0.8.2+** [setup__processor.md]

| Path | Purpose |
|---|---|
| `POST /services/collector` | Receives HEC events |
| `POST /services/collector/event` | Same as above |
| `GET /services/collector/health` | Availability |
| `GET /services/collector/health/1.0` | Availability; Vector's `splunk_hec_logs` sink checks this |

- Sender destination: `http://<processor>:3000/services/collector` [setup__processor.md]
- Supported senders: any HEC-format sender, including Vector `splunk_hec_logs` sink, Splunk Edge Processor, Splunk Ingest Processor. **Not supported**: Splunk universal and heavy forwarders (S2S, raw TCP, syslog). Route those through **Cribl Stream** or **Vector** [setup__processor.md]
- **Auth**: accepts `Authorization: Splunk <token>`, basic auth with token as password, and `token` query parameter; also accepts requests with no token. **Tokens are not validated and senders are not authenticated**; restrict the ingest port by network [setup__processor.md]
- Batches: concatenated JSON, whitespace/newline-separated, or a single top-level JSON array. Max **10,000 events** per batch [setup__processor.md]

| Result | Status | Body |
|---|---|---|
| Accepted | 200 | `{"text":"Success","code":0}` |
| Some events invalid | 200 | `code: 0` with `invalid_events` = dropped count |
| No valid events | 400 | `code: 6` |
| Unreadable body | 400 | `code: 6` |
| Empty body | 400 | `code: 5` |
| More than 10,000 events | 413 | `code: 10` |
| Processor busy | 503 | `code: 9`; sender should retry |

- Mixed valid/invalid batches: valid events ingested, success returned. Senders should **not** retry these (duplicates) [setup__processor.md]
- Field mapping: `event` object → top-level fields; `event` string or number → `_raw`; `time` → log timestamp; `index` → index; `host`, `source`, `sourcetype` → same-name fields; `fields` → merged fields. Metadata keys win over same-name keys inside `event` [setup__processor.md]
- Index: from `index`; missing → **`splunk-hec`** index [setup__processor.md]
- Timestamp: `time` as Unix epoch in s, ms, µs or ns; fractional supported. Missing or unreadable → timestamped on arrival; unreadable value preserved in `time` field [setup__processor.md]
- Index and timestamp handling are set per deployment in Traversal's published config, not Helm. Example: Traversal can include `sourcetype` in the index. Contact Traversal to change [setup__processor.md]
- Unsupported: `/services/collector/raw` and `/services/collector/ack` return **404** [setup__processor.md]

### 3.12 Redaction (Processor)

Full rule format in section 6. Processor-specific [setup__processor.md]:
- No rules file to mount. Rules arrive only via Traversal's published configuration; requires `traversalProcessor.dynamicConfig.deploymentId`. Not available with static `traversalProcessor.fields` [setup__processor.md]
- Redaction is off until rules are configured. Contact Traversal to add or change rules [setup__processor.md]
- Rule changes take effect on the next config refresh without restart [setup__processor.md]
- Rule `type` must be `regex-structured-data` (default). A bad key, unsupported `type` such as `regex`, or non-compiling pattern rejects the whole configuration revision. New pod fails to start; running pod keeps last good config [setup__processor.md]
- Upgrading from chart before 0.8.0 with `traversalProcessor.redaction` set: read the 0.8.0 changelog entry first [setup__processor.md]

### 3.13 Field statistics

- Off by default; Traversal enables per deployment in published config. Requires processor image **0.9.0+** [setup__processor.md]
- Each pod sends stats to the ingest endpoint **once an hour** [setup__processor.md]
- For each string field: path, count of logs carrying it, and a **HyperLogLog** sketch of values (estimates distinct count; built from hashes; values not contained) [setup__processor.md]
- Fields changed by a redaction rule are left out that hour. Non-string fields are not measured [setup__processor.md]
- Memory cap: **20 MiB** with `normal`, **36 MiB** with `large` [setup__processor.md]
- Used by Traversal to choose the fields it clusters logs on [setup__processor.md]

### 3.14 Telemetry forwarding (Processor)

- Processor reports its own metrics, traces and logs to Traversal over OTLP; separate from log data [setup__processor.md]
- Default: a forwarder container (Alloy) buffers and retries; authenticates with the processor's mTLS identity; no own credentials. Requires chart **0.4.1+** [setup__processor.md]
- Chart 0.10.1+ on Kubernetes **1.29+**: forwarder runs as a **native sidecar** under `spec.initContainers`; processor starts after forwarder is ready; forwarder stops after processor exits. Otherwise under `spec.containers` [setup__processor.md]
- `helm template` needs `--kube-version` to pick the native-sidecar path [setup__processor.md]

| Key | Default | Description | Source |
|---|---|---|---|
| `traversalProcessor.observability.otel.sidecar.enabled` | `true` | Runs forwarder; `false` exports directly | [setup__processor.md] |
| `traversalProcessor.observability.otel.sidecar.native` | `true` | Native sidecar on K8s 1.29+; `false` if admission policy requires all containers in `spec.containers` | [setup__processor.md] |
| `traversalProcessor.observability.otel.sidecar.image` | `traversalext/alloy` | Override `repository` for mirror | [setup__processor.md] |
| `traversalProcessor.observability.otel.sidecar.resources` | 50m CPU; 128–256Mi | Requests and limits | [setup__processor.md] |
| `traversalProcessor.observability.otel.forwardProxy` | none | Forward proxy for telemetry egress | [setup__processor.md] |
| `traversalProcessor.observability.otel.enabled` | (not stated as default; disabling sets `false`) | `false` stops all telemetry export and removes forwarder | [setup__processor.md] |

- Telemetry endpoints derive from `baseDomain`; override all three to send to own collector [setup__processor.md]
- **Port 443 only networks**: chart **0.11.0+** sends OTLP/HTTP to `https://telemetry.<baseDomain>/v1/{signal}` on **443**. Earlier charts used OTLP/gRPC on 4317 from the forwarder. Pre-0.11 workaround: set `sidecar.enabled: false` (no buffering; interruptions can drop telemetry) [setup__processor.md]
- Upgrading with own telemetry endpoints: make them full URLs with signal path. A gRPC `host:port` endpoint fails render on 0.11.0 [setup__processor.md]
- Port 443 alone may not be enough: config fetch uses **8443** when `dynamicConfig.deploymentId` set [setup__processor.md]
- Do not disable telemetry; Traversal's only view; limited support otherwise [setup__processor.md]

### 3.15 Startup logging, log level, throughput logging

- Startup logging (chart 0.9.1+): `kubectl logs <pod> | grep startup_section`. Lines include endpoints, config source, overridden settings. **Credentials never logged**; certs and keys reported by source only; proxies as `set` or `unset` [setup__processor.md; setup__processor-changelog.md]
- `config` line: `config_source` = `remote_endpoint` (fetched from Traversal) or `local_args` (static `traversalProcessor.fields`) [setup__processor.md]
- A failed first config fetch is fatal (crash-loop) [setup__processor.md]
- `overrides` line lists settings supplied via environment, by variable name and source; never values [setup__processor.md]
- Helm: unrecognized keys under `traversalProcessor` produce advisory note (chart 0.7.0+); nested keys and `extraEnv` names not checked; some errors fail render (malformed `baseDomain`, conflicting mTLS or TLS sources, unknown `size`) [setup__processor.md]
- `traversalProcessor.logLevel`: chart **0.9.1+**; default empty → `info`; `debug` logs each batch and per-request details, significantly increasing volume [setup__processor.md; setup__processor-changelog.md]
- Throughput logging: `traversalProcessor.logThroughput: true` (off by default). Each pod logs a `processor throughput` line every minute. Followed by lines listing top sender IP addresses [setup__processor.md]
- Throughput line meanings [setup__processor.md]:

| Signal | Meaning | Action |
|---|---|---|
| `records_per_sec=0` | No data in last minute | Check senders and network |
| `http_responses_429`, `http_responses_503`, `grpc_errors` rising | Rejecting data; at capacity | Raise `replicaCount` or `size` |
| `output_errors` rising, or memory growing while `records_per_sec` steady | Cannot send to Traversal fast enough | Check path to Traversal including proxy |

- Throughput logs contain rates, health values and sender IPs; no account, deployment, config or log content [setup__processor.md]
- Changelog for logging: throughput logs were introduced/improved in 0.8.2 and 0.9.1 [setup__processor-changelog.md]

### 3.16 Processor troubleshooting

Source [setup__processor-troubleshooting.md]. Navigation: **Settings → Infrastructure → Processors** shows status, activity and metrics.

#### 3.16.1 Status and activity labels

| Label | Meaning |
|---|---|
| **Online** | Healthy and sending data |
| **Offline** | Traversal not receiving health reports |
| **Receiving data** | Logs arriving and processed |
| **Not receiving data** | Up, but no logs arriving |
| **Processing failed** | Logs arriving but unreadable |
| **Backpressure** | More data than processor can keep up with |
| **Volume (4h)** | Data arrived over last 4 hours |
| **% accepted**, **% deferred** | Kept up with vs. shed |

#### 3.16.2 Common issues

| Symptom | Causes and fixes |
|---|---|
| Shows Offline | Certificate missing or expired (row shows expiry date; regenerate key and CSR; redeploy). Last health report older than **15 minutes**. Static config (`traversalProcessor.fields` used because `dynamicConfig.deploymentId` unset): a static-config processor sends **no health reports**, so it shows Offline even while working. Check `baseDomain`, `account.id`, `deploymentId`, and 0.4.0 layout moves. Crash-loop = failed first fetch |
| Not receiving data | Log source not sending; wrong address or port for the format (native JSON over HTTP, OTLP gRPC, OTLP HTTP, Splunk HEC) |
| Processing failed | Payload format does not match port; exporter sends an unexpected shape |
| Backpressure or % deferred climbing | Scale up (`normal` → `large`); scale out (`replicaCount`); filter or sample at source |
| Volume low, nothing deferred | Oversized OTLP batches rejected silently. Check exporter logs; smaller batches; enable throughput logging |
| Redaction doesn't apply | Set `dynamicConfig.deploymentId`; `config_source` should be `remote_endpoint`; a bad rule rejects the revision and the running pod keeps last good config |
| `helm pull` returns 401 | Run `helm registry logout` and `docker logout` |
| Pod can't pull image | Pull secret must exist in the release namespace; `image.pullSecrets` must reference it; credentials must pull `traversalext/traversal-processor` |

- Two cases the page says are "usually on our side": intermittent 401s with a valid certificate (retry batches, then contact); CloudWatch subscription ingest with no data [setup__processor-troubleshooting.md]
- Support contact: `support@traversal.com`; include processor name, status, image digest and chart version [setup__processor-troubleshooting.md]

### 3.17 Processor Helm chart changelog

Source [setup__processor-changelog.md]. Chart versions are independent of the processor image. "Earlier releases are not listed."

| Chart | Changes | Image defaults and requirements |
|---|---|---|
| **0.10.1** | Telemetry forwarder starts before processor on K8s 1.29+ (native sidecar, `spec.initContainers`). Earlier: both started together and the first batch of the processor's own logs after each start failed to send. Set `sidecar.native: false` before upgrading if an admission policy needs `spec.containers` | Processor image **0.9.0** |
| **0.10.0** | mTLS key removed from forwarder's environment (inline PEM, base64 or `existingSecret`; forwarder reads files). `certFile`/`keyFile` unaffected. **Field statistics** added (values not sent; redacted fields excluded). Forwarder image `traversalext/alloy` **v1.21.3** (earlier `v1.18.0`), includes security fixes | Processor **0.9.0**; field stats require 0.9.0 |
| **0.9.1** | Startup configuration logging; overridden settings logging; throughput logging improvements; `traversalProcessor.logLevel` added (default empty = info); forwarder exec liveness and readiness probes; SQS adapter image **0.1.1** | Requires processor **0.8.0**, defaults to it |
| **0.8.2** | **Splunk HEC endpoint** at `/services/collector`; gzip-compressed OTLP requests accepted; `traversalProcessor.logThroughput` added (off by default) | Requires processor **0.7.2**, defaults to it. Older tag: HEC and OTLP compression unavailable |
| **0.8.1** | More efficient configuration delivery; no config changes | Processor **0.7.1** |
| **0.8.0** | **Redaction rules move to processor configuration**. Chart removes `traversalProcessor.redaction` (`rulesContent`, `existingConfigMap`) and the rendered ConfigMap. Rule changes take effect without restart. **WARNING**: if values set `traversalProcessor.redaction`, contact Traversal to move rules before upgrading; the upgrade removes the mounted rules file, and **no data is redacted until rules are moved** | Requires processor **0.7.0**. Older image pinned → redaction off |
| **0.7.0** | `traversalProcessor.baseDomain` added; chart derives ingest, configuration and telemetry URLs. Explicit endpoints override. Telemetry follows `baseDomain`. Install output lists resolved endpoints and advisory notes (missing field config, missing client cert, non-UUID account ID, unrecognized keys). Notes never fail install; a release that does not resolve an ingest endpoint still fails | Processor **0.6.0** |
| **0.6.0** | `mtls.certPEM` / `keyPEM` (and ingest `tls.certPEM` / `keyPEM`) accept PEM directly; install-time encoding validation; mTLS key removed from pod env; **operational counters** reported to Traversal with each configuration fetch (counters and identifiers only). `certBase64`/`keyBase64` and `certB64`/`keyB64` still supported. Upgrade restarts processor once | Processor **0.6.0** |
| **0.5.0** | **Log ingestion from Amazon SQS** (no separate forwarder; off by default). Backpressure instead of memory growth when output latency spikes | Processor **0.5.0**; SQS adapter **0.1.0** |
| **0.4.1** | **Telemetry forwarder sidecar** (Alloy) added, on by default; fails to render without an mTLS source. `mtls.existingSecret` added. Self-reported metrics can egress through forward proxy. More stable ingest memory budgets by size preset | Processor **0.4.0** |
| **0.4.0** | **Reorganized values layout**: K8s deployment settings to top level; processor settings under `traversalProcessor`. Some settings renamed, consolidated or removed. Log ingestion via single `traversalProcessor.traversalIngestion.endpoint`. **Size presets** added. **Datums sink replaces Kinesis**; check ingest settings if upgrading from 0.3.x | Processor **0.4.0** |
| **0.2.1** | Client cert delivered as read-only file from a Secret, not a literal env var. `mtls.certBase64` and `keyBase64` unchanged | Processor **0.2.6** |

---

## 4. PrivateLink

Source: [setup__privatelink.md] unless noted. Applies to single-tenant SaaS and BYOC.

### 4.1 What it provides

- Connects the customer's VPCs to Traversal's dedicated deployments over the AWS private network, with no public IPs, internet gateways or VPC peering [setup__privatelink.md]
- Four endpoint services: **`api`**, **`app`** (web application), **`edge`** (Connector), **`ingest`** (Processor) [setup__privatelink.md]
- Endpoint service name form: `com.amazonaws.vpce.<region>.vpce-svc-xxxxxxxxxxxxxxxxx` [setup__privatelink.md]
- Traversal publishes a CloudFormation template creating one **VPC Interface Endpoint per service**, with customer-supplied security groups (access controlled per service) [setup__privatelink.md]
- Security group rule: inbound **HTTPS (port 443)** from the CIDRs that must reach that service [setup__privatelink.md]
- Traversal hostnames resolve to private IPs inside the VPC, only in VPCs the customer authorizes [setup__privatelink.md]
- Wildcard server certificate issued by the customer's own CA for a domain the customer owns [setup__privatelink.md]

### 4.2 Before you begin

Traversal shares, via a secure channel during onboarding [setup__privatelink.md]:
- Endpoint service names (one per service)
- A Route53 private hosted zone ID and its four nameservers
- The subdomain that resolves Traversal endpoints (e.g. `traversal.<your-company>.com`)

Customer needs [setup__privatelink.md]:
- AWS account and VPC for interface endpoints
- Subnet IDs (one per AZ recommended)
- CIDR ranges of every client network that should reach the endpoints
- A parent zone the customer controls, where an `NS` record can be added

### 4.3 Deployment steps

1. **Delegate the subdomain**: on the parent zone, add an `NS` record for the subdomain pointing at the four nameservers from Traversal [setup__privatelink.md]
2. **Deploy the CloudFormation template** `https://templates.traversal.com/traversal-privatelink-consumer.yaml` in the account and region of the endpoints. Parameters: the four `*EndpointServiceName` values, VPC ID, subnet IDs, CIDRs of clients. Outputs: `ApiEndpointDnsName`, `AppEndpointDnsName`, `EdgeEndpointDnsName`, `IngestEndpointDnsName` [setup__privatelink.md]
3. **Associate each authorized VPC with the private hosted zone**: share VPC IDs and regions with Traversal; after authorization, run from the customer account: `aws route53 associate-vpc-with-hosted-zone --hosted-zone-id <hosted-zone-id> --vpc VPCRegion=<region>,VPCId=<vpc-id>` [setup__privatelink.md]
4. **Send the four `*EndpointDnsName` outputs to Traversal**. Traversal creates CNAMEs in the private hosted zone so `<svc>.<subdomain>` resolves to the interface endpoint [setup__privatelink.md]

- Multi-VPC: repeat in each VPC; each needs its own four interface endpoints and its own hosted-zone association [setup__privatelink.md]

### 4.4 DNS-only VPC access

- For a VPC that only needs DNS resolution (example given: an admin VPC), no interface endpoints are needed. Share VPC IDs and regions; Traversal authorizes; run the same `associate-vpc-with-hosted-zone` command [setup__privatelink.md]

### 4.5 DNS model

- Traversal creates a private Route53 hosted zone for the subdomain and shares four nameservers; the customer delegates via NS [setup__privatelink.md]
- Traversal then populates CNAMEs to the Interface Endpoint DNS names, which resolve to private IPs in the VPC. Not resolvable from the public internet [setup__privatelink.md]

### 4.6 Related PrivateLink references

- The Processor's ingest endpoint over PrivateLink: see the Processor page "Endpoints" [setup__processor.md]
- BYOC "establish PrivateLink endpoints" is a Forward Deployed Engineer task [architecture__byoc.md]
- The Connector tunnel can optionally be established through a PrivateLink service endpoint [architecture__connector.md]
- Connector troubleshooting mentions "PrivateLink route not set up" as a cause of "Waiting for connection" [setup__connector-troubleshooting.md]

---

## 5. Network allowlisting: IP addresses and endpoints

Source: [responsible-use__security.md] unless noted. The page states these IPs "are expected to remain stable, but may change due to infrastructure maintenance operations. Traversal does not guarantee IP address permanence."

### 5.1 Direct integrations (SaaS only, not via Connector)

| IP address |
|---|
| `50.112.45.78` |
| `35.162.155.1` |
| `52.43.83.98` |

Applies when the multi-tenant SaaS connects directly to integrated services. Add these to service-side allowlists.

### 5.2 Traversal Connector (SaaS only)

- Connects to `edge.traversal.com` and exports telemetry to `telemetry.traversal.com` [responsible-use__security.md]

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

- Telemetry port: **443** by default from connector **0.11.0**. Earlier versions and OTLP/gRPC configured connectors use **4317**. If you restrict by port, allow the port named in your telemetry endpoint [responsible-use__security.md]

### 5.3 Traversal Processor (SaaS only)

- Sends data to `ingest.traversal.com`; exports telemetry to `telemetry.traversal.com` [responsible-use__security.md]

| `ingest.traversal.com` | IP |
|---|---|
| | `52.13.31.181` |
| | `16.146.208.114` |
| | `44.241.232.92` |

- `telemetry.traversal.com` IPs are the **same three** as listed for the Connector: `184.33.54.68`, `44.230.130.223`, `100.22.80.68` [responsible-use__security.md]
- Processor telemetry port: **443** from chart **0.11.0**; earlier charts use **4317** when the default telemetry forwarder is on [responsible-use__security.md]

### 5.4 Single-tenant SaaS and BYOC

- The IP lists above **do not apply** to single-tenant SaaS and BYOC. Connector and Processor reach the control plane inside the dedicated deployment instead [responsible-use__security.md]

### 5.5 Other egress endpoints named in setup pages

- Connector: HTTPS/mTLS to the controller URL and telemetry endpoint on 443 [setup__connector.md; setup__connector-troubleshooting.md]
- Processor: outbound to ingest, telemetry and config endpoints (see section 3.7 and the 8443 note) [setup__processor.md]

---

## 6. Redaction

Source: [setup__redaction.md] unless noted.

### 6.1 Overview

- Regex-based pipeline that rewrites sensitive text before data is forwarded to Traversal. Connector and Processor each apply rules, to different data, using different file formats [setup__redaction.md]

| | Connector | Processor |
|---|---|---|
| Redacts | Upstream responses to Traversal's requests | Values in log records |
| Rule format | Top-level `version` and `[[rules]]` | `[redaction]` table with `[[redaction.rules]]` |
| Supply | Rules file that the customer mounts | Configuration Traversal publishes |
| Rule `type` | **Required**: `regex` or `regex-structured-data` | Optional: only `regex-structured-data` |
| Host filtering | Yes (`hosts`) | No |

- **Do not copy a rules file between components.** A Processor-shaped file loaded by the Connector silently loads zero rules. A Connector-shaped rule (with `hosts`) in Processor config rejects the whole configuration [setup__redaction.md]
- Rules applied in order; each rule's output feeds the next [setup__redaction.md]
- Engines: Connector uses **Go RE2**; Processor uses **Rust `regex` crate**. Neither supports lookahead, lookbehind or backreferences [setup__redaction.md]
- Replacement: `$1` or `${name}` expands capture groups. Processor: write `$$` for a literal `$` [setup__redaction.md]

### 6.2 Connector rules file

Example TOML [setup__redaction.md]:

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

#### 6.2.1 Connector fields

| Field | Required | Description |
|---|---|---|
| `version` | No | Informational only. Use `"v1"` |
| `default_replacement` | No | Fallback for rules without `replacement`. Default `[REDACTED]` |
| `rules[].name` | Yes | Label; appears in logs and metrics |
| `rules[].type` | Yes | `regex` or `regex-structured-data`. **No default**; missing or unknown type rejects the whole file |
| `rules[].pattern` | Yes | RE2 regex. All matches replaced |
| `rules[].replacement` | No | Falls back to `default_replacement` |
| `rules[].hosts` | No | Hostname regex allowlist (see 6.5) |
| `rules[].redact_fields` | No | Field path allowlist; `regex-structured-data` only |
| `rules[].skip_fields` | No | Field path denylist; `regex-structured-data` only |

- **Warning**: the Connector ignores unknown keys in a local rules file without error. Typo `host =` instead of `hosts =` makes the rule apply to **every host** [setup__redaction.md]

#### 6.2.2 Rule types

- `regex`: runs over raw response bytes; ignores JSON structure [setup__redaction.md]
- `regex-structured-data`: parses JSON; matches the pattern against object keys and string values. Numbers matched on their text and become strings after a match. Booleans and `null` untouched. Applies only to JSON content type; other content types skip the rule (the response is not refused). An incomplete JSON document is refused [setup__redaction.md]
- Order: within each type, file order. For a JSON response, `regex-structured-data` rules run first, then `regex`. For other content types, only `regex` rules run [setup__redaction.md]

### 6.3 Which Connector responses are redacted

- Only responses from hosts covered by at least one rule are buffered and redacted. Others stream through unchanged [setup__redaction.md]

### 6.4 Connector refusal conditions

The Connector **refuses** a covered response rather than forwarding it unredacted when it [setup__redaction.md]:
1. Uses an encoding other than `identity` or `gzip`, or a non-text content type (e.g. image, binary). Supported: text, JSON, XML, YAML, JavaScript, form data, NDJSON; a missing content type is also supported
2. Is an SSE stream, a gRPC response, or a WebSocket upgrade
3. Is a `206` partial response
4. Exceeds `MAX_RESPONSE_BODY_SIZE_MB` or `MAX_DECODED_RESPONSE_BODY_SIZE_MB`
5. Has a JSON content type but is not one complete JSON document, when a `regex-structured-data` rule covers its host

### 6.5 Host filtering (Connector only)

- `hosts` entries are **regular expressions**, not globs. A rule applies when any entry matches the **entire** hostname [setup__redaction.md]
- Examples [setup__redaction.md]:

| `hosts` | Matches |
|---|---|
| `['api\.example\.com']` | Only `api.example.com` |
| `['api\.example\.com', 'logs\.example\.com']` | Either listed host |
| `['([^.]+\.)*example\.com']` | `example.com` and subdomains, not `otherexample.com` |
| `['.*']` | Every hostname |

- Checked against the **hostname in the request URL**, not a `host` field in the body. Applies to both rule types [setup__redaction.md]
- Use single-quoted TOML strings for backslashes; escape dots; no scheme, port or path [setup__redaction.md]
- Matching is case-insensitive, ignores request port, strips a trailing dot. IDN: use punycode [setup__redaction.md]
- **Omitted `hosts` or `hosts = []` matches every hostname.** An empty list does **not** disable a rule; the Connector logs a warning and buffers every response. Use `hosts = ['.*']` to make all-host scope explicit [setup__redaction.md]
- To leave a destination unredacted, no rule may match it. `hosts` is an **allowlist, not a denylist**; a `['.*']` rule still matches [setup__redaction.md]

### 6.6 Field filtering (Connector)

- `redact_fields` and `skip_fields` apply to `regex-structured-data` only; on `regex` rules the Connector ignores them and logs a warning [setup__redaction.md]
- Entries are exact field paths; nested keys separated by `|` (e.g. `payment|card|number`). Not regexes or globs. An entry matches that field and everything beneath it [setup__redaction.md]
- `redact_fields` is an allowlist; **empty list matches nothing** so the rule never fires [setup__redaction.md]
- `skip_fields` is a denylist; if a field matches both, `skip_fields` wins [setup__redaction.md]

### 6.7 Connector reload behavior

- Checks file every **10 seconds** by default (`redaction.reloadInterval` / `REDACTION_RELOAD_INTERVAL`); reloads on content change; no restart [setup__redaction.md]
- Invalid file on reload: keeps last valid rules and logs a warning [setup__redaction.md]
- **After three consecutive failed reloads, the Connector exits** [setup__redaction.md]
- At startup, an unreadable or invalid file stops the Connector from starting (never runs unredacted) [setup__redaction.md]

### 6.8 Processor rules

- Rules published by Traversal as part of configuration; no file to mount; contact Traversal to change. Off until rules are configured [setup__redaction.md]
- Requires `traversalProcessor.dynamicConfig.deploymentId`; without it, no rules [setup__redaction.md]
- Format:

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

| Field | Required | Description |
|---|---|---|
| `default_replacement` | No | Default `[REDACTED]` |
| `rules[].name` | Yes | Label |
| `rules[].pattern` | Yes | Regex; all matches replaced |
| `rules[].replacement` | No | Falls back to `default_replacement` |
| `rules[].type` | No | Only `regex-structured-data` (default); `regex` **rejected** |
| `rules[].redact_fields` | No | Field path allowlist |
| `rules[].skip_fields` | No | Field path denylist |

- No `hosts` on Processor rules [setup__redaction.md]
- Redacts string and number **values**; **not keys**. Booleans and `null` untouched [setup__redaction.md]
- Field paths are full paths with `|`, exact match, no wildcards. OTLP attributes under `attributes|...`. Example: `log|data|message`. If both filters set, both must pass; rules with neither apply to every value [setup__redaction.md]
- **Invalid rules**: an unrecognized key (e.g. `hosts`), unsupported `type`, or non-compiling pattern rejects the **entire configuration**. New pod fails to start; running pod keeps last good config. A misspelled key on the `[redaction]` table itself (e.g. `default_replacment`) is **silently ignored** [setup__redaction.md]
- Refresh: every **60 seconds** plus up to **10 seconds** jitter [setup__redaction.md]

### 6.9 Connector redaction in the Helm and Docker install

See section 2.7 for the Helm and Docker mounting options. Summary of the rule-file location and reload rules is in 6.7 [setup__connector.md; setup__redaction.md]

### 6.10 Redaction and buffering

- Covered responses are buffered in memory by the Connector, which is why `MAX_RESPONSE_BODY_SIZE_MB` and `MAX_DECODED_RESPONSE_BODY_SIZE_MB` apply only to covered hosts [setup__connector.md]
- The "no data persistence" statement still holds: buffered, not stored or logged [architecture__connector.md]

---

## 7. Sign-in and authentication

Source: [get-started__authentication.md] unless noted.

### 7.1 Sign-in methods and entry point

- Methods: **SSO, Google sign-in, email magic links**. Org admin controls which are available [get-started__authentication.md]
- Entry: `app.traversal.com`, or the dedicated deployment's address for single-tenant SaaS or BYOC [get-started__authentication.md]
- User enters email; Traversal matches the **email domain** to an organization and shows the available methods. If SSO, redirect to IdP [get-started__authentication.md]
- No match → **"Email not found"** error [get-started__authentication.md]
- Steps: (1) enter email, (2) authenticate with provider (enterprise SSO, Google, or magic link), (3) access Traversal [get-started__authentication.md]
- Deployment pages say users sign in with SSO only; see contradiction C8 in section 10 [architecture__intro.md; architecture__byoc.md; architecture__single-tenant-saas.md]

### 7.2 Organization access models

Set by the administrator at setup [get-started__authentication.md]:

| Model | Who can sign in |
|---|---|
| **Invite-only** (default for most organizations) | New users must receive an email invitation. Invite email contains a sign-in link with a one-time invite code tied to the email. Code is consumed on first use and cannot be reused |
| **Open access (domain-based)** | Any user with a registered matching email domain, no invite. Users whose domain is not registered still need an invite |

### 7.3 Inviting users

1. Settings → **User Management** [get-started__authentication.md] (see contradiction: roles page says **Settings → Account management**)
2. Enter one or more emails (comma-separated) and choose a role [get-started__authentication.md]
3. Invitee gets an email with a personalized link and one-time invite code [get-started__authentication.md]
- Inviting an existing user in the org: if already has the role, nothing happens; if upgrade needed, the new role is granted immediately. No duplicate accounts [get-started__authentication.md]
- Directory sync alternative: Okta or Microsoft Entra ID (see 7.6) [get-started__authentication.md]

### 7.4 Enterprise SSO

- Supported IdPs named: Okta, Microsoft Entra ID, Google Workspace, any SAML 2.0 or OIDC provider [get-started__authentication.md]
- Warning: **every IdP requires users or groups to be assigned to the Traversal application**; unassigned users cannot sign in even with valid credentials. "The most common cause of failed SSO logins." [get-started__authentication.md]

#### 7.4.1 Attribute mapping

- Users are identified by **email**. NameID (SAML) or `sub`/`email` claim (OIDC) must map to the **primary email address** [get-started__authentication.md]

| Protocol | Required mapping |
|---|---|
| SAML | NameID → primary email (format `EmailAddress`) |
| OIDC | `email` scope and claim → primary email |

- Wrong or missing email → "Email not found" [get-started__authentication.md]

#### 7.4.2 Setup: Okta (OIDC)

1. Okta Admin Console → Applications → Applications → Create App Integration → **OIDC - OpenID Connect**, application type **Web Application** [get-started__authentication.md]
2. Sign-in redirect URI: `https://dev-ppocc0m78uclwopp.us.auth0.com/login/callback`. Optional initiate login URI: `https://app.traversal.com` [get-started__authentication.md]
3. Assignments tab: assign users or groups. Unassigned users see "User is not assigned to the client application" [get-started__authentication.md]
4. Copy Client ID and Client Secret; verify scopes include `openid`, `email`, `profile` [get-started__authentication.md]
5. Send to Traversal: Okta domain (e.g. `yourcompany.okta.com`), Client ID, Client Secret, scopes (`openid email profile`) [get-started__authentication.md]

#### 7.4.3 Setup: Microsoft Entra ID

Two objects: **App registration** (authentication, redirect URIs, secrets) and **Enterprise application** (assignment, admin consent) [get-started__authentication.md]

1. Entra admin center → Entra ID → App registrations → New registration; name (e.g. "Traversal") [get-started__authentication.md]
2. App registration → Authentication → Platform configurations → add **Web** platform; redirect URI `https://dev-ppocc0m78uclwopp.us.auth0.com/login/callback` [get-started__authentication.md]
3. App registration → Certificates & secrets → Client secrets → New client secret. Copy the **Value** immediately; shown once [get-started__authentication.md]
4. App registration → API permissions → **Grant admin consent for <tenant>**. Without it, assigned users see **"Request pending"** even if group-assigned. "The most common cause of failed Entra sign-ins" [get-started__authentication.md]
5. Enterprise applications → Traversal → Properties → **Assignment required = Yes**; then Users and groups → assign [get-started__authentication.md]
6. Send to Traversal: domain (e.g. `yourcompany.onmicrosoft.com` or custom), Application (client) ID (App registration Overview page), client secret value [get-started__authentication.md]

#### 7.4.4 Setup: SAML 2.0

Fields to send Traversal [get-started__authentication.md]:

| Field | Required | Description (as given) |
|---|---|---|
| Metadata URL | Send this **or** Sign In URL + X509 cert | Recommended; contains sign-in URL, cert and bindings |
| Sign In URL | Required if no Metadata URL | SSO endpoint |
| X509 Signing Certificate | Required if no Metadata URL | `.pem` and `.cer` accepted |
| Sign Out URL | Optional | SLO endpoint |
| User ID Attribute | Optional | Defaults to NameID; only if primary email is under a different attribute |
| Protocol Binding | Optional | `HTTP-POST` or `HTTP-Redirect`; default **`HTTP-Redirect`** |
| Signed authentication request | Optional | `yes`/`no`, default **`no`**. If yes: signing algorithm `RSA-SHA256` (default) or `RSA-SHA1`; digest `SHA256` (default) or `SHA1`. Traversal shares a signing cert back |

- Also needs attribute mappings for `email`, `name`, optionally `groups` or `roles` [get-started__authentication.md]
- Assign users to the SAML app in the IdP [get-started__authentication.md]
- Traversal returns **ACS URL** and **SP Entity ID** to configure the IdP [get-started__authentication.md]

#### 7.4.5 Setup: OIDC (generic)

- Obtain: Issuer URL (e.g. `https://idp.example.com`; Traversal discovers via `/.well-known/openid-configuration`), Client ID, Client Secret, scopes `openid email profile` [get-started__authentication.md]
- Register redirect URI `https://dev-ppocc0m78uclwopp.us.auth0.com/login/callback` [get-started__authentication.md]
- Assign users; send Issuer URL, Client ID, Client Secret, Scopes [get-started__authentication.md]

#### 7.4.6 Setup: Google Workspace

1. Admin Console → Apps → Web and mobile apps → Add app → Add custom SAML app; download **IdP metadata XML** [get-started__authentication.md]
2. Enter ACS URL and Entity ID from Traversal; Name ID format **`EMAIL`**; map `email` and `name` [get-started__authentication.md]
3. User access: **On for everyone** or scoped to OUs; users in disabled OUs cannot sign in [get-started__authentication.md]
4. Send to Traversal: Google Workspace domain, metadata XML, attribute mappings (`email`, `name`, optional `groups`) [get-started__authentication.md]

- Tip: coordinate a **test sign-in** with Traversal before rollout; surfaces redirect URI, attribute and assignment problems [get-started__authentication.md]

### 7.5 Roles at sign-in

- RBAC. Roles named as examples: **Org admin**, **Org member**, **Setup-only** (the authentication page does not list Read-only member; roles page does) [get-started__authentication.md; setup__roles-and-groups.md]

### 7.6 Directory sync (SCIM)

- Okta and Microsoft Entra ID push users and groups to Traversal over **SCIM** [get-started__authentication.md]
- Not described further: endpoint, mapping, deprovisioning behavior and supported plan are not in this page (see Gaps)

### 7.7 Common sign-in errors

| Error | Meaning and fix | Source |
|---|---|---|
| **"Email not found"** | Domain not registered to an org, or no invite. Contact admin or `support@traversal.com` | [get-started__authentication.md] |
| **"An invite is required"** | Invite-only org, no valid invite. Ask admin to invite from User Management | [get-started__authentication.md] |
| **"Your invite has expired"** | Codes expire "after a set period" (length not stated). Admin resends; resend creates a fresh code and invalidates the old | [get-started__authentication.md] |
| SSO redirect fails or loops | Redirect URI mismatch. Must be exactly `https://dev-ppocc0m78uclwopp.us.auth0.com/login/callback`; trailing slash, `http`, or wrong path breaks it | [get-started__authentication.md] |
| "User is not assigned to the client application" (Okta) | Assignments tab | [get-started__authentication.md] |
| "Request pending" (Entra) | Admin consent missing | [get-started__authentication.md] |
| Signed in, no data | Integrations not configured yet; admin connects tools on the **Integrations** page | [get-started__authentication.md] |

### 7.8 Session security

- OIDC and OAuth 2.0 with **PKCE** for browser sign-in [get-started__authentication.md]
- Short-lived access tokens, refreshed in background [get-started__authentication.md]
- HTTPS-only cookies with strict same-site policies [get-started__authentication.md]
- CSRF protection on state-changing requests [get-started__authentication.md]
- Token lifetimes are not stated in the source [get-started__authentication.md]

### 7.9 Operator access (for context)

- BYOC and single-tenant: Traversal operators sign in with SSO plus second factor. BYOC uses a Tailscale-based VPN; Okta is the operator IdP per the BYOC egress list [architecture__byoc.md; architecture__single-tenant-saas.md]

---

## 8. Security and data privacy

### 8.1 Certifications and compliance

- **SOC 2 Type II** attested (vendor claim; report available via Trust Center) [responsible-use__security.md; responsible-use__data-privacy.md]
- **GDPR**: "aligns with" / "Aligned" [responsible-use__security.md; responsible-use__data-privacy.md]
- **HIPAA**: "Aligned (BAA required for PHI)" [responsible-use__data-privacy.md]
- Regular third-party penetration testing (vendor claim) [responsible-use__security.md; responsible-use__data-privacy.md]
- Trust Center: `https://trust.traversal.com/` (compliance reports, DPA, sub-processor list) [responsible-use__security.md; responsible-use__data-privacy.md]
- Security contact: `security@traversal.com` [responsible-use__security.md]

### 8.2 Data use commitments (vendor statements)

- Customer data is **not used** for cross-customer training, model improvement or service optimization. "Unless otherwise agreed" for identifiable data [responsible-use__security.md; responsible-use__data-privacy.md]
- In-context processing only for the originating customer; data from investigations does not leave the context except to sub-processors needed to provide the service [responsible-use__data-privacy.md]
- LLM calls under zero-data-retention agreements (vendor claim) [architecture__intro.md; architecture__single-tenant-saas.md]
- Observability data "retained only as needed to provide services... in accordance with your customer agreement" [responsible-use__data-privacy.md]

### 8.3 Tenant isolation by deployment

- SaaS: logical isolation [responsible-use__security.md; responsible-use__data-privacy.md]
- Single-tenant SaaS and BYOC: dedicated infrastructure [responsible-use__security.md; responsible-use__data-privacy.md]

### 8.4 Access to customer systems

- Nothing installed on hosts [responsible-use__security.md]
- Read-only by default; writes only with write-scope tokens or change-capable MCP tools. Each integration page lists scope or role [responsible-use__security.md]
- No schema setup required before querying [responsible-use__security.md]
- Observability: reads metrics, logs, traces and alerts from connected tools; used in context for root cause analysis [responsible-use__data-privacy.md]
- Code repositories: read-only access to correlate deployments and diffs. May check out an allowed repo in an **ephemeral sandbox** for wider code search. **Writes rejected by default**; write only if explicitly granted [responsible-use__data-privacy.md]
- Knowledge and productivity tools: Confluence, Notion, Jira, Linear, ServiceNow. Used to surface runbooks, procedures and postmortems, correlate with engineering work and build the **Traversal Wiki** (link: `docs.traversal.com/using-traversal/knowledge-bank`) [responsible-use__data-privacy.md]
  - Documentation: Confluence pages/spaces, Notion pages/databases, ServiceNow KB articles
  - Tickets: Jira and Linear issues (comments, status, assignees, attachments); ServiceNow incidents and change requests
  - Service context: ServiceNow CMDB configuration items and relationships
  - Notion: Traversal reads only what is shared with it [responsible-use__data-privacy.md]

### 8.5 Slack app (scopes and behavior)

Installed by a workspace admin; sees only channels it is added to [responsible-use__data-privacy.md]

| Capability | Scopes named |
|---|---|
| Reads conversation context (messages, threads, reactions, pins, files, link previews) | `app_mentions:read`, `channels:history`, `groups:history`, `im:history`, `mpim:history`, `channels:read`, `groups:read`, `im:read`, `mpim:read`, `reactions:read`, `pins:read`, `links:read`, `files:read` |
| Resolves requester identity (name, email) | `users:read`, `users:read.email` |
| Posts back (results, replies, reactions, report files, DMs, slash responses) | `chat:write`, `im:write`, `reactions:write`, `files:write`, `links:write`, `commands`, `incoming-webhook` |
| Joins channels it is invited to | `channels:join` |

- These "do not grant Traversal any write or data-plane access to your connected systems" [responsible-use__data-privacy.md]

### 8.6 Microsoft Teams app (permissions)

- Registered Microsoft app: Azure AD app plus Azure Bot; uploaded to the org catalog by a Teams admin [responsible-use__data-privacy.md]
- Acts only on mentions, configured triggers, or Workers the team enabled [responsible-use__data-privacy.md]
- Default: **resource-specific consent (RSC)** limited to teams, chats and meetings where added. Tenant-wide application permissions are **optional** [responsible-use__data-privacy.md]

| Capability | Permissions named |
|---|---|
| Reads conversation context and attached files/images | `ChannelMessage.Read.Group`, `ChatMessage.Read.Chat`, `TeamSettings.Read.Group`, `ChannelSettings.Read.Group`, `ChatSettings.Read.Chat` |
| Resolves requester identity (AAD user ID, name, email) | `ChatMember.Read.Chat`, or `User.Read.All` if granted |
| Posts results | Authenticates as its registered app; posts to originating channel or thread |

- If optional application permissions granted: auto-join new meetings; read teams, channels, chats and people across the org. Full list: `docs.traversal.com/integrations/microsoft-teams-data-privacy-and-security#4-permissions-requested` (not in this group) [responsible-use__data-privacy.md]

### 8.7 GDPR and privacy roles

- Traversal, Inc. is US-headquartered [responsible-use__data-privacy.md]
- Customer Data: customer organization is **controller**, Traversal is **processor**; the customer agreement governs [responsible-use__data-privacy.md]
- Account, usage and business contact data: Traversal is **controller** (privacy policy governs) [responsible-use__data-privacy.md]
- EU representative: Ria Pardeep (Workstreet), Hanover, Germany, `ria@workstreet.com` [responsible-use__data-privacy.md]
- UK representative: Rebecca Sham (Workstreet), Edinburgh, Scotland, `rebecca@workstreet.com` [responsible-use__data-privacy.md]
- Data-subject rights listed: access, correct, delete, restrict, port, object; withdraw consent. Customer Data: contact the customer organization. Other personal data: `support@traversal.com` or the EU/UK representative [responsible-use__data-privacy.md]
- Supervisory authority: local; in the UK, the Information Commissioner's Office (ICO) [responsible-use__data-privacy.md]
- International transfers: processing in the US; EEA, Swiss and UK transfers rely on the **European Commission's Standard Contractual Clauses** and the **UK International Data Transfer Addendum** [responsible-use__data-privacy.md]
- DPA and sub-processor list: via Trust Center or `support@traversal.com` [responsible-use__data-privacy.md]
- Privacy policy: `traversal.com/legal/privacy-policy` [responsible-use__data-privacy.md]

### 8.8 Data flows by component (summary)

| Component | Data handling | Source |
|---|---|---|
| Connector | No storage, caching or logging of request or response data. Stateless. Buffers redaction-covered responses in memory | [architecture__connector.md; setup__connector.md] |
| Processor | Extracts and indexes log data; sends to Traversal over mTLS. Field stats send string-field path, count and HyperLogLog sketch, no values | [setup__processor.md] |
| Processor telemetry | Counters and identifiers only (operational counters since chart 0.6.0) | [setup__processor-changelog.md] |
| Connector telemetry | Tunnel status, latency, error rates; no customer data | [architecture__connector.md] |
| BYOC usage telemetry | Never contains customer data | [architecture__byoc.md] |
| Throughput logs | Rates, health and sender IPs; no account, deployment, config or log content | [setup__processor.md] |

---

## 9. Roles, groups, service accounts and integration access

### 9.1 Roles

Source: [setup__roles-and-groups.md] unless noted. Navigation: profile → **Settings → Account management** with tabs **Users**, **Groups**, **Service accounts**. Org admin required [setup__roles-and-groups.md].

| Role | What it's for |
|---|---|
| **Org admin** | Running investigations and administering the organization |
| **Org member** | Running investigations |
| **Read-only member** | Reading investigations someone sends them |
| **Setup-only** | Setting up integrations |

#### 9.1.1 Permission matrix (exact)

`✓` = permitted. Blank = not permitted. Rows as in source.

| What they can do | Org admin | Org member | Read-only member | Setup-only |
|---|---|---|---|---|
| Open an investigation from its link | ✓ | ✓ | ✓ | |
| Browse investigations in the web app | ✓ | ✓ | | |
| Run investigations and follow-ups in the web app, the API, or MCP | ✓ | ✓ | | |
| Start investigations in Slack or Microsoft Teams | ✓ | ✓ | | |
| Use Workers | ✓ | ✓ | | |
| View and manage Knowledge Bank | ✓ | | | |
| Create MCP keys | ✓ | ✓ | | |
| Create personal API keys | ✓ | ✓\* | | |
| Set up integrations | ✓ | | | ✓ |
| Restrict connections, and manage users, groups, service accounts, usage limits, Actions, and organization settings | ✓ | | | |

- `\*` In some organizations, only Org admins can create personal API keys [setup__roles-and-groups.md]
- Service accounts can hold **Org admin** or **Org member**; see service accounts page for what each role allows over API and MCP [setup__roles-and-groups.md]

#### 9.1.2 Role combination

- Each user has a **Default role**, chosen at invite and changeable [setup__roles-and-groups.md]
- Users joining through the org's email domain start as **Org member** [setup__roles-and-groups.md]
- A group can give members a **Mapped role** [setup__roles-and-groups.md]
- Multiple roles: user gets the permissions of each. Users tab **Effective role** column shows the highest role, direct or via group. User page shows source: group, invite or direct assignment [setup__roles-and-groups.md]
- Service accounts: higher of own role and groups' Mapped role [setup__roles-and-groups.md]

#### 9.1.3 Change a user's role

1. Users tab → open user
2. **Edit user** → choose **Default role** → **Save changes**
- A group's higher role still applies; to lower access, also remove from that group or change the group's Mapped role [setup__roles-and-groups.md]
- **Export** button on Users, Groups and Service accounts tabs downloads CSV [setup__roles-and-groups.md]

### 9.2 Groups

Source [setup__roles-and-groups.md]. Groups can be created in Traversal or synced from Okta or Entra via directory sync.

A group can have:
- Users and service accounts as members
- A **Mapped role** for each member
- Access to restricted connections
- A usage limit per member (see `using-traversal/usage-limits.md#group-limits`, not in this group)

#### 9.2.1 Create a group

1. Groups tab → **New group**
2. Enter **Group name**; choose **Mapped role**
3. **Members & service accounts**: add one at a time or upload CSV
4. **Create new group**

#### 9.2.2 Change a group

- **Add member** → existing user or service account, or invite by email
- Remove: row menu → **Remove from group**. Member loses the role and access; usage history stays
- Rename or change role: **Edit group**
- From a user's page: **Edit user** or **Edit service account** → **Group membership**
- Integration access and usage limits are changed on their owning pages (Integrations page; Usage & limits page) [setup__roles-and-groups.md]

#### 9.2.3 Delete a group

- **Edit group** → **Delete group** → type the group name to confirm
- Members lose the group's role, integration access and usage limits. **Cannot be undone**

#### 9.2.4 Guard rails

Traversal refuses the following if it would cause the stated problem [setup__roles-and-groups.md]:
- Removing a member, deleting a group, archiving a user, or disabling or deleting a service account, if that leaves a **restricted connection with no one who can use it**
- Deleting a group if it would leave the organization **without an Org admin**
- Fix: change the connection's access, or give another user Org admin, first

### 9.3 Service accounts

Source: [setup__service-accounts.md] unless noted.

#### 9.3.1 Concept

- Organization-owned identity for scripts, pipelines and MCP clients. Requests and investigations belong to the service account even if a different admin created or rotated its keys [setup__service-accounts.md]
- Use for shared integrations or unattended workflows. Use a personal API key when a client should act as the user [setup__service-accounts.md]

| | Personal API key | Service-account API key |
|---|---|---|
| Identity | The user | The service account |
| Permissions | The user's current role | The service account's current role |
| Management | The key owner | Organization administrators |
| Typical use | Local tools and scripts | Shared MCP clients, CI pipelines, scheduled scripts |

- Service-account keys work with the **Sessions API**, **Knowledge Files API**, and **Traversal MCP** [setup__service-accounts.md]

#### 9.3.2 Create

- Path: **Settings → Account management → Service accounts** (`https://app.traversal.com/settings/account-management/service-accounts`). Dedicated deployments: same settings in their app; if Account management is unavailable, contact Traversal [setup__service-accounts.md]
- Requires organization **Admin** [setup__service-accounts.md]
1. **Service accounts** tab → **New service account** → name (e.g. `ci-incident-investigations`, `shared-mcp-client`) → **Continue**. Names unique in the org
2. **Key name** (e.g. `production-ci`) → **Create**. Account created with a **Member** role; first API key issued
3. Copy token into the secret manager; **shown only once**; confirm saved, then **Done**
- Tip: one named key per application or environment [setup__service-accounts.md]

#### 9.3.3 Service-account roles

| Role | Access |
|---|---|
| **Member** | Create investigations; list the account's own API sessions; retrieve sessions in the organization; send follow-ups to sessions the account owns (Sessions API or MCP); manage knowledge files via Knowledge Files API |
| **Admin** | Member access. `GET /v1/sessions` returns **every API session in the organization** instead of only the account's own |

- Accounts created in the web app start as **Member** [setup__service-accounts.md]
- To use Admin, "contact Traversal to configure the Admin role". The web app flow does not show a role choice [setup__service-accounts.md]
- Per-request check of the account's current role; keys do not inherit the creator's permissions [setup__service-accounts.md]
- Service accounts are limited to their own org; authenticate with API keys only; cannot sign in to the web app or manage users, roles, accounts or credentials [setup__service-accounts.md]

#### 9.3.4 Groups and restricted connections (service accounts)

- A service account can join a group; it gets the group's Mapped role and access to restricted connections. Higher role applies [setup__service-accounts.md]
- An account holding the **chat or Workers default cannot join a group**. To let it use a restricted connection, select it on the connection [setup__service-accounts.md]

#### 9.3.5 Keys

- Auth header: `Authorization: Bearer $TRAVERSAL_API_KEY` (same as personal key) [setup__service-accounts.md]
- Example: `POST https://api.traversal.com/v1/sessions` with JSON body fields `input` and `idempotency_key`. Example values: `"input": "Investigate elevated checkout latency in the last 30 minutes"`, `"idempotency_key": "checkout-latency-2026-10-07"` [setup__service-accounts.md]
- Single-tenant and BYOC use their own API URL (see `api/authentication.md`, not in group) [setup__service-accounts.md]
- Key list shows metadata: name, prefix, creator, creation date, last use. Full token never shown again [setup__service-accounts.md]
- **Create key** → name → **Create** → save token. Key names unique among the account's **active** keys [setup__service-accounts.md]
- All keys for one account act as the same identity; a rotated key continues the account's sessions and follow-ups [setup__service-accounts.md]
- A key from a different service account is a different identity; no permission to send follow-ups to another account's sessions [setup__service-accounts.md]

**Rotate**:
1. Create a replacement on the same account; save it
2. Update the client; verify
3. Open account → **Revoke** the old key → confirm **Revoke**. Subsequent requests fail. Revocation is **permanent**; revoked keys remain under **Revoked API keys** [setup__service-accounts.md]

#### 9.3.6 Disable and delete

| Action | Effect | Reversible |
|---|---|---|
| Revoke a key | Rejects that key. Other keys keep working | No |
| Disable | Rejects every key of the account. Account and key records remain | Yes (**Enable**; revoked keys stay revoked) |
| Delete | Removes from active list; prevents authentication. Historical sessions and audit records remain | No |

- Disabling does not revoke keys; re-enabling does not restore separately revoked keys. Stop running investigations separately [setup__service-accounts.md]
- Permanent delete: if active keys exist, dialog asks to revoke first; offers Disable as alternative. Then type the account name to confirm [setup__service-accounts.md]

#### 9.3.7 Activity review

- Service accounts list shows name, status, role, **Activity last 7d** (sessions started in 7 days; not API request count) [setup__service-accounts.md]
- Search, filter by status, **Export** CSV [setup__service-accounts.md]
- **Analytics** has an account-type filter: Service accounts, Users, All accounts [setup__service-accounts.md]
- Service-account investigations count toward organization investigation usage [setup__service-accounts.md]
- Audit attribution: investigations started with a SA key are attributed to the account; key list records the admin who created each key; audit records identify the machine caller without the token [setup__service-accounts.md]

#### 9.3.8 Traversal default accounts

Two sources describe different default accounts. Both are reported; see section 10 for the conflict.

**Source A: [setup__integration-access.md]** (Traversal creates two service accounts):

| Account | What runs as it |
|---|---|
| **Traversal Workers** | Workers, by default |
| **Traversal Chat** | Auto-triggered investigations in Slack and Teams channels |

**Source B: [setup__service-accounts.md]** ("The Traversal Automation default"):
- **Traversal Automation**: provisioned for organization-managed automation. Marked **Default**. Keeps **Admin** role. **Cannot be disabled or deleted**
- Worker and automatic-trigger attribution "rolling out by deployment". Where enabled, new root Workers and auto-trigger rules use the default account; private-chat Workers use their parent's identity. Creating a custom account or rotating keys does not reassign existing Workers or triggers

### 9.4 Integration access (restricted connections)

Source: [setup__integration-access.md] unless noted.

#### 9.4.1 Concept

- Choose which integration connections each user can see and Traversal can use for them in investigations. Restricting limits use to selected users, groups and service accounts [setup__integration-access.md]
- Org admin required to change who can use a connection. Setup-only users can add integrations but cannot restrict them [setup__integration-access.md]
- Access is set **per connection instance**. To separate part of a system, add it as its own connection with credentials scoped to that data [setup__integration-access.md]

| Access type | Who Traversal uses the connection for |
|---|---|
| **Open** | Every user, group and service account in the org (default for new connections) |
| **Restricted** | Only selected users, groups and service accounts |

- A user's access is the combination of restricted connections assigned to them directly and through groups [setup__integration-access.md]

#### 9.4.2 Restrict on add

- When adding a connection or MCP server: set **Access type** to **Restricted**, search and select users, service accounts and groups. Also select Workers' or auto-trigger service accounts to keep them working [setup__integration-access.md]

#### 9.4.3 Change access later

1. Integrations page → open the integration → find the connection card
2. **Access restriction** row → **Manage**
3. Choose **Open** or **Restricted**. A restricted connection needs at least one user, service account or group; to remove the last one, make it Open
4. Removed items appear in the dialog; **Restore** adds back before saving
5. **Save changes**

#### 9.4.4 Whose access an investigation uses

| Where it starts | Whose access applies |
|---|---|
| Traversal web app | Signed-in user |
| `@mention` or DM in Slack or Teams | The person who sent the message |
| Auto-trigger in a Slack or Teams channel | Chat default service account **Traversal Chat**, unless an admin changed the default |
| API or MCP | Owner of the API key: a user, or a service account |
| Worker | The Worker's service account |

- Results post in the channel or chat where the investigation started. Everyone there can read them, including people who cannot use the connection [setup__integration-access.md]

#### 9.4.5 Workers and auto-triggers

- Restricted connection without selecting the Workers and Chat accounts: Workers and auto-triggered investigations **stop using it** [setup__integration-access.md]
- Selecting Traversal Chat does not change the access used by an @mention or DM [setup__integration-access.md]
- Those two accounts "don't get access through any user or group, and these accounts can't join a group" [setup__integration-access.md]

#### 9.4.6 What people see

- Integrations page: integration with a restricted connection shows a **lock**. Org admins see who can use it on the card. Other users see **Restricted** [setup__integration-access.md]
- Investigation running as a user who cannot use a connection: Traversal investigates with the connections they can use and leaves that one out [setup__integration-access.md]

---

## 10. Contradictions and inconsistencies between pages

Each item names the pages involved. Where the sources disagree, both versions are given and no resolution is invented.

| # | Topic | Version A | Version B | Pages |
|---|---|---|---|---|
| C1 | Navigation to user management | Auth page: **Settings → User Management** | Roles page: **Settings → Account management** (Users tab) | [get-started__authentication.md]; [setup__roles-and-groups.md] |
| C2 | Service-account role names | Roles page: service accounts hold **Org admin** or **Org member** | Service-accounts page: roles are **Admin** or **Member** (created as Member) | [setup__roles-and-groups.md]; [setup__service-accounts.md] |
| C3 | Default Traversal service accounts | Integration-access: Traversal creates **Traversal Workers** (Workers) and **Traversal Chat** (auto-triggered investigations in Slack/Teams channels) | Service-accounts: default is **Traversal Automation** (Admin, cannot be disabled or deleted). Where enabled, new root Workers and automatic-trigger rules use it; private-chat Workers use their parent's identity. Neither page mentions the other's account name | [setup__integration-access.md]; [setup__service-accounts.md] |
| C4 | Admin-level session listing | Service-accounts: Admin role is needed for `GET /v1/sessions` across the org; "contact Traversal to configure the Admin role" | The web app flow offers only Member creation; no UI path to set Admin is described | [setup__service-accounts.md] |
| C5 | Telemetry host naming for Connector | Architecture: `telemetry.<deployment_name>.traversal.com` | Install commands: `telemetry.<base-domain>`; egress lists: `telemetry.traversal.com` | [architecture__connector.md]; [setup__connector.md]; [responsible-use__security.md] |
| C6 | Port 8443 for Processor config | Processor page: config fetched from `ingest.<baseDomain>:8443`; "Opening 443 alone may not be enough" | BYOC egress list and security allowlisting don't mention 8443 | [setup__processor.md]; [architecture__byoc.md]; [responsible-use__security.md] |
| C7 | BYOC web app | BYOC page: web app and authentication are "handled by external providers outside of the BYOC deployment" | PrivateLink page exposes an `app` endpoint service for the deployment, and BYOC ingress lists users reaching the "web application and API" through PrivateLink | [architecture__byoc.md]; [setup__privatelink.md] |
| C8 | Sign-in methods on deployments | Deployment pages: users sign in with **SSO** through the IdP | Auth page: **SSO, Google sign-in and email magic links**, with the org admin choosing which are offered | [architecture__intro.md]; [architecture__byoc.md]; [architecture__single-tenant-saas.md]; [get-started__authentication.md] |
| C9 | Roles list at sign-in | Auth page names examples: Org admin, Org member, Setup-only | Roles page lists four roles, adding Read-only member | [get-started__authentication.md]; [setup__roles-and-groups.md] |
| C10 | Redirect URI host | Auth page instructs every IdP to use `https://dev-ppocc0m78uclwopp.us.auth0.com/login/callback`, a `dev-` Auth0 tenant hostname | Auth page's Okta step also sets initiate login to `https://app.traversal.com`. The host of the production callback is not given anywhere in the group. Treat the callback host as unconfirmed | [get-started__authentication.md] |
| C11 | Responsibility-matrix values | Intro table has Traversal/Shared/You values for all three options | Single-tenant and BYOC pages carry the same rows with **empty** owner cells in the export | [architecture__intro.md]; [architecture__single-tenant-saas.md]; [architecture__byoc.md] |
| C12 | BYOC VPC sizing wording | BYOC page says a "dedicated `/20` Class A CIDR block" | `/20` is not a Class A size (Class A is `/8`). The page's sizes are the operative values | [architecture__byoc.md] |
| C13 | Processor key names | `traversalProcessor.tls` uses `certB64`/`keyB64` and `certPEM`/`keyPEM` | `traversalProcessor.mtls` uses `certBase64`/`keyBase64` and `certPEM`/`keyPEM`. Both spellings appear in the changelog. The pages do not say whether they are interchangeable | [setup__processor.md]; [setup__processor-changelog.md] |
| C14 | Connector health endpoint exposure | Architecture: "The only listening port is an internal health-check endpoint" and "does not listen on any ports for external traffic" | The Docker install example publishes `-p 8080:8080` to the host | [architecture__connector.md]; [setup__connector.md] |
| C15 | Service-account knowledge access | Roles table: **View and manage Knowledge Bank** is Org admin only | Service-accounts page: Member role can "Manage knowledge files through the Knowledge Files API" | [setup__roles-and-groups.md]; [setup__service-accounts.md] |


---

## 11. Gaps and unclear items

These are questions the pages leave open. Nothing here is filled from general knowledge.

### 11.1 Connector
- Connector version history is not in this group. Only facts tied to specific versions are: 0.9 (Secret-based redaction), 0.10 (capability trust values, removed env vars), 0.10.3 (files not env for certs and CA), 0.11.0 (OTLP/HTTP on 443 default), 0.12.0 (PDB and grace-period validation) [setup__connector.md; setup__connector-troubleshooting.md]
- Connector image tags, release cadence and support windows are not stated
- Connector chart `values.yaml` contents are not reproduced; the page points to `helm show values` and `helm pull --untar` [setup__connector.md]

### 11.2 Processor
- Default `size`, default `replicaCount` and default `healthPort` behavior for `size` are not given (`healthPort` default `3001` is given) [setup__processor.md]
- Full `values.yaml` keys beyond those in the pages are not reproduced [setup__processor.md]
- The Processor's `traversalProcessor.fields` static configuration schema is referenced but not documented in this group [setup__processor.md; setup__processor-troubleshooting.md]
- `traversalProcessor.traversalIngestion.endpoint`, `traversalProcessor.observability.otel.enabled` default, `traversalProcessor.indexStrategy` and `timestampStrategy` option values are not enumerated (pointed to "the same as the JSON ingest API") [setup__processor.md]
- Splunk HEC index and timestamp settings are controlled by Traversal's config, not by Helm values; the specific strategies are not listed [setup__processor.md]
- SQS adapter `indexStrategy` and `timestampStrategy` accepted values are not listed [setup__processor.md]
- The processor's `/v2/datums` and config API request and response formats are not documented [setup__processor.md]
- Splunk HEC "Some events invalid" body and the `invalid_events` field name are given; the Splunk-compatible `ackId` and other fields are not mentioned [setup__processor.md]
- The 15-minute Offline threshold and health-report cadence are given; the Online threshold is not [setup__processor-troubleshooting.md]
- Splunk HEC: the only stated limit is 10,000 events per batch. Request-rate and per-connection limits are not stated [setup__processor.md]

### 11.3 Authentication and identity
- Invite code validity period is not stated ("a set period") [get-started__authentication.md]
- SCIM endpoint details, directory-sync mapping fields, deprovisioning behavior and plan requirements are not in the group [get-started__authentication.md]
- Session and access-token lifetimes are not stated [get-started__authentication.md]
- Which SAML and OIDC IdPs are tested is not stated beyond the named examples [get-started__authentication.md]
- Whether Google sign-in and magic links are offered on single-tenant and BYOC deployments is not stated [get-started__authentication.md]
- The production OIDC callback host is not given (see C10) [get-started__authentication.md]

### 11.4 Access and roles
- How a user with multiple roles combines permissions where roles conflict is covered only by the "highest role" rule [setup__roles-and-groups.md]
- The exact list of Admin-only endpoints beyond `GET /v1/sessions` is not in this group; the Sessions API page is referenced but not in the group [setup__service-accounts.md]
- Usage limits (per member, group limits) are referenced to `using-traversal/usage-limits.md`, not in this group [setup__roles-and-groups.md]
- Which "Actions" permission is referred to in the Org-admin-only row ("manage ... Actions") is not defined in this group [setup__roles-and-groups.md]
- Personal API key rules for non-admin members in organizations where only admins may create keys: which organizations is not stated [setup__roles-and-groups.md]

### 11.5 Security and network
- IP address permanence: "Traversal does not guarantee IP address permanence" [responsible-use__security.md]
- The Connector and Processor IPs for `edge`, `ingest` and `telemetry` are given for SaaS only; the equivalent for single-tenant and BYOC is not given (the page says they do not apply) [responsible-use__security.md]
- Sub-processor list is not reproduced; it is on the Trust Center [responsible-use__data-privacy.md]
- Penetration test cadence, scope and report availability are not stated beyond "regular third-party" [responsible-use__security.md]
- HIPAA: BAA process not described beyond "required for PHI" [responsible-use__data-privacy.md]
- "Zero data retention" agreements: provider names are not listed in this group [architecture__intro.md; architecture__single-tenant-saas.md]
- Shared-responsibility matrix values for single-tenant and BYOC are not readable in the export (see C11) [architecture__single-tenant-saas.md; architecture__byoc.md]
- BYOC: "Private LLM routing ... BYOK" is named but BYOK is not defined in this group [architecture__intro.md; architecture__byoc.md]
- Whether BYOC runs on any cloud other than AWS is stated as AWS only; no other cloud is described for BYOC [architecture__byoc.md]

### 11.6 Redaction
- Exact list of processor-side field-path syntax edge cases beyond `|` separators is not given
- On a Connector `regex` rule, `redact_fields` and `skip_fields` are ignored with a warning [setup__redaction.md]
- Connector and Processor redaction count metrics and log names are not documented beyond "appears in logs and metrics" [setup__redaction.md]

### 11.7 Shape and transport details left implicit
- Processor HTTP endpoint `POST /batches/ndjson` request format (headers, field names) is not given beyond "NDJSON" [setup__processor.md]
- OTLP log field mapping inside Processor is not described
- Connector "pipes" are not defined in this group. Known only: pipe capacity is capped by `TRAVERSAL_PIPES_MAX` (default 200) and streams per pipe by `TRAVERSAL_PIPES_MAX_STREAMS` (default 100), and pipes are drained on shutdown [setup__connector.md]
- Helm chart version to Connector image version pairing is only given for specific versions [setup__connector.md]

---

## 12. Quick reference (values, ports, versions)

### 12.1 Ports

| Component | Port | Protocol and use | Source |
|---|---|---|---|
| Connector | 443 (egress) | HTTPS/mTLS to controller; telemetry | [setup__connector.md] |
| Connector | 4317 (egress, legacy) | OTLP/gRPC telemetry; chart < 0.11.0 or gRPC configured | [setup__connector.md; responsible-use__security.md] |
| Connector | 8080 (default `HTTP_PORT`) | Health endpoints `/healthz`, `/readyz` | [setup__connector.md] |
| Processor | 3000 | HTTP native ingest, `POST /batches/ndjson`, Splunk HEC, `GET /ping` | [setup__processor.md] |
| Processor | 3001 | Plain HTTP health (`healthPort`), `GET /health` | [setup__processor.md] |
| Processor | 4317 | OTLP gRPC (plaintext HTTP/2) logs | [setup__processor.md] |
| Processor | 4318 | OTLP HTTP `POST /v1/logs` | [setup__processor.md] |
| Processor | 8443 | Configuration fetch `https://ingest.<baseDomain>:8443/v1/config` | [setup__processor.md] |
| Processor / Connector telemetry | 443 | OTLP/HTTP to `telemetry.<baseDomain>` from chart 0.11.0 | [setup__processor.md; setup__connector.md] |
| PrivateLink | 443 | HTTPS inbound on each Interface Endpoint security group | [setup__privatelink.md] |
| BYOC ingress | (via PrivateLink) | Users to web app and API; Connector to Edge; Processor to ingest | [architecture__byoc.md] |

### 12.2 Versions and requirements

| Item | Requirement | Source |
|---|---|---|
| Helm | 3.14 or later (Connector and Processor) | [setup__connector.md; setup__processor.md] |
| openssl | 1.1.1 or newer (`-addext`) | [setup__connector.md] |
| Kubernetes (native sidecar) | 1.29+ for native sidecars; 1.27+ for PDB `unhealthyPodEvictionPolicy` default | [setup__processor.md; setup__connector.md] |
| Connector chart / image | Chart 0.10+ needs `pipes.*`; 0.10.3+ mounts files and needs image 0.10.3+; 0.11.0+ OTLP/HTTP default; 0.12.0+ grace-period validation and PDB defaults | [setup__connector.md; setup__connector-troubleshooting.md] |
| Processor chart and image | See the changelog table in section 3.17 | [setup__processor-changelog.md] |
| Processor image (features) | Field stats 0.9.0+; Splunk HEC chart 0.8.2 needs image 0.7.2; redaction in config chart 0.8.0 needs image 0.7.0; SQS adapter chart 0.5.0+ | [setup__processor.md; setup__processor-changelog.md] |
| SQS adapter image | 0.1.0 (chart 0.5.0), 0.1.1 (chart 0.9.1) | [setup__processor-changelog.md] |
| Telemetry forwarder (Alloy) | `traversalext/alloy` v1.18.0 earlier; v1.21.3 from chart 0.10.0 | [setup__processor-changelog.md] |
| Connector certificate | Valid one year; up to two active | [setup__connector.md] |
| Connector CSR key | NIST P-256 (`prime256v1`) only | [setup__connector.md; setup__processor.md] |
| Connector grace period | 16 to 86400 seconds; default 45 | [setup__connector.md] |
| Connector `REQUEST_TIMEOUT` | 60s | [setup__connector.md] |
| Connector tunnels | `TRAVERSAL_TUNNELS_COUNT` default 2, max 8 | [setup__connector.md] |
| Processor throughput guideline | `normal` ~40,000 rec/s, ~150 MB/s per pod; `large` ~80,000 rec/s, ~300 MB/s (vendor-measured) | [setup__processor.md] |
| BYOC VPC | dedicated `/20`; at least three `/22` private subnets; public subnets `/24` | [architecture__byoc.md] |
| BYOC operator credentials | temporary, one hour | [architecture__byoc.md] |
| PrivateLink endpoint services | `api`, `app`, `edge`, `ingest` | [setup__privatelink.md] |
| Encryption (single-tenant and BYOC) | AES-256 at rest; TLS 1.3 in transit | [architecture__single-tenant-saas.md; architecture__byoc.md] |
| Compliance | SOC 2 Type II (attested); GDPR (aligned); HIPAA (aligned, BAA for PHI) | [responsible-use__data-privacy.md] |

### 12.3 Defaults

| Setting | Default | Source |
|---|---|---|
| Connector `replicaCount` | 5 | [setup__connector.md] |
| Connector `ENV_LEVEL` | `production` | [setup__connector.md] |
| Connector `HTTP_PORT` | 8080 | [setup__connector.md] |
| Connector `REQUEST_TIMEOUT` | 60s | [setup__connector.md] |
| `maxRequestBodySizeMB` | 32 | [setup__connector.md] |
| `maxResponseBodySizeMB` | 32 | [setup__connector.md] |
| `maxDecodedResponseBodySizeMB` | 256 | [setup__connector.md] |
| `terminationGracePeriodSeconds` | 45 (drain 30 s) | [setup__connector.md] |
| `TRAVERSAL_PIPES_DRAIN_GRACE` | 30s | [setup__connector.md] |
| PDB `maxUnavailable` | 25% | [setup__connector.md] |
| `redaction.reloadInterval` / `REDACTION_RELOAD_INTERVAL` | 10s | [setup__connector.md; setup__redaction.md] |
| `OTEL_SERVICE_NAME` | `traversal-connector` | [setup__connector.md] |
| `otel.protocol` | `http/json` (chart 0.11.0+); `grpc` earlier | [setup__connector.md] |
| `otel.sidecar.enabled` | true | [setup__connector.md; setup__processor.md] |
| `UPSTREAM_TLS_VERIFY` | true | [setup__connector.md] |
| `TRAVERSAL_DISABLE_TELEMETRY` | false | [setup__connector.md] |
| `TRAVERSAL_TUNNELS_COUNT` | 2 (max 8) | [setup__connector.md] |
| `TRAVERSAL_PIPES_MAX` | 200 | [setup__connector.md] |
| `TRAVERSAL_PIPES_MAX_STREAMS` | 100 | [setup__connector.md] |
| Connector `fsGroup` (`podSecurityContext.fsGroup`) | 65532 | [setup__connector.md] |
| Processor `healthPort` | 3001 | [setup__processor.md] |
| Processor `logLevel` | empty, runs at `info` | [setup__processor.md; setup__processor-changelog.md] |
| Processor `logThroughput` | off | [setup__processor.md] |
| Processor `sqsAdapter.enabled` | off | [setup__processor.md] |
| Processor `sidecar.native` | true | [setup__processor.md] |
| Processor `sidecar.image` | `traversalext/alloy` | [setup__processor.md] |
| Processor Splunk HEC missing index | `splunk-hec` | [setup__processor.md] |
| Processor redaction default replacement | `[REDACTED]` | [setup__redaction.md] |
| Processor redaction refresh | 60 s plus up to 10 s jitter | [setup__redaction.md] |
| Processor field stats memory | 20 MiB (normal), 36 MiB (large) | [setup__processor.md] |
| Processor `OTEL_PROTO_VERSION` (test snippet) | `v1.7.0` | [setup__processor.md] |
| Processor Offline threshold | no health report for 15 minutes | [setup__processor-troubleshooting.md] |
| Processor field-stat send interval | hourly | [setup__processor.md] |
| Connector Docker stop timeout | 10 s (Docker default); set at least 16 s | [setup__connector.md] |
| Connector certificate validity | 1 year | [setup__connector.md] |
| Invite-only vs open access | Invite-only is "the default for most organizations" | [get-started__authentication.md] |
| SAML protocol binding | `HTTP-Redirect` | [get-started__authentication.md] |
| SAML signed auth request | `no` | [get-started__authentication.md] |
| SAML signing algorithm / digest | `RSA-SHA256` / `SHA256` | [get-started__authentication.md] |
| New integration connection access | Open | [setup__integration-access.md] |
| New user default role on domain join | Org member | [setup__roles-and-groups.md] |
| New service account role | Member | [setup__service-accounts.md] |
| Personal API key | Org member can create (some orgs: admins only) | [setup__roles-and-groups.md] |

### 12.4 Enumerations

| Enum | Values | Source |
|---|---|---|
| Connector status | Waiting for connection; Offline; Online | [setup__connector.md] |
| Connector health metric | Active tunnels; Requests (last hour); % successful | [setup__connector-troubleshooting.md] |
| Processor status | Online; Offline | [setup__processor.md] |
| Processor activity | Receiving data; Not receiving data; Processing failed; Backpressure | [setup__processor-troubleshooting.md] |
| Processor size | `normal`; `large` | [setup__processor.md] |
| Connector `ENV_LEVEL` | `production`; `development` | [setup__connector.md] |
| Connector `OTEL_EXPORTER_OTLP_PROTOCOL` | `grpc`; `http/protobuf` (gRPC); `http/json`; empty (HTTP) | [setup__connector.md] |
| Redaction rule type (Connector) | `regex`; `regex-structured-data` (required, no default) | [setup__redaction.md] |
| Redaction rule type (Processor) | `regex-structured-data` only (default) | [setup__redaction.md] |
| Access type (integration) | Open; Restricted | [setup__integration-access.md] |
| Organization access model | Invite-only; Open access (domain-based) | [get-started__authentication.md] |
| Roles | Org admin; Org member; Read-only member; Setup-only | [setup__roles-and-groups.md] |
| Service-account roles | Member; Admin | [setup__service-accounts.md] |
| Service-account key status | active; revoked | [setup__service-accounts.md] |
| Service-account account status | enabled; disabled; deleted | [setup__service-accounts.md] |
| SAML protocol binding | `HTTP-POST`; `HTTP-Redirect` | [get-started__authentication.md] |
| SAML signing algorithm | `RSA-SHA256`; `RSA-SHA1` | [get-started__authentication.md] |
| SAML digest algorithm | `SHA256`; `SHA1` | [get-started__authentication.md] |
| Splunk HEC response codes | 0 Success (200); 5 empty body (400); 6 no valid events or unreadable (400); 9 busy (503); 10 too many events (413) | [setup__processor.md] |
| Processor `size` for SQS | `normal` with adapter: 6 cores, 5 GiB; `large` with adapter: 11 cores, 11 GiB | [setup__processor.md] |
| Certificate CSR SAN form | `spiffe://traversal.com/tenant/<org-id>/<org-name>` (placeholders in the app-generated command; the Connector page writes `<org_id>`/`<org_name>`, the Processor page `<org-id>`/`<org-name>`) | [setup__connector.md; setup__processor.md] |

---

## 13. Items for the parent research synthesis

Short list of the facts most likely to matter, with sources, for other groups in the same study:

1. Connector is outbound-only, mTLS, no inbound rules, stateless. Health port the only listener in principle, but the Docker example publishes it (C14) [architecture__connector.md; setup__connector.md]
2. Processor ingests **logs only**, via HTTP 3000, OTLP 4317/4318, Splunk HEC on 3000, or SQS. Redaction rules are server-published, and an invalid rule rejects the whole configuration (running pods keep last good config) [setup__processor.md; setup__redaction.md]
3. Redaction is split: Connector uses host-scoped regex rules on responses, Processor uses field-scoped regex rules on values. Neither should be copied between components [setup__redaction.md]
4. Read-only by default for all integrations. Writes only with write-scope tokens or change-capable MCP tools; Slack and Teams are the only exception for writes (posting results) [responsible-use__security.md]
5. Access restriction is per connection instance. Workers and auto-triggers stop using a restricted connection unless their service account is selected on it [setup__integration-access.md]
6. Service accounts authenticate with API keys only, cannot sign in to the web app, and key revocation is permanent [setup__service-accounts.md]
7. Sign-in is by email domain match; SSO requires users to be explicitly assigned in the IdP; Entra requires admin consent [get-started__authentication.md]
8. Retention: Connector does not retain; Processor's field stats send hashes-based sketches only; usage telemetry never contains customer data (vendor claims) [architecture__connector.md; setup__processor.md; architecture__byoc.md]

---

## 14. Files read

All 18 files in `/tmp/cinipal-research/groups/T3/` were read in full:

1. `architecture__intro.md`
2. `architecture__single-tenant-saas.md`
3. `architecture__connector.md`
4. `architecture__byoc.md`
5. `get-started__authentication.md`
6. `responsible-use__security.md`
7. `responsible-use__data-privacy.md`
8. `setup__connector.md` (read in two parts)
9. `setup__connector-troubleshooting.md`
10. `setup__integration-access.md`
11. `setup__privatelink.md`
12. `setup__processor.md` (read in three parts)
13. `setup__processor-changelog.md`
14. `setup__processor-troubleshooting.md`
15. `setup__redaction.md`
16. `setup__roles-and-groups.md`
17. `setup__service-accounts.md`

Total: 18 files. No file was skipped or unreadable.

Links that point outside this group (for example the Sessions API, usage limits and the Microsoft Teams data-privacy page) were not followed and are marked as such where they occur.
