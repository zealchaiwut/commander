# Sprint Manager

The sprint manager automates the full BA → Coder → Tester → UAT loop for every
ticket in a sprint. It dispatches Claude Code agents as subprocesses, polls for
results, and generates a sprint summary. There are no quality gates in dispatch;
see CLAUDE.md "There are no quality gates".

![image](./flow.png)

---

## How It Works

A sprint is a GitHub label (`sprint-N`) applied to one or more issues. When you
run a sprint, the manager works through each ticket in order:

1. **Coder** — creates a feature branch, implements the ticket, pushes and labels
   the ticket `SIT`. Today dispatched via Claude Code
   CLI; a Cline-only coder backend is [designed but not implemented](coder-backends.md).
2. **Tester** — checks out the branch, writes pytest tests against each AC item,
   runs them, posts a test report, and merges via `scripts/finish_feature.py`
   if tests pass. `finish_feature.py` is the only place the ticket moves to `UAT`.
3. **Verify** — `dispatch_runner` checks the ticket's labels after each step; a
   ticket that did not advance fails the run, and the runner continues past a
   failed ticket (unless `stop_on_failure`/pipelined) but skips its dependents
   (`Depends on: #N`) with `dependency_failed`, or `dependency_unknown` when the
   dependency fetch errors; skipped tickets stay in backlog. Dependencies are
   ordered first
4. When all tickets are done, a sprint summary issue is filed on GitHub and the
   sprint state JSON is written to `.commander/sprints/` (per-label
   `{label}-state.json` / `{label}-summary-*.md`)

---

## Planning a Sprint

### From the dashboard

Open the **Sprint Mgmt** tab, select a project, and use the backlog section to
multi-select issues. Click **Plan sprint** to assign the `sprint-N` label to the
selected issues and set a sprint goal.

### From the CLI

```bash
python3 scripts/sprint_planner.py --repo owner/repo --sprint 8 \
  --issues 121 122 123
```

---

## Running a Sprint

### From the dashboard

Click **Run sprint** on the Sprint Mgmt tab. The manager starts in the
background and the dashboard polls `/api/sprint-status` every 5 seconds to
show live progress.

### From the CLI

```bash
# label is positional; --repo is optional when sprint.yaml sets repo_name
python3 services/sprint_manager/sprint_manager.py sprint-8 \
  --repo zealchaiwut/commander
```

The sprint manager reads worktree paths from `.commander/sprint.yaml` (see
[Sprint Manager Config](../../.commander/README.md)). It auto-discovers the
config by walking up from the current directory, so it runs from inside any
clone.

---

## Rerunning a Sprint

