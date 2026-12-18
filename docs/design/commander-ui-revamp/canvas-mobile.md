# Commander UI revamp — mobile (append to canvas.md)

| | |
|---|---|
| Canvas | https://claude.ai/artifact/3sSB9qxGdwP4gpLfyZ9kBc — page "Mobile" |
| Status | approved for ticketing — 2026-12-15 |
| Viewport | 390 × 844 (iPhone 14/15). Breakpoint: < 768 px uses the mobile layout |
| Scope | Run dashboard, Plan (dispatch, merge + sign off, retry), Bulk create. Everything else is desktop only |

## Decisions
- Bottom tab bar: **Now · Plan · Create**. No History tab on mobile; failures and merges surface in Now.
- Write actions use bottom-sheet confirmations (Retry, Dispatch). Merging to master never available on mobile.
- Dispatching while the project already runs **queues** the sprint instead of failing.
- Desktop only: History browsing, Deploy, Settings, estimation, backlog drag & drop, sprint edit/reorder, full logs, label presets, templates, attachments, environments table. Show "Open on desktop" where linked.
- Delivered as the same web app (responsive) over Tailscale, installable as a PWA.

## Artboards and objects (data-ref)

### M-Now.html — Now (all projects)
| data-ref | What it is |
|---|---|
| `m.header` | Title, Live dot + env, usage chip (Subscription %), ICA slots chip |
| `m.running` | One card per running sprint: project, sprint, overnight chip, segmented bar, x/y, current ticket + step + elapsed, failed count; tap → Run |
| `m.needs-you` | Rows with one action each: Failed → Retry, Merge → Finish, Not ready → Fix |
| `m.idle-projects` | Idle projects with last run and a Plan button |
| `m.tabbar` | Bottom tabs Now · Plan · Create (≥ 56 px, safe-area padding) |

### M-Run.html — Run (one sprint, live)
| data-ref | What it is |
|---|---|
| `m.run-header` | Back, project + sprint, status chip, bar, overnight/retry, started by, elapsed |
| `m.run-controls` | Pause after ticket, Stop (confirm) |
| `m.run-now` | Current ticket + step timer, last ~4 streamed log lines, Full log |
| `m.run-tickets` | All tickets in run order (done, failed, current, queued with size) |
| `m.run-failed-row` | Failed row with reason line; tap → Retry sheet |

### M-Retry.html — Retry sheet
| data-ref | What it is |
|---|---|
| `m.retry-sheet` | Bottom sheet: failed step chip, ticket title, close |
| `m.retry-why` | Failing tests / reason summary, step timings, attempt, Full log |
| `m.retry-mode` | Tester step only (default) / Whole ticket |
| `m.retry-actions` | Note for the agent, **Retry in Sprint N.k**, Edit spec, Move to backlog |

### M-Plan.html — Plan
| data-ref | What it is |
|---|---|
| `m.project-switcher` | Horizontally scrolling project chips |
| `m.plan-running` | Running sprint row → Run |
| `m.plan-merge` | Ready to merge: **Merge + sign off**, Preview |
| `m.plan-draft-ready` | Ready draft with its tickets and **▶ Run** (opens Dispatch sheet) |
| `m.plan-draft-not-ready` | Readiness chips, **Fix readiness**, Run disabled |
| `m.plan-retry` | Sprints with failed tickets → Retry failed |

### M-Dispatch.html — Dispatch sheet
| data-ref | What it is |
|---|---|
| `m.dispatch-sheet` | Project, sprint, tickets, estimate, branch |
| `m.dispatch-preflight` | Preflight checks; warns and queues if another sprint runs |
| `m.dispatch-mode` | Overnight (retry as child sprints, max 2) / Run once |
| `m.dispatch-signoff` | Merge + sign off when green (never master) |
| `m.dispatch-confirm` | **Queue / Start Sprint N** |

### M-Create.html — Bulk create
| data-ref | What it is |
|---|---|
| `m.create-target` | Project select; Backlog / New sprint |
| `m.create-input` | Collapsed paste box (split by ---), Edit |
| `m.create-drafts` | Drafts with checkbox, title, AC count, size |
| `m.create-rejected` | Not ticketed: needs a human, reason, the human step |
| `m.create-post` | Sticky **Post N tickets** |

Placeholder data (sprint numbers, ticket titles, percentages) is illustrative, not a requirement.
