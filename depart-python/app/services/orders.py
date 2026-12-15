"""Couche service des commandes et billets (TP en autonomie)."""

import hashlib
import json
import secrets
import uuid

from ..config import MAX_ORDER_QUANTITY, MAX_ORDER_TOTAL_CENTS
from ..db import Database, PostgresDatabase
from ..errors import Problem, not_found
from .events import now


def ticket_code() -> str:
    """Code de billet lisible par une borne : ORB- suivi de 12 caractères hexadécimaux."""
    return "ORB-" + secrets.token_hex(6).upper()


def to_ticket(ticket: dict) -> dict:
    return {
        "id": ticket["id"], "orderId": ticket["order_id"], "eventId": ticket["event_id"],
        "code": ticket["code"], "status": ticket["status"], "usedAt": ticket["used_at"],
    }


class OrdersService:
    def __init__(self, db: Database | PostgresDatabase):
        self.db = db

    def create(
        self, event_id: str, quantity: int, buyer_email: str, idempotency_key: str | None = None,
    ) -> tuple[int, dict[str, str], dict, bool]:
        if type(quantity) is not int or not 1 <= quantity <= MAX_ORDER_QUANTITY:
            raise ValueError(f"La quantité doit être comprise entre 1 et {MAX_ORDER_QUANTITY}")

        request_body = {"eventId": event_id, "quantity": quantity, "buyerEmail": buyer_email}
        request_hash = hashlib.sha256(
            json.dumps(request_body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        ).hexdigest()

        with self.db.tx() as tx:
            if idempotency_key is not None:
                previous = tx.get(
                    "SELECT request_hash, status, headers, body FROM idempotency_keys WHERE idem_key = ? AND scope = ?",
                    (idempotency_key, buyer_email),
                )
                if previous:
                    if previous["request_hash"] != request_hash:
                        message = "Cette clé a déjà été utilisée pour une autre commande"
                        raise Problem(422, "idempotency-key-reused", "Clé d'idempotence déjà utilisée", message,
                                      errors=[{"field": "Idempotency-Key", "message": message}])
                    return previous["status"], json.loads(previous["headers"]), json.loads(previous["body"]), True

            event = tx.get("SELECT * FROM events WHERE id = ?", (event_id,))
            if not event or event["status"] != "published":
                message = "L'événement doit exister et être publié"
                raise Problem(422, "validation", "Requête invalide", message,
                              errors=[{"field": "eventId", "message": message}])

            total = event["price_cents"] * quantity
            if total > MAX_ORDER_TOTAL_CENTS:
                raise Problem(409, "conflict", "Conflit", "Le total de la commande dépasse la limite autorisée")

            reserved = tx.run(
                "UPDATE events SET sold = sold + ?, version = version + 1, updated_at = ? "
                "WHERE id = ? AND capacity - sold >= ?",
                (quantity, now(), event_id, quantity),
            )
            if not reserved:
                raise Problem(409, "conflict", "Conflit", "Il ne reste pas assez de places")

            order_id = str(uuid.uuid4())
            created_at = now()
            tx.run(
                "INSERT INTO orders (id, event_id, buyer_email, quantity, total_cents, currency, status, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (order_id, event_id, buyer_email, quantity, total, event["currency"], "confirmed", created_at),
            )

            tickets = []
            for _ in range(quantity):
                for _ in range(10):
                    code = ticket_code()
                    if not tx.get("SELECT id FROM tickets WHERE code = ?", (code,)):
                        break
                else:
                    raise RuntimeError("Impossible de générer un code de billet unique")
                ticket_id = str(uuid.uuid4())
                tx.run(
                    "INSERT INTO tickets (id, order_id, event_id, code, status) VALUES (?, ?, ?, ?, ?)",
                    (ticket_id, order_id, event_id, code, "valid"),
                )
                tickets.append({
                    "id": ticket_id, "orderId": order_id, "eventId": event_id,
                    "code": code, "status": "valid", "usedAt": None,
                })

            order = {
                "id": order_id, "eventId": event_id, "quantity": quantity, "buyerEmail": buyer_email,
                "status": "confirmed", "total": total, "tickets": tickets, "createdAt": created_at,
            }
            status = 201
            headers = {"Location": f"/v1/orders/{order_id}"}
            if idempotency_key is not None:
                tx.run(
                    "INSERT INTO idempotency_keys (idem_key, scope, request_hash, status, headers, body) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (idempotency_key, buyer_email, request_hash, status,
                     json.dumps(headers, ensure_ascii=False), json.dumps(order, ensure_ascii=False)),
                )
            return status, headers, order, False

    def get(self, order_id: str) -> dict:
        order = self.db.get("SELECT * FROM orders WHERE id = ?", (order_id,))
        if not order:
            raise not_found("Commande")
        tickets = self.db.all("SELECT * FROM tickets WHERE order_id = ? ORDER BY rowid", (order_id,))
        return {
            "id": order["id"], "eventId": order["event_id"], "quantity": order["quantity"],
            "buyerEmail": order["buyer_email"], "status": order["status"], "total": order["total_cents"],
            "tickets": [to_ticket(ticket) for ticket in tickets], "createdAt": order["created_at"],
        }

    def cancel(self, order_id: str) -> dict:
        with self.db.tx() as tx:
            order = self.get(order_id)
            if order["status"] == "cancelled":
                return order
            if order["status"] != "confirmed":
                raise Problem(409, "conflict", "Conflit", "La commande ne peut pas être annulée")
            if len(order["tickets"]) != order["quantity"]:
                raise RuntimeError("Le nombre de billets ne correspond pas à la commande")
            if any(ticket["status"] != "valid" or ticket["usedAt"] is not None for ticket in order["tickets"]):
                raise Problem(409, "conflict", "Conflit", "Un billet ne peut plus être annulé")

            released = tx.run(
                "UPDATE events SET sold = sold - ?, version = version + 1, updated_at = ? "
                "WHERE id = ? AND sold >= ?",
                (order["quantity"], now(), order["eventId"], order["quantity"]),
            )
            if not released:
                raise RuntimeError("Les places réservées ne correspondent pas à la commande")
            tx.run("UPDATE orders SET status = ? WHERE id = ?", ("cancelled", order_id))
            tx.run("UPDATE tickets SET status = ? WHERE order_id = ?", ("cancelled", order_id))
            return self.get(order_id)

    def get_ticket(self, ticket_id: str) -> dict:
        ticket = self.db.get("SELECT * FROM tickets WHERE id = ?", (ticket_id,))
        if not ticket:
            raise not_found("Billet")
        return to_ticket(ticket)
