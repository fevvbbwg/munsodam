"""Administrator controlled department assignment for document audiences."""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import get_current_user, require_same_origin
from .database import SessionLocal
from .document_acl import normalize_department
from .models import User, UserDepartmentEvent

router = APIRouter(prefix="/api/admin/users", tags=["admin-users"])


def get_db():
    with SessionLocal() as db:
        yield db


def require_admin(user: User) -> None:
    if user.role != "admin":
        raise HTTPException(403, "직원 소속 부서는 관리자만 변경할 수 있습니다.")


class DepartmentChange(BaseModel):
    department: str | None = Field(default=None, max_length=100)


@router.get("")
def list_users(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_admin(user)
    rows = db.scalars(select(User).order_by(User.display_name, User.email)).all()
    return {"items": [{"id": str(row.id), "display_name": row.display_name, "email": row.email,
                       "role": row.role, "department": row.department, "is_active": row.is_active} for row in rows]}


@router.patch("/{user_id}/department")
def set_department(user_id: uuid.UUID, payload: DepartmentChange, request: Request,
                   user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_same_origin(request)
    require_admin(user)
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(404, "직원을 찾을 수 없습니다.")
    department = normalize_department(payload.department)
    if target.department != department:
        db.add(UserDepartmentEvent(actor_id=user.id, target_id=target.id,
                                   previous_department=target.department, next_department=department,
                                   created_at=datetime.now(timezone.utc)))
        target.department = department
        db.commit()
    return {"id": str(target.id), "department": target.department}
