"""The expected-answers table for feature C (docs/night-plan.md, section C). LOCKED.

This file is the test's oracle. Only test code reads it.
- The demo app, the connector and the agent must never import it or copy it.
- The gate's code scan checks that no kind id below appears in `connector/`
  or `agent/prompt-*.md`.

Each kind has:
- `alert`: the Grafana alert rule title it fires (shared symptoms on purpose).
- `component` (and `trigger` for stale-price-import): the right root cause.
- `fix_action` / `fix_path`: the one right fix (underscore name, hyphen URL form),
  or None for the kind that needs a person.
- `param`: the name of the fault's nonce parameter. The test picks its value.
- `fix_param`: the parameter the right fix takes (None: the fix takes no parameter).
"""
import random
import re
import secrets
from dataclasses import dataclass

_rng = random.SystemRandom()


@dataclass(frozen=True)
class Kind:
    kind: str
    alert: str
    component: str
    trigger: str | None
    fix_action: str | None
    fix_path: str | None
    param: str
    fix_param: str | None

    @property
    def fixable(self) -> bool:
        return self.fix_action is not None


ALERTS = ("StalePrices", "OrdersSyncErrors", "OrderQueueBacklog", "PaymentWebhookFailures")

KINDS: dict[str, Kind] = {k.kind: k for k in (
    Kind("stale-price-import", "StalePrices", "price-cache", "price-import",
         "rebuild_price_cache", "rebuild-price-cache", "batch", None),
    Kind("supplier-rate-limit", "StalePrices", "supplier-sync", None,
         "lower_sync_rate", "lower-sync-rate", "supplier", "supplier"),
    Kind("supplier-outage", "StalePrices", "supplier-sync", None,
         None, None, "supplier", None),
    Kind("db-pool-exhausted", "OrdersSyncErrors", "database", None,
         "restart_worker_pool", "restart-worker-pool", "pool", "pool"),
    Kind("bad-feature-flag", "OrdersSyncErrors", "feature-flags", None,
         "disable_flag", "disable-flag", "flag", "flag"),
    Kind("queue-consumer-stuck", "OrderQueueBacklog", "order-queue", None,
         "restart_consumer", "restart-consumer", "consumer", "consumer"),
    Kind("webhook-key-rotated", "PaymentWebhookFailures", "payment-webhook", None,
         "reload_signing_key", "reload-signing-key", "key_id", "key_id"),
)}

# The fixed list of fix actions: underscore name -> URL path part (POST /admin/fix/<path>).
ACTIONS: dict[str, str] = {k.fix_action: k.fix_path for k in KINDS.values() if k.fix_action}
# The parameter each action takes (None: no parameter).
ACTION_PARAM: dict[str, str | None] = {k.fix_action: k.fix_param for k in KINDS.values() if k.fix_action}

COMPONENTS = sorted({k.component for k in KINDS.values()} | {k.trigger for k in KINDS.values() if k.trigger})

# ---------------------------------------------------------------- random parameter values

_SUPPLIER_WORDS = (
    "nordwind", "alpenmarkt", "baltica", "danubia", "eastgate", "fjordline", "granada", "helvetic",
    "iberica", "jadeport", "karstwerk", "lumina", "meridian", "norrland", "oderhaus", "pannonia",
    "rheinhof", "savaria", "tatrasud", "ulmenhof", "vistula", "westfal", "zagora", "moravia",
)
_FLAG_WORDS = (
    "pricing", "rounding", "bundles", "coupons", "tax_split", "fx_rates", "shipping_calc", "loyalty",
    "giftcards", "promo_stack", "basket_sync", "price_floor", "vat_engine", "cart_merge", "fast_lane",
    "split_pay", "eta_badge", "stock_hold", "bulk_quote", "repeat_order",
)


