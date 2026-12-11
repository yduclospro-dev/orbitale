"""Couche service des commandes et billets (TP en autonomie)."""

import secrets
import uuid

from ..db import Database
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
    def __init__(self, db: Database):
        self.db = db

    def create(self, event_id: str, quantity: int, buyer_email: str) -> dict:
        if type(quantity) is not int or not 1 <= quantity <= 10:
            raise ValueError("La quantité doit être comprise entre 1 et 10")

        with self.db.tx() as tx:
            event = tx.get("SELECT * FROM events WHERE id = ?", (event_id,))
            if not event or event["status"] != "published":
                message = "L'événement doit exister et être publié"
                raise Problem(422, "validation", "Requête invalide", message,
                              errors=[{"field": "eventId", "message": message}])

            reserved = tx.run(
                "UPDATE events SET sold = sold + ? WHERE id = ? AND capacity - sold >= ?",
                (quantity, event_id, quantity),
            )
            if not reserved:
                raise Problem(409, "conflict", "Conflit", "Il ne reste pas assez de places")

            order_id = str(uuid.uuid4())
            created_at = now()
            total = event["price_cents"] * quantity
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

            return {
                "id": order_id, "eventId": event_id, "quantity": quantity, "buyerEmail": buyer_email,
                "status": "confirmed", "total": total, "tickets": tickets, "createdAt": created_at,
            }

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
                "UPDATE events SET sold = sold - ?, updated_at = ? WHERE id = ? AND sold >= ?",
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
