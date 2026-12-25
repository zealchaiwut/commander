"""Service logic for the backup router (extracted from server.py, issue #761).

The gist-based config backup lives in ``services/sprint_manager/backup.py``.
This sibling module owns the availability check and the HTTP-layer error
contract so the router itself stays a thin mount.
"""
import sys as _sys
from pathlib import Path

from fastapi import HTTPException

# backup module lives in services/sprint_manager/ — add it to sys.path
_SERVICES_DIR = Path(__file__).resolve().parent.parent.parent.parent / "services" / "sprint_manager"
if str(_SERVICES_DIR) not in _sys.path:
    _sys.path.insert(0, str(_SERVICES_DIR))

try:
    import backup as _backup_module
    BACKUP_AVAILABLE = True
except ImportError:
    _backup_module = None  # type: ignore[assignment]
    BACKUP_AVAILABLE = False


def get_backup_status() -> dict:
    """Return the current state of the gist-based config backup.

    Response shape:
    {
      "last_backup_at": "<ISO-8601>" | null,
      "gist_id": "<id>" | null,
      "gist_url": "https://gist.github.com/..." | null,
      "file_count": <int>,
      "last_error": "<message>" | null,
      "last_error_at": "<ISO-8601>" | null
    }
    """
    if not BACKUP_AVAILABLE or _backup_module is None:
        raise HTTPException(status_code=503, detail="Backup module not available")
    return _backup_module.get_backup_status()


def get_local_backup_status() -> dict:
    """Restore-verification result and off-box warning for the local DB backups.

    ``apps/dashboard/backup.py`` shares its module name with the sprint_manager
    one, so it is loaded by file path to avoid the clash.  State is read from
    the persisted ``restore_verify.json`` (issue #2401).
    """
    import importlib.util

    path = Path(__file__).resolve().parent.parent / "backup.py"
    spec = importlib.util.spec_from_file_location("dashboard_local_backup", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.get_local_backup_status()
