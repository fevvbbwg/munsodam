"""A restricted document must disappear at every employee read boundary."""

import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from server.app import admin_users, auth, document_requests, main, work_guides
from server.app.database import Base
from server.app.models import Document, DocumentChunk, User, UserDepartmentEvent


class DocumentAccessTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.storage = Path(self.temp.name)
        self.engine = create_engine(f"sqlite:///{self.storage / 'acl.sqlite'}", connect_args={"check_same_thread": False})
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(bind=self.engine, autoflush=False, expire_on_commit=False)
        self.admin = User(id=uuid.uuid4(), email="acl-admin@example.invalid", display_name="Admin", role="admin")
        self.hr = User(id=uuid.uuid4(), email="hr@example.invalid", display_name="HR", role="member", department="인사팀")
        self.it = User(id=uuid.uuid4(), email="it@example.invalid", display_name="IT", role="member", department="IT팀")
        with self.sessions.begin() as db:
            db.add_all([self.admin, self.hr, self.it])
        self.current_user = self.admin
        self.patches = [patch.object(main, "SessionLocal", self.sessions), patch.object(main, "engine", self.engine),
                        patch.object(work_guides, "SessionLocal", self.sessions), patch.object(document_requests, "SessionLocal", self.sessions),
                        patch.object(admin_users, "SessionLocal", self.sessions), patch.object(auth, "SessionLocal", self.sessions),
                        patch.object(main.settings, "storage_dir", self.storage)]
        for item in self.patches:
            item.start()
        main.app.dependency_overrides[auth.get_current_user] = lambda: self.current_user
        self.client = TestClient(main.app)

    def tearDown(self):
        self.client.close()
        main.app.dependency_overrides.clear()
        for item in reversed(self.patches):
            item.stop()
        self.engine.dispose()
        self.temp.cleanup()

    def add_document(self, title, text, *, scope="company", department=None):
        document_id = uuid.uuid4()
        path = self.storage / f"{document_id}.txt"
        path.write_text(text, encoding="utf-8")
        doc = Document(id=document_id, filename=f"{title}.txt", title=title, storage_path=str(path), file_type="txt",
                       status="completed", index_status="ready", sha256=uuid.uuid4().hex, owner_id=self.admin.id,
                       source_request_id=uuid.uuid4(), publication_status="published", access_scope=scope,
                       access_department=department,
                       chunks=[DocumentChunk(chunk_index=0, content=text, embedding=[0.01] * 768)])
        with self.sessions.begin() as db:
            db.add(doc)
        return doc.id, doc.chunks[0].id

    def test_member_cannot_read_restricted_document_through_library_search_chat_or_file(self):
        public_id, _ = self.add_document("전사 안내", "전 직원 공통 안내")
        secret_id, _ = self.add_document("급여 안내", "인사팀 급여 비밀 규정", scope="department", department="인사팀")
        self.current_user = self.it
        listed = self.client.get("/api/documents").json()
        self.assertEqual([row["id"] for row in listed], [str(public_id)])
        self.assertEqual(self.client.get(f"/api/documents/{secret_id}").status_code, 404)
        self.assertEqual(self.client.get(f"/api/documents/{secret_id}/file").status_code, 404)
        self.assertEqual(self.client.get(f"/api/documents/{secret_id}/outline").status_code, 404)
        self.assertEqual(self.client.get(f"/api/documents/{secret_id}/search?q=급여").status_code, 404)
        self.assertEqual(self.client.post("/api/search", json={"query": "급여 비밀", "mode": "keyword"}).json()["results"], [])
        self.assertEqual(self.client.post("/api/search", json={"query": "급여", "mode": "keyword", "document_id": str(secret_id)}).status_code, 404)
        self.assertEqual(self.client.post("/api/chat", json={"query": "급여는?", "document_id": str(secret_id)}).status_code, 404)
        self.current_user = self.hr
        self.assertEqual({row["id"] for row in self.client.get("/api/documents").json()}, {str(public_id), str(secret_id)})
        self.assertEqual(len(self.client.post("/api/search", json={"query": "급여 비밀", "mode": "keyword"}).json()["results"]), 1)
        self.assertEqual(self.client.get(f"/api/documents/{secret_id}/file").status_code, 200)

    def test_admin_changes_access_and_department_with_audit(self):
        document_id, _ = self.add_document("공개 규정", "인사팀 업무 규정")
        restricted = self.client.patch(f"/api/admin/documents/{document_id}/access", json={"access_scope": "department", "access_department": "인사팀"})
        self.assertEqual(restricted.status_code, 200, restricted.text)
        self.current_user = self.it
        self.assertEqual(self.client.get(f"/api/documents/{document_id}").status_code, 404)
        self.assertEqual(self.client.get("/api/admin/users").status_code, 403)
        self.assertEqual(self.client.patch(f"/api/admin/users/{self.it.id}/department", json={"department": "인사팀"}).status_code, 403)
        self.current_user = self.admin
        self.assertEqual(self.client.patch(f"/api/admin/documents/{document_id}/access", json={"access_scope": "company"}).status_code, 422)
        updated = self.client.patch(f"/api/admin/users/{self.it.id}/department", json={"department": "인사팀"})
        self.assertEqual(updated.status_code, 200, updated.text)
        with self.sessions() as db:
            self.assertEqual(db.scalar(select(UserDepartmentEvent).where(UserDepartmentEvent.target_id == self.it.id)).next_department, "인사팀")
            self.it = db.get(User, self.it.id)
        self.current_user = self.it
        self.assertEqual(self.client.get(f"/api/documents/{document_id}").status_code, 200)

    def test_restricted_evidence_is_not_exposed_by_work_guide(self):
        _document_id, chunk_id = self.add_document("인사 규정", "인사팀 직원은 급여 내역을 확인해야 합니다.", scope="department", department="인사팀")
        created = self.client.post("/api/work-guides/admin/templates", json={"title": "인사 확인", "steps": [{"title": "급여 내역을 확인해야 합니다", "source_chunk_id": str(chunk_id), "source_quote": "인사팀 직원은 급여 내역을 확인해야 합니다."}]}).json()
        self.client.post(f"/api/work-guides/admin/templates/{created['id']}/approve", json={"source_scope_confirmed": True, "effective_date_confirmed": True})
        self.current_user = self.it
        self.assertEqual(self.client.get("/api/work-guides/templates").json()["items"], [])
        self.assertEqual(self.client.post("/api/work-guides/plans", headers={"Idempotency-Key": uuid.uuid4().hex}, json={"template_id": created["id"]}).status_code, 409)
        self.current_user = self.hr
        self.assertEqual(len(self.client.get("/api/work-guides/templates").json()["items"]), 1)
        plan = self.client.post("/api/work-guides/plans", headers={"Idempotency-Key": uuid.uuid4().hex},
                                json={"template_id": created["id"]})
        self.assertEqual(plan.status_code, 201, plan.text)
        self.current_user = self.admin
        changed = self.client.patch(f"/api/admin/users/{self.hr.id}/department", json={"department": "IT팀"})
        self.assertEqual(changed.status_code, 200, changed.text)
        with self.sessions() as db:
            self.hr = db.get(User, self.hr.id)
        self.current_user = self.hr
        detail = self.client.get(f"/api/work-guides/plans/{plan.json()['id']}").json()
        self.assertFalse(detail["steps"][0]["source"]["available"])
        self.assertEqual(detail["steps"][0]["source_quote"], "")
        self.assertEqual(detail["steps"][0]["source_chunk_id"], "")
        self.assertNotIn("급여", str(detail))
        self.assertNotIn("급여", str(self.client.get("/api/work-guides/plans").json()))


if __name__ == "__main__":
    unittest.main()
