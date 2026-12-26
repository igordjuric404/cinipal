"""Import Markdown artifacts from a scoped GitHub directory."""

from collections.abc import Callable, Iterable

from .skills import ENTRY_FILE, SkillInvalid, SkillStore, validate_relative_path
from .store import knowledge


def import_directory(
    skills: SkillStore,
    directory: str,
    *,
    list_directory: Callable[[str], Iterable[dict]],
    read_file: Callable[[str], bytes],
    created_by: str | None = None,
) -> dict:
    if directory:
        validate_relative_path(directory)

    pending = [directory]
    seen = set()
    skipped = []
    files = []
    while pending:
        parent = pending.pop()
        prefix = f"{parent}/" if parent else ""
        for entry in list_directory(parent):
            path = entry["path"]
            validate_relative_path(path)
            child = path.removeprefix(prefix)
            if not path.startswith(prefix) or "/" in child or path in seen:
                raise SkillInvalid("GitHub entries must be unique direct children of the listed directory")
            seen.add(path)
            if entry["type"] == "dir":
                pending.append(path)
            elif entry["type"] == "file" and child.endswith(".md"):
                files.append(path)
            else:
                skipped.append(path)

    imported_skills = []
    runbooks = []
    for path in sorted(files):
        data = read_file(path)
        if path.rsplit("/", 1)[-1] == ENTRY_FILE:
            imported_skills.append(skills.create(data, created_by=created_by, source="github"))
        else:
            body = data.decode("utf-8-sig")
            relative = path.removeprefix(f"{directory}/") if directory else path
            row = knowledge.put_document_version(
                skills.store, skills.org_id, path=f"runbooks/{relative}", body=body,
                kind="runbook", source="github", status="published", created_by=created_by, skip_if_same=True,
            )
            runbooks.append(row["document"])
    return {"skills": imported_skills, "runbooks": runbooks, "skipped": sorted(skipped)}


def import_github_directory(skills: SkillStore, github, repo: str, directory: str,
                            *, created_by: str | None = None) -> dict:
    return import_directory(
        skills, directory, list_directory=lambda path: github.list_directory(repo, path),
        read_file=lambda path: github.read_file(repo, path), created_by=created_by,
    )
