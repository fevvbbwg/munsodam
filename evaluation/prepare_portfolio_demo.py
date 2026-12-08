"""Seed an isolated, synthetic portfolio story without touching the local library."""

import json
import os
import secrets
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "outputs" / "portfolio-demo"
FIXTURES = ROOT / "evaluation" / "change-impact-demo"


def expect(response, status: int):
    if response.status_code != status:
        raise RuntimeError(f"{response.request.method} {response.request.url.path}: {response.status_code} {response.text[:300]}")
    return response.json()


def main() -> None:
    manifest = DEMO / "manifest.json"
    if manifest.exists():
        print(f"Demo data already exists: {manifest}")
        return
    if (DEMO / "demo.sqlite3").exists():
        raise SystemExit(f"Incomplete demo data found at {DEMO}. Inspect it before trying again.")
    DEMO.mkdir(parents=True, exist_ok=True)
    os.environ["APP_ENV"] = "development"
    os.environ["DATABASE_URL"] = f"sqlite:///{(DEMO / 'demo.sqlite3').as_posix()}"
    os.environ["STORAGE_DIR"] = str(DEMO / "uploads")
    os.environ["APP_ORIGIN"] = "http://localhost:5181"
    os.environ["OLLAMA_BASE_URL"] = "http://127.0.0.1:11434"
    os.environ["OLLAMA_CHAT_MODEL"] = "qwen3:4b-instruct"
    os.environ["OLLAMA_EMBEDDING_MODEL"] = "embeddinggemma"

    from fastapi.testclient import TestClient
    from sqlalchemy import select
    from server.app.auth import password_hash
    from server.app.database import SessionLocal
    from server.app.main import app
    from server.app.models import DocumentChunk, User

    password = secrets.token_urlsafe(18)
    admin_email = "demo-admin@example.invalid"
    member_email = "demo-member@example.invalid"
    origin = {"Origin": "http://localhost:5181"}
    with TestClient(app, headers=origin) as admin, TestClient(app, headers=origin) as member:
        expect(admin.post("/api/auth/register", json={
            "email": admin_email, "password": password, "display_name": "시연 관리자",
        }), 201)
        with SessionLocal.begin() as db:
            db.add(User(id=uuid.uuid4(), email=member_email, display_name="시연 직원",
                        password_hash=password_hash(password), role="member"))
        expect(member.post("/api/auth/login", json={"email": member_email, "password": password}), 200)

        first = expect(member.post("/api/document-requests", data={
            "title": "출장비 규정 · 현재 버전", "reason": "가상 시연 자료의 현재 규정",
            "suggested_category": "출장·경비", "suggested_subcategory": "비용 정산",
        }, files={"file": ("travel-policy-v1.txt", (FIXTURES / "travel-policy-v1.txt").read_bytes(), "text/plain")}), 201)
        published = expect(admin.post(f"/api/admin/document-requests/{first['id']}/publish", json={
            "version": first["version"], "title": first["title"],
            "category": "출장·경비", "subcategory": "비용 정산",
        }), 200)
        old_id = published["published_document_id"]
        with SessionLocal.begin() as db:
            clause = db.scalar(select(DocumentChunk).where(DocumentChunk.document_id == uuid.UUID(old_id),
                                                           DocumentChunk.content.contains("7일")))
            if clause is None:
                raise RuntimeError("The published demo document has no settlement clause.")
            clause_id = str(clause.id)
            quote = next(line for line in clause.content.splitlines() if "7일" in line)
        guide = expect(admin.post("/api/work-guides/admin/templates", json={
            "title": "국내 출장 정산", "description": "가상 시연용 절차", "category": "출장·경비",
            "steps": [{"title": "정산을 신청합니다.", "timing": "출장 종료 후 7일 이내",
                       "source_chunk_id": clause_id, "source_quote": quote}],
        }), 201)
        expect(admin.post(f"/api/work-guides/admin/templates/{guide['id']}/approve", json={
            "source_scope_confirmed": True, "effective_date_confirmed": True,
        }), 200)
        templates = expect(member.get("/api/work-guides/templates"), 200)
        if [item["id"] for item in templates["items"]] != [guide["id"]]:
            raise RuntimeError("The approved demo guide is not visible to the employee.")

        second = expect(member.post("/api/document-requests", data={
            "title": "출장비 규정 · 개정 요청", "reason": "숙박비 한도와 정산 기한이 바뀌어 기존 규정의 교체를 요청합니다.",
            "suggested_category": "출장·경비", "suggested_subcategory": "비용 정산",
        }, files={"file": ("travel-policy-v2.txt", (FIXTURES / "travel-policy-v2.txt").read_bytes(), "text/plain")}), 201)
        visible = expect(member.get("/api/documents"), 200)
        if [row["id"] for row in visible] != [old_id]:
            raise RuntimeError("The candidate revision appeared in the employee library before review.")
        if second["status"] != "submitted":
            raise RuntimeError("The candidate revision is not awaiting review.")

    manifest.write_text(json.dumps({"old_document_id": old_id, "request_id": second["id"],
                                    "guide_id": guide["id"]}, ensure_ascii=False, indent=2), encoding="utf-8")
    (DEMO / "credentials.txt").write_text(
        f"시연 관리자: {admin_email}\n시연 직원: {member_email}\n두 계정의 비밀번호: {password}\n"
        "가상 자료 전용 계정입니다. 이 파일은 Git에 포함되지 않습니다.\n", encoding="utf-8")
    print(f"Synthetic demo ready. Credentials: {DEMO / 'credentials.txt'}")


if __name__ == "__main__":
    main()
