"""orders-sync: the fictional Acme demo service.

Story: the nightly price import resets the price cache. The cache then
warms up from yesterday's snapshot, so the service serves stale prices.
The one fix is a price cache rebuild.

See docs/build-spec.md section 4.1 for the contract.
"""

import asyncio
import random
import re
import secrets
import threading
import time
from collections import deque
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from fastapi import Body, FastAPI, Header
from fastapi.responses import JSONResponse
from opentelemetry.metrics import CallbackOptions, Observation

from telemetry import ServiceLog, make_meter_provider

# ---------------------------------------------------------------- settings

SKUS = [f"SKU-{1000 + i}" for i in range(1, 49)]
LOAD_PER_SECOND = 4            # price lookups per second from the load generator
RATIO_WINDOW_S = 10            # stale ratio = stale lookups / all lookups in this window
FAULT_STALE_SHARE = 0.9        # share of lookups that hit a stale entry during the fault
REFRESH_EVERY_S = 30           # normal cache refresh period
SNAPSHOT_AGE_S = 26 * 3600     # the snapshot the import loads is 26 hours old
HISTORY_S = 2 * 3600           # mock history length

# ---------------------------------------------------------------- state

lock = threading.Lock()
state = {
    "ready": False,
    "fault": False,
    "cache_built_at": time.time(),
    "cache_version": "",
}
window: deque = deque()  # (unix_ts, stale: bool)
audit: list = []

log_app: ServiceLog | None = None
log_webhook: ServiceLog | None = None


def today_version(ts: float | None = None) -> str:
    d = datetime.fromtimestamp(ts if ts is not None else time.time(), tz=timezone.utc)
    return "prices-" + d.strftime("%Y-%m-%d")


def yesterday_version() -> str:
    d = datetime.now(tz=timezone.utc) - timedelta(days=1)
    return "prices-" + d.strftime("%Y-%m-%d")


def current_price(sku: str) -> float:
    n = int(sku.split("-")[1])
    return round(9.90 + (n * 37) % 90, 2)


def old_price(sku: str) -> float:
    return round(current_price(sku) * 0.85, 2)


def stale_ratio() -> float:
    now = time.time()
    with lock:
        while window and window[0][0] < now - RATIO_WINDOW_S:
            window.popleft()
        total = len(window)
        stale = sum(1 for _, s in window if s)
    return stale / total if total else 0.0


def cache_age() -> float:
    with lock:
        return max(0.0, time.time() - state["cache_built_at"])


def fresh_cache() -> None:
    with lock:
        state["fault"] = False
        state["cache_built_at"] = time.time()
        state["cache_version"] = today_version()
        window.clear()


# ---------------------------------------------------------------- price logic


def lookup_price(sku: str) -> dict:
    """The business logic behind GET /prices/{sku}. The load generator calls it too."""
    start = time.perf_counter()
    with lock:
        fault = state["fault"]
        version = state["cache_version"]
        age = time.time() - state["cache_built_at"]
    stale = fault and random.random() < FAULT_STALE_SHARE
    price = old_price(sku) if stale else current_price(sku)
    with lock:
        window.append((time.time(), stale))
    ms = max(1, int((time.perf_counter() - start) * 1000) + random.randint(1, 4))
    log_app.log(
        "INFO",
        f"GET /prices/{sku} 200 price={price:.2f} EUR source=cache cache_version={version} {ms}ms",
        sku=sku, route="/prices/{sku}", status=200,
    )
    if stale:
        log_app.log(
            "WARN",
            f"stale price served sku={sku} served={price:.2f} expected={current_price(sku):.2f} "
            f"cache_version={version} cache_age_s={int(age)}",
            sku=sku, component="price-cache",
        )
    return {"sku": sku, "price": price, "currency": "EUR", "cache_version": version, "stale": stale}


# ---------------------------------------------------------------- background tasks


async def load_generator() -> None:
    while True:
        try:
            lookup_price(random.choice(SKUS))
        except Exception as exc:  # keep the load running
            print(f"load generator error: {exc}", flush=True)
        await asyncio.sleep(1 / LOAD_PER_SECOND)


