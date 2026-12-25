# Dashboard

The Commander dashboard is a FastAPI-served single-page app at `localhost:8000`
(PRD) and `localhost:8001` (UAT). It gives you a live view of all Claude Code
agents running across your projects, a sprint board, and a UAT sign-off UI.

---

## UI Overview

The dashboard is organised into two navigation levels:

### Global tabs (top nav)

| Tab | What it shows |
|---|---|
| **Home** | Summary stat cards, per-project active/idle cards, and last 5 agent events |
| **Sprint Mgmt** | Sprint planning, sprint runner, and per-sprint progress for the selected project |
| **Agents** | Live agent event feed — tool calls, token usage, finish events |

The root route `/` and `/home` both load the Home tab (previously called "Overview").

### Project drill-in

Clicking an active project card from the Home tab opens the project detail view at
`/project/{slug}` (current route; `/projects/` is legacy, pending removal). A persistent sidebar lists all tracked projects; a
sub-tab bar lets you switch between Sprint Mgmt, Agents, and Tickets without a
full page reload. The project page shows:

- **Active tickets** grouped by status: In Progress, SIT, UAT, Backlog
- Sprint label per ticket (the `sprint-N` GitHub label)
- Batch "Approve all UAT" button per group
- Individual Approve / Reject buttons on each UAT ticket

---

## PRD and UAT Environments

Commander runs two isolated instances:

| | PRD | UAT |
|---|---|---|
| Port | 8000 | 8001 |
| Branch | `master` | `develop` |
| Database | `apps/dashboard/commander.db` | `uat/apps/dashboard/commander-uat.db` |

Agent hooks post events to the URL in their `HOOK_POST_TARGET` env var
(default `http://localhost:8000/api/agent-event`). UAT agents override this to
`http://localhost:8001/api/agent-event` via their `.claude/settings.json`.

---

## Home Tab

The Home tab (`/`) shows:

- **Stat cards** — counts for active agents, open tickets, running sprints, and UAT-pending tickets
- **Projects section** — active project cards (sprint progress, ticket counts) and an idle deck for projects with no open issues
- **Activity feed** — last 5 agent events across all projects (role, event type, timestamp)

---

## Sprint Mgmt Tab

The Sprint Mgmt tab has a toolbar at the top and a sub-nav bar below it
that switches between three panes: **Board**, **Running**, and **History**.
The active sub-view is persisted to `sessionStorage` per project, so a page
refresh or auto-refresh returns to the same pane instead of snapping to Board.
Deep-links (e.g. from a card header button) always win over the saved pref.

### Toolbar

| Button | Action |
|---|---|
| Trigger Refresh | Re-fetches sprint data from GitHub without a full page reload |
| New Ticket | Opens the BA draft-ticket modal |
| New Sprint | Opens the New Sprint modal to create a sprint label |

### Board sub-view

Shows all sprint columns. Sprint blocks have four visual states:

| State | Appearance |
|---|---|
| Idle | Grey — sprint has tickets but is not running |
| Running | Blue with live progress counter and per-ticket status indicators |
| Completed | Green — all tickets merged or skipped |
| Failed | Red — one or more tickets failed the tester gate |

Running sprints default to **collapsed** on the Board — their live detail lives
in the Running pane. The card header shows an **"Open in Running"** button that
deep-links to the Running pane. Collapse state is tri-state: `'1'` = collapsed,
`'0'` = explicitly expanded by the user, absent = default (collapsed for running,
expanded otherwise).

Finished sprints (`completed`, `ready_to_merge`, `partial_finished`) show a
**"History"** button in the card header that opens the History pane and focuses
that sprint.

The batch-select bar anchors directly above the card of the sprint whose tickets
are selected (single-sprint selection); a cross-sprint selection falls back to
the top of the list.

A **sticky Backlog block** always appears at the bottom of the sprint list,
showing all issues not yet assigned to a sprint. It cannot be reordered past
other sprint blocks via drag-and-drop.

### Running pane

Shows live progress for the currently running sprint. The pane is built from
three stacked pieces: a header **progress gauge**, an **Orchestrator log panel**,
and an **All Issues panel** (the older level-rail and node inspector were
removed).

The **progress gauge** sits in the pane header — a four-segment horizontal bar
(done · retrying · running · queued) with a matching legend, an "X of Y done"
summary, and a stat row (active agents · serial/parallel mode, the retrying
ticket, and the coder/tester time split). It replaces the former "Done X/Y"
metric card, which has been removed from the metrics strip.

The **Orchestrator panel** is a collapsible dispatch-log view with a live
indicator dot. It defaults to ~3 lines and expands to ~15 scrollable lines via
"Show more".

The **All Issues panel** lists every sprint issue grouped by dispatch level.
Locked levels (queued behind a higher level) show a lock icon and caption. Each
row has a status icon, issue number, title, and a right-aligned meta cluster
(size, FIX badge, agent + model, state/time). Clicking a non-locked, non-queued
row expands an inline log tail with a "Full log →" link; the actively-running
row auto-expands.

