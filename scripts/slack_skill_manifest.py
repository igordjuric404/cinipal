"""Print a Cinipal Slack manifest with the current published skill commands."""

import argparse
import json
import os
import sys
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

import yaml

BASE_MANIFEST = Path(__file__).resolve().parents[1] / "slack" / "cinipal.manifest.yaml"


def with_skill_commands(manifest: dict, skills: list[dict]) -> dict:
    commands = manifest["features"]["slash_commands"]
    reserved = {entry["command"] for entry in commands}
    for skill in sorted(skills, key=lambda item: item["name"]):
        command = f"/{skill['name']}"
        if command not in reserved:
            commands.append({
                "command": command,
                "description": skill["description"][:100],
                "usage_hint": "[input]",
                "should_escape": False,
            })
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--connector", default="http://127.0.0.1:8070")
    parser.add_argument("--manifest", type=Path, default=BASE_MANIFEST)
    args = parser.parse_args()
    key = os.environ.get("SKILLS_API_KEY", "").strip()
    if not key:
        parser.error("SKILLS_API_KEY is not set")
    request = Request(f"{args.connector.rstrip('/')}/slack/skill-commands",
                      headers={"Authorization": f"Bearer {key}"})
    try:
        with urlopen(request, timeout=15) as response:
            skills = json.load(response)["skills"]
        manifest = yaml.safe_load(args.manifest.read_text())
    except (URLError, OSError, ValueError, KeyError, yaml.YAMLError) as exc:
        print(f"Could not build Slack manifest: {exc}", file=sys.stderr)
        return 1
    print(yaml.safe_dump(with_skill_commands(manifest, skills), sort_keys=False), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
