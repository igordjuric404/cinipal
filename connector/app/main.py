"""Cinipal Slack connector: Bolt in Socket Mode plus a small HTTP API on 8070."""

import hmac
import os
import re
import sys
import uuid
from datetime import datetime
from functools import partial
from threading import Event, Thread

import uvicorn
from fastapi import Body, Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel
from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler
from slack_bolt.request import BoltRequest
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError
from starlette.concurrency import run_in_threadpool

from connectors.demo import DEFAULT_ORDERS_SYNC_URL, ensure_builtin_connections_for_store, execution_secret_store
from connectors.health import check_connections, health_period_s, request_health_checks, run_health_checks
from connectors.service import ConnectionService
from connectors.store import PostgresConnectionStore
from control.ingest.alerts import WebhookLimitExceeded, read_webhook_payload
from control.ingest.store import MemoryAlertStore, PostgresAlertStore
from gateway.http import EgressConfig
from secrets_store.store import secret_repo_for_store
from tools.registry import registry_for_store, seed_builtin_tools
from tools.server import ToolServer

from . import (
    approval_schedule, investigation_dispatch, kb, legacy_events, legacy_import, metering, retention,
    retention_schedule, setup_checklist, workflow,
)
from .paging import schedule as paging_schedule
from .actor import actor_client_from_env, org_approval_actor
from .alert_poller import AlertPollService, AlertPollSupervisor
from .approvals_api import router as approvals_router
from .eventlog import EventLog
from .flow import Flow
from .judge import START_ACTION, JudgeButton
from .knowledge_proposals import GENERALISE_MODAL_CALLBACK
from .messages import CONFIRM_ROOT_CAUSE_ACTION, TRIAGE_ESCALATE_ACTION, redact
from .postmortems_api import router as postmortems_router
from .policy import policy_store_for_store, seed_default_policies
from .skills import SkillInvalid, SkillStore, validate_name
from .skills_api import skills_router
from .store import DEFAULT_ORG_ID, PostgresStore, database_url_from_env, migrate, paging as paging_store
from .store import feedback as store_feedback
from .store import intake as store_intake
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


def require_knowledge_token(request: Request) -> None:
    expected = kb.knowledge_search_token()
    provided = request.headers.get("authorization", "")
    token = provided.removeprefix("Bearer ").strip() if provided.startswith("Bearer ") else ""
    if not expected or not token or not hmac.compare_digest(token.encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="unauthenticated")


def require_service_key(request: Request) -> None:
    key = os.environ.get("CINIPAL_CONNECTOR_SERVICE_KEY", "").strip()
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if (scheme.lower() != "bearer" or not key or not token.strip()
            or not hmac.compare_digest(token.strip().encode(), key.encode())):
        raise HTTPException(status_code=401, detail="Valid connector service key is required.")


class WebInvestigationActor(BaseModel):
    actor_id: uuid.UUID


class WebInvestigationFollowUp(WebInvestigationActor):
    request_key: uuid.UUID | None = None
    question: str


def _paging_token_loader(secret_store, org_id: str):
    def load(connection: dict) -> str:
        ref = (connection or {}).get("token_ref")
        if not ref or secret_store is None:
            return ""
        try:
            raw = secret_store.get_for_use(str(ref), "tool_server", org_id=org_id)
        except Exception:
            return ""
        return raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else str(raw)

    return load


