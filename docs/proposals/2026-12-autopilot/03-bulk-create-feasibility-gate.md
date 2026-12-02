# Bulk create rejects requirements that need a human instead of drafting tickets

## What & Why

Overnight autopilot only works if every ticket is finishable by the coder/tester agents. Today the BA drafts anything it is given, including "rotate the ICA key" or "decide table vs cards", which then fail at 3 a.m. Make the BA classify each requirement and have the bulk job reject human-only ones with a clear reason, visible in the UI and the API.

## Acceptance Criteria

- [ ] The bulk BA prompt (`apps/dashboard/startup.py`, `_run_single_ba_ticket`) asks for three extra JSON fields: `agent_feasible` (bool), `human_reason` (string), `human_steps` (array of strings), using the feasibility rules in `.claude/skills/commander-bulk-create/SKILL.md` §2.
- [ ] A draft with `agent_feasible: false` ends in state `rejected_human` with `error = "Needs a human: <human_reason>"`; it is never posted by the flusher.
- [ ] `POST /api/tickets/bulk/{job_id}/post-selected` including a `rejected_human` index returns 422 naming the index and reason.
- [ ] `GET /api/tickets/bulk/{job_id}` includes `rejected: [{index, prompt, human_reason, human_steps}]` and the job summary counts rejected separately.
- [ ] Bulk create UI shows rejected rows in red with the reason and human steps, and they cannot be selected.
- [ ] Missing/invalid `agent_feasible` in BA output is treated as feasible (backward compatible) but logged as a warning.

## Design Refs

- UI surfaces
- Agent and ticket contracts

## UAT Test Steps

1. Bulk create with prompts `["Add a 'copy run id' button to the Run header", "Create the Slack app and paste its webhook into prd .env"]`. Expected: #0 `draft_ready`; #1 `rejected_human` with a reason mentioning credentials/manual setup.
2. Try `post-selected` with index 1. Expected: 422 with the reason.
3. Open the bulk create screen for that job. Expected: row 1 red, not selectable, human step shown.

## Files to touch

## Out of Scope

- Splitting mixed requirements automatically (the Claude Code skill does that before submitting).
