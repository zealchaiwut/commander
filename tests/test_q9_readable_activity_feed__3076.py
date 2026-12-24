"""Behavioral tests for #3076: run the real ES modules under Node."""
import json, shutil, subprocess
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "apps/dashboard/static/src/run"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node required")


def _node(js):
    code = (f"import * as F from '{SRC}/activity-feed.js';"
            f"import * as R from '{SRC}/run-log-events.js';"
            f"const out=(()=>{{{js}}})();console.log(JSON.stringify(out));")
    p = subprocess.run(["node", "--input-type=module", "-e", code], capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def test_ac1_noise_hidden_and_repeats_collapsed():
    rows = _node("""
    const lines=['[system] thinking_tokens model=x','[tool_progress]','[system] task_started',
      JSON.stringify({type:'system',subtype:'task_updated'}),
      JSON.stringify({type:'system',subtype:'background_tasks_changed'}),
      JSON.stringify({type:'thinking_tokens'}),
      'hello world','hello world','hello world'];
    return F.parseFeed(lines.join('\\n'));""")
    assert [r["text"] for r in rows] == ["hello world"]


def test_ac2_tool_call_sentence_with_time_and_raw_unchanged():
    out = _node("""
    const l=[JSON.stringify({type:'assistant',timestamp:'2026-12-24T10:05:00+07:00',message:{content:[{type:'tool_use',id:'a',name:'Bash',input:{command:'pytest tests/ -q'}}]}}),
     JSON.stringify({type:'user',message:{content:[{type:'tool_result',tool_use_id:'a',content:'1 failed, 1 passed in 1s'}]}})];
    const rows=F.parseFeed(l.join('\\n'));
    return {rows, html:F.feedRowsHtml(rows)};""")
    assert out["rows"][0]["text"] == "Ran tests: 1 failed, 1 passed"
    assert out["rows"][0]["time"] == "10:05"
    assert "af-time" in out["html"] and "10:05" in out["html"]


def test_ac3_idle_card():
    h = _node("""return R.idleHtml({last_run:{status:'failed',sprint_label:'sprint-41',
      reason:'reviewer reviewer produced no findings line',finished_at:new Date().toISOString()}});""")
    assert "reviewer reviewer" not in h
    assert "reviewer produced no findings line" in h
    assert "Sprint 41" in h
    assert "#991B1B" in h  # failed chip red
    g = _node("""return R.idleHtml({last_run:{status:'done',sprint_label:'sprint-41',finished_at:new Date().toISOString()}});""")
    assert "#166534" in g
