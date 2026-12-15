"""Build one HTML review page of the implementation plan (docs/plan/) for a Wonderful artifact.

  python scripts/plan_review.py TEMPLATE.html OUT.html

TEMPLATE.html is a draft made by the wonderful-artifacts skill (`create-draft.mjs`); the page is written
inside its <article class="doc">. Reads the ticket files, TRACKER.md, DECISIONS.md and requirements.csv.
Standard library only. The output is a generated deliverable: do not commit it.
"""
import csv
import html
import re
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLAN = ROOT / "docs" / "plan"
sys.path.insert(0, str(ROOT / "scripts"))
import plan as P  # noqa: E402

ID_RE = re.compile(r"\b(M\d\d-\d\d|M\d\d|D\d{1,2})\b")


def inline(text: str, known: set) -> str:
    """Markdown inline -> HTML: code, bold, links (text only), and in-page anchors for ticket/decision ids."""
    parts = re.split(r"(`[^`]+`)", text)
    out = []
    for p in parts:
        if p.startswith("`") and p.endswith("`") and len(p) > 1:
            out.append(f"<code>{html.escape(p[1:-1])}</code>")
            continue
        p = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", p)
        e = html.escape(p)
        e = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", e)
        e = ID_RE.sub(lambda m: f'<a href="#{anchor(m.group(1))}">{m.group(1)}</a>' if m.group(1) in known else m.group(1), e)
        out.append(e)
    return "".join(out)


def anchor(i: str) -> str:
    return ("d-" if i.startswith("D") else "t-") + i.lower()


def block(md: str, known: set) -> str:
    """Small Markdown block converter: paragraphs, bullet and numbered lists, checkboxes, tables, code fences."""
    lines, out, i = md.strip("\n").splitlines(), [], 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        if line.startswith("```"):
            j = i + 1
            while j < len(lines) and not lines[j].startswith("```"):
                j += 1
            out.append("<pre><code>" + html.escape("\n".join(lines[i + 1:j])) + "</code></pre>")
            i = j + 1
            continue
        if line.lstrip().startswith("|"):
            rows = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                    rows.append(cells)
                i += 1
            if rows:
                head = "".join(f"<th>{inline(c, known)}</th>" for c in rows[0])
                body = "".join("<tr>" + "".join(f"<td>{inline(c, known)}</td>" for c in r) + "</tr>" for r in rows[1:])
                out.append(f'<div class="table-wrap"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>')
            continue
        m = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)", line)
        if m:
            tag = "ol" if m.group(2)[0].isdigit() else "ul"
            items = []
            while i < len(lines):
                m = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)", lines[i])
                if m:
                    items.append(m.group(3))
                elif lines[i].startswith("  ") and items:
                    items[-1] += " " + lines[i].strip()
                else:
                    break
                i += 1
            lis = []
            for it in items:
                box = re.match(r"\[( |x)\]\s*(.*)", it)
                if box:
                    mark = "&#9745;" if box.group(1) == "x" else "&#9744;"
                    lis.append(f'<li class="check"><span aria-hidden="true">{mark}</span> {inline(box.group(2), known)}</li>')
                else:
                    lis.append(f"<li>{inline(it, known)}</li>")
            out.append(f"<{tag}>{''.join(lis)}</{tag}>")
            continue
        para = [line.strip()]
        i += 1
        while i < len(lines) and lines[i].strip() and not re.match(r"^\s*([-*]|\d+\.|\||```)", lines[i]):
            para.append(lines[i].strip())
            i += 1
        out.append(f"<p>{inline(' '.join(para), known)}</p>")
    return "\n".join(out)


def sections(text: str) -> dict:
    body = text.split("---\n", 2)[2] if text.startswith("---\n") else text
    out, cur = {}, None
    for line in body.splitlines():
        m = re.match(r"^## (.+)", line)
        if m:
            cur = m.group(1).strip()
            out[cur] = []
        elif cur:
            out[cur].append(line)
    return {k: "\n".join(v) for k, v in out.items()}


