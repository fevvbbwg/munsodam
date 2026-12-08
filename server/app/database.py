from sqlalchemy import create_engine, event, text, inspect
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import settings

engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

if engine.dialect.name == "sqlite":
    @event.listens_for(engine, "connect")
    def enable_sqlite_foreign_keys(connection, _record):
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


class Base(DeclarativeBase):
    pass


def initialize_database() -> None:
    if engine.dialect.name == "postgresql":
        # The vector extension is used by semantic retrieval in the Compose deployment.
        with engine.begin() as connection:
            connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    from . import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    with engine.begin() as connection:
        user_columns = {column["name"] for column in inspect(connection).get_columns("users")}
        if "recovery_code_hash" not in user_columns:
            connection.execute(text("ALTER TABLE users ADD COLUMN recovery_code_hash VARCHAR(64) NULL"))
        if "role" not in user_columns:
            connection.execute(text("ALTER TABLE users ADD COLUMN role VARCHAR(12) NOT NULL DEFAULT 'admin'"))
        if "is_active" not in user_columns:
            connection.execute(text("ALTER TABLE users ADD COLUMN is_active BOOLEAN NOT NULL DEFAULT 1"))
        if "department" not in user_columns:
            connection.execute(text("ALTER TABLE users ADD COLUMN department VARCHAR(100) NULL"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_users_department ON users (department)"))
        invite_columns = {column["name"] for column in inspect(connection).get_columns("registration_invites")}
        if "role" not in invite_columns:
            connection.execute(text("ALTER TABLE registration_invites ADD COLUMN role VARCHAR(12) NOT NULL DEFAULT 'member'"))
        columns = {column["name"] for column in inspect(connection).get_columns("documents")}
        if "owner_id" not in columns:
            connection.execute(text("ALTER TABLE documents ADD COLUMN owner_id UUID NULL"))
        for name, definition in (
            ("publication_status", "VARCHAR(20) NOT NULL DEFAULT 'legacy_review'"),
            ("title", "VARCHAR(255) NULL"),
            ("department", "VARCHAR(100) NULL"),
            ("access_scope", "VARCHAR(20) NOT NULL DEFAULT 'company'"),
            ("access_department", "VARCHAR(100) NULL"),
            ("category", "VARCHAR(40) NULL"),
            ("subcategory", "VARCHAR(40) NULL"),
            ("effective_date", "VARCHAR(10) NULL"),
            ("supersedes_document_id", "UUID NULL"),
            ("source_request_id", "UUID NULL"),
        ):
            if name not in columns:
                connection.execute(text(f"ALTER TABLE documents ADD COLUMN {name} {definition}"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_documents_publication_status ON documents (publication_status)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_documents_access_department ON documents (access_department)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_documents_category ON documents (category)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_documents_subcategory ON documents (subcategory)"))
        connection.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_documents_source_request_id ON documents (source_request_id)"))
        # Development startup uses create_all instead of Alembic. Quarantine old
        # direct uploads that have no approval record so the public library never
        # treats an unreviewed file as approved. Explicit legacy approvals remain
        # published because they have an audit event.
        connection.execute(text(
            "UPDATE documents SET publication_status = 'legacy_review' "
            "WHERE publication_status = 'published' AND source_request_id IS NULL "
            "AND NOT EXISTS (SELECT 1 FROM audit_events "
            "WHERE audit_events.document_id = documents.id "
            "AND audit_events.action = 'documents.publish_legacy')"
        ))
        request_columns = {column["name"] for column in inspect(connection).get_columns("document_requests")}
        for name, definition in (
            ("content_reviewer_id", "UUID NULL"),
            ("content_review_sha256", "VARCHAR(64) NULL"),
            ("content_reviewed_at", "DATETIME NULL"),
        ):
            if name not in request_columns:
                connection.execute(text(f"ALTER TABLE document_requests ADD COLUMN {name} {definition}"))
        feedback_columns = {column["name"] for column in inspect(connection).get_columns("answer_feedback")}
        for name, definition in (
            ("status", "VARCHAR(20) NOT NULL DEFAULT 'open'"),
            ("resolution_note", "TEXT NULL"),
            ("resolved_by", "UUID NULL"),
            ("resolved_at", "DATETIME NULL"),
        ):
            if name not in feedback_columns:
                connection.execute(text(f"ALTER TABLE answer_feedback ADD COLUMN {name} {definition}"))
        if "publication_worker_id" not in request_columns:
            connection.execute(text("ALTER TABLE document_requests ADD COLUMN publication_worker_id VARCHAR(36) NULL"))
        for name in ("suggested_category", "suggested_subcategory", "confirmed_category", "confirmed_subcategory"):
            if name not in request_columns:
                connection.execute(text(f"ALTER TABLE document_requests ADD COLUMN {name} VARCHAR(40) NULL"))
        if "confirmed_access_scope" not in request_columns:
            connection.execute(text("ALTER TABLE document_requests ADD COLUMN confirmed_access_scope VARCHAR(20) NOT NULL DEFAULT 'company'"))
        if "confirmed_access_department" not in request_columns:
            connection.execute(text("ALTER TABLE document_requests ADD COLUMN confirmed_access_department VARCHAR(100) NULL"))
        guide_columns = {column["name"] for column in inspect(connection).get_columns("work_guide_templates")}
        if "family_id" not in guide_columns:
            connection.execute(text("ALTER TABLE work_guide_templates ADD COLUMN family_id UUID NULL"))
        if "parent_template_id" not in guide_columns:
            connection.execute(text("ALTER TABLE work_guide_templates ADD COLUMN parent_template_id UUID NULL"))
        connection.execute(text("UPDATE work_guide_templates SET family_id=id WHERE family_id IS NULL"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_work_guide_templates_family_id ON work_guide_templates (family_id)"))
        connection.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_work_guide_template_family_revision ON work_guide_templates (family_id, revision)"))
        connection.execute(text("UPDATE documents SET category='출장·경비', subcategory='비용 정산' WHERE category IS NULL AND (filename LIKE '%출장비%' OR title LIKE '%출장비%' OR filename LIKE '%정산%' OR title LIKE '%정산%')"))
        connection.execute(text("UPDATE documents SET category='인사·근태', subcategory='휴가' WHERE category IS NULL AND (filename LIKE '%휴가%' OR title LIKE '%휴가%')"))
        connection.execute(text(
            "CREATE INDEX IF NOT EXISTS ix_documents_owner_id ON documents (owner_id)"
        ))
        connection.execute(text(
            "CREATE INDEX IF NOT EXISTS ix_documents_sha256 ON documents (sha256)"
        ))
    if engine.dialect.name == "postgresql":
        with engine.begin() as connection:
            connection.execute(text(
                "ALTER TABLE documents ADD COLUMN IF NOT EXISTS index_status VARCHAR(20) NOT NULL DEFAULT 'pending'"
            ))
            connection.execute(text(
                "ALTER TABLE document_chunks ADD COLUMN IF NOT EXISTS embedding vector(768)"
            ))


def verify_production_schema() -> None:
    """Release startup must never mutate schema behind Alembic's back."""
    with engine.connect() as connection:
        revision = connection.scalar(text("SELECT version_num FROM alembic_version"))
    if revision != "20261202_change_review":
        raise RuntimeError(f"Database migration is required; found revision {revision!r}.")
