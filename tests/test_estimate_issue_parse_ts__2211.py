"""Issue #2211: unparseable mirror updatedAt must fall through to live fetch."""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "apps" / "dashboard"))

from services.sprint_manager import estimate_issue as ei  # noqa: E402

SYNC = "2026-01-01T00:00:00Z"
LIVE = {"number": 5, "title": "live", "body": "LIVE", "labels": []}


def _mirror(updated):
    return {"number": 5, "title": "mirror", "body": "MIRROR", "labels": [], "updatedAt": updated}


def _fetch(mirror, sync_ts):
    runner = MagicMock(return_value=SimpleNamespace(stdout=json.dumps(LIVE)))
    import github_client as gc
    with patch.object(gc, "_mirror_issue", return_value=mirror):
        out = ei.fetch_issue(5, "o/r", runner=runner, sync_ts=sync_ts)
    return out, runner


def test_garbage_record_ts_falls_through_to_live():
    out, runner = _fetch(_mirror("garbage"), SYNC)
    assert out["body"] == "LIVE"
    runner.assert_called_once()


def test_garbage_both_falls_through_to_live():
    out, runner = _fetch(_mirror("garbage"), "also-garbage")
    assert out["body"] == "LIVE"
    runner.assert_called_once()


def test_missing_record_ts_falls_through_to_live():
    m = _mirror("")
    out, runner = _fetch(m, SYNC)
    assert out["body"] == "LIVE"


def test_valid_older_ts_uses_mirror():
    out, runner = _fetch(_mirror("2025-12-31T00:00:00Z"), SYNC)
    assert out["body"] == "MIRROR"
    runner.assert_not_called()


def test_valid_newer_ts_is_stale_live():
    out, runner = _fetch(_mirror("2026-02-01T00:00:00Z"), SYNC)
    assert out["body"] == "LIVE"


def test_no_sync_ts_uses_mirror():
    out, runner = _fetch(_mirror("garbage"), None)
    assert out["body"] == "MIRROR"
    runner.assert_not_called()


def test_parse_sentinel_far_future_and_valid_unchanged():
    assert ei._parse_ts_for_compare("garbage") == datetime.max.replace(tzinfo=timezone.utc)
    assert ei._parse_ts_for_compare("2026-01-01T00:00:00Z") == datetime(2026, 1, 1, tzinfo=timezone.utc)
