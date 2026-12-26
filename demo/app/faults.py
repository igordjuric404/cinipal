"""The fictional Acme world behind the demo: orders-sync, payment-webhook, and the faults
they can have. Pure Python: no web server and no OpenTelemetry here. main.py drives it
with the real clock and a log function; a test can drive it with a fake clock.

One container plays two services. Each log line goes to one of them:
- orders-sync: prices (price-cache, price-import, supplier-sync), the order API
  (orders-api), the database pools (database), feature flags, the order queue.
- payment-webhook: callbacks from the payment provider.

Each fault has: a parameter (random when the caller gives none), log lines that carry
the parameter value, symptoms in the metrics, and one unrelated warning from another
component that starts at the same time. The log lines show symptoms only. They never
name the fault or its fix.
"""

import random
import re
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Callable

PARAM_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")  # whole value only: use fullmatch

STEP_S = 0.25              # one step: one price lookup and one order request
RATIO_WINDOW_S = 10        # the ratio metrics count the last 10 s
SKUS = [f"SKU-{1000 + i}" for i in range(1, 49)]
FEED_SKUS = set(SKUS[:24])  # the SKUs of the biggest supplier feed
IMPORT_STALE_SHARE = 0.9   # share of lookups that hit a stale entry after the import reset
SNAPSHOT_AGE_S = 26 * 3600  # the snapshot the import loads is 26 hours old
POOL_MAX = 50
QUEUE_PARTITIONS = 3
QUEUE_INFLOW = 6.0         # messages per second per partition
STUCK_PARTITION = 2
HISTORY_S = 2 * 3600

# kind -> the name of its parameter. The fix that heals it is in HEALS.
KINDS: dict[str, str] = {
    "stale-price-import": "batch",
    "supplier-rate-limit": "supplier",
    "supplier-outage": "supplier",
    "db-pool-exhausted": "pool",
    "bad-feature-flag": "flag",
    "queue-consumer-stuck": "consumer",
    "webhook-key-rotated": "key_id",
}
ALIASES = {"nightly-price-import": "stale-price-import"}

# fix path -> the one parameter it takes (None: no parameter).
FIXES: dict[str, str | None] = {
    "rebuild-price-cache": None,
    "lower-sync-rate": "supplier",
    "restart-worker-pool": "pool",
    "disable-flag": "flag",
    "restart-consumer": "consumer",
    "reload-signing-key": "key_id",
}
# fix path -> the kind it heals (with the fault's own parameter value).
HEALS: dict[str, str] = {
    "rebuild-price-cache": "stale-price-import",
    "lower-sync-rate": "supplier-rate-limit",
    "restart-worker-pool": "db-pool-exhausted",
    "disable-flag": "bad-feature-flag",
    "restart-consumer": "queue-consumer-stuck",
    "reload-signing-key": "webhook-key-rotated",
}

BASE_FEEDS = ("alpina-foods", "baltic-dairy", "costa-fresh")
BASE_POOLS = ("orders-main", "orders-reports")
BASE_CONSUMERS = ("order-consumer-a", "order-consumer-b", "order-consumer-c")
BASE_FLAGS = {"fast_shipping_badge": True, "gift_wrap_option": False}
NORMAL_RATE = 600          # calls per minute to a supplier feed
FEED_LIMIT = 300           # what a throttled feed allows
LOWER_RATE = 240

_FEED_NAMES = ("freshfield", "agrolux", "nordmilk", "sunvale", "pastaria", "kaffeehaus", "olivera",
               "berrylane", "grainhouse", "seabright", "meadowco", "fruitpoint")
_FLAG_NAMES = ("new_checkout_pricing", "tax_engine_v2", "bundle_discounts", "smart_rounding",
               "express_quote", "multi_currency_cart", "loyalty_points_calc", "split_shipping")

# Every period in seconds (low, high). A task runs again after a random time in that range.
EVERY = {
    "refresh": (30, 30),       # price cache refresh
    "sync_round": (30, 30),    # supplier-sync summary
    "summaries": (10, 10),     # orders-api, payment-webhook, order-queue summaries
    "queue": (1, 1),           # order queue backlog update
    "noise": (12, 20),         # harmless warnings
    "tls": (3, 8),             # the known TLS handshake errors of payment-webhook
    "fault_lines": (4, 6),     # repeated symptom lines of the active faults
    "side_warnings": (8, 14),  # the unrelated warning that starts with each fault
}

LogFn = Callable[..., None]   # log(service, level, message, ts=None, **attrs)


def iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat(timespec="seconds")