async def cache_refresher() -> None:
    while True:
        await asyncio.sleep(REFRESH_EVERY_S)
        with lock:
            fault = state["fault"]
            version = state["cache_version"]
        if fault:
            log_app.log(
                "WARN",
                f"price-cache: refresh skipped, cache marked as loaded by nightly-price-import "
                f"(cache_version={version})",
                component="price-cache",
            )
        else:
            with lock:
                state["cache_built_at"] = time.time()
                state["cache_version"] = today_version()
            log_app.log(
                "INFO",
                f"price-cache: refresh ok entries={len(SKUS)} cache_version={today_version()}",
                component="price-cache",
            )


def tls_error_line() -> str:
    port = random.randint(40000, 60000)
    return (
        f"TLS handshake error from 10.20.4.17:{port}: remote error: tls: bad certificate "
        f"(peer=callbacks.psp.example.net)"
    )


async def payment_webhook_noise() -> None:
    """The false lead. Loud, constant, and not related to the fault."""
    while True:
        await asyncio.sleep(random.uniform(3, 8))
        log_webhook.log("ERROR", tls_error_line(), component="tls")
        if random.random() < 0.2:
            log_webhook.log("INFO", "webhook delivered event=payment.succeeded status=200")


def write_history() -> None:
    """Write about 2 hours of older log lines, oldest first.

    Loki accepts out-of-order lines only inside a window, so each stream is
    written in time order and flushed before live lines start.
    """
    now = time.time()
    start = now - HISTORY_S
    end = now - 60

    # orders-sync: one request line every 20 s, one cache refresh every 5 minutes.
    t = start
    next_refresh = start
    while t < end:
        sku = random.choice(SKUS)
        version = today_version(t)
        if t >= next_refresh:
            log_app.log(
                "INFO", f"price-cache: refresh ok entries={len(SKUS)} cache_version={version}",
                ts_ns=int(t * 1e9), component="price-cache",
            )
            next_refresh += 300
        log_app.log(
            "INFO",
            f"GET /prices/{sku} 200 price={current_price(sku):.2f} EUR source=cache "
            f"cache_version={version} {random.randint(1, 5)}ms",
            ts_ns=int(t * 1e9) + 1000, sku=sku, route="/prices/{sku}", status=200,
        )
        t += 20

    # payment-webhook: TLS errors every 15-35 s, some delivered lines.
    t = start
    while t < end:
        log_webhook.log("ERROR", tls_error_line(), ts_ns=int(t * 1e9), component="tls")
        if random.random() < 0.2:
            log_webhook.log(
                "INFO", "webhook delivered event=payment.succeeded status=200",
                ts_ns=int(t * 1e9) + 1000,
            )
        t += random.uniform(15, 35)

    log_app.flush()
    log_webhook.flush()


async def startup() -> None:
    await asyncio.to_thread(write_history)
    log_app.log("INFO", "orders-sync started: mock history written, load generator on")
    state["ready"] = True
    asyncio.create_task(load_generator())
    asyncio.create_task(cache_refresher())
    asyncio.create_task(payment_webhook_noise())


# ---------------------------------------------------------------- app


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global log_app, log_webhook
    log_app = ServiceLog("orders-sync")
    log_webhook = ServiceLog("payment-webhook")
    meter_provider = make_meter_provider()
    meter = meter_provider.get_meter("orders-sync")

    def ratio_cb(_options: CallbackOptions):
        yield Observation(stale_ratio())

    def age_cb(_options: CallbackOptions):
        yield Observation(cache_age())

    # No unit on purpose: Prometheus would add a unit suffix to the name.
    meter.create_observable_gauge(
        "orders_sync_stale_price_ratio", callbacks=[ratio_cb],
        description="Share of price lookups in the last 10 s that served a stale price (0 to 1).",
    )
    meter.create_observable_gauge(
        "orders_sync_price_cache_age_seconds", callbacks=[age_cb],
        description="Age of the data in the price cache, in seconds.",
    )

    fresh_cache()
    asyncio.create_task(startup())
    yield
    meter_provider.shutdown()
    log_app.shutdown()
    log_webhook.shutdown()