def decisions_md() -> dict:
    text = (PLAN / "DECISIONS.md").read_text()
    cross = text.split("## Cross-cutting decisions", 1)[1].split("## Ticket-local questions", 1)[0]
    out = {}
    for sec in re.split(r"\n### ", cross)[1:]:
        m = re.match(r"(D\d+)[^\n]*\n(.*)", sec, re.S)
        if m:
            out[m.group(1)] = m.group(2)
    return out


def tracker_decisions(text: str):
    open_rows, done_rows = [], []
    att = text.split("## Needs your attention", 1)[1].split("## Decided", 1)[0]
    for line in att.splitlines():
        c = [x.strip() for x in line.strip().strip("|").split("|")]
        if re.fullmatch(r"D\d+", c[0] if c else ""):
            open_rows.append(c)
    dec = text.split("## Decided", 1)[1].split(P.BEGIN, 1)[0]
    for line in dec.splitlines():
        c = [x.strip() for x in line.strip().strip("|").split("|")]
        if re.fullmatch(r"D\d+", c[0] if c else ""):
            done_rows.append(c)
    return open_rows, done_rows


def main(template: Path, out_path: Path) -> None:
    epics, tickets, errors = P.load()
    errors += P.validate(epics, tickets)
    tracker = P.TRACKER.read_text()
    done_dec = P.decided(tracker)
    reqs = {r["id"]: r for r in csv.DictReader(P.REQS.open())}
    open_dec, done_rows = tracker_decisions(tracker)
    dmd = decisions_md()
    known = ({i for i, t in tickets.items() if t["status"] != "dropped"}
             | {i for i, e in epics.items() if e.get("status") != "dropped"}
             | {r[0] for r in open_dec} | {r[0] for r in done_rows})
    ready = {t["id"] for t in P.ready(tickets, done_dec)}
    waiting = defaultdict(list)
    for t in tickets.values():
        if t["status"] == "dropped":
            continue
        for d in P.waits(t) - done_dec:
            waiting[d].append(t["id"])
    in_scope = [r for r in reqs.values() if r.get("scope", "core") == "core"]
    status = Counter(t["status"] for t in tickets.values())
    live = [t for t in tickets.values() if t["status"] != "dropped"]
    prio = Counter(t["priority"] for t in live)

    h = []
    h.append('<header><h1>Cinipal implementation plan: review</h1>')
    h.append(f'<p class="muted">Generated {date.today().isoformat()} from <code>docs/plan/</code> in the cinipal '
             'repository. The plan takes Cinipal (an AI SRE agent in Slack) to parity with Resolve AI and Traversal, '
             'without enterprise features.</p></header>')
    if errors:
        h.append('<div class="callout"><strong>The plan check reports problems:</strong><ul>'
                 + "".join(f"<li>{html.escape(e)}</li>" for e in errors[:20]) + "</ul></div>")
    h.append('<section class="metrics">')
    for label, value, ctx in [
        ("Tickets", len(live), f"{prio['P0']} P0 · {prio['P1']} P1"),
        ("Epics", len({t['epic'] for t in live}), "parent tickets, build order below"),
        ("Requirements in scope", len(in_scope), "each in exactly one ticket"),
        ("Open decisions", len(open_dec), f"{len(waiting)} hold tickets back"),
        ("Ready to start", len(ready), "todo, dependencies and decisions done"),
        ("Done", status["done"], f"{status['in-progress']} in progress"),
    ]:
        h.append(f'<div class="metric"><div class="label">{label}</div><div class="value">{value}</div>'
                 f'<div class="context">{ctx}</div></div>')
    h.append("</section>")

    h.append('<nav class="toc" aria-label="Contents"><a href="#how">How to review</a> · <a href="#decisions">Decisions</a>'
             ' · <a href="#ready">Ready to start</a> · <a href="#epics">Epics and tickets</a> · <a href="#scope">Scope</a></nav>')
    h.append('<section id="how"><h2>How to review</h2><ol>'
             '<li><strong>Decisions first.</strong> Each one holds back the tickets listed with it. Accepting the '
             'recommendation is fine: tell Claude "D9 as recommended", or edit <code>docs/plan/TRACKER.md</code>.</li>'
             '<li><strong>Then the epics in build order.</strong> Open an epic for its goal and exit criteria, then a '
             'ticket for its scope, acceptance criteria and requirements. Ids link inside this page.</li>'
             '<li><strong>Ticket notes</strong> carry defaults (<em>applies unless the owner objects</em>) and soft '
             'links. Object to any default and it changes.</li></ol></section>')

    h.append(f'<section id="decisions"><h2>Decisions to make ({len(open_dec)})</h2>')
    h.append('<div class="table-wrap"><table><thead><tr><th>#</th><th>Decision</th><th>Recommended</th>'
             '<th class="number">Tickets held</th></tr></thead><tbody>')
    for c in open_dec:
        d = c[0]
        h.append(f'<tr><td><a href="#{anchor(d)}">{d}</a></td><td>{inline(c[1], known)}</td>'
                 f'<td>{inline(c[2], known)}</td><td class="number">{len(waiting.get(d, []))}</td></tr>')
    h.append("</tbody></table></div>")
    for c in open_dec:
        d = c[0]
        held = ", ".join(f'<a href="#{anchor(x)}">{x}</a>' for x in sorted(waiting.get(d, []))) or "none"
        detail = block(dmd[d], known) if d in dmd else f"<p>{inline(c[1], known)}</p>"
        h.append(f'<details id="{anchor(d)}" class="item"><summary><strong>{d}</strong> {inline(c[1], known)}</summary>'
                 f'<p class="muted">Tickets held back: {held}</p>{detail}</details>')
    if done_rows:
        h.append("<h3>Decided</h3><ul>" + "".join(f"<li id='{anchor(r[0])}'><strong>{r[0]}</strong> {inline(r[1], known)} "
                                                  f"<span class='muted'>({html.escape(r[-1])})</span></li>" for r in done_rows) + "</ul>")
    h.append("</section>")

    h.append(f'<section id="ready"><h2>Ready to start ({len(ready)})</h2>')
    h.append("<ul>" + "".join(f'<li><a href="#{anchor(t)}">{t}</a> {html.escape(tickets[t]["title"])} '
                              f'<span class="muted">{tickets[t]["priority"]}</span></li>' for t in sorted(ready)) + "</ul>"
             if ready else "<p>None yet: the first tickets wait on decisions above.</p>")
    h.append("</section>")

    h.append('<section id="epics"><h2>Epics and tickets</h2>')
    h.append('<div class="filters" role="search"><label>Search <input id="q" type="search" placeholder="id, word, REQ id"></label>'
             '<label>Priority <select id="fp"><option value="">all</option><option>P0</option><option>P1</option></select></label>'
             '<label>Status <select id="fs"><option value="">all</option>'
             + "".join(f"<option>{s}</option>" for s in P.STATUSES) +
             '</select></label><label><input id="fd" type="checkbox"> waiting on a decision</label>'
             '<span id="count" class="muted" aria-live="polite"></span></div>')
    by_epic = defaultdict(list)
    for t in tickets.values():
        by_epic[t["epic"]].append(t)
    for eid in sorted(epics, key=lambda e: (int(epics[e].get("phase", 9) or 9), e)):
        e = epics[eid]
        if e.get("status") == "dropped":
            continue
        es = sections(e["_text"])
        ts = sorted(by_epic[eid], key=lambda t: t["id"])
        live_ts = [t for t in ts if t["status"] != "dropped"]
        nreq = sum(len(t["reqs"]) for t in live_ts)
        h.append(f'<details id="{anchor(eid)}" class="epic"><summary><strong>{eid}</strong> {html.escape(e.get("title", ""))} '
                 f'<span class="muted">· phase {e.get("phase", "")} · {len(live_ts)} tickets · {nreq} requirements'
                 f'{" · dropped" if e.get("status") == "dropped" else ""}</span></summary>')
        for name in ("Goal", "Exit criteria", "Out of scope", "Risks and open questions"):
            if es.get(name, "").strip():
                h.append(f"<h4>{name}</h4>{block(es[name], known)}")
        for t in live_ts:
            s = sections(t["_text"])
            w = sorted(P.waits(t) - done_dec)
            tags = [t["priority"], t["size"], t["status"]] + (["ready"] if t["id"] in ready else []) + [f"waits {d}" for d in w]
            text_index = " ".join([t["id"], t["title"], " ".join(t["reqs"]), s.get("Scope", ""), s.get("Goal", "")]).lower()
            h.append(f'<details id="{anchor(t["id"])}" class="item ticket" data-p="{t["priority"]}" data-s="{t["status"]}" '
                     f'data-w="{1 if w else 0}" data-text="{html.escape(text_index[:4000])}">'
                     f'<summary><strong>{t["id"]}</strong> {html.escape(t["title"])} '
                     f'<span class="tags">{" · ".join(html.escape(x) for x in tags)}</span></summary>')
            deps = ", ".join(f'<a href="#{anchor(d)}">{d}</a>' if d in known else d for d in t["depends_on"]) or "none"
            h.append(f'<p class="muted">Depends on: {deps}</p>')
            for name in ("Goal", "Current state", "Scope", "Acceptance criteria", "Tests", "Notes"):
                if s.get(name, "").strip():
                    h.append(f"<h4>{name}</h4>{block(s[name], known)}")
            rl = "".join(f"<li><code>{r}</code> {html.escape(reqs[r]['requirement'])} "
                         f"<span class='muted'>({reqs[r]['vendor']}, {reqs[r]['priority']})</span></li>"
                         for r in t["reqs"] if r in reqs)
            h.append(f"<h4>Requirements ({len(t['reqs'])})</h4><ul class='reqs'>{rl}</ul></details>")
        gone = [t for t in ts if t["status"] == "dropped"]
        if gone:
            h.append("<p class='muted'>Dropped (enterprise): " + ", ".join(
                f"{t['id']} {html.escape(t['title'])}" for t in gone) + "</p>")
        h.append("</details>")
    h.append("</section>")

    excluded = [r for r in reqs.values() if r.get("scope") == "enterprise"]
    h.append('<section id="scope"><h2>Scope</h2>')
    h.append(f"<p>In scope: {len(in_scope)} P0/P1 requirements from the deep spec of Resolve AI and Traversal. "
             f"Out of scope: {len(excluded)} P0/P1 enterprise requirements (enterprise identity, teams and fine-grained "
             "access, service accounts, dedicated or BYOC installs, the in-network gateway, compliance exports, billing). "
             "P2 work is planned per epic and gets tickets when Phase 3 starts.</p>")
    dropped_epics = [e for e in epics.values() if e.get("status") == "dropped"]
    dropped_tickets = [t for t in tickets.values() if t["status"] == "dropped"]
    h.append(f"<p>Dropped: {len(dropped_tickets)} tickets"
             + (", and the epics " + ", ".join(f"{e['id']} {html.escape(e.get('title', ''))}" for e in dropped_epics)
                if dropped_epics else "") + ". M20 (enterprise deployment and commercial) is not planned.</p>")
    if excluded:
        grp = defaultdict(list)
        for r in excluded:
            grp[r["master_epic"]].append(r)
        h.append("<details class='item'><summary>Excluded enterprise requirements</summary>")
        for ep in sorted(grp):
            h.append(f"<h4>{ep}</h4><ul class='reqs'>" + "".join(
                f"<li><code>{r['id']}</code> {html.escape(r['requirement'])}</li>" for r in grp[ep]) + "</ul>")
        h.append("</details>")
    h.append("<p class='muted'>Sources: docs/plan/PLAN.md, TRACKER.md, DECISIONS.md, tickets/; research in docs/product/ "
             "(vendor docs at docs.resolve.ai and docs.traversal.com, read 15 Dec 2026).</p></section>")

    css = """<style>
.doc .toc{margin:8px 0 24px;font-size:14px}
.doc details.epic{border:1px solid var(--card-border);border-radius:12px;padding:12px 16px;margin:12px 0;background:var(--card)}
.doc details.item{border-top:1px solid var(--border);padding:8px 0}
.doc details.epic>details.item{margin-left:4px}
.doc summary{cursor:pointer;line-height:24px}
.doc summary:focus-visible{outline:2px solid var(--foreground);outline-offset:2px;border-radius:4px}
.doc .tags{color:var(--fg-muted);font-size:12px;margin-left:6px}
.doc h4{font-size:14px;font-weight:600;margin:12px 0 4px}
.doc li.check{list-style:none;margin-left:-18px}
.doc ul.reqs li{font-size:13px}
.doc pre{overflow-x:auto;background:var(--background-secondary);padding:8px;border-radius:8px;font-size:12px}
.doc code{font-size:12.5px;overflow-wrap:anywhere}
.doc .filters{display:flex;flex-wrap:wrap;gap:12px;align-items:center;margin:8px 0 12px;font-size:14px}
.doc .filters input,.doc .filters select{font:inherit;padding:4px 8px;border:1px solid var(--border);border-radius:8px;
 background:var(--background);color:var(--foreground)}
.doc .hidden{display:none}
</style>"""
    js = """<script>
(function(){var q=document.getElementById('q'),fp=document.getElementById('fp'),fs=document.getElementById('fs'),
fd=document.getElementById('fd'),c=document.getElementById('count');
function run(){var t=(q.value||'').toLowerCase().trim(),n=0,all=document.querySelectorAll('details.ticket');
all.forEach(function(d){var ok=(!t||d.dataset.text.indexOf(t)>=0)&&(!fp.value||d.dataset.p===fp.value)&&
(!fs.value||d.dataset.s===fs.value)&&(!fd.checked||d.dataset.w==='1');d.classList.toggle('hidden',!ok);if(ok)n++;});
document.querySelectorAll('details.epic').forEach(function(e){var v=e.querySelectorAll('details.ticket:not(.hidden)').length;
e.classList.toggle('hidden',v===0);if((t||fp.value||fs.value||fd.checked)&&v)e.open=true;});
c.textContent=n+' of '+all.length+' tickets';}
[q,fp,fs,fd].forEach(function(x){x.addEventListener('input',run);x.addEventListener('change',run);});
document.addEventListener('click',function(ev){var a=ev.target.closest&&ev.target.closest('a[href^="#"]');if(!a)return;
var el=document.getElementById(a.getAttribute('href').slice(1));if(!el)return;var p=el;while(p){if(p.tagName==='DETAILS')p.open=true;p=p.parentElement;}});
run();})();
</script>"""
    tpl = template.read_text()
    marker = '<article class="doc">\n<!-- Write the document here. -->\n</article>'
    if marker not in tpl:
        sys.exit("template marker not found: make a fresh draft with create-draft.mjs")
    page = tpl.replace(marker, css + '<article class="doc">\n' + "\n".join(h) + "\n</article>" + js)
    # ASCII only (non-ASCII as character references), so the page renders the same with or without a charset.
    out_path.write_text(page.encode("ascii", "xmlcharrefreplace").decode("ascii"))
    print(f"wrote {out_path} ({len(page.encode()) / 1e6:.2f} MB), {len(live)} tickets, {len(open_dec)} open decisions")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
