from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient

from app import config
from app.db import Database


@pytest.fixture
def database() -> Iterator[Database]:
    db = Database(":memory:")
    try:
        yield db
    finally:
        db.conn.close()


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch, database: Database) -> Iterator[TestClient]:
    with monkeypatch.context() as isolated:
        # app.main cree une application par defaut lors de son import.
        isolated.setattr(config, "DATABASE_URL", None)
        isolated.setattr(config, "DATABASE_PATH", ":memory:")
        from app import main

        isolated.setattr(main, "Database", lambda _: database)
        app = main.create_app(":memory:")

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def event_data() -> dict:
    return {
        "title": "Concert",
        "venue": "Paris",
        "startsAt": "2030-03-19T20:00:00Z",
        "capacity": 3,
        "price": 1000,
        "status": "published",
    }


@pytest.fixture
def event(client: TestClient, event_data: dict) -> dict:
    response = client.post("/v1/events", json=event_data)
    assert response.status_code == 201
    return response.json()


def test_create_and_read_event(client: TestClient, event_data: dict) -> None:
    created = client.post("/v1/events", json=event_data)
    assert created.status_code == 201
    event = created.json()
    assert event["title"] == event_data["title"]
    assert created.headers["Location"] == f"/v1/events/{event['id']}"

    read = client.get(created.headers["Location"])
    assert read.status_code == 200
    assert read.json() == event


def test_delete_event_is_shared_between_api_versions(client: TestClient, event: dict) -> None:
    event_id = event["id"]
    assert client.get(f"/v2/events/{event_id}").status_code == 200
    assert client.delete(f"/v2/events/{event_id}").status_code == 204
    assert client.delete(f"/v1/events/{event_id}").status_code == 404
    assert client.get(f"/v1/events/{event_id}").status_code == 404
    assert client.get(f"/v2/events/{event_id}").status_code == 404


def test_unknown_event_field_is_rejected(client: TestClient, event_data: dict) -> None:
    response = client.post("/v1/events", json={**event_data, "soldOut": True})

    assert response.status_code == 422
    assert any(error["field"] == "soldOut" for error in response.json()["errors"])


def test_stale_etag_is_rejected(client: TestClient, event: dict) -> None:
    path = f"/v1/events/{event['id']}"
    etag = client.get(path).headers["ETag"]
    updated = client.patch(path, json={"venue": "Bercy"}, headers={"If-Match": etag})
    assert updated.status_code == 200
    assert updated.headers["ETag"] != etag

    stale = client.patch(path, json={"venue": "Olympia"}, headers={"If-Match": etag})
    assert stale.status_code == 412
    assert client.get(path).json()["venue"] == "Bercy"


@pytest.mark.parametrize("version", [1, 2])
def test_if_match_preconditions(client: TestClient, event: dict, version: int) -> None:
    path = f"/v{version}/events/{event['id']}"
    etag = client.get(path).headers["ETag"]

    for value in ("", '"non-matching"'):
        response = client.patch(path, json={"venue": "Bercy"}, headers={"If-Match": value})
        assert response.status_code == 412
        assert response.headers["ETag"] == etag

    response = client.patch(path, json={"venue": "Bercy"}, headers={"If-Match": etag})
    assert response.status_code == 200


@pytest.mark.parametrize("version", [1, 2])
def test_pagination_cursor(client: TestClient, event: dict, event_data: dict, version: int) -> None:
    assert client.post("/v1/events", json=event_data).status_code == 201
    path = f"/v{version}/events"
    first = client.get(path, params={"limit": 1})
    assert first.status_code == 200
    cursor = first.json()["page"]["nextCursor"]
    assert cursor

    second = client.get(path, params={"limit": 1, "cursor": cursor})
    assert second.status_code == 200
    assert second.json()["data"][0]["id"] != first.json()["data"][0]["id"]

    for invalid in ("0", "00"):
        assert client.get(path, params={"cursor": invalid}).status_code == 422


