"""Routes des commandes et billets (TP en autonomie)."""

import re
from uuid import UUID

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from ..errors import Problem
from ..schemas import OrderCreate, OrderPatch
from ..services.orders import OrdersService


def make_router(service: OrdersService) -> APIRouter:
    router = APIRouter(prefix="/v1", tags=["Commandes"])

    @router.post("/orders", status_code=201)
    def create_order(body: OrderCreate, request: Request):
        keys = request.headers.getlist("idempotency-key")
        if len(keys) > 1 or (keys and not re.fullmatch(r"[A-Za-z0-9-]{8,64}", keys[0])):
            raise Problem(400, "bad-request", "Clé d'idempotence invalide",
                          "La clé doit contenir 8 à 64 lettres, chiffres ou tirets")

        status, headers, order, replayed = service.create(
            str(body.eventId), body.quantity, body.buyerEmail, keys[0] if keys else None,
        )
        if replayed:
            headers["Idempotent-Replayed"] = "true"
        return JSONResponse(order, status_code=status, headers=headers)

    @router.get("/orders/{order_id}")
    def get_order(order_id: UUID):
        return service.get(str(order_id))

    @router.patch("/orders/{order_id}")
    def cancel_order(order_id: UUID, body: OrderPatch):
        return service.cancel(str(order_id))

    @router.get("/orders/{order_id}/tickets")
    def list_order_tickets(order_id: UUID):
        return {"data": service.get(str(order_id))["tickets"]}

    @router.get("/tickets/{ticket_id}")
    def get_ticket(ticket_id: UUID):
        return service.get_ticket(str(ticket_id))

    return router
