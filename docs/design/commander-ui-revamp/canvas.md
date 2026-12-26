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

## Autopilot

| | |
|---|---|
| Canvas | https://claude.ai/artifact/3sSB9qxGdwP4gpLfyZ9kBc — page "Autopilot" |
| Status | approved for ticketing — 2026-12-21 |
| Viewports | Desktop 1440 wide (AP-Sheet, AP-Run, AP-Night). Mobile 390 × 844 (AP-M-Now, AP-M-Dispatch) |
| Scope | Start an overnight autopilot, watch it while it runs, review the night in the morning |

### Decisions
- Autopilot is **off by default**. It starts only from "Run overnight" (desktop), the "Autopilot (overnight)" checkbox in a dispatch sheet (desktop and mobile), or `cmdr autopilot start`. No schedule, no remembered "on" state.
- **One queue per project**, queues run in parallel and share the ICA slots. A project's queue stops if a sprint merges nothing, its develop merge fails, or it is still not ready after one auto-fix. Other queues continue.
- A sprint **already running** when autopilot starts joins its project's queue as sprint 1 (no waiting, no 409).
- Green sprints **merge into develop** overnight. **No UAT deploy.** UAT sign-off stays with the operator in the morning.
- Stops starting new work at the stop time (default 07:00, current step finishes). Also pauses at 90% usage.
- **Autopilot has its own sidebar entry** above Projects (chip "until 07:00" while running). Route `/autopilot` = the active run, or the latest finished one; `/autopilot/{id}` for a specific night.
- The night page leads with the **morning report**, then **Waiting for UAT sign-off** and **Parked · need you** side by side, then the night timeline, then the repairs table.
- Every automatic repair is logged with evidence. Quarantine, revert, park and fixer commits have **Undo**; infra retries, gate re-runs and ticket retries have no undo (nothing to reverse).
- Mobile: dispatch only builds the queue for **the project being dispatched** (that sprint + the following ready sprints). Adding other projects is desktop only.
- AP-Run also shows the merged ticket list with timing bars and the activity feed; those belong to the "Run & logs" sprint. Autopilot tickets only add the banner, the sidebar entry and the inline repair rows.
- No canvas board for the Overview chip; follow the existing Overview header chip style.

### Artboards and objects (data-ref)

#### AP-Sheet.html — "Run overnight" sheet (desktop, opened from Plan)
| data-ref | What it is |
|---|---|
| `ap.sheet` | Modal: moon icon, title, one-sentence explanation (develop yes, master/prd never) |
| `ap.queues` | One group per project (checkbox, colour, sprint count, est. duration, ends ~). Rows: drag handle, checkbox, order, sprint, title, ticket count, readiness chip (Ready / "N missing AC · fix first" / "Running · joins as first"), estimate. Not-ready projects show as excluded with the reason |
| `ap.estimate` | "Estimated night": time axis start → stop time, one lane per project, sprints as blocks; note that queues share ICA slots |
| `ap.stop` | "Stop starting new work at" time input, helper text (current step finishes, 90% usage pause, queue stops if nothing merges) |
| `ap.repair-switches` | Four switches, all on: infra/held gates (L0) · quarantine pre-existing/flaky (L1) · retry tickets + revert culprit (L2) · fixer agent ≤ 200 lines (L3) |
| `ap.limits` | Collapsed "Limits" summary: attempts per ticket, quarantines per queue, reverts per sprint |
| `ap.footer` | "Merges into develop: yes · UAT deploy: no · Sign-off: you, in the morning", notify line, Cancel, **Start autopilot · N sprints** |

#### AP-Run.html — Run tab while autopilot runs
| data-ref | What it is |
|---|---|
| `ap.sidebar` | Sidebar with **Autopilot** entry + "until 07:00" chip; project rows show "AP 2/2" pills |
| `ap.banner` | Indigo banner above the sprint: queue + position, last merge, stop time, repairs so far; Open night · Pause · Stop |
| `ap.ticket-list` | (Run & logs sprint) one ticket list with timing bars; "started by Autopilot" in the header |
| `ap.inline-repair` | Repair row inside the affected ticket: icon, what happened, proof, undo |
| `ap.activity` | (Run & logs sprint) activity feed with Activity / Raw / Full log |

#### AP-Night.html — Autopilot night / morning report
| data-ref | What it is |
|---|---|
| `ap.report` | Header "Finished 03:12 · every queue empty" (or stop reason), Copy report, Run overnight again; one-sentence summary; 5 figures: sprints merged, tickets merged, parked, repairs, duration + usage |
| `ap.signoff` | "Waiting for your UAT sign-off": sprint, tickets merged, PR; Open UAT · Sign off |
| `ap.parked` | "Parked · need you": ticket, title, why (sprint, reason); Retry or Open |
| `ap.timeline` | "The night": time axis, one lane per project, sprint blocks (x/y), dots = repairs |
| `ap.repairs` | Repairs table: time, where (project · sprint · ticket), level chip (Infra/Quarantine/Revert/Retry/Gate/Fixer), what happened, evidence link, Undo where reversible; "Showing 7 of N · show all" |

#### AP-M-Now.html — Mobile Now with autopilot
| data-ref | What it is |
|---|---|
| `ap.m-card` | Indigo card on top of Now: "Autopilot", until/ends; bar + x/y per project; current step; repairs + parked counts; Open night · Pause · Stop |