def build(auth: dict, store=None, org_id: str = DEFAULT_ORG_ID, actor_client=None, connection_store=None,
          shutdown_event: Event | None = None):
    bot_token = os.environ["SLACK_BOT_TOKEN"]
    app = App(token=bot_token)
    if store is None:
        database_url = database_url_from_env()
        migrate.check_startup_schema(database_url)
        store = PostgresStore(database_url)
    if actor_client is None:
        actor_client = actor_client_from_env()
    event_log_path = os.environ.get("EVENT_LOG_PATH", "/data/events.jsonl")
    try:
        cutover = legacy_import.import_legacy_events(store, org_id, event_log_path)
        if cutover.status == "completed":
            print(
                f"legacy import: imported {cutover.verified_count} events from {event_log_path}",
                flush=True,
            )
    except Exception as e:  # incident response must still start; the next start tries again
        print(f"legacy import failed: {redact(e)}", flush=True)
    events = EventLog(event_log_path, store=store, org_id=org_id)
    tool_registry = registry_for_store(store)
    write_secrets = execution_secret_store(store)
    if write_secrets is not None and os.environ.get("CINIPAL_RUNTIME_DATABASE_URL", "").strip():
        write_secrets.crypto.verify_ready(org_id)
    if write_secrets is not None and getattr(store, "crypto", None) is None:
        store.crypto = write_secrets.crypto
    builtin_connections = ensure_builtin_connections_for_store(store, org_id, secret_store=write_secrets)
    seed_builtin_tools(tool_registry, org_id, connection_ids={row.name: row.id for row in builtin_connections})
    policy_store = policy_store_for_store(store)
    seed_default_policies(policy_store, org_id, registry=tool_registry)
    if connection_store is None and not getattr(store, "is_memory", False):
        connection_store = PostgresConnectionStore(store.database_url)
    checklist_default = os.environ.get("SETUP_CHECKLIST_DEFAULT_STATE", "open").strip().lower()
    if checklist_default == "closed":
        # The demo stack is pre-wired. Force the gate closed at every connector start so
        # make up/demo-ready keeps working even after a checklist experiment.
        setup_checklist.put_state(store, org_id, "closed")
    else:
        setup_checklist.ensure_state(store, org_id, checklist_default)
    setup_checklist.refresh_checklist(store, org_id, connection_store=connection_store)

    def load_paging_adapter():
        connection = paging_store.get_connection(store, org_id)
        if connection is None or connection.get("status") != "healthy":
            return None
        token = _paging_token_loader(write_secrets, org_id)(connection)
        return paging_schedule.adapter_for_connection(connection, token) if token else None

    flow = Flow(
        app.client, auth["user_id"], auth.get("bot_id", ""), events,
        store=store, org_id=org_id, actor_client=actor_client,
        tool_registry=tool_registry, policy_store=policy_store,
        secret_store=write_secrets, connection_store=connection_store,
        paging_adapter_loader=load_paging_adapter,
    )
    # Feature D2: the judge button in #incidents (connector/app/judge.py).
    # At every end of a judge incident, the fix buttons of its channel stop working; a failed
    # investigate turn ends the judge incident at once.
    demo_url = next(
        (row.config["base_url"] for row in builtin_connections if row.name == "orders-sync" and row.config.get("base_url")),
        DEFAULT_ORDERS_SYNC_URL,
    )
    judge = JudgeButton(app.client, auth["user_id"], auth.get("bot_id", ""), events, on_end=flow.on_judge_end,
                        orders_sync_url=demo_url, tasks=flow.tasks, channel_matcher=flow.channel_name_matches)
    flow.on_investigate_failed = judge.agent_failed
    flow.get_judge_starter = judge.starter_for_channel
    flow.tasks.on_judge_timer = judge.on_timer

    # M05-05: pull alert connections share the same database and M02 read boundary.
    alert_store = MemoryAlertStore() if store.is_memory else PostgresAlertStore(store)
    domains = tuple(part.strip() for part in os.environ.get(
        "TOOLS_EGRESS_ALLOW_LIST", "lgtm,orders-sync,localhost,127.0.0.1",
    ).split(",") if part.strip())
    job_tool_server = ToolServer(
        tool_registry=tool_registry,
        evidence_store=store,
        secret_store=write_secrets,
        connection_store=connection_store,
        egress_config=EgressConfig(domain_allow_list=domains, allow_all_domains=os.environ.get(
            "TOOLS_EGRESS_ALLOW_ALL", "",
        ).lower() in {"1", "true", "yes"}),
    )
    flow.alert_polls = AlertPollService(
        alert_store,
        org_id,
        connection_store=connection_store,
        investigation_store=store,
        tool_server=job_tool_server,
    )
    flow.alert_poll_supervisor = AlertPollSupervisor(
        store,
        org_id,
        alert_store,
        flow.tasks,
        scan_interval_s=float(os.environ.get("ALERT_POLL_SCAN_S", "15")),
    )

    # DBOS starts the interrupted workflows as soon as it launches, so everything they use is ready.
    if not store.is_memory and os.environ.get("CINIPAL_DISABLE_DBOS", "") != "1":
        approval_schedule.configure(flow)
        retention_schedule.configure(store, flow.org_id)
        paging_schedule.configure(store, flow.org_id, flow.post, token_loader=_paging_token_loader(write_secrets, org_id))
        workflow.init_dbos(os.environ.get("CINIPAL_DBOS_DATABASE_URL") or store.database_url)
        retention_schedule.start()
        approval_schedule.start()
        paging_schedule.start()
        if shutdown_event is not None:
            flow.start(investigation_dispatch.run, flow, shutdown_event)
    flow.alert_poll_supervisor.start()
    flow.tasks.resume()
    flow.retention = retention.RetentionManager(events)
    if store.is_memory:
        flow.retention.start_background()

    @app.event("channel_created")
    def on_channel_created(event):
        channel = event.get("channel") or {}
        judge.on_channel_created(channel)
        flow.on_channel_created(channel)

    # The judge button watches for "resolved"; investigation thread replies can yield corrections.
    @app.event("message")
    def on_message(event):
        judge.on_message(event or {})
        end_kind = judge.end_kind(event or {})
        channel = (event or {}).get("channel") or ""
        if end_kind == "archived":
            flow.close_investigations(channel)
            flow.record_agreement(channel, "channel_archived", {"how": "archived"})
            flow.start(flow.maybe_post_postmortem, channel)
        elif end_kind == "resolved":
            flow.record_agreement(channel, "incident_resolved", {"how": "resolved", "source": "judge"})
            flow.start(flow.maybe_post_postmortem, channel)
        if (event or {}).get("thread_ts"):
            flow.start(flow.on_investigation_reply, event)

    @app.event("member_joined_channel")
    def on_member_joined(event):
        flow.on_member_joined_channel(event or {})

    # A question to the bot. Bolt acks the event; on_mention only posts "Looking..." and starts a thread.
    @app.event("app_mention")
    def on_mention(event, body):
        flow.on_mention(event or {}, body.get("_cinipal_event_source", "slack"))

    # ack() first, slow work in a thread. Never respond(): use chat.update.
    @app.action(CONFIRM_ROOT_CAUSE_ACTION)
    def on_root_cause_confirm(ack, body):
        ack()
        flow.start(flow.on_root_cause_confirm, body)

    @app.action("approve_fix")
    def on_approve(ack, body):
        ack()
        flow.start(flow.on_click, body, True)

    @app.action("deny_fix")
    def on_deny(ack, body):
        ack()
        flow.start(flow.on_click, body, False)

    @app.action("dismiss_fix")
    def on_dismiss(ack, body):
        ack()
        flow.start(flow.dismiss_action, body)

    @app.action("preflight_click")
    def on_preflight(ack, body):
        ack()
        flow.start(flow.on_preflight_click, body)

    # M15-03: per-channel posting controls on the incident summary message.
    @app.action("setting_proactive")
    def on_setting_proactive(ack, body):
        ack()
        flow.start(flow.on_setting_click, body, "proactive_posting")

    @app.action("setting_pin")
    def on_setting_pin(ack, body):
        ack()
        flow.start(flow.on_setting_click, body, "pin_summary")

    @app.action("connect_integration")
    def on_connect_integration(ack, body):
        ack()
        flow.start(flow.on_connect_click, body)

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

    # M10-03: generic knowledge proposals (doc_edit, guidance_edit).
    @app.action("incident_resolve")
    def on_incident_resolve(ack, body):
        ack()
        flow.start(flow.on_resolve_click, body)

    @app.action("postmortem_edit")
    def on_postmortem_edit(ack, body):
        ack()
        flow.start(flow.on_postmortem_edit_click, body)

    @app.action("knowledge_proposal_approve")
    def on_knowledge_proposal_approve(ack, body):
        ack()
        flow.start(flow.knowledge_proposals.on_click, body, "approve")

    @app.action("knowledge_proposal_reject")
    def on_knowledge_proposal_reject(ack, body):
        ack()
        flow.start(flow.knowledge_proposals.on_click, body, "reject")

    @app.action("knowledge_proposal_full_text")
    def on_knowledge_proposal_full_text(ack, body):
        ack()
        flow.start(flow.knowledge_proposals.on_click, body, "full_text")

    @app.action("knowledge_proposal_generalise")
    def on_knowledge_proposal_generalise(ack, body):
        ack()
        flow.start(flow.knowledge_proposals.on_click, body, "generalise")

    @app.view(GENERALISE_MODAL_CALLBACK)
    def on_knowledge_proposal_generalise_submit(ack, body, view):
        flow.knowledge_proposals.on_generalise(ack, body, view)

    @app.action("memory_approve")
    def on_memory_approve(ack, body):
        ack()
        flow.start(flow.knowledge_proposals.on_click, body, "approve")

    @app.action("memory_reject")
    def on_memory_reject(ack, body):
        ack()
        flow.start(flow.knowledge_proposals.on_click, body, "reject")

    @app.action("memory_download")
    def on_memory_download(ack, body):
        ack()
        flow.start(flow.knowledge_proposals.on_click, body, "download")

    # M10-13: thumbs up / thumbs down feedback on investigation reports and chat answers.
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

    @app.action(TRIAGE_ESCALATE_ACTION)
    def on_triage_escalate(ack, body):
        ack()
        flow.start(flow.on_triage_escalate_click, body)

    @app.action("reinvestigate")
    def on_reinvestigate(ack, body):
        ack()
        flow.start(flow.reinvestigator.on_click, body)

    # M10-12: a new issue is created, and a link removed, only by a person's click.
    @app.action("issue_approve")
    def on_issue_approve(ack, body):
        ack()
        flow.start(flow.issues.on_proposal_click, body, True)

    @app.action("issue_dismiss")
    def on_issue_dismiss(ack, body):
        ack()
        flow.start(flow.issues.on_proposal_click, body, False)

    @app.action("issue_unlink")
    def on_issue_unlink(ack, body):
        ack()
        flow.start(flow.issues.on_unlink_click, body)

    @app.command("/cinipal")
    def on_cinipal_command(ack, command, respond):
        ack()
        flow.start(flow.on_slash_command, command or {}, respond)

    @app.command(re.compile(r"^/(?!cinipal$).+"))
    def on_skill_command(ack, command, respond):
        ack()
        flow.start(flow.on_skill_command, command or {}, respond)

    # Feature D2: the judge button.
    @app.action(START_ACTION)
    def on_start_fake_incident(ack, body):
        ack()
        flow.start(judge.on_press, body)

    # M17-10: Stop in-flight investigation turn and sub-agents.
    @app.action("stop_investigation")
    def on_stop_investigation(ack, body):
        ack()
        channel_id = (body.get("channel") or {}).get("id") or ""
        user_id = (body.get("user") or {}).get("id") or ""
        if channel_id and user_id:
            try:
                flow.stop_investigation(channel_id, actor_id=user_id)
            except PermissionError:
                pass

    kb.knowledge_search_token()
    handler = SocketModeHandler(app, os.environ["SLACK_APP_TOKEN"])
    api = FastAPI()
    api.include_router(approvals_router(flow))
    api.include_router(postmortems_router(flow))
    api.include_router(skills_router(SkillStore(store, org_id)))

    @api.post("/internal/knowledge/memories/{proposal_id}/{action}", dependencies=[Depends(require_service_key)])
    async def decide_memory_web(proposal_id: str, action: str, request: Request):
        if action not in ("approve", "reject"):
            raise HTTPException(status_code=404, detail="unknown memory decision")
        try:
            body = await request.json()
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid JSON") from None
        actor_id = str((body or {}).get("actor_id") or "").strip()
        actor_role = str((body or {}).get("actor_role") or "").strip()
        try:
            if action == "approve":
                prop = await run_in_threadpool(
                    flow.knowledge_proposals.approve_and_publish_web,
                    proposal_id, actor_id=actor_id, actor_role=actor_role,
                )
            else:
                prop = await run_in_threadpool(
                    flow.knowledge_proposals.reject_memory_web,
                    proposal_id, actor_id=actor_id, actor_role=actor_role,
                )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return prop

    @api.post("/internal/slack/channel-join", dependencies=[Depends(require_service_key)])
    def join_channel_from_web(body: dict):
        channel = body.get("channel")
        if not isinstance(channel, str) or not channel or len(channel) > 80:
            raise HTTPException(status_code=422, detail="A valid Slack channel ID is required.")
        try:
            details = app.client.conversations_info(channel=channel).get("channel") or {}
            if not flow.channel_name_matches(details.get("name") or ""):
                return {"ok": False, "error": "channel_outside_incident_policy"}
            reply = app.client.conversations_join(channel=channel)
            return {"ok": bool(reply.get("ok")), "error": ""}
        except SlackApiError as exc:
            return {"ok": False, "error": exc.response.get("error"), "needed": exc.response.get("needed")}

    @api.post("/hooks/channel-join")
    async def channel_join(request: Request):
        parts = request.headers.get("authorization", "").split()
        if (
            len(parts) != 2 or parts[0].lower() != "bearer"
            or not await run_in_threadpool(store_intake.verify_join_token, store, org_id, parts[1])
        ):
            raise HTTPException(status_code=401, detail="Invalid bearer token")
        try:
            body = await read_webhook_payload(request, limit=8192)
        except WebhookLimitExceeded as exc:
            raise HTTPException(status_code=413, detail=str(exc)) from None
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid JSON") from None
        cid = body.get("channelId") if isinstance(body, dict) else None
        if not isinstance(cid, str) or not cid.strip() or body.get("channelType") != "incident":
            raise HTTPException(status_code=400, detail="Expected channelId and channelType=incident")
        cid = cid.strip()
        try:
            await run_in_threadpool(flow.join, cid)
        except SlackApiError:
            raise HTTPException(status_code=502, detail="Slack could not join the channel") from None
        await run_in_threadpool(
            events.add, cid, "channel_seen",
            {"source": "channel_join_webhook", "channel_id": cid, "channel_type": "incident"},
        )
        return {"ok": True, "channelId": cid, "channelType": "incident"}

    @api.get("/healthz")
    def healthz(detail: str | None = None):
        connected = handler.client.is_connected()
        body = {
            "ok": connected,
            "socket_mode": "connected" if connected else "disconnected",
            "bot_user_id": auth["user_id"],
            "team_domain": os.environ.get("SLACK_TEAM_DOMAIN", ""),
        }
        if detail == "connections":
            slack_row = {
                "id": "slack",
                "name": "slack",
                "integration": "slack",
                "status": "healthy" if connected else "unhealthy",
                "last_health_at": None,
                "detail": "socket mode connected" if connected else "socket mode disconnected",
            }
            counts, connections = setup_checklist.connection_health_view(
                store, org_id, connection_store=connection_store, extra_rows=(slack_row,)
            )
            body["connections"] = counts
            body["connection_details"] = connections
        return JSONResponse(body, status_code=200 if connected else 503)

    @api.get("/readyz")
    def readyz():
        from gateway.health import check_readiness

        ok, body = check_readiness(
            slack_connected=handler.client.is_connected,
            loki_url=os.environ.get("LOKI_URL", "http://lgtm:3100"),
            prometheus_url=os.environ.get("PROM_URL") or os.environ.get("PROMETHEUS_URL", "http://lgtm:9090"),
            store=store,
        )
        return JSONResponse(body, status_code=200 if ok else 503)

    @api.get("/internal/knowledge/search")
    def internal_knowledge_search(request: Request, q: str, limit: int = 5):
        require_knowledge_token(request)
        return {"results": store_knowledge.search_documents(store, org_id, q, limit=limit)}

    @api.get("/internal/knowledge/skills/{name}")
    def internal_knowledge_skill(name: str, request: Request):
        """Read-only SKILL.md activation endpoint for agent containers. Supporting files are unreachable."""
        require_knowledge_token(request)
        try:
            validate_name(name)
            body = SkillStore(store, org_id).read_body(name)
        except SkillInvalid:
            body = None
        if body is None:
            raise HTTPException(status_code=404, detail="skill not found")
        return Response(content=body, media_type="text/markdown")

    @api.get("/events")
    def get_events(request: Request, channel: str | None = None):
        legacy_events.require_legacy_events_access(request, store, org_id)
        return events.get(channel)

    service_only = [Depends(require_service_key)]

    @api.get("/tasks", dependencies=service_only)
    def get_tasks(channel: str | None = None):
        """Background tasks, oldest first."""
        return [t for t in flow.tasks.list() if channel is None or t["payload"].get("channel") == channel]

    def web_investigation_actor(actor_id: uuid.UUID):
        actor = org_approval_actor(store, org_id, str(actor_id))
        if not actor.has_role():
            raise HTTPException(status_code=403, detail="An active organization member is required.")
        return actor

    @api.post("/investigations/{investigation_id}/stop", dependencies=service_only)
    @api.post("/api/v1/investigations/{investigation_id}/stop", dependencies=service_only)
    def stop_investigation(investigation_id: str, payload: WebInvestigationActor):
        actor = web_investigation_actor(payload.actor_id)
        try:
            result = flow.stop_investigation(
                investigation_id,
                actor_id=str(payload.actor_id),
                actor_role=actor.role,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if not result.get("ok") and result.get("message") == "nothing to stop":
            return JSONResponse(result, status_code=200)
        if result.get("status") == "stopping":
            return JSONResponse(result, status_code=202)
        return result

    @api.post("/api/v1/investigations/{investigation_id}/followups", dependencies=service_only)
    def api_followup(investigation_id: str, payload: WebInvestigationFollowUp):
        from .store.sessions import SessionCapacityError

        actor = web_investigation_actor(payload.actor_id)
        try:
            if payload.request_key is not None:
                from .follow_up_stop import queue_followup

                if not flow.workflow.use_dbos:
                    raise HTTPException(status_code=503, detail="The durable queue is unavailable.")
                row = queue_followup(
                    flow, investigation_id, question=payload.question, asked_by=str(payload.actor_id),
                    actor_role=actor.role, request_key=payload.request_key,
                )
                from fastapi.encoders import jsonable_encoder

                return JSONResponse(jsonable_encoder(row), status_code=202)
            return flow.follow_up(
                investigation_id, question=payload.question, asked_by=str(payload.actor_id), actor_role=actor.role
            )
        except SessionCapacityError as exc:
            raise HTTPException(
                status_code=429, detail=str(exc), headers={"Retry-After": str(exc.retry_after)},
            ) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="investigation not found") from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @api.get("/assessments", dependencies=service_only)
    def get_assessments(since: str | None = None):
        from .assessments import list_assessments

        return list_assessments(since=since)

    @api.get("/incidents/{incident_id}/scratchpad", dependencies=service_only)
    def get_incident_scratchpad(incident_id: str, investigation_id: str | None = None):
        from .scratchpad import read_scratchpad_with_citations

        row = read_scratchpad_with_citations(
            flow.store,
            flow.org_id,
            incident_id,
            investigation_id=investigation_id,
        )
        if row is None:
            raise HTTPException(status_code=404, detail="scratchpad not found")
        return row

    @api.get("/runs/{run_id}/usage", dependencies=service_only)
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

    @api.get("/feedback", dependencies=service_only)
    def get_feedback_signals(
        direction: str | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
    ):
        try:
            rows = store_feedback.list_feedback_signals(store, org_id, direction=direction, since=since, until=until)
        except store_feedback.FeedbackValidationError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"feedback": rows}

    @api.get("/investigations/{investigation_id}/feedback", dependencies=service_only)
    def get_investigation_feedback(
        investigation_id: str,
        include_history: bool = False,
        include_lineage: bool = False,
    ):
        if include_lineage:
            rows = store_feedback.list_feedback_for_lineage(
                store, org_id, investigation_id, include_history=include_history
            )
            lineage = store_feedback.get_investigation_lineage(store, org_id, investigation_id)
            return {
                "investigation_id": investigation_id,
                "lineage": lineage,
                "feedback": rows,
            }
        rows = store_feedback.list_feedback(
            store, org_id, investigation_id, include_history=include_history
        )
        return {
            "investigation_id": investigation_id,
            "feedback": rows,
        }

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
    if os.environ.get("CINIPAL_RUNTIME_DATABASE_URL"):
        from .backends import validate_production_backends

        validate_production_backends()
    auth = domain_guard(os.environ.get("SLACK_BOT_TOKEN", ""))
    print(f"connector: Slack guard passed for {auth.get('url')} as {auth.get('user_id')}", flush=True)
    database_url = database_url_from_env()
    applied = migrate.check_startup_schema(database_url)
    print(f"connector: applied {len(applied)} migrations: {applied}", flush=True)
    store = PostgresStore(database_url, pool_size=12)
    try:
        # Feature B: copy missing kb/ seed files into the cinipal-kb volume and import the volume once.
        print(kb.seed(store=store, org_id=DEFAULT_ORG_ID), flush=True)
    except Exception as e:
        print(f"KB seed failed: {type(e).__name__}: {e}", flush=True)
    stop = Event()
    handler, api, judge = build(auth, store=store, shutdown_event=stop)
    handler.connect()  # does not block; the HTTP server keeps the process alive
    judge.start()      # the start message in #incidents, then the watchdog (a thread)
    port = int(os.environ.get("CONNECTOR_PORT") or os.environ.get("HTTP_PORT") or "8070")
    service_key = os.environ.get("CINIPAL_CONNECTOR_SERVICE_KEY", "").strip()
    if service_key:
        check = partial(request_health_checks, os.environ.get("CINIPAL_CONTROL_URL") or "http://web:3100", service_key)
    else:
        service = ConnectionService(PostgresConnectionStore(database_url), None, secret_repo=secret_repo_for_store(store))
        check = partial(check_connections, service)
    health_worker = Thread(target=run_health_checks, args=(check, stop, health_period_s()), daemon=True)
    health_worker.start()
    try:
        uvicorn.run(api, host="0.0.0.0", port=port)
    finally:
        stop.set()
        store.close()


if __name__ == "__main__":
    main()