def test_concurrent_orders_do_not_oversell(client: TestClient, event: dict, database: Database) -> None:
    barrier = Barrier(6)

    def order(index: int):
        barrier.wait(timeout=5)
        return client.post("/v1/orders", json={
            "eventId": event["id"],
            "quantity": 1,
            "buyerEmail": f"buyer{index}@example.com",
        })

    with ThreadPoolExecutor(max_workers=6) as executor:
        responses = list(executor.map(order, range(6)))

    assert sorted(response.status_code for response in responses) == [201, 201, 201, 409, 409, 409]
    assert len({response.json()["id"] for response in responses if response.status_code == 201}) == 3
    assert client.get(f"/v1/events/{event['id']}").json()["remaining"] == 0
    assert database.get("SELECT COUNT(*) AS count FROM orders") == {"count": 3}


def test_idempotent_order_replay_creates_no_duplicate(client: TestClient, event: dict, database: Database) -> None:
    body = {"eventId": event["id"], "quantity": 1, "buyerEmail": "buyer@example.com"}
    headers = {"Idempotency-Key": "order-replay-123"}
    first = client.post("/v1/orders", json=body, headers=headers)
    replay = client.post("/v1/orders", json=body, headers=headers)

    assert first.status_code == replay.status_code == 201
    assert replay.headers["Idempotent-Replayed"] == "true"
    assert replay.json() == first.json()
    assert client.get(f"/v1/events/{event['id']}").json()["remaining"] == 2
    assert database.get("SELECT COUNT(*) AS count FROM orders") == {"count": 1}


@pytest.mark.parametrize("quantity", [1.0, 10.0])
def test_order_accepts_integral_json_quantity(client: TestClient, event_data: dict, quantity: float) -> None:
    event = client.post("/v1/events", json={**event_data, "capacity": 10}).json()
    body = {"eventId": event["id"], "quantity": quantity, "buyerEmail": "buyer@example.com"}
    headers = {"Idempotency-Key": "order-integral-quantity"}

    created = client.post("/v1/orders", json=body, headers=headers)
    assert created.status_code == 201
    order = created.json()
    assert order["quantity"] == int(quantity)
    assert type(order["quantity"]) is int
    assert len(order["tickets"]) == int(quantity)

    replay = client.post("/v1/orders", json={**body, "quantity": int(quantity)}, headers=headers)
    assert replay.status_code == 201
    assert replay.headers["Idempotent-Replayed"] == "true"
    assert replay.json() == order
    assert client.get(f"/v1/events/{event['id']}").json()["remaining"] == 10 - int(quantity)


def test_order_rejects_non_integer_or_out_of_range_quantity(client: TestClient, event: dict) -> None:
    for quantity in (1.5, "1", True, 0.0, 11.0):
        response = client.post("/v1/orders", json={
            "eventId": event["id"], "quantity": quantity, "buyerEmail": "buyer@example.com",
        })
        assert response.status_code == 422, (quantity, response.text)

    assert client.get(f"/v1/events/{event['id']}").json()["remaining"] == 3


def test_created_order_contains_its_tickets(client: TestClient, event: dict) -> None:
    response = client.post("/v1/orders", json={
        "eventId": event["id"],
        "quantity": 2,
        "buyerEmail": "buyer@example.com",
    })

    assert response.status_code == 201
    order = response.json()
    tickets = order["tickets"]
    assert isinstance(tickets, list)
    assert len(tickets) == 2
    assert len({ticket["id"] for ticket in tickets}) == 2
    assert len({ticket["code"] for ticket in tickets}) == 2
    for ticket in tickets:
        assert ticket["orderId"] == order["id"]
        assert ticket["eventId"] == event["id"]
        assert ticket["status"] == "valid"
        assert ticket["code"]

    listed = client.get(f"/v1/orders/{order['id']}/tickets")
    assert listed.status_code == 200
    assert listed.json()["data"] == tickets


