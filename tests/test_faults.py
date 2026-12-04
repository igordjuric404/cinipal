"""demo/app/faults.py: starting faults, the fix endpoint rules, and which fix heals which fault."""
import random

import pytest

import faults
from faults import FIXES, HEALS, KINDS, Demo

HEADERS = {"approved_by": "U123", "proposal_id": "p1"}


def make_demo():
    t = [1_800_000_000.0]
    return Demo(log=lambda *a, **k: None, clock=lambda: t[0], rng=random.Random(7))


def test_unknown_fault_is_404():
    status, body = make_demo().start_fault("no-such-kind", None)
    assert status == 404 and set(body["kinds"]) == set(KINDS)


@pytest.mark.parametrize("kind", sorted(KINDS))
def test_every_kind_starts(kind):
    demo = make_demo()
    status, body = demo.start_fault(kind, {KINDS[kind]: "v-1"})
    assert status == 200 and body["params"] == {KINDS[kind]: "v-1"}
    assert [f["kind"] for f in demo.state()["faults"]] == [kind]


def test_alias_starts_the_real_kind():
    demo = make_demo()
    alias, real = next(iter(faults.ALIASES.items()))
    assert demo.start_fault(alias, None)[0] == 200
    assert demo.state()["faults"][0]["kind"] == real


def test_bad_fault_value_is_400():
    assert make_demo().start_fault("db-pool-exhausted", {"pool": "bad value!"})[0] == 400


def test_fix_needs_both_headers():
    status, _ = make_demo().fix("restart-worker-pool", {"pool": "x"}, approved_by=None, proposal_id="p")
    assert status == 400


def test_unknown_fix_is_404():
    assert make_demo().fix("rm-rf", {}, **HEADERS)[0] == 404


@pytest.mark.parametrize("path", sorted(HEALS))
def test_right_fix_heals_its_fault(path):
    demo = make_demo()
    kind = HEALS[path]
    demo.start_fault(kind, {KINDS[kind]: "v-1"})
    body = {FIXES[path]: "v-1"} if FIXES[path] else {}
    status, _ = demo.fix(path, body, **HEADERS)
    assert status < 300
    assert demo.state()["faults"] == []
    assert demo.audit_list()[-1]["approved_by"] == "U123"


@pytest.mark.parametrize("path", sorted(p for p in HEALS if FIXES[p]))
def test_fix_with_the_wrong_value_does_not_heal(path):
    demo = make_demo()
    kind = HEALS[path]
    demo.start_fault(kind, {KINDS[kind]: "v-1"})
    demo.fix(path, {FIXES[path]: "v-2"}, **HEADERS)
    assert [f["kind"] for f in demo.state()["faults"]] == [kind]


def test_fix_refuses_extra_params_and_logs_the_refusal():
    demo = make_demo()
    status, _ = demo.fix("restart-worker-pool", {"pool": "a", "extra": "b"}, **HEADERS)
    assert status == 400
    assert demo.audit_list()[-1]["result"].startswith("refused")


def test_reset_clears_faults():
    demo = make_demo()
    demo.start_fault("db-pool-exhausted", None)
    demo.reset()
    assert demo.state()["faults"] == []
