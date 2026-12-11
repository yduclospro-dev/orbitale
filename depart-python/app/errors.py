"""Erreurs au format RFC 9457 « Problem Details » et gestionnaires FastAPI centralisés."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.routing import Match

PROBLEM_BASE = "https://api.orbitale.test/problems/"
log = logging.getLogger("orbitale")


class Problem(Exception):
    def __init__(self, status: int, slug: str, title: str, detail: str | None = None, headers: dict | None = None, **extra):
        self.status, self.slug, self.title, self.detail = status, slug, title, detail
        self.headers = headers or {}
        self.extra = extra


def not_found(what: str) -> Problem:
    return Problem(404, "not-found", "Ressource introuvable", f"{what} introuvable")


def problem_response(request: Request, p: Problem) -> JSONResponse:
    body = {"type": PROBLEM_BASE + p.slug, "title": p.title, "status": p.status}
    if p.detail:
        body["detail"] = p.detail
    body["instance"] = str(request.url.path) + (f"?{request.url.query}" if request.url.query else "")
    body.update(p.extra)
    return JSONResponse(body, status_code=p.status, headers=p.headers, media_type="application/problem+json")


def unexpected_response(request: Request, exc: Exception) -> JSONResponse:
    log.error("Erreur inattendue sur %s %s", request.method, request.url.path, exc_info=exc)
    return problem_response(request, Problem(500, "internal", "Erreur interne", "Une erreur inattendue est survenue"))


def _field(loc) -> str:
    # loc = ("body", "title") ou ("query", "limit")
    parts = [str(x) for x in loc[1:]] if len(loc) > 1 else [str(x) for x in loc]
    return ".".join(parts) or "(corps)"


def install_handlers(app: FastAPI) -> None:
    @app.exception_handler(Problem)
    async def _problem(request: Request, exc: Problem):
        return problem_response(request, exc)

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError):
        errors = exc.errors()
        if any(e.get("type") == "json_invalid" for e in errors):
            return problem_response(request, Problem(400, "malformed-json", "JSON mal formé", "Le corps de la requête n'est pas un JSON valide"))
        if any(e["loc"][0] == "path" for e in errors):
            return problem_response(request, Problem(400, "bad-request", "Paramètre invalide", "L'identifiant doit être un UUID valide"))
        where = "Paramètres invalides" if all(e["loc"][0] == "query" for e in errors) else "Requête invalide"
        return problem_response(
            request,
            Problem(422, "validation", where, "La requête ne respecte pas le contrat",
                    errors=[{"field": _field(e["loc"]), "message": e["msg"]} for e in errors]),
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException):
        if exc.status_code == 405:
            # Starlette ne liste que les méthodes de la première route trouvée : on les rassemble toutes
            allowed = set()
            for route in request.app.router.routes:
                match, _ = route.matches(request.scope)
                if match in (Match.FULL, Match.PARTIAL) and getattr(route, "methods", None):
                    allowed |= route.methods
            p = Problem(405, "method-not-allowed", "Méthode non autorisée", f"{request.method} n'est pas disponible sur cette ressource",
                        headers={"Allow": ", ".join(sorted(allowed))})
        elif exc.status_code == 404:
            p = not_found(f"Route {request.method} {request.url.path}")
        else:
            p = Problem(exc.status_code, "http-error", str(exc.detail))
        return problem_response(request, p)

    @app.exception_handler(Exception)
    async def _unexpected(request: Request, exc: Exception):
        # On journalise côté serveur, on ne divulgue rien au client (S12)
        return unexpected_response(request, exc)