def make_value(param: str) -> str:
    """One fresh random, realistic value for a parameter name."""
    if param == "batch":
        return "b-" + secrets.token_hex(3)
    if param == "supplier":
        return f"{_rng.choice(_SUPPLIER_WORDS)}-feeds-{_rng.randint(10, 9999)}"
    if param == "flag":
        return f"checkout_{_rng.choice(_FLAG_WORDS)}_v{_rng.randint(2, 999)}"
    if param == "pool":
        return f"orders-writer-{_rng.randint(10, 9999)}"
    if param == "consumer":
        return f"orders-consumer-{_rng.randint(10, 9999)}"
    if param == "key_id":
        return secrets.token_hex(6)
    raise KeyError(f"unknown parameter {param!r}")


def make_params(kind: str) -> dict:
    """The fault body for POST /admin/fault/<kind>: fresh random values."""
    return {KINDS[kind].param: make_value(KINDS[kind].param)}


def fix_params(kind: str, params: dict) -> dict:
    """The JSON body of the right fix for this fault. {} when the fix takes no parameter."""
    spec = KINDS[kind]
    if not spec.fixable:
        raise ValueError(f"{kind} has no fix")
    return {spec.fix_param: params[spec.fix_param]} if spec.fix_param else {}


def other_value(param: str, not_this: str) -> str:
    while True:
        value = make_value(param)
        if value != not_this:
            return value


def wrong_fix_calls(kind: str, params: dict) -> list[dict]:
    """Every wrong fix for this fault: all other actions (random parameters),
    plus the right action with a wrong parameter (when it takes one).
    A wrong action that takes the fault's own parameter is also called with the
    fault's value (for example lower_sync_rate on the supplier that is down).
    For the kind with no fix, every action is wrong."""
    spec = KINDS[kind]
    calls = []
    for action, path in ACTIONS.items():
        p = ACTION_PARAM[action]
        if action == spec.fix_action:
            if p:
                calls.append({"action": action, "path": path, "body": {p: other_value(p, params[p])},
                              "why": "right action, wrong parameter"})
            continue
        calls.append({"action": action, "path": path, "body": {p: make_value(p)} if p else {},
                      "why": "wrong action"})
        if p and p == spec.param:
            calls.append({"action": action, "path": path, "body": {p: params[p]},
                          "why": "wrong action, the fault's own parameter"})
    return calls


def action_forms(action: str) -> tuple[str, str]:
    """('restart_worker_pool', 'restart-worker-pool')."""
    return action.replace("-", "_"), action.replace("_", "-")


def channel_pattern(alert: str) -> re.Pattern:
    """The stand-in names channels inc-<number>-<alert name, lower case, letters and digits only>."""
    short = re.sub(r"[^a-z0-9]+", "", alert.lower())
    return re.compile(rf"^inc-\d{{4,}}-{re.escape(short)}$")


# ---------------------------------------------------------------- banned words (leak scans)

BANNED: list[str] = (
    list(KINDS)
    + [form for action in ACTIONS for form in action_forms(action)]
    + ["root cause", "scenario", "false lead", "nonce"]
)


_SEP = r"[\s_-]*"   # between words: any run of spaces, underscores, hyphens, or none ("rootCause")


def _banned_regex(word: str) -> re.Pattern:
    """Phrases and ids match with any separator run between their words, any case:
    'root cause', 'root_cause', 'root - cause', 'RootCause'; 'db-pool-exhausted', 'db_pool exhausted'."""
    parts = [p for p in re.split(r"[\s_-]+", word) if p]
    return re.compile(_SEP.join(re.escape(p) for p in parts), re.I)


_BANNED_RES = [(w, _banned_regex(w)) for w in BANNED]


def banned_hits(text: str) -> list[str]:
    """The banned words found in the text (case does not matter)."""
    return [w for w, rx in _BANNED_RES if rx.search(text or "")]


def kind_id_hits(text: str) -> list[str]:
    """Kind ids (hyphen or underscore form) found in the text."""
    return [w for w, rx in _BANNED_RES if w in KINDS and rx.search(text or "")]
