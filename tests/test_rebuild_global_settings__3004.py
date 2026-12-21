"""#3004 — Global settings on the design system. Behavioural: served HTML parsed as DOM; settings service called with a fake repo."""
import sys
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "apps" / "dashboard"))
sys.path.insert(0, str(ROOT))

from fastapi import HTTPException  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import server  # noqa: E402
from routers import settings_service  # noqa: E402


class _Dom(HTMLParser):
    def __init__(self):
        super().__init__()
        self.els = []  # (tag, attrs)

    def handle_starttag(self, tag, attrs):
        self.els.append((tag, dict(attrs)))


@pytest.fixture(scope="module")
def dom():
    r = TestClient(server.app).get("/project/commander/sprint-mgmt")
    assert r.status_code == 200
    p = _Dom()
    p.feed(r.text)
    return p.els, r.text


def _cls(a):
    return (a.get("class") or "").split()


class FakeRepo:
    def __init__(self, stored=None):
        self.stored = dict(stored or {})

    def get_setting_scoped(self, scope, key):
        return dict(self.stored)

    def get_setting(self, key, project=None):
        return dict(self.stored)

    def set_setting(self, scope, key, value):
        self.stored = dict(value)


def _svc(stored=None):
    repo = FakeRepo(stored)
    return repo, patch.object(settings_service, "_settings_repo", repo)


def test_ac1_sections_are_cards_and_notifications_use_switch(dom):
    els, _ = dom
    sections = [a for t, a in els if "settings-section" in _cls(a)]
    assert len(sections) >= 6
    assert all("ds-card" in _cls(a) for a in sections)
    notif = [a for t, a in els if a.get("id") == "notif-settings-section"]
    assert notif and "ds-card" in _cls(notif[0])


def test_ac2_autorefresh_segmented_options_and_chip_removed(dom):
    els, text = dom
    seg = [a for t, a in els if a.get("id") == "settings-ar-btns"]
    assert seg and "ds-seg" in _cls(seg[0])
    items = [a for t, a in els if "ds-seg__item" in _cls(a) and "settingsSetAutoRefresh" in (a.get("onclick") or "")]
    assert [a["data-value"] for a in items] == ["0", "10", "30", "60"]
    assert not [a for t, a in els if a.get("id") in ("smgmt-ar-pill", "smgmt-ar-pill-label")]
    assert not [a for t, a in els if "proj-ar-item" in _cls(a)]


def test_ac2_settings_api_default_and_persist():
    repo, p = _svc()
    with p:
        assert settings_service.get_global_settings()["auto_refresh_seconds"] == 30
        for v in (0, 10, 60):
            out = settings_service.put_global_settings({"auto_refresh_seconds": v})
            assert out["auto_refresh_seconds"] == v
            assert settings_service.get_global_settings()["auto_refresh_seconds"] == v


@pytest.mark.parametrize("bad", [5, 15, 2, 999])
def test_ac2_settings_api_rejects_invalid_interval(bad):
    repo, p = _svc()
    with p, pytest.raises(HTTPException) as e:
        settings_service.put_global_settings({"auto_refresh_seconds": bad})
    assert e.value.status_code == 422
    assert "auto_refresh_seconds" not in repo.stored


def test_ac3_diagnostics_and_devreport_are_cards_with_buttons(dom):
    els, _ = dom
    sec = [a for t, a in els if a.get("data-ref") == "global-settings.subsections"]
    assert sec and "ds-card" in _cls(sec[0])
    for ref in ("global-settings.diagnostics", "global-settings.dev-report"):
        a = [x for t, x in els if x.get("data-ref") == ref]
        assert a and "ds-btn" in _cls(a[0])


def test_ac4_existing_values_load_and_save():
    repo, p = _svc({"history_cache_ttl_min": 15, "coder_model": "m-x"})
    with p:
        g = settings_service.get_global_settings()
        assert g["history_cache_ttl_min"] == 15 and g["coder_model"] == "m-x"
        out = settings_service.put_global_settings({"history_cache_ttl_min": 30})
        assert out["history_cache_ttl_min"] == 30 and out["coder_model"] == "m-x"
        assert settings_service.get_global_settings()["history_cache_ttl_min"] == 30


def test_ac4_settings_routes_via_testclient():
    repo, p = _svc()
    with p:
        c = TestClient(server.app)
        assert c.get("/api/settings").json()["auto_refresh_seconds"] == 30
        r = c.put("/api/settings", json={"auto_refresh_seconds": 10})
        assert r.status_code == 200 and r.json()["auto_refresh_seconds"] == 10
        assert c.put("/api/settings", json={"auto_refresh_seconds": 7}).status_code == 422
