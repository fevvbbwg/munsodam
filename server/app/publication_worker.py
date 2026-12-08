"""Single release worker for durable employee-request publication jobs."""

import logging
import time
import uuid

from fastapi import HTTPException

from .config import settings
from .database import SessionLocal, verify_production_schema
from .document_requests import claim_publication, mark_interrupted_publications, process_publication
from .models import DocumentRequest, User

logger = logging.getLogger("knowledge_api.publication_worker")


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    if settings.app_env != "production":
        raise SystemExit("The publication worker is for APP_ENV=production only.")
    verify_production_schema()
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    # A restarted worker marks a previously claimed job failed for an explicit,
    # idempotent administrator retry. Unclaimed jobs stay queued.
    mark_interrupted_publications(claimed_only=True)
    worker_id = str(uuid.uuid4())
    logger.info("Publication worker started")
    while True:
        try:
            with SessionLocal() as db:
                request_id = claim_publication(db, worker_id)
            if request_id is None:
                time.sleep(2)
                continue
            with SessionLocal() as db:
                item = db.get(DocumentRequest, request_id)
                actor = db.get(User, item.reviewer_id or item.requester_id) if item else None
                if item is None or actor is None:
                    raise RuntimeError("Publication actor or request is missing")
                process_publication(db, request_id, actor)
            logger.info("Published request %s", request_id)
        except HTTPException as exc:
            logger.error("Publication failed: %s", exc.detail)
        except Exception:
            logger.exception("Publication worker error")
            try:
                mark_interrupted_publications(claimed_only=True)
            except Exception:
                logger.exception("Could not mark interrupted publication")
            time.sleep(2)


if __name__ == "__main__":
    main()
