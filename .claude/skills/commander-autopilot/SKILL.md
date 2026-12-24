---
name: commander-autopilot
description: Start an overnight Commander autopilot run from Claude Code with one command. Use when the operator says "overnight sprint", "autopilot", "run these overnight", or "run all ready sprints".
---

# Commander autopilot

Commander runs the night on the server. You only preview, confirm, start and
show the status. Never spawn agents, dispatch, retry or edit code yourself.

1. `cmdr autopilot preview [--project X ...] [--sprints a,b | --all-ready] [--until HH:MM] [--no-fixer]`
   (default is all ready sprints of the current project; pass the operator's
   projects, sprints and stop time through as flags).
2. Confirm the queue with the operator in one line (projects, sprint order,
   anything marked "fix first", est_end).
3. `cmdr autopilot start` with the same flags.
4. `cmdr autopilot status` — print the output verbatim.
5. Stop. Do not poll or orchestrate.

If `cmdr` exits 6 or is missing a command, say so and stop; do not fall back
to raw HTTP.

## Follow-up tickets

A follow-up ticket gets the `follow-up` and `backlog` labels, never a `sprint-N` label, and uses the ticket template (`.github/ISSUE_TEMPLATE/feature.md`) with acceptance criteria. Sign-off moves leftover sprint-labelled tickets to the backlog (#3070).
