"""FastAPI application factory: JSON API under /api and the static UI at /."""

from __future__ import annotations

import logging
from pathlib import Path

from databricks.sdk.errors import DatabricksError
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from execution_memory.api.jobs import JobBusy, JobManager
from execution_memory.api.routes import build_router
from execution_memory.demo.runner import DemoRunner
from execution_memory.services.container import Services
from execution_memory.trust.policy import SelfVerificationError

logger = logging.getLogger(__name__)

_UI_DIR = Path(__file__).resolve().parent.parent / "ui"


def create_app(services: Services) -> FastAPI:
    app = FastAPI(title="Execution Memory Lab")
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(services.settings.allowed_hosts))

    @app.exception_handler(JobBusy)
    def busy(_request: Request, error: JobBusy) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=409)

    @app.exception_handler(SelfVerificationError)
    def self_check(_request: Request, error: SelfVerificationError) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=422)

    @app.exception_handler(DatabricksError)
    def databricks_error(_request: Request, error: DatabricksError) -> JSONResponse:
        logger.error("Databricks API call failed: %s", type(error).__name__)
        return JSONResponse({"detail": f"{type(error).__name__}: {error}"}, status_code=502)

    runner = DemoRunner(services)
    app.include_router(build_router(services, runner, JobManager(runner)))
    app.mount("/", StaticFiles(directory=_UI_DIR, html=True), name="ui")
    return app
