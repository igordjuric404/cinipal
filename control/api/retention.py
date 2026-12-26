"""The retention statement and settings shown in Settings (M04-09).

The statement is the "Statement" section of docs/product/retention-statement.md.
"""

from pathlib import Path

from fastapi import APIRouter, Depends, Request

from app.store import retention as store_retention

from ..authz import require
from ..store import User
from .usage_settings import _budget_store

STATEMENT_PATH = Path(__file__).resolve().parents[2] / "docs" / "product" / "retention-statement.md"

router = APIRouter(tags=["retention"])


def retention_statement() -> str:
    section = STATEMENT_PATH.read_text(encoding="utf-8").split("\n## Statement\n", 1)[1]
    return section.split("\n## ", 1)[0].strip().replace("`", "")


@router.get("/api/v1/settings/retention")
def get_retention(request: Request, _user: User = Depends(require("knowledge.read"))):
    return {
        "statement": retention_statement(),
        **store_retention.get_retention_settings(_budget_store(request), request.app.state.org_id),
    }
