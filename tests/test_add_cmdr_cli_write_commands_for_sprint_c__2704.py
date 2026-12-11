"""Issue #2704 — cmdr write commands. urlopen is replaced by an in-process stub: no sockets."""
import io
import json
import sys
import urllib.error
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import cmdr  # noqa: E402

TOKEN = "tok-2704-secret"
ENV = {"COMMANDER_URL": "http://stub", "COMMANDER_PROJECT": "o/r", "COMMANDER_API_TOKEN": TOKEN}


class Resp:
    def __init__(self, body=b"{}", status=200):
        self._b, self.status = body, status

    def read(self):
        return self._b

    def __iter__(self):
        return iter(self._b.splitlines(keepends=True))

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class Stub:
    def __init__(self):
        self.calls = []
        self.caps = ["retry_child"]
        self.sse = b"event: progress\ndata: \"step1\"\n\nevent: done\ndata: {\"ok\": true}\n\n"
        self.error = None

    def __call__(self, req, timeout=None):
        path = req.full_url.split("http://stub")[1]
        body = req.data
        self.calls.append((req.get_method(), path, dict(req.header_items()), body))
        p = path.split("?")[0]
        if self.error:
            raise urllib.error.HTTPError(req.full_url, self.error, "err", {},
                                         io.BytesIO(b'{"detail": "boom"}'))
        if p == "/api/version":
            return Resp(json.dumps({"capabilities": self.caps}).encode())
        if p.endswith("/dispatch"):
            return Resp(b'{"run_id": "run-42"}')
        if p.endswith("/preflight-fix"):
            return Resp(self.sse)
        if p.endswith("/create"):
            return Resp(b'{"sprint_label": "sprint-77"}')
        return Resp(b'{"ok": true}')

    def posts(self):
        return [c for c in self.calls if c[0] == "POST"]


@pytest.fixture
def stub(monkeypatch):
    s = Stub()
    monkeypatch.setattr(cmdr.urllib.request, "urlopen", s)
    return s


def run(argv, env=None, capsys=None):
    return cmdr.main(argv, env=ENV if env is None else env)


def jbody(call):
    return json.loads(call[3])


def hdr(call, name="Authorization"):
    return {k.lower(): v for k, v in call[2].items()}.get(name.lower())


def test_dispatch_overnight_and_retries(stub, capsys):
    assert run(["dispatch", "sprint-X", "--overnight", "--max-retries", "2"]) == 0
    m, path, _, _ = stub.posts()[0]
    assert path == "/api/sprints/sprint-X/dispatch"
    b = jbody(stub.posts()[0])
    assert b["overnight"] is True and b["max_retries"] == 2
    assert "run-42" in capsys.readouterr().out


def test_dispatch_omits_optional_when_not_given(stub):
    assert run(["dispatch", "sprint-X"]) == 0
    b = jbody(stub.posts()[0])
    assert "overnight" not in b and "max_retries" not in b


def test_stop(stub):
    assert run(["stop", "run-42"]) == 0
    assert stub.posts()[0][1] == "/api/sprints/dispatch/run-42/stop"


def test_ready_fix_done(stub, capsys):
    assert run(["ready", "sprint-X", "--fix"]) == 0
    assert "step1" in capsys.readouterr().out
    assert stub.posts()[0][1].startswith("/api/sprints/sprint-X/preflight-fix")


def test_ready_fix_no_done_nonzero(stub, capsys):
    stub.sse = b"event: progress\ndata: \"step1\"\n\n"
    assert run(["ready", "sprint-X", "--fix"]) != 0
    assert "without a done" in capsys.readouterr().err


def test_ready_fix_failure_nonzero(stub):
    stub.sse = b"event: done\ndata: {\"errors\": [\"bad\"]}\n\n"
    assert run(["ready", "sprint-X", "--fix"]) != 0


def test_retry_child(stub):
    assert run(["retry", "sprint-X", "--tickets", "3,5", "--mode", "ticket", "--note", "flaky"]) == 0
    c = stub.posts()[0]
    assert c[1] == "/api/sprints/sprint-X/retry-child"
    b = jbody(c)
    assert b["tickets"] == [3, 5] and b["mode"] == "ticket" and b["note"] == "flaky"


def test_retry_mode_restricted(stub):
    assert run(["retry", "sprint-X", "--mode", "bogus"]) != 0
    assert not stub.calls
    assert run(["retry", "sprint-X", "--mode", "step"]) == 0


def test_retry_fallback_to_rerun(stub, capsys):
    stub.caps = []
    assert run(["retry", "sprint-X", "--tickets", "3", "--mode", "step"]) == 0
    assert stub.posts()[0][1] == "/api/sprints/sprint-X/rerun"
    assert "falling back to rerun" in capsys.readouterr().err


@pytest.mark.parametrize("flag,key", [("--preview", "preview"), ("--signoff", "uat_signoff")])
def test_finish_flags(stub, flag, key):
    assert run(["finish", "sprint-X", flag]) == 0
    c = stub.posts()[0]
    assert c[1] == "/api/sprints/sprint-X/complete-after-dispatch"
    b = jbody(c)
    assert b[key] is True
    other = "uat_signoff" if key == "preview" else "preview"
    assert b[other] is False


