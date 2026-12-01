"""Tests for issue #405 — Add ntfy push-to-phone alert channel to sprint_manager.

AC-1  AlertMode.NTFY = "ntfy" defined; ALL_MODES includes it; --alert-mode ntfy passes validation.
AC-2  _alert_ntfy(title, body, category=None) implemented: reads NTFY_TOPIC_URL, returns silently
      if unset, POSTs with Title/Priority/Tags headers and ~5s timeout.
AC-3  Priority mapping: failure/needs-rework -> "4" (high); all others -> "3" (default).
AC-4  dispatch_alerts() routes AlertMode.NTFY to _alert_ntfy(title, body, category).
AC-5  apps/dashboard/.env.example has commented NTFY_TOPIC_URL example line.
AC-6  NTFY_TOPIC_URL unset -> _alert_ntfy returns silently, no exception.
AC-7  Exception in _alert_ntfy caught by dispatch_alerts, logged via structured_log.error,
      sprint continues (other alert modes still fire).
"""

import importlib
import importlib.util
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

TESTER_ROOT = Path(__file__).resolve().parents[1]
SM_PATH = TESTER_ROOT / "services" / "sprint_manager" / "sprint_manager.py"


def _load_sm():
    spec = importlib.util.spec_from_file_location("sprint_manager", SM_PATH)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["sprint_manager"] = mod
    spec.loader.exec_module(mod)
    return mod


# ── AC-1: AlertMode.NTFY defined and validation passes ───────────────────────

class TestAlertModeNtfyDefined(unittest.TestCase):
    def setUp(self):
        self.sm = _load_sm()





# ── AC-2: _alert_ntfy signature, URL read, POST, headers, timeout ─────────────

class TestAlertNtfyImplemented(unittest.TestCase):
    def setUp(self):
        self.sm = _load_sm()




    def _post_captured(self, category=None):
        captured = {}
        def fake_urlopen(req, timeout=None):
            captured["req"] = req
            captured["timeout"] = timeout
            return MagicMock()
        with patch.dict(os.environ, {"NTFY_TOPIC_URL": "https://ntfy.sh/test-topic"}):
            with patch("urllib.request.urlopen", side_effect=fake_urlopen):
                self.sm._alert_ntfy("My Title", "My Body", category=category)
        return captured









# ── AC-3: Priority mapping ────────────────────────────────────────────────────

class TestAlertNtfyPriorityMapping(unittest.TestCase):
    def setUp(self):
        self.sm = _load_sm()

    def _priority_for(self, category):
        captured = {}
        def fake_urlopen(req, timeout=None):
            captured["req"] = req
            return MagicMock()
        with patch.dict(os.environ, {"NTFY_TOPIC_URL": "https://ntfy.sh/test-topic"}):
            with patch("urllib.request.urlopen", side_effect=fake_urlopen):
                self.sm._alert_ntfy("T", "B", category=category)
        return captured["req"].get_header("Priority")








# ── AC-4: dispatch_alerts routes NTFY to _alert_ntfy ─────────────────────────

class TestDispatchAlertsRoutesNtfy(unittest.TestCase):
    def setUp(self):
        self.sm = _load_sm()





# ── AC-5: .env.example has commented NTFY_TOPIC_URL ──────────────────────────

class TestEnvExampleNtfy(unittest.TestCase):
    ENV_EXAMPLE = TESTER_ROOT / "apps" / "dashboard" / ".env.example"

    def test_env_example_exists(self):
        assert self.ENV_EXAMPLE.exists(), f".env.example not found at {self.ENV_EXAMPLE}"

    def test_ntfy_topic_url_present(self):
        content = self.ENV_EXAMPLE.read_text()
        assert "NTFY_TOPIC_URL" in content

    def test_ntfy_line_is_commented(self):
        content = self.ENV_EXAMPLE.read_text()
        for line in content.splitlines():
            if "NTFY_TOPIC_URL" in line:
                assert line.strip().startswith("#"), \
                    f"NTFY_TOPIC_URL line must be commented out, got: {line!r}"
                break

    def test_ntfy_example_references_ntfy_sh(self):
        content = self.ENV_EXAMPLE.read_text()
        for line in content.splitlines():
            if "NTFY_TOPIC_URL" in line:
                assert "ntfy.sh" in line, f"Expected ntfy.sh URL in example, got: {line!r}"
                break


# ── AC-6: NTFY_TOPIC_URL unset -> silent return ───────────────────────────────

class TestAlertNtfySilentWhenUnset(unittest.TestCase):
    def setUp(self):
        self.sm = _load_sm()

    def _env_without_ntfy(self):
        return {k: v for k, v in os.environ.items() if k != "NTFY_TOPIC_URL"}





# ── AC-7: Exception caught, logged, sprint continues ─────────────────────────

class TestAlertNtfyExceptionIsolation(unittest.TestCase):
    def setUp(self):
        self.sm = _load_sm()






if __name__ == "__main__":
    unittest.main()
