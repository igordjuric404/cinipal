"""The knowledge base (feature B): the Docker volume `cinipal-kb`.

The connector mounts it read-write at /kb. Every agent container mounts it read-only.
Only a person's click (runbook.py) writes to it. Plain code, no Slack calls here.

Layout (paths are relative to the KB root):
- `services/<name>.md`   service cards
- `runbooks/<id>.md`     one runbook per kind of problem; `<id>` is the runbook id
- `runbooks/history/`    old versions of runbooks (same bytes)
- `incidents/*.md`       incident notes; front matter `runbook: <id>` links a note to its runbook
"""

import hashlib
import json
import os
import re
import shutil
import threading
import uuid
from datetime import datetime

KB_DIR = os.environ.get("KB_DIR", "/kb")
SEED_DIR = os.environ.get("KB_SEED_DIR", "/opt/cinipal/kb-seed")
ID_MAX = 48
NEW = "new"  # the base of a draft for a runbook file that did not exist

# One KB write at a time in this process, so "check the base, then write" cannot interleave.
_WRITE_LOCK = threading.Lock()


class RunbookChanged(Exception):
    """The runbook file is not the one the draft was based on."""


def _tmp_name(name: str) -> str:
    """A temp file name that no other writer uses (process, thread or call)."""
    return f".tmp-{os.getpid()}-{uuid.uuid4().hex[:12]}-{name}"


_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
_RUNBOOK_REF_RE = re.compile(r"runbooks/([A-Za-z0-9._-]+?)\.md")
_NOTE_REF_RE = re.compile(r"incidents/([A-Za-z0-9._-]+?\.md)")


def root(kb_dir: str | None = None) -> str:
    return kb_dir or KB_DIR


# ---------- seeding ----------

def _visible(names) -> list[str]:
    return [n for n in names if not n.startswith(".")]


# In the KB volume: {relative path: sha256 of the seed version last put there (or found equal)}.
SEED_HASHES = ".seed-hashes.json"
IMPORTED_MANIFEST = ".imported-paths.json"


class ImportedDocumentError(PermissionError):
    """Refuse in-app edits to an imported knowledge document (M09-03, REQ-KNW-028)."""


