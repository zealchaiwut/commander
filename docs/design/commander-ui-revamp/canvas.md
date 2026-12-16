# Commander UI revamp — desktop

Mobile: see canvas-mobile.md

| | |
|---|---|
| Canvas | https://claude.ai/artifact/3sSB9qxGdwP4gpLfyZ9kBc (private to the operator) |
| Status | approved for ticketing — 2026-12-02 |
| Scope | desktop only (mobile later) · one light theme |
| Exported | static HTML + PNG at 1440 px, from canvas version `1796186028-00eb` |

Agents cannot open the canvas URL (it is behind the operator's claude.ai login).
**The files in this folder are the design source of truth for agents.** The URL
is for humans following a link from a ticket.

## Decisions taken in the mock discussion

- Information architecture: **Overview → Project (Plan · Run · History · More▾)**.
  Issues, Brain, Deploy, Settings move under *More*.
- Overview uses a **dense table** (few projects), plus a cross-project
  "Needs attention" list.
- **No Failures tab.** Failures live inside Run and History, with a failure drawer.
- **Retry = child sprint** (`sprint-N.k`), choosing *tester step only* or *whole ticket*.
- Dispatch is mostly started from Claude Code, so every run shows **Started by**.
- Remote dispatch from the UI is a later feature (shown as `later`).

## Artboards and objects

Each object below carries `data-ref="<id>"` in the exported HTML. Cite it in
tickets as `Run.html › run.failure-row`.

### Main.html — Overview · `#artboard-Main`
| data-ref | What it is |
|---|---|
| `shell.sidebar` | Left nav: Overview (attention count), projects with running-sprint pill, Global settings |
| `overview.needs-attention` | Cross-project list: failed tickets (Open log / Retry → N.1), ready to merge (Finish), UAT waiting (Sign off), not ready (Fix readiness) |
| `overview.projects-table` | Dense table: status, current sprint, segmented progress (done/failed/running), now-on step, started by, last run, backlog, 1st-pass, rework |
| `overview.environments` | prd/uat branch, commit, status, port, drift |
| `overview.remote-dispatch` | Placeholder button marked *later* |

### Plan.html — Plan · `#artboard-Plan`
| data-ref | What it is |
|---|---|
| `project.header` | Project title, repo, Live dot, + New ticket, ⋯; tabs Plan · Run · History (failed count) · More▾ |
| `plan.sprint-row-running` | Collapsed row for the running sprint with progress + View run |
| `plan.sprint-row-ready` | Collapsed ready sprint: one primary **Run**, rest in ⋯ |
| `plan.sprint-actions-menu` | ⋯ menu: Preflight, Reconcile, Copy dispatch / overnight command, Delete draft |
| `plan.sprint-not-ready` | Expanded not-ready sprint: primary **Fix readiness**, Run disabled, ticket rows with AC/size chips |
| `plan.readiness-checklist` | 2×2 checks: missing AC, unestimated, branch collisions, budget |
| `plan.backlog-panel` | Searchable backlog with filters (All / Ready / Needs AC / SIT) and drag handles |

### Run.html — Run (live) · `#artboard-Run`
| data-ref | What it is |
|---|---|
| `run.header` | Status, sprint, started-by chip, overnight retries, Pause after ticket / Skip / Stop, segmented bar, counters |
| `run.tickets` | Ticket list in run order with per-step chips (coder/tester) and durations |
| `run.failure-row` | Failed ticket row: reason line, failed step chip, Log, Retry |
| `run.current-row` | Running ticket: highlighted row, live step timer |
| `run.child-retry-note` | Footer explaining retries go to `sprint-N.1` |
| `run.log-tail` | Current step log tail (dark mono) + Full log |
| `run.events` | Run event timeline (dispatched by, babysitter resets, failures) |

### History.html — History + failure drawer · `#artboard-History`
| data-ref | What it is |
|---|---|
| `history.filters` | Status filter chips (All / Failed tickets / Partial / Ready to merge / Waiting UAT / Done) + search |
| `history.sprint-card` | Sprint card with failed tickets inline |
| `history.child-sprint` | Nested child sprint (`sprint-N.k`) under its parent |
| `history.tidy-chip` | "⚠ N to tidy" chip replacing loose-end banners |
| `history.failure-drawer` | Right drawer for one failed ticket: steps, why it failed, log excerpt |
| `history.retry-mode` | Retry as: tester step only / whole ticket, optional note for the agent |
| `history.retry-actions` | Retry in Sprint N.k (primary), Edit spec & retry, Move to backlog |

## Placeholder data

Sprint 1031 at 7/17, the two failures, log lines, Perf Coach numbers and
Sprints 1022/1023 are illustrative. Ticket titles/numbers are real.
