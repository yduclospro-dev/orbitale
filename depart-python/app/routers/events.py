"""Couche routes : traduit HTTP <-> appels de service. Aucune règle métier ici."""

from uuid import UUID

from fastapi import APIRouter, Response
from fastapi.responses import JSONResponse

from ..schemas import EventCreate, EventPatch
from ..services.events import EventsService, to_event


def make_router(service: EventsService) -> APIRouter:
    router = APIRouter(prefix="/v1/events", tags=["Événements"])

    @router.get("")
    def list_events():
        return {"data": [to_event(e) for e in service.list()]}

    @router.get("/{event_id}")
    def get_event(event_id: UUID):
        return to_event(service.get(str(event_id)))

    @router.post("", status_code=201)
    def create_event(body: EventCreate):
        ev = service.create(body.model_dump())
        response = JSONResponse(to_event(ev), status_code=201)
        response.headers["Location"] = f"/v1/events/{ev['id']}"
        return response

    @router.patch("/{event_id}")
    def update_event(event_id: UUID, body: EventPatch):
        return to_event(service.update(str(event_id), body.model_dump(exclude_unset=True)))

    @router.delete("/{event_id}", status_code=204)
    def delete_event(event_id: UUID):
        service.remove(str(event_id))
        return Response(status_code=204)

    return router
