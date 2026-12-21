"""#3002 — design tokens/components and /design page. Behavioural, in-process."""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "apps" / "dashboard"))

from fastapi.testclient import TestClient  # noqa: E402

import server  # noqa: E402


def _tokens():
    css = (ROOT / "apps/dashboard/static/css/tokens.css").read_text()
    return dict(re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", css))


def test_ac1_spacing_scale_and_chip_colours_defined():
    t = _tokens()
    px = {t[k].strip() for k in t if re.fullmatch(r"--space-\d+", k)}
    assert {"4px", "8px", "12px", "16px", "24px", "32px"} <= px
    for s in ("running", "done", "failed", "waiting", "idle"):
        assert re.fullmatch(r"#[0-9a-fA-F]{6}", t[f"--chip-{s}-fg"].strip())
        assert re.fullmatch(r"#[0-9a-fA-F]{6}", t[f"--chip-{s}-bg"].strip())
    assert (ROOT / "apps/dashboard/static/src/design/components.js").is_file()
    assert (ROOT / "apps/dashboard/static/css/design.css").is_file()


def test_ac2_ac3_ac4_node_render():
    r = subprocess.run(["node", "--test", "tests/frontend/design-components-3002.test.mjs"],
                       cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr


def test_ac4_design_route_returns_200_html():
    with TestClient(server.app) as c:
        r = c.get("/design")
    assert r.status_code == 200
    assert "design-root" in r.text
    assert "/static/src/design/page.js" in r.text
