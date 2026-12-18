"""Issue #2402: runtime/dev requirements split, constraints, one venv, Python 3.12 gate."""
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "apps" / "dashboard"))
import run_server  # noqa: E402


def _names(path):
    out = set()
    for line in (REPO / path).read_text().splitlines():
        line = line.strip()
        if line and not line.startswith(("#", "-")):
            for sep in "<>=[;~ ":
                line = line.split(sep)[0]
            out.add(line.lower())
    return out


def test_runtime_excludes_dev_tools():
    rt = _names("requirements.txt")
    assert {"fastapi", "uvicorn"} <= rt
    assert not rt & {"pytest", "ruff", "selenium", "webdriver-manager", "pytest-xdist"}


def test_dev_includes_runtime_and_tools():
    dev_text = (REPO / "requirements-dev.txt").read_text()
    assert "-r requirements.txt" in dev_text
    assert {"pytest", "ruff", "selenium", "pytest-timeout"} <= _names("requirements-dev.txt")


def test_constraints_pin_every_direct_dep():
    pins = {
        line.split("==")[0].lower().replace("_", "-")
        for line in (REPO / "constraints.txt").read_text().splitlines()
        if "==" in line
    }
    for name in _names("requirements.txt") | _names("requirements-dev.txt"):
        assert name.replace("_", "-") in pins, name


def test_old_python_exits_with_clear_message():
    with pytest.raises(SystemExit) as exc:
        run_server.check_python_version((3, 9, 6))
    assert "3.12" in str(exc.value) and "3.9" in str(exc.value)


def test_python_312_passes():
    run_server.check_python_version((3, 12, 0))


def test_run_server_uses_repo_root_venv(tmp_path):
    (tmp_path / "venv" / "bin").mkdir(parents=True)
    uv = tmp_path / "venv" / "bin" / "uvicorn"
    uv.write_text("")
    assert run_server.resolve_uvicorn(tmp_path) == str(uv)


def test_scripts_are_valid_bash():
    for name in ("start_prd.sh", "sync_deps.sh", "install_launchd.sh"):
        r = subprocess.run(["bash", "-n", str(REPO / "scripts" / name)])
        assert r.returncode == 0, name


def test_sync_deps_rejects_old_python(tmp_path):
    venv = tmp_path / "venv"
    (venv / "bin").mkdir(parents=True)
    py = venv / "bin" / "python"
    py.write_text("#!/bin/sh\n[ \"$1\" = -V ] && echo 'Python 3.9.6' && exit 0\nexit 1\n")
    py.chmod(0o755)
    r = subprocess.run(
        ["bash", str(REPO / "scripts" / "sync_deps.sh")],
        env={"COMMANDER_VENV_DIR": str(venv), "PATH": "/usr/bin:/bin"},
        capture_output=True, text=True,
    )
    assert r.returncode != 0
    assert "3.12" in r.stderr
