"""Issue #2410 - default models priced; unknown models logged once and flagged."""
from __future__ import annotations

import logging
import re
import sys
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).parent.parent
DASHBOARD_DIR = REPO_ROOT / "apps" / "dashboard"
for _p in (str(REPO_ROOT), str(DASHBOARD_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def _default_model_ids() -> set[str]:
    text = (REPO_ROOT / "CLAUDE.md").read_text()
    section = text.split("### Default models per agent", 1)[1].split("### How to choose", 1)[0]
    return set(re.findall(r"`(claude-[a-z0-9-]+)`", section))


def test_every_default_model_has_a_price_entry():
    import startup

    defaults = _default_model_ids()
    assert "claude-sonnet-5-5" in defaults and "claude-haiku-4-5" in defaults
    for model in defaults:
        price_in, price_out, priced = startup.lookup_model_price(model)
        assert priced, f"{model} missing from MODEL_PRICE_MAP"
        assert price_in > 0 and price_out > 0


def test_sonnet_5_5_price():
    import startup

    assert startup.MODEL_PRICE_MAP["claude-sonnet-5-5"] == (2.00 / 1_000_000, 10.00 / 1_000_000)


def test_unknown_model_logged_once_and_unpriced(caplog):
    import startup

    startup._UNPRICED_MODELS_LOGGED.discard("claude-made-up-9")
    with caplog.at_level(logging.WARNING, logger=startup.logger.name):
        assert startup.lookup_model_price("claude-made-up-9") == (0.0, 0.0, False)
        assert startup.lookup_model_price("claude-made-up-9") == (0.0, 0.0, False)
    hits = [r for r in caplog.records if "claude-made-up-9" in r.getMessage()]
    assert len(hits) == 1


def test_cost_endpoint_flags_unpriced_models():
    import server as srv
    from fastapi.testclient import TestClient

    rows = [
        {"agent_role": "coder", "model_name": "claude-sonnet-5-5",
         "total_input": 1_000_000, "total_output": 100_000, "total_tokens": 1_100_000},
        {"agent_role": "ba", "model_name": "claude-made-up-9",
         "total_input": 10, "total_output": 10, "total_tokens": 20},
    ]
    with patch("db.get_token_usage_by_agent_model", return_value=rows):
        resp = TestClient(srv.app).get("/api/debug/token-usage/by-agent-model")
    assert resp.status_code == 200
    by_model = {r["model_name"]: r for r in resp.json()}
    assert by_model["claude-sonnet-5-5"]["priced"] is True
    assert abs(by_model["claude-sonnet-5-5"]["cost_usd"] - 3.0) < 1e-6
    assert by_model["claude-made-up-9"]["priced"] is False
    assert by_model["claude-made-up-9"]["cost_usd"] is None
