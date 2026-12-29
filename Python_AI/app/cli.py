from __future__ import annotations

import argparse
import getpass
import sys

from app.core.config import settings
from app.infrastructure.database.platform_db import PlatformDatabase
from app.services.auth_service import AuthService
from app.services.tool_registry import DEFAULT_TOOLS


def cmd_create_admin(args: argparse.Namespace) -> int:
    password = args.password or getpass.getpass("Admin password (min 6 chars): ")
    db = PlatformDatabase(settings.platform_db_path)
    db.startup()
    db.seed_from_runtime(
        base_url=settings.effective_api_base_url,
        timeout=settings.effective_api_timeout,
        default_tools=DEFAULT_TOOLS,
    )
    try:
        auth = AuthService(settings, db)
        user = auth.create_user(
            name=args.name,
            email=args.email,
            password=password,
            role_name="admin",
            is_active=True,
        )
        print(f"Admin user created: id={user['id']} email={user['email']} role={user['role']}")
        return 0
    finally:
        db.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description="AI Platform CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_admin = sub.add_parser("create-admin", help="Bootstrap an initial Admin user in PlatformDatabase.")
    p_admin.add_argument("--name", required=True, help="Admin display name")
    p_admin.add_argument("--email", required=True, help="Admin email address")
    p_admin.add_argument("--password", default=None, help="Admin password (prompted if omitted)")
    p_admin.set_defaults(func=cmd_create_admin)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
