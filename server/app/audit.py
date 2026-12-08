"""Operator-only CSV export of metadata-only document access events."""

import argparse
import csv
import sys
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from .config import settings
from .database import SessionLocal
from .models import AuditEvent


def main() -> None:
    if settings.app_env != "production":
        raise SystemExit("Audit export is available only in APP_ENV=production.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--since", help="UTC ISO date or timestamp; defaults to the previous 24 hours")
    parser.add_argument("--limit", type=int, default=1000)
    args = parser.parse_args()
    if not 1 <= args.limit <= 10000:
        parser.error("--limit must be between 1 and 10000")
    try:
        since = datetime.fromisoformat(args.since.replace("Z", "+00:00")) if args.since else datetime.now(timezone.utc) - timedelta(days=1)
        if since.tzinfo is None:
            since = since.replace(tzinfo=timezone.utc)
    except ValueError:
        parser.error("--since must be an ISO date or timestamp")
    with SessionLocal() as db:
        rows = db.scalars(select(AuditEvent).where(
            AuditEvent.created_at >= since,
        ).order_by(AuditEvent.created_at.desc()).limit(args.limit)).all()
    writer = csv.writer(sys.stdout)
    writer.writerow(["event_id", "created_at_utc", "actor_id", "action", "document_id"])
    for row in rows:
        writer.writerow([str(row.id), row.created_at.isoformat(), str(row.actor_id), row.action, str(row.document_id or "")])


if __name__ == "__main__":
    main()
