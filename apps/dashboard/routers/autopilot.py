"""Autopilot policy endpoints (#3011)."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ValidationError

from services.sprint_manager.autopilot_policy import (
    build_policy,
    get_global_defaults,
    resolve_stop_at,
)

router = APIRouter()


class PolicyRequest(BaseModel):
    policy: dict[str, Any] = {}


def _field_errors(exc: ValidationError) -> list[dict]:
    return [
        {
            "field": ".".join(str(p) for p in e["loc"]),
            "message": e["msg"],
            "type": e["type"],
        }
        for e in exc.errors()
    ]


@router.get("/api/autopilot/defaults")
def autopilot_defaults():
    return get_global_defaults().model_dump()


@router.post("/api/autopilot/policy/validate")
def autopilot_validate_policy(body: PolicyRequest):
    """Merge overrides over global defaults and validate; 422 names bad fields."""
    try:
        policy = build_policy(body.policy)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=_field_errors(exc))
    return {
        "policy": policy.model_dump(),
        "stop_at_resolved": resolve_stop_at(policy.stop_at).isoformat(),
    }
