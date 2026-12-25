import pytest
from sqlalchemy import func, select

from app.models.user import User
from create_admin import SetupError, create_first_admin

PASSWORD = "correct-horse-battery"


@pytest.mark.asyncio
async def test_first_admin_can_use_admin_endpoints(client, db_session):
    await create_first_admin(db_session, "Asha", "Asha@Example.com", PASSWORD)
    res = await client.post(
        "/api/v1/auth/login", json={"email": "asha@example.com", "password": PASSWORD}
    )
    assert res.status_code == 200
    headers = {"Authorization": f"Bearer {res.json()['data']['access_token']}"}
    assert (await client.get("/api/v1/roles/", headers=headers)).status_code == 200


@pytest.mark.asyncio
async def test_refuses_when_an_admin_exists(db_session, admin_auth):
    with pytest.raises(SetupError, match="already exists"):
        await create_first_admin(db_session, "Asha", "asha@example.com", PASSWORD)


@pytest.mark.asyncio
async def test_never_promotes_a_registered_account(db_session, customer_auth):
    with pytest.raises(SetupError, match="already registered"):
        await create_first_admin(db_session, "James", "JAMES@barberq.com", PASSWORD)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "email, password",
    [
        ("asha@example.com", "too-short"),
        ("asha@example.com", "AdminPass123!"),
        ("asha@example.com", f" {PASSWORD}"),
        ("asha@example.com", "é" * 40),
        ("not-an-email", PASSWORD),
    ],
)
async def test_rejects_bad_details(db_session, email, password):
    with pytest.raises(SetupError):
        await create_first_admin(db_session, "Asha", email, password)
    assert await db_session.scalar(select(func.count(User.id))) == 0
