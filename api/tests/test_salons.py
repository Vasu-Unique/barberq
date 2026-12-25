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


@pytest.mark.asyncio
async def test_list_shows_real_waits_services_and_cities(client: AsyncClient, admin_auth: dict):
    headers = admin_auth["headers"]

    async def add_salon(name, city, waiting):
        res = await client.post(
            "/api/v1/salons/", headers=headers, json={**SALON, "salon_name": name, "city": city}
        )
        sid = res.json()["data"]["id"]
        for service, available in (("Cut", True), ("Retired", False)):
            res = await client.post(
                f"/api/v1/salons/{sid}/services/",
                headers=headers,
                json={
                    "service_name": service,
                    "duration_minutes": 20,
                    "price": 10,
                    "is_available": available,
                },
            )
            if available:
                service_id = res.json()["data"]["id"]
        for n in range(waiting):
            await client.post(
                f"/api/v1/admin/queues/{sid}/walk-in",
                headers=headers,
                json={"customer_name": f"C{n}", "service_id": service_id},
            )
        return sid

    async def listing(**params):
        data = (await client.get("/api/v1/salons/", params=params)).json()["data"]
        return [s["salon_name"] for s in data["items"]], data

    busy = await add_salon("A Busy", "Chennai", 3)
    await add_salon("B Empty", "chennai ", 0)
    await add_salon("C Quick", "Madurai", 1)
    closed = await add_salon("D Closed", "Salem", 0)
    await client.patch(f"/api/v1/salons/{closed}", headers=headers, json={"is_active": False})

    names, data = await listing()
    assert names == ["A Busy", "B Empty", "C Quick"]
    first = data["items"][0]
    assert (first["waiting_count"], first["estimated_wait_minutes"]) == (3, 60)
    assert [s["service_name"] for s in first["services"]] == ["Cut"]

    # Sorting and filtering cover every salon, not just the current page
    names, data = await listing(sort="wait", limit=2)
    assert names == ["B Empty", "C Quick"] and data["total"] == 3
    assert (await listing(sort="wait", limit=2, page=2))[0] == ["A Busy"]
    names, data = await listing(max_wait=20)
    assert names == ["B Empty", "C Quick"] and data["total"] == 2
    assert (await listing(search="madurai"))[0] == ["C Quick"]
    assert (await listing(city="Chennai"))[0] == ["A Busy", "B Empty"]

    # A salon with no services can't be joined, so it isn't a short wait
    await client.post(
        "/api/v1/salons/", headers=headers, json={**SALON, "salon_name": "A New", "city": "Madurai"}
    )
    assert (await listing(sort="wait"))[0] == ["B Empty", "C Quick", "A Busy", "A New"]
    assert (await listing(max_wait=20))[0] == ["B Empty", "C Quick"]

    cities = await client.get("/api/v1/salons/cities")
    assert cities.json()["data"] == ["Chennai", "Madurai"]

    # The list agrees with the salon's own page once someone is called
    await client.post(f"/api/v1/admin/queues/{busy}/call-next", headers=headers)
    state = (await client.get(f"/api/v1/queues/salon/{busy}")).json()["data"]
    item = (await listing(search="Busy"))[1]["items"][0]
    assert (item["waiting_count"], item["estimated_wait_minutes"]) == (2, 60)
    assert (state["total_waiting"], state["estimated_total_wait_minutes"]) == (2, 60)
