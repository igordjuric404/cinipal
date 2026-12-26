"""Skills: the SKILL.md format rules, saving and reading (M10-06).

This is the only place with the name, description, front matter and size rules.
"""

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from .store import DEFAULT_ORG_ID
from .store import skills as repo

ENTRY_FILE = "SKILL.md"
NAME_MAX = 64
DESCRIPTION_MAX = 1024
FILE_MAX_BYTES = 10 * 1024 * 1024
DISCOVERY_LIMIT = 200
BODY_READ_LIMIT = 20000  # characters; the same read cap as the KB file reader
TRUNCATION_MARKER = "\n\n[... SKILL.md body truncated at 20000 characters ...]\n"
FRONT_MATTER_MAX = 64 * 1024  # characters
PATH_MAX_BYTES = 900
SEGMENT_MAX_BYTES = 255

_NAME_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
_FENCE_RE = re.compile(r"^---[ \t]*\r?$", re.MULTILINE)
_TEMPLATES = Path(__file__).with_name("skill_templates")
_HEADING_RE = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.+?)[ \t#]*$")
_CODE_FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
_PROCEDURE_RE = re.compile(r"^(?:procedure|steps|workflow)(?:\b|$)", re.IGNORECASE)
_FRAGILE_RE = re.compile(r"\b(?:fragile(?: operation)?|rollback|migration|failover|restore)\b", re.IGNORECASE)
_NUMBERED_RE = re.compile(r"^[ \t]*\d+[.)][ \t]+\S")


class SkillInvalid(ValueError):
    """The upload breaks a format rule (400)."""


class SkillConflict(Exception):
    """The name is taken, or the skill a supporting file needs is missing (409)."""


class SkillTooLarge(ValueError):
    """The upload is over FILE_MAX_BYTES (413)."""


@dataclass(frozen=True)
class ParsedSkill:
    name: str
    description: str
    body: str
    text: str  # the whole file, front matter included


class _FrontMatterLoader(yaml.SafeLoader):
    """SafeLoader without aliases (they can expand without limit) and without repeated keys."""

    def compose_node(self, parent, index):
        if self.check_event(yaml.AliasEvent):
            raise yaml.YAMLError("aliases are not allowed")
        return super().compose_node(parent, index)

    def construct_mapping(self, node, deep=False):
        keys = [key.value for key, _ in node.value if isinstance(key, yaml.ScalarNode)]
        for key in keys:
            if keys.count(key) > 1:
                raise yaml.YAMLError(f"the key {key!r} is repeated")
        return super().construct_mapping(node, deep=deep)


def validate_name(name) -> str:
    if not isinstance(name, str) or len(name) > NAME_MAX or not _NAME_RE.fullmatch(name):
        raise SkillInvalid(f"name must be 1 to {NAME_MAX} lower case letters, digits and single hyphens, "
                           "with no hyphen at the start or end")
    return name


def validate_description(description) -> str:
    text = description.strip() if isinstance(description, str) else ""
    if not 1 <= len(text) <= DESCRIPTION_MAX:
        raise SkillInvalid(f"description must be text of 1 to {DESCRIPTION_MAX} characters")
    if not _storable(text):
        raise SkillInvalid("description has characters that cannot be stored")
    return text


def _storable(text: str) -> bool:
    """False for NUL and lone surrogates: YAML escapes can produce them, Postgres refuses them."""
    return "\x00" not in text and not any("\ud800" <= c <= "\udfff" for c in text)


def _check_size(data: bytes) -> None:
    if len(data) > FILE_MAX_BYTES:
        raise SkillTooLarge(f"a skill file may be at most {FILE_MAX_BYTES} bytes")


def _front_matter_fences(text: str) -> tuple[re.Match, re.Match]:
    opening = _FENCE_RE.match(text)
    closing = _FENCE_RE.search(text, opening.end()) if opening else None
    if opening is None or closing is None:
        raise SkillInvalid(f"{ENTRY_FILE} must start with YAML front matter between two --- lines")
    return opening, closing


def parse(data: bytes, folder: str | None = None) -> ParsedSkill:
    """Check the bytes of a SKILL.md. `folder`: the name in the upload path, when there is one."""
    _check_size(data)
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise SkillInvalid(f"{ENTRY_FILE} must be UTF-8 text") from exc
    if not _storable(text):
        raise SkillInvalid(f"{ENTRY_FILE} must not contain NUL characters")

    opening, closing = _front_matter_fences(text)
    header = text[opening.end():closing.start()]
    if len(header) > FRONT_MATTER_MAX:
        raise SkillInvalid(f"front matter may be at most {FRONT_MATTER_MAX} characters")
    try:
        fields = yaml.load(header, Loader=_FrontMatterLoader)  # noqa: S506 - a SafeLoader
    except (yaml.YAMLError, ValueError, TypeError, RecursionError) as exc:
        problem = getattr(exc, "problem", None) or (str(exc) if type(exc) is yaml.YAMLError else "cannot be parsed")
        raise SkillInvalid(f"front matter is not valid YAML: {problem}") from exc
    if not isinstance(fields, dict):
        raise SkillInvalid("front matter must be a YAML mapping")
    for key in ("name", "description"):
        if fields.get(key) is None:
            raise SkillInvalid(f"front matter needs a {key}")

    name = validate_name(fields["name"])
    if folder is not None and folder != name:
        raise SkillInvalid("the front matter name must equal the folder name in the path")
    body = text[closing.end():].lstrip("\r\n")
    return ParsedSkill(name, validate_description(fields["description"]), body, text)


def validate_relative_path(path: str) -> str:
    """Check a relative file or directory path without normalizing it."""
    if "\\" in path or any(ord(c) < 32 or ord(c) == 127 for c in path) or not _storable(path):
        raise SkillInvalid("a file path must not contain backslashes or control characters")
    segments = path.split("/")
    if any(s in ("", ".", "..") or len(s.encode()) > SEGMENT_MAX_BYTES for s in segments):
        raise SkillInvalid("a file path must be relative, without empty, . or .. segments, "
                           f"each up to {SEGMENT_MAX_BYTES} bytes")
    return path


def clean_file_path(path: str) -> str:
    """The checked path of a supporting file, relative to its skill folder."""
    validate_relative_path(path)
    if path.casefold() == ENTRY_FILE.casefold():
        raise SkillInvalid(f"{ENTRY_FILE} is the skill itself, not a supporting file")
    return path


def folder_path(name: str, file: str = ENTRY_FILE) -> str:
    """The knowledge path. Skills have their own root, so none can shadow runbooks/ or services/."""
    return f"skills/{name}/{file}"


def parse_document(path: str, text: str) -> ParsedSkill:
    parts = path.split("/")
    if len(parts) != 3 or parts[0] != "skills" or parts[2] != ENTRY_FILE:
        raise SkillInvalid("a skill proposal must target skills/<name>/SKILL.md")
    if not _storable(text):
        raise SkillInvalid("a skill proposal must contain valid UTF-8 text")
    return parse(text.encode(), parts[1])


def with_description(skill: ParsedSkill, description: str) -> str:
    description = validate_description(description)
    opening, closing = _front_matter_fences(skill.text)
    fields = yaml.load(skill.text[opening.end():closing.start()], Loader=_FrontMatterLoader)  # noqa: S506
    fields["description"] = description
    header = yaml.safe_dump(fields, sort_keys=False, allow_unicode=True)
    return f"{skill.text[:opening.end()]}\n{header}{skill.text[closing.start():]}"


def authoring_warnings(body: str) -> list[str]:
    warnings = []
    headings = []
    sections: list[tuple[str, list[str]]] = [("", [])]
    fence = ""
    for line in body.splitlines():
        if match := _CODE_FENCE_RE.match(line):
            marker, tail = match.groups()
            if not fence:
                fence = marker
            elif marker.startswith(fence) and not tail.strip():
                fence = ""
            continue
        if fence:
            continue
        if match := _HEADING_RE.match(line):
            marker, title = match.groups()
            headings.append((len(marker), title))
            sections.append((title, []))
        else:
            sections[-1][1].append(line)
    procedures = [level for level, title in headings if _PROCEDURE_RE.match(title)]
    if procedures and procedures.count(min(procedures)) > 1:
        warnings.append("Keep one top-level procedure per skill.")
    for title, lines in sections:
        if (_FRAGILE_RE.search(title) or any(_FRAGILE_RE.search(line) for line in lines)) and not any(
            _NUMBERED_RE.match(line) for line in lines
        ):
            warnings.append("Use prescriptive numbered steps for fragile operations.")
            break
    return warnings


class SkillStore:
    """The skills of one org. Every read goes to the store, so a save counts at once."""

    def __init__(self, store, org_id: str = DEFAULT_ORG_ID):
        self.store = store
        self.org_id = org_id

    def create(self, data: bytes, folder: str | None = None, created_by: str | None = None,
               source: str = "skill") -> dict:
        """Save a new skill as published. The name and path come from the front matter only."""
        skill = parse(data, folder)
        path = folder_path(skill.name)
        try:
            row = repo.create_skill(self.store, self.org_id, name=skill.name, description=skill.description,
                                    body=skill.body, path=path, text=skill.text, created_by=created_by,
                                    source=source)
        except repo.SkillNameTaken as exc:
            raise SkillConflict(f"the skill name {skill.name} is already taken") from exc
        return {**row, "path": path, "warnings": authoring_warnings(skill.body)}

    def list_templates(self) -> list[dict]:
        templates = [parse(path.read_bytes(), path.stem) for path in sorted(_TEMPLATES.glob("*.md"))]
        return [{"name": skill.name, "description": skill.description} for skill in templates]

    def create_from_template(self, name: str, created_by: str | None = None) -> dict:
        path = _TEMPLATES / f"{validate_name(name)}.md"
        if not path.is_file():
            raise SkillInvalid("unknown skill template")
        return self.create(path.read_bytes(), name, created_by, source="template")

    def add_file(self, name: str, path: str, data: bytes, created_by: str | None = None) -> dict:
        """Store one supporting file (any bytes). Sending the same path again replaces it."""
        validate_name(name)
        rel = clean_file_path(path)
        full = folder_path(name, rel)
        if len(full.encode()) > PATH_MAX_BYTES:
            raise SkillInvalid(f"a file path may be at most {PATH_MAX_BYTES} bytes")
        _check_size(data)
        skill = repo.get_skill(self.store, self.org_id, name)
        if skill is None:
            raise SkillConflict(f"upload {folder_path(name)} before its supporting files")
        return {**repo.put_file(self.store, self.org_id, skill["id"], path=rel, content=data,
                                created_by=created_by), "path": full}

    def get(self, name: str) -> dict | None:
        row = repo.get_skill(self.store, self.org_id, name)
        return {**row, "path": folder_path(name)} if row else None

    def body(self, name: str) -> str | None:
        """The Markdown after the front matter of a published skill, or None."""
        row = self.get(name)
        return row["body"] if row and row["status"] == repo.PUBLISHED else None

    def discovery(self) -> list[tuple[str, str]]:
        """[(name, description)] of at most DISCOVERY_LIMIT published skills, most recently used first."""
        return repo.list_published(self.store, self.org_id, limit=DISCOVERY_LIMIT)

    def list_published_rows(self) -> list[dict]:
        """Every published skill, ordered by name, for the Skills page."""
        return repo.list_published_rows(self.store, self.org_id)

    def discovery_block(self) -> dict:
        """The progressive-disclosure discovery block for one agent turn: names and descriptions only."""
        return {
            "title": "Available skills",
            "skills": [{"name": name, "description": description} for name, description in self.discovery()],
        }

    def published_commands(self) -> list[tuple[str, str]]:
        return [(name, description) for name, description in repo.list_published(
            self.store, self.org_id, limit=None
        ) if name != "cinipal"]

    def is_published(self, name: str) -> bool:
        try:
            validate_name(name)
        except SkillInvalid:
            return False
        return repo.is_published(self.store, self.org_id, name)

    def read_body(self, name: str) -> str | None:
        """The body an agent may load, capped at BODY_READ_LIMIT characters with a clear marker.

        Only SKILL.md's Markdown body is returned. Supporting files of the skill folder are never read.
        """
        validate_name(name)
        body = self.body(name)
        if body is None or len(body) <= BODY_READ_LIMIT:
            return body
        return body[: BODY_READ_LIMIT - len(TRUNCATION_MARKER)] + TRUNCATION_MARKER

    def mark_used(self, name: str) -> None:
        repo.mark_used(self.store, self.org_id, name)
