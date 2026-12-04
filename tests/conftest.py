"""Unit tests: fast, no Docker daemon, no Slack, no model calls. Run with `make test`.

The connector is imported as the package `app` (connector/app/), the demo service
as flat modules (demo/app/faults.py is `faults`), the same way their images run them.
"""
import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "connector"))
sys.path.insert(0, str(ROOT / "demo" / "app"))


def load_oracle():
    """The e2e test oracle e2e/lib/scenarios.py (expected answers for the 7 incident kinds).
    Loaded by file path so the rest of e2e/lib is not imported."""
    path = ROOT / "e2e" / "lib" / "scenarios.py"
    spec = importlib.util.spec_from_file_location("scenarios_oracle", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["scenarios_oracle"] = mod
    spec.loader.exec_module(mod)
    return mod
