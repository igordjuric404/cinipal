"""Unit tests for M11-13 knowledge file path validator (roots, byte limits, control chars, dot segments)."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.errors import ApiError, ErrorCode  # noqa: E402
from api.knowledge_files import validate_knowledge_path  # noqa: E402


@pytest.mark.parametrize(
    "bad_path",
    [
        "services/orders.md",
        "runbooks/stale-prices.md",
        "incidents/inc-1.md",
        "wiki/architecture.md",
        "memories/agent-1.md",
        "/user_generated/a.md",
        "\\user_generated\\a.md",
        "user_generated/a\\b.md",
        "user_generated/./a.md",
        "user_generated/../skills/a.md",
        "user_generated/bad\x00name.md",
        "user_generated/bad\x1fname.md",
        "user_generated/bad\x7fname.md",
        "user_generated/script.exe",
        "user_generated/noext",
    ],
)
def test_rejects_disallowed_roots_traversal_control_chars_and_extensions(bad_path: str):
    with pytest.raises(ApiError) as exc:
        validate_knowledge_path(bad_path)
    assert exc.value.code == ErrorCode.invalid_argument


def test_accepts_valid_roots_and_enforces_exact_utf8_byte_boundaries():
    assert validate_knowledge_path("user_generated/notes.md") == "user_generated/notes.md"
    assert validate_knowledge_path("skills/triage/SKILL.md") == "skills/triage/SKILL.md"

    # 255-byte segment (using 4-byte emoji): 63 * 4 = 252 + 3 ('.md') = 255 bytes -> accepted.
    seg_255 = ("🔥" * 63) + ".md"
    assert len(seg_255.encode("utf-8")) == 255
    assert validate_knowledge_path(f"user_generated/{seg_255}") == f"user_generated/{seg_255}"

    # 256-byte segment -> rejected.
    seg_256 = ("a" * 253) + ".md"
    assert len(seg_256.encode("utf-8")) == 256
    with pytest.raises(ApiError) as exc:
        validate_knowledge_path(f"user_generated/{seg_256}")
    assert exc.value.code == ErrorCode.invalid_argument

    # 900-byte total path -> accepted; 901 bytes -> rejected.
    prefix = "user_generated/" + ("a" * 200 + "/") * 4
    rem = 900 - len(prefix.encode("utf-8")) - 3
    path_900 = prefix + ("b" * rem) + ".md"
    assert len(path_900.encode("utf-8")) == 900
    assert validate_knowledge_path(path_900) == path_900

    path_901 = prefix + ("b" * (rem + 1)) + ".md"
    assert len(path_901.encode("utf-8")) == 901
    with pytest.raises(ApiError) as exc2:
        validate_knowledge_path(path_901)
    assert exc2.value.code == ErrorCode.invalid_argument
