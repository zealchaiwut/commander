#!/usr/bin/env python3
"""cmdr — read-only Commander CLI (stdlib only).

Exit codes: 0 ok, 2 bad input, 3 not found, 4 conflict,
5 server unreachable, 6 capability missing.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

try:  # tomllib is 3.11+; the config file is optional
    import tomllib
except ImportError:  # pragma: no cover
    tomllib = None

EXIT_OK, EXIT_BAD_INPUT, EXIT_NOT_FOUND, EXIT_CONFLICT = 0, 2, 3, 4
EXIT_UNREACHABLE, EXIT_CAPABILITY = 5, 6

DEFAULT_URL = "http://localhost:8000"
WINDOWS = ("5h", "today", "7d")
DEFAULT_WINDOW = "today"
CONFIG_PATH = Path("~/.config/cmdr.toml")


class CmdrError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def load_config(args_url=None, args_project=None, env=None, config_path=None) -> dict:
    """Resolve config: CLI > env > ~/.config/cmdr.toml > defaults."""
    env = os.environ if env is None else env
    path = Path(config_path).expanduser() if config_path else CONFIG_PATH.expanduser()
    file_cfg: dict = {}
    if tomllib is not None and path.is_file():
        try:
            file_cfg = tomllib.loads(path.read_text(encoding="utf-8"))
        except Exception:
            file_cfg = {}

    def pick(cli, env_key, file_key, default=None):
        for v in (cli, env.get(env_key), file_cfg.get(file_key)):
            if v:
                return v
        return default

    return {
        "url": str(pick(args_url, "COMMANDER_URL", "url", DEFAULT_URL)).rstrip("/"),
        "project": pick(args_project, "COMMANDER_PROJECT", "project"),
        "token": pick(None, "COMMANDER_API_TOKEN", "token"),
    }


class Client:
    def __init__(self, cfg: dict, timeout: float = 15.0):
        self.cfg = cfg
        self.timeout = timeout
        self._version = None

    def _scrub(self, text: str) -> str:
        tok = self.cfg.get("token")
        return text.replace(tok, "***") if tok and text else text

    def get(self, path: str, params: dict | None = None, raw: bool = False):
        q = {k: v for k, v in (params or {}).items() if v is not None}
        url = self.cfg["url"] + path + ("?" + urllib.parse.urlencode(q) if q else "")
        req = urllib.request.Request(url, headers={"Accept": "application/json"})
        if self.cfg.get("token"):
            req.add_header("Authorization", f"Bearer {self.cfg['token']}")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = json.loads(e.read().decode("utf-8", "replace")).get("detail", "")
            except Exception:
                pass
            detail = self._scrub(str(detail))
            if e.code == 404:
                raise CmdrError(EXIT_NOT_FOUND, f"not found: {detail or path}")
            if e.code == 409:
                raise CmdrError(EXIT_CONFLICT, f"conflict: {detail or path}")
            if e.code in (400, 422):
                raise CmdrError(EXIT_BAD_INPUT, f"bad input: {detail or path}")
            if e.code in (401, 403):
                raise CmdrError(EXIT_BAD_INPUT, f"auth rejected (HTTP {e.code})")
            raise CmdrError(EXIT_UNREACHABLE, f"server error HTTP {e.code}: {detail}")
        except (urllib.error.URLError, OSError, TimeoutError) as e:
            raise CmdrError(EXIT_UNREACHABLE,
                            self._scrub(f"server unreachable at {self.cfg['url']}: {getattr(e, 'reason', e)}"))
        if raw:
            return body
        try:
            return json.loads(body)
        except ValueError:
            raise CmdrError(EXIT_UNREACHABLE, "server returned non-JSON response")

    def version(self) -> dict:
        if self._version is None:
            self._version = self.get("/api/version")
        return self._version

    def require(self, capability: str) -> None:
        if capability not in (self.version().get("capabilities") or []):
            raise CmdrError(EXIT_CAPABILITY, f"server lacks capability: {capability}")


def _need_project(cfg: dict) -> str:
    if not cfg.get("project"):
        raise CmdrError(EXIT_BAD_INPUT, "project required: use --project or COMMANDER_PROJECT")
    return cfg["project"]


def _scalar(v) -> str:
    if isinstance(v, (dict, list)):
        return json.dumps(v, separators=(",", ":"), sort_keys=True)
    return str(v)


def fmt_value(data, indent: int = 0) -> str:
    """Compact text rendering of arbitrary JSON."""
    pad = "  " * indent
    if isinstance(data, dict):
        lines = []
        for k, v in data.items():
            if isinstance(v, (dict, list)) and v:
                lines.append(f"{pad}{k}:")
                lines.append(fmt_value(v, indent + 1))
            else:
                lines.append(f"{pad}{k}: {_scalar(v)}")
        return "\n".join(lines)
    if isinstance(data, list):
        lines = []
        for item in data:
            if isinstance(item, dict):
                lines.append(pad + "- " + " ".join(f"{k}={_scalar(v)}" for k, v in item.items()
                                                   if not isinstance(v, (dict, list))))
            else:
                lines.append(f"{pad}- {_scalar(item)}")
        return "\n".join(lines)
    return f"{pad}{data}"


def _ticket_line(t: dict) -> str:
    num = t.get("number") or t.get("issue") or t.get("id") or "?"
    return f"#{str(num).lstrip('#')} {t.get('title', '')}".rstrip()


def fmt_board(data: dict) -> str:
    sections = data.get("sections", data)
    out = []
    for name, val in sections.items():
        if isinstance(val, dict) and "tickets" in val:
            items = val["tickets"]
        elif isinstance(val, list):
            items = val
        else:
            continue
        out.append(f"{name} ({len(items)})")
        for it in items:
            if isinstance(it, dict):
                label = it.get("label") or it.get("sprint_label")
                head = f"{label}: " if label and "title" not in it else ""
                out.append(f"  {head}{_ticket_line(it)}" if "title" in it or "number" in it
                           else f"  {label or _scalar(it)}")
                for t in it.get("tickets", []) if isinstance(it.get("tickets"), list) else []:
                    if isinstance(t, dict):
                        out.append(f"    {_ticket_line(t)}")
            else:
                out.append(f"  {it}")
    return "\n".join(out)


def fmt_usage(data: dict) -> str:
    lines = [f"window: {data.get('window', '')}"] if "window" in data else []
    provs = data.get("providers", {})
    for name, p in provs.items() if isinstance(provs, dict) else []:
        pct = p.get("pct")
        lines.append(f"{name}: total={p.get('total', 0)} calls={p.get('calls', 0)}"
                     + (f" pct={pct}" if pct is not None else ""))
    return "\n".join(lines) if lines else fmt_value(data)


def fmt_ready(data: dict) -> str:
    lines = [f"ready: {'yes' if data['ready'] else 'no'}"]
    lines += [f"  - {r}" for r in data["reasons"]]
    return "\n".join(lines)


def preflight_reasons(pf: dict) -> list[str]:
    reasons = []
    if pf.get("cycle"):
        reasons.append("dependency cycle: " + " -> ".join(map(str, pf["cycle"])))
    for kind, ids in (pf.get("warnings") or {}).items():
        if ids:
            reasons.append(f"{kind}: {', '.join(map(str, ids))}")
    for e in (pf.get("readiness") or {}).get("not_ready", []) or []:
        reasons.append(f"#{e.get('number')} not ready: {', '.join(e.get('missing') or [])}")
    if not pf.get("ok", True) and not reasons:
        reasons.append("preflight reported not ok")
    return reasons


# ── commands: each returns (data, text) ──────────────────────────────────────

def cmd_version(c: Client, a):
    d = c.version()
    return d, f"{d.get('sha', 'unknown')} ({d.get('branch', 'unknown')}, {d.get('env', '?')})"


def cmd_status(c: Client, a):
    c.require("status")
    d = c.get("/api/status", {"project": c.cfg.get("project")})
    return d, fmt_value(d)


def cmd_board(c: Client, a):
    d = c.get("/api/board", {"project": _need_project(c.cfg)})
    return d, fmt_board(d)


def cmd_runs(c: Client, a):
    c.require("runs")
    d = c.get(f"/api/sprints/{urllib.parse.quote(a.label)}/runs", {"project": _need_project(c.cfg)})
    return d, (fmt_value(d) if d else "no runs")


def cmd_run(c: Client, a):
    d = c.get(f"/api/sprints/dispatch/{urllib.parse.quote(a.run_id)}")
    return d, fmt_value(d)


def cmd_log(c: Client, a):
    sprint = a.sprint
    if not sprint:
        running = c.get("/api/sprint-status", {"project": c.cfg.get("project")}).get("running_sprints", [])
        if len(running) != 1:
            raise CmdrError(EXIT_BAD_INPUT, "cannot infer sprint: pass --sprint <label>")
        sprint = running[0]["sprint_label"]
    if a.tail is not None and a.tail < 1:
        raise CmdrError(EXIT_BAD_INPUT, "--tail must be >= 1")
    d = c.get(f"/runs/{urllib.parse.quote(sprint)}/{int(a.issue)}/{urllib.parse.quote(a.agent)}/log/tail",
              {"kb": 1024})
    lines = (d.get("content") or "").splitlines()
    if a.tail is not None:
        lines = lines[-a.tail:]
    return {"sprint": sprint, "issue": a.issue, "agent": a.agent, "lines": lines}, "\n".join(lines)


def cmd_usage(c: Client, a):
    c.require("usage_summary")
    d = c.get("/api/usage/summary", {"window": a.window, "project": c.cfg.get("project")})
    return d, fmt_usage(d)


def cmd_ready(c: Client, a):
    pf = c.get(f"/api/sprints/{urllib.parse.quote(a.label)}/preflight", {"project": _need_project(c.cfg)})
    reasons = preflight_reasons(pf)
    d = {"label": a.label, "ready": not reasons and bool(pf.get("ok", True)), "reasons": reasons}
    return d, fmt_ready(d)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="cmdr", description="Read-only Commander CLI")
    p.add_argument("--url", help=f"Commander base URL (env COMMANDER_URL, default {DEFAULT_URL})")
    p.add_argument("--project", help="owner/repo (env COMMANDER_PROJECT)")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="emit JSON only")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("version", parents=[common])
    s = sub.add_parser("status", parents=[common])
    s.add_argument("--watch", type=float, metavar="MIN", help="re-poll every MIN minutes")
    sub.add_parser("board", parents=[common])
    s = sub.add_parser("runs", parents=[common]); s.add_argument("label")
    s = sub.add_parser("run", parents=[common]); s.add_argument("run_id")
    s = sub.add_parser("log", parents=[common])
    s.add_argument("issue", type=int); s.add_argument("agent")
    s.add_argument("--tail", type=int, metavar="N"); s.add_argument("--sprint")
    s = sub.add_parser("usage", parents=[common])
    s.add_argument("--window", default=DEFAULT_WINDOW, help=f"{'|'.join(WINDOWS)} (default {DEFAULT_WINDOW})")
    s = sub.add_parser("ready", parents=[common]); s.add_argument("label")
    return p


COMMANDS = {"version": cmd_version, "status": cmd_status, "board": cmd_board, "runs": cmd_runs,
            "run": cmd_run, "log": cmd_log, "usage": cmd_usage, "ready": cmd_ready}


def _emit(data, text, as_json: bool) -> None:
    print(json.dumps(data) if as_json else text)


def main(argv=None, env=None, out=None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as e:
        return EXIT_BAD_INPUT if e.code else EXIT_OK
    cfg = load_config(args.url, args.project, env)
    client = Client(cfg)
    try:
        if args.cmd == "usage" and args.window not in WINDOWS:
            raise CmdrError(EXIT_BAD_INPUT, f"invalid window '{args.window}'; must be one of {', '.join(WINDOWS)}")
        if args.cmd == "status" and args.watch is not None:
            if args.watch <= 0:
                raise CmdrError(EXIT_BAD_INPUT, "--watch MIN must be > 0")
            try:
                while True:
                    data, text = cmd_status(client, args)
                    _emit(data, text, args.json)
                    sys.stdout.flush()
                    time.sleep(args.watch * 60)
            except KeyboardInterrupt:
                return EXIT_OK
        data, text = COMMANDS[args.cmd](client, args)
        _emit(data, text, args.json)
        if args.cmd == "ready" and not data["ready"]:
            return EXIT_CONFLICT
        return EXIT_OK
    except CmdrError as e:
        msg = client._scrub(e.message)
        if args.json:
            print(json.dumps({"error": msg, "code": e.code}))
        else:
            print(f"cmdr: {msg}", file=sys.stderr)
        return e.code


if __name__ == "__main__":
    sys.exit(main())