#### AP-M-Dispatch.html — Mobile dispatch sheet with autopilot
| data-ref | What it is |
|---|---|
| `ap.m-dispatch` | Existing dispatch sheet (M-Dispatch) |
| `ap.m-checkbox` | "Autopilot (overnight)" checkbox, **unchecked by default** (checked in the mock), with one-line explanation |
| `ap.m-queue` | Shown only when checked: this project's queue (order, sprint, readiness, estimate), stop time, fixer on/off; confirm becomes **Start autopilot · N sprints** |

Placeholder data (sprint numbers, ticket titles, times, repairs) is illustrative, not a requirement.

## UAT fixes 23 Dec

| | |
|---|---|
| Canvas | https://claude.ai/artifact/3sSB9qxGdwP4gpLfyZ9kBc — page "UAT fixes 23 Dec" |
| Status | approved for ticketing — 2026-12-23 |
| Files | `UF-*.html/.png` = build from these. `UF-*-changes.html/.png` = same screen with numbered orange boxes marking what changed (for reviewers) |

## Decisions
- **One light theme everywhere** (desktop and mobile). The OS dark setting must not switch any page to dark. A full dark theme, if ever, comes for all pages at once.
- **Project header**: folder icon + project name + Issues ↗ (no env chip here on desktop: the one under "Commander" in the sidebar is the only one; mobile keeps its chip because it has no sidebar), then Live, then **Resync from GitHub** and **Bulk create** (both primary black, same style as the old "+ New sprint"). Removed: empty dropdown, blank grey pill, + New ticket, ··· menu, + New sprint in the tab row. New sprints are created through Bulk create (target "New sprint").
- **Tab counts** (e.g. History) show a number or nothing — never an empty pill.
- **Plan**: "What to do, in order" only when it has items. **Run overnight** (40 px, indigo outline) sits on the Draft header row, right above the draft list. Empty draft list = one dashed line pointing to Bulk create.
- **Sprint card**: "not estimated" instead of "0h of 3h" when tickets lack estimates; show draft age ("draft for 22 days") after 7 days. ··· menu: Edit sprint · Move ticket(s) to backlog · Delete sprint (works with tickets in it: they go to the backlog first, after a confirm).
- **One sprint state**: a sprint waiting for UAT sign-off appears in Plan only as a sign-off item, never also as a "Ready" draft with Run.
- **Backlog panel** is read-only: count, search, one row of filters (All · Ready · No AC · No estimate · Size ▾), list rows with chips. No drag, no checkboxes, no ···.
- **Run, nothing running**: baseline line + one idle card (last run, Go to Plan, ▶ Run next ready sprint). No skeleton boxes. 16 px between blocks, 20 px page padding.
- **Overview**: idle progress = "—" only; current-sprint link in normal link style.
- **Mobile**: project name next to the icon (tap = switch project). No New sprint button. History search filters sprints (number or name); filter chips same height, scroll sideways; every Needs-you card has one full-width 40 px action + 40 px ···.

## Boards
| File | Screen | Numbered changes in -changes.png |
|---|---|---|
| UF-Plan | Viral Radar → Plan | 1 header · 2 Resync/Bulk create · 3 Run overnight · 4 Sprint 29 card · 5 Backlog · 6 History count |
| UF-PlanIdle | Commander → Plan, nothing drafted | 1 no blank card · 2 empty draft line · 3 header |
| UF-Run | Run, nothing running | 1 skeletons hidden · 2 spacing · 3 idle actions |
| UF-Overview | Overview | 1 light theme · 2 idle progress · 3 link style |
| UF-M-History | Mobile History | 1 project name · 2 no New sprint · 3 sprint search + chips · 4 button sizes |

Placeholder data (sprint numbers, tickets, counts) is illustrative.

## Overview 24 Dec

| | |
|---|---|
| Canvas | https://claude.ai/artifact/3sSB9qxGdwP4gpLfyZ9kBc, page "Overview 24 Dec" |
| Status | approved for ticketing, 2026-12-24 |
| Files | `OV-*.html/.png` = build from these. `OV-*-changes.html/.png` = same screens with numbered orange boxes, for reviewers |

### Decisions
- **Loading**: moving bar at the top of the content, spinner + words beside each heading, shimmering rows in the shape of the content. Each section fills in on its own. After 10 s: "Still loading… N s". On failure: the reason + Retry.
- **Usage chips**: "ICA 0 today" and "Subscription · 5h" are removed. One chip: "ICA n of N slots busy".
- **Sign off all** covers finished sprints only, through a confirm where each sprint can be unticked.
- **Skip** on Not ready rows. Skipped sprints collapse into one line with Show. A skipped sprint comes back when its tickets change.
- **Provider pill** (`claude-ica` violet, `claude` orange) beside Running.
- **One color per project** everywhere: Commander blue #3B82F6, Perf Coach violet #8B5CF6, Lookout teal #0D9488, Viral Radar orange #F97316. Status is shown by the pill, never by the square.
- **Projects table**: "Started by" column removed; current sprint is a link.
- **Environments**: every registered project, 17 px project heading with its color square, repo at 13 px, a thicker line between projects.

### Boards
| File | Screen | data-ref (change number) |
|---|---|---|
| OV-Loading | Overview while loading | ov.loading-bar (1) |
| OV-Main | Overview | ov.ica-slots (2) · ov.signoff-all (3) · ov.attention, ov.skipped (4) · ov.projects (5) · ov.sidebar-colors (6) · ov.environments (7) |
| OV-SignoffAll | Sign off all, confirm | ov.signoff-dialog (3) |

Numbers and sprint names are sample data. Viral Radar shows `claude` only to show both pill styles.
