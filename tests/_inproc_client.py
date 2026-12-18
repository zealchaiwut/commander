"""In-process stand-in for ``httpx.Client(base_url=<live UAT server>)`` (#2482).

Legacy UAT tests built an ``httpx.Client`` against ``UAT_BASE_URL``. This
returns a ``TestClient(srv.app)`` with the same ``with ... as c`` shape, so the
tests run in CI without a server. It deliberately does NOT enter the app
lifespan (entering it hangs; see tests/test_1161__finish_card_db_only.py).
"""
from __future__ import annotations

import contextlib
import sys
from pathlib import Path

_ROOT = Path(__file__).parent.parent
for _p in (str(_ROOT), str(_ROOT / "apps" / "dashboard")):
    if _p not in sys.path:
        sys.path.insert(0, _p)


@contextlib.contextmanager
def inproc_client(base_url=None, timeout=None, follow_redirects=False):
    from fastapi.testclient import TestClient

    import server as srv

    yield TestClient(srv.app, follow_redirects=follow_redirects)