A finished sprint label is **terminal** — it is never re-dispatched under the
same label. Use `POST /api/sprints/{label}/rerun` to reset failed tickets, then
dispatch again; resetting and running are separate calls. Child sprint labels
(`sprint-N.1`, …) are banned (#2311) and the child-label machinery has been
removed. See [`sprint-lifecycle.md`](../architecture/sprint-lifecycle.md).

---

## Killing a Sprint

Click **Kill sprint** (or the inline kill button on a sprint card) to terminate
the running subprocess and mark the sprint stopped. The sprint summary records
the partial results.

---

## Sprint States

The lifecycle redesign unified the state enum (`db.LIFECYCLE_STATES` +
`canonical_lifecycle()` display mapping). Legacy `cancelled`/`failed` now map to
`needs_rework`; `finished` → `completed`; `planning` → `draft`.

| State | What it means |
|---|---|
| `draft` | Sprint created, not yet preflighted/dispatched |
| `planned` | Preflight confirmed, not yet running |
| `running` | Manager subprocess active |
| `completed` | All tickets reached UAT/done |
| `needs_rework` | A ticket failed, the run was stopped, or the process was lost (carries `end_reason`) — re-run the failed tickets |
| `partial_finished` | Legacy derived state — child sprints no longer exist, so new sprints do not enter it |

---

## Sprint Summary

When a sprint finishes (or is stopped), the manager generates a Markdown summary
and files it as a GitHub issue with the `sprint-summary` label. The summary
includes:

- What shipped (ticket, time taken, outcome)
- What didn't ship (failure category and reason)
- Stats: total tokens, avg ticket time, cost estimate
- Suggested follow-up actions

Sprint state files are also written to `.commander/sprints/sprint-N-state.json`
and `.commander/sprints/sprint-N-summary-YYYY-MM-DD.md`.

---

## What Is Enforced

The seven dispatch-time gates (typecheck, lint, frontend-lint, design, pytest,
monolith, merge-preview) were deleted with the orchestrator. What stands in their
place:

1. The **baseline-delta check** in `scripts/finish_feature.py` — runs the suite on
   the feature branch and refuses the merge if the failure count rises versus the
   recorded baseline (`scripts/record_test_baseline.py`).
2. **CI** on the PR — `build`, `smoke`, `Check stale docs`.
3. `scripts/check_no_live_http_in_tests.py`.

Everything else (tests, ruff, design detection, keeping `server.py` from growing)
is the coder's and tester's own responsibility per their agent prompts.

---

## Coder TDD Workflow

The coder prompt instructs the agent to follow TDD:

1. Read the issue's `## Acceptance Criteria` section
2. Write pytest tests that encode each criterion **before** any implementation
3. Implement until all tests pass
4. Tests must not be deleted, skipped, or weakened to achieve a passing run

If the project has `PRODUCT.md` and `DESIGN.md` at the repo root, the coder
reads them before touching frontend/UI files. Use these to codify design
conventions and anti-patterns.

---

## Configuration

Sprint manager reads `.commander/sprint.yaml`. After cloning, run:

```bash
./.commander/setup.sh
```

Key fields:

```yaml
repo_name: owner/repo

worktrees:
  coder: /path/to/coder-clone
  tester: /path/to/tester-clone

paths:
  scripts_dir: /path/to/scripts
  logs_dir: /path/to/.commander/logs
  sprints_dir: /path/to/.commander/sprints

dashboard:
  api_url: http://localhost:8000
```

---

## Agent Models

| Agent | Default model | Notes |
|---|---|---|
| Coder | `claude-sonnet-4-6` | Via Claude Code CLI (subscription-funded) |
| Tester | `claude-haiku-4-5` | Via Claude Code CLI (subscription-funded) |
| Reviewer | `claude-haiku-4-5` | Via Claude Code CLI (subscription-funded) |
| Estimator | `claude-sonnet-4-6` | Via Claude Code CLI (subscription-funded) |
| Sprint preflight | `claude-haiku-4-5-20251001` | Raw API (charged per token) |

Documentation is owned by lookout, not by a Commander agent. The documentor
wrap-up step and `documentor_model` were removed (#2960); `COMMANDER_SKIP_DOCS`
is ignored if still set. The only wrap-up step is the reviewer. Old runs that
contain a `documentor`/`documenter` step still render read-only in history.

Override per-agent in `sprint.yaml` under `agent_config`:

```yaml
agent_config:
  default_model: claude-sonnet-4-6   # fallback for any agent without a specific override
  coder_model: claude-sonnet-4-6
  tester_model: claude-haiku-4-5
  reviewer_model: claude-haiku-4-5
  estimator_model: claude-sonnet-4-6
```

`default_model` applies to any agent that doesn't have its own key set. Per-agent keys take precedence over `default_model`.

---

## Useful Scripts

| Script | What it does |
|---|---|
| `scripts/sprint_planner.py` | Assign issues to a sprint label |
| `scripts/sprint_review.py` | Run the BA preflight review before a sprint starts |
| `scripts/sprint_init.py` | Initialise a sprint state file |
| `scripts/start_feature.py` | Coder: create and push a feature branch |
| `scripts/finish_feature.py` | Tester: merge feature branch to develop |
| `scripts/post_test_report.py` | Tester: post structured test report as issue comment |
| `scripts/create_ticket.py` | BA: file a new GitHub issue from the feature template |
| `scripts/update_ticket.py` | Move a ticket label (in-progress, SIT, UAT, blocked) |
| `scripts/comment_ticket.py` | Add a comment to an issue |
| `scripts/approve_ticket.py` | Approve a UAT ticket (sets UAT-approved, closes issue) |
| `scripts/reject_ticket.py` | Reject a UAT ticket (sets needs-rework) |
