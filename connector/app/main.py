"""Cinipal Slack connector: Bolt in Socket Mode plus a small HTTP API on 8070."""

import hmac
import os
import sys
import uuid

import uvicorn
from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler
from slack_bolt.request import BoltRequest
from slack_sdk import WebClient

from connectors.demo import ensure_demo_connections_for_store
from tools.registry import registry_for_store, seed_demo_tools

from . import audit, kb, metering
from .actor import actor_client_from_env
from .eventlog import EventLog
from .flow import Flow
from .judge import START_ACTION, JudgeButton
from .messages import redact
from .settings import register_usage_settings_routes
from .store import DEFAULT_ORG_ID, PostgresStore, database_url_from_env, migrate
from .store import investigations as store_investigations
from .store import knowledge as store_knowledge


def domain_guard(token: str) -> dict:
    """Hard rule 2: stop unless the token belongs to the test workspace."""
    domain = os.environ.get("SLACK_TEAM_DOMAIN", "").strip().removesuffix(".slack.com")
    if not domain:
        sys.exit("STOP: SLACK_TEAM_DOMAIN is empty.")
    if not token or not os.environ.get("SLACK_APP_TOKEN"):
        sys.exit("STOP: SLACK_BOT_TOKEN or SLACK_APP_TOKEN is empty.")
    try:
        auth = WebClient(token=token).auth_test().data
    except Exception as e:
        sys.exit(f"STOP: auth.test failed: {redact(e)}")
    if f"//{domain}.slack.com" not in auth.get("url", ""):
        sys.exit(f"STOP: the token belongs to {auth.get('url')}, not to {domain}.slack.com.")
    return auth


