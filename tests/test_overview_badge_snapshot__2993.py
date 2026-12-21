"""#2993 AC4: server needs_attention.count equals rows the list renders."""
import json
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "apps" / "dashboard"))

import server  # noqa: E402
from routers import overview  # noqa: E402


def _rows(n):
    return [{"kind": "failed", "repo": "o/r", "sprint": f"s{i}", "title": f"t{i}"} for i in range(n)]


@pytest.mark.parametrize("n", [0, 1, 4])
def test_server_count_equals_rows(n):
    rows = _rows(n)
    with patch.object(overview, "collect_attention_rows", return_value=rows), \
         patch.object(overview.projects_module, "load_projects", return_value=[]):
        r = TestClient(server.app).get("/api/overview/attention")
    assert r.status_code == 200
    d = r.json()
    assert d["count"] == d["needs_attention_count"] == len(d["rows"]) == n
    assert "running_sprints" in d


@pytest.mark.skipif(shutil.which("node") is None, reason="node missing")
def test_server_count_matches_client_rendered_rows():
    rows = _rows(3)
    with patch.object(overview, "collect_attention_rows", return_value=rows), \
         patch.object(overview.projects_module, "load_projects", return_value=[]):
        d = TestClient(server.app).get("/api/overview/attention").json()
    js = ("import {snapshotRows} from %s; const d=JSON.parse(process.argv[1]);"
          "console.log(snapshotRows(d).length)" % json.dumps(
              (ROOT / "apps/dashboard/static/src/overview/needs-attention.js").as_uri()))
    out = subprocess.run(["node", "--input-type=module", "-e", js, json.dumps(d)],
                         capture_output=True, text=True, check=True).stdout.strip()
    assert int(out) == d["count"]


def test_running_sprint_not_ready_row_dropped_server_side():
    rows = [{"kind": "not_ready", "repo": "o/r", "sprint": "sprint-1"},
            {"kind": "not_ready", "repo": "o/r", "sprint": "sprint-2"},
            {"kind": "failed", "repo": "o/r", "sprint": "sprint-1"}]
    kept = overview.drop_running_not_ready(rows, {("o/r", "sprint-1")})
    assert [(r["kind"], r["sprint"]) for r in kept] == [("not_ready", "sprint-2"), ("failed", "sprint-1")]


def test_collect_rows_drops_running_not_ready_for_all_surfaces():
    proj = {"repo": "o/r"}
    rows = [{"kind": "not_ready", "repo": "o/r", "sprint": "sprint-1"}]
    with patch.object(overview.projects_module, "load_projects", return_value=[proj]), \
         patch.object(overview, "_project_rows", return_value=rows), \
         patch.object(overview, "_running_pairs", return_value={("o/r", "sprint-1")}):
        assert overview.collect_attention_rows() == []
        assert overview._counts_service.needs_attention_count("o/r") == 0
