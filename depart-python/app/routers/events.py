"""Couche routes : traduit HTTP <-> appels de service. Aucune règle métier ici."""

from urllib.request import parse_http_list
from uuid import UUID

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse

from ..errors import Problem
from ..schemas import EventCreate, EventPatch
from ..services.events import EventsService, to_event


def etag_of(event: dict) -> str:
    return f'"ev-{event["id"]}-v{event["version"]}"'


def make_router(service: EventsService) -> APIRouter:
    router = APIRouter(prefix="/v1/events", tags=["Événements"])

    @router.get("")
    def list_events():
        return {"data": [to_event(e) for e in service.list()]}

    @router.get("/{event_id}")
    def get_event(event_id: UUID, request: Request, response: Response):
        ev = service.get(str(event_id))
        etag = etag_of(ev)
        for header in request.headers.getlist("if-none-match"):
            for candidate in parse_http_list(header):
                candidate = candidate.strip()
                if candidate == "*" or candidate.removeprefix("W/") == etag:
                    return Response(status_code=304, headers={"ETag": etag})
        response.headers["ETag"] = etag
        return to_event(ev)

    @router.post("", status_code=201)
    def create_event(body: EventCreate):
        ev = service.create(body.model_dump())
        response = JSONResponse(to_event(ev), status_code=201)
        response.headers["Location"] = f"/v1/events/{ev['id']}"
        response.headers["ETag"] = etag_of(ev)
        return response

    @router.patch("/{event_id}")
    def update_event(event_id: UUID, body: EventPatch, request: Request, response: Response):
        headers = request.headers.getlist("if-match")
        if not headers:
            raise Problem(428, "precondition-required", "Précondition requise", "L'en-tête If-Match est obligatoire")

        candidates = [candidate.strip() for header in headers for candidate in parse_http_list(header)]
        prefix = f'"ev-{event_id}-v'
        versions = {
            candidate[len(prefix):-1]
            for candidate in candidates
            if candidate.startswith(prefix) and candidate.endswith('"')
        }
        expected_versions = None if candidates == ["*"] else versions
        ev, updated = service.update(str(event_id), body.model_dump(exclude_unset=True), expected_versions)
        if not updated:
            raise Problem(
                412, "precondition-failed", "Précondition échouée", "La version de l'événement a changé",
                headers={"ETag": etag_of(ev)},
            )
        response.headers["ETag"] = etag_of(ev)
        return to_event(ev)

    @router.delete("/{event_id}", status_code=204)
    def delete_event(event_id: UUID):
        service.remove(str(event_id))
        return Response(status_code=204)

    return router
