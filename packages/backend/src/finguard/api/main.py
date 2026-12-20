import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from finguard.api.analysis import router as analysis_router
from finguard.api.case_management import router as case_management_router
from finguard.api.documents import router as documents_router
from finguard.api.extractions import router as extractions_router
from finguard.api.privacy import router as privacy_router
from finguard.api.reconciliation import router as reconciliation_router
from finguard.api.reviews import router as reviews_router
from finguard.api.validations import router as validations_router
from finguard.api.workspaces import router as workspaces_router
from finguard.config import get_settings
from finguard.database import check_database, dispose_database
from finguard.logging import configure_logging

configure_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    dispose_database()


app = FastAPI(title="FinGuard API", version="0.1.0", lifespan=lifespan)
app.include_router(case_management_router)
app.include_router(documents_router)
app.include_router(extractions_router)
app.include_router(validations_router)
app.include_router(reconciliation_router)
app.include_router(privacy_router)
app.include_router(analysis_router)
app.include_router(reviews_router)
app.include_router(workspaces_router)


@app.exception_handler(Exception)
async def unexpected_error_handler(_: Request, exc: Exception) -> JSONResponse:
    logger.error("Unhandled request error", extra={"error_type": type(exc).__name__})
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


@app.get("/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready", tags=["system"])
def readiness() -> JSONResponse:
    try:
        check_database()
    except SQLAlchemyError as exc:
        logger.warning("Readiness check failed", extra={"error_type": type(exc).__name__})
        return JSONResponse(status_code=503, content={"status": "unavailable"})
    return JSONResponse(status_code=200, content={"status": "ok"})


@app.get("/api/v1", tags=["system"])
def api_version() -> dict[str, str]:
    return {"name": get_settings().app_name, "version": "v1"}
