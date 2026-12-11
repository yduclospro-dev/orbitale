"""Assemblage de l'application.
Lancement : uvicorn app.main:app --reload --port 3000"""

from fastapi import FastAPI, Request

from . import config
from .db import Database, PostgresDatabase
from .errors import Problem, install_handlers, problem_response, unexpected_response
from .routers import events as events_routes
from .routers import orders as orders_routes
from .services.events import EventsService
from .services.orders import OrdersService


def create_app(db_path: str | None = None) -> FastAPI:
    if db_path is None:
        db_path = config.DATABASE_URL or config.DATABASE_PATH
        if config.DATABASE_URL and not db_path.startswith(("postgres://", "postgresql://")):
            raise ValueError("DATABASE_URL doit utiliser postgres:// ou postgresql://")
    db = PostgresDatabase(db_path) if db_path.startswith(("postgres://", "postgresql://")) else Database(db_path)
    app = FastAPI(title="API Orbitale", version="0.3.0")
    install_handlers(app)  # toutes les erreurs au format Problem Details (RFC 9457)

    @app.middleware("http")
    async def json_obligatoire(request: Request, call_next):
        # 415 si un corps est envoyé sans être annoncé en JSON
        if request.method in ("POST", "PUT", "PATCH") and int(request.headers.get("content-length") or 0) > 0:
            if not request.headers.get("content-type", "").startswith("application/json"):
                return problem_response(request, Problem(415, "unsupported-media-type", "Type de contenu non supporté", "Envoie le corps en application/json"))
        return await call_next(request)

    @app.middleware("http")
    async def deprecation_v1(request: Request, call_next):
        path = request.url.path
        if path != "/v1/events" and not path.startswith("/v1/events/"):
            return await call_next(request)
        try:
            response = await call_next(request)
        except Exception as exc:
            response = unexpected_response(request, exc)
        response.headers["Deprecation"] = "@1796947200"
        response.headers["Sunset"] = "Wed, 30 Jun 2027 00:00:00 GMT"
        response.headers.append("Link", '</v2/events>; rel="successor-version"')
        return response

    @app.get("/health", include_in_schema=False)
    def health():
        return {"status": "ok"}

    events_service = EventsService(db)
    app.include_router(events_routes.make_router(events_service, version=1))
    app.include_router(events_routes.make_router(events_service, version=2))
    app.include_router(orders_routes.make_router(OrdersService(db)))
    return app


app = create_app()
