"""Checks 6 and 7 on the `investigate` result JSON (spec 4.4). Used by rungs 2, 4 and 5."""
from .loki import find_excerpt


def check_root_cause(result: dict | None) -> tuple[bool, str]:
    """Check 6: component price-cache, trigger price-import, payment-webhook not blamed."""
    if not isinstance(result, dict) or not isinstance(result.get("root_cause"), dict):
        return False, "no investigate result with root_cause"
    rc = result["root_cause"]
    component, trigger = rc.get("component"), rc.get("trigger_component")
    problems = []
    if component != "price-cache":
        problems.append(f"component={component!r}, want 'price-cache'")
    if trigger != "price-import":
        problems.append(f"trigger_component={trigger!r}, want 'price-import'")
    if "payment-webhook" in (component, trigger):
        problems.append("blames payment-webhook")
    if problems:
        return False, "; ".join(problems)
    return True, "component=price-cache trigger=price-import"


def check_evidence(result: dict | None, loki_url: str, start_s: float, end_s: float) -> tuple[bool, str, list]:
    """Check 7: each log excerpt is found in Loki in the run window; at least one exists."""
    if not isinstance(result, dict):
        return False, "no investigate result", []
    logs = [e for e in result.get("evidence") or [] if isinstance(e, dict) and e.get("kind") == "log"]
    if not logs:
        return False, "no log evidence in the result", []
    details, missing = [], 0
    for ev in logs:
        excerpt = ev.get("excerpt") or ""
        if len(excerpt.strip()) < 8:
            details.append({"excerpt": excerpt, "found": False, "why": "excerpt shorter than 8 characters"})
            missing += 1
            continue
        try:
            hit = find_excerpt(loki_url, excerpt, start_s, end_s)
        except Exception as e:  # noqa: BLE001
            details.append({"excerpt": excerpt, "found": False, "why": f"Loki error: {e}"[:300]})
            missing += 1
            continue
        details.append({"excerpt": excerpt, **hit})
        if not hit["found"]:
            missing += 1
    if missing:
        return False, f"{missing} of {len(logs)} log excerpts not found in Loki for this run", details
    return True, f"{len(logs)} of {len(logs)} log excerpts found in Loki", details
