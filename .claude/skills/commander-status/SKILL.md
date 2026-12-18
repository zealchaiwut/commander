---
name: commander-status
description: Show live Commander sprint status in Claude Code — what is running, ticket-by-ticket progress, failures, what needs the operator, and token usage — and keep refreshing it while a sprint runs. Use for "/commander-status", "how is the sprint going", "watch the run", "status every few minutes".
---

# Commander status (snapshot or live watch)

Read-only. Use the **`cmdr` CLI** first (`docs/cmdr.md`); never start, stop or
retry anything from this skill (that is commander-autopilot's job, or the
operator's). Raw HTTP is a labelled fallback only (last section).

```bash
export COMMANDER_URL="${COMMANDER_URL:-http://localhost:8000}"
export COMMANDER_PROJECT="${COMMANDER_PROJECT:-}"   # owner/repo
```

## Modes

- **`/commander-status`** → one snapshot, then stop.
- **`/commander-status watch [minutes]`** → refresh every *minutes* (default 3)
  until nothing is running, the operator interrupts, or 8 hours pass. One Bash
  call per refresh: `sleep <seconds>` then the GETs. Print only what changed
  since the last refresh plus the one-line header, so the transcript stays short.
- **`/commander-status <sprint-label>`** → snapshot of that sprint only.

## What to fetch

1. `cmdr status` — active dispatch / overnight runs.
2. For each active run: `cmdr overnight status <queue_id>` (queue state, per
   sprint status) and `cmdr run <run_id>` (current ticket, step, per-ticket
   outcomes). `cmdr runs <label>` lists a sprint's runs; `cmdr board` shows
   ticket columns.
3. Live detail when a step has run > 10 min: `cmdr log <issue> <agent> --sprint
   <label> --tail 5`.
4. Needs-attention: sprints ready to merge or sign off from `cmdr board`, plus
   tickets labelled `needs-human` (`gh issue list --repo $COMMANDER_PROJECT
   --label needs-human --state open`).
5. If `.commander/runtime/autopilot-state.json` exists, read it: queue position,
   done / skipped sprints.
6. Usage line from the **commander-usage** skill (summary mode, one line).

If a `cmdr` call fails (exit 5 = server unreachable, 6 = capability missing), say which one in a single line and show the rest — never stop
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

## Fallback — raw HTTP (only when `cmdr` exits 6 or lacks the command)

All GETs: `/api/running` (`cmdr status`), `/api/sprints/overnight/{id}` and
`/api/sprints/dispatch/{run_id}` (`cmdr overnight status`, `cmdr run`),
`/api/sprints/{label}/dispatch-log?project=…` (`cmdr log`),
`/api/sprints/pending-signoff` (`cmdr board`).
