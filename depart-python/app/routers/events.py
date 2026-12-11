"""Couche routes : traduit HTTP <-> appels de service. Aucune règle métier ici."""

import base64
import binascii
import json
import re
import xml.etree.ElementTree as ET
from datetime import date, datetime, time, timezone
from email.message import Message
from typing import Annotated, Literal
from urllib.parse import urlencode
from urllib.request import parse_http_list
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BeforeValidator

from ..errors import Problem
from ..schemas import EventCreate, EventCreateV2, EventPatch, EventPatchV2
from ..services.events import EventsService, from_v2, iso, to_event, to_v2


def etag_of(event: dict, media_type: str = "application/json", api_version: Literal[1, 2] = 1) -> str:
    suffix = "-api2" if api_version == 2 else ""
    if media_type == "application/xml":
        suffix += "-xml"
    return f'"ev-{event["id"]}-v{event["version"]}{suffix}"'


def event_media_type(request: Request, allow_xml: bool = True) -> str:
    accepts = request.headers.getlist("accept")
    if not accepts:
        return "application/json"

    matches = {"application/json": ((-1, -1), 0.0)}
    if allow_xml:
        matches["application/xml"] = ((-1, -1), 0.0)
    for header in accepts:
        for item in parse_http_list(header):
            message = Message()
            message["Content-Type"] = item
            media_range = message.get_content_type().lower()
            quality = 1.0
            quality_seen = False
            parameters = 0
            valid = True
            params = message.get_params()
            if params is None:
                continue
            for name, value in params[1:]:
                if name.lower() == "q":
                    if quality_seen or not isinstance(value, str) or not re.fullmatch(r"(?:0(?:\.\d{0,3})?|1(?:\.0{0,3})?)", value, re.ASCII):
                        valid = False
                        break
                    quality = float(value)
                    quality_seen = True
                elif not quality_seen:
                    if name.lower() != "charset" or not isinstance(value, str) or value.lower() != "utf-8":
                        valid = False
                        break
                    parameters += 1
            if not valid:
                continue
            for media_type in matches:
                specificity = 2 if media_range == media_type else 1 if media_range == "application/*" else 0 if media_range == "*/*" else -1
                rank = (specificity, parameters)
                if specificity >= 0 and (rank > matches[media_type][0] or
                                         (rank == matches[media_type][0] and quality > matches[media_type][1])):
                    matches[media_type] = (rank, quality)

    selected = max(matches, key=lambda media_type: matches[media_type][1])
    if matches[selected][1] == 0:
        raise Problem(406, "not-acceptable", "Format non acceptable",
                      "Formats disponibles : application/json et application/xml",
                      headers={"Vary": "Accept"})
    return selected


def event_xml(event: dict) -> str:
    def append_fields(parent: ET.Element, fields: dict) -> None:
        for name, value in fields.items():
            element = ET.SubElement(parent, name)
            if isinstance(value, dict):
                append_fields(element, value)
            elif value is None:
                element.set("xmlns:xsi", "http://www.w3.org/2001/XMLSchema-instance")
                element.set("xsi:nil", "true")
            else:
                text = str(value)
                if any(not (ord(char) in (9, 10, 13) or 0x20 <= ord(char) <= 0xD7FF or
                           0xE000 <= ord(char) <= 0xFFFD or 0x10000 <= ord(char) <= 0x10FFFF)
                       for char in text):
                    raise Problem(406, "not-acceptable", "Format non acceptable",
                                  "Cet événement contient des caractères incompatibles avec XML",
                                  headers={"Vary": "Accept"})
                element.text = text

    root = ET.Element("event")
    append_fields(root, event)
    return ET.tostring(root, encoding="unicode").replace("\r", "&#13;")


def parse_query_limit(value: str) -> int:
    if not value.isascii() or not value.isdecimal():
        raise ValueError("Nombre entier attendu")
    return int(value)


def parse_query_date(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value)
        if parsed.utcoffset() is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except (ValueError, OverflowError):
        raise ValueError("Date ISO 8601 attendue") from None


def parse_query_end(value: str) -> datetime:
    try:
        day = date.fromisoformat(value)
    except ValueError:
        return parse_query_date(value)
    return datetime.combine(day, time.max, tzinfo=timezone.utc)


def decode_cursor(cursor: str) -> tuple[str, str]:
    try:
        payload = base64.b64decode(cursor + "=" * (-len(cursor) % 4), altchars=b"-_", validate=True)
        position = json.loads(payload)
        if not isinstance(position, list) or len(position) != 2 or not all(isinstance(item, str) for item in position):
            raise ValueError("Position invalide")
        starts_at, event_id = position
        date = datetime.fromisoformat(starts_at)
        if date.utcoffset() is None or iso(date) != starts_at or str(UUID(event_id)) != event_id:
            raise ValueError("Position invalide")
        return starts_at, event_id
    except (ValueError, binascii.Error):
        message = "Curseur invalide"
        raise Problem(422, "validation", "Paramètres invalides", message,
                      errors=[{"field": "cursor", "message": message}]) from None


