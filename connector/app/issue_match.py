"""Deterministic match of a root cause against known issues (M10-12, REQ-WF-122).

Same component, plus a text similarity of the root-cause summaries. No model call."""

import os
import re
from dataclasses import dataclass

DEFAULT_THRESHOLD = 0.55
MAX_TITLE = 120

_STOPWORDS = frozenset(
    "a an and are as at be been before because by for from had has have in into is it its no not of on or "
    "since so than that the then there this to was were when which while with "
    "after again incident incidents past pattern same utc".split()
)


@dataclass(frozen=True)
class IssueMatch:
    issue: dict
    score: float
    reason: str


def threshold_from_env() -> float:
    raw = os.environ.get("ISSUE_MATCH_THRESHOLD", "").strip()
    try:
        value = float(raw) if raw else DEFAULT_THRESHOLD
    except ValueError:
        value = -1.0
    if not 0 < value <= 1:
        print(f"ISSUE_MATCH_THRESHOLD must be above 0 and at most 1; using {DEFAULT_THRESHOLD}", flush=True)
        return DEFAULT_THRESHOLD
    return value


def _stem(word: str) -> str:
    for suffix in ("ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3 and not word.endswith("ss"):
            word = word[: -len(suffix)]
            break
    return word[:-1] if len(word) > 3 and word.endswith("e") else word


# What follows is the effect ("..., so the shop serves old prices"). Different causes share effects.
_EFFECT_RE = re.compile(
    r"[.;!?]\s|,?\s+(?:so|causing|leaving|resulting in|leading to|which (?:caused?|leaves|left|means|meant))\s",
    re.IGNORECASE,
)


def _cause(text: str) -> str:
    """The summary up to the first effect: the part that says what went wrong."""
    text = (text or "").strip()
    return _EFFECT_RE.split(text, maxsplit=1)[0] or text


def _tokens(text: str) -> frozenset[str]:
    """Content words. Bare numbers (times, counts) differ between incidents, so they are dropped."""
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    return frozenset(_stem(w) for w in words if w not in _STOPWORDS and not w[0].isdigit() and len(w) > 1)


def similarity(a: str, b: str) -> float:
    """Dice coefficient of the content words of the two causes, 0.0 to 1.0."""
    ta, tb = _tokens(_cause(a)), _tokens(_cause(b))
    if not ta or not tb:
        return 0.0
    return 2 * len(ta & tb) / (len(ta) + len(tb))


def find_match(component: str, summary: str, issues: list[dict], threshold: float) -> IssueMatch | None:
    """The most similar unresolved issue on the same component, or None. The oldest wins a tie."""
    best: IssueMatch | None = None
    for issue in sorted(issues, key=lambda i: i["created_at"]):
        if issue["status"] == "resolved" or not component or issue["component"] != component:
            continue
        score = similarity(summary, issue["root_cause_summary"])
        if score >= threshold and (best is None or score > best.score):
            reason = f"same component {component}; root cause similarity {score:.2f} (threshold {threshold:.2f})"
            best = IssueMatch(issue, score, reason)
    return best


def title_from_summary(summary: str) -> str:
    text = " ".join((summary or "").split())
    m = re.match(r"(.+?[.!?])(\s|$)", text)
    title = (m.group(1) if m else text).rstrip(".")
    return title if len(title) <= MAX_TITLE else title[: MAX_TITLE - 3] + "..."
