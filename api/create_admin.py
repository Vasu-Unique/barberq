"""Create the first admin account.

    python create_admin.py            # uses DATABASE_URL
    python create_admin.py --remote   # asks for the database URL

Everything secret is prompted for, so it never reaches shell history.
"""
import argparse
import asyncio
import os
import sys
from getpass import getpass

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import text
from sqlalchemy.exc import ArgumentError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_BYTES = 72  # bcrypt's limit
DEMO_PASSWORDS = {"AdminPass123!", "StaffPass123!", "UserPass123!"}  # From seed.py


class SetupError(Exception):
    """A problem to show the operator without a traceback."""


def check_email(email: str) -> str:
    try:
        return TypeAdapter(EmailStr).validate_python(email.strip()).lower()
    except ValidationError:
        raise SetupError("That is not a valid email address.") from None


def check_password(password: str) -> str:
    if password != password.strip():
        raise SetupError("The password can't start or end with a space.")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise SetupError(f"Use a password of at least {MIN_PASSWORD_LENGTH} characters.")
    if len(password.encode("utf-8")) > MAX_PASSWORD_BYTES:
        raise SetupError(f"Use a password of at most {MAX_PASSWORD_BYTES} bytes.")
    if password in DEMO_PASSWORDS:
        raise SetupError("That is a public demo password. Choose another one.")
    return password


async def ensure_no_admin(db: AsyncSession) -> None:
    from app.repositories.user_repository import UserRepository

    if await UserRepository(db).count_users(role_name="admin"):
        raise SetupError("An admin already exists. Sign in as that admin to manage roles.")


async def create_first_admin(db: AsyncSession, full_name: str, email: str, password: str) -> None:
    from app.core.security import hash_password
    from app.repositories.user_repository import UserRepository

    full_name = full_name.strip()
    if not full_name:
        raise SetupError("Enter a name.")
    email = check_email(email)
    check_password(password)

    repo = UserRepository(db)
    role = await repo.get_role_by_name("admin")
    if not role:
        raise SetupError("The admin role is missing. Run the database migrations first.")
    if db.get_bind().dialect.name == "postgresql":
        # Two runs at once must not both see "no admin yet"
        await db.execute(text("LOCK TABLE user_roles IN SHARE ROW EXCLUSIVE MODE"))
    await ensure_no_admin(db)
    if await repo.get_by_email(email):
        # Sign-up doesn't verify emails, so whoever registered this one may not
        # be its owner. Promoting the account could hand them admin access.
        raise SetupError("That email is already registered. Use a different one.")

    user = await repo.create_user(full_name, email, hash_password(password))
    await repo.assign_role(user.id, role.id)
    await db.commit()


async def run() -> None:
    from app.core.config import settings
    from app.core.database import POOLER_CONNECT_ARGS
    import app.models  # noqa: F401

    engine = create_async_engine(
        settings.DATABASE_URL, poolclass=NullPool, connect_args=POOLER_CONNECT_ARGS
    )
    print(f"Database: {engine.url.database} on {engine.url.host}")
    try:
        # Check before prompting, and don't hold a connection while waiting for input
        async with AsyncSession(engine) as db:
            await ensure_no_admin(db)

        full_name = input("Admin name: ")
        email = check_email(input("Admin email: "))
        password = check_password(getpass("Password (hidden): "))
        if getpass("Repeat password: ") != password:
            raise SetupError("The passwords don't match.")

        async with AsyncSession(engine, expire_on_commit=False) as db:
            await create_first_admin(db, full_name, email, password)
        print(f"Created admin {email}. Sign in at /admin/login.")
    finally:
        await engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(description="Create the first admin account.")
    parser.add_argument("--remote", action="store_true", help="ask for the database URL")
    args = parser.parse_args()
    try:
        if args.remote:
            url = getpass("Database URL (hidden): ").strip()
            if not url:
                raise SetupError("Enter the database URL.")
            os.environ["DATABASE_URL"] = url  # Before app.core.config is imported
        asyncio.run(run())
    except SetupError as e:
        print(f"Error: {e}", file=sys.stderr)
    except (ArgumentError, ValidationError):
        print("Error: That is not a valid database URL.", file=sys.stderr)
    except (SQLAlchemyError, OSError) as e:
        # Only the type: driver messages can include connection details
        print(
            f"Error: The database check failed ({type(e).__name__}). "
            "Check the URL, and that the site has been deployed so its tables exist.",
            file=sys.stderr,
        )
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled. Nothing was created.", file=sys.stderr)
    else:
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
