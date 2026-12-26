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
import secrets
import shutil
import threading
import uuid
from datetime import datetime, timezone

from .store import DEFAULT_ORG_ID
from .store import knowledge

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


# The connector and agent containers share the read-only KB mount. This dot file is
# not part of the knowledge set; it only authenticates the snippet search route.
KNOWLEDGE_SEARCH_TOKEN_FILE = ".knowledge-search-token"


def knowledge_search_token(kb_dir: str | None = None) -> str:
    """The shared token of the internal knowledge-search route.

    An explicit KNOWLEDGE_SEARCH_TOKEN wins (useful in tests). Otherwise the token
    lives in a dot file in the KB volume, so agent containers need no extra env keys
    (the locked container contract has an exact env allowlist).
    """
    explicit = os.environ.get("KNOWLEDGE_SEARCH_TOKEN", "").strip()
    if explicit:
        return explicit
    path = os.path.join(root(kb_dir), KNOWLEDGE_SEARCH_TOKEN_FILE)
    try:
        with open(path, encoding="utf-8") as f:
            token = f.read().strip()
        if len(token) >= 20:
            return token
    except OSError:
        pass
    token = secrets.token_urlsafe(32)
    try:
        _atomic_write(path, token + "\n")
    except OSError as e:
        print(f"knowledge search token file could not be written: {type(e).__name__}: {e}", flush=True)
    return token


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


def seed(kb_dir: str | None = None, seed_dir: str | None = None, store=None, org_id: str = DEFAULT_ORG_ID) -> str:
    """Bring the seed files (the repo's kb/, mounted at SEED_DIR) into the KB volume.
    Runs at every connector start. Returns one line for the log.

    - A missing file is copied.
    - A file that still equals the seed version recorded in SEED_HASHES (nobody edited it)
      gets the new seed version.
    - Any other file is never touched: approved runbooks, history, incident notes, files the
      seed never had, and files a person changed.
    - No SEED_HASHES yet: only files equal to today's seed are recorded, and a file equal to
      an earlier seed version (EARLIER_SEEDS) counts as unedited, so it gets today's version.
    Dot files (for example .DS_Store) are left out.

    With a store, every visible file then also goes into the knowledge database. Unchanged
    bytes are a no-op there, so a second seed creates no document and no version."""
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
    seed_paths: set[str] = set()
    for d, dirs, files in os.walk(src):
        dirs[:] = sorted(n for n in dirs if not n.startswith("."))
        rel_dir = os.path.relpath(d, src)
        target_dir = base if rel_dir == "." else os.path.join(base, rel_dir)
        if not os.path.isdir(target_dir):
            os.makedirs(target_dir, exist_ok=True)
            os.chmod(target_dir, 0o755)
        for name in sorted(_visible(files)):
            rel = os.path.normpath(os.path.join(rel_dir, name))
            seed_paths.add(rel)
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

    line = (f"KB seed: copied {len(copied)} missing files ({shown(copied)}); updated {len(updated)} unedited "
            f"files to the new seed ({shown(updated)}); {kept} already current; {edited} changed by a person, "
            f"kept{'; first start: seed hashes recorded' if first else ''}")
    if store is not None:
        counts = import_volume_documents(base, store, org_id, seed_paths)
        line += (f"; knowledge store: {counts['files']} files checked, "
                 f"{counts['created_documents']} documents created, {counts['created_versions']} versions added")
    return line


def _visible_files(base: str):
    """All visible regular files below a KB root, as (relative path, absolute path)."""
    for d, dirs, files in os.walk(base):
        dirs[:] = sorted(n for n in dirs if not n.startswith("."))
        rel_dir = os.path.relpath(d, base)
        for name in sorted(_visible(files)):
            path = os.path.join(d, name)
            if os.path.isfile(path) and not os.path.islink(path):
                yield os.path.normpath(os.path.join(rel_dir, name)), path


