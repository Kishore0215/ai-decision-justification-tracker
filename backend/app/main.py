import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from .database import Base, engine
from .routers.decisions import router as decisions_router


logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="AI Decision Justification Tracker",
    description="Record business decisions and learn from measured outcomes.",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    redoc_url=None,
)
app.include_router(decisions_router)


@app.get("/api/health", tags=["health"])
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.exception_handler(SQLAlchemyError)
def database_error_handler(
    request: Request, error: SQLAlchemyError
) -> JSONResponse:
    logger.error(
        "Database request failed at %s (%s).",
        request.url.path,
        type(error).__name__,
    )
    return JSONResponse(
        status_code=503,
        content={
            "detail": (
                "The database operation failed. Check the configured "
                "PostgreSQL connection."
            )
        },
    )
