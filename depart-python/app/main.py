"""Assemblage de l'application.
Lancement : uvicorn app.main:app --reload --port 3000"""

from fastapi import FastAPI, Request

from . import config
from .db import Database
from .errors import Problem, install_handlers, problem_response
from .routers import events as events_routes
from .routers import orders as orders_routes
from .services.events import EventsService
from .services.orders import OrdersService


def create_app(db_path: str = config.DATABASE_PATH) -> FastAPI:
    db = Database(db_path)
    app = FastAPI(title="API Orbitale", version="0.3.0")
    install_handlers(app)  # toutes les erreurs au format Problem Details (RFC 9457)

    @app.middleware("http")
    async def json_obligatoire(request: Request, call_next):
        # 415 si un corps est envoyé sans être annoncé en JSON
        if request.method in ("POST", "PUT", "PATCH") and int(request.headers.get("content-length") or 0) > 0:
            if not request.headers.get("content-type", "").startswith("application/json"):
                return problem_response(request, Problem(415, "unsupported-media-type", "Type de contenu non supporté", "Envoie le corps en application/json"))
        return await call_next(request)

    @app.get("/health", include_in_schema=False)
    def health():
        return {"status": "ok"}

    app.include_router(events_routes.make_router(EventsService(db)))
    app.include_router(orders_routes.make_router(OrdersService(db)))
    return app


app = create_app()
