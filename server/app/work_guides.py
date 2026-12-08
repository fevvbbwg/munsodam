"""Reviewed work-guide templates and employee-owned personal checklists."""

import hashlib
import json
import uuid
import re
import unicodedata
from datetime import date, datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import get_current_user, require_same_origin
from .config import settings
from .database import SessionLocal
from .document_effectivity import document_in_force
from .document_acl import can_read
from .models import Document, DocumentChunk, User, WorkGuidePlan, WorkGuideTemplate

router = APIRouter(prefix="/api/work-guides", tags=["work-guides"])


def get_db():
    with SessionLocal() as db:
        yield db


def require_admin(user: User) -> None:
    if user.role != "admin":
        raise HTTPException(403, "업무 가이드 템플릿 관리는 관리자만 할 수 있습니다.")


class GuideInput(BaseModel):
    key: str = Field(min_length=1, max_length=40, pattern=r"^[a-z][a-z0-9_]*$")
    label: str = Field(min_length=1, max_length=80)
    kind: str = Field(default="text", pattern="^(text|date|choice)$")
    required: bool = False
    choices: list[str] = Field(default_factory=list, max_length=20)


class GuideStep(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    detail: str = Field(default="", max_length=1000)
    owner_label: str = Field(default="직원", max_length=40)
    timing: str = Field(default="필요한 시점에 확인", max_length=120)
    source_chunk_id: uuid.UUID
    source_quote: str = Field(min_length=4, max_length=2000)
    condition: dict[str, Any] | None = None


class TemplateCreate(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=500)
    category: str = Field(default="업무 운영", max_length=40)
    input_schema: list[GuideInput] = Field(default_factory=list, max_length=12)
    steps: list[GuideStep] = Field(min_length=1, max_length=30)


class PlanCreate(BaseModel):
    template_id: uuid.UUID
    inputs: dict[str, str] = Field(default_factory=dict)
    title: str | None = Field(default=None, max_length=120)

    @field_validator("inputs")
    @classmethod
    def inputs_are_small(cls, value):
        if len(value) > 12 or any(len(str(k)) > 40 or len(str(v)) > 300 for k, v in value.items()):
            raise ValueError("입력값을 확인해 주세요.")
        return value


class StepUpdate(BaseModel):
    status: str = Field(pattern="^(todo|waiting|done)$")


class TemplateApproval(BaseModel):
    source_scope_confirmed: bool
    effective_date_confirmed: bool


class PlanInputsUpdate(BaseModel):
    inputs: dict[str, str]


def validate_inputs(schema: list[dict], inputs: dict[str, str]) -> None:
    if len(inputs) > 12 or any(len(str(key)) > 40 or len(str(value)) > 300 for key, value in inputs.items()):
        raise HTTPException(422, "입력값을 확인해 주세요.")
    if set(inputs) - {field["key"] for field in schema}:
        raise HTTPException(422, "가이드 입력 항목이 변경되었습니다. 새로고침해 주세요.")
    missing = [field["label"] for field in schema if field.get("required") and not str(inputs.get(field["key"], "")).strip()]
    if missing:
        raise HTTPException(422, "필수 항목을 입력해 주세요: " + ", ".join(missing))
    for field in schema:
        value = inputs.get(field["key"], "")
        if field.get("kind") == "choice" and value and value not in field.get("choices", []):
            raise HTTPException(422, f"{field['label']} 항목을 목록에서 선택해 주세요.")
        if field.get("kind") == "date" and value:
            try:
                date.fromisoformat(value)
            except ValueError as exc:
                raise HTTPException(422, f"{field['label']} 날짜를 확인해 주세요.") from exc


def validate_template(payload: TemplateCreate) -> None:
    fields = {field.key: field for field in payload.input_schema}
    if len(fields) != len(payload.input_schema):
        raise HTTPException(422, "상황 입력 항목의 키가 중복되었습니다.")
    for field in fields.values():
        if field.kind == "choice" and (not field.choices or len(set(field.choices)) != len(field.choices) or any(not choice.strip() for choice in field.choices)):
            raise HTTPException(422, "선택 항목에는 중복되지 않는 선택지를 입력해 주세요.")
        if field.kind != "choice" and field.choices:
            raise HTTPException(422, "선택지가 있는 항목은 선택 형식으로 지정해 주세요.")
    for step in payload.steps:
        if step.condition is None:
            continue
        try:
            atoms = condition_atoms(step.condition)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        for atom in atoms:
            field = fields.get(atom.get("field", ""))
            if field is None:
                raise HTTPException(422, "단계 표시 조건의 입력 항목을 확인해 주세요.")
            if field.kind == "choice":
                if set(atom) != {"field", "equals"} or not isinstance(atom.get("equals"), str) or atom["equals"] not in field.choices:
                    raise HTTPException(422, "단계 표시 조건은 등록된 선택지만 사용할 수 있습니다.")
            elif field.kind == "date":
                if set(atom) != {"field", "operator", "value"} or not isinstance(atom.get("operator"), str) or atom["operator"] not in {"before", "on_or_after"}:
                    raise HTTPException(422, "날짜 조건을 확인해 주세요.")
                try:
                    date.fromisoformat(atom["value"])
                except (TypeError, ValueError) as exc:
                    raise HTTPException(422, "날짜 조건의 기준일을 확인해 주세요.") from exc
            else:
                raise HTTPException(422, "짧은 내용 입력에는 단계 표시 조건을 지정할 수 없습니다.")


def condition_atoms(condition: dict) -> list[dict]:
    """Only one bounded all/any group is supported; arbitrary nested rules are rejected."""
    if not isinstance(condition, dict):
        raise ValueError("단계 표시 조건을 확인해 주세요.")
    if "field" in condition:
        if not isinstance(condition.get("field"), str):
            raise ValueError("조건 입력 항목을 확인해 주세요.")
        return [condition]
    if set(condition) not in ({"all"}, {"any"}):
        raise ValueError("복합 조건은 모두 또는 하나라도 충족 방식으로 지정해 주세요.")
    rules = next(iter(condition.values()))
    if not isinstance(rules, list) or not 2 <= len(rules) <= 5:
        raise ValueError("복합 조건은 2개에서 5개까지 지정해 주세요.")
    if any(not isinstance(rule, dict) or "field" not in rule for rule in rules):
        raise ValueError("복합 조건에는 선택·날짜 조건만 넣을 수 있습니다.")
    return rules


def condition_fields(condition: dict | None) -> set[str]:
    return {atom["field"] for atom in condition_atoms(condition)} if condition else set()


def atom_result(atom: dict, inputs: dict[str, str]) -> bool | None:
    value = inputs.get(atom["field"], "")
    if not value:
        return None
    if "equals" in atom:
        return value == atom["equals"]
    if atom["operator"] == "before":
        return date.fromisoformat(value) < date.fromisoformat(atom["value"])
    return date.fromisoformat(value) >= date.fromisoformat(atom["value"])


def condition_status(step: dict, inputs: dict[str, str]) -> str:
    condition = step.get("condition")
    if not condition:
        return "todo"
    results = [atom_result(atom, inputs) for atom in condition_atoms(condition)]
    if "all" in condition:
        if False in results:
            return "skipped"
        return "needs_input" if None in results else "todo"
    if "any" in condition:
        if True in results:
            return "todo"
        return "needs_input" if None in results else "skipped"
    return "needs_input" if results[0] is None else "todo" if results[0] else "skipped"


def progress_status(steps: list[dict]) -> str:
    applicable = [step for step in steps if step["status"] != "skipped"]
    return "completed" if applicable and all(step["status"] == "done" for step in applicable) else "active"


def step_signature(step: dict) -> tuple:
    return tuple(step.get(key) for key in ("title", "detail", "owner_label", "timing", "source_chunk_id", "source_quote")) + (json.dumps(step.get("condition"), ensure_ascii=False, sort_keys=True),)


def revision_changes(item: WorkGuidePlan, db: Session) -> tuple[WorkGuideTemplate | None, set[str]]:
    template = db.get(WorkGuideTemplate, item.template_id)
    if template is None:
        return None, {step["id"] for step in item.steps}
    family = template.family_id or template.id
    latest = db.scalar(select(WorkGuideTemplate).where(WorkGuideTemplate.family_id == family, WorkGuideTemplate.status == "approved").order_by(WorkGuideTemplate.revision.desc()))
    if latest is None:
        return None, {step["id"] for step in item.steps}
    if latest.id == template.id:
        return None, set()
    old_fields = {field["key"]: field for field in template.input_schema}
    new_fields = {field["key"]: field for field in latest.input_schema}
    changed = {step["id"] for step in item.steps if int(step["id"]) >= len(latest.steps)
               or step_signature(step) != step_signature(latest.steps[int(step["id"])])
               or any(old_fields.get(field) != new_fields.get(field) for field in condition_fields(step.get("condition")))}
    return latest, changed


def source_payload(db: Session, chunk_id: str, user: User | None = None) -> dict:
    try:
        chunk_uuid = uuid.UUID(chunk_id)
    except ValueError:
        return {"available": False}
    row = db.execute(select(DocumentChunk, Document).join(Document).where(DocumentChunk.id == chunk_uuid)).first()
    if not row:
        return {"available": False}
    chunk, doc = row
    valid = document_in_force(doc) and doc.status == "completed" and doc.index_status == "ready"
    if user is not None:
        valid = valid and can_read(doc, user)
    if user is not None and settings.app_env != "production" and doc.owner_id != user.id and doc.source_request_id is None:
        valid = False
    return {
        "available": valid,
        "document_id": str(doc.id) if valid else None,
        "document_title": doc.title or doc.filename if valid else None,
        "chunk_id": str(chunk.id) if valid else None,
        "excerpt": chunk.content[:900] if valid else None,
        "effective_date": doc.effective_date if valid else None,
    }


def normalized_evidence(value: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", value)).strip()


def date_cited_in_quote(value: str, quote: str) -> bool:
    day = date.fromisoformat(value)
    year = str(day.year)
    month = f"0?{day.month}" if day.month < 10 else str(day.month)
    date_number = f"0?{day.day}" if day.day < 10 else str(day.day)
    pattern = rf"(?<!\d){year}\s*(?:[-./]\s*{month}\s*[-./]\s*{date_number}\.?|년\s*{month}\s*월\s*{date_number}\s*일)(?!\d)"
    return re.search(pattern, quote) is not None


def step_matches_chunk(step: dict, chunk: DocumentChunk) -> bool:
    """Employee-facing claims must be verbatim spans of the cited source."""
    quote = normalized_evidence(step.get("source_quote", ""))
    if len(quote) < 4 or quote not in normalized_evidence(chunk.content):
        return False
    condition = step.get("condition")
    if condition:
        try:
            atoms = condition_atoms(condition)
            for atom in atoms:
                if "value" in atom:
                    if not date_cited_in_quote(atom["value"], quote):
                        return False
                elif normalized_evidence(atom.get("equals", "")) not in quote:
                    return False
        except (KeyError, TypeError, ValueError):
            return False
    claims = [step.get("title", ""), step.get("detail", "")]
    timing = step.get("timing", "")
    if timing and timing != "필요한 시점에 확인":
        claims.append(timing)
    return all(not claim or normalized_evidence(claim) in quote for claim in claims)


def verified_source(db: Session, step: dict, user: User) -> dict:
    source = source_payload(db, step["source_chunk_id"], user)
    if not source["available"]:
        return {"available": False}
    chunk = db.get(DocumentChunk, uuid.UUID(step["source_chunk_id"]))
    if chunk is None or not step_matches_chunk(step, chunk):
        return {"available": False}
    return {**source, "excerpt": step["source_quote"]}


def template_payload(item: WorkGuideTemplate, db: Session, user: User, include_admin: bool = False) -> dict:
    steps = []
    for index, step in enumerate(item.steps):
        source = verified_source(db, step, user)
        steps.append({**step, "id": str(index), "source": source})
    result = {
        "id": str(item.id), "title": item.title, "description": item.description,
        "category": item.category, "status": item.status, "revision": item.revision,
        "family_id": str(item.family_id or item.id), "parent_template_id": str(item.parent_template_id) if item.parent_template_id else None,
        "input_schema": item.input_schema, "steps": steps,
        "created_at": item.created_at.isoformat(),
    }
    if include_admin:
        result["approved_at"] = item.approved_at.isoformat() if item.approved_at else None
        result["created_by"] = str(item.created_by)
    return result


def plan_payload(item: WorkGuidePlan, db: Session, user: User) -> dict:
    steps = []
    unavailable_source = False
    latest, changed = revision_changes(item, db)
    original = db.get(WorkGuideTemplate, item.template_id)
    new_steps_added = bool(latest and len(latest.steps) > len(item.steps))
    inputs_changed = bool(latest and latest.input_schema != original.input_schema)
    stale = new_steps_added or inputs_changed
    for step in item.steps:
        source = verified_source(db, step, user)
        if not source["available"]:
            unavailable_source = True
        needs_review = not source["available"] or step["id"] in changed
        if needs_review:
            stale = True
        if source["available"]:
            steps.append({**step, "source": source, "needs_review": needs_review})
        else:
            steps.append({"id": step["id"], "status": step["status"], "title": "근거 재검토가 필요한 단계",
                          "detail": "", "owner_label": "", "timing": "", "source_chunk_id": "",
                          "source_quote": "", "condition": None, "source": source, "needs_review": True})
    return {
        "id": str(item.id), "title": item.title if not unavailable_source else "열람 범위를 다시 확인할 가이드", "template_id": str(item.template_id),
        "template_revision": item.template_revision, "inputs": item.inputs,
        "steps": steps, "status": "needs_refresh" if stale else item.status,
        "stale": stale, "latest_template_id": str(latest.id) if latest and not unavailable_source else None,
        "latest_revision": latest.revision if latest else item.template_revision,
        "new_steps_added": new_steps_added, "inputs_changed": inputs_changed,
        "input_schema": original.input_schema if not unavailable_source else [],
        "created_at": item.created_at.isoformat(),
        "updated_at": item.updated_at.isoformat(),
        "notice": "단계 체크는 개인 진행 기록이며 실제 신청·승인 완료를 뜻하지 않습니다.",
    }


@router.get("/templates")
def list_templates(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(WorkGuideTemplate).where(WorkGuideTemplate.status == "approved").order_by(WorkGuideTemplate.category, WorkGuideTemplate.title)).all()
    items = [template_payload(row, db, user) for row in rows]
    return {"items": [item for item in items if item["steps"] and all(step["source"]["available"] for step in item["steps"])]}


@router.get("/plans")
def list_plans(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(WorkGuidePlan).where(WorkGuidePlan.owner_id == user.id).order_by(WorkGuidePlan.updated_at.desc())).all()
    return {"items": [plan_payload(row, db, user) for row in rows]}


@router.post("/plans", status_code=201)
def create_plan(payload: PlanCreate, request: Request, idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_same_origin(request)
    if not idempotency_key or len(idempotency_key) > 80:
        raise HTTPException(400, "중복 저장 방지 키가 필요합니다. 다시 시도해 주세요.")
    template = db.get(WorkGuideTemplate, payload.template_id)
    if template is None or template.status != "approved":
        raise HTTPException(404, "사용할 수 있는 승인 가이드를 찾을 수 없습니다.")
    validate_inputs(template.input_schema, payload.inputs)
    key_hash = hashlib.sha256(idempotency_key.encode()).hexdigest()
    existing = db.scalar(select(WorkGuidePlan).where(WorkGuidePlan.owner_id == user.id, WorkGuidePlan.idempotency_key == key_hash))
    if existing:
        if existing.template_id != template.id or existing.inputs != payload.inputs:
            raise HTTPException(409, "같은 저장 요청 키에 다른 입력이 사용되었습니다. 다시 시도해 주세요.")
        return plan_payload(existing, db, user)
    snapshot = []
    for index, step in enumerate(template.steps):
        if not verified_source(db, step, user)["available"]:
            raise HTTPException(409, "근거 문서나 안내 문구를 다시 검수해야 합니다.")
        snapshot.append({**step, "id": str(index), "status": condition_status(step, payload.inputs)})
    item = WorkGuidePlan(owner_id=user.id, template_id=template.id, template_revision=template.revision,
                         title=payload.title.strip() if payload.title and payload.title.strip() else template.title,
                         inputs=payload.inputs, steps=snapshot, status=progress_status(snapshot), idempotency_key=key_hash)
    db.add(item)
    db.commit()
    db.refresh(item)
    return plan_payload(item, db, user)


@router.get("/plans/{plan_id}")
def get_plan(plan_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    item = db.scalar(select(WorkGuidePlan).where(WorkGuidePlan.id == plan_id, WorkGuidePlan.owner_id == user.id))
    if item is None:
        raise HTTPException(404, "내 업무 가이드를 찾을 수 없습니다.")
    return plan_payload(item, db, user)


@router.delete("/plans/{plan_id}", status_code=204)
def delete_plan(plan_id: uuid.UUID, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_same_origin(request)
    item = db.scalar(select(WorkGuidePlan).where(WorkGuidePlan.id == plan_id, WorkGuidePlan.owner_id == user.id))
    if item is None:
        raise HTTPException(404, "내 업무 가이드를 찾을 수 없습니다.")
    db.delete(item)
    db.commit()
    return None


@router.patch("/plans/{plan_id}/steps/{step_id}")
def update_plan_step(plan_id: uuid.UUID, step_id: str, payload: StepUpdate, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_same_origin(request)
    item = db.scalar(select(WorkGuidePlan).where(WorkGuidePlan.id == plan_id, WorkGuidePlan.owner_id == user.id))
    if item is None:
        raise HTTPException(404, "내 업무 가이드를 찾을 수 없습니다.")
    _latest, changed = revision_changes(item, db)
    for step in item.steps:
        if step["id"] == step_id:
            if step["id"] in changed:
                raise HTTPException(409, "개정된 단계입니다. 최신 가이드를 확인해 주세요.")
            if step["status"] in {"skipped", "needs_input"}:
                raise HTTPException(409, "현재 입력한 상황에서 진행할 수 없는 단계입니다.")
            if not verified_source(db, step, user)["available"]:
                raise HTTPException(409, "근거 문서 상태가 바뀌어 체크할 수 없습니다. 최신 가이드를 확인해 주세요.")
            step["status"] = payload.status
            item.steps = list(item.steps)
            item.status = progress_status(item.steps)
            item.updated_at = datetime.now(timezone.utc)
            db.commit()
            db.refresh(item)
            return plan_payload(item, db, user)
    raise HTTPException(404, "가이드 단계를 찾을 수 없습니다.")


@router.patch("/plans/{plan_id}/inputs")
def update_plan_inputs(plan_id: uuid.UUID, payload: PlanInputsUpdate, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_same_origin(request)
    item = db.scalar(select(WorkGuidePlan).where(WorkGuidePlan.id == plan_id, WorkGuidePlan.owner_id == user.id))
    if item is None:
        raise HTTPException(404, "내 업무 가이드를 찾을 수 없습니다.")
    template = db.get(WorkGuideTemplate, item.template_id)
    validate_inputs(template.input_schema, payload.inputs)
    updated = []
    for step in item.steps:
        next_status = condition_status(step, payload.inputs)
        previous_status = step["status"]
        condition = step.get("condition")
        condition_input_changed = any(item.inputs.get(field) != payload.inputs.get(field) for field in condition_fields(condition))
        if previous_status in {"done", "waiting"} and next_status == "todo" and not condition_input_changed:
            next_status = previous_status
        updated.append({**step, "status": next_status})
    item.inputs = payload.inputs
    item.steps = updated
    item.status = progress_status(updated)
    item.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(item)
    return plan_payload(item, db, user)


@router.get("/admin/templates")
def admin_list_templates(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_admin(user)
    rows = db.scalars(select(WorkGuideTemplate).order_by(WorkGuideTemplate.updated_at.desc())).all()
    return {"items": [template_payload(row, db, user, include_admin=True) for row in rows]}


@router.post("/admin/templates", status_code=201)
def create_template(payload: TemplateCreate, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_same_origin(request)
    require_admin(user)
    validate_template(payload)
    steps = []
    for step in payload.steps:
        chunk = db.get(DocumentChunk, step.source_chunk_id)
        doc = db.get(Document, chunk.document_id) if chunk else None
        if not doc or not document_in_force(doc) or doc.status != "completed" or doc.index_status != "ready":
            raise HTTPException(422, "단계마다 현재 게시·검색 가능한 문서 근거를 연결해야 합니다.")
        if not step_matches_chunk(step.model_dump(mode="json"), chunk):
            raise HTTPException(422, "단계 제목·설명·시점은 선택한 원문 문장의 표현을 그대로 사용해 주세요.")
        steps.append({**step.model_dump(mode="json"), "source_chunk_id": str(step.source_chunk_id)})
    item = WorkGuideTemplate(title=payload.title.strip(), description=payload.description.strip(), category=payload.category.strip(),
                             input_schema=[entry.model_dump() for entry in payload.input_schema], steps=steps, created_by=user.id)
    item.id = uuid.uuid4()
    item.family_id = item.id
    db.add(item)
    db.commit()
    db.refresh(item)
    return template_payload(item, db, user, include_admin=True)


@router.post("/admin/templates/{template_id}/versions", status_code=201)
def create_template_version(template_id: uuid.UUID, payload: TemplateCreate, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_same_origin(request)
    require_admin(user)
    parent = db.get(WorkGuideTemplate, template_id)
    if parent is None:
        raise HTTPException(404, "개정할 템플릿을 찾을 수 없습니다.")
    family = parent.family_id or parent.id
    latest = db.scalar(select(WorkGuideTemplate).where(WorkGuideTemplate.family_id == family).order_by(WorkGuideTemplate.revision.desc()))
    if latest.id != parent.id:
        raise HTTPException(409, "최신 버전에서 개정해 주세요.")
    validate_template(payload)
    steps = []
    for step in payload.steps:
        chunk = db.get(DocumentChunk, step.source_chunk_id)
        doc = db.get(Document, chunk.document_id) if chunk else None
        if not doc or not document_in_force(doc) or doc.status != "completed" or doc.index_status != "ready":
            raise HTTPException(422, "단계마다 현재 게시·검색 가능한 문서 근거를 연결해야 합니다.")
        if not step_matches_chunk(step.model_dump(mode="json"), chunk):
            raise HTTPException(422, "단계 제목·설명·시점은 선택한 원문 문장의 표현을 그대로 사용해 주세요.")
        steps.append(step.model_dump(mode="json"))
    item = WorkGuideTemplate(title=payload.title.strip(), description=payload.description.strip(), category=payload.category.strip(),
                             family_id=family, parent_template_id=parent.id, revision=parent.revision + 1,
                             input_schema=[entry.model_dump() for entry in payload.input_schema], steps=steps, created_by=user.id)
    db.add(item)
    db.commit()
    db.refresh(item)
    return template_payload(item, db, user, include_admin=True)


@router.post("/admin/templates/{template_id}/approve")
def approve_template(template_id: uuid.UUID, payload: TemplateApproval, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_same_origin(request)
    require_admin(user)
    item = db.get(WorkGuideTemplate, template_id)
    if item is None:
        raise HTTPException(404, "템플릿을 찾을 수 없습니다.")
    if item.status not in {"draft", "suspended"}:
        raise HTTPException(409, "초안 또는 중단 상태의 템플릿만 승인할 수 있습니다.")
    if not payload.source_scope_confirmed or not payload.effective_date_confirmed:
        raise HTTPException(422, "원문 적용 대상과 시행일을 직접 확인한 뒤 승인해 주세요.")
    for step in item.steps:
        if not verified_source(db, step, user)["available"]:
            raise HTTPException(409, "근거 문서 또는 단계 문구가 바뀌었습니다. 새 템플릿으로 다시 검수해 주세요.")
    family = item.family_id or item.id
    approved = db.scalars(select(WorkGuideTemplate).where(WorkGuideTemplate.family_id == family, WorkGuideTemplate.status == "approved")).all()
    if any(previous.revision > item.revision for previous in approved):
        raise HTTPException(409, "더 최신 버전이 이미 공개되었습니다.")
    for previous in approved:
        previous.status = "suspended"
    item.status = "approved"
    item.approved_by = user.id
    item.approved_at = datetime.now(timezone.utc)
    db.commit()
    return template_payload(item, db, user, include_admin=True)


@router.post("/admin/templates/{template_id}/suspend")
def suspend_template(template_id: uuid.UUID, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_same_origin(request)
    require_admin(user)
    item = db.get(WorkGuideTemplate, template_id)
    if item is None:
        raise HTTPException(404, "템플릿을 찾을 수 없습니다.")
    item.status = "suspended"
    db.commit()
    return {"id": str(item.id), "status": item.status}
