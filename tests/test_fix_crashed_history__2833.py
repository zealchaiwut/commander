"""#2833: undefined `crashed` in history.js _histIssueRowHtml. Behavioral: run eslint / esbuild."""
import json, shutil, subprocess
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parent.parent
SRC = "apps/dashboard/static/src"
HIST = SRC + "/sprint-board/history.js"

pytestmark = pytest.mark.skipif(not (ROOT / "node_modules").exists() or not shutil.which("npx"),
                                reason="node toolchain absent")

def _eslint(target):
    r = subprocess.run(["npx", "eslint", "-f", "json", target], cwd=ROOT, capture_output=True, text=True)
    return r.returncode, json.loads(r.stdout)

def test_ac1_lint_static_src_exits_zero_no_errors():
    rc, res = _eslint(SRC)
    errs = [(f["filePath"], m["line"], m["message"]) for f in res for m in f["messages"] if m["severity"] == 2]
    assert rc == 0 and not errs, errs

def test_ac2_no_undefined_identifier_in_history_js():
    _, res = _eslint(HIST)
    assert [m for f in res for m in f["messages"] if m["ruleId"] == "no-undef"] == []

def test_ac4_committed_bundle_matches_rebuild():
    r = subprocess.run(["npm", "run", "build"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    d = subprocess.run(["git", "diff", "--stat", "--", "apps/dashboard/static/dist/bundle.js"],
                       cwd=ROOT, capture_output=True, text=True)
    assert d.stdout.strip() == "", "committed bundle.js is stale vs src"
