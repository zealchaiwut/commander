---
name: commander-autopilot
description: Run a queue of Commander sprints unattended (overnight) from Claude Code — dispatch, babysit, retry failures as child sprints, fix specs, merge and UAT sign-off, then move to the next sprint until all are done. Use when the operator says "run these sprints overnight", "autopilot", "run all draft sprints", or "keep going until everything is done".
---

# Commander autopilot (multi-sprint, overnight)

You drive Commander **over HTTP only**. Commander spawns the privileged coder /
tester agents itself; you never run `claude -p --dangerously-skip-permissions`,
never edit code on sprint branches, and never merge `develop → master` (the
operator owns production — PRODUCT.md "Human owns production").

Your job is the loop a human would otherwise sit through: pick the next ready
sprint → run it → read failures → fix what is fixable → retry → merge + sign off
→ next sprint → write a morning report.

## 0. Setup (once per session)

```bash
export COMMANDER_URL="${COMMANDER_URL:-http://localhost:8000}"   # prd dashboard; UAT is :8001
export PROJECT="${PROJECT:-zealchaiwut/commander}"               # owner/repo — never a bare slug
AUTH=(-H "Authorization: Bearer ${COMMANDER_API_TOKEN}")         # writes only; GETs are open
J=(-H "Content-Type: application/json")
STATE=".commander/runtime/autopilot-state.json"                  # resume file (see §6)
```

Ask the operator **once, up front**, then never again during the run:

| Input | Default |
|---|---|
| Sprints to run | all draft sprints on the board, in board order |
| `max_retries` per dispatch (babysitter) | 2 |
| Max child retries per sprint (`sprint-N.1`, `.2`) | 2 |
| Auto UAT sign-off after a green merge | **yes** (operator asked for run → sign-off) |
| Stop starting new sprints after | 07:00 local |
| Usage ceiling (pause when any provider ≥) | 90 % of its budget (see commander-usage skill) |

If the operator is not around to answer, use the defaults and say so on the
first line of the morning report.

## 1. Pre-flight for the whole night

1. `GET $COMMANDER_URL/api/running?project=$PROJECT` — if anything is running for
   this project, wait for it (poll every 5 min) or ask; never start a second run
   (409 `sprint-already-running`).
2. `GET /api/settings/provider` → `provider` (`anthropic` = subscription, `ica`).
3. **Concurrency cap (ICA).** `GET /api/settings` → `ica_max_concurrency`
   (default 2 if the field is absent — it ships with the ICA-slots ticket).
   When provider is `ica`:
   - run **one sprint at a time across all projects** — check
     `GET /api/running` without `project=` and wait while any other project runs;
   - if `GET /api/llm/slots` exists, never start a dispatch while
     `in_use + waiting >= cap`;
   - if the server has no slot gate yet, the per-sprint pipeline still uses up to
     `max_coder_slots + 1` agents: if that exceeds the cap, tell the operator once
     and set `pipeline_mode` off for the night only if they agree.
4. Usage: run the **commander-usage** skill's summary. Abort the night if any
   provider is already at the ceiling.
5. Build the queue: `GET /api/board?project=$PROJECT` → `sections.draft[]` (board
   order). Keep only the sprints the operator chose. Write `$STATE`.

## 2. Make each sprint ready

For each sprint label `L` in the queue:

1. `GET /api/sprints/$L/preflight?project=$PROJECT`.
2. If `warnings.missing_ac` or `warnings.unestimated` is non-empty:
   `POST /api/sprints/$L/preflight-fix?project=$PROJECT` (SSE; read until the
   `done` event), then re-run preflight.
3. If preflight still reports a **cycle** or **file-overlap conflict**, skip the
   sprint, record why, continue with the next one. Do not reorder tickets
   yourself.
