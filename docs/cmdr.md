# cmdr — the Commander CLI

`cmdr` is the one way to operate Commander from Claude Code or a shell. It is a
stdlib-only Python script (`scripts/cmdr.py`) that talks to the Commander
server. After `scripts/install_shell_shortcuts.sh` it is available as `cmdr`;
otherwise run `python3 scripts/cmdr.py ...`.

## Global options and config

```
cmdr [-h] [--url URL] [--project PROJECT] <command> [args]
```

| Option | Meaning |
|---|---|
| `--url URL` | Commander base URL (env `COMMANDER_URL`, default `http://localhost:8000`) |
| `--project PROJECT` | `owner/repo` (env `COMMANDER_PROJECT`) |

Resolution order: flag, then env, then `~/.config/cmdr.toml` (`url`, `project`,
`token`), then default. Write commands need `COMMANDER_API_TOKEN` (or `token`
in the config file); read commands do not.

Every command also accepts:

| Flag | Meaning |
|---|---|
| `--json` | Print JSON only (errors become `{"error": "...", "code": N}`) |
| `--verbose` | Print each HTTP call to stderr (the token is masked) |

## Exit codes

| Code | Meaning |
|---|---|
| 0 | OK |
| 2 | Bad input (bad flag, missing project/token, invalid value) |
| 3 | Not found |
| 4 | Conflict (e.g. a sprint is already running; `ready` reports not ready) |
| 5 | Server unreachable or server error |
| 6 | Server lacks a capability this command needs |

Commands below list only the codes specific to them. Every command can also
return 2 and 5.

## Read commands

### `cmdr version`

Show the running server build.

```
$ cmdr version
b58953d3 (develop, prd)
```

Exit codes: 0, 5.

### `cmdr status [--brief] [--watch MIN] [--project X]`

Show what is running. `--watch MIN` re-polls every MIN minutes (MIN > 0)
until interrupted; a refresh with no change prints only the header line.
`--brief` prints the commander-status skill's fixed block instead: one block
per project, `Commander · HH:MM · <project> running <label>` (or `idle`), then
bar, current ticket, failures with reasons, `Needs you`, and a closing
`Usage:` line. It is deterministic for a given `/api/status` snapshot.
`--project X` may follow the subcommand (same as the global flag).
Needs the server `status` capability. Built from the sprint-state data in
`/api/status`; `--json` prints that data unchanged.

```
$ cmdr status
Commander · 10:52 · 1 running sprint
zealchaiwut/commander · sprint-1031
███████░░░░░░░░ 7/17  ✓7 ✕2 ●1 ○7   elapsed 1h10m · ~1h25m left
● #2408 tester 4m12s  Tiered local DB backups
✕ #2403 tester 3 tests failed
Needs you: sprint-1026 UAT sign-off · #2410 needs-human
```

Idle projects print as one `idle:` line; the `Needs you` line is omitted when
empty.

Exit codes: 0, 6 (no `status` capability), 2 (`--watch` <= 0).

### `cmdr board`

Board sections and their tickets. Needs `--project`.

```
$ cmdr --project zealchaiwut/commander board
draft (2)
  sprint-1035
    #2708 Switch docs and skills to the cmdr CLI
```

Exit codes: 0, 2 (`--project` missing).

### `cmdr runs LABEL`

Runs for a sprint label.

```
$ cmdr runs sprint-1035
```

Exit codes: 0, 3 (unknown sprint).

### `cmdr run RUN_ID`

Detail for one dispatch run (current ticket, step, per-ticket outcome).

```
$ cmdr run 3f2a9c
```

Exit codes: 0, 3.

### `cmdr log ISSUE AGENT [--tail N] [--sprint LABEL]`

Tail an agent's log for a ticket. `AGENT` is `coder` or `tester`. `--sprint`
is required when the sprint cannot be inferred. `--tail N` keeps the last N
lines (N >= 1).

```
$ cmdr log 2708 coder --tail 20 --sprint sprint-1035
```

Exit codes: 0, 2 (cannot infer sprint, `--tail` < 1), 3.

### `cmdr usage [--window 5h|today|7d]`

Token usage by provider. Default window is `today`. Needs the
`usage_summary` capability.

```
$ cmdr usage --window 5h
window: 5h
subscription: total=1230000 calls=410 pct=41
ica: total=860000 calls=212
```

Exit codes: 0, 2 (invalid window), 6.

### `cmdr ready LABEL [--fix]`

Preflight check for a sprint. `--fix` runs the preflight auto-fix (streams
progress, needs token).

```
$ cmdr ready sprint-1035
ready: no
  - unestimated: 2708
```

Exit codes: 0 ready, 4 not ready (or `--fix` reported failures).

## Write commands

All write commands need `COMMANDER_API_TOKEN`; without it they exit 2.

### `cmdr dispatch LABEL [--overnight] [--max-retries N]`

Start a dispatch of every open ticket in the sprint. Prints the run id.
`--overnight` enables the babysitter retry loop, `--max-retries N` (N >= 0)
caps its retries.

```
$ cmdr dispatch sprint-1035
run_7c1e
```

Exit codes: 0, 4 (sprint already running), 3.

### `cmdr stop RUN_ID`

Stop a dispatch run at the next step boundary.

```
$ cmdr stop run_7c1e
stop requested: run_7c1e
```

Exit codes: 0, 3 (unknown run), 2 (no `COMMANDER_API_TOKEN`).

### `cmdr retry LABEL [--tickets N,N] [--note TEXT] [--mode step|ticket]`

