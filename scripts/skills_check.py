"""Live check of the connector's /skills routes for M10-06 (not a locked test).

Run with the stack up and SKILLS_API_KEY set in .env and in the shell:
  docker compose run --rm -e SKILLS_API_KEY -v "$PWD/scripts:/checks:ro" e2e /checks/skills_check.py

It saves one synthetic skill, reads it back, and then removes that skill from Postgres.
"""

import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
import uuid

URL = os.environ.get("CONNECTOR_URL", "http://connector:8070").rstrip("/")
KEY = os.environ.get("SKILLS_API_KEY", "").strip()
PROJECT = os.environ.get("COMPOSE_PROJECT_NAME", "cinipal")


def call(method: str, path: str, data: bytes | None = None) -> tuple[int, dict]:
    req = urllib.request.Request(URL + path, data=data, method=method, headers={"Authorization": f"Bearer {KEY}"})
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            return res.status, json.load(res)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


def expect(label: str, got, want) -> None:
    if got != want:
        raise AssertionError(f"{label}: got {got!r}, want {want!r}")
    print(f"OK {label}")


def cleanup(name: str) -> bool:
    ids = subprocess.run(
        ["docker", "ps", "-q", "--filter", f"label=com.docker.compose.project={PROJECT}",
         "--filter", "label=com.docker.compose.service=postgres"], capture_output=True, text=True).stdout.split()
    if not ids:
        return False
    path = f"skills/{name}/SKILL.md"
    sql = (f"DELETE FROM skills WHERE name = '{name}'; "
           f"DELETE FROM knowledge_versions WHERE document_id IN "
           f"(SELECT id FROM knowledge_documents WHERE path = '{path}'); "
           f"DELETE FROM knowledge_documents WHERE path = '{path}';")
    return subprocess.run(
        ["docker", "exec", ids[0], "sh", "-c", 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "$0"',
         sql], capture_output=True).returncode == 0


def main() -> int:
    if not KEY:
        print("ENV NOT READY: SKILLS_API_KEY is not set", file=sys.stderr)
        return 2
    name = f"skills-check-{uuid.uuid4().hex[:10]}"
    text = f"---\nname: {name}\ndescription: Synthetic check.\n---\n1. Step one.\n".encode()
    try:
        expect("supporting file before SKILL.md is refused", call("PUT", f"/skills/{name}/a.txt", b"x")[0], 409)
        status, saved = call("POST", "/skills", text)
        expect("skill saved", (status, saved.get("path")), (201, f"skills/{name}/SKILL.md"))
        expect("body reads back", call("GET", f"/skills/{name}")[1].get("body"), "1. Step one.\n")
        listed = [s["name"] for s in call("GET", "/skills")[1]["skills"]]
        expect("skill is listed at once", name in listed, True)
        expect("same name again is refused", call("POST", "/skills", text)[0], 409)
        expect("supporting file saved", call("PUT", f"/skills/{name}/a.txt", b"x")[0], 200)
    except urllib.error.URLError as e:
        print(f"ENV NOT READY: {e}", file=sys.stderr)
        return 2
    except (AssertionError, KeyError) as e:
        print(f"FAIL {e}", file=sys.stderr)
        return 1
    finally:
        if not cleanup(name):
            print(f"WARNING: remove the skill {name} by hand", file=sys.stderr)
    print("SKILLS CHECK OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
