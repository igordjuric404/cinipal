"""The knowledge base (feature B): the Docker volume `nucipal-kb`.

The connector mounts it read-write at /kb. Every agent container mounts it read-only.
Only a person's click (runbook.py) writes to it. Plain code, no Slack calls here.

Layout (paths are relative to the KB root):
- `services/<name>.md`   service cards
- `runbooks/<id>.md`     one runbook per kind of problem; `<id>` is the runbook id
- `runbooks/history/`    old versions of runbooks (same bytes)
- `incidents/*.md`       incident notes; front matter `runbook: <id>` links a note to its runbook
"""

import os
import re
import shutil
from datetime import datetime

KB_DIR = os.environ.get("KB_DIR", "/kb")
SEED_DIR = os.environ.get("KB_SEED_DIR", "/opt/nucipal/kb-seed")
ID_MAX = 48

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
_RUNBOOK_REF_RE = re.compile(r"runbooks/([A-Za-z0-9._-]+?)\.md")
_NOTE_REF_RE = re.compile(r"incidents/([A-Za-z0-9._-]+?\.md)")


def root(kb_dir: str | None = None) -> str:
    return kb_dir or KB_DIR


# ---------- seeding ----------

def _visible(names) -> list[str]:
    return [n for n in names if not n.startswith(".")]


def seed(kb_dir: str | None = None, seed_dir: str | None = None) -> str:
    """Copy the seed files (the repo's kb/, mounted at SEED_DIR) that are MISSING in the KB
    volume. Runs at every connector start. An existing file is never overwritten, so approved
    runbooks stay, and new seed files (for example new service cards) still arrive.
    Dot files (for example .DS_Store) are left out. Returns one line for the log."""
    base, src = root(kb_dir), seed_dir or SEED_DIR
    if not os.path.isdir(base):
        return f"KB seed: {base} is not mounted; nothing done"
    if not os.path.isdir(src) or not _visible(os.listdir(src)):
        return f"KB seed: no seed files in {src}; nothing done"
    copied, kept = [], 0
    for d, dirs, files in os.walk(src):
        dirs[:] = sorted(n for n in dirs if not n.startswith("."))
        rel_dir = os.path.relpath(d, src)
        target_dir = base if rel_dir == "." else os.path.join(base, rel_dir)
        if not os.path.isdir(target_dir):
            os.makedirs(target_dir, exist_ok=True)
            os.chmod(target_dir, 0o755)
        for name in sorted(_visible(files)):
            target = os.path.join(target_dir, name)
            if os.path.lexists(target):
                kept += 1
                continue
            tmp = os.path.join(target_dir, f".tmp-seed-{os.getpid()}-{name}")
            shutil.copyfile(os.path.join(d, name), tmp)
            os.chmod(tmp, 0o644)
            os.replace(tmp, target)
            copied.append(os.path.normpath(os.path.join(rel_dir, name)))
    shown = ", ".join(copied[:10]) + (" ..." if len(copied) > 10 else "")
    return f"KB seed: copied {len(copied)} missing files into {base} ({shown or 'none'}); {kept} already there"


# ---------- reading ----------

def front_matter(text: str) -> dict[str, str]:
    """`key: value` lines between a first line `---` and the next `---`."""
    lines = (text or "").splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    out = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return out
        key, sep, value = line.partition(":")
        if sep:
            out[key.strip().lower()] = value.strip().strip("\"'")
    return {}  # no closing line: not front matter


def _read(path: str, limit: int = 20000) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read(limit)
    except OSError:
        return ""


def clean_id(value) -> str | None:
    """A safe runbook id (lower case, digits, hyphens), or None."""
    s = str(value or "").strip().strip("`").lower()
    s = s.rsplit("/", 1)[-1].removesuffix(".md")
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:ID_MAX].strip("-")
    return s if s and _ID_RE.match(s) else None


def runbook_rel(runbook_id: str) -> str:
    return f"runbooks/{runbook_id}.md"


def runbook_exists(runbook_id: str | None, kb_dir: str | None = None) -> bool:
    return bool(runbook_id) and os.path.isfile(os.path.join(root(kb_dir), runbook_rel(runbook_id)))


