"""Packaging tests for control/Dockerfile.

Ensures every local module imported by control/ (and its transitive local imports)
is copied into the production control image, and that control/ never imports from
the connector.* namespace (which is packaged as top-level app.* in the image).
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

from fastapi.testclient import TestClient

from app.store import DEFAULT_ORG_ID
from control.app import create_app
from control.settings import Settings
from control.store import MemoryAuthStore

ROOT = Path(__file__).resolve().parent.parent
CONTROL_DOCKERFILE = ROOT / "control" / "Dockerfile"
LOCAL_TOP_LEVEL_PACKAGES = {
    "analytics",
    "api",
    "app",
    "common",
    "connector",
    "control",
    "gateway",
    "secrets_store",
}


def _final_stage_copy_sources(dockerfile: Path) -> set[Path]:
    """Return every host file path (relative to repo root) copied into the final stage."""
    lines = dockerfile.read_text(encoding="utf-8").splitlines()
    last_from = max(i for i, line in enumerate(lines) if re.match(r"^\s*FROM\s+", line))
    copied: set[Path] = set()
    for line in lines[last_from + 1 :]:
        stripped = line.strip()
        if not stripped.startswith("COPY ") or "--from=" in stripped:
            continue
        parts = stripped.split()[1:]
        if len(parts) < 2:
            continue
        sources = parts[:-1]
        for src in sources:
            if "*" in src:
                for matched in ROOT.glob(src):
                    if matched.is_file():
                        copied.add(matched.relative_to(ROOT))
            else:
                target = ROOT / src
                if target.is_file():
                    copied.add(target.relative_to(ROOT))
                elif target.is_dir():
                    for child in target.rglob("*"):
                        if child.is_file() and "__pycache__" not in child.parts:
                            copied.add(child.relative_to(ROOT))
    return copied


def _resolve_local_module(module_name: str, importing_file: Path) -> list[Path]:
    """Resolve an absolute local module name (as imported inside the image) to repo paths."""
    parts = module_name.split(".")
    top = parts[0]
    if top == "app":
        base = ROOT / "connector" / "app"
        rest = parts[1:]
    elif top in LOCAL_TOP_LEVEL_PACKAGES:
        base = ROOT / top
        rest = parts[1:]
    else:
        return []

    candidate = base.joinpath(*rest) if rest else base
    if candidate.is_dir() and (candidate / "__init__.py").is_file():
        return [(candidate / "__init__.py").relative_to(ROOT)]
    py_file = candidate.with_suffix(".py")
    if py_file.is_file():
        return [py_file.relative_to(ROOT)]
    return []


def _resolve_relative_module(level: int, module: str | None, importing_file: Path) -> list[Path]:
    anchor = importing_file.parent
    for _ in range(level - 1):
        anchor = anchor.parent
    if module:
        candidate = anchor.joinpath(*module.split("."))
        if candidate.is_dir() and (candidate / "__init__.py").is_file():
            return [(candidate / "__init__.py").relative_to(ROOT)]
        py_file = candidate.with_suffix(".py")
        if py_file.is_file():
            return [py_file.relative_to(ROOT)]
        return []
    if (anchor / "__init__.py").is_file():
        return [(anchor / "__init__.py").relative_to(ROOT)]
    return []


def _direct_local_deps(py_file: Path) -> set[Path]:
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    deps: set[Path] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                deps.update(_resolve_local_module(alias.name, py_file))
        elif isinstance(node, ast.ImportFrom):
            if node.level > 0:
                if node.module:
                    deps.update(_resolve_relative_module(node.level, node.module, py_file))
                    for alias in node.names:
                        deps.update(_resolve_relative_module(node.level, f"{node.module}.{alias.name}", py_file))
                else:
                    for alias in node.names:
                        deps.update(_resolve_relative_module(node.level, alias.name, py_file))
            elif node.module:
                top = node.module.split(".")[0]
                if top in LOCAL_TOP_LEVEL_PACKAGES:
                    deps.update(_resolve_local_module(node.module, py_file))
                    for alias in node.names:
                        deps.update(_resolve_local_module(f"{node.module}.{alias.name}", py_file))
    return deps


def test_control_never_imports_connector_namespace() -> None:
    """In the control image, shared connector modules are packaged under top-level `app.*`."""
    offenders: list[str] = []
    for py_file in sorted((ROOT / "control").rglob("*.py")):
        if "tests" in py_file.parts or "__pycache__" in py_file.parts:
            continue
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "connector" or alias.name.startswith("connector."):
                        offenders.append(f"{py_file.relative_to(ROOT)}:{node.lineno}: import {alias.name}")
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                if node.module == "connector" or node.module.startswith("connector."):
                    offenders.append(f"{py_file.relative_to(ROOT)}:{node.lineno}: from {node.module}")
    assert not offenders, "control/ must import shared modules via `app.*`, not `connector.*`:\n" + "\n".join(offenders)


def test_control_dockerfile_copies_all_imported_local_modules() -> None:
    """Every local module reachable from control/app.py, control/main.py, control/cli.py and control/api/*.py is copied."""
    copied = _final_stage_copy_sources(CONTROL_DOCKERFILE)
    entrypoints = [
        ROOT / "control" / "main.py",
        ROOT / "control" / "app.py",
        ROOT / "control" / "cli.py",
        *sorted((ROOT / "control" / "api").glob("*.py")),
    ]

    visited: set[Path] = set()
    queue: list[Path] = [p.relative_to(ROOT) for p in entrypoints]
    while queue:
        rel = queue.pop()
        if rel in visited:
            continue
        visited.add(rel)
        for dep in _direct_local_deps(ROOT / rel):
            if dep not in visited:
                queue.append(dep)

    missing = sorted(str(p) for p in visited if p not in copied)
    assert not missing, "control/Dockerfile is missing local modules imported by control/:\n" + "\n".join(missing)


def test_control_healthz_smoke(tmp_path: Path) -> None:
    """create_app boots cleanly with MemoryAuthStore and serves 200 on /healthz."""
    (tmp_path / "index.html").write_text("<title>Cinipal</title>", encoding="utf-8")
    settings = Settings(public_url="http://localhost:3100", dev_insecure_cookies=True, web_dist=tmp_path)
    app = create_app(settings, MemoryAuthStore(), DEFAULT_ORG_ID)
    client = TestClient(app, base_url=settings.public_url)
    resp = client.get("/healthz")
    assert resp.status_code == 200
    assert resp.json() == {"ok": True}
