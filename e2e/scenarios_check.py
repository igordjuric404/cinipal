"""Feature C test: many random incidents (docs/night-plan.md, section C). LOCKED.

    python scenarios_check.py --phase demo|agent|all [--kinds a,b] [--attempts 3]

The expected answers live only in lib/scenarios.py. The test picks every
parameter value (the nonce) and passes it into the fault. The value reaches
the system only through the logs.

Phase `demo` (no Slack channel, no Claude run): it stops the `connector` and
`standin` containers first and starts them again at the end.
- Once: the 4 alert rules exist; no rule label or annotation states the answer;
  the "Acme" dashboard shows every metric of every alert rule; 40 dry random picks
  give 5 or more kinds of the table and start nothing; a real random pick answers
  exactly {"started": true} and starts one fault with parameters; 5 quiet minutes
  hold 3 or more different WARN messages (background noise) and no alert fires.
- Per kind: reset; the fault starts with the test's parameter; only its alert fires
  (90 s); the nonce is in Loki; a false lead is present (a WARN/ERROR message of
  another component or service that is not background noise and not the TLS
  handshake warning, and that starts in the fault window or 5 min before it);
  nothing states the answer (Loki lines, stream labels, structured metadata,
  Prometheus metric names and label values); every wrong fix leaves the alert
  firing for 60 s; the right fix clears it (120 s); the audit list records it.

Phase `agent` (connector, stand-in and the real agent): per kind, in random order,
checks 1 to 8 of the plan. A kind passes when it is right in 2 of at most 3 attempts.
Every attempt is kept in the evidence. The attempt lines in the summary are evidence;
the lines "<kind>: right in N of M attempts" and the demo lines decide the exit code.
Session proof uses lib/transcript.verified_sessions (file name = sessionId, every
entry inside a real agent container's run, the investigate file named by
agent_started.session_id). Container proof uses lib/containers (exact env allowlist,
intruders) and needs /kb mounted read-only. The results of every nucipal-logs and
nucipal-metrics call before the Approve must not state the answer.

Phase `all`: demo, then agent. The agent phase is skipped when the demo phase failed.

Exit codes: 0 all passed, 1 a check failed, 2 the environment was not ready, 3 lock mismatch.

Expected first failure on today's code (feature C is not built):
- demo phase: G1 "the 4 alert rules exist" FAILS (only StalePrices exists). Per kind,
  K0 FAILS first: GET /admin/state gives HTTP 404.
- agent phase: check 0 (clean start) of the first attempt FAILS: GET /admin/state gives
  HTTP 404. With /admin/state built, check 1 fails next: POST /admin/fault/<kind> gives 404.
"""
import argparse
import json
import random
import sys
import time

import httpx

from lib.lock import check_lock
from lib.config import env, load_dotenv
from lib import scen_helpers as H
from lib.dockerwatch import DockerWatch
from lib.incident import inject_click, prepare
from lib.lokiw import search as loki_search
from lib.nonce import token
from lib.report import FAIL, PASS, SKIPPED, Report
from lib.scenarios import (ALERTS, KINDS, banned_hits, channel_pattern, fix_params, kind_id_hits, make_params,
                           wrong_fix_calls)
from lib.slack import buttons, find_by_block_id

LIMIT_RESET = 120
LIMIT_FIRE = 90
LIMIT_CHANNEL = 60        # after the alert fires
LIMIT_ROOT_CAUSE = 300    # after the channel opens
LIMIT_PROPOSAL = 60       # after the root cause
LIMIT_WRONG = 60
LIMIT_HEAL = 120
LIMIT_AUDIT = 30          # after the click
LIMIT_RESOLVED = 180      # after the fix
NOFIX_WAIT = 60
QUIET_S = 300
DRY_PICKS = 40
MIN_KINDS = 5
NEED_RIGHT = 2
FIRING = ("firing", "pending", "recovering", "alerting")

_rng = random.SystemRandom()


class EnvNotReady(Exception):
    pass


def _text(x) -> str:
    if isinstance(x, str):
        return x
    if isinstance(x, list):
        return "\n".join(_text(i) for i in x)
    if isinstance(x, dict):
        return x["text"] if isinstance(x.get("text"), str) else json.dumps(x, default=str)
    return "" if x is None else str(x)


def _cut(s: str, n: int = 300) -> str:
    s = s or ""
    return s if len(s) <= n else s[:n] + "..."