def import_volume_documents(base: str, store, org_id: str = DEFAULT_ORG_ID,
                            seed_paths: set[str] | None = None) -> dict:
    """One-time-and-idempotent import of the files already in a KB volume.

    The volume remains the agents' read path. Every visible file becomes one document;
    unchanged bytes do not append a version, so connector restarts do not grow the table.
    """
    counts = {"files": 0, "created_documents": 0, "created_versions": 0, "unreadable": 0}
    seeds = seed_paths or set()
    for rel, path in _visible_files(base):
        if rel.startswith("memories/"):
            continue
        counts["files"] += 1
        try:
            with open(path, "rb") as f:
                data = f.read()
        except OSError:
            counts["unreadable"] += 1
            continue
        text = data.decode("utf-8", errors="replace")
        try:
            result = knowledge.put_document_version(
                store,
                org_id,
                path=rel,
                body=text,
                source="seed" if rel in seeds else "volume-import",
                created_by="seed" if rel in seeds else "volume-import",
                skip_if_same=True,
            )
        except ValueError as e:
            print(f"KB knowledge import skipped {rel}: {e}", flush=True)
            continue
        if rel.startswith("runbooks/") and not rel.startswith("runbooks/history/") and rel.endswith(".md"):
            knowledge.sync_alert_links(store, org_id, rel, front_matter_alerts(text))
        counts["created_documents"] += 1 if result["created_document"] else 0
        counts["created_versions"] += 1 if result["created_version"] else 0
    return counts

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


def front_matter_list(text: str, key: str) -> list[str]:
    """An inline front-matter list (`key: [one, two]`) as clean strings."""
    raw = front_matter(text).get(key.strip().lower(), "")
    if not raw:
        return []
    value = raw.strip()
    if value.startswith("[") and value.endswith("]"):
        value = value[1:-1]
    parts = value.split(",") if "," in value else value.split()
    return [part.strip().strip("\"'") for part in parts if part.strip().strip("\"'")]


def front_matter_alerts(text: str) -> list[str]:
    """The `alerts:` front-matter key of a runbook."""
    return front_matter_list(text, "alerts")


_ALERT_RULE_RE = re.compile(r"Alert firing:\s*`*([A-Za-z0-9][A-Za-z0-9_. -]*)`*", re.IGNORECASE)


def alert_rule_from_text(alert_text: str) -> str | None:
    """The Grafana rule name in the stand-in's alert message, or None."""
    match = _ALERT_RULE_RE.search(str(alert_text or ""))
    if not match:
        return None
    return knowledge.clean_alert_rule(match.group(1).strip())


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


def runbook_exists(runbook_id: str | None, kb_dir: str | None = None, store=None,
                   org_id: str = DEFAULT_ORG_ID) -> bool:
    if not runbook_id:
        return False
    if store is not None:
        return knowledge.get_published_document(store, org_id, runbook_rel(runbook_id)) is not None
    return os.path.isfile(os.path.join(root(kb_dir), runbook_rel(runbook_id)))


def runbook_sha(runbook_id: str | None, kb_dir: str | None = None, store=None,
                org_id: str = DEFAULT_ORG_ID) -> str:
    """sha256 (hex) of the bytes of `runbooks/<id>.md`, or NEW when there is no such file."""
    if not runbook_exists(runbook_id, kb_dir, store=store, org_id=org_id):
        return NEW
    rel = runbook_rel(runbook_id)
    if store is not None:
        doc = knowledge.get_published_document(store, org_id, rel)
        return (doc or {}).get("sha256") or NEW
    with open(os.path.join(root(kb_dir), rel), "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def metadata(path: str, kb_dir: str | None = None, store=None, org_id: str = DEFAULT_ORG_ID) -> dict | None:
    """The REQ-KNW-081 metadata of one knowledge file, or None when it is unknown."""
    try:
        rel = knowledge.clean_path(path)
    except ValueError:
        return None
    if store is not None:
        doc = knowledge.get_document(store, org_id, rel)
        if not doc:
            return None
        return {
            "path": doc["path"],
            "content_type": doc["content_type"],
            "size_bytes": doc["size_bytes"],
            "sha256": doc["sha256"],
            "etag": doc["etag"],
            "created_at": doc["created_at"],
            "updated_at": doc["updated_at"],
        }
    full = os.path.join(root(kb_dir), rel)
    if not os.path.isfile(full):
        return None
    stat = os.stat(full)
    created = getattr(stat, "st_birthtime", stat.st_ctime)
    def iso(ts: float) -> str:
        return datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="milliseconds")

    sha = _sha_file(full)
    return {
        "path": rel,
        "content_type": knowledge.content_type_for_path(rel),
        "size_bytes": stat.st_size,
        "sha256": sha,
        "etag": f'"{sha}"',
        "created_at": iso(created),
        "updated_at": iso(stat.st_mtime),
    }


