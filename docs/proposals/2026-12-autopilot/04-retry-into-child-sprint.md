# Retry failed tickets into a child sprint (sprint-N.k) via API

## What & Why

The operator chose child sprints as the retry model (Run and History mocks: `run.child-retry-note`, `history.child-sprint`, `history.retry-actions`). Today `POST /api/sprints/{label}/rerun` only resets tickets under the same label, and there is no API to create `sprint-N.k`, so autopilot cannot retry the way the UI will show it.

## Acceptance Criteria

- [ ] `POST /api/sprints/{label}/retry-child` with `{"project", "tickets": [..] (default: all failed), "mode": "ticket"|"step", "note": "…"}` creates the next free child label (`sprint-N.1`, `.2`…), moves the tickets to it, writes `parent` in its plan.json and `parent_label` in the lifecycle DB, and returns `{child_label, tickets, mode}`.
- [ ] If an un-dispatched child already exists for the parent, tickets are appended to it instead of creating another (matches "1031.1 already holds #2403").
- [ ] `mode: "step"` keeps the coder branch and resets only the tester step; `mode: "ticket"` resets the branch and both steps (reuse `ticket_retry.reset_ticket`).
- [ ] `note` is posted as an issue comment headed `Retry note (sprint-N.k)` so the next coder/tester reads it.
- [ ] `POST /api/sprints/{child}/dispatch` and `/overnight` accept the child label; History and the board group it under the parent.
- [ ] Tickets not in a failed state → 409 listing them; unknown project → 404.

## Design Refs

- Invariants
- UI surfaces
- Canvas: docs/design/commander-ui-revamp/History.html › history.retry-mode, history.retry-actions, history.child-sprint

## UAT Test Steps

1. With sprint-N having two failed tickets, call retry-child with `mode: "ticket"`. Expected: `child_label` = `sprint-N.1`; both tickets now labelled `sprint-N.1`; History shows N.1 nested under N.
2. Call again with one more failed ticket. Expected: appended to `sprint-N.1`, no `sprint-N.2`.
3. Dispatch `sprint-N.1`. Expected: run starts; Running shows the child label.

## Files to touch

## Out of Scope

- The drawer UI itself (separate UI ticket from the canvas).
