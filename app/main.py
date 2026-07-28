from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.api.routes import admins, analytics, chats, knowledge_items, operations, questions
from app.core.config import settings
from app.core.database import engine
from app.core.logging import configure_logging

configure_logging()

app = FastAPI(title="Telegram Support Knowledge System", version="0.1.0")
app.include_router(knowledge_items.router)
app.include_router(questions.router)
app.include_router(analytics.router)
app.include_router(admins.router)
app.include_router(chats.router)
app.include_router(operations.router)


@app.on_event("startup")
def validate_security_settings() -> None:
    token = settings.owner_api_token or settings.admin_secret_token
    if not token or token == "change-me":
        raise RuntimeError("Set OWNER_API_TOKEN (or a non-default ADMIN_SECRET_TOKEN)")


@app.exception_handler(ValueError)
def value_error_handler(_: Request, exc: ValueError) -> JSONResponse:
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.exception_handler(IntegrityError)
def integrity_error_handler(_: Request, __: IntegrityError) -> JSONResponse:
    return JSONResponse(status_code=409, content={"detail": "database constraint conflict"})


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready")
def readiness() -> dict[str, str]:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return {"status": "ready", "database": "ok"}
