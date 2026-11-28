# standin: stand-in incident tool

Status: written, **not run**. No Slack call and no container start was made yet.

It plays the incident tool. Grafana sends its webhook here. For each firing alert it opens a new public Slack channel `inc-<mmdd>-<hhmmss>-<alert>` (for the demo: `inc-1128-213000-stale-prices`), posts the alert (block_id `incident_alert`) and sets the topic `Status: investigating`. When Grafana sends "resolved", it posts `Alert resolved` (block_id `incident_resolved`) and sets the topic `Status: resolved`.

Slack token: `STANDIN_SLACK_BOT_TOKEN` (app "Incident Tool (stand-in)"). At start it calls `auth.test` and stops if the workspace URL is not `<SLACK_TEAM_DOMAIN>.slack.com`.

## Endpoints (port 8090)

| Endpoint | Effect |
|---|---|
| `POST /alert` | Grafana webhook. |
| `GET /incidents` | `[{alert, channel_id, channel_name, opened_at, resolved_at}]` |
| `POST /archive-old` | Archive all open `inc-` channels that this app made. |
| `GET /healthz` | 200 when ready. |

State: `/data/incidents.json` (named volume). It maps the alert fingerprint to the channel. A repeat "firing" for an open incident does nothing.

The alert message holds only the rule name, labels, value and start time. It does not post the annotations, so the message cannot give away the answer.

## Run

From the repo root (the root compose file includes this one):

    docker compose up -d --build standin

Alone, from this folder:

    docker compose -f compose.yml -p nucipal up -d --build

Try it with a fake alert:

    curl -s -XPOST localhost:8090/alert -H 'content-type: application/json' \
      -d '{"status":"firing","alerts":[{"status":"firing","fingerprint":"abc","labels":{"alertname":"StalePrices","service":"orders-sync","severity":"critical"},"values":{"A":0.71},"startsAt":"2026-11-28T21:30:00Z"}]}'
