import pytest
from httpx import AsyncClient


@pytest.fixture
async def setup_salon_and_service(client: AsyncClient, staff_auth: dict):
    # Create salon
    salon_res = await client.post(
        "/api/v1/salons/",
        headers=staff_auth["headers"],
        json={
            "salon_name": "Sharp Cutters",
            "address": "456 Oak Avenue",
            "city": "Toronto",
            "phone": "+14165550200",
            "opening_time": "08:00:00",
            "closing_time": "20:00:00",
            "max_queue_capacity": 50,
            "is_active": True,
        },
    )
    salon_id = salon_res.json()["data"]["id"]

    # Add service
    svc_res = await client.post(
        f"/api/v1/salons/{salon_id}/services/",
        headers=staff_auth["headers"],
        json={
            "service_name": "Fade & Style",
            "duration_minutes": 30,
            "price": 40.0,
            "is_available": True,
        },
    )
    service_id = svc_res.json()["data"]["id"]
    return salon_id, service_id


@pytest.mark.asyncio
async def test_queue_workflow(
    client: AsyncClient,
    staff_auth: dict,
    customer_auth: dict,
    setup_salon_and_service: tuple,
):
    salon_id, service_id = setup_salon_and_service

    # 1. Customer joins queue
    join_res = await client.post(
        f"/api/v1/queues/join/{salon_id}",
        headers=customer_auth["headers"],
        json={"service_id": service_id},
    )
    assert join_res.status_code == 201
    token1 = join_res.json()["data"]
    assert token1["token_number"] == 1
    assert token1["status"] == "WAITING"
    assert token1["people_ahead"] == 0

    token1_id = token1["id"]

    # 2. Duplicate join is prevented
    dup_res = await client.post(
        f"/api/v1/queues/join/{salon_id}",
        headers=customer_auth["headers"],
        json={"service_id": service_id},
    )
    assert dup_res.status_code == 409

    # 3. View my queue
    my_q_res = await client.get("/api/v1/queues/my-queue", headers=customer_auth["headers"])
    assert my_q_res.status_code == 200
    assert len(my_q_res.json()["data"]) == 1

    # 4. Staff adds walk-in customer
    walk_res = await client.post(
        f"/api/v1/admin/queues/{salon_id}/walk-in",
        headers=staff_auth["headers"],
        json={"service_id": service_id, "customer_name": "Walk-in John"},
    )
    assert walk_res.status_code == 201
    token2 = walk_res.json()["data"]
    assert token2["token_number"] == 2
    assert token2["people_ahead"] == 1

    # 5. Staff calls next customer
    call_res = await client.post(
        f"/api/v1/admin/queues/{salon_id}/call-next",
        headers=staff_auth["headers"],
    )
    assert call_res.status_code == 200
    called_token = call_res.json()["data"]
    assert called_token["id"] == token1_id
    assert called_token["status"] == "CALLED"

    # 6. Staff starts service
    start_res = await client.patch(
        f"/api/v1/admin/queues/{salon_id}/{token1_id}/start",
        headers=staff_auth["headers"],
    )
    assert start_res.status_code == 200
    assert start_res.json()["data"]["status"] == "SERVING"

    # 7. Staff completes service
    comp_res = await client.patch(
        f"/api/v1/admin/queues/{salon_id}/{token1_id}/complete",
        headers=staff_auth["headers"],
    )
    assert comp_res.status_code == 200
    assert comp_res.json()["data"]["status"] == "COMPLETED"

    # 8. Customer received notifications
    notif_res = await client.get(
        "/api/v1/notifications/", headers=customer_auth["headers"]
    )
    assert notif_res.status_code == 200
    notifs = notif_res.json()["data"]
    assert len(notifs) >= 1


@pytest.mark.asyncio
async def test_join_times(
    client: AsyncClient, staff_auth: dict, customer_auth: dict, setup_salon_and_service: tuple
):
    salon_id, service_id = setup_salon_and_service
    url = f"/api/v1/admin/queues/{salon_id}/join-times"
    assert (await client.get(url, headers=staff_auth["headers"])).json()["data"] == []

    joined = await client.post(
        f"/api/v1/queues/join/{salon_id}",
        headers=customer_auth["headers"],
        json={"service_id": service_id},
    )
    times = (await client.get(url, headers=staff_auth["headers"])).json()["data"]
    # SQLite drops the timezone, so compare without it
    assert [t.rstrip("Z") for t in times] == [joined.json()["data"]["joined_at"].rstrip("Z")]
    assert (await client.get(url, headers=customer_auth["headers"])).status_code == 403


