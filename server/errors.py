"""
Global exception handlers — prevents internal details from leaking to clients.
"""

import logging

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from config import cfg

logger = logging.getLogger(__name__)


async def integrity_error_handler(request, exc):
    """
    Integrity Error: Duplicate username, FK violation, etc.
    Yield 409 Conflict.
    """
    # Do NOT log str(exc), will leak SQL!
    logger.warning("IntegrityError on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=409, content={"detail": "Resource conflict"})


async def global_exception_handler(request, exc):
    """Final layer. Catch all errors. Never expose internals to client."""
    if cfg.app.verbose:
        logger.exception("Unhandled exception")
    else:
        logger.error("Unhandled %s on %s %s", type(exc).__name__, request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(IntegrityError, integrity_error_handler)
    app.add_exception_handler(Exception, global_exception_handler)
