import pytest
from pydantic import ValidationError

from app.core.config import Settings

SECRET = "a-test-secret-that-is-at-least-32-characters"


def make(**values) -> Settings:
    return Settings(_env_file=None, **values)


@pytest.mark.parametrize(
    "given, expected",
    [
        (
            "postgres://u:p%40ss@db.example.com/barberq?sslmode=require&channel_binding=require",
            "postgresql+asyncpg://u:p%40ss@db.example.com/barberq?ssl=require",
        ),
        ("postgresql://u:p@db:5432/barberq", "postgresql+asyncpg://u:p@db:5432/barberq"),
        ("postgresql+asyncpg://u:p@db/barberq", "postgresql+asyncpg://u:p@db/barberq"),
        # Pasted with quotes or spaces, or written for another driver
        (" 'postgresql://u:p@db/barberq' ", "postgresql+asyncpg://u:p@db/barberq"),
        (
            "postgresql+asyncpg://u:p@db/barberq?sslmode=require",
            "postgresql+asyncpg://u:p@db/barberq?ssl=require",
        ),
        ("postgresql+psycopg2://u:p@db/barberq", "postgresql+asyncpg://u:p@db/barberq"),
    ],
)
def test_database_url_uses_asyncpg(given, expected):
    assert make(DATABASE_URL=given, VERCEL="").DATABASE_URL == expected


def test_vercel_rejects_public_defaults(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("JWT_SECRET", raising=False)
    with pytest.raises(ValidationError, match="DATABASE_URL and JWT_SECRET"):
        make(VERCEL="1")


def test_vercel_accepts_real_values():
    settings = make(VERCEL="1", DATABASE_URL="postgres://u:p@db/barberq", JWT_SECRET=SECRET)
    assert settings.JWT_SECRET == SECRET
