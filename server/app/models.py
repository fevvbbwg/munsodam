import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, Text, Uuid, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from pgvector.sqlalchemy import Vector

from .database import Base


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"),
        primary_key=True, default=uuid.uuid4,
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_path: Mapped[str] = mapped_column(Text, nullable=False)
    file_type: Mapped[str] = mapped_column(String(10), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="processing")
    error_message: Mapped[str | None] = mapped_column(Text)
    index_status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"),
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True,
    )
    # Documents are private to the review queue until an administrator explicitly publishes them.
    publication_status: Mapped[str] = mapped_column(String(20), nullable=False, default="legacy_review", index=True)
    title: Mapped[str | None] = mapped_column(String(255))
    department: Mapped[str | None] = mapped_column(String(100))
    access_scope: Mapped[str] = mapped_column(String(20), nullable=False, default="company")
    access_department: Mapped[str | None] = mapped_column(String(100), index=True)
    category: Mapped[str | None] = mapped_column(String(40), index=True)
    subcategory: Mapped[str | None] = mapped_column(String(40), index=True)
    effective_date: Mapped[str | None] = mapped_column(String(10))
    supersedes_document_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"))
    source_request_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    chunks: Mapped[list["DocumentChunk"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", passive_deletes=True,
        order_by="DocumentChunk.chunk_index",
    )


class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"),
        primary_key=True, default=uuid.uuid4,
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"),
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    page_number: Mapped[int | None] = mapped_column(Integer)
    section_path: Mapped[str | None] = mapped_column(Text)
    section_id: Mapped[str | None] = mapped_column(String(100))
    embedding_model: Mapped[str | None] = mapped_column(String(100))
    # Keep Vector as the primary type so SQLAlchemy exposes pgvector's
    # cosine-distance comparator; SQLite uses JSON for local development.
    embedding: Mapped[list[float] | None] = mapped_column(Vector(768).with_variant(JSON(), "sqlite"))
    document: Mapped[Document] = relationship(back_populates="chunks")


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"),
        primary_key=True, default=uuid.uuid4,
    )
    email: Mapped[str | None] = mapped_column(String(320), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(80), nullable=False)
    department: Mapped[str | None] = mapped_column(String(100), index=True)
    role: Mapped[str] = mapped_column(String(12), nullable=False, default="admin")
    is_active: Mapped[bool] = mapped_column(nullable=False, default=True)
    password_hash: Mapped[str | None] = mapped_column(String(256))
    recovery_code_hash: Mapped[str | None] = mapped_column(String(64))
    kakao_id: Mapped[str | None] = mapped_column(String(100), unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class UserDepartmentEvent(Base):
    __tablename__ = "user_department_events"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"), primary_key=True, default=uuid.uuid4)
    actor_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    target_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    previous_department: Mapped[str | None] = mapped_column(String(100))
    next_department: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class UserSession(Base):
    __tablename__ = "user_sessions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"),
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True,
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"),
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True,
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class RegistrationInvite(Base):
    __tablename__ = "registration_invites"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    email: Mapped[str] = mapped_column(String(320), nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(12), nullable=False, default="member")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"),
        primary_key=True, default=uuid.uuid4,
    )
    actor_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"),
        nullable=False, index=True,
    )
    action: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"), index=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)


class AnswerFeedback(Base):
    __tablename__ = "answer_feedback"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"),
        primary_key=True, default=uuid.uuid4,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"),
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True,
    )
    question: Mapped[str] = mapped_column(String(500), nullable=False)
    answer_excerpt: Mapped[str] = mapped_column(String(1000), nullable=False)
    source_chunk_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    rating: Mapped[str] = mapped_column(String(12), nullable=False)
    issue: Mapped[str | None] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")
    resolution_note: Mapped[str | None] = mapped_column(Text)
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class DocumentRequest(Base):
    __tablename__ = "document_requests"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"), primary_key=True, default=uuid.uuid4)
    requester_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    suggested_source: Mapped[str | None] = mapped_column(String(255))
    suggested_department: Mapped[str | None] = mapped_column(String(100))
    suggested_category: Mapped[str | None] = mapped_column(String(40))
    suggested_subcategory: Mapped[str | None] = mapped_column(String(40))
    suggested_effective_date: Mapped[str | None] = mapped_column(String(10))
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_type: Mapped[str] = mapped_column(String(10), nullable=False)
    storage_path: Mapped[str] = mapped_column(Text, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    preview: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="submitted", index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    reviewer_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"))
    content_reviewer_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"), ForeignKey("users.id", ondelete="SET NULL"))
    content_review_sha256: Mapped[str | None] = mapped_column(String(64))
    content_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_reason: Mapped[str | None] = mapped_column(Text)
    published_document_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"))
    confirmed_department: Mapped[str | None] = mapped_column(String(100))
    confirmed_access_scope: Mapped[str] = mapped_column(String(20), nullable=False, default="company")
    confirmed_access_department: Mapped[str | None] = mapped_column(String(100))
    confirmed_category: Mapped[str | None] = mapped_column(String(40))
    confirmed_subcategory: Mapped[str | None] = mapped_column(String(40))
    confirmed_effective_date: Mapped[str | None] = mapped_column(String(10))
    supersedes_document_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"))
    ai_review: Mapped[dict | None] = mapped_column(JSON)
    ai_review_version: Mapped[int | None] = mapped_column(Integer)
    publication_worker_id: Mapped[str | None] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class DocumentRequestEvent(Base):
    __tablename__ = "document_request_events"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"), primary_key=True, default=uuid.uuid4)
    request_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"), ForeignKey("document_requests.id", ondelete="CASCADE"), nullable=False, index=True)
    actor_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"), nullable=False)
    previous_status: Mapped[str | None] = mapped_column(String(24))
    next_status: Mapped[str] = mapped_column(String(24), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class DocumentChangeReview(Base):
    """Latest administrator comparison, bound to one staged file and replacement target."""
    __tablename__ = "document_change_reviews"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"), primary_key=True, default=uuid.uuid4)
    request_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"), ForeignKey("document_requests.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    previous_document_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"), ForeignKey("documents.id", ondelete="RESTRICT"), nullable=False)
    request_version: Mapped[int] = mapped_column(Integer, nullable=False)
    file_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    result: Mapped[dict] = mapped_column(JSON, nullable=False)
    analyzed_by: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    analyzed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"), ForeignKey("users.id", ondelete="RESTRICT"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class WorkGuideTemplate(Base):
    """Administrator reviewed, employee-visible situation guide templates."""
    __tablename__ = "work_guide_templates"
    __table_args__ = (UniqueConstraint("family_id", "revision", name="uq_work_guide_template_family_revision"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"), primary_key=True, default=uuid.uuid4)
    family_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"), index=True)
    parent_template_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"), ForeignKey("work_guide_templates.id", ondelete="RESTRICT"))
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    category: Mapped[str] = mapped_column(String(40), nullable=False, default="업무 운영")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft", index=True)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    input_schema: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    steps: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"), ForeignKey("users.id", ondelete="SET NULL"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class WorkGuidePlan(Base):
    """Employee-owned personal progress record made from an approved template snapshot."""
    __tablename__ = "work_guide_plans"
    __table_args__ = (UniqueConstraint("owner_id", "idempotency_key", name="uq_work_guide_plan_owner_idempotency"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"), primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    template_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True).with_variant(UUID(as_uuid=True), "postgresql"), ForeignKey("work_guide_templates.id", ondelete="RESTRICT"), nullable=False, index=True)
    template_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    inputs: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    steps: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active", index=True)
    idempotency_key: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))