The Running metrics strip shows the remaining per-issue status cards. The
sprint-level **"Fix rounds X/2" tile has been removed** (it summed per-issue
fix-round counts and was meaningless as a sprint total); fix-round badges appear
on each issue row instead. The strip shows **"Retrying: N tickets"** only while
one or more tickets are currently in a fix round.

### Shared status poller (sprint 1044)

The page runs one recurring poll, `/api/status` every 10s (project data
included), plus the events feed (`static/src/shell/status-poller.js`, #2922).
Sidebar, Overview, Plan, Run and History badges read from it; done/total and
Overview "Last run" come from the server snapshot (#2925). Polling pauses when
the tab is hidden and refreshes immediately when visible. Needs-attention lists
a sprint as "ready to merge" only for an open, unmerged sprint PR with commits
ahead of develop (#2926); `scripts/close_stale_ready_to_merge.py` (dry-run by
default, `--apply` to write) closes stale lifecycle rows.

### History pane

Shows the finished-sprint ledger. Issue rows display the ticket **title** (not
just the number) and are clickable — they open the GitHub issue in a new tab,
matching the Board affordance. Rows that can't resolve a title from the ledger
fall back to the Board's per-sprint ticket cache.

Sprints are ordered newest first by numeric label, deleted sprints are hidden
(`include_deleted=true` shows them) and the list pages with a **Load more**
button. Each sprint carries one derived `display_state`, a **Needs you** section
leads the pane, each sprint has a single primary button, and done sprints are
collapsed. The failure drawer shows chips, the failing step and agent output,
with an in-drawer Log link to the sprint logs page (#2834-#2838).

### Overview (Needs attention, Projects, Environments)

Needs attention renders first with rich rows and a badge equal to the list
length. The Projects table shows idle projects (last sprint done/failed, N/M,
bar, last run), running projects (segmented bar, legend, now on, started by) and
a sprint link for UAT-pending projects. Environments lists only registered
projects (`registered` in `GET /api/deploy/overview`), drift first with the rest
under an expander, with reserved height. Sidebar rows show a status tag and a
status-driven dot colour with an aria-label (#2839, #2840).

Sprint 1068 additions (#3103-#3109): a loading state with a still-loading hint
(10 s) and timeout (45 s); a header **Sign off all** button when 2+ sprints are
finished; **Skip** on Not ready rows (`POST /api/overview/skip`, `/unskip`),
which lapses when the sprint's tickets change; a provider pill on running runs;
one colour per project from `project_colors.py` (status stays in the pill); and
Environments listing every project, with display-only UAT rows for lookout and
viral-radar. Overview attention rows carry `color`; `GET /api/overview` returns
`skipped`. Token usage rows record `provider` (`ica` / `subscription` /
`unknown`).

### Time tracking

Each ticket row in a sprint block shows elapsed wall-clock time (updated live
while the sprint runs). The sprint block header shows the total estimated and
elapsed time across all tickets.

---

## Sprint Progress Bar

Each active project card on the Home tab shows a sprint progress bar when a
sprint is active. The bar shows:

- Ticket count by status (done / UAT / in-progress / pending)
- Sprint label (e.g. "Sprint 7")
- A "Kill sprint" shortcut if the sprint manager is running

---

## UAT Sign-off

When a ticket's GitHub label is `UAT`, it appears in the UAT group on the
project drill-in. From here you can:

- **Approve** — moves the label to `UAT-approved` and closes the issue
- **Reject** — moves the label to `needs-rework` and adds a rejection comment
- **Approve all** — bulk-approves every ticket in the UAT group

After approving, merge `develop` to `master` manually to promote to PRD.

---

## Agent Event Feed

The Agents tab streams events from the SQLite database in real time via
Server-Sent Events (`GET /events`). Each row shows:

- Agent role (coder, tester, ba)
- Event type (tool_used, agent_finished, post_tool_used)
- Tool name or finish reason
- Token usage
- Timestamp

---

## Draft Ticket Modal

The **+ Draft Ticket** button (top-right on Overview) opens a modal where you
can describe a feature, optionally attach screenshots or files, and have the
BA agent generate a structured ticket with acceptance criteria. The draft is
shown for review before being filed as a GitHub issue.

---

## Init Project Modal

The **+ Add Project** button opens the Init Project modal. Enter a GitHub repo
(e.g. `owner/repo`) and a UAT port, and Commander will:

1. Clone the repo into the nested layout (`~/dev/<project>/main`, `uat/`, `coder/`, `tester/`)
2. Create `.commander/sprint.yaml` with the correct paths
3. Add the project to the tracked repos list

---

## Run, Plan And Shell Updates (Sprint 1037)

**Run tab.** A live header shows the running chip, a segmented progress bar,
done/failed/running/queued counts, elapsed time and ETA. Ticket rows carry
coder/tester step chips (the running step shows a live timer), All/Failed/Queued
filters, collapsed done and queued groups, and failed rows with a reason line and
inline Log and Retry. Run events are typed (`heartbeat_expired`, `timeout`,
`failure`) and link to the Full log drawer (#2841, #2842).

**Plan readiness.** `services/sprint_manager/readiness.py` builds one readiness
object per sprint (missing AC, unestimated, branch collisions, estimate versus
budget, each with an inline action). `GET /api/sprints/{label}/preflight`
returns it as `sprint_readiness`; Overview attention rows carry it as
`readiness` (AC and budget only, since Overview sees labels not estimate files).
The checklist, card chip, focus guide and Overview all read it (#2843). Each
sprint row has an actions menu (Preflight check, Reconcile labels, copy dispatch
and overnight commands, Delete draft), there is a single collapsible backlog
panel, and refresh no longer discards typed input (#2844).

**Shell.** An environment chip (UAT or PRD) sits in the header, sidebar links are
labelled, the sidebar collapses to an icon rail, Offline is not shown before the
first load, unknown routes get a styled 404, and Tabler icons are self-hosted
under `static/vendor/tabler` (#2845).

**Diagnostics and Dev report.** The banner reflects real check status instead of
"All systems operational" while checks are unknown, the Theme setting applies to
Diagnostics and Dev report (`static/theme-init.js`), and Dev report offers
Generate now (#2846).

**Readability.** Text meets 4.5:1 contrast via AA tokens, the minimum font size
is 12px, skeleton loaders replace conflicting loading text, and the Issues
row-menu Close shows an 8s Undo that calls `POST /api/issues/{issue_id}/reopen`
(#2847).

---

## Shell Shortcuts

Install once with `bash scripts/install_shell_shortcuts.sh`, then add
`source ~/.commander.zsh` to your `~/.zshrc`.

| Shortcut | Action |
|---|---|
| `start-prd` | Start PRD server on port 8000 |
| `start-uat` | Start UAT server on port 8001 |
| `stop-prd` / `stop-uat` / `stop-all` | Stop servers |
| `restart-prd` / `restart-uat` | Restart a server |
| `cmdr-status` | Show PID, port, branch, and running state |

## Mobile Screens (Sprint 1046)

Below 768px the dashboard swaps the sidebar for a mobile shell. Desktop layout at 768px and wider is untouched. All scripts are plain files in `apps/dashboard/static/`, loaded by the HTML pages (no bundle rebuild).

| Script | Page | Role |
|---|---|---|
| `mobile-shell.js` | all pages | Bottom tab bar (Now, Plan, Create), compact header with Live dot, usage and ICA chips, "Open on desktop" notice |
| `mobile-now.js` | Overview | Now screen: running sprints, needs-you rows (Retry, Finish, Fix), idle projects |
| `mobile-run.js` | `project.html?view=run` | Run screen: header, controls, 4-line live log tail, tickets, failed rows |
| `mobile-retry-sheet.js` | `project.html` | Retry bottom sheet for failed rows (retry via `POST /api/sprints/{label}/retry-child`, or move to backlog) |
| `mobile-token.js` | `project.html` | Wraps mobile write calls; prompts for the API token on a missing token or a 401/403 |

Data comes from the shared status poller; the mobile screens add no timers except the 3s log tail. The API token is stored in localStorage and sent only in the `Authorization` header, never in a URL. Reads never prompt for a token.

## Mobile Plan, Dispatch, Create, PWA and Notifications (Sprint 1047)

| Script / module | Role |
|---|---|
| `mobile-plan.js` | Plan tab: project switcher, running row, ready drafts, needs-a-retry list (from `GET /api/board`). Writes via `mobile-token.js`: Merge + sign off (`complete-after-dispatch` preview then `uat_signoff: true`; on 409 falls back to `finish-bg` + `finish-stream` + `uat-signoff`), Fix readiness (`preflight-fix`), Retry failed (`retry-child`) |
| `mobile-dispatch.js` | Dispatch sheet: preflight summary, Overnight / Run once, sign-off toggle, ICA slots. Sends `mode` and `signoff` to `POST /api/sprints/{label}/dispatch`; a running project is queued server-side (`status: queued`, `queued_after`), never a 409 |
| `mobile-create.js` | Create tab: bulk ticket drafting |
| `sw.js`, `pwa-register.js`, `/manifest.webmanifest` | Installable PWA (HTTPS notes in `docs/runbooks/mobile-pwa-https.md`) |
| `apps/dashboard/notifier.py` | Phone notifications for ticket failed, run finished, run stalled, sprint awaiting sign-off |

Notifications: set `COMMANDER_NTFY_URL` to the ntfy topic URL; unset or empty makes the notifier a no-op. Events come from the dispatch events feed on the snapshot cache tick, deduped and persisted so restarts do not resend. Per-type toggles default on and are managed with `GET` / `PUT /api/notifications/settings` (Settings, "Phone notifications"). `POST /api/notifications/push-subscription` accepts Web Push only from a secure context.
