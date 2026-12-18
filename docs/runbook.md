# Commander Operations Runbook

Operational procedures for running Commander unattended (launchd) and keeping the
repo and host clean. See also [quickstart.md](quickstart.md) and
[workflow.md](workflow.md).

## Log rotation

`prd.log` and the `.commander/logs` agent logs are size-rotated so an unattended
server does not exhaust disk through those two files (issue #762); see the launchd note below.

- **prd.log** — a `RotatingFileHandler` is installed on the root logger at every
  server entry point (`apps/dashboard/run_server.py` and the `server:app` import
  in `apps/dashboard/server.py`). Defaults: `maxBytes=50_000_000` (50 MB),
  `backupCount=10` → `prd.log`, `prd.log.1` … `prd.log.10`, oldest pruned
  automatically. Hard upper bound ≈ 550 MB (override with `COMMANDER_LOG_MAX_BYTES` / `COMMANDER_LOG_BACKUP_COUNT`).
- **launchd stdout/stderr** — when run under launchd (`scripts/install_launchd.sh`), uvicorn's
  stdout/stderr (including its access log) go to `~/Library/Logs/<label>/stdout.log` and
  `stderr.log`. **These are not rotated by the app.** `install_launchd.sh` prints/installs a
  `newsyslog` config (`--print-newsyslog`, `--install-newsyslog`; 10 MB x 5). The plist sets
  `ThrottleInterval=30`, and a scheduled `doctor.py --alert` LaunchAgent (every 6h) alerts on
  expired Claude/GH tokens and crash loops (`.commander/alerts/`). `start_prd.sh` sends shell
  output to `prd.stdout.log`, so `prd.log` has one writer (the rotating handler).
- **.commander/logs** — `_CommanderFileHandler` size-rotates each daily file
  (`commander-YYYY-MM-DD.log`) with the same bounds, so the agent log directory
  has a verified upper bound rather than unbounded growth.

### Tuning rotation

Override the bounds via env (read at handler setup / emit time):

| Env var | Default | Meaning |
|---|---|---|
| `COMMANDER_LOG_MAX_BYTES` | `10000000` | Rotate when the file would exceed this size |
| `COMMANDER_LOG_BACKUP_COUNT` | `5` | Number of rotated backups kept |
| `COMMANDER_PRD_LOG` | `apps/dashboard/prd.log` | Override the prd.log path |

To exercise rotation in dev: set `COMMANDER_LOG_MAX_BYTES=1000`, write log lines
past the threshold, and confirm `prd.log.1` appears and the backup count never
exceeds `COMMANDER_LOG_BACKUP_COUNT`. Restore to `10000000` and restart for prod.

## Secrets hygiene

The repo tree and host must never carry live secrets or runtime artifacts.

### Tracked-file audit

`.gitignore` carries explicit patterns for `.env`, `*.db`, `*.log`, `*.pid`,
`*.bak`, `:memory:`, `STATUS.md`, and the `.commander/estimates/` /
`.commander/reports/` runtime dirs. Verify nothing leaked into the index:

```bash
git ls-files | grep -E '(\.env$|\.(db|log|pid)$|tmp.*\.md)'
```

Expected: **no output** (the only tracked `.env*` file is the intentional
`.env.example` template).

### ANTHROPIC_API_KEY rotation (manual — must be done at the Anthropic console)

An `ANTHROPIC_API_KEY` was previously exposed. Revoking it is a **manual** step
that cannot be automated from this repo. Complete and tick every box:

- [ ] Log in to **console.anthropic.com** → **API keys**.
- [ ] Locate the old/exposed key and **revoke (delete)** it.
- [ ] Create a fresh key; store it only in `apps/dashboard/.env` (gitignored).
- [ ] Confirm the old key no longer appears in any `.env`, shell history, or log.
- [ ] Restart the dashboard and confirm it authenticates with the new key.

## Stray files outside the repo (meta root)

The meta root (`~/dev/commander/`, the directory *above* this clone) can collect
stray scratch files that are **not** part of any clone and are not covered by the
repo `.gitignore`. Known strays to remove or leave intentionally:

- `tmp*.md` (e.g. `tmp0xeupjk3.md`) — empty scratch files from tooling; safe to
  delete (`rm ~/dev/commander/tmp*.md`).
- `NOTES.md`, `STATUS.md`, `CHANGELOG.md` at the meta root — author scratch
  notes; review before deleting, they are outside every clone.

These live outside the repo, so they cannot be gitignored from here — periodically
sweep the meta root manually as part of hygiene checks.

## Set the API token on PRD

PRD fails closed: with `ENVIRONMENT=prd` (or `COMMANDER_REQUIRE_TOKEN=1`) and no `COMMANDER_API_TOKEN`, every non-loopback write returns 503 and `/api/health` reports `auth: "misconfigured"`. Un-proxied loopback callers (hooks) are still allowed.

1. Add `COMMANDER_API_TOKEN` to the launchd plist's `EnvironmentVariables` (optionally `COMMANDER_REQUIRE_READ_TOKEN=1` to also gate GETs, including `/logs/tail` and `/runs/.../log`).
2. Restart: `launchctl kickstart -k gui/$(id -u)/<plist-label>`.
3. In the browser console on the dashboard run `commanderSetApiToken('<token>')`; repeat on the phone's browser.
4. Check `GET /api/health` shows `"auth": "ok"`.

The env-vars settings API never returns values for names matching `TOKEN|SECRET|KEY|PASSWORD`; it returns `status: set|unset` only.

## PRD rollback

PRD (`~/dev/commander/prd`) runs `develop`. Every update should be tagged with
`scripts/tag_release.sh` (creates `prd-<UTC date>-<sha>` and pushes it), so each
deploy is a named rollback point. Combine with `CHANGELOG.md` to pick one.

1. **Find the last good commit.** `git -C ~/dev/commander/prd tag --list 'prd-*' --sort=-creatordate | head`
   and compare with `CHANGELOG.md`. Note the current one first (`git rev-parse HEAD`).
2. **Roll the code back.**
   ```bash
   cd ~/dev/commander/prd
   git checkout <tag-or-sha>
   ./venv/bin/pip install -r requirements.txt -c constraints.txt
   (cd apps/dashboard && npm run build)   # only if static/src changed between the two commits
   launchctl kickstart -k gui/$(id -u)/com.commander.dashboard
   ```
3. **Restore the DB (only if the newer build changed data you need to undo).** Stop the
   service first, keep the current DB aside, then copy a backup over it:
   ```bash
   launchctl bootout gui/$(id -u)/com.commander.dashboard   # or the plist you loaded
   cd ~/dev/commander/prd/apps/dashboard
   mv dashboard.db dashboard.db.bad && rm -f dashboard.db-wal dashboard.db-shm
   ls -t .commander/db-backups/*.bak | head            # pick one; restore_verify.json names the verified one
   cp .commander/db-backups/<file>.bak dashboard.db
   sqlite3 dashboard.db 'PRAGMA integrity_check'       # must print ok
   launchctl kickstart -k gui/$(id -u)/com.commander.dashboard
   ```
   Adjust `dashboard.db` to the `DB_PATH` in use. See also
   [runbook-db-recovery.md](runbook-db-recovery.md).
4. **Verify.** `curl -s localhost:8000/api/health` and load the dashboard.

### Can DB migrations run backwards?

No. There are no numbered migrations: `init_db()` (`apps/dashboard/db.py`) runs
idempotent `CREATE TABLE IF NOT EXISTS` plus additive, best-effort `ALTER`s and
stamps `PRAGMA user_version`. Nothing is dropped in place, with one caveat: the
`_migrate_sprints_*` table rebuilds (composite PK, state CHECK) rewrite the
`sprints` table and are not reversible. Consequences:

- Rolling **code** back over a DB that a newer build already upgraded is normally
  safe: older code ignores the extra tables/columns/indexes.
- If the newer build ran a `sprints` table rebuild, an older build may not read it;
  restore a DB backup taken **before** the upgrade (step 3).
- `user_version` is never downgraded by `init_db()`.

### Rehearsal

Not yet rehearsed on UAT (:8001). **TODO (operator):** run steps 1–4 against
`~/dev/commander/uat` and record the date and result here. The coder agent must
not touch running dashboards, so this was not done.

## Off-box DB backup

Local hourly backups share the disk with the live DB. `GET /api/health` reports
`"backup": {"offbox": false, "warning": "..."}` while `COMMANDER_BACKUP_REPO` is
unset, and `"offbox": true` when set. **Note:** `backup.py` currently only
*detects* the setting; it does not push anything. Set `COMMANDER_BACKUP_REPO` only
together with an external copy job (e.g. rsync/restic of `.commander/db-backups/`)
until a push implementation is ticketed.

## Documentation ownership

Documentation is owned by lookout, not by a Commander agent. The documentor
wrap-up step was removed (#2960): a dispatch runs only the reviewer wrap-up before
the sprint PR, and `COMMANDER_SKIP_DOCS` is ignored. The `<!-- AUTO:... -->`
regions in `docs/architecture.md` and `docs/todo.md` are no longer auto-updated.
