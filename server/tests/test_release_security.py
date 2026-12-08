import unittest
import hashlib
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.parse import quote, unquote, urlsplit

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from server.app import auth, main as api
from server.app.auth import claim_legacy_documents
from server.app.config import Settings, default_database_url
from server.app.database import Base
from server.app.main import app, settings
from server.app.invites import create_invite
from server.app.models import AuditEvent, DocumentChunk, RegistrationInvite, User


class ReleaseSecurityTests(unittest.TestCase):
    def test_release_database_password_is_encoded_without_weakening_length_check(self):
        password = "long/secret+with@reserved:chars?"
        with patch.dict(os.environ, {"APP_ENV": "production", "POSTGRES_PASSWORD": password}, clear=False):
            database_url = default_database_url()
        self.assertEqual(unquote(urlsplit(database_url).password), password)
        self.assertIn("%2F", database_url)
        self.assertIn("%40", database_url)

        weak_encoded = quote("short/pass", safe="")
        good = dict(
            app_env="production", app_origin="https://docs.example.com",
            auth_cookie_secure=True, storage_dir=Path.cwd() / "secure" / "uploads",
            database_url=f"postgresql+psycopg://knowledge:{weak_encoded}@db:5432/knowledge",
        )
        with patch.multiple(Settings, **good), self.assertRaises(ValueError):
            Settings()

    def test_configuration_rejects_pathological_index_settings(self):
        for override in (
            {"chunk_chars": 0}, {"chunk_overlap": -1},
            {"chunk_chars": 10, "chunk_overlap": 10},
            {"max_cosine_distance": -0.1}, {"max_cosine_distance": 2.1},
        ):
            with self.subTest(override=override), patch.multiple(Settings, **override):
                with self.assertRaises(ValueError):
                    Settings()

    def test_operator_invite_rejects_invalid_email_before_database_access(self):
        for email in ("operator\n@example.invalid", "operator@@example.invalid", "operator@localhost"):
            with self.subTest(email=repr(email)), self.assertRaises(ValueError):
                create_invite(email)

    def test_login_failures_do_not_lock_every_account_behind_one_proxy(self):
        database = Mock()
        database.scalar.return_value = None
        app.dependency_overrides[api.get_db] = lambda: database
        client = TestClient(app)
        try:
            for _ in range(10):
                self.assertEqual(client.post("/api/auth/login", json={
                    "email": "rate-a@example.invalid", "password": "wrong-password",
                }).status_code, 401)
            self.assertEqual(client.post("/api/auth/login", json={
                "email": "rate-a@example.invalid", "password": "wrong-password",
            }).status_code, 429)
            self.assertEqual(client.post("/api/auth/login", json={
                "email": "rate-b@example.invalid", "password": "wrong-password",
            }).status_code, 401)
        finally:
            client.close()
            app.dependency_overrides.clear()
            api._failed_login_attempts.pop(api.auth_rate_key("rate-a@example.invalid"), None)
            api._failed_login_attempts.pop(api.auth_rate_key("rate-b@example.invalid"), None)

    def test_production_configuration_rejects_insecure_values(self):
        good = dict(
            app_env="production",
            app_origin="https://docs.example.com",
            auth_cookie_secure=True,
            database_url="postgresql+psycopg://knowledge:unique-long-password-0123456789@db:5432/knowledge",
            storage_dir=Path.cwd() / "secure" / "uploads",
        )
        with patch.multiple(Settings, **good):
            Settings()
        for override in (
            {"app_origin": "http://docs.example.com"},
            {"auth_cookie_secure": False},
            {"database_url": "postgresql+psycopg://knowledge:local-dev-only@db:5432/knowledge"},
            {"database_url": "postgresql+psycopg://knowledge:replace-with-32-random-url-safe-characters@db:5432/knowledge"},
            {"database_url": "postgresql+psycopg://knowledge:replace-with-unique-long-random-password@db:5432/knowledge"},
            {"storage_dir": Path("relative/uploads")},
        ):
            with self.subTest(override=override), patch.multiple(Settings, **(good | override)):
                with self.assertRaises(ValueError):
                    Settings()

    def test_production_mutations_require_exact_browser_origin(self):
        with patch.object(settings, "app_env", "production"), patch.object(
            settings, "app_origin", "https://docs.example.com"
        ):
            client = TestClient(app)
            try:
                self.assertEqual(client.post("/api/health").status_code, 403)
                self.assertEqual(client.post(
                    "/api/health", headers={"Origin": "http://localhost:5173"}
                ).status_code, 403)
                self.assertEqual(client.post(
                    "/api/health", headers={"Origin": "https://docs.example.com"}
                ).status_code, 405)
                response = client.get("/api/health")
                self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
                self.assertEqual(response.headers["Cache-Control"], "no-store")
            finally:
                client.close()

    def test_production_does_not_assign_orphan_documents_to_first_signup(self):
        db = Mock()
        with patch.object(settings, "app_env", "production"):
            claim_legacy_documents(db, Mock())
        db.execute.assert_not_called()
        db.query.assert_not_called()

    def test_postgresql_embedding_exposes_pgvector_distance_operator(self):
        expression = DocumentChunk.embedding.cosine_distance([0.0] * 768)
        compiled = str(expression.compile(dialect=postgresql.dialect()))
        self.assertIn("<=>", compiled)

    def test_production_signup_requires_email_bound_one_time_invite(self):
        engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool,
        )
        Base.metadata.create_all(engine)
        sessions = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
        code = "one-time-test-invite"
        email = "invited@example.invalid"
        with sessions.begin() as db:
            db.add(RegistrationInvite(
                token_hash=hashlib.sha256(code.encode()).hexdigest(), email=email,
                expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            ))
        patches = [
            patch.object(api, "SessionLocal", sessions),
            patch.object(auth, "SessionLocal", sessions),
            patch.object(settings, "app_env", "production"),
            patch.object(settings, "app_origin", "https://docs.example.com"),
            patch.object(settings, "auth_cookie_secure", True),
            patch.object(settings, "kakao_client_id", "fake-kakao-key"),
        ]
        for item in patches:
            item.start()
        client = TestClient(app, base_url="https://docs.example.com")
        try:
            self.assertFalse(client.get("/api/auth/providers").json()["kakao"])
            self.assertTrue(client.get("/api/auth/providers").json()["invite_required"])
            payload = {"display_name": "Invited", "email": email, "password": "a-secure-password-123"}
            headers = {"Origin": "https://docs.example.com"}
            self.assertEqual(client.post("/api/auth/register", json=payload, headers=headers).status_code, 403)
            self.assertEqual(client.post("/api/auth/register", json={
                **payload, "email": "other@example.invalid", "invite_code": code,
            }, headers=headers).status_code, 403)
            registered = client.post("/api/auth/register", json={
                **payload, "invite_code": code,
            }, headers=headers)
            self.assertEqual(registered.status_code, 201, registered.text)
            self.assertIn("Secure", registered.headers["set-cookie"])
            self.assertEqual(client.post("/api/auth/register", json={
                **payload, "invite_code": code,
            }, headers=headers).status_code, 403)
            self.assertEqual(client.get("/api/auth/kakao").status_code, 403)
            self.assertEqual(client.get("/api/documents").status_code, 200)
            with sessions() as db:
                self.assertEqual(db.query(User).count(), 1)
                self.assertIsNotNone(db.get(RegistrationInvite, hashlib.sha256(code.encode()).hexdigest()).used_at)
                events = db.query(AuditEvent).all()
                self.assertEqual([event.action for event in events], ["documents.list"])
                self.assertEqual(str(events[0].actor_id), registered.json()["id"])
        finally:
            client.close()
            for item in reversed(patches):
                item.stop()
            engine.dispose()


if __name__ == "__main__":
    unittest.main()
