---
name: commander-status
description: Show live Commander sprint status in Claude Code — what is running, ticket-by-ticket progress, failures, what needs the operator, and token usage — and keep refreshing it while a sprint runs. Use for "/commander-status", "how is the sprint going", "watch the run", "status every few minutes".
---

# Commander status (snapshot or live watch)

Read-only. Every call here is a GET; never start, stop or retry anything from
this skill (that is commander-autopilot's job, or the operator's).

```bash
export COMMANDER_URL="${COMMANDER_URL:-http://localhost:8000}"
export PROJECT="${PROJECT:-}"          # owner/repo; empty = all projects
```

## Modes

- **`/commander-status`** → one snapshot, then stop.
- **`/commander-status watch [minutes]`** → refresh every *minutes* (default 3)
  until nothing is running, the operator interrupts, or 8 hours pass. One Bash
  call per refresh: `sleep <seconds>` then the GETs. Print only what changed
  since the last refresh plus the one-line header, so the transcript stays short.
- **`/commander-status <sprint-label>`** → snapshot of that sprint only.

## What to fetch

1. `GET /api/running` (add `?project=$PROJECT` when set) — active dispatch /
   overnight runs per project.
2. For each active run: `GET /api/sprints/overnight/{overnight_id}` (status,
   attempt/max_retries, current_dispatch_id) and
   `GET /api/sprints/dispatch/{run_id}` (current ticket, current step, per-ticket
   outcomes).
3. Live detail when a step has run > 10 min: last 5 lines of
   `GET /api/sprints/{label}/dispatch-log?project=…`.
4. Needs-attention: `GET /api/sprints/pending-signoff`, plus tickets labelled
   `needs-human` (`gh issue list --repo $PROJECT --label needs-human --state open`).
5. If `.commander/runtime/autopilot-state.json` exists, read it: queue position,
   done / skipped sprints.
6. Usage line from the **commander-usage** skill (summary mode, one line).

If a GET fails, say which one in a single line and show the rest — never stop
the watch because one source is down.

## Output format (keep it this shape)

```
Commander · 10:52 · commander running sprint-1031 (overnight, retry 1/3) · autopilot 2/5
███████░░░░░░░░ 7/17  ✓7 ✕2 ●1 ○7   elapsed 1h10m · ~1h25m left
● #2408 tester 4m12s  Tiered local DB backups and an automated restore test
✕ #2403 coder timed out (heartbeat) · ✕ #2405 tester 3 tests failed
Needs you: sprint-1026 ready to merge · sprint-1024.1 UAT sign-off
Usage: subscription 41% (5h) · ICA 62% today · cap 2/2 slots busy
```

Rules: one project per block; failures always shown with the reason; a
"Needs you" line only when non-empty; times in the operator's local time.
On a watch refresh where nothing changed, print just the header line with the
new time.

When a watched run finishes, print a final block (result, merged PR, child
sprints created, needs-human tickets) and stop watching.
