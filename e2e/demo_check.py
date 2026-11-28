"""Rung 1: the demo system alone. Checks 1 and 11 with a direct fix call. No Slack, no agent.

    python demo_check.py

Exit codes: 0 pass, 1 a check failed, 2 the environment was not ready.
"""
import sys
import time

from lib.config import ALERT_NAME, load_dotenv, service_urls
from lib.grafana import AlertWatch
from lib.report import FAIL, PASS, Report, poll
from lib.services import get_json, healthy, post


def main() -> int:
    load_dotenv()
    urls = service_urls()
    report = Report("demo")
    alert = AlertWatch(urls["grafana"], ALERT_NAME)
    audit = []

    def finish(outcome: str, code: int) -> int:
        report.write({"alert-states.json": alert.samples, "audit.json": audit}, outcome)
        return code

    print("Step 0: clean start", flush=True)
    for name, path in (("orders_sync", "/healthz"), ("grafana", "/api/health")):
        good, why = healthy(urls[name] + path)
        if not good:
            print(f"ENVIRONMENT NOT READY: {name} at {urls[name]}{path}: {why}", flush=True)
            return finish("environment not ready", 2)
    if post(urls["orders_sync"] + "/admin/reset").status_code >= 300:
        print("ENVIRONMENT NOT READY: POST /admin/reset failed", flush=True)
        return finish("environment not ready", 2)
    if not poll(time.time() + 120, lambda: alert.state() == "normal", every=3):
        print(f"ENVIRONMENT NOT READY: alert {ALERT_NAME} not normal (last {alert.samples[-1]})", flush=True)
        return finish("environment not ready", 2)

    print("Step 1: fault", flush=True)
    t_fault = time.time()
    if post(urls["orders_sync"] + "/admin/fault/nightly-price-import").status_code >= 300:
        print("ENVIRONMENT NOT READY: POST fault failed", flush=True)
        return finish("environment not ready", 2)

    name = "Alert StalePrices is firing in Grafana"
    done = poll(t_fault + 90, lambda: alert.state() == "firing" and time.time())
    if not done:
        report.record(1, name, FAIL, time.time() - t_fault, 90, f"last state {alert.samples[-1].get('state')!r}")
        return finish("fail", 1)
    report.record(1, name, PASS, done - t_fault, 90)

    proposal = f"demo-check-{int(time.time())}"
    t_fix = time.time()
    resp = post(urls["orders_sync"] + "/admin/fix/rebuild-price-cache",
                headers={"X-Approved-By": "e2e-demo-check", "X-Proposal-Id": proposal})
    audit = get_json(urls["orders_sync"] + "/admin/audit")
    if resp.status_code >= 300:
        report.record("fix", "Direct fix call", FAIL, note=f"HTTP {resp.status_code}")
        return finish("fail", 1)
    report.record("fix", "Direct fix call", PASS, note=f"HTTP {resp.status_code}, audit has {len(audit)} entries")

    name = "Alert back to normal in Grafana"
    done = poll(t_fix + 120, lambda: alert.state() == "normal" and time.time(), every=3)
    if not done:
        report.record(11, name, FAIL, time.time() - t_fix, 120, f"last state {alert.samples[-1].get('state')!r}")
        return finish("fail", 1)
    report.record(11, name, PASS, done - t_fix, 120)
    print("RUNG 1 PASSED", flush=True)
    return finish("pass", 0)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # noqa: BLE001 - a service we cannot reach means the environment is not ready
        print(f"ENVIRONMENT NOT READY: {type(e).__name__}: {e}", flush=True)
        sys.exit(2)
