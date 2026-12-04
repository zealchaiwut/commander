# Autopilot + canvas workflow — backend tickets (2026-12)

Server work the new Claude Code skills rely on. Every skill already falls back
gracefully while these are open (documented in each SKILL.md).

| # | Ticket | Unblocks |
|---|---|---|
| 01 | ICA concurrency cap (`ica_max_concurrency`, slot gate, `GET /api/llm/slots`) | commander-autopilot, commander-bulk-create |
| 02 | Usage summary by provider + budgets + Overview chip | commander-usage, commander-status |
| 03 | Bulk-create feasibility gate (`rejected_human`) | commander-bulk-create |
| 04 | Retry into child sprint (`POST …/retry-child`) | commander-autopilot, History drawer |
| 05 | Reviewer browser + UAT wiring | reviewer visual gap review |

Post them (from a machine with `gh` auth), then put them in one sprint:

```bash
cd docs/proposals/2026-12-autopilot
for f in 0*.md; do
  gh issue create --repo zealchaiwut/commander \
    --title "$(head -1 "$f" | sed 's/^# //')" \
    --body "$(tail -n +3 "$f")" \
    --label enhancement
done
```

Or in Claude Code: "use commander-bulk-create on docs/proposals/2026-12-autopilot"
(each file is already a finished spec — tell it to post as-is).