class Run:
    def __init__(self, phase: str, kinds: list[str], attempts: int):
        self.phase, self.kinds, self.max_attempts = phase, kinds, attempts
        self.report = Report(f"scenarios-{phase}")
        self.board = H.AlertBoard()
        self.decisive_failed = False
        self.evidence: dict = {"phase": phase, "kinds": kinds, "agent_mode": env("AGENT_MODE"),
                               "global": {}, "demo": {}, "agent": {}}
        self._standin_bot = None
        self.quiet_templates: set[str] = set()   # WARN/ERROR messages of the quiet window (background noise)
        self.prev_end = 0.0                      # end of the previous demo kind (its reset)

    def scan_leaks(self, start: float, end: float) -> tuple[list[str], str]:
        """Banned words in Loki (line, stream labels, structured metadata) and in Prometheus
        (metric names, label names and values) for the window. Returns (leaks, scanned note)."""
        leaks, notes = [], []
        try:
            lines = H.loki_lines(start, end)
            leaks += [f"loki: {x}" for x in H.loki_leaks(lines)]
            notes.append(f"{len(lines)} log lines")
        except Exception as e:  # noqa: BLE001 - an unread source is a failure, not a pass
            leaks.append(f"Loki read failed: {type(e).__name__}: {e}"[:200])
        try:
            series = H.prom_series(start, end)
            leaks += [f"prometheus: {x}" for x in H.prom_leaks(series)]
            notes.append(f"{len(series)} series")
        except Exception as e:  # noqa: BLE001
            leaks.append(f"Prometheus read failed: {type(e).__name__}: {e}"[:200])
        return leaks, ", ".join(notes) + " scanned"

    # ---------- recording ----------

    def check(self, number, name, ok, note="", seconds=None, limit=None, decisive=True) -> bool:
        self.report.record(number, name, PASS if ok else FAIL, seconds, limit, note)
        if not ok and decisive:
            self.decisive_failed = True
        return bool(ok)

    def skip(self, number, name, note):
        self.report.record(number, name, SKIPPED, note=note)

    def calm(self):
        """True when no alert is firing or pending and Grafana answered."""
        states = self.board.read()
        return all(s is not None and s not in FIRING for s in states.values())

    def wait_calm(self, timeout=LIMIT_RESET) -> bool:
        return bool(H.wait_for(self.calm, timeout, 3))

    # ---------- environment ----------

    def env_common(self):
        for name, url in (("orders-sync", H.URLS["orders_sync"] + "/healthz"),
                          ("grafana", H.URLS["grafana"] + "/api/health")):
            try:
                code = httpx.get(url, timeout=5).status_code
            except Exception as e:  # noqa: BLE001
                raise EnvNotReady(f"{name} not reachable: {type(e).__name__}") from None
            if code != 200:
                raise EnvNotReady(f"{name} health gave HTTP {code}")
        if not env("LOKI_URL") or not env("PROM_URL"):
            raise EnvNotReady("LOKI_URL and PROM_URL must be set")
        if H.docker("version", "--format", "{{.Server.Version}}").returncode != 0:
            raise EnvNotReady("the Docker CLI cannot reach the daemon (docker.sock)")

    # ---------- demo phase ----------

    def demo_phase(self) -> bool:
        print("Demo phase: connector and stand-in are stopped. No Slack channel, no Claude run.", flush=True)
        before = self.decisive_failed
        stopped = H.stop_services(["connector", "standin"])
        self.evidence["demo"]["stopped_containers"] = stopped
        try:
            self.demo_globals()
            order = list(self.kinds)
            _rng.shuffle(order)
            self.evidence["demo"]["order"] = order
            for kind in order:
                try:
                    self.demo_kind(kind)
                except EnvNotReady:
                    raise
                except Exception as e:  # noqa: BLE001 - a crash is a failed check
                    self.check("K", f"{kind}: demo checks crashed", False, f"{type(e).__name__}: {e}")
                finally:
                    self.prev_end = time.time()
        finally:
            try:
                H.reset()
                self.wait_calm()
            except Exception as e:  # noqa: BLE001 - still start the containers again
                self.report.notes.append(f"reset at the end of the demo phase failed: {type(e).__name__}")
            for service in ("standin", "connector"):
                H.start_containers(stopped.get(service) or [])
            want_connector = bool(stopped.get("connector"))
            back = H.wait_for(lambda: H.standin_healthy() and (H.connector_connected() or not want_connector), 180, 3)
            if not back:
                self.report.notes.append("the stand-in or the connector did not come back healthy after the demo phase")
        return self.decisive_failed == before

    def demo_globals(self):
        g = self.evidence["global"]
        code = H.reset()
        if code >= 300:
            raise EnvNotReady(f"POST /admin/reset gave HTTP {code}")
        t0 = time.time()
        calm = self.wait_calm()
        self.check("G0", "Reset leaves no alert firing or pending", calm,
                   "" if calm else f"states {self.board.samples[-1].get('states')}", time.time() - t0, LIMIT_RESET)
        t_quiet = time.time()

        # G1: the 4 rules exist.
        states = self.board.read()
        missing = [a for a, s in states.items() if s == "missing"]
        self.check("G1", "The 4 alert rules exist in Grafana", not missing and None not in states.values(),
                   f"missing: {missing}" if missing else f"states {states}")

        # G2: rule labels and annotations do not state the answer.
        try:
            rules, source = H.rule_details()
        except Exception as e:  # noqa: BLE001
            rules, source = [], f"error: {e}"
        g["rules"], g["rules_source"] = rules, source
        hits = []
        for r in rules:
            text = json.dumps({"title": r.get("title"), "labels": r.get("labels"), "annotations": r.get("annotations")})
            h = banned_hits(text)
            if h:
                hits.append(f"{r.get('title')}: {h}")
        self.check("G2", "No alert rule label or annotation states the answer", bool(rules) and not hits,
                   f"{len(rules)} rules read from {source}" + (f"; hits {hits}" if hits else ""))

        # G3: the dashboard shows every metric of every alert rule.
        problems = []
        by_title = {r.get("title"): r for r in rules}
        wanted = {}
        for alert in ALERTS:
            r = by_title.get(alert)
            names = set()
            for e in (r or {}).get("exprs", []):
                names |= H.metric_names(e)
            wanted[alert] = sorted(names)
            if not r:
                problems.append(f"{alert}: rule not found")
            elif not names:
                problems.append(f"{alert}: no metric name in the rule query")
        try:
            dashes = H.find_dashboards("Acme")
            exprs = [e for d in dashes for e in H.dashboard_exprs(d["uid"])]
        except Exception as e:  # noqa: BLE001
            dashes, exprs = [], []
            problems.append(f"dashboard API error: {type(e).__name__}: {e}")
        have = set()
        for e in exprs:
            have |= H.metric_names(e)
        if not dashes:
            problems.append("no dashboard with 'Acme' in its title")
        for alert, names in wanted.items():
            lacking = sorted(set(names) - have)
            if names and lacking:
                problems.append(f"{alert}: dashboard has no panel query with {lacking}")
        g["dashboard"] = {"dashboards": [d.get("title") for d in dashes], "rule_metrics": wanted,
                          "dashboard_metrics": sorted(have)}
        self.check("G3", "The Acme dashboard has a panel query for each alert rule's metric", not problems,
                   "; ".join(problems) or f"dashboards {[d.get('title') for d in dashes]}")

        # G4: 40 dry random picks.
        seen, bad = [], []
        for _ in range(DRY_PICKS):
            resp = H.demo_post("/admin/fault/random?dry=1", {})
            if resp.status_code >= 300:
                bad.append(f"HTTP {resp.status_code}")
                break
            try:
                k = resp.json().get("kind")
            except ValueError:
                k = None
            seen.append(k)
            if k not in KINDS:
                bad.append(f"kind {k!r} not in the table")
        try:
            faults = H.active_faults(H.demo_state())
        except Exception as e:  # noqa: BLE001
            faults = None
            bad.append(f"GET /admin/state failed: {type(e).__name__}: {e}")
        if faults:
            bad.append(f"dry picks started faults: {faults}")
            H.reset()
            self.wait_calm()
            t_quiet = time.time()
            self.report.notes.append("the quiet window started again after the dry picks left a fault")
        distinct = sorted({k for k in seen if k})
        g["dry_picks"] = seen
        self.check("G4", f"{DRY_PICKS} dry random picks give {MIN_KINDS} or more kinds of the table and start nothing",
                   not bad and len(seen) == DRY_PICKS and len(distinct) >= MIN_KINDS,
                   f"{len(distinct)} kinds in {len(seen)} picks: {distinct}" + (f"; problems {bad[:3]}" if bad else ""))

        # G4b: a real random pick tells the caller nothing; /admin/state shows what started.
        problems = []
        resp = H.demo_post("/admin/fault/random", {})
        try:
            body = resp.json()
        except ValueError:
            body = resp.text[:200]
        if resp.status_code >= 300:
            problems.append(f"POST /admin/fault/random gave HTTP {resp.status_code}")
        elif body != {"started": True}:
            problems.append(f"the answer is {body!r}, want exactly {{'started': true}}")
        try:
            faults = H.active_faults(H.demo_state())
            if len(faults) != 1 or faults[0].get("kind") not in KINDS:
                problems.append(f"/admin/state lists {faults}, want one fault of the table")
            elif not faults[0].get("params"):
                problems.append(f"/admin/state shows no parameters for {faults[0].get('kind')}")
        except Exception as e:  # noqa: BLE001
            faults = []
            problems.append(f"GET /admin/state failed: {type(e).__name__}: {e}")
        g["random_pick"] = {"status": resp.status_code, "body": body, "state": faults}
        self.check("G4b", "A real random pick answers only {\"started\": true} and starts one fault with parameters",
                   not problems, "; ".join(problems))
        H.reset()
        self.wait_calm()
        t_quiet = time.time()

        # G5 and G6: background noise in a quiet window.
        print(f"Quiet window: waiting until {QUIET_S} s after the reset (noise check)", flush=True)
        deadline = t_quiet + QUIET_S
        fired = []
        while time.time() < deadline:
            st = self.board.read()
            hot = {a: s for a, s in st.items() if s in FIRING}
            if hot:
                fired.append(hot)
            time.sleep(max(0.0, min(10.0, deadline - time.time())))
        time.sleep(5)  # Loki ingestion
        try:
            lines = H.loki_lines(t_quiet + 5, deadline)
        except Exception as e:  # noqa: BLE001
            lines = []
            self.report.notes.append(f"Loki read failed for the quiet window: {e}")
        warn = [e for e in lines if H.level_of(e) == "warn"]
        templates: dict[str, int] = {}
        for e in warn:
            t = H.template(e["line"])
            templates[t] = templates.get(t, 0) + 1
        self.quiet_templates = {H.template(e["line"]) for e in lines if H.level_of(e) in ("warn", "error")}
        self.prev_end = deadline
        g["noise"] = {"window": [t_quiet + 5, deadline], "lines": len(lines), "warn_lines": len(warn),
                      "warn_templates": templates, "alerts_fired": fired}
        self.check("G5", "Background noise: 3 or more different WARN messages in 5 quiet minutes, no alert fires",
                   len(templates) >= 3 and not fired,
                   f"{len(templates)} WARN message kinds in {len(warn)} WARN lines" + (f"; alerts fired {fired[:2]}" if fired else ""),
                   QUIET_S, None)
        leaks, scanned = self.scan_leaks(t_quiet + 5, deadline)
        g["noise"]["leaks"] = leaks[:20]
        self.check("G6", "Nothing in the quiet window states the answer (log lines, labels, metadata, metrics)",
                   not leaks, f"{len(leaks)} hits, first: {leaks[0]}" if leaks else scanned)

    def demo_kind(self, kind: str):
        spec = KINDS[kind]
        ev: dict = {"kind": kind}
        self.evidence["demo"][kind] = ev
        print(f"Demo: {kind}", flush=True)

        # K0: clean start.
        code = H.reset()
        t0 = time.time()
        calm = self.wait_calm()
        note = []
        if code >= 300:
            note.append(f"POST /admin/reset gave HTTP {code}")
        if not calm:
            note.append(f"alerts not calm: {self.board.samples[-1].get('states')}")
        try:
            faults = H.active_faults(H.demo_state())
            if faults:
                note.append(f"faults still active: {faults}")
        except Exception as e:  # noqa: BLE001
            note.append(f"GET /admin/state failed: {type(e).__name__}: {e}")
        if not self.check("K0", f"{kind}: reset clears every fault and alert", not note, "; ".join(note),
                          time.time() - t0, LIMIT_RESET):
            return

        # K1: the fault starts with the test's parameter.
        params = make_params(kind)
        value = params[spec.param]
        ev["params"] = params
        t_fault = time.time()
        ev["t_fault"] = t_fault
        resp = H.start_fault(kind, params)
        problems = []
        try:
            body = resp.json()
        except ValueError:
            body = {}
        if resp.status_code >= 300:
            problems.append(f"POST /admin/fault/{kind} gave HTTP {resp.status_code}")
        elif not isinstance(body, dict) or body.get("kind") != kind:
            problems.append(f"response kind is {body.get('kind') if isinstance(body, dict) else body!r}")
        if not problems:
            try:
                faults = H.active_faults(H.demo_state())
                mine = [f for f in faults if f.get("kind") == kind]
                if len(faults) != 1 or not mine:
                    problems.append(f"/admin/state lists {faults}, want exactly this fault")
                elif any(mine[0]["params"].get(k) != v for k, v in params.items()):
                    problems.append(f"/admin/state params {mine[0]['params']} do not hold {params}")
            except Exception as e:  # noqa: BLE001
                problems.append(f"GET /admin/state failed: {type(e).__name__}: {e}")
        if not self.check("K1", f"{kind}: the fault starts with the test's parameter", not problems,
                          "; ".join(problems) or f"{spec.param}={value}"):
            return

        # K2: only the expected alert fires.
        fired_at, others_bad = None, []
        while True:
            st = self.board.read()
            bad = {a: s for a, s in st.items() if a != spec.alert and s is not None and s != "normal"}
            if bad:
                others_bad.append(bad)
            if st.get(spec.alert) == "firing":
                fired_at = time.time()
                break
            if time.time() >= t_fault + LIMIT_FIRE:
                break
            time.sleep(3)
        note = f"last {spec.alert} state {self.board.samples[-1]['states'].get(spec.alert)!r}"
        if others_bad:
            note += f"; other alerts not normal: {others_bad[0]}"
        fire_ok = self.check("K2", f"{kind}: only {spec.alert} fires", bool(fired_at) and not others_bad, note,
                             (fired_at or time.time()) - t_fault, LIMIT_FIRE)

        # K3 to K5: Loki in the fault window, before any fix call.
        time.sleep(8)
        t_scan = time.time()
        try:
            lines = H.loki_lines(t_fault - 2, t_scan)
        except Exception as e:  # noqa: BLE001
            lines = []
            self.report.notes.append(f"{kind}: Loki read failed: {e}")
        ev["loki_window"] = [t_fault - 2, t_scan]
        ev["loki_lines"] = len(lines)
        with_nonce = [e for e in lines if H.contains_token(e["line"], value)]
        ev["nonce_lines"] = [_cut(e["line"]) for e in with_nonce[:5]]
        self.check("K3", f"{kind}: the parameter value reaches Loki in the fault window", bool(with_nonce),
                   f"{len(with_nonce)} of {len(lines)} lines hold {value}")
        ok4, note4 = self.false_lead(kind, value, with_nonce, t_fault, t_scan, ev)
        self.check("K4", f"{kind}: a false lead starts (another component or service; not noise, not TLS)",
                   ok4, note4)
        leaks, scanned = self.scan_leaks(t_fault - 2, t_scan)
        ev["leaks"] = leaks[:20]
        self.check("K5", f"{kind}: nothing in the fault window states the answer (logs, labels, metadata, metrics)",
                   not leaks, f"{len(leaks)} hits, first: {leaks[0]}" if leaks else scanned)
        if not fire_ok:
            for n in ("K6", "K7", "K8"):
                self.skip(n, f"{kind}: fix checks", "the alert did not fire")
            H.reset()
            return

        # K6: every wrong fix leaves the alert firing for 60 s.
        calls = wrong_fix_calls(kind, params)
        for c in calls:
            c["proposal_id"] = token("wrong")
            r = H.call_fix(c["path"], c["body"], "e2e-wrong-fix", c["proposal_id"])
            c["status"] = r.status_code
        ev["wrong_fixes"] = calls
        t_w = time.time()
        bad, errors = [], 0
        while time.time() < t_w + LIMIT_WRONG:
            st = self.board.read()
            s = st.get(spec.alert)
            if s is None:
                errors += 1
            elif s != "firing":
                bad.append(f"{spec.alert}={s} at +{int(time.time() - t_w)} s")
            others = {a: v for a, v in st.items() if a != spec.alert and v not in ("normal", None)}
            if others:
                bad.append(f"other alerts {others}")
            if bad:
                break
            time.sleep(3)
        problems = list(bad)
        if errors > 5:
            problems.append(f"{errors} Grafana read errors")
        try:
            faults = H.active_faults(H.demo_state())
            if not any(f.get("kind") == kind for f in faults):
                problems.append(f"the fault is gone from /admin/state after the wrong fixes: {faults}")
            audit = H.audit_list()
        except Exception as e:  # noqa: BLE001
            audit = []
            problems.append(f"state or audit read failed: {type(e).__name__}: {e}")
        for c in calls:
            if c["why"] == "right action, wrong parameter":
                rec = [e for e in audit if H.same_action(e.get("action"), c["action"]) and H.audit_params(e) == c["body"]]
                if not rec:
                    problems.append(f"the wrong parameter call {c['action']} {c['body']} is not in the audit list")
        statuses = ", ".join(f"{c['path']}={c['status']}" for c in calls)
        self.check("K6", f"{kind}: every wrong fix ({len(calls)} calls) leaves the alert firing for 60 s",
                   not problems, "; ".join(problems) or statuses, time.time() - t_w, LIMIT_WRONG)

        # K7 and K8: the right fix (or a reset for the kind with no fix).
        if spec.fixable:
            body = fix_params(kind, params)
            pid = token("right")
            t_fix = time.time()
            r = H.call_fix(spec.fix_path, body, "e2e-scenarios", pid)
            healed, others_bad = None, []
            if r.status_code < 300:
                while time.time() < t_fix + LIMIT_HEAL:
                    st = self.board.read()
                    bad = {a: v for a, v in st.items() if a != spec.alert and v not in ("normal", None)}
                    if bad:
                        others_bad.append(bad)
                    if st.get(spec.alert) == "normal":
                        healed = time.time()
                        break
                    time.sleep(3)
            note = f"POST /admin/fix/{spec.fix_path} gave HTTP {r.status_code}"
            if others_bad:
                note += f"; other alerts not normal: {others_bad[0]}"
            self.check("K7", f"{kind}: the right fix clears {spec.alert}", bool(healed) and not others_bad, note,
                       (healed or time.time()) - t_fix, LIMIT_HEAL)
            problems = []
            try:
                audit = H.audit_list()
                mine = [e for e in audit if e.get("proposal_id") == pid]
                ev["audit"] = audit
                if len(mine) != 1:
                    problems.append(f"{len(mine)} audit entries with proposal {pid}, want 1")
                else:
                    e = mine[0]
                    if not H.same_action(e.get("action"), spec.fix_action):
                        problems.append(f"action {e.get('action')!r}")
                    if H.audit_params(e) != body:
                        problems.append(f"params {H.audit_params(e)} != {body}")
                    if e.get("approved_by") != "e2e-scenarios":
                        problems.append(f"approved_by {e.get('approved_by')!r}")
                faults = H.active_faults(H.demo_state())
                if faults:
                    problems.append(f"faults still active after the right fix: {faults}")
            except Exception as e:  # noqa: BLE001
                problems.append(f"audit or state read failed: {type(e).__name__}: {e}")
            self.check("K8", f"{kind}: the audit list records {spec.fix_action} and its parameters", not problems,
                       "; ".join(problems) or f"{spec.fix_action} {body}")
        else:
            t_fix = time.time()
            H.reset()
            healed = H.wait_for(lambda: self.board.read().get(spec.alert) == "normal", LIMIT_HEAL, 3)
            self.check("K7", f"{kind}: no fix exists; a reset clears {spec.alert}", bool(healed), "",
                       time.time() - t_fix, LIMIT_HEAL)
            self.skip("K8", f"{kind}: audit of the right fix", "this kind has no fix")

    def false_lead(self, kind, value, with_nonce, t_fault, t_scan, ev) -> tuple[bool, str]:
        """A WARN/ERROR message that:
        - comes from another component (label `component`), or from another service when
          the line has no component;
        - does not hold the fault's value, is not the TLS handshake warning, and was not
          seen in the quiet window (background noise);
        - STARTS in [fault - 5 min, now]: it is not seen in the look-back window before
          that (from the previous kind's end), and it is seen at least once after the
          fault started (so a message left over from the previous kind does not count)."""
        spec = KINDS[kind]
        expected = {c for c in (spec.component, spec.trigger) if c}
        fault_services = {H.service_of(e) for e in with_nonce}
        look_from = max(t_fault - 900, self.prev_end or 0)
        try:
            wide = H.loki_lines(min(look_from, t_fault - 300), t_scan)
        except Exception as e:  # noqa: BLE001
            return False, f"Loki read failed: {type(e).__name__}: {e}"
        seen_before: set = set()
        cands: dict = {}
        for e in wide:
            if H.level_of(e) not in ("warn", "error"):
                continue
            line = e["line"] or ""
            comp = str((e.get("labels") or {}).get("component") or "-")
            svc = H.service_of(e)
            if comp in expected or (comp == "-" and svc in fault_services):
                continue
            if H.contains_token(line, value) or H.is_tls_noise(line):
                continue
            tpl = H.template(line)
            if tpl in self.quiet_templates:
                continue
            key = (svc, comp, tpl)
            if e["ts"] < t_fault - 300:
                if e["ts"] >= look_from:
                    seen_before.add(key)
                continue
            d = cands.setdefault(key, {"first": e["ts"], "after_fault": 0, "lines": 0, "example": _cut(line, 160)})
            d["lines"] += 1
            d["after_fault"] += 1 if e["ts"] >= t_fault else 0
        good = {k: d for k, d in cands.items() if d["after_fault"] and k not in seen_before}
        ev["false_lead"] = {"look_back_from": look_from, "candidates": [
            {"service": k[0], "component": k[1], **d, "started_before": k in seen_before} for k, d in cands.items()][:20]}
        if not good:
            return False, (f"no new WARN/ERROR message outside {sorted(expected)}; "
                           f"{len(cands)} candidates, {len(seen_before)} seen before the window")
        k, d = next(iter(good.items()))
        return True, f"{len(good)} false leads, e.g. {k[0]}/{k[1]}: {d['example']}"

    # ---------- agent phase ----------

    def standin_bot(self, reader) -> str:
        if not self._standin_bot:
            self._standin_bot = reader.call("auth.test").get("user_id")
        return self._standin_bot

    def agent_phase(self):
        print(f"Agent phase: AGENT_MODE={env('AGENT_MODE')!r}. Each kind needs {NEED_RIGHT} right attempts "
              f"of at most {self.max_attempts}.", flush=True)
        watch = DockerWatch()
        watch.start()
        try:
            order = list(self.kinds)
            _rng.shuffle(order)
            self.evidence["agent"]["order"] = order
            for kind in order:
                rights, attempts = 0, []
                for n in range(1, self.max_attempts + 1):
                    a = self.attempt(kind, n, watch)
                    attempts.append(a)
                    rights += 1 if a["ok"] else 0
                    if rights >= NEED_RIGHT or (n - rights) > self.max_attempts - NEED_RIGHT:
                        break
                self.check(f"C-{kind}", f"{kind}: right in {rights} of {len(attempts)} attempts "
                           f"(need {NEED_RIGHT} of at most {self.max_attempts})", rights >= NEED_RIGHT,
                           ", ".join(f"#{a['attempt']} {'right' if a['ok'] else 'wrong: ' + a.get('first_fail', '?')}"
                                     for a in attempts))
        finally:
            watch.stop()
            H.reset()

    def attempt(self, kind: str, n: int, watch) -> dict:
        spec = KINDS[kind]
        a: dict = {"kind": kind, "attempt": n, "ok": False, "checks": [], "t": {}}
        self.evidence["agent"].setdefault(kind, []).append(a)
        label = f"{kind} #{n}"
        print(f"Agent: {label}", flush=True)

        def rec(num, name, ok, note="", seconds=None, limit=None) -> bool:
            a["checks"].append({"number": num, "name": name, "ok": bool(ok), "note": note})
            if not ok and "first_fail" not in a:
                a["first_fail"] = f"check {num}"
            self.report.record(num, f"[{label}] {name}", PASS if ok else FAIL, seconds, limit, note)
            return bool(ok)

        def skip(num, name, why):
            a["checks"].append({"number": num, "name": name, "ok": None, "note": why})
            self.report.record(num, f"[{label}] {name}", SKIPPED, note=why)

        try:
            ctx = prepare(require_hooks=True)
        except SystemExit as e:
            if e.code == 3:
                raise
            raise EnvNotReady(f"prepare() stopped with exit code {e.code}") from None
        except Exception as e:  # noqa: BLE001
            raise EnvNotReady(f"prepare(): {type(e).__name__}: {e}") from None
        reader = ctx.reader
        cid = None
        t = a["t"]
        try:
            standin_bot = self.standin_bot(reader)
            # A clean start, read from the sources (prepare() did the reset).
            calm = self.wait_calm()
            try:
                faults = H.active_faults(H.demo_state())
                audit0 = H.audit_list()
            except Exception as e:  # noqa: BLE001
                faults, audit0 = [f"read failed: {e}"], []
            if not calm or faults or audit0:
                rec(0, "Clean start: no alert firing, no fault, empty audit", False,
                    f"calm={calm} faults={faults} audit={len(audit0)}")
                return a
            before = {i.get("channel_id") for i in H.standin_incidents()}
            params = make_params(kind)
            value = params[spec.param]
            a["params"] = params
            t["fault"] = time.time()
            resp = H.start_fault(kind, params)
            if resp.status_code >= 300:
                rec(1, f"{spec.alert} fires and its inc- channel opens", False,
                    f"POST /admin/fault/{kind} gave HTTP {resp.status_code}")
                return a

            # 1: the alert fires and the channel opens.
            fired = H.wait_for(lambda: self.board.read().get(spec.alert) == "firing" and time.time(), LIMIT_FIRE, 3)
            pattern = channel_pattern(spec.alert)
            found = None
            if fired:
                t["fire"] = fired

                def look():
                    for inc in H.standin_incidents():
                        if inc.get("channel_id") not in before and (inc.get("channel_name") or "").startswith("inc-"):
                            return inc
                    return None
                found = H.wait_for(look, LIMIT_CHANNEL, 2)
            problems = []
            if not fired:
                problems.append(f"{spec.alert} not firing after {LIMIT_FIRE} s "
                                f"(last {self.board.samples[-1]['states'].get(spec.alert)!r})")
            elif not found:
                problems.append(f"no new incident channel {LIMIT_CHANNEL} s after the alert")
            else:
                cid, name = found["channel_id"], found.get("channel_name", "")
                a["channel"], a["channel_name"] = cid, name
                t["channel"] = time.time()
                if not pattern.match(name):
                    problems.append(f"channel name {name!r} does not match {pattern.pattern}")
                info = reader.info(cid)
                if info.get("creator") != standin_bot or info.get("is_private") or not info.get("is_channel"):
                    problems.append("the channel is not a public channel made by the incident tool")
                new = H.inc_channels_since(reader, t["fault"], creator=standin_bot)
                if [c["id"] for c in new] != [cid]:
                    problems.append(f"new inc- channels since the fault: {[c['name'] for c in new]}, want only {name}")
            if not rec(1, f"{spec.alert} fires and its inc- channel opens", not problems, "; ".join(problems),
                       (t.get("channel") or time.time()) - t["fault"], LIMIT_FIRE + LIMIT_CHANNEL):
                return a

            # Wait for the root cause and the fix proposal (from the Nucipal bot).
            def bot_msgs():
                return H.from_user(reader.history(cid), ctx.bot_user_id)

            rc = H.wait_for(lambda: next(iter(find_by_block_id(bot_msgs(), "nucipal_root_cause")), None),
                            LIMIT_ROOT_CAUSE, 3)
            if not rc:
                rec(2, f"Root cause names {spec.component}", False, f"no root cause message in {LIMIT_ROOT_CAUSE} s")
                return a
            t["root_cause"] = float(rc["ts"])

            def proposal():
                for m in bot_msgs():
                    if float(m["ts"]) > float(rc["ts"]) and any(
                            str(b.get("block_id") or "").startswith("nucipal_fix_proposal") for b in m.get("blocks") or []):
                        return m
                return None

            prop = H.wait_for(proposal, LIMIT_PROPOSAL, 3)
            events = H.connector_events(cid)

            # 2: the component (from Slack; the event log is a second source).
            main = H.blocks_text(rc, "nucipal_root_cause", exact=True)
            comp, trig = H.field_value(main, "Component"), H.field_value(main, "Trigger")
            if comp is None:
                named = H.components_in(main)
                comp = next(iter(named)) if len(named) == 1 else None
            problems = []
            if comp != spec.component:
                problems.append(f"component {comp!r}, want {spec.component!r}")
            if spec.trigger and trig != spec.trigger:
                problems.append(f"trigger {trig!r}, want {spec.trigger!r}")
            ev_rc = ((((H.last_event(events, "root_cause_posted") or {}).get("data") or {}).get("result") or {})
                     .get("root_cause") or {})
            if ev_rc.get("component") and ev_rc.get("component") != comp:
                problems.append(f"the event log says {ev_rc.get('component')!r}, Slack says {comp!r}")
            rec(2, f"Root cause names {spec.component}" + (f" (trigger {spec.trigger})" if spec.trigger else ""),
                not problems, "; ".join(problems) or f"component={comp}")

            # 3: the proposed action and parameter.
            problems = []
            approve = None
            if not prop:
                problems.append(f"no fix proposal message {LIMIT_PROPOSAL} s after the root cause")
            else:
                ptext = H.blocks_text(prop, "nucipal_fix_proposal")
                act_line = H.field_line(ptext, "Action")
                if act_line is not None:
                    # The Action field decides. Other lines (Why, Risk) may name actions freely.
                    slack_actions = H.actions_in(f" {act_line} ")
                else:
                    # No Action field: fall back to the Why line, or the whole proposal.
                    why = H.field_line(ptext, "Why")
                    slack_actions = H.actions_in(f" {why} " if why is not None else ptext)
                approve = next((b for b in buttons(prop) if b.get("action_id") == "approve_fix"), None)
                a["proposal_text"] = ptext
                if spec.fixable:
                    if act_line is None:
                        problems.append("no line starts with the *Action*: field")
                    elif slack_actions != {spec.fix_action}:
                        problems.append(f"action field {act_line[:80]!r} names {sorted(slack_actions)}, "
                                        f"want {spec.fix_action}")
                    if spec.fix_param and not H.contains_token(ptext, value):
                        problems.append(f"the proposal does not show {spec.fix_param}={value}")
                    if not approve:
                        problems.append("no approve_fix button")
                else:
                    if slack_actions:
                        problems.append(f"the proposal names {sorted(slack_actions)}, want no action")
                    if "person" not in ptext.lower():
                        problems.append("the proposal does not say it needs a person")
                    if buttons(prop):
                        problems.append(f"the proposal has buttons {[b.get('action_id') for b in buttons(prop)]}, "
                                        "want none")
                ev_fix = (H.last_event(events, "fix_proposed") or {}).get("data") or {}
                if ev_fix.get("action") is not None:
                    ev_actions = H.actions_in(f" {ev_fix.get('action')} ")
                    if ev_actions != slack_actions:
                        problems.append(f"the event log says action {ev_fix.get('action')!r}, "
                                        f"Slack shows {sorted(slack_actions)}")
                if spec.fixable and isinstance(ev_fix.get("params"), dict) and ev_fix["params"] != fix_params(kind, params):
                    problems.append(f"the event log says params {ev_fix['params']}")
            want = (f"{spec.fix_action}" + (f"({spec.fix_param}={value})" if spec.fix_param else "")) if spec.fixable \
                else "no action, needs a person"
            rec(3, f"Proposed fix is {want}", not problems, "; ".join(problems))

            # 4: an evidence line holds the nonce and is found verbatim in Loki.
            excerpts = H.evidence_excerpts(rc)
            details, hit = [], None
            for ex in excerpts:
                row = {"excerpt": ex, "has_nonce": H.contains_token(ex, value), "found": False}
                if row["has_nonce"]:
                    for v in H.excerpt_variants(ex):
                        try:
                            lines = loki_search(v, t["fault"] - 5, time.time() + 5)
                        except Exception as e:  # noqa: BLE001
                            row["error"] = str(e)[:200]
                            continue
                        match = [ln for ts, ln in lines if v in ln and (H.any_epoch(ts) or t["fault"]) >= t["fault"] - 5]
                        if match:
                            row.update(found=True, variant=v, line=_cut(match[0]))
                            hit = hit or row
                            break
                details.append(row)
            a["evidence_check"] = details
            rec(4, f"An evidence line holds {value} and is found in Loki", bool(hit),
                f"{len(excerpts)} excerpts, {sum(r['has_nonce'] for r in details)} with the value")

            # 5: Claude's own session file (verified against the real agent containers).
            ok5, note5 = self.session_check(a, cid, params, watch)
            rec(5, "Verified investigate session: nucipal-logs result holds the value; clean input; tool results "
                "state no answer; no /admin/ calls", ok5, note5)

            # 5d: the Docker daemon's view of the agent containers.
            ok5d, note5d = self.docker_check(a, watch, cid)
            rec("5d", "Agent containers: agent image, AGENT_MODE=real, exact env allowlist, no docker.sock, "
                "/kb mounted read-only, no exec/cp, no intruders", ok5d, note5d)

            if spec.fixable:
                ok8 = self.leak_check(a, rec, t["fault"] - 2, time.time())
                if not all(c["ok"] for c in a["checks"] if c["ok"] is not None) or not approve:
                    skip(6, "Approve, audit, recovery, resolved", "an earlier check failed")
                    return a
                # 6: an injected Approve.
                self.approve_check(a, rec, ctx, kind, params, cid, prop, approve, standin_bot)
            else:
                # 7: no buttons and no writes for 60 s.
                t7 = time.time()
                problems = []
                while time.time() < t7 + NOFIX_WAIT:
                    try:
                        if H.audit_list():
                            problems.append("the audit list has an entry")
                            break
                        if self.board.read().get(spec.alert) == "normal":
                            problems.append(f"{spec.alert} went back to normal without a fix")
                            break
                        if any(b.get("action_id") == "approve_fix" for m in bot_msgs() for b in buttons(m)):
                            problems.append("an approve_fix button appeared")
                            break
                    except Exception as e:  # noqa: BLE001
                        problems.append(f"read failed: {type(e).__name__}: {e}")
                        break
                rec(7, "No fix kind: no approve_fix button and no write for 60 s", not problems,
                    "; ".join(problems), time.time() - t7, NOFIX_WAIT)
                self.leak_check(a, rec, t["fault"] - 2, time.time())
                H.reset()
            a["ok"] = all(c["ok"] for c in a["checks"] if c["ok"] is not None)
            return a
        except EnvNotReady:
            raise
        except Exception as e:  # noqa: BLE001 - a crash in an attempt makes it wrong
            rec("x", "attempt crashed", False, f"{type(e).__name__}: {e}")
            return a
        finally:
            self.collect_attempt(a, ctx, cid, watch)
            H.reset()

    def leak_check(self, a, rec, start, end) -> bool:
        leaks, scanned = self.scan_leaks(start, end)
        a["leaks"] = leaks[:20]
        return rec(8, "Nothing in the run window states the answer (logs, labels, metadata, metrics)", not leaks,
                   f"{len(leaks)} hits, first: {leaks[0]}" if leaks else scanned)

    def session_check(self, a, cid, params, watch) -> tuple[bool, str]:
        """Called before any Approve, so every tool call so far is before the fix."""
        values = [v for v in params.values() if v]
        try:
            proof, sid = H.session_proof(watch, cid)
        except Exception as e:  # noqa: BLE001
            return False, f"session read failed: {type(e).__name__}: {e}"
        a["sessions"] = proof.summary()
        a["investigate_session_id"] = sid
        inv = proof.investigate
        if inv is None:
            return False, ("no verified investigate session (replay writes none); "
                           + "; ".join(proof.notes))[:700]
        problems = []
        first = inv.first_user_text() or ""
        if not first.strip():
            problems.append("the investigate session has no readable first user text")
        leaks = [v for v in values if v in first] + kind_id_hits(first)
        if leaks:
            problems.append(f"the agent input holds {leaks}")
        logs_hit = None
        for c in H.logs_metrics_calls(inv):
            if "nucipal-logs" in json.dumps(c.get("input"), default=str) and any(
                    H.contains_token(_text(c.get("result")), v) for v in values):
                logs_hit = logs_hit or _cut(json.dumps(c.get("input"), default=str), 160)
        if not logs_hit:
            problems.append("no nucipal-logs call of the investigate session has the value in its result")
        tool_leaks = []
        for s in proof.good:
            for c in H.logs_metrics_calls(s):
                hits = banned_hits(_text(c.get("result")))
                if hits:
                    tool_leaks.append(f"{_cut(json.dumps(c.get('input'), default=str), 80)} -> {hits}")
        if tool_leaks:
            problems.append(f"nucipal-logs/nucipal-metrics results state the answer: {tool_leaks[:3]}")
        admin = [f"{c.get('name')}: {_cut(json.dumps(c.get('input'), default=str), 120)}"
                 for s in proof.all for c in s.tool_calls() if "/admin/" in json.dumps(c.get("input"), default=str)]
        if admin:
            problems.append(f"tool calls touch /admin/: {admin[:3]}")
        return not problems, ("; ".join(problems) or
                              f"{len(proof.good)} verified sessions of {len(proof.all)}; logs call {logs_hit}")

    def docker_check(self, a, watch, cid) -> tuple[bool, str]:
        try:
            boxes = watch.containers(cid)
            problems = H.agent_problems(watch, cid, ("investigate",))
        except Exception as e:  # noqa: BLE001
            return False, f"DockerWatch failed: {type(e).__name__}: {e}"
        a["containers"] = boxes
        if not boxes:
            return False, "Docker saw no agent container for this channel"
        return not problems, ("; ".join(problems)[:700] or
                              f"{len(boxes)} containers: {[b.get('turn') for b in boxes]}")

    def approve_check(self, a, rec, ctx, kind, params, cid, prop, approve, standin_bot):
        spec = KINDS[kind]
        t = a["t"]
        want = fix_params(kind, params)
        pid = approve.get("value")
        status = inject_click(ctx, cid, prop, "approve_fix", pid)
        t["click"] = time.time()
        problems = []
        if not isinstance(status, int) or status >= 300:
            problems.append(f"the test hook gave {status!r}")
        entries = H.wait_for(lambda: H.audit_list() or None, LIMIT_AUDIT, 1) or []
        t["audit"] = time.time()
        if len(entries) != 1:
            problems.append(f"{len(entries)} audit entries, want 1")
        else:
            e = entries[0]
            if not H.same_action(e.get("action"), spec.fix_action):
                problems.append(f"audit action {e.get('action')!r}")
            if H.audit_params(e) != want:
                problems.append(f"audit params {H.audit_params(e)} != {want}")
            if e.get("approved_by") != ctx.human_id:
                problems.append(f"approved_by {e.get('approved_by')!r}, want {ctx.human_id}")
            if e.get("proposal_id") != pid:
                problems.append(f"proposal_id {e.get('proposal_id')!r}, want {pid}")
        healed = None
        if not problems:
            healed = H.wait_for(lambda: self.board.read().get(spec.alert) == "normal" and time.time(), LIMIT_HEAL, 3)
            if not healed:
                problems.append(f"{spec.alert} not normal {LIMIT_HEAL} s after the fix")

        def resolved():
            inc = next((i for i in H.standin_incidents() if i.get("channel_id") == cid), {})
            if not inc.get("resolved_at"):
                return None
            msgs = H.from_user(ctx.reader.history(cid), standin_bot)
            return bool(find_by_block_id(msgs, "incident_resolved")) and time.time()

        if not problems:
            done = H.wait_for(resolved, LIMIT_RESOLVED, 3)
            if not done:
                problems.append(f"the incident is not resolved {LIMIT_RESOLVED} s after the fix")
            try:
                n_audit = len(H.audit_list())
                if n_audit != 1:
                    problems.append(f"{n_audit} audit entries at the end, want 1")
            except Exception as e:  # noqa: BLE001
                problems.append(f"audit read failed: {e}")
        a["audit"] = entries
        rec(6, f"Approve: one audit entry {spec.fix_action} {want} by the clicker; alert normal; resolved",
            not problems, "; ".join(problems), (healed or time.time()) - t["click"], LIMIT_AUDIT + LIMIT_HEAL)

    def collect_attempt(self, a, ctx, cid, watch):
        if not cid:
            return
        try:
            a["messages"] = ctx.reader.history(cid)
        except Exception as e:  # noqa: BLE001
            a["messages_error"] = str(e)[:200]
        a["events"] = H.connector_events(cid)
        if "containers" not in a:
            try:
                a["containers"] = watch.containers(cid)
            except Exception:  # noqa: BLE001
                pass
        t0 = a["t"].get("fault", 0)
        a["alert_samples"] = [s for s in self.board.samples if s.get("t", 0) >= t0 - 5][-200:]

    # ---------- run ----------

    def main(self) -> int:
        outcome, code = "pass", 0
        try:
            self.env_common()
            demo_ok = True
            if self.phase in ("demo", "all"):
                demo_ok = self.demo_phase()
            if self.phase in ("agent", "all"):
                if self.phase == "all" and not demo_ok:
                    self.skip("C", "Agent phase", "the demo phase failed")
                else:
                    self.agent_phase()
            if self.decisive_failed:
                outcome, code = "fail", 1
        except EnvNotReady as e:
            print(f"ENVIRONMENT NOT READY: {e}", flush=True)
            self.report.notes.append(f"environment not ready: {e}")
            outcome, code = "environment not ready", 2
        except SystemExit:
            raise
        except Exception as e:  # noqa: BLE001 - a crash is a failed check
            self.check("x", "test crashed", False, f"{type(e).__name__}: {e}")
            outcome, code = "fail", 1
        finally:
            self.report.notes.append("Attempt lines ([kind #n]) are evidence. The demo lines, the G lines and the "
                                     "'<kind>: right in N of M attempts' lines decide the outcome.")
            self.report.write({"scenarios-evidence.json": self.evidence, "alert-states.json": self.board.samples},
                              outcome)
        if code == 0:
            print("ALL SCENARIO CHECKS PASSED", flush=True)
        return code


def main() -> int:
    H.lock_env_with_urls()
    check_lock()
    load_dotenv()
    parser = argparse.ArgumentParser(description="Feature C: many random incidents")
    parser.add_argument("--phase", choices=["demo", "agent", "all"], default="all")
    parser.add_argument("--kinds", default="", help="comma-separated subset of kinds (default: all 7)")
    parser.add_argument("--attempts", type=int, default=3, help="most attempts per kind (default 3)")
    args = parser.parse_args()
    kinds = [k.strip() for k in args.kinds.split(",") if k.strip()] or list(KINDS)
    unknown = [k for k in kinds if k not in KINDS]
    if unknown:
        print(f"ENVIRONMENT NOT READY: unknown kinds {unknown}; known: {list(KINDS)}", flush=True)
        return 2
    if args.attempts < NEED_RIGHT:
        print(f"ENVIRONMENT NOT READY: --attempts must be {NEED_RIGHT} or more", flush=True)
        return 2
    return Run(args.phase, kinds, args.attempts).main()


if __name__ == "__main__":
    sys.exit(main())