def build(auth: dict, store=None, org_id: str = DEFAULT_ORG_ID, actor_client=None):
    bot_token = os.environ["SLACK_BOT_TOKEN"]
    app = App(token=bot_token)
    if store is None:
        database_url = database_url_from_env()
        migrate.apply_migrations(database_url)
        store = PostgresStore(database_url)
    if actor_client is None:
        actor_client = actor_client_from_env()
    event_log_path = os.environ.get("EVENT_LOG_PATH", "/data/events.jsonl")
    try:
        if audit.import_legacy_on_first_start(store, org_id, event_log_path):
            print("audit import: the old event log was imported", flush=True)
    except Exception as e:  # incident response must still start; the next start tries again
        print(f"audit import failed: {redact(e)}", flush=True)
    events = EventLog(event_log_path, store=store, org_id=org_id)
    tool_registry = registry_for_store(store)
    ensure_demo_connections_for_store(store, org_id)
    seed_demo_tools(tool_registry, org_id)
    flow = Flow(
        app.client, auth["user_id"], auth.get("bot_id", ""), events,
        store=store, org_id=org_id, actor_client=actor_client, tool_registry=tool_registry,
    )
    # Feature D2: the judge button in #incidents (connector/app/judge.py).
    # At every end of a judge incident, the fix buttons of its channel stop working; a failed
    # investigate turn ends the judge incident at once.
    judge = JudgeButton(app.client, auth["user_id"], auth.get("bot_id", ""), events, on_end=flow.on_judge_end)
    flow.on_investigate_failed = judge.agent_failed
    flow.get_judge_starter = judge.starter_for_channel

    @app.event("channel_created")
    def on_channel_created(event):
        channel = event.get("channel") or {}
        judge.on_channel_created(channel)
        flow.on_channel_created(channel)

    # The judge button watches for the incident tool's "resolved" message. Fast, no Slack call.
    @app.event("message")
    def on_message(event):
        judge.on_message(event or {})

    # Events we get but do not use. A handler stops Bolt warnings.
    @app.event("member_joined_channel")
    def on_member_joined():
        pass

    # A question to the bot. Bolt acks the event; on_mention only posts "Looking..." and starts a thread.
    @app.event("app_mention")
    def on_mention(event, body):
        flow.on_mention(event or {}, body.get("_cinipal_event_source", "slack"))

    # ack() first, slow work in a thread. Never respond(): use chat.update.
    @app.action("approve_fix")
    def on_approve(ack, body):
        ack()
        flow.start(flow.on_click, body, True)

    @app.action("deny_fix")
    def on_deny(ack, body):
        ack()
        flow.start(flow.on_click, body, False)

    @app.action("approve_issue")
    def on_approve_issue(ack, body):
        ack()
        flow.start(flow.on_click, body, True)

    @app.action("deny_issue")
    def on_deny_issue(ack, body):
        ack()
        flow.start(flow.on_click, body, False)

    @app.action("unlink_issue")
    def on_unlink_issue(ack, body):
        ack()
        flow.start(flow.issues.on_unlink_click, body)

    @app.action("feedback_up")
    def on_feedback_up(ack, body):
        ack()
        flow.start(flow.feedback.on_click, body, "up")

    @app.action("feedback_down")
    def on_feedback_down(ack, body):
        ack()
        flow.start(flow.feedback.on_click, body, "down")

    @app.view("feedback_modal")
    def on_feedback_submit(ack, body, view):
        flow.feedback.on_submit(ack, body, view)

    @app.action("preflight_click")
    def on_preflight(ack, body):
        ack()
        flow.start(flow.on_preflight_click, body)

    # Feature B: the runbook draft. Only these clicks write to the knowledge base.
    @app.action("runbook_approve")
    def on_runbook_approve(ack, body):
        ack()
        flow.start(flow.runbooks.on_click, body, "approve")

    @app.action("runbook_edit")
    def on_runbook_edit(ack, body):
        ack()
        flow.start(flow.runbooks.on_click, body, "edit")

    @app.action("runbook_discard")
    def on_runbook_discard(ack, body):
        ack()
        flow.start(flow.runbooks.on_click, body, "discard")

    @app.view("runbook_edit_modal")
    def on_runbook_submit(ack, body, view):
        flow.runbooks.on_submit(ack, body, view)

    @app.command("/cinipal")
    def on_cinipal_command(ack, command, respond):
        ack()
        flow.start(flow.on_slash_command, command or {}, respond)

    # Feature D2: the judge button.
    @app.action(START_ACTION)
    def on_start_fake_incident(ack, body):
        ack()
        flow.start(judge.on_press, body)

    kb.knowledge_search_token()
    handler = SocketModeHandler(app, os.environ["SLACK_APP_TOKEN"])
    api = FastAPI()
    register_usage_settings_routes(api, store, org_id)

    @api.get("/healthz")
    def healthz():
        connected = handler.client.is_connected()
        body = {
            "ok": connected,
            "socket_mode": "connected" if connected else "disconnected",
            "bot_user_id": auth["user_id"],
            "team_domain": os.environ.get("SLACK_TEAM_DOMAIN", ""),
        }
        return JSONResponse(body, status_code=200 if connected else 503)

    @api.get("/internal/knowledge/search")
    def internal_knowledge_search(request: Request, q: str, limit: int = 5):
        expected = kb.knowledge_search_token()
        provided = request.headers.get("authorization", "")
        token = provided.removeprefix("Bearer ").strip() if provided.startswith("Bearer ") else ""
        if not expected or not token or not hmac.compare_digest(token.encode(), expected.encode()):
            raise HTTPException(status_code=401, detail="unauthenticated")
        return {"results": store_knowledge.search_documents(store, org_id, q, limit=limit)}

    @api.get("/events")
    def get_events(channel: str | None = None):
        return events.get(channel)

    @api.get("/runs/{run_id}/usage")
    def get_run_usage(run_id: str):
        try:
            uuid.UUID(run_id)
            is_uuid = True
        except ValueError:
            is_uuid = False
        if is_uuid:
            inv = store_investigations.get_investigation(store, org_id, run_id)
            summary = metering.get_run_usage(store, org_id, investigation_id=run_id)
            if inv is None and not summary["events"]:
                raise HTTPException(status_code=404, detail="run not found")
            return summary
        summary = metering.get_run_usage(store, org_id, incident_id=run_id)
        if not summary["events"]:
            raise HTTPException(status_code=404, detail="run not found")
        return summary

    @api.post("/test/slack-action")
    def test_slack_action(request: Request, payload: dict = Body(...)):
        if os.environ.get("E2E_TEST_HOOKS", "0") != "1":
            raise HTTPException(status_code=404, detail="test hooks are off")
        expected_token = os.environ.get("E2E_TEST_TOKEN", "").strip()
        if expected_token:
            provided = request.headers.get("X-Cinipal-Test-Token", "")
            if not provided or not hmac.compare_digest(provided.encode(), expected_token.encode()):
                raise HTTPException(status_code=404, detail="test hooks are off")
        kind = payload.get("type")
        if kind == "block_actions":
            payload["_cinipal_click_source"] = "test-hook"
        elif kind == "event_callback" and (payload.get("event") or {}).get("type") == "app_mention":
            payload["_cinipal_event_source"] = "test-hook"
        elif kind == "view_submission":
            payload["_cinipal_view_source"] = "test-hook"
        else:
            raise HTTPException(status_code=400, detail="type must be block_actions, view_submission, "
                                                        "or event_callback with app_mention")
        resp = app.dispatch(BoltRequest(mode="socket_mode", body=payload))
        return {"status": resp.status}

    return handler, api, judge


def main() -> None:
    auth = domain_guard(os.environ.get("SLACK_BOT_TOKEN", ""))
    print(f"connector: Slack guard passed for {auth.get('url')} as {auth.get('user_id')}", flush=True)
    database_url = database_url_from_env()
    applied = migrate.apply_migrations(database_url)
    print(f"connector: applied {len(applied)} migrations: {applied}", flush=True)
    store = PostgresStore(database_url)
    try:
        # Feature B: copy missing kb/ seed files into the cinipal-kb volume and import the volume once.
        print(kb.seed(store=store, org_id=DEFAULT_ORG_ID), flush=True)
    except Exception as e:
        print(f"KB seed failed: {type(e).__name__}: {e}", flush=True)
    handler, api, judge = build(auth, store=store)
    handler.connect()  # does not block; the HTTP server keeps the process alive
    judge.start()      # the start message in #incidents, then the watchdog (a thread)
    uvicorn.run(api, host="0.0.0.0", port=int(os.environ.get("CONNECTOR_PORT", "8070")))


if __name__ == "__main__":
    main()