@pytest.mark.asyncio
async def test_total_wait_counts_each_service_once(
    client: AsyncClient, staff_auth: dict, setup_salon_and_service: tuple
):
    salon_id, service_id = setup_salon_and_service  # 30-minute service
    base, headers = f"/api/v1/admin/queues/{salon_id}", staff_auth["headers"]

    async def total_wait():
        state = await client.get(f"{base}/", headers=headers)
        return state.json()["data"]["estimated_total_wait_minutes"]

    assert await total_wait() == 0
    for name in ("A", "B", "C"):
        await client.post(
            f"{base}/walk-in",
            headers=headers,
            json={"customer_name": name, "service_id": service_id},
        )
    assert await total_wait() == 90

    called = await client.post(f"{base}/call-next", headers=headers)
    await client.patch(f"{base}/{called.json()['data']['id']}/start", headers=headers)
    assert await total_wait() == 90


@pytest.mark.asyncio
async def test_guest_joins_tracks_and_cancels(
    client: AsyncClient, staff_auth: dict, customer_auth: dict, setup_salon_and_service: tuple
):
    salon_id, service_id = setup_salon_and_service
    join_url = f"/api/v1/queues/join/{salon_id}"
    guest = {
        "service_id": service_id,
        "customer_name": "Priya Raman",
        "customer_phone": "+91 90000 00001",
    }

    for missing in ("customer_name", "customer_phone"):
        res = await client.post(join_url, json={**guest, missing: "  "})
        assert res.status_code == 400

    joined = (await client.post(join_url, json=guest)).json()["data"]
    assert joined["token_number"] == 1 and joined["customer_id"] is None
    key = {"X-Guest-Key": joined["guest_key"]}
    # The same phone can't hold two places, however it's written
    again = await client.post(join_url, json={**guest, "customer_phone": "9000000001"})
    assert again.status_code == 409
    other = {**guest, "customer_name": "Ravi", "customer_phone": "9000000002"}
    second = (await client.post(join_url, json=other)).json()["data"]

    # Only the guest's own key opens or cancels the token; its ID isn't enough
    token_url = f"/api/v1/queues/token/{joined['id']}"
    cancel_url = f"/api/v1/queues/{joined['id']}/cancel"
    assert (await client.get(token_url, headers=key)).json()["data"]["people_ahead"] == 0
    for headers in ({}, {"X-Guest-Key": second["guest_key"]}, customer_auth["headers"]):
        assert (await client.get(token_url, headers=headers)).status_code == 404
        assert (await client.patch(cancel_url, headers=headers)).status_code == 403

    # The public queue doesn't reveal who is waiting
    state = (await client.get(f"/api/v1/queues/salon/{salon_id}")).json()["data"]
    first = state["waiting_entries"][0]
    assert (first["customer_name"], first["customer_phone"]) == ("Priya", None)
    # Staff still see the full details, and can call a guest
    called = await client.post(
        f"/api/v1/admin/queues/{salon_id}/call-next", headers=staff_auth["headers"]
    )
    assert called.json()["data"]["customer_phone"] == "+91 90000 00001"

    assert (await client.patch(cancel_url, headers=key)).json()["data"]["status"] == "CANCELLED"
    assert (await client.post(join_url, json=guest)).status_code == 201

    # An expired sign-in is an error, not a guest
    expired = await client.post(join_url, json=other, headers={"Authorization": "Bearer old"})
    assert expired.status_code == 401


@pytest.mark.asyncio
async def test_customers_only_see_their_own_token(
    client: AsyncClient, staff_auth: dict, customer_auth: dict, setup_salon_and_service: tuple
):
    salon_id, service_id = setup_salon_and_service
    joined = await client.post(
        f"/api/v1/queues/join/{salon_id}",
        headers=customer_auth["headers"],
        json={"service_id": service_id},
    )
    token = joined.json()["data"]
    assert token["guest_key"] is None
    url = f"/api/v1/queues/token/{token['id']}"
    assert (await client.get(url, headers=customer_auth["headers"])).status_code == 200
    assert (await client.get(url, headers=staff_auth["headers"])).status_code == 404
    assert (await client.get(url)).status_code == 404
