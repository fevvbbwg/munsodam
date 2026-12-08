"""Operator-only CLI for one-time, email-bound registration invites."""

import argparse
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from .config import settings
from .database import SessionLocal
from .email_address import normalize_account_email
from .models import RegistrationInvite


def create_invite(email: str, hours: int = 24, role: str = "member") -> str:
    normalized = normalize_account_email(email)
    if not 1 <= hours <= 168:
        raise ValueError("Invite lifetime must be between 1 and 168 hours.")
    if role not in {"admin", "member"}:
        raise ValueError("Role must be admin or member.")
    code = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    with SessionLocal.begin() as db:
        db.add(RegistrationInvite(
            token_hash=hashlib.sha256(code.encode()).hexdigest(),
            email=normalized,
            role=role,
            created_at=now,
            expires_at=now + timedelta(hours=hours),
        ))
    return code


def revoke_invite(code: str) -> bool:
    token_hash = hashlib.sha256(code.encode()).hexdigest()
    with SessionLocal.begin() as db:
        row = db.get(RegistrationInvite, token_hash)
        if row is None or row.used_at is not None:
            return False
        db.delete(row)
    return True


def list_invites() -> list[RegistrationInvite]:
    with SessionLocal() as db:
        return list(db.scalars(select(RegistrationInvite).order_by(RegistrationInvite.created_at.desc())).all())


def main() -> None:
    if settings.app_env != "production":
        raise SystemExit("Invite administration is available only in APP_ENV=production.")
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create")
    create.add_argument("email")
    create.add_argument("--hours", type=int, default=24)
    create.add_argument("--role", choices=["admin", "member"], default="member")
    revoke = commands.add_parser("revoke")
    revoke.add_argument("code")
    commands.add_parser("list")
    args = parser.parse_args()
    if args.command == "create":
        print(create_invite(args.email, args.hours, args.role))
    elif args.command == "revoke":
        if not revoke_invite(args.code):
            raise SystemExit("Invite not found or already used.")
        print("Invite revoked.")
    else:
        for row in list_invites():
            state = "used" if row.used_at else "expired" if row.expires_at.replace(
                tzinfo=row.expires_at.tzinfo or timezone.utc
            ) <= datetime.now(timezone.utc) else "active"
            print(f"{row.email}\t{row.role}\t{state}\t{row.expires_at.isoformat()}")


if __name__ == "__main__":
    main()