app = FastAPI(title="orders-sync (Acme demo)", lifespan=lifespan)


@app.get("/healthz")
async def healthz():
    if not state["ready"]:
        return JSONResponse({"ok": False, "reason": "writing mock history"}, status_code=503)
    return {"ok": True}


@app.get("/prices/{sku}")
async def get_price(sku: str):
    return lookup_price(sku)


BATCH_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")


@app.post("/admin/fault/nightly-price-import")
async def start_fault(params: dict | None = Body(default=None)):
    """Optional JSON body {"batch": "<id>"}: the import batch id in the log lines (random if absent)."""
    batch = (params or {}).get("batch") or "b-" + secrets.token_hex(3)
    if not isinstance(batch, str) or not BATCH_RE.match(batch):
        return JSONResponse({"ok": False, "error": "batch must be 1 to 64 of A-Z a-z 0-9 _ . -"}, status_code=400)
    run_id = "npi-" + datetime.now(tz=timezone.utc).strftime("%H%M%S")
    snapshot = yesterday_version()
    log_app.log("INFO", f"nightly-price-import: job started trigger=scheduler run_id={run_id} batch={batch}",
                component="price-import", run_id=run_id, batch=batch)
    log_app.log("INFO", f"nightly-price-import: fetched {len(SKUS)} price rows from supplier feed batch={batch}",
                component="price-import", run_id=run_id, batch=batch)
    log_app.log("WARN", f"price-cache: cache reset requested by nightly-price-import run_id={run_id} batch={batch}, "
                f"dropping {len(SKUS)} entries", component="price-cache", run_id=run_id, batch=batch)
    with lock:
        state["fault"] = True
        state["cache_built_at"] = time.time() - SNAPSHOT_AGE_S
        state["cache_version"] = snapshot
    log_app.log("INFO", "price-cache: cache cleared entries=0", component="price-cache")
    log_app.log("WARN", f"price-cache: warm-up loaded snapshot cache_version={snapshot} "
                f"(age 26h) entries={len(SKUS)}", component="price-cache")
    log_app.log("INFO", f"nightly-price-import: job finished status=ok rows={len(SKUS)} "
                f"run_id={run_id} batch={batch}", component="price-import", run_id=run_id, batch=batch)
    return {"ok": True, "fault": "nightly-price-import", "run_id": run_id, "batch": batch}


@app.post("/admin/fix/rebuild-price-cache")
async def fix_rebuild(
    x_approved_by: str | None = Header(default=None, alias="X-Approved-By"),
    x_proposal_id: str | None = Header(default=None, alias="X-Proposal-Id"),
):
    if not x_approved_by or not x_proposal_id:
        return JSONResponse(
            {"ok": False, "error": "headers X-Approved-By and X-Proposal-Id are required"},
            status_code=400,
        )
    log_app.log(
        "INFO",
        f"price-cache: rebuild started action=rebuild_price_cache approved_by={x_approved_by} "
        f"proposal_id={x_proposal_id}",
        component="price-cache", approved_by=x_approved_by, proposal_id=x_proposal_id,
    )
    fresh_cache()
    entry = {
        "ts": datetime.now(tz=timezone.utc).isoformat(),
        "action": "rebuild_price_cache",
        "approved_by": x_approved_by,
        "proposal_id": x_proposal_id,
    }
    with lock:
        audit.append(entry)
    log_app.log(
        "INFO",
        f"price-cache: rebuild done entries={len(SKUS)} cache_version={today_version()} "
        f"approved_by={x_approved_by}",
        component="price-cache", approved_by=x_approved_by, proposal_id=x_proposal_id,
    )
    return {"ok": True, **entry}


@app.get("/admin/audit")
async def get_audit():
    with lock:
        return list(audit)


@app.post("/admin/reset")
async def reset():
    fresh_cache()
    with lock:
        audit.clear()
    log_app.log("INFO", "admin: reset by test helper, fault off, cache fresh")
    return {"ok": True}
