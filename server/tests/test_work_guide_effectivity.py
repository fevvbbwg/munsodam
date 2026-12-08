import tempfile
import unittest
import uuid
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from server.app import auth, document_requests, main, work_guides
from server.app.database import Base
from server.app.document_effectivity import policy_today
from server.app.models import Document, DocumentChunk, User


class GuideEffectivityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.engine = create_engine(f"sqlite:///{Path(self.temp.name) / 'guide.sqlite'}", connect_args={"check_same_thread": False})
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(bind=self.engine, autoflush=False, expire_on_commit=False)
        self.admin = User(id=uuid.uuid4(), email="guide-admin@example.invalid", display_name="Admin", role="admin")
        with self.sessions.begin() as db:
            db.add(self.admin)
        self.patches = [
            patch.object(main, "SessionLocal", self.sessions),
            patch.object(main, "engine", self.engine),
            patch.object(work_guides, "SessionLocal", self.sessions),
            patch.object(document_requests, "SessionLocal", self.sessions),
            patch.object(auth, "SessionLocal", self.sessions),
        ]
        for item in self.patches:
            item.start()
        main.app.dependency_overrides[auth.get_current_user] = lambda: self.admin
        self.client = TestClient(main.app)

    def tearDown(self):
        self.client.close()
        main.app.dependency_overrides.clear()
        for item in reversed(self.patches):
            item.stop()
        self.engine.dispose()
        self.temp.cleanup()

    def document(self, effective_date):
        doc = Document(filename="travel.txt", storage_path="unused", file_type="txt", status="completed",
                       index_status="ready", sha256=uuid.uuid4().hex, owner_id=self.admin.id,
                       publication_status="published", effective_date=effective_date,
                       chunks=[DocumentChunk(chunk_index=0, content="출장자는 예약 전에 직속 관리자의 승인을 받아야 합니다.")])
        with self.sessions.begin() as db:
            db.add(doc)
        return doc.id, doc.chunks[0].id

    def approve(self, template_id):
        return self.client.post(f"/api/work-guides/admin/templates/{template_id}/approve", json={"source_scope_confirmed": True, "effective_date_confirmed": True})

    def test_future_document_is_not_searchable_or_usable_as_guide_evidence(self):
        document_id, chunk_id = self.document((policy_today() + timedelta(days=2)).isoformat())
        self.assertEqual(self.client.get("/api/documents").json(), [])
        self.assertEqual(self.client.get(f"/api/documents/{document_id}").status_code, 404)
        self.assertEqual(self.client.post("/api/search", json={"query": "출장자", "mode": "keyword"}).json()["results"], [])
        response = self.client.post("/api/work-guides/admin/templates", json={
            "title": "출장 준비", "steps": [{"title": "직속 관리자의 승인을 받아야 합니다", "source_chunk_id": str(chunk_id),
                                       "source_quote": "출장자는 예약 전에 직속 관리자의 승인을 받아야 합니다."}],
        })
        self.assertEqual(response.status_code, 422)

    def test_guide_claim_must_be_verbatim_in_document_quote(self):
        _document_id, chunk_id = self.document(policy_today().isoformat())
        base = {"title": "출장 준비", "steps": [{"title": "직속 관리자의 승인을 받아야 합니다",
               "source_chunk_id": str(chunk_id), "source_quote": "출장자는 예약 전에 직속 관리자의 승인을 받아야 합니다."}]}
        invalid = {**base, "steps": [{**base["steps"][0], "title": "승인 없이 예약해도 됩니다"}]}
        self.assertEqual(self.client.post("/api/work-guides/admin/templates", json=invalid).status_code, 422)
        created = self.client.post("/api/work-guides/admin/templates", json=base)
        self.assertEqual(created.status_code, 201, created.text)
        self.assertEqual(self.client.get("/api/work-guides/templates").json()["items"], [])
        template_id = created.json()["id"]
        self.assertEqual(self.client.post(f"/api/work-guides/admin/templates/{template_id}/approve", json={"source_scope_confirmed": False, "effective_date_confirmed": True}).status_code, 422)
        approved = self.approve(template_id)
        self.assertEqual(approved.status_code, 200, approved.text)
        items = self.client.get("/api/work-guides/templates").json()["items"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["steps"][0]["source"]["excerpt"], base["steps"][0]["source_quote"])

    def test_choice_controls_steps_and_inputs_can_be_rechecked(self):
        _document_id, chunk_id = self.document(policy_today().isoformat())
        with self.sessions.begin() as db:
            chunk = db.get(DocumentChunk, chunk_id)
            chunk.content = "출장자는 예약 전에 직속 관리자의 승인을 받아야 합니다. 해외 출장자는 여권을 확인해야 합니다."
        payload = {"title": "출장 준비", "input_schema": [{"key": "destination", "label": "출장 유형", "kind": "choice", "choices": ["국내", "해외"]}],
                   "steps": [{"title": "직속 관리자의 승인을 받아야 합니다", "source_chunk_id": str(chunk_id), "source_quote": "출장자는 예약 전에 직속 관리자의 승인을 받아야 합니다."},
                             {"title": "여권을 확인해야 합니다", "source_chunk_id": str(chunk_id), "source_quote": "해외 출장자는 여권을 확인해야 합니다.", "condition": {"field": "destination", "equals": "해외"}}]}
        invalid = {**payload, "steps": [{**payload["steps"][1], "condition": {"field": "destination", "equals": "국내"}}]}
        self.assertEqual(self.client.post("/api/work-guides/admin/templates", json=invalid).status_code, 422)
        template = self.client.post("/api/work-guides/admin/templates", json=payload).json()
        self.assertEqual(self.approve(template['id']).status_code, 200)
        plan_response = self.client.post("/api/work-guides/plans", headers={"Idempotency-Key": uuid.uuid4().hex}, json={"template_id": template["id"], "inputs": {"destination": "국내"}})
        self.assertEqual(plan_response.status_code, 201, plan_response.text)
        plan = plan_response.json()
        self.assertEqual([step["status"] for step in plan["steps"]], ["todo", "skipped"])
        self.assertEqual(self.client.patch(f"/api/work-guides/plans/{plan['id']}/steps/1", json={"status": "done"}).status_code, 409)
        changed = self.client.patch(f"/api/work-guides/plans/{plan['id']}/inputs", json={"inputs": {"destination": "해외"}})
        self.assertEqual(changed.status_code, 200, changed.text)
        self.assertEqual([step["status"] for step in changed.json()["steps"]], ["todo", "todo"])
        self.client.patch(f"/api/work-guides/plans/{plan['id']}/steps/1", json={"status": "done"})
        self.client.patch(f"/api/work-guides/plans/{plan['id']}/inputs", json={"inputs": {"destination": "국내"}})
        again = self.client.patch(f"/api/work-guides/plans/{plan['id']}/inputs", json={"inputs": {"destination": "해외"}})
        self.assertEqual(again.json()["steps"][1]["status"], "todo")

    def test_revision_only_locks_changed_step_in_existing_plan(self):
        _document_id, chunk_id = self.document(policy_today().isoformat())
        with self.sessions.begin() as db:
            chunk = db.get(DocumentChunk, chunk_id)
            chunk.content = "출장자는 예약 전에 직속 관리자의 승인을 받아야 합니다. 출장자는 귀국 후 영수증을 제출해야 합니다. 출장자는 귀국 후 영수증과 보고서를 제출해야 합니다."
        base = {"title": "출장 준비", "steps": [{"title": "직속 관리자의 승인을 받아야 합니다", "source_chunk_id": str(chunk_id), "source_quote": "출장자는 예약 전에 직속 관리자의 승인을 받아야 합니다."},
                                                   {"title": "영수증을 제출해야 합니다", "source_chunk_id": str(chunk_id), "source_quote": "출장자는 귀국 후 영수증을 제출해야 합니다."}]}
        first = self.client.post("/api/work-guides/admin/templates", json=base).json()
        self.approve(first['id'])
        plan = self.client.post("/api/work-guides/plans", headers={"Idempotency-Key": uuid.uuid4().hex}, json={"template_id": first["id"]}).json()
        revised = {**base, "steps": [base["steps"][0], {"title": "영수증과 보고서를 제출해야 합니다", "source_chunk_id": str(chunk_id), "source_quote": "출장자는 귀국 후 영수증과 보고서를 제출해야 합니다."}]}
        second_response = self.client.post(f"/api/work-guides/admin/templates/{first['id']}/versions", json=revised)
        self.assertEqual(second_response.status_code, 201, second_response.text)
        second = second_response.json()
        self.assertEqual(second["revision"], 2)
        self.assertEqual(self.approve(second['id']).status_code, 200)
        updated = self.client.get(f"/api/work-guides/plans/{plan['id']}").json()
        self.assertEqual([step["needs_review"] for step in updated["steps"]], [False, True])
        self.assertEqual(updated["latest_template_id"], second["id"])
        self.assertEqual(self.client.patch(f"/api/work-guides/plans/{plan['id']}/steps/0", json={"status": "done"}).status_code, 200)
        self.assertEqual(self.client.patch(f"/api/work-guides/plans/{plan['id']}/steps/1", json={"status": "done"}).status_code, 409)
        self.assertEqual([item["id"] for item in self.client.get("/api/work-guides/templates").json()["items"]], [second["id"]])

    def test_date_condition_requires_a_cited_threshold_and_changes_by_date(self):
        _document_id, chunk_id = self.document(policy_today().isoformat())
        with self.sessions.begin() as db:
            db.get(DocumentChunk, chunk_id).content = "2026년 12월 1일 이후 출발자는 새 양식으로 신청해야 합니다."
        payload = {"title": "출장 양식", "input_schema": [{"key": "departure", "label": "출발일", "kind": "date"}],
                   "steps": [{"title": "새 양식으로 신청해야 합니다", "source_chunk_id": str(chunk_id),
                              "source_quote": "2026년 12월 1일 이후 출발자는 새 양식으로 신청해야 합니다.",
                              "condition": {"field": "departure", "operator": "on_or_after", "value": "2026-12-01"}}]}
        invalid = {**payload, "steps": [{**payload["steps"][0], "condition": {"field": "departure", "operator": "on_or_after", "value": "2026-11-01"}}]}
        self.assertEqual(self.client.post("/api/work-guides/admin/templates", json=invalid).status_code, 422)
        template = self.client.post("/api/work-guides/admin/templates", json=payload).json()
        self.assertEqual(self.approve(template['id']).status_code, 200)
        before = self.client.post("/api/work-guides/plans", headers={"Idempotency-Key": uuid.uuid4().hex}, json={"template_id": template["id"], "inputs": {"departure": "2026-11-30"}})
        after = self.client.post("/api/work-guides/plans", headers={"Idempotency-Key": uuid.uuid4().hex}, json={"template_id": template["id"], "inputs": {"departure": "2026-12-01"}})
        self.assertEqual(before.json()["steps"][0]["status"], "skipped")
        self.assertEqual(after.json()["steps"][0]["status"], "todo")

    def test_suspended_template_freezes_existing_plan_without_replacement(self):
        _document_id, chunk_id = self.document(policy_today().isoformat())
        template = self.client.post("/api/work-guides/admin/templates", json={"title": "출장 준비", "steps": [{"title": "직속 관리자의 승인을 받아야 합니다", "source_chunk_id": str(chunk_id), "source_quote": "출장자는 예약 전에 직속 관리자의 승인을 받아야 합니다."}]}).json()
        self.approve(template['id'])
        plan = self.client.post("/api/work-guides/plans", headers={"Idempotency-Key": uuid.uuid4().hex}, json={"template_id": template["id"]}).json()
        self.client.post(f"/api/work-guides/admin/templates/{template['id']}/suspend")
        self.assertTrue(self.client.get(f"/api/work-guides/plans/{plan['id']}").json()["steps"][0]["needs_review"])
        self.assertEqual(self.client.patch(f"/api/work-guides/plans/{plan['id']}/steps/0", json={"status": "done"}).status_code, 409)

    def test_bounded_compound_conditions_keep_unknown_distinct_from_false(self):
        _document_id, chunk_id = self.document(policy_today().isoformat())
        with self.sessions.begin() as db:
            db.get(DocumentChunk, chunk_id).content = "해외 출장자는 2026년 12월 1일 이후 출발하면 사전 승인을 받아야 합니다."
        atoms = [{"field": "destination", "equals": "해외"},
                 {"field": "departure", "operator": "on_or_after", "value": "2026-12-01"}]
        base = {"title": "출장 승인", "input_schema": [
            {"key": "destination", "label": "출장 유형", "kind": "choice", "choices": ["국내", "해외"]},
            {"key": "departure", "label": "출발일", "kind": "date"}],
            "steps": [{"title": "사전 승인을 받아야 합니다", "source_chunk_id": str(chunk_id),
                       "source_quote": "해외 출장자는 2026년 12월 1일 이후 출발하면 사전 승인을 받아야 합니다.",
                       "condition": {"all": atoms}}]}
        nested = {**base, "steps": [{**base["steps"][0], "condition": {"all": [{"any": atoms}, atoms[1]]}}]}
        self.assertEqual(self.client.post("/api/work-guides/admin/templates", json=nested).status_code, 422)
        missing_evidence = {**base, "steps": [{**base["steps"][0], "source_quote": "2026년 12월 1일 이후 출발하면 사전 승인을 받아야 합니다."}]}
        self.assertEqual(self.client.post("/api/work-guides/admin/templates", json=missing_evidence).status_code, 422)
        created = self.client.post("/api/work-guides/admin/templates", json=base)
        self.assertEqual(created.status_code, 201, created.text)
        self.approve(created.json()["id"])
        scenarios = [({"destination": "해외"}, "needs_input"),
                     ({"destination": "국내"}, "skipped"),
                     ({"destination": "해외", "departure": "2026-12-01"}, "todo")]
        for inputs, expected in scenarios:
            with self.subTest(inputs=inputs):
                response = self.client.post("/api/work-guides/plans", headers={"Idempotency-Key": uuid.uuid4().hex},
                                            json={"template_id": created.json()["id"], "inputs": inputs})
                self.assertEqual(response.json()["steps"][0]["status"], expected)
        or_step = {"condition": {"any": atoms}}
        self.assertEqual(work_guides.condition_status(or_step, {"destination": "해외"}), "todo")
        self.assertEqual(work_guides.condition_status(or_step, {"destination": "국내"}), "needs_input")

    def test_added_step_marks_old_plan_for_refresh(self):
        _document_id, chunk_id = self.document(policy_today().isoformat())
        with self.sessions.begin() as db:
            db.get(DocumentChunk, chunk_id).content += " 출장자는 귀국 후 영수증을 제출해야 합니다."
        first_step = {"title": "직속 관리자의 승인을 받아야 합니다", "source_chunk_id": str(chunk_id), "source_quote": "출장자는 예약 전에 직속 관리자의 승인을 받아야 합니다."}
        first = self.client.post("/api/work-guides/admin/templates", json={"title": "출장 준비", "steps": [first_step]}).json()
        self.approve(first["id"])
        plan = self.client.post("/api/work-guides/plans", headers={"Idempotency-Key": uuid.uuid4().hex}, json={"template_id": first["id"]}).json()
        second = self.client.post(f"/api/work-guides/admin/templates/{first['id']}/versions", json={"title": "출장 준비", "steps": [first_step, {"title": "영수증을 제출해야 합니다", "source_chunk_id": str(chunk_id), "source_quote": "출장자는 귀국 후 영수증을 제출해야 합니다."}]}).json()
        self.approve(second["id"])
        old_plan = self.client.get(f"/api/work-guides/plans/{plan['id']}").json()
        self.assertTrue(old_plan["stale"])
        self.assertTrue(old_plan["new_steps_added"])
        self.assertFalse(old_plan["steps"][0]["needs_review"])


if __name__ == "__main__":
    unittest.main()