@pytest.mark.parametrize("version", [1, 2])
def test_price_bounds_on_creation_and_update(client: TestClient, event_data: dict, version: int) -> None:
    limit = 214_748_364
    data = {**event_data, "capacity": 10}
    if version == 2:
        data["name"] = data.pop("title")
        data["price"] = {"amount": limit, "currency": "EUR"}
    else:
        data["price"] = limit

    created = client.post(f"/v{version}/events", json=data)
    assert created.status_code == 201
    event = created.json()

    order = client.post("/v1/orders", json={
        "eventId": event["id"], "quantity": 10, "buyerEmail": "buyer@example.com",
    })
    assert order.status_code == 201
    assert order.json()["total"] == 2_147_483_640

    for invalid_price in (limit + 1, 2**63):
        price = {"amount": invalid_price, "currency": "EUR"} if version == 2 else invalid_price
        response = client.post(f"/v{version}/events", json={**data, "price": price})
        assert response.status_code == 422
        assert response.headers["content-type"].startswith("application/problem+json")

        path = f"/v{version}/events/{event['id']}"
        etag = client.get(path).headers["ETag"]
        response = client.patch(path, json={"price": price}, headers={"If-Match": etag})
        assert response.status_code == 422


def test_legacy_price_cannot_overflow_order_total(client: TestClient, event: dict, database: Database) -> None:
    database.run("UPDATE events SET price_cents = ? WHERE id = ?", (2**62, event["id"]))

    response = client.post("/v1/orders", json={
        "eventId": event["id"], "quantity": 2, "buyerEmail": "buyer@example.com",
    })

    assert response.status_code == 409
    assert client.get(f"/v1/events/{event['id']}").json()["remaining"] == 3
    assert database.get("SELECT COUNT(*) AS count FROM orders") == {"count": 0}


@pytest.mark.parametrize("version", [1, 2])
def test_event_accepts_integral_json_numbers(client: TestClient, event_data: dict, version: int) -> None:
    data = {**event_data, "capacity": 10.0, "price": 214_748_364.0}
    if version == 2:
        data["name"] = data.pop("title")
        data["price"] = {"amount": 214_748_364.0, "currency": "EUR"}

    created = client.post(f"/v{version}/events", json=data)
    assert created.status_code == 201
    event = created.json()
    assert event["capacity"] == 10
    assert type(event["capacity"]) is int
    price = event["price"] if version == 1 else event["price"]["amount"]
    assert price == 214_748_364
    assert type(price) is int

    path = f"/v{version}/events/{event['id']}"
    price = 1.0 if version == 1 else {"amount": 1.0, "currency": "EUR"}
    updated = client.patch(path, json={"capacity": 5.0, "price": price}, headers={"If-Match": created.headers["ETag"]})
    assert updated.status_code == 200
    assert updated.json()["capacity"] == 5
    price = updated.json()["price"] if version == 1 else updated.json()["price"]["amount"]
    assert price == 1
    assert type(price) is int


@pytest.mark.parametrize("version", [1, 2])
def test_event_rejects_non_integer_or_out_of_range_numbers(client: TestClient, event_data: dict, version: int) -> None:
    data = event_data.copy()
    if version == 2:
        data["name"] = data.pop("title")
        data["price"] = {"amount": 1000, "currency": "EUR"}
    created = client.post(f"/v{version}/events", json=data)
    assert created.status_code == 201
    path = f"/v{version}/events/{created.json()['id']}"

    for field, invalid_values in (("capacity", (1.5, "1", True, 100_001.0)), ("price", (1.5, "1", True, 214_748_365.0))):
        for value in invalid_values:
            invalid = {"amount": value, "currency": "EUR"} if version == 2 and field == "price" else value
            response = client.post(f"/v{version}/events", json={**data, field: invalid})
            assert response.status_code == 422, (field, value, response.text)
            response = client.patch(path, json={field: invalid}, headers={"If-Match": created.headers["ETag"]})
            assert response.status_code == 422, (field, value, response.text)
