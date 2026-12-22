#!/usr/bin/env python3
"""cmdr — Commander CLI: read commands plus write commands for sprint control (stdlib only).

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

    def _log(self, method: str, url: str, status) -> None:
        if self.cfg.get("verbose"):
            print(self._scrub(f"cmdr: {method} {url} -> {status}"), file=sys.stderr)

    def _url(self, path: str, params: dict | None = None) -> str:
        q = {k: v for k, v in (params or {}).items() if v is not None}
        return self.cfg["url"] + path + ("?" + urllib.parse.urlencode(q) if q else "")

    def _http_error(self, e: urllib.error.HTTPError, path: str) -> CmdrError:
        detail = ""
        try:
            detail = json.loads(e.read().decode("utf-8", "replace")).get("detail", "")
        except Exception:
            pass
        detail = self._scrub(str(detail))
        if e.code == 404:
            return CmdrError(EXIT_NOT_FOUND, f"not found: {detail or path}")
        if e.code == 409:
            return CmdrError(EXIT_CONFLICT, f"conflict: {detail or path}")
        if e.code in (400, 422):
            return CmdrError(EXIT_BAD_INPUT, f"bad input: {detail or path}")
        if e.code in (401, 403):
            return CmdrError(EXIT_BAD_INPUT, f"auth rejected (HTTP {e.code})")
        return CmdrError(EXIT_UNREACHABLE, f"server error HTTP {e.code}: {detail}")

    def _open(self, req, path: str, stream: bool = False):
        try:
            resp = urllib.request.urlopen(req, timeout=self.timeout)
        except urllib.error.HTTPError as e:
            self._log(req.get_method(), req.full_url, e.code)
            raise self._http_error(e, path)
        except (urllib.error.URLError, OSError, TimeoutError) as e:
            self._log(req.get_method(), req.full_url, "error")
            raise CmdrError(EXIT_UNREACHABLE,
                            self._scrub(f"server unreachable at {self.cfg['url']}: {getattr(e, 'reason', e)}"))
        self._log(req.get_method(), req.full_url, getattr(resp, "status", 200))
        return resp

    def get(self, path: str, params: dict | None = None, raw: bool = False):
        req = urllib.request.Request(self._url(path, params), headers={"Accept": "application/json"})
        if self.cfg.get("token"):
            req.add_header("Authorization", f"Bearer {self.cfg['token']}")
        with self._open(req, path) as resp:
            body = resp.read().decode("utf-8", errors="replace")
        if raw:
            return body
        try:
            return json.loads(body)
        except ValueError:
            raise CmdrError(EXIT_UNREACHABLE, "server returned non-JSON response")

    def _write_request(self, path, params, data, content_type, accept) -> urllib.request.Request:
        # Fail fast: no token means no request is ever built or sent.
        if not self.cfg.get("token"):
            raise CmdrError(EXIT_BAD_INPUT, "API token required for write commands: set COMMANDER_API_TOKEN")
        req = urllib.request.Request(self._url(path, params), data=data, method="POST",
                                     headers={"Accept": accept, "Content-Type": content_type,
                                              "Authorization": f"Bearer {self.cfg['token']}"})
        return req

    def post(self, path: str, body: dict | None = None, params: dict | None = None):
        req = self._write_request(path, params, json.dumps(body or {}).encode(),
                                  "application/json", "application/json")
        with self._open(req, path) as resp:
            text = resp.read().decode("utf-8", errors="replace")
        try:
            return json.loads(text) if text.strip() else {}
        except ValueError:
            raise CmdrError(EXIT_UNREACHABLE, "server returned non-JSON response")

    def post_form(self, path: str, fields: dict):
        boundary = "cmdr" + os.urandom(8).hex()
        parts = []
        for k, v in fields.items():
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n')
        data = ("".join(parts) + f"--{boundary}--\r\n").encode()
        req = self._write_request(path, None, data, f"multipart/form-data; boundary={boundary}",
                                  "application/json")
        with self._open(req, path) as resp:
            text = resp.read().decode("utf-8", errors="replace")
        try:
            return json.loads(text) if text.strip() else {}
        except ValueError:
            raise CmdrError(EXIT_UNREACHABLE, "server returned non-JSON response")

    def post_sse(self, path: str, params: dict | None = None):
        """POST and yield (event, data) frames from an SSE response."""
        req = self._write_request(path, params, b"", "application/json", "text/event-stream")
        with self._open(req, path) as resp:
            event, data = "message", []
            for raw in resp:
                line = raw.decode("utf-8", "replace").rstrip("\r\n")
                if line == "":
                    if data:
                        yield event, "\n".join(data)
                    event, data = "message", []
                elif line.startswith("event:"):
                    event = line[6:].strip()
                elif line.startswith("data:"):
                    data.append(line[5:].lstrip())
            if data:
                yield event, "\n".join(data)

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


def _dur(sec) -> str:
    if sec is None:
        return "?"
    sec = int(sec)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}h{m:02d}m" if h else (f"{m}m{s:02d}s" if m else f"{s}s")


def status_header(d: dict, now=None) -> str:
    n = sum(1 for p in d.get("projects") or [] if p.get("running"))
    t = (now or time.localtime())
    return f"Commander · {time.strftime('%H:%M', t)} · {n} running sprint{'' if n == 1 else 's'}"


def fmt_status(d: dict, now=None) -> str:
    """Readable status built from /api/status per-project data."""
    lines = [status_header(d, now)]
    needs: list[str] = []
    idle: list[str] = []
    for p in d.get("projects") or []:
        name = p.get("project", "?")
        na = p.get("needs_attention") or {}
        r = p.get("running")
        for u in na.get("uat_sprints") or []:
            if not (r and r.get("label") == u.get("label")):
                needs.append(f"{u['label']} UAT sign-off")
        for u in na.get("ready_to_merge") or []:
            needs.append(f"{u.get('label')} ready to merge")
        for e in na.get("needs_human") or []:
            needs.append(f"#{e.get('issue')} needs-human")
        if not r:
            idle.append(name)
            for f in na.get("failed") or []:
                lines.append(f"✕ #{f.get('issue')} {f.get('reason') or 'failed'}")
            continue
        total = int(r.get("total") or 0)
        done, failed = int(r.get("done") or 0), int(r.get("failed") or 0)
        run, queued = int(r.get("running") or 0), int(r.get("queued") or 0)
        width = 15
        filled = round(width * done / total) if total else 0
        el = r.get("elapsed")
        eta = ""
        if done and el is not None:
            eta = f" · ~{_dur(el / done * (queued + run))} left"
        lines.append(f"{name} · {r.get('label')}")
        lines.append(f"{'█' * filled}{'░' * (width - filled)} {done}/{total}  "
                     f"✓{done} ✕{failed} ●{run} ○{queued}   elapsed {_dur(el)}{eta}")
        if r.get("current_issue") is not None:
            lines.append(f"● #{r['current_issue']} {r.get('current_step') or ''} "
                         f"{_dur(r.get('step_elapsed'))}  {r.get('current_title') or ''}".rstrip())
        for f in na.get("failed") or []:
            lines.append(f"✕ #{f.get('issue')} {f.get('reason') or 'failed'}")
    if idle:
        lines.append("idle: " + ", ".join(idle))
    if needs:
        lines.append("Needs you: " + " · ".join(needs))
    return "\n".join(lines)


BAR_WIDTH = 15
REASON_MAX = 80


def _reason(f: dict) -> str:
    """First line of a failure reason, capped so one ticket stays on one line."""
    text = (str(f.get("reason") or "failed").strip().splitlines() or ["failed"])[0]
    return text if len(text) <= REASON_MAX else text[:REASON_MAX - 1] + "…"


def _usage_line(d: dict) -> str | None:
    parts = []
    provs = (d.get("usage") or {}).get("providers") or {}
    window = (d.get("usage") or {}).get("window") or "today"
    for name, label in (("subscription", "subscription"), ("ica", "ICA")):
        p = provs.get(name)
        if isinstance(p, dict) and p.get("pct") is not None:
            parts.append(f"{label} {p['pct']:g}% {window}")
    slots = d.get("ica_slots")
    if isinstance(slots, dict) and slots.get("provider") == "ica" and slots.get("cap"):
        parts.append(f"cap {len(slots.get('in_use') or [])}/{slots['cap']} slots busy")
    return "Usage: " + " · ".join(parts) if parts else None


def fmt_brief(d: dict, now=None) -> str:
    """The commander-status SKILL.md "Output format" block, from /api/status.

    Deterministic: same snapshot and *now* give the same text. One block per
    project (blank line between); the Usage line closes the last block.
    """
    t = time.strftime("%H:%M", now or time.localtime())
    oq = d.get("overnight_queue")
    tail = f" · overnight {oq.get('completed', 0)}/{oq.get('total', 0)}" if oq else ""
    blocks: list[list[str]] = []
    for p in d.get("projects") or []:
        name = str(p.get("project") or "?").split("/")[-1]
        na = p.get("needs_attention") or {}
        r = p.get("running")
        lines = []
        if r:
            lines.append(f"Commander · {t} · {name} running {r.get('label')}")
            total = int(r.get("total") or 0)
            done, failed = int(r.get("done") or 0), int(r.get("failed") or 0)
            run, queued = int(r.get("running") or 0), int(r.get("queued") or 0)
            filled = round(BAR_WIDTH * done / total) if total else 0
            el = r.get("elapsed")
            eta = f" · ~{_dur(el / done * (queued + run))} left" if done and el is not None else ""
            lines.append(f"{'█' * filled}{'░' * (BAR_WIDTH - filled)} {done}/{total}  "
                         f"✓{done} ✕{failed} ●{run} ○{queued}   elapsed {_dur(el)}{eta}")
            if r.get("current_issue") is not None:
                lines.append(f"● #{r['current_issue']} {r.get('current_step') or ''} "
                             f"{_dur(r.get('step_elapsed'))}  {r.get('current_title') or ''}".rstrip())
        else:
            lines.append(f"Commander · {t} · {name} idle")
        fails = [f"✕ #{f.get('issue')} {_reason(f)}" for f in na.get("failed") or []]
        fails += [f"✕ {s.get('label')} run {s.get('stop_reason')}" for s in na.get("stalled") or []]
        if fails:
            lines.append(" · ".join(fails))
        needs = [f"{u.get('label')} ready to merge" for u in na.get("ready_to_merge") or []]
        needs += [f"{u.get('label')} UAT sign-off" for u in na.get("uat_sprints") or []
                  if not (r and r.get("label") == u.get("label"))]
        needs += [f"#{e.get('issue')} needs-human" for e in na.get("needs_human") or []]
        if needs:
            lines.append("Needs you: " + " · ".join(needs))
        blocks.append(lines)
    if not blocks:
        blocks.append([f"Commander · {t} · no projects"])
    blocks[0][0] += tail
    usage = _usage_line(d)
    if usage:
        blocks[-1].append(usage)
    return "\n\n".join("\n".join(b) for b in blocks)


def cmd_status(c: Client, a):
    c.require("status")
    d = c.get("/api/status", {"project": c.cfg.get("project")})
    return d, (fmt_brief(d) if getattr(a, "brief", False) else fmt_status(d))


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


# ── write commands ───────────────────────────────────────────────────────────

def _q(label: str) -> str:
    return urllib.parse.quote(label, safe="")


def _ticket_list(raw: str | None) -> list[int] | None:
    if raw is None:
        return None
    try:
        nums = [int(x) for x in raw.split(",") if x.strip()]
    except ValueError:
        raise CmdrError(EXIT_BAD_INPUT, f"--tickets must be comma-separated numbers, got '{raw}'")
    if not nums:
        raise CmdrError(EXIT_BAD_INPUT, "--tickets must list at least one number")
    return nums


def cmd_dispatch(c: Client, a):
    project = _need_project(c.cfg)
    if a.max_retries is not None and a.max_retries < 0:
        raise CmdrError(EXIT_BAD_INPUT, "--max-retries must be >= 0")
    body: dict = {"repo": project, "all": True}
    if a.overnight:
        body["overnight"] = True
    if a.max_retries is not None:
        body["max_retries"] = a.max_retries
    d = c.post(f"/api/sprints/{_q(a.label)}/dispatch", body)
    run_id = d.get("run_id")
    if not run_id:
        raise CmdrError(EXIT_UNREACHABLE, "server response had no run_id")
    return d, str(run_id)


def cmd_stop(c: Client, a):
    d = c.post(f"/api/sprints/dispatch/{_q(a.run_id)}/stop")
    return d, f"stop requested: {a.run_id}"


def cmd_ready_fix(c: Client, a):
    project = _need_project(c.cfg)
    done = None
    for event, raw in c.post_sse(f"/api/sprints/{_q(a.label)}/preflight-fix", {"project": project}):
        try:
            payload = json.loads(raw)
        except ValueError:
            payload = raw
        if event == "done":
            done = payload
            break
        print(payload if isinstance(payload, str) else _scalar(payload), flush=True)
    if done is None:
        raise CmdrError(EXIT_UNREACHABLE, "preflight-fix stream ended without a done event")
    errors = done.get("errors") if isinstance(done, dict) else None
    if errors:
        raise CmdrError(EXIT_CONFLICT, "preflight-fix reported failures: " + "; ".join(map(str, errors)))
    return {"label": a.label, "done": done}, f"done: {_scalar(done)}"


def cmd_retry(c: Client, a):
    project = _need_project(c.cfg)
    tickets = _ticket_list(a.tickets)
    caps = c.version().get("capabilities") or []
    if "retry_child" in caps:
        body: dict = {"project": project, "mode": a.mode}
        if tickets:
            body["tickets"] = tickets
        if a.note:
            body["note"] = a.note
        d = c.post(f"/api/sprints/{_q(a.label)}/retry-child", body)
        return d, fmt_value(d)
    print("cmdr: server lacks retry_child; falling back to rerun "
          "(--tickets/--mode/--note are not applied)", file=sys.stderr)
    d = c.post(f"/api/sprints/{_q(a.label)}/rerun", {"repo": project})
    return d, fmt_value(d)


def cmd_finish(c: Client, a):
    body = {"project": _need_project(c.cfg), "preview": bool(a.preview), "uat_signoff": bool(a.signoff)}
    d = c.post(f"/api/sprints/{_q(a.label)}/complete-after-dispatch", body)
    return d, fmt_value(d)


def load_bulk_input(src: str, stdin=None) -> dict:
    """Parse + validate bulk input before any HTTP call. Returns form fields."""
    try:
        text = (stdin or sys.stdin).read() if src == "-" else Path(src).read_text(encoding="utf-8")
    except OSError as e:
        raise CmdrError(EXIT_BAD_INPUT, f"cannot read bulk input: {e}")
    try:
        data = json.loads(text)
    except ValueError as e:
        raise CmdrError(EXIT_BAD_INPUT, f"invalid JSON in bulk input: {e}")
    if isinstance(data, list):
        data = {"prompts": data}
    if not isinstance(data, dict):
        raise CmdrError(EXIT_BAD_INPUT, "bulk input must be a JSON array of prompts or an object with 'prompts'")
    prompts = data.get("prompts")
    if not isinstance(prompts, list) or not prompts or not all(isinstance(x, str) and x.strip() for x in prompts):
        raise CmdrError(EXIT_BAD_INPUT, "'prompts' must be a non-empty array of non-empty strings")
    fields = {"prompts": json.dumps(prompts)}
    if "default_labels" in data:
        dl = data["default_labels"]
        if not isinstance(dl, list) or not all(isinstance(x, str) for x in dl):
            raise CmdrError(EXIT_BAD_INPUT, "'default_labels' must be an array of strings")
        fields["default_labels"] = json.dumps(dl)
    if data.get("sprint_label"):
        fields["sprint_label"] = str(data["sprint_label"])
    if "concurrency" in data:
        if not isinstance(data["concurrency"], int) or data["concurrency"] < 1:
            raise CmdrError(EXIT_BAD_INPUT, "'concurrency' must be a positive integer")
        fields["concurrency"] = str(data["concurrency"])
    return fields


def cmd_bulk(c: Client, a):
    project = _need_project(c.cfg)
    fields = load_bulk_input(a.source)
    d = c.post_form("/api/tickets/bulk", {"repo": project, **fields})
    return d, fmt_value(d)


def cmd_create_sprint(c: Client, a):
    body: dict = {"project": _need_project(c.cfg)}
    tickets = _ticket_list(a.tickets)
    if tickets:
        body["tickets"] = tickets
    d = c.post("/api/sprints/create", body)
    return d, str(d.get("sprint_label", fmt_value(d)))


def _fmt_queue(d: dict) -> str:
    lines = [f"queue {d.get('queue_id')}: {d.get('state')} ({d.get('completed', 0)}/{d.get('total', 0)})"]
    lines += [f"  {x.get('sprint')}: {x.get('status')}" for x in d.get("sprints") or []]
    return "\n".join(lines)


def cmd_overnight(c: Client, a):
    qid = lambda: urllib.parse.quote(a.queue_id, safe="")  # noqa: E731
    if a.action == "start":
        sprints = "all_ready" if a.sprints == "all_ready" else [x.strip() for x in a.sprints.split(",") if x.strip()]
        if not sprints:
            raise CmdrError(EXIT_BAD_INPUT, "--sprints must be 'all_ready' or a comma-separated list")
        if a.max_child_retries < 0:
            raise CmdrError(EXIT_BAD_INPUT, "--max-child-retries must be >= 0")
        body: dict = {"project": _need_project(c.cfg), "sprints": sprints, "signoff": bool(a.signoff),
                      "max_child_retries": a.max_child_retries}
        if a.stop_after:
            body["stop_after"] = a.stop_after
        d = c.post("/api/overnight-queue", body)
        if not d.get("queue_id"):
            raise CmdrError(EXIT_UNREACHABLE, "server response had no queue_id")
        return d, str(d["queue_id"])
    if a.action == "status":
        d = c.get(f"/api/overnight-queue/{qid()}")
        return d, _fmt_queue(d)
    if a.action == "stop":
        d = c.post(f"/api/overnight-queue/{qid()}/stop")
        return d, f"stop requested: {a.queue_id} ({d.get('state', 'stopped')})"
    text = c.get(f"/api/overnight-queue/{qid()}/report", raw=True)
    return {"queue_id": a.queue_id, "report": text}, text.rstrip("\n")


_READINESS = {"ready": "ready", "fix_first": "fix first", "running_joins_first": "running · joins as first",
              "excluded": "excluded"}


def _ap_body(c: Client, a) -> dict:
    projects = a.ap_projects or ([c.cfg["project"]] if c.cfg.get("project") else [])
    if not projects:
        raise CmdrError(EXIT_BAD_INPUT, "project required: use --project X or COMMANDER_PROJECT")
    if a.sprints and a.all_ready:
        raise CmdrError(EXIT_BAD_INPUT, "use either --sprints or --all-ready, not both")
    sprints = [x.strip() for x in a.sprints.split(",") if x.strip()] if a.sprints else "all_ready"
    if not sprints:
        raise CmdrError(EXIT_BAD_INPUT, "--sprints must be a comma-separated list")
    policy: dict = {}
    if a.until:
        policy["stop_at"] = a.until
    if a.no_fixer:
        policy["repairs"] = {"L3_fixer": False}
    return {"projects": [{"project": p, "sprints": sprints} for p in projects], "policy": policy}


def _hhmm(iso) -> str:
    return str(iso)[11:16] if iso else "-"


def _fmt_ap_queues(d: dict) -> str:
    lines = []
    for q in d.get("queues") or []:
        lines.append(f"{q['project']}")
        for i, s in enumerate(q.get("sprints") or [], 1):
            reason = f" ({s['reason']})" if s.get("reason") else ""
            lines.append(f"  {i}. {s['label']} — {_READINESS.get(s.get('readiness'), s.get('readiness'))}{reason}")
    lines.append(f"est_end: {_hhmm(d.get('est_end'))}")
    return "\n".join(lines)


def _fmt_ap_status(d: dict | None) -> str:
    """Fixed block: header line, one line per queue, step, repairs."""
    if not d:
        return "autopilot: none"
    lines = [f"autopilot {d.get('autopilot_id')}: {d.get('status')} · stop at {_hhmm(d.get('stop_at'))}"]
    for q in d.get("queues") or []:
        pos = q.get("position") or {}
        lines.append(f"  {q['project']}: {q.get('state')} · sprint {pos.get('x', 0)}/{pos.get('y', 0)}")
    cs = d.get("current_step")
    lines.append(f"step: {cs['project']} {cs['sprint']} {cs['step']}" if cs else "step: -")
    lines.append(f"repairs: {d.get('repairs_count', 0)} · parked: {len(d.get('parked') or [])}")
    return "\n".join(lines)


def _ap_id(c: Client, a, latest: bool = False) -> str:
    if a.autopilot_id:
        return urllib.parse.quote(a.autopilot_id, safe="")
    d = c.get("/api/autopilot/latest" if latest else "/api/autopilot/active")
    if not d:
        raise CmdrError(EXIT_NOT_FOUND, "no autopilot run" if latest else "no active autopilot run")
    return urllib.parse.quote(d["autopilot_id"], safe="")


def cmd_autopilot(c: Client, a):
    act = a.action
    if act == "preview":
        d = c.post("/api/autopilot/preview", _ap_body(c, a))
        return d, _fmt_ap_queues(d)
    if act == "start":
        d = c.post("/api/autopilot", _ap_body(c, a))
        if not d.get("autopilot_id"):
            raise CmdrError(EXIT_UNREACHABLE, "server response had no autopilot_id")
        return d, f"autopilot {d['autopilot_id']}\n" + _fmt_ap_queues(d)
    if act == "status":
        d = c.get(f"/api/autopilot/{_ap_id(c, a, True)}") if a.autopilot_id else c.get("/api/autopilot/latest")
        return d, _fmt_ap_status(d)
    if act == "report":
        d = c.get(f"/api/autopilot/{_ap_id(c, a, True)}/report")
        return d, str(d.get("markdown", "")).rstrip("\n")
    aid = _ap_id(c, a)
    d = c.post(f"/api/autopilot/{aid}/{act}")
    return d, f"{act} requested: {urllib.parse.unquote(aid)}"


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="cmdr", description="Commander CLI")
    p.add_argument("--url", help=f"Commander base URL (env COMMANDER_URL, default {DEFAULT_URL})")
    p.add_argument("--project", help="owner/repo (env COMMANDER_PROJECT)")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="emit JSON only")
    common.add_argument("--verbose", action="store_true", help="print each HTTP call to stderr")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("version", parents=[common])
    s = sub.add_parser("status", parents=[common])
    s.add_argument("--watch", type=float, metavar="MIN", help="re-poll every MIN minutes")
    s.add_argument("--brief", action="store_true",
                   help="the commander-status skill's fixed block, one per project")
    s.add_argument("--project", dest="status_project", metavar="X",
                   help="owner/repo (same as the global --project)")
    sub.add_parser("board", parents=[common])
    s = sub.add_parser("runs", parents=[common]); s.add_argument("label")
    s = sub.add_parser("run", parents=[common]); s.add_argument("run_id")
    s = sub.add_parser("log", parents=[common])
    s.add_argument("issue", type=int); s.add_argument("agent")
    s.add_argument("--tail", type=int, metavar="N"); s.add_argument("--sprint")
    s = sub.add_parser("usage", parents=[common])
    s.add_argument("--window", default=DEFAULT_WINDOW, help=f"{'|'.join(WINDOWS)} (default {DEFAULT_WINDOW})")
    s = sub.add_parser("ready", parents=[common]); s.add_argument("label")
    s.add_argument("--fix", action="store_true", help="run preflight auto-fix (needs token)")
    s = sub.add_parser("dispatch", parents=[common]); s.add_argument("label")
    s.add_argument("--overnight", action="store_true"); s.add_argument("--max-retries", type=int, metavar="N")
    s = sub.add_parser("stop", parents=[common]); s.add_argument("run_id")
    s = sub.add_parser("retry", parents=[common]); s.add_argument("label")
    s.add_argument("--tickets", metavar="N,N"); s.add_argument("--note")
    s.add_argument("--mode", choices=("step", "ticket"), default="ticket")
    s = sub.add_parser("finish", parents=[common]); s.add_argument("label")
    s.add_argument("--preview", action="store_true"); s.add_argument("--signoff", action="store_true")
    s = sub.add_parser("bulk", parents=[common]); s.add_argument("source", metavar="file|-")
    s = sub.add_parser("create-sprint", parents=[common]); s.add_argument("--tickets", metavar="N,N")
    s = sub.add_parser("overnight", parents=[common])
    s.add_argument("action", choices=("start", "status", "stop", "report"))
    s.add_argument("queue_id", nargs="?")
    s.add_argument("--sprints", default="all_ready", help="'all_ready' or comma-separated labels")
    s.add_argument("--signoff", action="store_true"); s.add_argument("--stop-after", metavar="HH:MM")
    s.add_argument("--max-child-retries", type=int, default=2, metavar="N")
    s = sub.add_parser("autopilot", parents=[common])
    s.add_argument("action", choices=("start", "preview", "status", "stop", "pause", "resume", "report"))
    s.add_argument("autopilot_id", nargs="?")
    s.add_argument("--project", dest="ap_projects", action="append", metavar="X",
                   help="owner/repo; repeatable (default: global --project)")
    s.add_argument("--sprints", metavar="a,b"); s.add_argument("--all-ready", action="store_true")
    s.add_argument("--until", metavar="HH:MM"); s.add_argument("--no-fixer", action="store_true")
    s.add_argument("--watch", type=float, metavar="MIN", help="status: re-poll every MIN minutes")
    return p


COMMANDS = {"version": cmd_version, "status": cmd_status, "board": cmd_board, "runs": cmd_runs,
            "run": cmd_run, "log": cmd_log, "usage": cmd_usage, "ready": cmd_ready,
            "dispatch": cmd_dispatch, "stop": cmd_stop, "retry": cmd_retry, "finish": cmd_finish,
            "bulk": cmd_bulk, "create-sprint": cmd_create_sprint, "overnight": cmd_overnight,
            "autopilot": cmd_autopilot}


def _emit(data, text, as_json: bool) -> None:
    print(json.dumps(data) if as_json else text)


def main(argv=None, env=None, out=None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as e:
        return EXIT_BAD_INPUT if e.code else EXIT_OK
    cfg = load_config(args.url, getattr(args, "status_project", None) or args.project, env)
    cfg["verbose"] = bool(getattr(args, "verbose", False))
    client = Client(cfg)
    try:
        if args.cmd == "overnight" and args.action != "start" and not args.queue_id:
            raise CmdrError(EXIT_BAD_INPUT, f"overnight {args.action} requires a queue id")
        if args.cmd == "usage" and args.window not in WINDOWS:
            raise CmdrError(EXIT_BAD_INPUT, f"invalid window '{args.window}'; must be one of {', '.join(WINDOWS)}")
        if args.cmd == "autopilot" and args.action == "status" and args.watch is not None:
            if args.watch <= 0:
                raise CmdrError(EXIT_BAD_INPUT, "--watch MIN must be > 0")
            try:
                while True:
                    data, text = cmd_autopilot(client, args)
                    _emit(data, text, args.json)
                    sys.stdout.flush()
                    time.sleep(args.watch * 60)
            except KeyboardInterrupt:
                return EXIT_OK
        if args.cmd == "status" and args.watch is not None:
            if args.watch <= 0:
                raise CmdrError(EXIT_BAD_INPUT, "--watch MIN must be > 0")
            try:
                last_body = None
                while True:
                    data, text = cmd_status(client, args)
                    body = text.split("\n", 1)[1] if "\n" in text else ""
                    if args.json:
                        _emit(data, text, True)
                    elif body == last_body:
                        print(text.split("\n", 1)[0])
                    else:
                        print(text)
                    last_body = body
                    sys.stdout.flush()
                    time.sleep(args.watch * 60)
            except KeyboardInterrupt:
                return EXIT_OK
        if args.cmd == "ready" and args.fix:
            data, text = cmd_ready_fix(client, args)
            _emit(data, text, args.json)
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