Reset failed tickets. `--mode ticket` (default) reruns the whole ticket,
`step` reruns only the tester. If the server lacks `retry_child`, `cmdr`
falls back to a plain rerun and warns on stderr that `--tickets`, `--mode`
and `--note` are not applied. Retry resets; it does not dispatch. Run
`cmdr dispatch` afterwards (or let the overnight queue pick it up).

```
$ cmdr retry sprint-1035 --tickets 2403,2405 --mode step --note "AC2 clarified"
child_label: sprint-1035.1
```

Exit codes: 0, 2 (bad `--tickets`), 3, 4.

### `cmdr finish LABEL [--preview] [--signoff]`

Merge the sprint branch after a green dispatch. `--preview` shows what would
merge without merging. `--signoff` also runs UAT sign-off.

```
$ cmdr finish sprint-1035 --preview
```

Exit codes: 0, 4 (conflict or tickets not green), 3.

### `cmdr bulk FILE|-`

Create tickets in bulk from a JSON file or stdin. Input is an array of prompt
strings, or an object with `prompts` (non-empty array of non-empty strings)
and optional `default_labels` (array of strings), `concurrency` (positive
integer) and `sprint_label`. Max 25 prompts. Prints the server response
(including `job_id`).

```
$ echo '["Add a CSV export to the history tab"]' > prompts.json
$ cmdr bulk prompts.json
job_id: 9b2e...
```

Exit codes: 0, 2 (unreadable file, invalid JSON, invalid fields).

### `cmdr create-sprint [--tickets N,N]`

Create a new sprint, optionally assigning tickets. Prints the sprint label.

```
$ cmdr create-sprint --tickets 2708,2709
sprint-1036
```

Exit codes: 0, 2.

### `cmdr overnight {start,status,stop,report} [QUEUE_ID]`

Server-side overnight queue. The queue runs on the Commander server, so the
night continues even if Claude Code or your terminal closes.

| Flag (start only) | Meaning |
|---|---|
| `--sprints all_ready\|L1,L2` | Sprints to run (default `all_ready`) |
| `--signoff` | UAT sign-off after each green merge |
| `--stop-after HH:MM` | Do not start new sprints after this time |
| `--max-child-retries N` | Child retries per sprint, N >= 0 (default 2) |

`status`, `stop` and `report` need `QUEUE_ID` (exit 2 without it).

```
$ cmdr overnight start --sprints all_ready --signoff --stop-after 07:00
q_4d81
$ cmdr overnight status q_4d81
queue q_4d81: running (1/3)
  sprint-1035: running
$ cmdr overnight stop q_4d81
stop requested: q_4d81 (stopped)
$ cmdr overnight report q_4d81
# Overnight report ...
```

Exit codes: 0, 2, 3 (unknown queue), 4 (a run is already active).

### `cmdr autopilot {start,preview,status,stop,pause,resume,report} [AUTOPILOT_ID]`

One command for an overnight run across one or more projects. Queues of
different projects run in parallel; sprints within a project run in order.
Started explicitly only (no scheduling). `stop`, `pause` and `resume` default
to the active run; `status` and `report` default to the latest run.

| Flag (`start`, `preview`) | Meaning |
|---|---|
| `--project X` | `owner/repo`; repeatable (default: global `--project`) |
| `--sprints a,b` / `--all-ready` | Sprints to queue (default `--all-ready`) |
| `--until HH:MM` | Stop time, Asia/Bangkok (default policy `07:00`) |
| `--no-fixer` | Disable the L3 fixer repair |
| `--watch MIN` (`status`) | Re-print status every MIN minutes |

`preview` has no side effects. Readiness wording per sprint: `ready`,
`fix first`, `running · joins as first`, `excluded`.

```
$ cmdr autopilot preview --project zealchaiwut/perf-coach --all-ready --until 06:00
zealchaiwut/perf-coach
  1. sprint-46 — ready
est_end: 04:10
$ cmdr autopilot start --project zealchaiwut/perf-coach --all-ready --until 06:00
autopilot ap_1a2b
...
$ cmdr autopilot status
autopilot ap_1a2b: running · stop at 06:00
  zealchaiwut/perf-coach: running · sprint 1/1
step: zealchaiwut/perf-coach sprint-46 coding
repairs: 0 · parked: 0
```

Exit codes: 0, 2, 3 (no/unknown run), 4 (run not pausable).

## Recipes

### Run an overnight night

```bash
cmdr usage --window 5h                 # abort if a provider is near its budget
cmdr ready sprint-1035 --fix           # make the sprint ready (exit 4 = not ready)
cmdr overnight start --sprints all_ready --signoff --stop-after 07:00
cmdr overnight status <queue_id>       # monitor only
cmdr overnight report <queue_id>       # morning report
```

### Retry a failure

```bash
cmdr runs sprint-1035                         # find the failed run
cmdr log 2403 tester --sprint sprint-1035 --tail 40
cmdr retry sprint-1035 --tickets 2403 --mode step --note "one line for the agent"
cmdr dispatch sprint-1035
```

### Finish and sign off

```bash
cmdr finish sprint-1035 --preview     # read what will merge
cmdr finish sprint-1035 --signoff     # merge and UAT sign-off
```

Never sign off when the preview shows a conflict or any ticket needs a human.

### Bulk-create tickets

```bash
cat > /tmp/prompts.json <<'JSON'
{"prompts": ["Add a CSV export to the history tab"], "default_labels": ["enhancement"]}
JSON
cmdr bulk /tmp/prompts.json
cmdr create-sprint --tickets 2710,2711
```