def day_version(ts: float, days_back: int = 0) -> str:
    d = datetime.fromtimestamp(ts, tz=timezone.utc) - timedelta(days=days_back)
    return "prices-" + d.strftime("%Y-%m-%d")


def current_price(sku: str) -> float:
    n = int(sku.split("-")[1])
    return round(9.90 + (n * 37) % 90, 2)


def old_price(sku: str) -> float:
    return round(current_price(sku) * 0.85, 2)


def valid_value(value) -> bool:
    return isinstance(value, str) and bool(PARAM_RE.fullmatch(value))


@dataclass
class Fault:
    kind: str
    params: dict
    started_at: float
    data: dict = field(default_factory=dict)

    @property
    def value(self) -> str:
        return self.params[KINDS[self.kind]]


class Demo:
    """All state of the demo world. Every public method takes the lock."""

    def __init__(self, log: LogFn, clock: Callable[[], float] = time.time, rng: random.Random | None = None):
        self._log = log
        self.clock = clock
        self.rng = rng or random.Random()
        self.lock = threading.RLock()
        self.old_kid = self._hex(12)        # the signing key payment-webhook has loaded
        self.next_at: dict[str, float] = {}
        self.noise_i = 0
        self.steps = 0
        self._reset_state()

    # ---------------------------------------------------------------- helpers

    def _hex(self, n: int) -> str:
        return f"{self.rng.getrandbits(4 * n):0{n}x}"

    def log(self, service: str, level: str, message: str, component: str | None = None, **attrs) -> None:
        if component:
            attrs["component"] = component
        self._log(service, level, message, **attrs)

    def app(self, level: str, component: str, message: str, **attrs) -> None:
        self.log("orders-sync", level, message, component, **attrs)

    def hook(self, level: str, message: str, component: str = "payment-webhook", **attrs) -> None:
        self.log("payment-webhook", level, message, component, **attrs)

    def random_value(self, param: str) -> str:
        r = self.rng
        if param == "batch":
            return "b-" + self._hex(6)
        if param == "supplier":
            return f"{r.choice(_FEED_NAMES)}-{r.randint(10, 999)}"
        if param == "pool":
            return f"orders-primary-{r.randint(2, 99)}"
        if param == "flag":
            return f"{r.choice(_FLAG_NAMES)}_{r.randint(2, 40)}"
        if param == "consumer":
            return f"order-consumer-{r.randint(2, 99)}"
        if param == "key_id":
            return self._hex(12)
        raise KeyError(param)

    def _reset_state(self) -> None:
        now = self.clock()
        self.faults: dict[str, Fault] = {}
        self.audit: list[dict] = []
        self.prices: deque = deque()      # (ts, stale)
        self.orders: deque = deque()      # (ts, failed)
        self.hooks: deque = deque()       # (ts, failed)
        self.cache_built_at = now
        self.cache_version = day_version(now)
        self.feed_rate = {f: NORMAL_RATE for f in BASE_FEEDS}
        self.last_sync_round = now
        self.flags = dict(BASE_FLAGS)
        self.keys = {self.old_kid}
        self.consumers = list(BASE_CONSUMERS)
        self.backlog = [float(self.rng.randint(0, 5)) for _ in range(QUEUE_PARTITIONS)]
        self.draining = False
        self.counts = {"orders": 0, "orders_failed": 0, "hooks": 0, "hooks_failed": 0, "slow": 0}
        self.last_error_log = 0.0
        self.last_hook_log = 0.0
        self.evt = self.rng.randint(40000, 90000)

    def _feed_fault(self) -> Fault | None:
        return self.faults.get("supplier-rate-limit") or self.faults.get("supplier-outage")

    @staticmethod
    def _ratio(window: deque, now: float) -> float:
        while window and window[0][0] < now - RATIO_WINDOW_S:
            window.popleft()
        return sum(1 for _, bad in window if bad) / len(window) if window else 0.0

    # ---------------------------------------------------------------- metrics (read by the exporter thread)

    def stale_price_ratio(self) -> float:
        with self.lock:
            return self._ratio(self.prices, self.clock())

    def request_error_ratio(self) -> float:
        with self.lock:
            return self._ratio(self.orders, self.clock())

    def webhook_failure_ratio(self) -> float:
        with self.lock:
            return self._ratio(self.hooks, self.clock())

    def queue_backlog(self) -> float:
        with self.lock:
            return float(int(sum(self.backlog)))

    def price_cache_age(self) -> float:
        with self.lock:
            return max(0.0, self.clock() - self.cache_built_at)

    def supplier_sync_lag(self) -> float:
        with self.lock:
            now = self.clock()
            f = self._feed_fault()
            if f:
                return max(0.0, now - f.started_at + 30)
            return max(0.0, now - self.last_sync_round)

    def db_pool_usage(self) -> float:
        with self.lock:
            if "db-pool-exhausted" in self.faults:
                return 1.0
            return round(0.16 + 0.04 * self.rng.random(), 3)

    # ---------------------------------------------------------------- the business traffic

    def price_lookup(self, sku: str | None = None) -> dict:
        """GET /prices/{sku}. The step loop calls it 4 times a second."""
        with self.lock:
            now = self.clock()
            sku = sku or self.rng.choice(SKUS)
            imp, feed = self.faults.get("stale-price-import"), self._feed_fault()
            stale = bool(imp and self.rng.random() < IMPORT_STALE_SHARE) or bool(feed and sku in FEED_SKUS)
            price = old_price(sku) if stale else current_price(sku)
            version = self.cache_version
            ms = self.rng.randint(1, 5)
            self.app("INFO", "orders-api",
                     f"GET /prices/{sku} 200 price={price:.2f} EUR source=cache cache_version={version} {ms}ms",
                     sku=sku, route="/prices/{sku}", status=200)
            if stale and imp:
                self.app("WARN", "price-cache",
                         f"stale price served sku={sku} served={price:.2f} expected={current_price(sku):.2f} "
                         f"cache_version={version} cache_age_s={int(now - self.cache_built_at)}", sku=sku)
            elif stale and feed:
                self.app("WARN", "price-cache",
                         f"stale price served sku={sku} served={price:.2f} cache_version={version} "
                         f"feed={feed.value} last_feed_update_s={int(now - feed.started_at + 30)}", sku=sku)
            self.prices.append((now, stale))
            return {"sku": sku, "price": price, "currency": "EUR", "cache_version": version, "stale": stale}

    def order_request(self) -> None:
        now = self.clock()
        route = "/checkout/quote" if self.rng.random() < 0.6 else "/orders"
        db, flag = self.faults.get("db-pool-exhausted"), self.faults.get("bad-feature-flag")
        err = None
        if db and self.rng.random() < 0.85:
            err = f"POST {route} 503 timeout after 5000ms waiting for a db connection, pool={db.value}"
        elif flag and route == "/checkout/quote" and self.flags.get(flag.value):
            err = f"POST {route} 500 KeyError: 'tax_region' in quote pricing, flag {flag.value} is on"
        self.orders.append((now, err is not None))
        self.counts["orders"] += 1
        if err:
            self.counts["orders_failed"] += 1
            if now - self.last_error_log >= 1.0:
                self.last_error_log = now
                self.app("ERROR", "orders-api", f"orders-api: {err}", route=route)

    def webhook_delivery(self) -> None:
        now = self.clock()
        kf = self.faults.get("webhook-key-rotated")
        failed = bool(kf and kf.value not in self.keys)
        self.hooks.append((now, failed))
        self.counts["hooks"] += 1
        self.evt += 1
        if failed:
            self.counts["hooks_failed"] += 1
            if now - self.last_hook_log >= 1.0:
                self.last_hook_log = now
                self.hook("ERROR", f"payment-webhook: callback id=evt-{self.evt} type=payment.succeeded rejected "
                                   f"with HTTP 401: signature check failed, kid={kf.value} is not in the local key "
                                   f"set (loaded: kid={self.old_kid})")

    # ---------------------------------------------------------------- the step loop

    def step(self) -> None:
        """One step (STEP_S seconds of traffic) plus every periodic task that is due."""
        with self.lock:
            now = self.clock()
            self.steps += 1
            self.price_lookup()
            self.order_request()
            if self.steps % 2 == 0:
                self.webhook_delivery()
            for name, (lo, hi) in EVERY.items():
                due = self.next_at.get(name)
                if due is None:
                    self.next_at[name] = now + self.rng.uniform(lo, hi)
                elif now >= due:
                    self.next_at[name] = now + self.rng.uniform(lo, hi)
                    getattr(self, "_every_" + name)(now)

    def _every_refresh(self, now: float) -> None:
        imp, feed = self.faults.get("stale-price-import"), self._feed_fault()
        if imp:
            self.app("WARN", "price-cache", f"price-cache: refresh skipped, cache marked as loaded by "
                                            f"nightly-price-import (cache_version={self.cache_version})")
            return
        self.cache_built_at = now
        self.cache_version = day_version(now)
        if feed:
            self.app("INFO", "price-cache", f"price-cache: refresh ok entries={len(SKUS)} cache_version="
                                            f"{self.cache_version}, {len(FEED_SKUS)} entries kept, no new data "
                                            f"from feed={feed.value}")
        else:
            self.app("INFO", "price-cache",
                     f"price-cache: refresh ok entries={len(SKUS)} cache_version={self.cache_version}")

    def _every_sync_round(self, now: float) -> None:
        feed = self._feed_fault()
        rows = self.rng.randint(8, 40)
        self.last_sync_round = now
        if feed:
            self.app("INFO", "supplier-sync", f"supplier-sync: sync round done, {rows} price rows updated, "
                                              f"feed={feed.value} failed")
        else:
            self.app("INFO", "supplier-sync", f"supplier-sync: sync round ok, {rows} price rows updated")

    def _every_summaries(self, now: float) -> None:
        c = self.counts
        slow = bool(self.faults.get("db-pool-exhausted"))
        p95 = self.rng.randint(4800, 5100) if slow else self.rng.randint(25, 60)
        self.app("INFO", "orders-api", f"orders-api: {c['orders']} order requests in the last 10s, "
                                       f"{c['orders_failed']} failed, p95 {p95}ms")
        ok = c["hooks"] - c["hooks_failed"]
        self.hook("INFO", f"payment-webhook: {c['hooks']} callbacks in the last 10s, {ok} accepted, "
                          f"{c['hooks_failed']} rejected")
        stuck = "queue-consumer-stuck" in self.faults
        active = QUEUE_PARTITIONS - (1 if stuck else 0)
        self.app("INFO", "order-queue", f"order-queue: backlog {int(sum(self.backlog))} messages, "
                                        f"{active} of {QUEUE_PARTITIONS} consumers committing")
        for k in c:
            c[k] = 0

    def _every_queue(self, now: float) -> None:
        stuck = self.faults.get("queue-consumer-stuck")
        for i in range(QUEUE_PARTITIONS):
            inflow = QUEUE_INFLOW + self.rng.uniform(-0.5, 0.5)
            if i == STUCK_PARTITION and stuck:
                self.backlog[i] += inflow
            elif i == STUCK_PARTITION and self.draining:
                self.backlog[i] = max(0.0, self.backlog[i] + inflow - max(40.0, 0.08 * self.backlog[i]))
                if self.backlog[i] <= 8:
                    self.draining = False
                    self.app("INFO", "order-queue",
                             f"order-queue: consumer {self.consumers[i]} caught up on partition {i}")
            else:
                self.backlog[i] = float(self.rng.randint(0, 6))

    _NOISE = (
        ("orders-sync", "orders-api", lambda s: f"orders-api: slow request GET /prices/{s.rng.choice(SKUS)} "
                                                f"took {s.rng.randint(600, 950)}ms"),
        ("payment-webhook", "payment-webhook",
         lambda s: f"payment-webhook: duplicate callback ignored id=evt-{s.rng.randint(10000, 99999)} "
                   f"type=payment.succeeded"),
        ("orders-sync", "order-queue", lambda s: f"order-queue: message ord-{s.rng.randint(10000, 99999)} "
                                                 f"redelivered after ack timeout (attempt 2)"),
        ("orders-sync", "supplier-sync", lambda s: f"supplier-sync: {s.rng.randint(1, 4)} price rows with an "
                                                   f"unknown currency skipped"),
        ("orders-sync", "feature-flags", lambda s: f"feature-flags: unknown flag promo_banner asked by client "
                                                   f"web-{s.rng.randint(1, 9)}, default off used"),
    )

    def _every_noise(self, now: float) -> None:
        service, component, make = self._NOISE[self.noise_i % len(self._NOISE)]
        self.noise_i += 1
        self.log(service, "WARN", make(self), component)

    def _every_tls(self, now: float) -> None:
        self.hook("ERROR", tls_line(self.rng), component="tls")

    # ---------------------------------------------------------------- faults

    def pick_kind(self) -> str:
        with self.lock:
            return self.rng.choice(list(KINDS))

    def state(self) -> dict:
        with self.lock:
            return {"faults": [{"kind": f.kind, "params": dict(f.params), "started_at": iso(f.started_at)}
                               for f in self.faults.values()]}

    def start_fault(self, kind: str, body: dict | None) -> tuple[int, dict]:
        """POST /admin/fault/{kind}. Body {"<param>": "<value>"}; a random value when absent."""
        kind = ALIASES.get(kind, kind)
        if kind not in KINDS:
            return 404, {"ok": False, "error": f"unknown fault {kind!r}", "kinds": list(KINDS)}
        if body is not None and not isinstance(body, dict):
            return 400, {"ok": False, "error": "the body must be a JSON object"}
        param = KINDS[kind]
        value = (body or {}).get(param)
        with self.lock:
            if value is None:
                value = self.random_value(param)
            if not valid_value(value):
                return 400, {"ok": False, "error": f"{param} must be 1 to 64 of A-Z a-z 0-9 _ . - "
                                                   f"(first one a letter or digit)"}
            now = self.clock()
            f = Fault(kind, {param: value}, now)
            self.faults[kind] = f
            getattr(self, "_start_" + kind.replace("-", "_"))(f, now)
            self._side_warning(f)
            self.next_at["fault_lines"] = now + 2
            self.next_at["side_warnings"] = now + self.rng.uniform(6, 10)
            return 200, {"ok": True, "kind": kind, "params": dict(f.params), "started_at": iso(now), **f.data}

    def start_random(self) -> None:
        with self.lock:
            self.start_fault(self.pick_kind(), None)

    def audit_list(self) -> list[dict]:
        with self.lock:
            return [dict(e) for e in self.audit]

    def reset(self) -> dict:
        with self.lock:
            self._reset_state()
        return {"ok": True}

    def _start_stale_price_import(self, f: Fault, now: float) -> None:
        batch = f.value
        run_id = "npi-" + datetime.fromtimestamp(now, tz=timezone.utc).strftime("%H%M%S")
        snapshot = day_version(now, 1)
        f.data.update(run_id=run_id, batch=batch, fault="nightly-price-import")
        n = len(SKUS)
        a = dict(run_id=run_id, batch=batch)
        self.app("INFO", "price-import",
                 f"nightly-price-import: job started trigger=scheduler run_id={run_id} batch={batch}", **a)
        self.app("INFO", "price-import",
                 f"nightly-price-import: fetched {n} price rows from supplier feed batch={batch}", **a)
        self.app("WARN", "price-cache", f"price-cache: cache reset requested by nightly-price-import "
                                        f"run_id={run_id} batch={batch}, dropping {n} entries", **a)
        self.cache_built_at = now - SNAPSHOT_AGE_S
        self.cache_version = snapshot
        self.app("INFO", "price-cache", "price-cache: cache cleared entries=0")
        self.app("WARN", "price-cache",
                 f"price-cache: warm-up loaded snapshot cache_version={snapshot} (age 26h) entries={n}")
        self.app("INFO", "price-import", f"nightly-price-import: job finished status=ok rows={n} "
                                         f"run_id={run_id} batch={batch}", **a)

    def _start_supplier_rate_limit(self, f: Fault, now: float) -> None:
        self.feed_rate.setdefault(f.value, NORMAL_RATE)
        self.app("INFO", "supplier-sync", f"supplier-sync: feed={f.value} published a new price list, "
                                          f"{len(FEED_SKUS)} SKUs changed")
        self._feed_lines(f, now, 0)

    def _start_supplier_outage(self, f: Fault, now: float) -> None:
        self.feed_rate.setdefault(f.value, NORMAL_RATE)
        self._feed_lines(f, now, 0)

    def _start_db_pool_exhausted(self, f: Fault, now: float) -> None:
        self.app("WARN", "database", f"database: pool={f.value} at capacity, in use {POOL_MAX} of {POOL_MAX}, "
                                     f"3 requests waiting", pool=f.value)

    def _start_bad_feature_flag(self, f: Fault, now: float) -> None:
        self.flags[f.value] = True
        self.app("INFO", "feature-flags",
                 f"feature-flags: flag {f.value} changed off -> on by ops-console (rollout 100%)", flag=f.value)

    def _start_queue_consumer_stuck(self, f: Fault, now: float) -> None:
        self.consumers[STUCK_PARTITION] = f.value
        self.draining = False
        f.data["offset"] = self.rng.randint(80000, 99000)
        self.app("INFO", "order-queue", f"order-queue: consumer {f.value} joined group orders-sync, "
                                        f"assigned partition {STUCK_PARTITION}", consumer=f.value)
        self.app("INFO", "order-queue", f"order-queue: consumer {f.value} fetched 50 messages on partition "
                                        f"{STUCK_PARTITION} from offset {f.data['offset']}", consumer=f.value)

    def _start_webhook_key_rotated(self, f: Fault, now: float) -> None:
        self.last_hook_log = 0.0
        self.webhook_delivery()

    def _feed_lines(self, f: Fault, now: float, n: int) -> None:
        """Symptom lines of a supplier feed fault. n counts the calls."""
        s = f.value
        page = self.rng.randint(1, 12)
        if f.kind == "supplier-rate-limit":
            rate = self.feed_rate.get(s, NORMAL_RATE)
            self.app("WARN", "supplier-sync", f"supplier-sync: feed={s} GET /v2/prices?page={page} answered HTTP "
                                              f"429 Too Many Requests, retry-after 30s (we send {rate}/min, the "
                                              f"feed allows {FEED_LIMIT}/min)", feed=s)
        elif n % 2 == 0:
            self.app("ERROR", "supplier-sync", f"supplier-sync: feed={s} GET /v2/prices?page=1 answered HTTP 503 "
                                               f"Service Unavailable after 3 tries", feed=s)
        else:
            self.app("ERROR", "supplier-sync", f"supplier-sync: feed={s} connect timeout after 10s to "
                                               f"api.{s}.example.net:443", feed=s)
        if n % 3 == 2:
            lag = int(now - f.started_at + 30)
            self.app("WARN", "supplier-sync", f"supplier-sync: feed={s} is {lag}s behind, "
                                              f"{self.rng.randint(150, 260)} price updates waiting", feed=s)

    def _every_fault_lines(self, now: float) -> None:
        for f in list(self.faults.values()):
            n = f.data["lines"] = f.data.get("lines", 0) + 1
            if f.kind in ("supplier-rate-limit", "supplier-outage"):
                self._feed_lines(f, now, n)
            elif f.kind == "db-pool-exhausted":
                if n % 2:
                    self.app("WARN", "database", f"database: pool={f.value} at capacity, in use {POOL_MAX} of "
                                                 f"{POOL_MAX}, {self.rng.randint(20, 60)} requests waiting",
                             pool=f.value)
                else:
                    held = self.rng.randint(44, 48)
                    self.app("WARN", "database", f"database: pool={f.value}: {held} of {POOL_MAX} connections held "
                                                 f"for over 60s by idle workers (transaction open)", pool=f.value)
            elif f.kind == "queue-consumer-stuck":
                secs = int(now - f.started_at)
                lag = int(self.backlog[STUCK_PARTITION])
                self.app("WARN", "order-queue", f"order-queue: consumer {f.value} has not committed on partition "
                                                f"{STUCK_PARTITION} for {secs}s, partition lag {lag} messages",
                         consumer=f.value)
                if n % 3 == 0:
                    self.app("INFO", "order-queue", f"order-queue: consumer {f.value} heartbeat ok (session 45s)",
                             consumer=f.value)
            elif f.kind == "webhook-key-rotated" and n % 3 == 0:
                m = self.rng.randint(116, 124)
                self.hook("WARN", f"payment-webhook: {m} of {m} callbacks rejected in the last 60s "
                                  f"(HTTP 401, signature check, kid={f.value})")

    # One warning per kind from ANOTHER component. It starts with the fault and has
    # nothing to do with it.
    def _side_warning(self, f: Fault) -> None:
        r = self.rng
        k = f.kind
        if k == "stale-price-import":
            self.app("WARN", "database", f"database: replication lag on replica orders-db-2 is "
                                         f"{r.uniform(5.2, 8.9):.1f}s (threshold 5s)")
        elif k == "supplier-rate-limit":
            self.app("WARN", "orders-api", "orders-api: readiness probe failed on 1 of 3 pods after deploy "
                                           "v2.41.3 (GET /healthz timed out after 2s)")
        elif k == "supplier-outage":
            self.app("WARN", "order-queue", f"order-queue: consumer group rebalance took {r.uniform(2.1, 3.9):.1f}s "
                                            f"(3 members)")
        elif k == "db-pool-exhausted":
            self.hook("WARN", f"payment-webhook: provider callbacks slow, p95 {r.randint(1500, 2400)}ms "
                              f"(normal 300ms)")
        elif k == "bad-feature-flag":
            self.app("WARN", "database", f"database: slow query {r.randint(1800, 2600)}ms on order_lines "
                                         f"(sequential scan, 1.2M rows)")
        elif k == "queue-consumer-stuck":
            self.app("WARN", "feature-flags", f"feature-flags: flag service answered in {r.randint(1500, 2200)}ms, "
                                              f"using flags cached {r.randint(30, 60)}s ago")
        elif k == "webhook-key-rotated":
            self.app("ERROR", "orders-api", "orders-api: POST /internal/payments/confirm failed: 502 Bad Gateway "
                                            "from payments-gateway")

    def _every_side_warnings(self, now: float) -> None:
        for f in list(self.faults.values()):
            self._side_warning(f)

    # ---------------------------------------------------------------- fixes

    def fix(self, path: str, body, approved_by: str | None, proposal_id: str | None) -> tuple[int, dict]:
        """POST /admin/fix/{path}. Every call with both headers goes to the audit list,
        also a refused one. Only the right fix with the right parameter heals a fault."""
        if path not in FIXES:
            return 404, {"ok": False, "outcome": "not_applied", "error": f"unknown fix {path!r}", "fixes": list(FIXES)}
        if not approved_by or not proposal_id:
            return 400, {"ok": False, "outcome": "not_applied", "error": "headers X-Approved-By and X-Proposal-Id are required"}
        action = path.replace("-", "_")
        param = FIXES[path]
        with self.lock:
            now = self.clock()
            entry = {"ts": iso(now), "action": action, "params": dict(body) if isinstance(body, dict) else {},
                     "approved_by": approved_by, "proposal_id": proposal_id, "result": ""}
            problem = self._fix_body_problem(param, body)
            if problem:
                entry["result"] = "refused: " + problem
                self.audit.append(entry)
                return 400, {"ok": False, "error": problem, **entry}
            value = body.get(param) if param else None
            status, result = getattr(self, "_fix_" + action)(value, now)
            entry["result"] = result
            self.audit.append(entry)
            return status, {"ok": status < 300, **entry}

    @staticmethod
    def _fix_body_problem(param: str | None, body) -> str | None:
        if not isinstance(body, dict):
            return "the body must be a JSON object"
        if param is None:
            return None if not body else "this fix takes no parameter"
        if set(body) != {param}:
            return f"this fix takes exactly one parameter: {param}"
        if not valid_value(body[param]):
            return f"{param} must be 1 to 64 of A-Z a-z 0-9 _ . -"
        return None

    def _heal(self, path: str, value: str | None) -> Fault | None:
        """Remove and return the fault this fix heals, if it is active and the value is right."""
        kind = HEALS[path]
        f = self.faults.get(kind)
        if f and (FIXES[path] is None or f.value == value):
            del self.faults[kind]
            return f
        return None

    # The fix handlers log what they did, but never the X-Approved-By or X-Proposal-Id
    # text: header text does not go into the logs. The audit list keeps who and which proposal.

    def _fix_rebuild_price_cache(self, _value, now: float) -> tuple[int, str]:
        self.app("INFO", "price-cache", "price-cache: rebuild started (approved fix)")
        healed = self._heal("rebuild-price-cache", None)
        self.cache_built_at = now
        self.cache_version = day_version(now)
        if healed:
            self.prices.clear()
        feed = self._feed_fault()
        tail = f", {len(FEED_SKUS)} entries still wait for feed={feed.value}" if feed else ""
        self.app("INFO", "price-cache", f"price-cache: rebuild done entries={len(SKUS)} "
                                        f"cache_version={self.cache_version}{tail}")
        return 200, "applied"

    def _fix_lower_sync_rate(self, feed: str, now: float) -> tuple[int, str]:
        f = self._feed_fault()
        known = set(self.feed_rate) | ({f.value} if f else set())
        if feed not in known:
            self.app("INFO", "supplier-sync", f"supplier-sync: no feed named {feed}, call rate not changed")
            return 404, "not found"
        old = self.feed_rate.get(feed, NORMAL_RATE)
        if old == LOWER_RATE and not (f and f.value == feed):
            return 200, "no_op"
        self.feed_rate[feed] = LOWER_RATE
        self.app("INFO", "supplier-sync", f"supplier-sync: call rate for feed={feed} changed from {old}/min to "
                                          f"{LOWER_RATE}/min (approved fix)", feed=feed)
        if self._heal("lower-sync-rate", feed):
            self.prices.clear()
            self.last_sync_round = now
            self.app("INFO", "supplier-sync", f"supplier-sync: feed={feed} answered HTTP 200 again, "
                                              f"{self.rng.randint(180, 260)} price updates applied, feed in sync",
                     feed=feed)
        return 200, "applied"

    def _fix_restart_worker_pool(self, pool: str, now: float) -> tuple[int, str]:
        f = self.faults.get("db-pool-exhausted")
        known = set(BASE_POOLS) | ({f.value} if f else set())
        if pool not in known:
            self.app("INFO", "database", f"database: no pool named {pool}, no workers restarted")
            return 404, "not found"
        self.app("INFO", "database", f"database: workers of pool={pool} restarted (approved fix)", pool=pool)
        if self._heal("restart-worker-pool", pool):
            self.orders.clear()
            self.app("INFO", "database", f"database: pool={pool} in use 4 of {POOL_MAX}, 0 requests waiting",
                     pool=pool)
        return 200, "applied"

    def _fix_disable_flag(self, flag: str, now: float) -> tuple[int, str]:
        if flag not in self.flags:
            self.app("INFO", "feature-flags", f"feature-flags: no flag named {flag}, nothing changed")
            return 404, "not found"
        was = "on" if self.flags[flag] else "off"
        fault = self.faults.get(HEALS["disable-flag"])
        if was == "off" and not (fault and fault.value == flag):
            return 200, "no_op"
        self.flags[flag] = False
        self.app("INFO", "feature-flags", f"feature-flags: flag {flag} changed {was} -> off (approved fix)",
                 flag=flag)
        if self._heal("disable-flag", flag):
            self.orders.clear()
        return 200, "applied"

    def _fix_restart_consumer(self, consumer: str, now: float) -> tuple[int, str]:
        if consumer not in self.consumers:
            self.app("INFO", "order-queue", f"order-queue: no consumer named {consumer} in group orders-sync")
            return 404, "not found"
        self.app("INFO", "order-queue", f"order-queue: consumer {consumer} restarted (approved fix), rejoined "
                                        f"group orders-sync", consumer=consumer)
        f = self._heal("restart-consumer", consumer)
        if f:
            self.draining = True
            offset = f.data.get("offset", 0)
            self.app("INFO", "order-queue", f"order-queue: consumer {consumer} resumed partition {STUCK_PARTITION} "
                                            f"at offset {offset}, catching up", consumer=consumer)
        return 200, "applied"

    def _fix_reload_signing_key(self, kid: str, now: float) -> tuple[int, str]:
        f = self.faults.get("webhook-key-rotated")
        in_store = {self.old_kid} | ({f.value} if f else set())
        if kid not in in_store:
            self.hook("INFO", f"payment-webhook: kid={kid} not found in the secret store, key set not changed")
            return 404, "not found"
        if kid in self.keys and not (f and f.value == kid):
            return 200, "no_op"
        self.keys.add(kid)
        loaded = ", ".join(f"kid={k}" for k in sorted(self.keys))
        self.hook("INFO", f"payment-webhook: signing keys loaded from the secret store (approved fix), key set "
                          f"now {loaded}")
        if self._heal("reload-signing-key", kid):
            self.hooks.clear()
        return 200, "applied"

    # ---------------------------------------------------------------- mock history

    def history(self, now: float) -> list[tuple[str, float, str, str, dict]]:
        """About 2 hours of older lines for both services, oldest first:
        (service, ts, level, message, attrs). Calm times only."""
        r = self.rng
        out: list[tuple[str, float, str, str, dict]] = []
        start, end = now - HISTORY_S, now - 60

        def add(service, ts, level, component, message, **attrs):
            attrs["component"] = component
            out.append((service, ts, level, message, attrs))

        t, k = start, 0
        while t < end:
            sku = r.choice(SKUS)
            v = day_version(t)
            add("orders-sync", t, "INFO", "orders-api", f"GET /prices/{sku} 200 price={current_price(sku):.2f} EUR "
                f"source=cache cache_version={v} {r.randint(1, 5)}ms", sku=sku, route="/prices/{sku}", status=200)
            if k % 15 == 0:
                add("orders-sync", t + 0.001, "INFO", "price-cache",
                    f"price-cache: refresh ok entries={len(SKUS)} cache_version={v}")
            if k % 3 == 0:
                add("orders-sync", t + 0.002, "INFO", "supplier-sync",
                    f"supplier-sync: sync round ok, {r.randint(8, 40)} price rows updated")
                add("orders-sync", t + 0.003, "INFO", "orders-api", f"orders-api: {r.randint(38, 42)} order requests "
                    f"in the last 10s, 0 failed, p95 {r.randint(25, 60)}ms")
                add("orders-sync", t + 0.004, "INFO", "order-queue",
                    f"order-queue: backlog {r.randint(0, 18)} messages, 3 of 3 consumers committing")
                n = r.randint(19, 21)
                add("payment-webhook", t + 0.005, "INFO", "payment-webhook",
                    f"payment-webhook: {n} callbacks in the last 10s, {n} accepted, 0 rejected")
            if k % 5 == 2:
                service, component, make = self._NOISE[(k // 5) % len(self._NOISE)]
                add(service, t + 0.006, "WARN", component, make(self))
            t += 20
            k += 1
        t = start
        while t < end:
            add("payment-webhook", t + 0.007, "ERROR", "tls", tls_line(r))
            t += r.uniform(15, 35)
        out.sort(key=lambda e: e[1])
        return out


def tls_line(rng: random.Random) -> str:
    return (f"TLS handshake error from 10.20.4.17:{rng.randint(40000, 60000)}: remote error: tls: bad certificate "
            f"(peer=callbacks.psp.example.net)")
