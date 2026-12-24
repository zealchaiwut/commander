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
- **`/commander-status watch [minutes]`** → `cmdr status --brief --watch <minutes>`
  (default 3) until nothing is running, the operator interrupts, or 8 hours
  pass. An unchanged refresh prints only the first header line.
- **`/commander-status <sprint-label>`** → snapshot of that sprint's project
  (`--project owner/repo`).

## What to fetch

Run one command and print its output **verbatim inside a code block**:

```bash
cmdr status --brief [--project owner/repo]          # snapshot
cmdr status --brief --watch <minutes> [--project X]  # live watch
```

Add nothing before or after the code block, except one line when a command
failed (`cmdr status --brief failed: exit 5, server unreachable`). Do not
summarise, reorder or reword the block; `cmdr` already renders the Output
format below from `/api/status`, deterministically.

## Output format (keep it this shape)

`cmdr status --brief` prints exactly this for the fixture in
`tests/fixtures/api_status_brief.json` (asserted by
`tests/test_cmdr_status_brief__exact_output.py`):

```
Commander · 10:52 · commander running sprint-1031 · overnight 2/5
██████░░░░░░░░░ 7/17  ✓7 ✕2 ●1 ○7   elapsed 1h10m · ~1h20m left
● #2408 tester 4m12s  Tiered local DB backups and an automated restore test
✕ #2403 coder timed out (heartbeat) · ✕ #2405 tester 3 tests failed
Needs you: sprint-1026 ready to merge · sprint-1024 UAT sign-off

Commander · 10:52 · perf-coach idle
✕ sprint-180 run stalled
Needs you: #2258 needs-human

Commander · 10:52 · lookout idle
Usage: subscription 41% today · ICA 62.5% today · cap 2/2 slots busy
```

Rules: one project per block, blank line between blocks; header is
`Commander · HH:MM · <project> running <label>` or `… <project> idle`, and the
first header carries ` · overnight done/total` while an overnight queue runs;
failures always shown with the reason (first line, max 80 chars); a "Needs
you" line only when non-empty; the Usage line closes the last block and only
shows what `/api/status` reports; times in the operator's local time.

When a watched run finishes, print a final block (result, merged PR, child
sprints created, needs-human tickets) and stop watching.

## Fallback — raw HTTP (only when `cmdr status --brief` exits 6)

Exit 6 means the server lacks the `status` capability. Only then, GET
`/api/status` (or the older `/api/running`, `/api/sprints/dispatch/{run_id}`,
`/api/sprints/pending-signoff`) and render the Output format above by hand.
Any other exit code (2–5) is reported in the one failure line, not worked
around.

## Follow-up tickets

A follow-up ticket gets the `follow-up` and `backlog` labels, never a `sprint-N` label, and uses the ticket template (`.github/ISSUE_TEMPLATE/feature.md`) with acceptance criteria. Sign-off moves leftover sprint-labelled tickets to the backlog (#3070).
