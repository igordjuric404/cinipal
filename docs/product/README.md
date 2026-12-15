# Product research: Resolve AI and Traversal

What the two leading AI SRE products do, in full detail, and what Cinipal lacks. Researched 15 Dec 2026.

## Read in this order

1. [competitor-spec.md](competitor-spec.md): a short overview of both products (one page per area).
2. [gap-blueprint.md](gap-blueprint.md): the master gap analysis and build plan for this repo.
3. `spec/`: the deep spec, one file per product area, both products side by side, then numbered requirements.
4. `gaps/`: one gap map per area. Every requirement with Cinipal's status, priority and what to build.
5. `research/`: the raw extraction, one file per slice of source pages, with page-level citations.

The build plan, tickets and tracker made from this research are in [docs/plan/](../plan/PLAN.md).

## Area specs and gap maps

| # | Area | Spec | Requirements | Gap map |
|---|---|---|---|---|
| 01 | Integrations and connectors | [spec](spec/01-integrations.md) | 302 `REQ-INT` | [gaps](gaps/01-integrations-gaps.md) |
| 02 | Deployment, gateways, data security | [spec](spec/02-deployment-data-security.md) | 233 `REQ-DEP` | [gaps](gaps/02-deployment-data-security-gaps.md) |
| 03 | Investigation engine, agent runtime, models, evals | [spec](spec/03-investigation-engine.md) | 220 `REQ-ENG` | [gaps](gaps/03-investigation-engine-gaps.md) |
| 04 | Workflows: on-call, incidents, actions, tasks, issues, change risk | [spec](spec/04-workflows.md) | 183 `REQ-WF` | [gaps](gaps/04-workflows-gaps.md) |
| 05 | Knowledge, memory, learning, world model | [spec](spec/05-knowledge-learning.md) | 200 `REQ-KNW` | [gaps](gaps/05-knowledge-learning-gaps.md) |
| 06 | Interfaces: web, Slack, Teams, MCP, REST, plugins | [spec](spec/06-interfaces-apis.md) | 305 (`REQ-WEB/SLK/TMS/MCP/API/PLG/ADM/CLI/GEN`) | [gaps](gaps/06-interfaces-apis-gaps.md) |
| 07 | Governance: permissions, approvals, audit, identity | [spec](spec/07-governance-identity.md) | 289 `REQ-GOV` | [gaps](gaps/07-governance-identity-gaps.md) |
| 08 | Visibility, analytics, usage, billing, market | [spec](spec/08-visibility-commercial-market.md) | 183 `REQ-VIS` | [gaps](gaps/08-visibility-commercial-gaps.md) |
| | **Total** | about 13 800 lines | **1 915** | about 2 570 lines |

Each spec has four parts: A capability tree with every setting, limit, field and step; B side-by-side table;
C contradictions and unknowns; D requirements tagged `[R]`, `[T]` or `[R,T]`.

## Research files

| File | Source slice |
|---|---|
| [resolve-01](research/resolve-01-core-workflows.md) | Docs: investigations, modes, Primary On-Call, incident channels, chats, tasks, issues, apps, skills, team knowledge, limits, billing |
| [resolve-02](research/resolve-02-governance-security-surfaces.md) | Docs: tool permissions, audit logs, security, redaction, secrets, SSO/SCIM, teams API, Slack, Teams, MCP server, REST API, plugins |
| [resolve-03](research/resolve-03-satellite-infra-code-integrations.md) | Docs: Satellite (Helm, AKS, ECS), Git/GitHub, AWS, GCP, Azure, Kubernetes, DNS Tap, on-prem sources, MCP client, Temporal |
| [resolve-04](research/resolve-04-observability-paging-knowledge-integrations.md) | Docs: every observability, paging, ticketing, knowledge and feature-flag integration |
| [resolve-05](research/resolve-05-site-product-1.md), [06](research/resolve-06-site-product-2.md) | Marketing site: product, labs (SRE-1), pricing, enterprise, security, customers, prompt library |
| [resolve-07](research/resolve-07-blog-1.md), [08](research/resolve-08-blog-2.md), [09](research/resolve-09-blog-3-news-webinars.md) | Every blog post, news item, webinar and event page |
| [traversal-01](research/traversal-01-using-traversal.md) | Docs: investigations, results, workers, actions, knowledge bank, post-mortems, Slack, Teams, MCP, usage limits |
| [traversal-02](research/traversal-02-api-and-changelog.md) | API docs, OpenAPI spec, the full changelog (88 entries) |
| [traversal-03](research/traversal-03-architecture-setup-security.md) | Docs: architecture, single-tenant, BYOC, Connector, Processor, PrivateLink, redaction, roles, service accounts, auth, privacy |
| [traversal-04](research/traversal-04-integrations.md) | Docs: every integration page |
| [traversal-05](research/traversal-05-site-product.md) | Marketing site: platform, capabilities, surfaces, workers, customers, comparisons, security |
| [traversal-06](research/traversal-06-blog-1.md) … [10](research/traversal-10-blog-5.md) | Every blog post |

## Method and limits

- Sources: all 114 Resolve doc pages and all 89 Traversal doc pages (from each site's `llms.txt`), the
  Traversal OpenAPI file, and every page in both marketing sitemaps (246 + 190 pages). The pages were
  downloaded once and read from disk, so nothing was sampled.
- Three passes, all run by Haiku agents: extraction of each source slice, then merging by area, then gap
  mapping against this repo's code. 11 random facts were spot-checked against the raw pages and all matched.
- Not covered: hands-on product use, gated documents (SOC 2 reports, pentests), demo videos, independent
  reviews or press (web search was not available). Every number is a vendor claim.
- The vendors contradict themselves in many places. Each spec lists them in Part C and keeps both versions.
- Some citations in the merged specs point to approximate section numbers. The research files cite the exact
  source page.
