"""Check that writes survive the request that made them.

The shared `client` fixture runs every request in one session, which hides
missing commits. Here each request gets its own session from the real `get_db`.
"""
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core import database
from app.main import app
from app.models.audit_log import AuditLog
from app.models.role import Role

ACCOUNT = {"email": "jo@example.com", "password": "SomePass123!"}


@pytest_asyncio.fixture
async def sessions(tmp_path, monkeypatch):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path}/test.db")
    async with engine.begin() as conn:
        await conn.run_sync(database.Base.metadata.create_all)
    maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False, autoflush=False)
    async with maker() as db:
        db.add_all([Role(id=2, role_name="staff"), Role(id=3, role_name="users")])
        await db.commit()
    monkeypatch.setattr(database, "async_session_maker", maker)
    yield maker
    await engine.dispose()


@pytest_asyncio.fixture
async def real_client(sessions):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


async def register(client: AsyncClient) -> dict:
    res = await client.post("/api/v1/auth/register", json={"full_name": "Jo", **ACCOUNT})
    assert res.status_code == 201
    return res.json()["data"]


@pytest.mark.asyncio
async def test_registration_is_saved(real_client):
    await register(real_client)
    res = await real_client.post("/api/v1/auth/login", json=ACCOUNT)
    assert res.status_code == 200


@pytest.mark.asyncio
async def test_failed_login_is_audited(real_client, sessions):
    await register(real_client)
    for email in (ACCOUNT["email"], "nobody@example.com"):
        res = await real_client.post(
            "/api/v1/auth/login", json={"email": email, "password": "WrongPass123!"}
        )
        assert res.status_code == 401
    async with sessions() as db:
        logs = await db.scalars(select(AuditLog).where(AuditLog.action == "LOGIN_FAILED"))
        assert len(logs.all()) == 2


@pytest.mark.asyncio
async def test_refresh_token_reuse_revokes_all_sessions(real_client):
    async def refresh(token):
        return await real_client.post("/api/v1/auth/refresh", json={"refresh_token": token})

    old = (await register(real_client))["refresh_token"]
    rotated = await refresh(old)
    assert rotated.status_code == 200

    assert (await refresh(old)).status_code == 401
    assert (await refresh(rotated.json()["data"]["refresh_token"])).status_code == 401
