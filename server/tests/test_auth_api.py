import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from server.app import auth
from server.app import main as api
from server.app.database import Base
from server.app.models import AnswerFeedback, Document, User


class AuthApiIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.storage = self.root / "uploads"
        self.storage.mkdir()
        database_path = self.root / "auth.sqlite"
        self.engine = create_engine(
            f"sqlite:///{database_path}",
            connect_args={"check_same_thread": False},
        )
        Base.metadata.create_all(self.engine)
        self.session_factory = sessionmaker(bind=self.engine, autoflush=False, expire_on_commit=False)
        self.patched_values = [
            patch.object(api, "engine", self.engine),
            patch.object(api, "SessionLocal", self.session_factory),
            patch.object(auth, "SessionLocal", self.session_factory),
            patch.object(api.settings, "storage_dir", self.storage),
            patch.object(api, "initialize_database", lambda: None),
            patch.object(api.settings, "auth_cookie_secure", False),
            patch.object(api.settings, "app_origin", "http://127.0.0.1:5175"),
            patch.object(api.settings, "smtp_host", "smtp.example.invalid"),
            patch.object(api.settings, "smtp_from", "no-reply@example.invalid"),
        ]
        for patched in self.patched_values:
            patched.start()
        with api._auth_rate_lock:
            api._failed_login_attempts.clear()
            api._password_reset_attempts.clear()
        self.client = TestClient(api.app)
        self.email = f"auth-{uuid.uuid4()}@example.invalid"
        self.password = "local-test-password-123"

    def tearDown(self):
        self.client.close()
        for patched in reversed(self.patched_values):
            patched.stop()
        self.engine.dispose()
        self.temporary_directory.cleanup()

    def register(self):
        response = self.client.post("/api/auth/register", json={
            "display_name": "Test User",
            "email": self.email,
            "password": self.password,
        })
        self.assertEqual(response.status_code, 201, response.text)
        return response

    def test_email_inputs_reject_header_controls_and_invalid_shapes(self):
        for email in ("member\n@company.example", "member@@company.example", "member@localhost"):
            with self.subTest(email=repr(email)):
                registration = self.client.post("/api/auth/register", json={
                    "display_name": "Member", "email": email, "password": self.password,
                })
                self.assertEqual(registration.status_code, 422)
                reset = self.client.post("/api/auth/password-reset/request", json={"email": email})
                self.assertEqual(reset.status_code, 422)
        with self.session_factory() as session:
            self.assertEqual(session.query(User).count(), 0)

    def test_answer_feedback_requires_login_and_stores_a_scoped_rating(self):
        payload = {
            "question": "출장 승인자는 누구인가요?",
            "answer_excerpt": "팀장 승인을 받아야 합니다.",
            "source_chunk_ids": [str(uuid.uuid4())],
            "rating": "needs_work",
            "issue": "wrong_source",
        }
        self.assertEqual(self.client.post("/api/answer-feedback", json=payload).status_code, 401)
        self.register()
        self.assertEqual(self.client.post(
            "/api/answer-feedback", json={**payload, "issue": None},
        ).status_code, 422)
        self.assertEqual(self.client.post(
            "/api/answer-feedback", json={**payload, "question": "   "},
        ).status_code, 422)
        response = self.client.post("/api/answer-feedback", json=payload)
        self.assertEqual(response.status_code, 201, response.text)
        feedback_id = response.json()["id"]
        listed = self.client.get("/api/answer-feedback")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual([item["id"] for item in listed.json()["items"]], [feedback_id])
        with TestClient(api.app) as other_client:
            other_client.post("/api/auth/register", json={
                "display_name": "Other User", "email": f"other-{uuid.uuid4()}@example.invalid",
                "password": self.password,
            })
            self.assertEqual(other_client.get("/api/answer-feedback").json()["items"], [])
            self.assertEqual(other_client.delete(f"/api/answer-feedback/{feedback_id}").status_code, 404)
        with self.session_factory() as session:
            rows = session.query(AnswerFeedback).all()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0].question, payload["question"])
            self.assertEqual(rows[0].issue, "wrong_source")
            self.assertEqual(rows[0].source_chunk_ids, payload["source_chunk_ids"])
        self.assertEqual(self.client.delete(f"/api/answer-feedback/{feedback_id}").status_code, 204)
        self.assertEqual(self.client.get("/api/answer-feedback").json()["items"], [])

    def test_admin_can_review_reported_answer_and_member_cannot(self):
        self.register()
        with self.session_factory.begin() as session:
            member = session.query(User).filter(User.email == self.email).one()
            member.role = "member"
            admin = User(email="feedback-admin@example.invalid", display_name="Reviewer", role="admin")
            session.add(admin)
        response = self.client.post("/api/answer-feedback", json={
            "question": "출장비는 얼마인가요?", "answer_excerpt": "10만원입니다.",
            "rating": "needs_work", "issue": "incomplete",
        })
        feedback_id = response.json()["id"]
        self.assertEqual(self.client.get("/api/admin/answer-feedback").status_code, 403)
        api.app.dependency_overrides[auth.get_current_user] = lambda: admin
        try:
            queue = self.client.get("/api/admin/answer-feedback")
            self.assertEqual(queue.status_code, 200)
            self.assertEqual(queue.json()[0]["id"], feedback_id)
            resolved = self.client.post(f"/api/admin/answer-feedback/{feedback_id}/resolve", json={
                "status": "resolved", "note": "원문 확인 후 답변 규칙을 수정했습니다.",
            })
            self.assertEqual(resolved.status_code, 200, resolved.text)
            self.assertEqual(resolved.json()["status"], "resolved")
        finally:
            api.app.dependency_overrides.pop(auth.get_current_user, None)
        self.assertEqual(self.client.get("/api/answer-feedback").json()["items"][0]["status"], "resolved")

    def test_answer_feedback_history_can_reach_older_records(self):
        self.register()
        with self.session_factory() as session:
            user = session.query(User).filter(User.email == self.email).one()
            for index in range(25):
                session.add(AnswerFeedback(
                    user_id=user.id, question=f"질문 {index}", answer_excerpt="답변",
                    rating="helpful", source_chunk_ids=[],
                ))
            session.commit()
        first = self.client.get("/api/answer-feedback").json()
        second = self.client.get("/api/answer-feedback?offset=20").json()
        self.assertEqual((len(first["items"]), first["has_more"]), (20, True))
        self.assertEqual((len(second["items"]), second["has_more"]), (5, False))
        self.assertTrue({item["id"] for item in first["items"]}.isdisjoint(
            {item["id"] for item in second["items"]},
        ))

    def test_answer_feedback_limits_repeated_submissions(self):
        self.register()
        with self.session_factory() as session:
            user = session.query(User).filter(User.email == self.email).one()
            for index in range(60):
                session.add(AnswerFeedback(
                    user_id=user.id, question=f"질문 {index}", answer_excerpt="답변",
                    rating="helpful", source_chunk_ids=[],
                ))
            session.commit()
        response = self.client.post("/api/answer-feedback", json={
            "question": "새 질문", "answer_excerpt": "새 답변", "rating": "helpful",
        })
        self.assertEqual(response.status_code, 429, response.text)

    def test_register_login_me_and_logout_round_trip(self):
        registered = self.register()
        self.assertEqual(registered.json()["email"], self.email)
        self.assertEqual(registered.json()["auth_method"], "email")
        session_cookie = self.client.cookies.get(auth.SESSION_COOKIE)
        self.assertTrue(session_cookie)

        current = self.client.get("/api/auth/me")
        self.assertEqual(current.status_code, 200)
        self.assertEqual(current.json()["id"], registered.json()["id"])

        rejected = self.client.post("/api/auth/login", json={
            "email": self.email,
            "password": "wrong-password-123",
        })
        self.assertEqual(rejected.status_code, 401)

        logged_out = self.client.post("/api/auth/logout")
        self.assertEqual(logged_out.status_code, 204)
        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)

        logged_in = self.client.post("/api/auth/login", json={
            "email": self.email.upper(),
            "password": self.password,
        })
        self.assertEqual(logged_in.status_code, 200, logged_in.text)
        self.assertEqual(logged_in.json()["id"], registered.json()["id"])
        self.assertNotEqual(self.client.cookies.get(auth.SESSION_COOKIE), session_cookie)

    def test_duplicate_email_is_rejected_case_insensitively(self):
        self.register()
        duplicate = self.client.post("/api/auth/register", json={
            "display_name": "Another User",
            "email": self.email.upper(),
            "password": self.password,
        })
        self.assertEqual(duplicate.status_code, 409)
        self.assertEqual(self.client.get("/api/auth/me").status_code, 200)

    def test_first_account_claims_existing_documents_and_keeps_them_private(self):
        with self.session_factory() as db:
            legacy_document = Document(
                filename="existing-policy.txt",
                storage_path=str(self.storage / "existing-policy.txt"),
                file_type="txt",
                status="completed",
                index_status="ready",
                sha256="a" * 64,
            )
            db.add(legacy_document)
            db.commit()
            document_id = str(legacy_document.id)

        self.register()
        first_account_documents = self.client.get("/api/documents")
        self.assertEqual(first_account_documents.status_code, 200, first_account_documents.text)
        self.assertEqual(first_account_documents.json(), [])
        with self.session_factory() as db:
            claimed = db.get(Document, uuid.UUID(document_id))
            self.assertEqual(str(claimed.owner_id), self.client.get("/api/auth/me").json()["id"])
            self.assertEqual(claimed.publication_status, "legacy_review")

        second_account = self.client.post("/api/auth/register", json={
            "display_name": "Another User",
            "email": f"second-{uuid.uuid4()}@example.invalid",
            "password": self.password,
        })
        self.assertEqual(second_account.status_code, 201, second_account.text)
        self.assertEqual(self.client.get("/api/documents").json(), [])

    def test_recovery_code_finds_id_and_resets_password_once(self):
        self.register()
        issued = self.client.post("/api/auth/recovery-code")
        self.assertEqual(issued.status_code, 200, issued.text)
        code = issued.json()["recovery_code"]

        self.client.post("/api/auth/logout")
        found = self.client.post("/api/auth/id-recovery", json={"recovery_code": code})
        self.assertEqual(found.status_code, 200, found.text)
        self.assertEqual(found.json()["email"], self.email)

        new_password = "local-new-password-456"
        reset = self.client.post("/api/auth/password-reset/recovery", json={
            "email": self.email,
            "recovery_code": code,
            "new_password": new_password,
        })
        self.assertEqual(reset.status_code, 200, reset.text)
        self.assertEqual(self.client.post("/api/auth/id-recovery", json={"recovery_code": code}).status_code, 400)
        self.assertEqual(self.client.post("/api/auth/login", json={
            "email": self.email,
            "password": self.password,
        }).status_code, 401)
        self.assertEqual(self.client.post("/api/auth/login", json={
            "email": self.email,
            "password": new_password,
        }).status_code, 200)

    def test_email_reset_link_is_single_use_and_revokes_sessions(self):
        self.register()
        sent_messages = []
        with patch.object(api, "smtp_send_password_reset", side_effect=lambda recipient, link: sent_messages.append((recipient, link))):
            requested = self.client.post("/api/auth/password-reset/request", json={"email": self.email})
        self.assertEqual(requested.status_code, 202, requested.text)
        self.assertEqual(len(sent_messages), 1)
        self.assertEqual(sent_messages[0][0], self.email)
        self.assertIn("http://127.0.0.1:5175/reset-password?token=", sent_messages[0][1])

        token = sent_messages[0][1].split("token=", 1)[1]
        changed = self.client.post("/api/auth/password-reset/confirm", json={
            "token": token,
            "password": "local-email-reset-789",
        })
        self.assertEqual(changed.status_code, 200, changed.text)
        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)
        replay = self.client.post("/api/auth/password-reset/confirm", json={
            "token": token,
            "password": "local-email-reset-789",
        })
        self.assertEqual(replay.status_code, 400)
        logged_in = self.client.post("/api/auth/login", json={
            "email": self.email,
            "password": "local-email-reset-789",
        })
        self.assertEqual(logged_in.status_code, 200, logged_in.text)

    def test_kakao_login_returns_to_same_origin_document_path_after_callback(self):
        return_path = "/documents/123?view=content#chunk-7"
        redirect_uri = "http://127.0.0.1:5175/api/auth/kakao/callback"
        with patch.object(api.settings, "kakao_client_id", "local-test-kakao-key"), \
                patch.object(api.settings, "kakao_client_secret", "local-test-kakao-secret"), \
                patch.object(api.settings, "kakao_redirect_uri", redirect_uri):
            started = self.client.get("/api/auth/kakao", params={"next": return_path}, follow_redirects=False)
            self.assertEqual(started.status_code, 307)
            oauth_query = parse_qs(urlsplit(started.headers["location"]).query)
            state = oauth_query["state"][0]
            self.assertEqual(oauth_query["redirect_uri"], [redirect_uri])
            self.assertEqual(self.client.cookies.get("munsodam_oauth_return").strip('"'), return_path)

            token_response = Mock()
            token_response.json.return_value = {"access_token": "local-test-access-token"}
            profile_response = Mock()
            profile_response.json.return_value = {
                "id": 938475,
                "kakao_account": {
                    "is_email_verified": True,
                    "email": "kakao-user@example.invalid",
                    "profile": {"nickname": "Kakao User"},
                },
            }
            with patch.object(api.httpx, "post", return_value=token_response) as token_request, \
                    patch.object(api.httpx, "get", return_value=profile_response):
                callback = self.client.get(
                    "/api/auth/kakao/callback",
                    params={"code": "local-test-code", "state": state},
                    follow_redirects=False,
                )

        self.assertEqual(callback.status_code, 303)
        self.assertEqual(callback.headers["location"], return_path)
        self.assertIn("munsodam_session", callback.headers.get("set-cookie", ""))
        token_request.assert_called_once()
        self.assertEqual(token_request.call_args.kwargs["data"]["redirect_uri"], redirect_uri)
        self.assertEqual(self.client.get("/api/auth/me").json()["auth_method"], "kakao")

    def test_kakao_login_rejects_external_return_targets(self):
        with patch.object(api.settings, "kakao_client_id", "local-test-kakao-key"):
            response = self.client.get(
                "/api/auth/kakao",
                params={"next": "https://attacker.invalid/collect"},
                follow_redirects=False,
            )
        self.assertEqual(response.status_code, 307)
        self.assertEqual(self.client.cookies.get("munsodam_oauth_return").strip('"'), "/")

    def test_kakao_callback_does_not_reactivate_disabled_email_account(self):
        self.register()
        with self.session_factory() as db:
            account = db.query(User).filter(User.email == self.email).one()
            account.is_active = False
            db.commit()

        with patch.object(api.settings, "kakao_client_id", "local-test-kakao-key"):
            started = self.client.get("/api/auth/kakao", follow_redirects=False)
            state = parse_qs(urlsplit(started.headers["location"]).query)["state"][0]
            token_response = Mock()
            token_response.json.return_value = {"access_token": "local-test-token"}
            profile_response = Mock()
            profile_response.json.return_value = {"id": 444222, "kakao_account": {
                "is_email_verified": True, "email": self.email,
            }}
            with patch.object(api.httpx, "post", return_value=token_response), \
                    patch.object(api.httpx, "get", return_value=profile_response):
                callback = self.client.get("/api/auth/kakao/callback", params={
                    "code": "local-test-code", "state": state,
                }, follow_redirects=False)

        self.assertEqual(callback.status_code, 403)
        with self.session_factory() as db:
            account = db.query(User).filter(User.email == self.email).one()
            self.assertIsNone(account.kakao_id)

    def test_kakao_callback_bounds_profile_and_rejects_invalid_email(self):
        with patch.object(api.settings, "kakao_client_id", "local-test-kakao-key"):
            started = self.client.get("/api/auth/kakao", follow_redirects=False)
            state = parse_qs(urlsplit(started.headers["location"]).query)["state"][0]
            token_response = Mock()
            token_response.json.return_value = {"access_token": "local-test-token"}
            profile_response = Mock()
            profile_response.json.return_value = {"id": 444333, "kakao_account": {
                "is_email_verified": True, "email": "unsafe\n@example.invalid",
                "profile": {"nickname": "N" * 120},
            }}
            with patch.object(api.httpx, "post", return_value=token_response), \
                    patch.object(api.httpx, "get", return_value=profile_response):
                callback = self.client.get("/api/auth/kakao/callback", params={
                    "code": "local-test-code", "state": state,
                }, follow_redirects=False)

        self.assertEqual(callback.status_code, 303)
        with self.session_factory() as db:
            account = db.query(User).filter(User.kakao_id == "444333").one()
            self.assertIsNone(account.email)
            self.assertEqual(len(account.display_name), 80)


if __name__ == "__main__":
    unittest.main()