def free_runbook_id(runbook_id, kb_dir: str | None = None, store=None,
                    org_id: str = DEFAULT_ORG_ID) -> str:
    """A runbook id with no file yet: `runbook_id`, else `<id>-2`, `<id>-3`, ..."""
    rid = clean_id(runbook_id) or "runbook"
    if not runbook_exists(rid, kb_dir, store=store, org_id=org_id):
        return rid
    stem = rid[: ID_MAX - 4].rstrip("-")
    for n in range(2, 1000):
        if not runbook_exists(f"{stem}-{n}", kb_dir, store=store, org_id=org_id):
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


def _write_document(
    store,
    org_id: str,
    kb_root: str,
    rel: str,
    body: str,
    *,
    kind: str,
    title: str,
    source: str,
    status: str = "published",
    created_by: str | None = None,
) -> dict:
    """Append the document version in Postgres, then project those bytes to the KB volume."""
    result = knowledge.put_document_version(
        store,
        org_id,
        path=rel,
        body=body,
        kind=kind,
        title=title,
        source=source,
        status=status,
        created_by=created_by,
    )
    stored = result["version"]["body"]
    _atomic_write(os.path.join(kb_root, rel), stored)
    return result


def save_runbook(runbook_id: str, header: str, body: str, now: datetime, kb_dir: str | None = None,
                 base: str | None = None, store=None, org_id: str = DEFAULT_ORG_ID,
                 created_by: str | None = None) -> dict:
    """Write `runbooks/<id>.md` = header line + body. An old version is first copied to
    `runbooks/history/<id>-<UTC time>.md` (same bytes). Returns the relative paths.

    `base`: runbook_sha() of the file the draft was based on (NEW: there was no file).
    When the file is not that one now, nothing is written and RunbookChanged is raised.
    None: no check (a draft from before this check existed).

    With a store, the database is written first and the KB file is projected from the
    stored version, so agents keep reading files while Postgres is the source of truth."""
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
        if base is not None and runbook_sha(rid, kb_dir, store=store, org_id=org_id) != base:
            raise RunbookChanged(rel)
        history = None
        if os.path.isfile(path) or (store is not None and runbook_exists(rid, kb_dir, store=store, org_id=org_id)):
            hdir = os.path.join(kb_root, "runbooks", "history")
            os.makedirs(hdir, exist_ok=True)
            stamp = now.strftime("%Y%m%dT%H%M%SZ")
            name, n = f"{rid}-{stamp}.md", 1
            while os.path.exists(os.path.join(hdir, name)):
                n += 1
                name = f"{rid}-{stamp}-{n}.md"
            history = f"runbooks/history/{name}"
            if store is not None:
                old_body = knowledge.get_document_body(store, org_id, rel)
                if old_body is None and os.path.isfile(path):
                    with open(path, encoding="utf-8", errors="replace") as f:
                        old_body = f.read()
                if old_body is not None:
                    _write_document(store, org_id, kb_root, history, old_body,
                                    kind="runbook", title=rid, source="runbook-history", created_by=created_by)
            else:
                shutil.copyfile(path, os.path.join(hdir, name))
                os.chmod(os.path.join(hdir, name), 0o644)
        text = body.replace("\r\n", "\n").rstrip("\n")
        new_text = f"{header}\n{text}\n"
        if store is not None:
            _write_document(store, org_id, kb_root, rel, new_text,
                            kind="runbook", title=rid, source="runbook", created_by=created_by)
        else:
            _atomic_write(path, new_text)
    return {"path": rel, "history": history}

def note_rel(runbook_id: str, channel_name: str, now: datetime) -> str:
    chan = re.sub(r"[^a-z0-9-]+", "-", (channel_name or "incident").lower()).strip("-") or "incident"
    return f"incidents/{now:%Y-%m-%d}-{runbook_id}-{chan}.md"


def save_note(runbook_id: str, channel_name: str, fields: dict, body: str, now: datetime,
              kb_dir: str | None = None, store=None, org_id: str = DEFAULT_ORG_ID,
              created_by: str | None = None) -> str:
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
        text = "\n".join(front) + "\n" + body.rstrip("\n") + "\n"
        if store is not None:
            _write_document(store, org_id, root(kb_dir), rel, text,
                            kind="doc", title=f"Incident note {runbook_id}", source="incident-note",
                            created_by=created_by)
        else:
            _atomic_write(os.path.join(root(kb_dir), rel), text)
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
