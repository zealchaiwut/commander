---
name: commander-autopilot
description: Run a queue of Commander sprints unattended (overnight) from Claude Code — dispatch, babysit, retry failures as child sprints, fix specs, merge and UAT sign-off, then move to the next sprint until all are done. Use when the operator says "run these sprints overnight", "autopilot", "run all draft sprints", or "keep going until everything is done".
---

# Commander autopilot (multi-sprint, overnight)

You drive Commander with the **`cmdr` CLI** (`docs/cmdr.md`). Commander spawns
the privileged coder / tester agents itself; you never run
`claude -p --dangerously-skip-permissions`, never spawn or dispatch agents
yourself, never edit code on sprint branches, and never merge `develop → master`
(the operator owns production — PRODUCT.md "Human owns production").

Raw HTTP is a **labelled fallback only**: use it solely when `cmdr` exits 6
(server lacks the capability) or lacks the command, and say so in the report.

**The night runs on the server.** `cmdr overnight start` creates a server-side
queue that dispatches, retries, merges and signs off by itself, so **the night
continues if Claude Code closes**. Your job is to start it, then only monitor
and report. You never dispatch, retry or spawn agents yourself while the queue
is live.

## 0. Setup (once per session)

```bash
export COMMANDER_URL="${COMMANDER_URL:-http://localhost:8000}"   # prd dashboard; UAT is :8001
export COMMANDER_PROJECT="${COMMANDER_PROJECT:-zealchaiwut/commander}"   # owner/repo
# writes need COMMANDER_API_TOKEN in the environment
cmdr version                                                     # exit 5 = server down
```

Ask the operator **once, up front**, then never again during the run:

| Input | Default | `cmdr overnight start` flag |
|---|---|---|
| Sprints to run | all ready sprints | `--sprints all_ready` or `L1,L2` |
| Child retries per sprint | 2 | `--max-child-retries 2` |
| Auto UAT sign-off after a green merge | **yes** | `--signoff` |
| Stop starting new sprints after | 07:00 local | `--stop-after 07:00` |
| Usage ceiling (pause when any provider ≥) | 90 % of budget | checked by you before start |

If the operator is not around, use the defaults and say so on the first line of
the morning report.

## 1. Pre-flight

1. `cmdr status` — if something is already running for this project, wait for
   it (poll every 5 min); `overnight start` exits 4 while a run is active.
2. `cmdr usage --window 5h` (see commander-usage). Abort the night if any
   provider is already at the ceiling.
3. For each sprint to run: `cmdr ready <label> --fix`. Exit 4 after `--fix`
   means the sprint is not ready (dependency cycle, file overlap, failures):
   leave it out of `--sprints`, record why.
4. A ticket whose body needs a human decision or manual work (see the
   commander-bulk-create skill's feasibility rules) must not run: label it
   `needs-human`, record it, leave it out.

## 2. Start the queue

```bash
cmdr overnight start --sprints all_ready --signoff --stop-after 07:00 --max-child-retries 2
# prints the queue id
```

Write the queue id to `.commander/runtime/autopilot-state.json`. From here on
you **only monitor and report**.

## 3. Monitor (read-only)

Poll with `sleep 300` between calls (one Bash call per poll, keep output to the
status line):

```bash
cmdr overnight status <queue_id>
```

For detail only when something looks stuck: `cmdr status`, `cmdr runs <label>`,
`cmdr run <run_id>` and `cmdr log <issue> <coder|tester> --sprint <label> --tail 40`.

If the server reports the queue stuck, or you hit the **stuck rule** (same
step for > 45 min with no new log lines), run
`cmdr overnight stop <queue_id>`, record "stuck", and tell the operator. Do
not take over the dispatch yourself.

When tickets fail, the server queue retries them as child sprints. You may
diagnose from `cmdr log` and record the class in the report:

| Class | Signal |
|---|---|
| **infra** | heartbeat expired, timeout, 429/5xx, proxy unreachable |
| **spec** | tester says AC ambiguous / contradicts code |
| **code** | tests failed, contract mismatch, lint |
| **human** | needs credentials, external account, product decision |

Never weaken or delete an acceptance criterion to get a pass. Spec and human
failures go in the report under "Needs you".

## 4. Loop control, resume and stop

- On session restart read `.commander/runtime/autopilot-state.json`, then
  `cmdr overnight status <queue_id>` and keep monitoring. Never start a second
  queue while the first is live.
- The queue ends by itself when the sprints are done, `--stop-after` passes, or
  you or the operator run `cmdr overnight stop <queue_id>`.
- Pause (stop the queue) if usage reaches the ceiling:
  `cmdr usage --window 5h`.

## 5. Morning report

```bash
cmdr overnight report <queue_id>
```

Print it, then add what the server cannot know and write the whole thing to
`.commander/runtime/autopilot-<YYYY-MM-DD>.md`:

```
Autopilot — <date> · <project>
Assumptions: <defaults used, if any>
<cmdr overnight report output>
Needs you: <needs-human tickets · sprints not ready · sprints ready to merge>
Usage: <cmdr usage summary line>
```

## Fallback — raw HTTP (only when `cmdr` exits 6 or lacks the command)

Labelled fallback; each line is the endpoint behind the `cmdr` command:

| `cmdr` | Raw fallback |
|---|---|
| `cmdr overnight start` | `POST /api/overnight-queue` |
| `cmdr overnight status/stop/report` | `GET\|POST /api/overnight-queue/{id}[/stop\|/report]` |
| `cmdr ready --fix` | `GET /api/sprints/{L}/preflight`, `POST …/preflight-fix` |
| `cmdr retry` | `POST /api/sprints/{L}/retry-child` (or `…/rerun`) |
| `cmdr finish` | `POST /api/sprints/{L}/complete-after-dispatch` |

Writes send `Authorization: Bearer $COMMANDER_API_TOKEN`.

## Never

- spawn agents yourself, dispatch while the queue is live, push to
  sprint/feature branches, or edit code;
- merge `develop → master` or deploy prd;
- start a second queue while one is live;
- ask the operator questions mid-night — decide by the table above and report.
