"""The implementation plan in docs/plan/ stays consistent: every P0/P1 requirement is in exactly one
ticket, statuses and dependencies are valid, and the board in TRACKER.md matches the ticket files.
Fix a failure with `make plan` (it rebuilds the board and prints what is wrong)."""
import importlib.util

from conftest import ROOT

SPEC = importlib.util.spec_from_file_location("plan", ROOT / "scripts" / "plan.py")
plan = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(plan)


def test_plan_and_tracker_agree(capsys):
    code = plan.main(write=False)
    assert code == 0, capsys.readouterr().out
