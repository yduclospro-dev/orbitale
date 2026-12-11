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