def test_bulk_file_and_stdin_same_request(stub, tmp_path, monkeypatch):
    f = tmp_path / "t.json"
    f.write_text(json.dumps({"prompts": ["a", "b"]}))
    assert run(["bulk", str(f)]) == 0
    monkeypatch.setattr(sys, "stdin", io.StringIO(f.read_text()))
    assert run(["bulk", "-"]) == 0
    p = stub.posts()
    assert p[0][1] == p[1][1] == "/api/tickets/bulk"
    assert b'"a"' in p[0][3]
    assert p[0][3].split(b"\r\n")[3:] and \
        p[0][3].split(b"--cmdr")[1:][0:1] is not None
    # same fields apart from the random multipart boundary
    strip = lambda d: [x for x in d.split(b"\r\n") if not x.startswith(b"--cmdr")]
    assert strip(p[0][3]) == strip(p[1][3])


def test_bulk_invalid_no_http(stub, tmp_path, monkeypatch, capsys):
    f = tmp_path / "bad.json"
    f.write_text("{not json")
    assert run(["bulk", str(f)]) != 0
    monkeypatch.setattr(sys, "stdin", io.StringIO("[]"))
    assert run(["bulk", "-"]) != 0
    assert stub.calls == []
    assert "invalid JSON" in capsys.readouterr().err


def test_create_sprint(stub):
    assert run(["create-sprint", "--tickets", "1,2"]) == 0
    c = stub.posts()[0]
    assert c[1] == "/api/sprints/create" and jbody(c)["tickets"] == [1, 2]


def test_create_sprint_without_tickets(stub):
    assert run(["create-sprint"]) == 0
    assert "tickets" not in jbody(stub.posts()[0])


@pytest.mark.parametrize("argv", [
    ["dispatch", "s"], ["stop", "r"], ["ready", "s", "--fix"], ["retry", "s"],
    ["finish", "s"], ["create-sprint"],
])
def test_bearer_sent_on_every_write(stub, argv):
    run(argv)
    assert stub.posts()
    assert all(hdr(c) == f"Bearer {TOKEN}" for c in stub.posts())


def test_bearer_on_bulk(stub, tmp_path):
    f = tmp_path / "t.json"
    f.write_text('["x"]')
    run(["bulk", str(f)])
    assert hdr(stub.posts()[0]) == f"Bearer {TOKEN}"


@pytest.mark.parametrize("argv", [
    ["dispatch", "s"], ["stop", "r"], ["ready", "s", "--fix"], ["retry", "s"],
    ["finish", "s"], ["create-sprint"],
])
def test_missing_token_fails_fast(stub, argv, capsys):
    env = {k: v for k, v in ENV.items() if k != "COMMANDER_API_TOKEN"}
    rc = cmdr.main(argv, env={**env, "HOME": "/nonexistent"})
    assert rc != 0
    assert not stub.posts()
    assert "token" in capsys.readouterr().err.lower()


def test_missing_token_bulk_no_request(stub, tmp_path):
    f = tmp_path / "t.json"
    f.write_text('["x"]')
    env = {k: v for k, v in ENV.items() if k != "COMMANDER_API_TOKEN"}
    assert cmdr.main(["bulk", str(f)], env=env) != 0
    assert not stub.posts()


def test_no_develop_to_master_paths(stub, tmp_path):
    f = tmp_path / "t.json"
    f.write_text('["x"]')
    for argv in (["dispatch", "s", "--overnight"], ["stop", "r"], ["ready", "s", "--fix"],
                 ["retry", "s"], ["finish", "s"], ["finish", "s", "--preview"],
                 ["finish", "s", "--signoff"], ["bulk", str(f)], ["create-sprint"]):
        run(argv)
    assert stub.calls
    for _, path, _, _ in stub.calls:
        low = path.lower()
        assert "master" not in low and "promote" not in low and "release" not in low
    finish_paths = {p for _, p, _, _ in stub.posts() if "complete" in p or "merge" in p}
    assert finish_paths == {"/api/sprints/s/complete-after-dispatch"}


def test_verbose_logs_and_redacts(stub, capsys):
    assert run(["dispatch", "sprint-X", "--verbose"]) == 0
    err = capsys.readouterr().err
    assert "POST http://stub/api/sprints/sprint-X/dispatch" in err and "200" in err
    assert TOKEN not in err


def test_verbose_off_is_silent(stub, capsys):
    run(["dispatch", "sprint-X"])
    assert "POST" not in capsys.readouterr().err


@pytest.mark.parametrize("code", [400, 404, 409, 500])
def test_http_errors_readable_nonzero(stub, code, capsys):
    stub.error = code
    rc = run(["stop", "r1"])
    assert rc != 0
    err = capsys.readouterr().err
    assert err.startswith("cmdr:") and "Traceback" not in err
    assert TOKEN not in err
