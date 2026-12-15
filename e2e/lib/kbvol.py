"""The knowledge-base volume `cinipal-kb`, read and saved by helper containers.

The tests never trust the product for KB state: a helper container mounts the
volume and prints hashes or file text. Paths are relative to the volume root
(for example `runbooks/stale-prices.md`). The volume name is exactly
`cinipal-kb` (no override). Helper containers carry the labels of
lib/dockerwatch.HELPER_LABEL_ARGS, so DockerWatch knows they are the test's own.
"""
import subprocess
from datetime import datetime, timezone

from .dockerwatch import HELPER_LABEL_ARGS, KB_VOLUME

VOLUME = KB_VOLUME
HELPER_IMAGE = "cinipal-e2e:latest"


def _run(mounts: list[str], script: str, *args: str, timeout: float = 120) -> subprocess.CompletedProcess:
    cmd = ["docker", "run", "--rm", *HELPER_LABEL_ARGS]
    for m in mounts:
        cmd += ["-v", m]
    cmd += ["--entrypoint", "sh", HELPER_IMAGE, "-c", script, "sh", *args]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def exists(name: str = VOLUME) -> bool:
    return subprocess.run(["docker", "volume", "inspect", name], capture_output=True).returncode == 0


def _clean(path: str) -> str:
    path = (path or "").strip().lstrip("/")
    if ".." in path.split("/"):
        raise ValueError(f"bad KB path {path!r}")
    return path


def snapshot() -> dict[str, str]:
    """{relative path: sha256} of every file. {} when the volume does not exist."""
    if not exists():  # `docker run -v` would create an empty volume; do not.
        return {}
    out = _run([f"{VOLUME}:/kb:ro"], "cd /kb && find . -type f -exec sha256sum {} +")
    if out.returncode != 0:
        raise RuntimeError(f"KB snapshot failed: {out.stderr.strip()[:300]}")
    snap = {}
    for line in out.stdout.splitlines():
        if "  " not in line:
            continue
        digest, path = line.split("  ", 1)
        snap[path[2:] if path.startswith("./") else path] = digest.strip()
    return snap


def read(path: str) -> str:
    if not exists():
        raise FileNotFoundError(f"volume {VOLUME} does not exist")
    out = _run([f"{VOLUME}:/kb:ro"], 'cat -- "/kb/$1"', _clean(path))
    if out.returncode != 0:
        raise FileNotFoundError(f"{path}: {out.stderr.strip()[:200]}")
    return out.stdout


def listdir(path: str) -> list[str]:
    if not exists():
        return []
    out = _run([f"{VOLUME}:/kb:ro"], 'ls -1A -- "/kb/$1"', _clean(path))
    if out.returncode != 0:
        return []
    return [line for line in out.stdout.splitlines() if line]


def backup() -> str:
    """Copy the volume into a new volume `cinipal-kb-backup-<ts>`. Returns its name."""
    if not exists():
        raise RuntimeError(f"volume {VOLUME} does not exist")
    name = f"{VOLUME}-backup-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    made = subprocess.run(["docker", "volume", "create", name], capture_output=True, text=True)
    if made.returncode != 0:
        raise RuntimeError(f"docker volume create {name}: {made.stderr.strip()[:200]}")
    out = _run([f"{VOLUME}:/from:ro", f"{name}:/to"], "cp -a /from/. /to/")
    if out.returncode != 0:
        raise RuntimeError(f"KB backup failed: {out.stderr.strip()[:300]}")
    return name


def restore(name: str) -> None:
    """Wipe the content of `cinipal-kb` and copy the backup back."""
    if not exists(name):
        raise RuntimeError(f"backup volume {name} does not exist")
    out = _run([f"{VOLUME}:/kb", f"{name}:/from:ro"], "find /kb -mindepth 1 -delete && cp -a /from/. /kb/")
    if out.returncode != 0:
        raise RuntimeError(f"KB restore failed: {out.stderr.strip()[:300]}")


def remove(name: str) -> None:
    """Delete a backup volume (after a good restore)."""
    subprocess.run(["docker", "volume", "rm", name], capture_output=True)


def diff(before: dict[str, str], after: dict[str, str]) -> dict[str, list[str]]:
    return {
        "added": sorted(p for p in after if p not in before),
        "removed": sorted(p for p in before if p not in after),
        "changed": sorted(p for p in after if p in before and after[p] != before[p]),
    }
