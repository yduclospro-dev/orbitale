"""Couche service : les règles métier des événements, sans rien savoir de FastAPI ni de HTTP."""

import uuid
from datetime import datetime, timezone

from ..db import Database
from ..errors import Problem, not_found


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def to_event(ev: dict) -> dict:
    """Représentation exposée par l'API (contrat) ≠ ligne en base (snake_case, colonnes internes)."""
    return {
        "id": ev["id"], "title": ev["title"], "description": ev["description"], "venue": ev["venue"],
        "startsAt": ev["starts_at"], "capacity": ev["capacity"], "remaining": ev["capacity"] - ev["sold"],
        "price": ev["price_cents"], "currency": ev["currency"], "status": ev["status"],
        "createdAt": ev["created_at"], "updatedAt": ev["updated_at"],
    }


class EventsService:
    def __init__(self, db: Database):
        self.db = db

    def list(self) -> list[dict]:
        return self.db.all("SELECT * FROM events ORDER BY starts_at, id LIMIT 100")

    def get(self, event_id: str) -> dict:
        ev = self.db.get("SELECT * FROM events WHERE id = ?", (event_id,))
        if not ev:
            raise not_found("Événement")
        return ev

    def create(self, data: dict) -> dict:
        event_id = str(uuid.uuid4())
        normalized_starts_at = iso(data["startsAt"])
        created_at = now()
        self.db.run(
            "INSERT INTO events (id, title, description, venue, starts_at, capacity, sold, price_cents, currency, status, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                event_id,
                data["title"],
                data["description"],
                data["venue"],
                normalized_starts_at,
                data["capacity"],
                0,  # sold
                data["price"],
                "EUR",
                data["status"],
                created_at,
                created_at,
            ),
        )
        return self.get(event_id)

    def update(self, event_id: str, patch: dict, expected_versions: set[str] | None) -> tuple[dict, bool]:
        columns = {
            "title": "title",
            "description": "description",
            "venue": "venue",
            "startsAt": "starts_at",
            "capacity": "capacity",
            "price": "price_cents",
            "status": "status",
        }
        if not patch:
            raise ValueError("Au moins un champ doit être fourni")

        assignments = []
        values = []
        for field, value in patch.items():
            column = columns[field]
            assignments.append(f"{column} = ?")
            values.append(iso(value) if field == "startsAt" else value)

        assignments.append("updated_at = ?")
        assignments.append("version = version + 1")
        with self.db.tx():
            event = self.get(event_id)
            if expected_versions is not None and str(event["version"]) not in expected_versions:
                return event, False
            if "capacity" in patch and patch["capacity"] < event["sold"]:
                raise Problem(
                    409,
                    "conflict",
                    "Conflit",
                    "La capacité ne peut pas être inférieure au nombre de billets vendus",
                )
            values.extend((now(), event_id, event["version"]))
            updated = self.db.run(
                f"UPDATE events SET {', '.join(assignments)} WHERE id = ? AND version = ?",
                tuple(values),
            )
            return self.get(event_id), bool(updated)

    def remove(self, event_id: str) -> None:
        with self.db.tx():
            event = self.get(event_id)
            references = self.db.get(
                "SELECT 1 FROM orders WHERE event_id = ? "
                "UNION ALL SELECT 1 FROM tickets WHERE event_id = ? LIMIT 1",
                (event_id, event_id),
            )
            if event["sold"] > 0 or references:
                raise Problem(
                    409,
                    "conflict",
                    "Conflit",
                    "L'événement a des billets vendus, des commandes ou des billets associés",
                )
            self.db.run("DELETE FROM events WHERE id = ?", (event_id,))
