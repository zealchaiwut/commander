# Security audit: write handlers and SSE routes (issue #2414)

Scope: every `@router.post/put/patch/delete` under `apps/dashboard/` (110
decorators at audit time) and every SSE endpoint. Method: static review of
decorator inventory plus the auth middleware path; not a per-handler code read.

## Controls in place

| Control | Where | Covers |
|---|---|---|
| Bearer gate (middleware) | `routers/auth.py::bearer_auth_gate`, wired in `server.py` | All POST/PUT/PATCH/DELETE when `COMMANDER_API_TOKEN` is set. Un-proxied 127.0.0.1/::1 exempt (hooks). |
| `COMMANDER_REQUIRE_TOKEN=1` | same | Refuses (503) every write when no token configured. |
| Host allow-list (new) | `trusted_hosts.py`, `server.py` | Rejects unknown `Host` hostnames (DNS rebinding). IP-literal Host always allowed. Extend with `COMMANDER_ALLOWED_HOSTS`. |
| `require_config_write` (new) | `routers/auth.py` | Per-route dependency on config writes that lead to command execution. |
| Token redaction (new) | `gh_auth_service.redact_secrets` | gh login lines, errors, job snapshot. |
| Command-builder hardening (new) | `services/sprint_manager/deploy_actions.py` | Branch refs rejected if option-like/whitespace; shell strings use `shlex.quote`. |

## Write handlers by group

| Group (module) | Count | Gated by | Finding |
|---|---|---|---|
| issues, tickets, bulk_tickets, estimate_jobs, mis_sizing, xl_suggestions | ~35 | global gate | OK. Call `gh`/GitHub with the server token; the gate is the only protection. |
| sprints, sprint_crud, sprint_finish, sprint_history, sprint_labels, sprint_preflight, signoff, finish_progress, sprint_planning, sprint_summaries | ~35 | global gate | OK. Dispatch/finish/complete spawn agents and merge PRs: highest-impact writes, depend entirely on the token. |
| projects (create/init/delete/approve-batch/sprint-branch-merge) | 5 | global gate | `init` spawns a subprocess and streams SSE; `delete` removes a project. Gated. |
| environments (deploy/restart/stop/start and `-bg`) | 9 | global gate | Run configured scripts and launchctl. No user input reaches a shell except config values (see below). |
| environments `PUT /environments`, settings `PUT deploy-config`, `PUT env-vars` | 3 | global gate + `require_config_write` | **Fixed**: now also refuse non-local callers when no token is set. |
| settings (`PUT /api/settings`, project settings, scaffold apply, notes) | 6 | global gate | Medium: `scaffold/apply` writes files in the project tree. Gated only by the token. |
| system (`gh-auth/login/*`, `github/labels`) | 5 | global gate | gh login error text is now redacted. |
| maintenance, analytics, system_misc, settings_sync | ~9 | global gate | `maintenance/*cleanup`, `settings/sync/commit` are destructive; token only. |
| logs: `POST /api/agent-event`, `/api/token-usage`, `DELETE /api/events/test` | 3 | global gate (127.0.0.1 exempt) | `agent-event`/`token-usage` are hook endpoints. Behind a same-host proxy the forwarding-header rule applies. `DELETE /api/events/test` deletes event rows; token only. |
| project_branches `DELETE` | 1 | global gate | Deletes a git branch; token only. |

## Findings

1. **High (fixed): DNS rebinding.** No Host validation existed. Added.
2. **Medium (fixed): gh login error echoed process output.** `job["error"]`
   and `lines` could contain token text. Redacted at the single `_append_line`
   chokepoint, and `error` explicitly.
3. **Medium (fixed): deploy config is a command-execution path.** The
   `PUT deploy-config`, `PUT environments`, `PUT env-vars` writes were open
   when no token was set. They now require a token or a same-host caller.
   `stop_script`/`start_script` remain operator-authored shell by design.
4. **Low (fixed): command builders.** `branch` came from config and was
   passed unvalidated to git (`--upload-pack=...` style option injection) and
   interpolated into the "switch branch" hint. Now validated/quoted. The
   launchd label in the detached self-restart `sh -c` string is now
   `shlex.quote`d.
5. **Open: with no `COMMANDER_API_TOKEN`, every other write is open** to any
   reachable client. Mitigation is operator policy: set the token or
   `COMMANDER_REQUIRE_TOKEN=1`. Not changed here (CLAUDE.md: single static
   token model).
6. **Open (info): the 127.0.0.1 exemption** trusts any local process, and a
   proxy that does not add forwarding headers would defeat the proxied check.
7. **Open (info): no CORS middleware.** Simple cross-origin POSTs with JSON
   bodies from a browser require a preflight that is not answered, which
   blocks them; form-encoded POSTs to handlers that accept them are not
   covered. The token requirement (non-GET needs an Authorization header)
   covers the token-set case.

## SSE routes (all GET unless noted; open by design, no token)

| Route | Module |
|---|---|
| `/api/logs/stream` (media type event-stream) | logs.py |
| `GET .../environments/{env}/console-stream` | environments.py |
| finish progress stream | finish_progress.py |
| sprint live stream | sprint_live.py |
| `POST /api/tickets/bulk` progress stream | bulk_tickets.py (POST, gated) |
| `POST /api/projects/init` stdout stream | projects.py (POST, gated) |
| `POST .../preflight-fix` stream | sprint_preflight.py (POST, gated) |

Findings: GET SSE streams expose logs, console output and sprint state to any
client that can reach the port (and pass the Host check). Console and log
output can contain secrets printed by deploy scripts; the redaction added here
covers only the gh login flow. Recommend a follow-up to apply `redact_secrets`
to console-stream and log-stream output, and to require the token on
`console-stream`.

## Optional read-token mode (issue #2403)

Closes the "GET/SSE are open" gap for operators who want it. Opt-in via
`COMMANDER_REQUIRE_READ_TOKEN=1`; token is `COMMANDER_READ_TOKEN` or, if unset,
`COMMANDER_API_TOKEN`. Default OFF: behaviour unchanged. Gate: `routers/auth.py::read_auth_gate`
(called from `bearer_auth_gate`). Exempt: `/api/health` (lookout), pages, `/static`,
un-proxied loopback. SSE routes also accept `?token=` (EventSource cannot set headers);
residual risk: the query token can appear in access logs/proxy logs.
