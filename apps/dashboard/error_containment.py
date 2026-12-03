"""Innermost HTTP middleware that contains unhandled errors (issue #2229)."""
import logging

from fastapi import Request
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)


async def contain_unhandled_errors(request: Request, call_next):
    """Turn any unhandled error (e.g. ResponseValidationError during response
    serialization) into a 500 for this request only, so it cannot propagate
    through the nested BaseHTTPMiddleware stack and take the worker down."""
    try:
        return await call_next(request)
    except Exception:  # noqa: BLE001
        logger.exception("Unhandled error serving %s %s", request.method, request.url.path)
        return JSONResponse({"detail": "Internal Server Error"}, status_code=500)
