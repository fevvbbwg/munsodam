"""Single audience rule shared by library, retrieval, downloads and guides."""

from fastapi import HTTPException
from sqlalchemy import and_, or_, true

from .models import Document, User


def normalize_department(value: str | None) -> str | None:
    cleaned = " ".join((value or "").split())
    return cleaned or None


def validate_audience(scope: str, department: str | None) -> tuple[str, str | None]:
    target = normalize_department(department)
    if scope not in {"company", "department"}:
        raise HTTPException(422, "문서 공개 범위를 확인해 주세요.")
    if scope == "department" and (not target or len(target) > 100):
        raise HTTPException(422, "부서 공개 문서에는 대상 부서를 지정해 주세요.")
    return scope, target if scope == "department" else None


def readable_clause(user: User):
    if user.role == "admin":
        return true()
    department = normalize_department(user.department)
    if department is None:
        return Document.access_scope == "company"
    return or_(Document.access_scope == "company", and_(Document.access_scope == "department", Document.access_department == department))


def can_read(document: Document, user: User) -> bool:
    if user.role == "admin":
        return True
    if document.access_scope == "company":
        return True
    return document.access_scope == "department" and bool(normalize_department(user.department)) and document.access_department == normalize_department(user.department)
