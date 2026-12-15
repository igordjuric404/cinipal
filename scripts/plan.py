"""Check the implementation plan in docs/plan/ and rebuild the board in TRACKER.md.

  python scripts/plan.py           check only; exit 1 on any error or a stale board
  python scripts/plan.py --write   rebuild the generated parts of TRACKER.md, then check

Sources of truth:
  docs/plan/tickets/M<NN>-<slug>/EPIC.md and M<NN>-<KK>-<slug>.md   front matter of each ticket
  docs/plan/requirements.csv                                       every P0/P1 requirement, one row each
TRACKER.md keeps hand-written parts (needs attention, activity log) outside the GENERATED markers.
Run it with `make plan` (Docker). Standard library only.
"""
import csv
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

PLAN = Path(__file__).resolve().parent.parent / "docs" / "plan"
TICKETS = PLAN / "tickets"
TRACKER = PLAN / "TRACKER.md"
REQS = PLAN / "requirements.csv"
STATUSES = ["todo", "in-progress", "review", "blocked", "needs-attention", "done", "dropped"]
OPEN = {"todo", "in-progress", "review", "blocked", "needs-attention"}
BEGIN, END = "<!-- BEGIN GENERATED: do not edit, run `make plan` -->", "<!-- END GENERATED -->"
CHILD_KEYS = ("id", "title", "epic", "priority", "status", "size", "depends_on", "reqs")
EPIC_KEYS = ("id", "title", "phase", "priority", "status", "depends_on")


def front_matter(path: Path) -> dict:
    text = path.read_text()
    if not text.startswith("---\n"):
        return {}
    block = text.split("---\n", 2)[1]
    out = {}
    for line in block.splitlines():
        m = re.match(r"^([a-z_]+):\s*(.*?)\s*(#.*)?$", line)
        if not m:
            continue
        key, val = m.group(1), m.group(2)
        if val.startswith("["):
            out[key] = [v.strip().strip("'\"") for v in val.strip("[]").split(",") if v.strip()]
        else:
            out[key] = val.strip("'\"")
    out["_text"] = text
    return out


def load():
    epics, tickets, errors = {}, {}, []
    for folder in sorted(TICKETS.glob("M[0-9][0-9]-*")):
        epic_file = folder / "EPIC.md"
        if not epic_file.exists():
            errors.append(f"{folder.name}: no EPIC.md")
            continue
        e = front_matter(epic_file)
        missing = [k for k in EPIC_KEYS if k not in e]
        if missing:
            errors.append(f"{folder.name}/EPIC.md: missing {missing}")
        eid = e.get("id", "")
        if not folder.name.startswith(eid + "-"):
            errors.append(f"{folder.name}/EPIC.md: id {eid!r} does not match the folder")
        e["_folder"] = folder.name
        epics[eid] = e
        for f in sorted(folder.glob("M[0-9][0-9]-[0-9][0-9]-*.md")):
            t = front_matter(f)
            missing = [k for k in CHILD_KEYS if k not in t]
            if missing:
                errors.append(f"{f.name}: missing {missing}")
                continue
            if not f.name.startswith(t["id"] + "-"):
                errors.append(f"{f.name}: id {t['id']!r} does not match the file name")
            if t["epic"] != eid:
                errors.append(f"{f.name}: epic {t['epic']!r} but folder is {eid}")
            if t["id"] in tickets:
                errors.append(f"{f.name}: duplicate id {t['id']}")
            t["_path"] = f.relative_to(PLAN).as_posix()
            tickets[t["id"]] = t
    return epics, tickets, errors


def validate(epics, tickets):
    errors = []
    known = set(epics) | set(tickets)
    for item in list(epics.values()) + list(tickets.values()):
        name = item.get("_path") or item.get("_folder")
        if item.get("status") not in STATUSES:
            errors.append(f"{name}: status {item.get('status')!r} not in {STATUSES}")
        is_ticket = "_path" in item
        for dep in item.get("depends_on", []):
            if re.fullmatch(r"M\d\d", dep) and dep not in epics:
                continue  # a later epic with no tickets yet (M16, M20) is allowed
            if dep not in known:
                errors.append(f"{name}: depends_on {dep!r} is not a ticket or epic")
            elif is_ticket and item["status"] != "dropped" and tickets.get(dep, {}).get("status") == "dropped":
                errors.append(f"{name}: depends on the dropped ticket {dep}")
            elif is_ticket and dep in epics:
                errors.append(f"{name}: depends_on names the whole epic {dep}; name its tickets instead")
    errors += [f"dependency cycle: {' -> '.join(c)}" for c in cycles(tickets)]
    rows = list(csv.DictReader(REQS.open()))
    want = {r["id"]: r for r in rows if r.get("scope", "core") == "core"}
    excluded = {r["id"] for r in rows if r.get("scope") == "enterprise"}
    seen = defaultdict(list)
    for t in tickets.values():
        if t["status"] == "dropped":
            continue
        for r in t["reqs"]:
            seen[r].append(t["id"])
    for r, ids in seen.items():
        if len(ids) > 1:
            errors.append(f"{r} is in more than one ticket: {ids}")
        if r in excluded:
            errors.append(f"{r} (in {ids[0]}) is out of scope (enterprise) but in a live ticket")
        elif r not in want:
            errors.append(f"{r} (in {ids[0]}) is not in requirements.csv")
    for r in want:
        if r not in seen:
            errors.append(f"{r} ({want[r]['priority']}, {want[r]['master_epic']}) is in no ticket")
    return errors