def prepare_page(
    service: EventsService, limit: int, cursor: str | None = None, status: str | None = None,
    from_date: datetime | None = None, to: datetime | None = None, q: str | None = None,
    sort: Literal["startsAt", "-startsAt"] = "startsAt",
) -> tuple[list[dict], str | None]:
    position = decode_cursor(cursor) if cursor is not None else None
    events = service.list(
        limit + 1, after=position, status=status, starts_from=from_date, starts_to=to,
        q=q, descending=sort == "-startsAt",
    )
    page = events[:limit]
    if len(events) <= limit:
        return page, None
    last = page[-1]
    position = json.dumps([last["starts_at"], last["id"]], separators=(",", ":")).encode("utf-8")
    return page, base64.urlsafe_b64encode(position).decode("ascii").rstrip("=")


def make_router(service: EventsService, version: Literal[1, 2] = 1) -> APIRouter:
    path = f"/v{version}/events"
    router = APIRouter(prefix=path, tags=["Événements"])
    represent = to_event if version == 1 else to_v2

    @router.get("", deprecated=version == 1)
    def list_events(
        request: Request,
        response: Response,
        limit: Annotated[int, Query(ge=1, le=100), BeforeValidator(parse_query_limit)] = 20,
        cursor: Annotated[str | None, Query(min_length=1, max_length=200, pattern=r"^[A-Za-z0-9_-]+={0,2}$")] = None,
        status: Literal["draft", "published", "cancelled"] | None = None,
        from_date: Annotated[datetime | None, Query(alias="from"), BeforeValidator(parse_query_date)] = None,
        to: Annotated[datetime | None, Query(), BeforeValidator(parse_query_end)] = None,
        q: Annotated[str | None, Query(min_length=1, max_length=60)] = None,
        sort: Literal["startsAt", "-startsAt"] = "startsAt",
    ):
        events, next_cursor = prepare_page(service, limit, cursor, status, from_date, to, q, sort)
        if next_cursor is not None:
            params = [(name, value) for name, value in request.query_params.multi_items() if name != "cursor"]
            params.append(("cursor", next_cursor))
            response.headers["Link"] = f'<{request.url.path}?{urlencode(params)}>; rel="next"'
        return {
            "data": [represent(event) for event in events],
            "page": {"limit": limit, "nextCursor": next_cursor},
        }

    @router.get("/{event_id}", deprecated=version == 1)
    def get_event(event_id: UUID, request: Request, response: Response):
        ev = service.get(str(event_id))
        media_type = event_media_type(request)
        representation = represent(ev)
        xml = None
        if media_type == "application/xml":
            try:
                xml = event_xml(representation)
            except Problem as xml_error:
                try:
                    media_type = event_media_type(request, allow_xml=False)
                except Problem:
                    raise xml_error from None
        etag = etag_of(ev, media_type, version)
        headers = {"ETag": etag, "Vary": "Accept"}
        for header in request.headers.getlist("if-none-match"):
            for candidate in parse_http_list(header):
                candidate = candidate.strip()
                if candidate == "*" or candidate.removeprefix("W/") == etag:
                    return Response(status_code=304, headers=headers)
        if xml is not None:
            return Response(content=xml, media_type=media_type, headers=headers)
        response.headers.update(headers)
        return representation

    def create_event(data: dict):
        ev = service.create(data)
        response = JSONResponse(represent(ev), status_code=201)
        response.headers["Location"] = f"{path}/{ev['id']}"
        response.headers["ETag"] = etag_of(ev, api_version=version)
        return response

    def update_event(event_id: UUID, data: dict, request: Request, response: Response):
        headers = request.headers.getlist("if-match")
        if not headers:
            raise Problem(428, "precondition-required", "Précondition requise", "L'en-tête If-Match est obligatoire")

        candidates = [candidate.strip() for header in headers for candidate in parse_http_list(header)]
        prefix = f'"ev-{event_id}-v'
        versions = set()
        for candidate in candidates:
            if candidate.startswith(prefix) and candidate.endswith('"'):
                candidate_version = candidate[len(prefix):-1].removesuffix("-xml")
                if version == 2:
                    if not candidate_version.endswith("-api2"):
                        continue
                    candidate_version = candidate_version.removesuffix("-api2")
                versions.add(candidate_version)
        expected_versions = None if candidates == ["*"] else versions
        ev, updated = service.update(str(event_id), data, expected_versions)
        if not updated:
            raise Problem(
                412, "precondition-failed", "Précondition échouée", "La version de l'événement a changé",
                headers={"ETag": etag_of(ev, api_version=version)},
            )
        response.headers["ETag"] = etag_of(ev, api_version=version)
        return represent(ev)

    if version == 1:
        @router.post("", status_code=201, deprecated=True)
        def create_event_v1(body: EventCreate):
            return create_event(body.model_dump())

        @router.patch("/{event_id}", deprecated=True)
        def update_event_v1(event_id: UUID, body: EventPatch, request: Request, response: Response):
            return update_event(event_id, body.model_dump(exclude_unset=True), request, response)
    else:
        @router.post("", status_code=201)
        def create_event_v2(body: EventCreateV2):
            return create_event(from_v2(body.model_dump()))

        @router.patch("/{event_id}")
        def update_event_v2(event_id: UUID, body: EventPatchV2, request: Request, response: Response):
            return update_event(event_id, from_v2(body.model_dump(exclude_unset=True)), request, response)

    @router.delete("/{event_id}", status_code=204, deprecated=version == 1)
    def delete_event(event_id: UUID):
        service.remove(str(event_id))
        return Response(status_code=204)

    return router
