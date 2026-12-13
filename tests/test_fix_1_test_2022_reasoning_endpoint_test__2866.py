"""AC coverage for #2866: no TestClient lifespan (with block) around server.app."""
import ast
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGET = "apps/dashboard/tests/test_2022__reasoning_endpoint.py"


def test_ac1_reasoning_tests_pass_fast_in_bare_worktree():
    """Run the file in a bare git worktree (no .env, no node_modules) under 20s."""
    tmp = tempfile.mkdtemp()
    wt = Path(tmp) / "wt"
    subprocess.run(["git", "-C", str(ROOT), "worktree", "add", "--detach", str(wt), "HEAD"],
                   check=True, capture_output=True)
    try:
        t0 = time.time()
        r = subprocess.run([sys.executable, "-m", "pytest", TARGET, "-q", "--tb=short", "-p", "no:cacheprovider"],
                           cwd=wt, capture_output=True, text=True, timeout=120)
        dt = time.time() - t0
        assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-1000:]
        assert " passed" in r.stdout and "failed" not in r.stdout, r.stdout[-1000:]
        assert dt < 20, f"took {dt:.1f}s"
    finally:
        subprocess.run(["git", "-C", str(ROOT), "worktree", "remove", "--force", str(wt)], capture_output=True)
        shutil.rmtree(tmp, ignore_errors=True)


def _with_testclient_app_uses(path: Path):
    tree = ast.parse(path.read_text())
    hits = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.With, ast.AsyncWith)):
            for item in node.items:
                c = item.context_expr
                if isinstance(c, ast.Call):
                    f = c.func
                    name = f.id if isinstance(f, ast.Name) else getattr(f, "attr", "")
                    if name == "TestClient" and c.args and ast.unparse(c.args[0]) in ("server.app", "srv.app"):
                        hits.append(node.lineno)
    return hits


def test_ac2_fixture_has_no_with_block():
    assert _with_testclient_app_uses(ROOT / TARGET) == []


def test_ac3_no_with_testclient_server_app_anywhere():
    bad = {}
    for base in ("tests", "apps/dashboard/tests"):
        for p in (ROOT / base).rglob("*.py"):
            try:
                h = _with_testclient_app_uses(p)
            except SyntaxError:
                continue
            if h:
                bad[str(p)] = h
    assert bad == {}