def _imported_paths(kb_root: str) -> set[str]:
    manifest = os.path.join(kb_root, IMPORTED_MANIFEST)
    try:
        with open(manifest, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            return {str(p) for p in data}
    except (OSError, ValueError):
        pass
    return set()

# sha256 of the earlier committed versions of seed files (from git, up to commit 659d9a2).
# Only for a volume that has no SEED_HASHES file yet (made before it existed): a file that
# equals one of these is an untouched old seed, so it gets today's version. Later seed
# changes need no entry here: SEED_HASHES records them.
EARLIER_SEEDS = {
    "incidents/2026-08-14-stale-prices.md": {"e131ea3f6718eb1eeb5dbdb9a66c9eb8c3a70515bd21839db5377147f3aeaf0f"},
    "incidents/2026-10-02-stale-prices.md": {"404a97cb0044c18f24ecdfecf78b19fd915d19819b574c63e3dc5350e0b5ea97"},
    "runbooks/stale-prices.md": {"4b1df4a749f1a8959bb60363b31355c03e8f1502aea15ce6404f97132b1828bd",
                                 "6c9287572b4baa4b0b0df440cba5fc4e2874c58a42b0d7adccdb944e51461a0d"},
    "services/orders-sync.md": {"1669ffeadfab476d1329714f709d3833fe0ae41ff37085b495cf043f10abe15a"},
}


def _sha_file(path: str) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _load_seed_hashes(path: str) -> dict[str, str] | None:
    """The recorded seed hashes, or None when the file is missing or unreadable."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    return {k: v for k, v in data.items() if isinstance(k, str) and isinstance(v, str)} if isinstance(data, dict) else None


def seed(kb_dir: str | None = None, seed_dir: str | None = None) -> str:
    """Bring the seed files (the repo's kb/, mounted at SEED_DIR) into the KB volume.
    Runs at every connector start. Returns one line for the log.

    - A missing file is copied.
    - A file that still equals the seed version recorded in SEED_HASHES (nobody edited it)
      gets the new seed version.
    - Any other file is never touched: approved runbooks, history, incident notes, files the
      seed never had, and files a person changed.
    - No SEED_HASHES yet: only files equal to today's seed are recorded, and a file equal to
      an earlier seed version (EARLIER_SEEDS) counts as unedited, so it gets today's version.
    Dot files (for example .DS_Store) are left out."""
    base, src = root(kb_dir), seed_dir or SEED_DIR
    if not os.path.isdir(base):
        return f"KB seed: {base} is not mounted; nothing done"
    if not os.path.isdir(src) or not _visible(os.listdir(src)):
        return f"KB seed: no seed files in {src}; nothing done"
    hashes_path = os.path.join(base, SEED_HASHES)
    recorded = _load_seed_hashes(hashes_path)
    first = recorded is None
    hashes = dict(recorded or {})
    copied, updated, kept, edited = [], [], 0, 0
    for d, dirs, files in os.walk(src):
        dirs[:] = sorted(n for n in dirs if not n.startswith("."))
        rel_dir = os.path.relpath(d, src)
        target_dir = base if rel_dir == "." else os.path.join(base, rel_dir)
        if not os.path.isdir(target_dir):
            os.makedirs(target_dir, exist_ok=True)
            os.chmod(target_dir, 0o755)
        for name in sorted(_visible(files)):
            rel = os.path.normpath(os.path.join(rel_dir, name))
            source, target = os.path.join(d, name), os.path.join(target_dir, name)
            seed_sha = _sha_file(source)
            existed = os.path.lexists(target)
            if existed:
                if os.path.islink(target) or not os.path.isfile(target):
                    kept += 1
                    continue
                have = _sha_file(target)
                if have == seed_sha:
                    hashes[rel] = seed_sha
                    kept += 1
                    continue
                unedited = (have in EARLIER_SEEDS.get(rel, ())) if first else (recorded.get(rel) == have)
                if not unedited:
                    edited += 1
                    continue
            tmp = os.path.join(target_dir, _tmp_name(f"seed-{name}"))
            try:
                shutil.copyfile(source, tmp)
                os.chmod(tmp, 0o644)
                os.replace(tmp, target)
            finally:
                if os.path.lexists(tmp):
                    os.remove(tmp)
            hashes[rel] = seed_sha
            (updated if existed else copied).append(rel)
    if hashes != recorded:
        _atomic_write(hashes_path, json.dumps(hashes, indent=1, sort_keys=True) + "\n")

    def shown(names: list[str]) -> str:
        return ", ".join(names[:10]) + (" ..." if len(names) > 10 else "") or "none"

    return (f"KB seed: copied {len(copied)} missing files ({shown(copied)}); updated {len(updated)} unedited "
            f"files to the new seed ({shown(updated)}); {kept} already current; {edited} changed by a person, "
            f"kept{'; first start: seed hashes recorded' if first else ''}")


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


def runbook_sha(runbook_id: str | None, kb_dir: str | None = None) -> str:
    """sha256 (hex) of the bytes of `runbooks/<id>.md`, or NEW when there is no such file."""
    if not runbook_exists(runbook_id, kb_dir):
        return NEW
    with open(os.path.join(root(kb_dir), runbook_rel(runbook_id)), "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def free_runbook_id(runbook_id, kb_dir: str | None = None) -> str:
    """A runbook id with no file yet: `runbook_id`, else `<id>-2`, `<id>-3`, ..."""
    rid = clean_id(runbook_id) or "runbook"
    if not runbook_exists(rid, kb_dir):
        return rid
    stem = rid[: ID_MAX - 4].rstrip("-")
    for n in range(2, 1000):
        if not runbook_exists(f"{stem}-{n}", kb_dir):
            return f"{stem}-{n}"
    return f"{stem[: ID_MAX - 13].rstrip('-')}-{uuid.uuid4().hex[:12]}"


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
    tmp = os.path.join(os.path.dirname(path), _tmp_name(os.path.basename(path)))
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    finally:
        if os.path.lexists(tmp):
            os.remove(tmp)


def save_runbook(runbook_id: str, header: str, body: str, now: datetime, kb_dir: str | None = None,
                 base: str | None = None) -> dict:
    """Write `runbooks/<id>.md` = header line + body. An old version is first copied to
    `runbooks/history/<id>-<UTC time>.md` (same bytes). Returns the relative paths.

    `base`: runbook_sha() of the file the draft was based on (NEW: there was no file).
    When the file is not that one now, nothing is written and RunbookChanged is raised.
    None: no check (a draft from before this check existed)."""
    rid = clean_id(runbook_id)
    if not rid or rid != runbook_id:
        raise ValueError(f"bad runbook id {runbook_id!r}")
    kb_root = root(kb_dir)
    rel = runbook_rel(rid)
    path = os.path.join(kb_root, rel)
    with _WRITE_LOCK:
        if rel in _imported_paths(kb_root):
            raise ImportedDocumentError(
                f"{rel} is imported from an external source and cannot be edited in-app (REQ-KNW-028)"
            )
        if base is not None and runbook_sha(rid, kb_dir) != base:
            raise RunbookChanged(rel)
        history = None
        if os.path.isfile(path):
            hdir = os.path.join(kb_root, "runbooks", "history")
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
    `runbook: <id>` (and the other fields). Returns the relative path.
    A note of that name exists already (a second save on the same day in the same channel):
    the new note gets a time suffix, `...-<channel>-<HHMMSS>.md`, so none is overwritten."""
    front = ["---", f"runbook: {runbook_id}"]
    for key, value in fields.items():
        value = re.sub(r"\s+", " ", str(value or "")).strip()
        if value:
            front.append(f"{key}: {value}")
    front.append("---")
    with _WRITE_LOCK:
        rel = note_rel(runbook_id, channel_name, now)
        if os.path.lexists(os.path.join(root(kb_dir), rel)):
            stem = f"{rel[:-len('.md')]}-{now:%H%M%S}"
            rel, n = f"{stem}.md", 1
            while os.path.lexists(os.path.join(root(kb_dir), rel)):
                n += 1
                rel = f"{stem}-{n}.md"
        _atomic_write(os.path.join(root(kb_dir), rel), "\n".join(front) + "\n" + body.rstrip("\n") + "\n")
    return rel


def postmortem_rel(postmortem_id: str) -> str:
    return f"postmortems/{postmortem_id}.md"


def save_postmortem(postmortem_id: str, body: str, now: datetime, kb_dir: str | None = None) -> str:
    """Write `postmortems/<id>.md` atomically after human approval. Returns the relative path."""
    pid = clean_id(postmortem_id)
    if not pid or pid != postmortem_id:
        raise ValueError(f"bad postmortem id {postmortem_id!r}")
    rel = postmortem_rel(pid)
    path = os.path.join(root(kb_dir), rel)
    with _WRITE_LOCK:
        text = body.replace("\r\n", "\n").rstrip("\n") + "\n"
        _atomic_write(path, text)
    return rel