4. A ticket whose body needs a human decision or manual work (see the
   commander-bulk-create skill's feasibility rules) must not run: label it
   `needs-human` (`gh issue edit N --add-label needs-human --remove-label $L`),
   record it, continue.

## 3. Run it

```bash
curl -s "${AUTH[@]}" "${J[@]}" -X POST "$COMMANDER_URL/api/sprints/$L/overnight" \
  -d "{\"all\": true, \"repo\": \"$PROJECT\", \"max_retries\": 2}"
# → {"overnight_id": "...", "status": "queued", ...}
```

Poll `GET /api/sprints/overnight/{overnight_id}` with `sleep 300` between polls
(one Bash call per poll; keep output to the status line). Statuses:
`queued | dispatching | retrying | done | exhausted | stopped`.

For tick-level detail only when something looks stuck:
`GET /api/sprints/dispatch/{current_dispatch_id}` and
`GET /api/sprints/$L/dispatch-log?project=$PROJECT`.

**Stuck rule:** same `current_dispatch_id` + same step for > 45 min with no new
log lines → `POST /api/sprints/overnight/{id}/stop`, record "stuck", go to §4.

## 4. When tickets fail — diagnose, fix, retry as a child sprint

For every failed ticket, read its dispatch log tail and classify:

| Class | Signal | What you do |
|---|---|---|
| **infra** | heartbeat expired, timeout, 429/5xx, proxy unreachable, `claude CLI not found` | no spec change; back off 10 min (30 min on 429) then retry |
| **spec** | tester says AC ambiguous / contradicts code / missing Design Ref / contract assertion looks wrong | edit the issue: append a `## Clarification (autopilot)` section with the concrete fix (never delete AC); then retry |
| **code** | tests failed, contract mismatch, lint | retry with mode `step` (tester-only) once, then `ticket` (whole ticket) |
| **human** | needs credentials, external account, product decision, manual data | label `needs-human`, remove from the sprint, do **not** retry |

Retry, child-sprint way (preferred, once the child-retry API ships):

```bash
curl -s "${AUTH[@]}" "${J[@]}" -X POST "$COMMANDER_URL/api/sprints/$L/retry-child" \
  -d "{\"project\": \"$PROJECT\", \"tickets\": [2403, 2405], \"mode\": \"ticket\", \"note\": \"<one line for the agent>\"}"
# → {"child_label": "sprint-1031.1", ...}  then run §3 on the child label
```

Fallback until that endpoint exists (404): `POST /api/sprints/$L/rerun`
`{"repo": "$PROJECT"}` (resets failed tickets under the same label), then §3
again on `$L`.

Limits: at most **2 child retries per sprint** and **3 attempts per ticket**
across the night. A ticket that hits the limit → `needs-human` + record. Never
weaken or delete an acceptance criterion or design-contract assertion to get a
pass.

## 5. Merge and sign off

When every remaining ticket of `L` (and its children) is green:

```bash
# preview first — read what will merge
curl -s "${AUTH[@]}" "${J[@]}" -X POST "$COMMANDER_URL/api/sprints/$L/complete-after-dispatch" \
  -d "{\"project\": \"$PROJECT\", \"preview\": true}"
# then for real (merges sprint/<L> → develop; uat_signoff runs Finish + closes UAT tickets)
curl -s "${AUTH[@]}" "${J[@]}" -X POST "$COMMANDER_URL/api/sprints/$L/complete-after-dispatch" \
  -d "{\"project\": \"$PROJECT\", \"uat_signoff\": true}"
```

Do **not** sign off when: the preview lists a conflict, a design-contract gate
was `SKIP`, or any ticket is `needs-human`. Leave the sprint as *ready to merge*
and record it for the operator.

Child sprints are signed off together with their parent (`uat-signoff` includes
`sprint-N.k` labels).

## 6. Loop control, resume and stop

- After each sprint: update `$STATE` (`{queue, done, skipped, needs_human,
  current: {label, overnight_id}}`), re-check usage (commander-usage) and the
  time window, then take the next sprint.
- On session restart, read `$STATE` first and continue — never re-dispatch a
  sprint whose overnight run is still live (`GET /api/running`).
- Stop the night when: queue empty · 2 sprints in a row ended with nothing
  merged · usage ceiling hit · past the stop time · operator writes a file
  `.commander/runtime/autopilot.stop`.

## 7. Morning report

Write `.commander/runtime/autopilot-<YYYY-MM-DD>.md` and print it:

```
Autopilot — <date> · <project> · provider <anthropic|ica> (cap <n>)
Assumptions: <defaults used, if any>

| Sprint | Result | Tickets | Retries | Merged | Signed off |
|---|---|---|---|---|---|
| sprint-1030 | done | 1/1 | 0 | PR #… | yes |
| sprint-1031 | done via 1031.1 | 17/17 | 1 child | PR #… | yes |
| sprint-1032 | skipped — dep cycle #2229→#2270 | – | – | – | – |

Needs you: #2403 needs-human (needs ICA prod credentials) · sprint-1032 cycle
Spec edits made: #2405 (clarified AC2 threshold = 7 days)
Usage: subscription 41 % of 5h window · ICA 1.2M tokens today (62 %)
```

## Never

- spawn agents yourself, push to sprint/feature branches, or edit code;
- merge `develop → master` or deploy prd;
- run two sprints for the same project at once, or exceed the ICA cap;
- ask the operator questions mid-night — decide by the table above and report.
