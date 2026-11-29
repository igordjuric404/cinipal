"""orders-sync: the fictional Acme demo service. The same process also plays the
payment-webhook service (its own log stream and its own metrics).

The world and its faults live in faults.py. This file holds the web API, the step
loop and the telemetry wiring. Contract: docs/build-spec.md section 4.1 and
docs/test-contract-cd.md section C.
"""

import asyncio
import json
import re
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, Request
from fastapi.responses import JSONResponse
from opentelemetry.metrics import Observation

from faults import STEP_S, Demo
from telemetry import ServiceLog, make_meter_provider

SERVICES = ("orders-sync", "payment-webhook")
SKU_RE = re.compile(r"^SKU-\d{1,6}$")

logs: dict[str, ServiceLog] = {}
demo: Demo | None = None
state = {"ready": False}


def emit(service: str, level: str, message: str, **attrs) -> None:
    logs[service].log(level, message, **attrs)


def write_history() -> None:
    """About 2 hours of older log lines, oldest first, flushed before live lines start.
    Loki accepts out-of-order lines only inside a window, so each stream goes in time order."""
    for service, ts, level, message, attrs in demo.history(time.time()):
        logs[service].log(level, message, ts_ns=int(ts * 1e9), **attrs)
    for log in logs.values():
        log.flush()


async def step_loop() -> None:
    while True:
        try:
            demo.step()
        except Exception as exc:  # keep the traffic running
            print(f"step loop error: {type(exc).__name__}: {exc}", flush=True)
        await asyncio.sleep(STEP_S)


async def startup() -> None:
    await asyncio.to_thread(write_history)
    emit("orders-sync", "INFO", "orders-sync started: mock history written, load generator on")
    state["ready"] = True
    asyncio.create_task(step_loop())


def gauge(meter, name: str, read, description: str) -> None:
    # No unit on purpose: Prometheus would add a unit suffix to the name.
    meter.create_observable_gauge(name, callbacks=[lambda _options: [Observation(read())]],
                                  description=description)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global demo
    for name in SERVICES:
        logs[name] = ServiceLog(name)
    demo = Demo(emit)
    providers = {name: make_meter_provider(name) for name in SERVICES}

    m = providers["orders-sync"].get_meter("orders-sync")
    gauge(m, "orders_sync_stale_price_ratio", demo.stale_price_ratio,
          "Share of price lookups in the last 10 s that served a stale price (0 to 1).")
    gauge(m, "orders_sync_price_cache_age_seconds", demo.price_cache_age,
          "Age of the data in the price cache, in seconds.")
    gauge(m, "orders_sync_supplier_sync_lag_seconds", demo.supplier_sync_lag,
          "Seconds since the slowest supplier feed was last in sync.")
    gauge(m, "orders_sync_request_error_ratio", demo.request_error_ratio,
          "Share of order API requests in the last 10 s that failed with a 5xx status (0 to 1).")
    gauge(m, "orders_sync_db_pool_usage_ratio", demo.db_pool_usage,
          "Highest share of connections in use over the database connection pools (0 to 1).")
    gauge(m, "orders_sync_queue_backlog", demo.queue_backlog,
          "Messages waiting in the order queue, all partitions.")

    w = providers["payment-webhook"].get_meter("payment-webhook")
    gauge(w, "payment_webhook_failure_ratio", demo.webhook_failure_ratio,
          "Share of payment provider callbacks in the last 10 s that were rejected (0 to 1).")

    asyncio.create_task(startup())
    yield
    for provider in providers.values():
        provider.shutdown()
    for log in logs.values():
        log.shutdown()


app = FastAPI(title="orders-sync (Acme demo)", lifespan=lifespan)


async def read_body(request: Request):
    """The JSON body, None when the body is empty. Raises ValueError on bad JSON."""
    raw = await request.body()
    if not raw.strip():
        return None
    return json.loads(raw)


@app.get("/healthz")
async def healthz():
    if not state["ready"]:
        return JSONResponse({"ok": False, "reason": "writing mock history"}, status_code=503)
    return {"ok": True}


@app.get("/prices/{sku}")
async def get_price(sku: str):
    if not SKU_RE.match(sku):
        return JSONResponse({"ok": False, "error": "unknown sku"}, status_code=404)
    return demo.price_lookup(sku)


# ---------------------------------------------------------------- admin (tests, make incident, the judge button)

@app.post("/admin/fault/random")
async def fault_random(dry: str = ""):
    """?dry=1: only name the kind it would pick, start nothing. Without dry: start one
    random fault with random parameters and say only that it started."""
    if dry not in ("", "0", "false"):
        return {"kind": demo.pick_kind()}
    demo.start_random()
    return {"started": True}


@app.post("/admin/fault/{kind}")
async def fault_start(kind: str, request: Request):
    """Body {"<param>": "<value>"} (optional). `nightly-price-import` is the old name of
    `stale-price-import` and still works, with or without a body."""
    try:
        body = await read_body(request)
    except ValueError:
        return JSONResponse({"ok": False, "error": "the body is not JSON"}, status_code=400)
    status, out = demo.start_fault(kind, body)
    return JSONResponse(out, status_code=status)


@app.get("/admin/state")
async def get_state():
    return demo.state()


@app.post("/admin/fix/{path}")
async def fix(
    path: str,
    request: Request,
    x_approved_by: str | None = Header(default=None, alias="X-Approved-By"),
    x_proposal_id: str | None = Header(default=None, alias="X-Proposal-Id"),
):
    """Body {"<param>": "<value>"}, or {} / empty for a fix without a parameter."""
    try:
        body = await read_body(request)
    except ValueError:
        body = "(not JSON)"
    status, out = demo.fix(path, {} if body is None else body, x_approved_by, x_proposal_id)
    return JSONResponse(out, status_code=status)


@app.get("/admin/audit")
async def get_audit():
    return demo.audit_list()


@app.post("/admin/reset")
async def reset():
    """Clears every fault and the audit list."""
    return demo.reset()
