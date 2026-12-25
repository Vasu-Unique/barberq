import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_salon_lifecycle(client: AsyncClient, staff_auth: dict):
    # 1. Create salon
    salon_payload = {
        "salon_name": "Royal Fade Barbershop",
        "description": "Premium haircuts & grooming",
        "address": "123 Main Street",
        "city": "Toronto",
        "phone": "+14165550100",
        "opening_time": "09:00:00",
        "closing_time": "19:00:00",
        "max_queue_capacity": 30,
        "is_active": True,
        "operating_hours": [
            {"day_of_week": "Monday", "opening_time": "09:00:00", "closing_time": "19:00:00", "is_closed": False}
        ]
    }
    create_res = await client.post(
        "/api/v1/salons/", headers=staff_auth["headers"], json=salon_payload
    )
    assert create_res.status_code == 201
    salon = create_res.json()["data"]
    salon_id = salon["id"]

    # 2. List salons
    list_res = await client.get("/api/v1/salons/?search=Royal")
    assert list_res.status_code == 200
    assert list_res.json()["data"]["total"] >= 1

    # 3. Add service
    service_payload = {
        "service_name": "Classic Haircut",
        "description": "Scissor and clipper cut",
        "duration_minutes": 30,
        "price": 35.0,
        "is_available": True,
    }
    svc_res = await client.post(
        f"/api/v1/salons/{salon_id}/services/",
        headers=staff_auth["headers"],
        json=service_payload,
    )
    assert svc_res.status_code == 201
    service = svc_res.json()["data"]
    service_id = service["id"]

    # 4. List services
    services_res = await client.get(f"/api/v1/salons/{salon_id}/services/")
    assert services_res.status_code == 200
    assert len(services_res.json()["data"]) == 1

    # 5. Get salon detail
    detail_res = await client.get(f"/api/v1/salons/{salon_id}")
    assert detail_res.status_code == 200
    assert len(detail_res.json()["data"]["services"]) == 1


SALON = {
    "salon_name": "Asha's",
    "address": "1 High Street",
    "city": "Chennai",
    "phone": "+914455550100",
    "opening_time": "09:00:00",
    "closing_time": "19:00:00",
}


@pytest.mark.asyncio
async def test_my_salons(client: AsyncClient, admin_auth, staff_auth, customer_auth):
    async def mine(auth):
        return await client.get("/api/v1/salons/mine", headers=auth["headers"])

    assert (await mine(admin_auth)).json()["data"] == []
    created = await client.post("/api/v1/salons/", headers=admin_auth["headers"], json=SALON)
    salon_id = created.json()["data"]["id"]

    # A salon whose queue is closed is still managed by its owner
    closed = await client.patch(
        f"/api/v1/salons/{salon_id}", headers=admin_auth["headers"], json={"is_active": False}
    )
    assert closed.status_code == 200
    assert [s["id"] for s in (await mine(admin_auth)).json()["data"]] == [salon_id]

    # Staff only see salons they work at
    assert (await mine(staff_auth)).json()["data"] == []
    await client.post(
        f"/api/v1/salons/{salon_id}/members/",
        headers=admin_auth["headers"],
        json={"user_id": str(staff_auth["user"].id)},
    )
    assert [s["id"] for s in (await mine(staff_auth)).json()["data"]] == [salon_id]

    assert (await mine(customer_auth)).status_code == 403
    assert (await client.get("/api/v1/salons/mine")).status_code == 401
