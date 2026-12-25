---
id: M09-05
title: Datadog connection
epic: M09
priority: P1
status: todo
size: S
depends_on: [M09-01, M09-15]
reqs: [REQ-INT-204, REQ-KNW-178, REQ-KNW-179]
---

## Goal

Add a Datadog connector that needs an API key, an application key with the required scopes and a site domain, and that
returns metric values only when the application key can read timeseries.

## Current state

- No Datadog connector and no Datadog keys anywhere in the repo. `.env.example` has no Datadog variables.
- The agent reads metrics only through `agent/bin/cinipal-metrics` (Prometheus, `PROM_URL`).
- Datadog is listed as a P1 integration in the gap map (`docs/product/gaps/01-integrations-gaps.md`).

## Scope

- Connector plugin `datadog` (M02 interface), built on the official **`datadog-api-client`** SDK (D25 — do not hand-roll Datadog HTTP, auth, or pagination). `connection` block: `site` (domain), `api_key` and `app_key` as `secret_ref`
  values in the M09-01 credential store, `environment`.
- Site rule: accepts a domain such as `datadoghq.com` or `datadoghq.eu`; rejects anything with a scheme, a slash, a port or a
  path (REQ-KNW-179).
- Application key scopes checked at connect (health call), against the ten scopes listed in the reference schema:
  `apm_service_catalog_read`, `apm_api_catalog_read`, `apm_pipelines_read`, `apm_read`, `dashboards_read`, `metrics_read`,
  `monitors_read`, `timeseries_query`, `logs_read_data`, `events_read`. Missing any one: refused (REQ-KNW-178).
- Metric value tools (timeseries query) run only when the application key includes `metrics_read` and `timeseries_query`
  (REQ-INT-204). Without them the health check reports the connection as failed.
- Requires an API key, an application key and a site (REQ-INT-204). Keys never appear in logs or evidence (redaction from M06).

## Acceptance criteria

- [ ] A connection missing the API key, the application key or the site is refused (REQ-INT-204).
- [ ] An application key missing any of the ten scopes is refused at connect; the refusal names the missing scope (REQ-KNW-178).
- [ ] A timeseries tool returns values only when `metrics_read` and `timeseries_query` are present; otherwise it returns a clear refusal (REQ-INT-204).
- [ ] `site` accepts `datadoghq.com` and `datadoghq.eu`, and rejects `https://api.datadoghq.com` and `api.datadoghq.com/` (REQ-KNW-179).
- [ ] No key value appears in logs, errors or evidence.

## Tests

- Unit (`tests/test_datadog_connector.py`, new file): scope check with a fake key-scope response; site validator table; timeseries gate; redaction of a fake key.
- No network. Mocked HTTP only.
- `make test`, `make lint`.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-INT-204 | A Datadog connection shall require an API key and an application key and a site domain, and the application key shall include `metrics_read` and `timeseries_query` to return metric values. | R,T |
| REQ-KNW-178 | Require a Datadog application key with the ten listed scopes. | R |
| REQ-KNW-179 | Accept a Datadog `site` as a domain only, such as `datadoghq.com`, and reject a full URL. | R |

## Notes

- Datadog dashboards (part of REQ-KNW-007) are not in this ticket; they stay with M09-02 as partial work.
- Question: The ten-scope list comes from the reference schema (`docs/product/spec/01-integrations.md`, Datadog section). REQ-KNW-178 says "the ten listed scopes" without naming them. Confirm this is the intended list. **Default (applies unless the owner objects):** use the list in the reference schema (`docs/product/spec/01-integrations.md`).
- Cross-epic: Datadog monitors and events are for M05 (alert ingestion, Datadog webhook parser) and are not built here.
