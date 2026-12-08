"""Operator-only account administration for a single-company deployment."""

import argparse

from sqlalchemy import func, select

from .config import settings
from .database import SessionLocal
from .models import PasswordResetToken, User, UserSession


def change_account(email: str, *, active: bool | None = None, role: str | None = None) -> None:
    normalized = email.strip().casefold()
    with SessionLocal.begin() as db:
        # Serialize concurrent administrator removals before checking the last-admin rule.
        db.scalars(select(User).where(User.role == "admin", User.is_active.is_(True)).order_by(User.id).with_for_update()).all()
        user = db.scalar(select(User).where(User.email == normalized).with_for_update())
        if user is None:
            raise ValueError("Account not found.")
        next_active = user.is_active if active is None else active
        next_role = user.role if role is None else role
        if user.is_active and user.role == "admin" and (not next_active or next_role != "admin"):
            other_admins = db.scalar(select(func.count(User.id)).where(
                User.role == "admin", User.is_active.is_(True), User.id != user.id,
            ))
            if not other_admins:
                raise ValueError("Cannot remove the last active administrator.")
        user.is_active = next_active
        user.role = next_role
        if not next_active or next_role != "admin":
            db.query(UserSession).filter(UserSession.user_id == user.id).delete(synchronize_session=False)
        if not next_active:
            db.query(PasswordResetToken).filter(PasswordResetToken.user_id == user.id).delete(synchronize_session=False)


def main() -> None:
    if settings.app_env != "production":
        raise SystemExit("Account administration is available only in APP_ENV=production.")
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list")
    for command in ("disable", "enable"):
        commands.add_parser(command).add_argument("email")
    role_command = commands.add_parser("role")
    role_command.add_argument("email")
    role_command.add_argument("role", choices=("admin", "member"))
    args = parser.parse_args()
    try:
        if args.command == "list":
            with SessionLocal() as db:
                for user in db.scalars(select(User).order_by(User.created_at, User.email)):
                    print(f"{user.email}\t{user.role}\t{'active' if user.is_active else 'disabled'}")
        else:
            change_account(args.email, active=False if args.command == "disable" else True if args.command == "enable" else None,
                           role=args.role if args.command == "role" else None)
            print("Account updated; affected sessions revoked where required.")
    except ValueError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
