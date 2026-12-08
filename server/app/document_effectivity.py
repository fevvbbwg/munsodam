"""One rule for deciding whether a published document is in force today."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import or_

from .models import Document


def policy_today() -> date:
    return datetime.now(ZoneInfo("Asia/Seoul")).date()


def current_document_clause():
    today = policy_today().isoformat()
    return or_(Document.effective_date.is_(None), Document.effective_date <= today)


def document_in_force(document: Document) -> bool:
    if document.publication_status != "published":
        return False
    if not document.effective_date:
        return True
    try:
        return date.fromisoformat(document.effective_date) <= policy_today()
    except ValueError:
        return False


def reject_future_date(value: str | None) -> None:
    if value and date.fromisoformat(value) > policy_today():
        from fastapi import HTTPException
        raise HTTPException(422, "시행 예정 문서는 시행일 이후 게시해 주세요. 현재 규정은 계속 유지됩니다.")
