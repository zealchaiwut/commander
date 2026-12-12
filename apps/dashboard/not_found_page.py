"""Styled 404 page for browsers; JSON stays for API callers (issue #2845)."""
from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import HTMLResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Not found · Commander</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>body{font:15px/1.5 Inter,-apple-system,system-ui,sans-serif;color:#18181B;background:#FAFAFA;
display:flex;min-height:100vh;align-items:center;justify-content:center;margin:0}
main{text-align:center;padding:24px}h1{font-size:44px;margin:0 0 8px}p{color:#52525B;margin:0 0 20px}
a{display:inline-block;padding:8px 16px;border-radius:6px;background:#18181B;color:#fff;text-decoration:none}
a:focus-visible{outline:2px solid #3b82f6;outline-offset:2px}</style></head>
<body><main><h1>404</h1><p>That page does not exist.</p><a href="/">Back to Overview</a></main></body></html>"""


def wants_html(request: Request) -> bool:
    path = request.url.path
    if path.startswith(("/api/", "/static/", "/events")):
        return False
    return "text/html" in request.headers.get("accept", "")


async def _handle(request: Request, exc: StarletteHTTPException):
    if exc.status_code == 404 and wants_html(request):
        return HTMLResponse(_PAGE, status_code=404)
    return await http_exception_handler(request, exc)


def register(app: FastAPI) -> None:
    app.add_exception_handler(404, _handle)
