import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.database import Base, engine
from app.routers.decisions import router as decisions_router


logger = logging.getLogger(__name__)
INDEX_FILE = Path(__file__).parent / "static" / "index.html"


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="AI Decision Justification Tracker",
    description="Record business decisions and learn from measured outcomes.",
    version="1.0.0",
    lifespan=lifespan,
)
app.include_router(decisions_router)


@app.get("/", include_in_schema=False)
def home() -> FileResponse:
    return FileResponse(INDEX_FILE, media_type="text/html")


@app.get("/health", tags=["health"])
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
