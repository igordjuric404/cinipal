"""Import a test repository directory: python -m scripts.skill_authoring_check OWNER/REPO DIRECTORY."""

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "connector"))

from app.skill_git_import import import_github_directory  # noqa: E402
from app.skills import SkillStore  # noqa: E402
from app.store import MemoryStore, PostgresStore  # noqa: E402
from control.connectors.github_readonly import GitHubReadOnlyConnector  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", help="Repository in the test workspace")
    parser.add_argument("directory", help="Sample directory containing SKILL.md and notes.md")
    parser.add_argument("--org-id", help="Persist the import for this test org; requires an explicit DATABASE_URL")
    args = parser.parse_args()
    token = os.environ.get("GITHUB_READ_TOKEN", "").strip()
    if not token:
        parser.error("GITHUB_READ_TOKEN is not set")
    if args.org_id:
        dsn = os.environ.get("DATABASE_URL", "").strip()
        if not dsn:
            parser.error("DATABASE_URL is required with --org-id")
        skills = SkillStore(PostgresStore(dsn), args.org_id)
    else:
        skills = SkillStore(MemoryStore())
    github = GitHubReadOnlyConnector(
        {"auth_mode": "pat", "secret_ref": "github-read", "environment": "test",
         "scope": {"mode": "repositories", "repositories": [args.repo]}},
        secret_provider=lambda _: token,
    )
    github.connect()
    result = import_github_directory(skills, github, args.repo, args.directory)
    assert any(row["status"] == "published" for row in result["skills"]), "no published skill"
    assert any(row["path"] == "runbooks/notes.md" for row in result["runbooks"]), "no notes.md runbook"
    print(f"Imported {len(result['skills'])} skill(s), {len(result['runbooks'])} runbook(s); "
          f"skipped {len(result['skipped'])} file(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