def resolve_runbook(source, kb_dir: str | None = None) -> str | None:
    """The runbook id that the agent's `seen_before.source` points to, or None.

    `runbooks/<id>.md` gives <id>. An incident note gives the `runbook:` of its front matter.
    A bare id counts only when that runbook file exists."""
    s = str(source or "")
    for ref in _RUNBOOK_REF_RE.findall(s):
        rid = clean_id(ref)
        if rid:
            return rid
    for ref in _NOTE_REF_RE.findall(s):
        rid = clean_id(front_matter(_read(os.path.join(root(kb_dir), "incidents", ref))).get("runbook"))
        if rid:
            return rid
    rid = clean_id(s)
    return rid if runbook_exists(rid, kb_dir) else None


def count_notes(runbook_id: str, kb_dir: str | None = None) -> int:
    """How many incident notes have `runbook: <runbook_id>` in their front matter."""
    folder = os.path.join(root(kb_dir), "incidents")
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return 0
    n = 0
    for name in names:
        if name.startswith(".") or not name.endswith(".md"):
            continue
        if clean_id(front_matter(_read(os.path.join(folder, name), 4000)).get("runbook")) == runbook_id:
            n += 1
    return n


def seen_before(source, kb_dir: str | None = None) -> dict | None:
    """{"runbook_id", "source", "count", "exists"} for the runbook the agent cites, or None.
    `count` is the number of incident notes of that runbook (plain code, exact)."""
    try:
        rid = resolve_runbook(source, kb_dir)
        if not rid:
            return None
        return {"runbook_id": rid, "source": runbook_rel(rid), "count": count_notes(rid, kb_dir),
                "exists": runbook_exists(rid, kb_dir)}
    except Exception as e:  # never stop the incident flow for this
        print(f"KB seen_before failed: {type(e).__name__}: {e}", flush=True)
        return None


# ---------- writing (only after a person's click) ----------

def _atomic_write(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = os.path.join(os.path.dirname(path), f".tmp-{os.getpid()}-{os.path.basename(path)}")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def save_runbook(runbook_id: str, header: str, body: str, now: datetime, kb_dir: str | None = None) -> dict:
    """Write `runbooks/<id>.md` = header line + body. An old version is first copied to
    `runbooks/history/<id>-<UTC time>.md` (same bytes). Returns the relative paths."""
    rid = clean_id(runbook_id)
    if not rid or rid != runbook_id:
        raise ValueError(f"bad runbook id {runbook_id!r}")
    base = root(kb_dir)
    rel = runbook_rel(rid)
    path = os.path.join(base, rel)
    history = None
    if os.path.isfile(path):
        hdir = os.path.join(base, "runbooks", "history")
        os.makedirs(hdir, exist_ok=True)
        stamp = now.strftime("%Y%m%dT%H%M%SZ")
        name, n = f"{rid}-{stamp}.md", 1
        while os.path.exists(os.path.join(hdir, name)):
            n += 1
            name = f"{rid}-{stamp}-{n}.md"
        shutil.copyfile(path, os.path.join(hdir, name))
        os.chmod(os.path.join(hdir, name), 0o644)
        history = f"runbooks/history/{name}"
    text = body.replace("\r\n", "\n").rstrip("\n")
    _atomic_write(path, f"{header}\n{text}\n")
    return {"path": rel, "history": history}


def note_rel(runbook_id: str, channel_name: str, now: datetime) -> str:
    chan = re.sub(r"[^a-z0-9-]+", "-", (channel_name or "incident").lower()).strip("-") or "incident"
    return f"incidents/{now:%Y-%m-%d}-{runbook_id}-{chan}.md"


def save_note(runbook_id: str, channel_name: str, fields: dict, body: str, now: datetime,
              kb_dir: str | None = None) -> str:
    """Write the incident note `incidents/<date>-<id>-<channel>.md` with front matter
    `runbook: <id>` (and the other fields). Returns the relative path."""
    rel = note_rel(runbook_id, channel_name, now)
    front = ["---", f"runbook: {runbook_id}"]
    for key, value in fields.items():
        value = re.sub(r"\s+", " ", str(value or "")).strip()
        if value:
            front.append(f"{key}: {value}")
    front.append("---")
    _atomic_write(os.path.join(root(kb_dir), rel), "\n".join(front) + "\n" + body.rstrip("\n") + "\n")
    return rel
