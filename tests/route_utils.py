"""Helpers for inspecting a FastAPI app's route table in tests.

Recent FastAPI releases keep ``app.include_router()`` results lazy: ``app.routes``
holds opaque ``_IncludedRouter`` entries instead of the flattened ``APIRoute``
list. These helpers walk both shapes so route-registration tests see every
route regardless of the installed FastAPI version.
"""
from __future__ import annotations


def iter_routes(routes, prefix: str = ""):
    """Yield ``(full_path, route)`` for every concrete route under ``routes``."""
    for route in routes:
        inner = getattr(route, "original_router", None)
        if inner is not None:
            ctx = getattr(route, "include_context", None)
            sub = prefix + (getattr(ctx, "prefix", "") or "")
            yield from iter_routes(inner.routes, sub)
            continue
        path = getattr(route, "path", None)
        if path is not None:
            yield prefix + path, route


def route_method_paths(app) -> set[tuple[str, str]]:
    """Return the set of ``(METHOD, path)`` registered on ``app``."""
    out: set[tuple[str, str]] = set()
    for path, route in iter_routes(app.routes):
        for method in getattr(route, "methods", None) or ():
            out.add((method.upper(), path))
    return out


def find_routes(app, path: str, method: str | None = None) -> list:
    """Return concrete routes on ``app`` matching ``path`` (and ``method``)."""
    return [
        r for p, r in iter_routes(app.routes)
        if p == path and (method is None or method in (getattr(r, "methods", None) or ()))
    ]


def flat_routes(app) -> list:
    """Concrete routes on ``app`` as objects exposing full ``path``, ``methods``, ``endpoint``."""
    from types import SimpleNamespace

    return [
        SimpleNamespace(
            path=p,
            methods=getattr(r, "methods", None),
            endpoint=getattr(r, "endpoint", None),
            name=getattr(r, "name", None),
            route=r,
        )
        for p, r in iter_routes(app.routes)
    ]
