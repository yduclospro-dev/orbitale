"""Routes des commandes et billets (TP en autonomie)."""

from uuid import UUID

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from ..schemas import OrderCreate, OrderPatch
from ..services.orders import OrdersService


def make_router(service: OrdersService) -> APIRouter:
    router = APIRouter(prefix="/v1", tags=["Commandes"])

    @router.post("/orders", status_code=201)
    def create_order(body: OrderCreate):
        order = service.create(str(body.eventId), body.quantity, body.buyerEmail)
        response = JSONResponse(order, status_code=201)
        response.headers["Location"] = f"/v1/orders/{order['id']}"

        return response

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
