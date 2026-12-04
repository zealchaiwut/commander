#!/usr/bin/env python3
"""run_server.py — Start the Commander dashboard server.

Usage:
    cd apps/dashboard
    python run_server.py          # listens on port 8000 (or PORT env var)

This is a convenience launcher so the server can be started from apps/dashboard/
without remembering the uvicorn invocation.
"""
import os
import sys
from pathlib import Path


MIN_PYTHON = (3, 12)


def check_python_version(version_info=None) -> None:
    """Exit with a clear message when running on Python < 3.12 (issue #2402)."""
    vi = tuple(version_info or sys.version_info)[:2]
    if vi < MIN_PYTHON:
        need = ".".join(map(str, MIN_PYTHON))
        have = ".".join(map(str, vi))
        sys.exit(
            f"ERROR: Commander requires Python {need} or newer (running {have}). "
            f"Recreate the venv with python{need}: "
            f"python{need} -m venv venv && scripts/sync_deps.sh"
        )


def resolve_uvicorn(repo_root: Path) -> str:
    """Return the shared repo venv's uvicorn (same venv as start_prd.sh/launchd)."""
    venv_uvicorn = repo_root / "venv" / "bin" / "uvicorn"
    return str(venv_uvicorn) if venv_uvicorn.exists() else "uvicorn"


def main() -> None:
    check_python_version()
    here = Path(__file__).parent

    # Install size-rotating logging for prd.log before launching (issue #762).
    repo_root = here.parent.parent
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))
    try:
        from services.logging import setup_logging
        setup_logging()
    except Exception:
        pass

    port = os.environ.get("PORT", "8000")
    uvicorn_cmd = resolve_uvicorn(repo_root)

    cmd = [uvicorn_cmd, "server:app", "--host", "0.0.0.0", "--port", port]
    print(f"Starting Commander dashboard on port {port} ...")
    os.chdir(here)
    os.execvp(cmd[0], cmd)


if __name__ == "__main__":
    main()
