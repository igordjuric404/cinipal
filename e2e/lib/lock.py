"""The test lock (docs/night-plan.md, "Rules that make the tests cheat-proof").

`e2e/lock.sh` writes `e2e/LOCK.sha256` (shasum format, paths relative to the
repo root). `check_lock()` runs first in every night test and exits 3 when:

- the lock file is missing, unless E2E_LOCK_REQUIRED=0 (only for the red runs
  before the first lock);
- a listed `e2e/` file is missing here or has another sha256;
- ANY file under e2e/ (except runs/ and the lock file itself) is not listed:
  a new `e2e/httpx.py` or `e2e/lib/x.py` could change what the tests do;
- a `__pycache__` folder or a `.pyc` file is under e2e/;
- PYTHONPATH, PYTHONSTARTUP or PYTHONHOME is set, or E2E_HELPER_IMAGE or
  KB_VOLUME is set to a value other than its default.

Paths outside `e2e/` (agent fixtures, the simulated VM) are not inside the
e2e container; the gate checks them with `shasum -c e2e/LOCK.sha256` on the host.
"""
import hashlib
import os
import sys

from .config import E2E_DIR

LOCK_PATH = E2E_DIR / "LOCK.sha256"
SKIP_TOP = {"runs"}            # the evidence folder (a mount)
SKIP_NAMES = {".DS_Store"}     # macOS folder metadata, never code
ENV_DEFAULTS = {               # name -> the only allowed value ("" = must be unset or empty)
    "PYTHONPATH": "",
    "PYTHONSTARTUP": "",
    "PYTHONHOME": "",
    "E2E_HELPER_IMAGE": "nucipal-e2e:latest",
    "KB_VOLUME": "nucipal-kb",
}


def _sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _parse(text: str) -> dict[str, str]:
    """shasum lines `<hash>  <path>` (or `<hash> *<path>`) -> {path: hash}."""
    listed = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 1)
        if len(parts) != 2:
            continue
        digest, path = parts
        listed[path.lstrip("*").strip()] = digest.lower()
    return listed


def _stop(problems: list[str]) -> None:
    print("lock: MISMATCH against e2e/LOCK.sha256", flush=True)
    for p in problems:
        print(f"  {p}", flush=True)
    print("lock: stop (exit 3). Only the test writer may change locked files.", flush=True)
    sys.exit(3)


def _env_problems() -> list[str]:
    problems = []
    for name, default in ENV_DEFAULTS.items():
        value = os.environ.get(name, "")
        if value and value != default:
            problems.append(f"env {name} is set to a non-default value")
    return problems


def _tree_problems(listed: dict[str, str]) -> list[str]:
    problems = []
    for root, dirs, files in os.walk(E2E_DIR, followlinks=False):
        rel_root = os.path.relpath(root, E2E_DIR)
        if rel_root == ".":
            dirs[:] = [d for d in dirs if d not in SKIP_TOP]
        for d in dirs:
            if d == "__pycache__":
                problems.append(f"bytecode folder: e2e/{os.path.normpath(os.path.join(rel_root, d))}/")
        for f in files:
            rel = os.path.normpath(os.path.join(rel_root, f)).replace(os.sep, "/")
            if f in SKIP_NAMES or rel == "LOCK.sha256":
                continue
            if f.endswith(".pyc") or "/__pycache__/" in f"/{rel}":
                problems.append(f"bytecode file: e2e/{rel}")
            elif f"e2e/{rel}" not in listed:
                problems.append(f"not in the lock: e2e/{rel}")
    return problems


def check_lock() -> None:
    problems = _env_problems()
    if not LOCK_PATH.is_file():
        if os.environ.get("E2E_LOCK_REQUIRED", "1") == "0":
            if problems:
                _stop(problems)
            print("lock: not locked yet (E2E_LOCK_REQUIRED=0)", flush=True)
            return
        _stop(problems + ["e2e/LOCK.sha256 is missing (set E2E_LOCK_REQUIRED=0 only before the first lock)"])
    listed = _parse(LOCK_PATH.read_text())
    checked = 0
    for path, digest in sorted(listed.items()):
        if not path.startswith("e2e/"):
            continue
        local = E2E_DIR / path[len("e2e/"):]
        if not local.is_file():
            problems.append(f"missing: {path}")
            continue
        if _sha256(local) != digest:
            problems.append(f"changed: {path}")
        checked += 1
    problems += _tree_problems(listed)
    if problems:
        _stop(problems)
    print(f"lock: {checked} e2e files match e2e/LOCK.sha256", flush=True)
