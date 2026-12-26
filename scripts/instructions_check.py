"""Check CINIPAL.md in a synthetic alert's logged investigate input.

With the isolated demo stack running, execute:
  docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/instructions_check.py --demo

Refuses to overwrite existing org guidance. Never prints configured guidance or tokens.
"""

import hashlib
import sys
from uuid import uuid4

sys.path.insert(0, "/app/e2e")

from lib import scen_helpers as H  # noqa: E402
from lib.incident import EnvNotReady, prepare  # noqa: E402

ORG = "00000000-0000-4000-8000-000000000001"


def sql(container, query):
    result = H.docker(
        "exec", container, "sh", "-c",
        'exec psql -XqAt -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "$1"',
        "psql", query,
    )
    if result.returncode:
        raise RuntimeError("Postgres command failed; check demo DB and migrations.")
    return result.stdout.strip()


def main() -> int:
    if sys.argv[1:] != ["--demo"]:
        print("Use --demo only against an isolated synthetic demo stack.", file=sys.stderr)
        return 2
    containers = H.compose_container_ids("postgres")
    if len(containers) != 1:
        print("Expected one running demo Postgres container.", file=sys.stderr)
        return 2
    try:
        ctx = prepare(require_hooks=False)
    except EnvNotReady:
        print("Demo environment not ready.", file=sys.stderr)
        return 2

    container = containers[0]
    seed = uuid4()
    body = f"# CINIPAL.md\n\nPrioritize customer impact in the demo report ({seed}).\n"
    digest = hashlib.sha256(body.encode()).hexdigest()
    if not sql(container, f"""
        INSERT INTO instructions (id, org_id, layer, body, size_chars, created_by)
        VALUES ('{seed}', '{ORG}', 'org_guidance', $demo${body}$demo$, {len(body)}, 'instructions_check')
        ON CONFLICT (org_id) WHERE layer = 'org_guidance' DO NOTHING RETURNING id
    """):
        print("Existing demo CINIPAL.md; refusing to overwrite it.", file=sys.stderr)
        return 2

    try:
        before = set(ctx.incidents_before)
        fault = H.demo_post("/admin/fault/stale-price-import", {})
        if not fault.is_success:
            print("Could not start the synthetic fault.", file=sys.stderr)
            return 1

        def new_channel():
            return next((inc["channel_id"] for inc in H.standin_incidents()
                         if inc.get("channel_id") and inc["channel_id"] not in before
                         and (inc.get("channel_name") or "").endswith("-staleprices")), None)

        cid = H.wait_for(new_channel, 150, 2)
        if cid:
            event = H.wait_for(lambda: H.last_event(H.connector_events(cid), "investigate_input"), 90, 2)
            if event and {"layer": "org_guidance", "sha256": digest} in event["data"].get("instruction_layers", []):
                print("OK: logged investigate input matched the synthetic CINIPAL.md verbatim.")
                return 0
        print("No matching CINIPAL.md in the logged investigate input.", file=sys.stderr)
        return 1
    finally:
        try:
            sql(container, f"DELETE FROM instructions WHERE id = '{seed}' AND body = $demo${body}$demo$")
        finally:
            H.reset()


if __name__ == "__main__":
    sys.exit(main())
