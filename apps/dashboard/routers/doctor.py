"""Doctor endpoint (issue #828).

Exposes the install-time host doctor (``scripts/doctor.py``) so it can be
triggered from the dashboard as a button / status check, returning the same
PASS/FAIL checks the CLI prints. Service logic lives in the sibling
``doctor_service`` module.
"""
from fastapi import APIRouter

from . import doctor_service

router = APIRouter(tags=["doctor"])


@router.get("/api/doctor")
def get_doctor(fresh: int = 0):
    """Return the host doctor report (cached 10 min; ``?fresh=1`` re-probes)."""
    return doctor_service.run_doctor(fresh=bool(fresh))