def cycles(tickets) -> list:
    """Cycles in the ticket-level dependency graph (epic-level entries are ignored here)."""
    found, state = [], {}

    def visit(tid, stack):
        state[tid] = 1
        stack.append(tid)
        for dep in tickets[tid]["depends_on"]:
            if dep not in tickets:
                continue
            if state.get(dep) == 1:
                found.append(stack[stack.index(dep):] + [dep])
            elif not state.get(dep):
                visit(dep, stack)
        stack.pop()
        state[tid] = 2

    sys.setrecursionlimit(10000)
    for tid in sorted(tickets):
        if not state.get(tid):
            visit(tid, [])
    return found


def decided(text: str) -> set:
    """Decision ids (D1, D2, ...) listed in the tracker's "Decided" table."""
    part = text.split("## Decided", 1)[1].split(BEGIN, 1)[0] if "## Decided" in text else ""
    return set(re.findall(r"^\|\s*(D\d+)\s*\|", part, re.M))


def waits(t) -> set:
    """Decision ids a ticket waits on ("Waits on decision D9" in its text)."""
    return set(re.findall(r"Waits on decision (D\d+)", t["_text"]))


def ready(tickets, done_decisions=frozenset()) -> list:
    """Open tickets whose ticket dependencies are all done and whose decisions are all made."""
    return [t for t in tickets.values() if t["status"] == "todo"
            and all(tickets[d]["status"] == "done" for d in t["depends_on"] if d in tickets)
            and waits(t) <= done_decisions]


def board(epics, tickets, done_decisions=frozenset()) -> str:
    by_epic = defaultdict(list)
    for t in tickets.values():
        by_epic[t["epic"]].append(t)
    total = Counter(t["status"] for t in tickets.values())
    reqs_done = sum(len(t["reqs"]) for t in tickets.values() if t["status"] == "done")
    reqs_all = sum(len(t["reqs"]) for t in tickets.values() if t["status"] != "dropped")
    out = [BEGIN, "", "## Board", ""]
    live = sum(1 for t in tickets.values() if t["status"] != "dropped")
    out.append(f"**{live} live tickets in {len(epics)} epics** ({total.get('dropped', 0)} dropped). Requirements done: {reqs_done} of {reqs_all}. "
               + " · ".join(f"{s}: {total.get(s, 0)}" for s in STATUSES))
    out += ["", "| Epic | Title | Phase | Status | Tickets | todo | in progress | review | blocked | attention | done |",
            "|---|---|---|---|---|---|---|---|---|---|---|"]
    for eid in sorted(epics):
        e, ts = epics[eid], by_epic[eid]
        c = Counter(t["status"] for t in ts)
        out.append(f"| [{eid}](tickets/{e['_folder']}/EPIC.md) | {e.get('title', '')} | {e.get('phase', '')} | "
                   f"{e.get('status', '')} | {len(ts)} | {c['todo']} | {c['in-progress']} | {c['review']} | "
                   f"{c['blocked']} | {c['needs-attention']} | {c['done']} |")
    attention = [t for t in tickets.values() if t["status"] in ("blocked", "needs-attention")]
    questions = [t for t in tickets.values() if t["status"] in OPEN and "QUESTION:" in t["_text"]]
    by_decision = defaultdict(list)
    for t in tickets.values():
        if t["status"] in OPEN:
            for d in waits(t) - done_decisions:
                by_decision[d].append(t["id"])
    out += ["", "### Blocked or waiting for you", ""]
    out += [f"- [{t['id']}]({t['_path']}) {t['title']} ({t['status']})" for t in sorted(attention, key=lambda t: t["id"])] or ["- none"]
    out += ["", f"### Open decisions and the tickets waiting on them ({len(by_decision)} decisions)", "",
            "See \"Needs your attention\" above and [DECISIONS.md](DECISIONS.md).", ""]
    out += [f"- **{d}**: {', '.join(sorted(ids))}" for d, ids in sorted(by_decision.items(), key=lambda x: int(x[0][1:]))] or ["- none"]
    can_start = sorted(ready(tickets, done_decisions), key=lambda t: (t["priority"], t["id"]))
    out += ["", f"### Ready to start ({len(can_start)}: todo, every dependency done)", ""]
    out += [f"- [{t['id']}]({t['_path']}) {t['priority']} {t['title']}" for t in can_start] or ["- none"]
    if questions:
        out += ["", f"### Open tickets with an unsorted `QUESTION:` ({len(questions)})", ""]
        out += [f"- [{t['id']}]({t['_path']}) {t['title']}" for t in sorted(questions, key=lambda t: t["id"])]
    for eid in sorted(epics):
        e = epics[eid]
        out += ["", f"### {eid} {e.get('title', '')}", "",
                "| Ticket | Title | Prio | Size | Status | Depends on | Reqs |", "|---|---|---|---|---|---|---|"]
        for t in sorted(by_epic[eid], key=lambda t: t["id"]):
            out.append(f"| [{t['id']}]({t['_path']}) | {t['title']} | {t['priority']} | {t['size']} | {t['status']} | "
                       f"{', '.join(t['depends_on']) or '—'} | {len(t['reqs'])} |")
    out += ["", END]
    return "\n".join(out)


def main(write: bool) -> int:
    epics, tickets, errors = load()
    errors += validate(epics, tickets)
    text = TRACKER.read_text()
    if BEGIN not in text or END not in text:
        errors.append("TRACKER.md: the GENERATED markers are missing")
    else:
        head, rest = text.split(BEGIN, 1)
        tail = rest.split(END, 1)[1]
        new = head + board(epics, tickets, decided(text)) + tail
        if write and new != text:
            TRACKER.write_text(new)
            text = new
        if new != text:
            errors.append("TRACKER.md board is stale: run `make plan`")
    for e in errors:
        print("ERROR:", e)
    if not errors:
        print(f"OK: {len(epics)} epics, {len(tickets)} tickets, plan and tracker agree")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main("--write" in sys.argv[1:]))
