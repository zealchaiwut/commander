---
name: commander-usage
description: Report Commander token usage split by provider (Claude subscription vs ICA) as token counts and % of configured budgets, by window, role and project. Use for "how much token have we used", "ICA usage", "are we near the limit", and before/while running sprints overnight.
---

# Commander usage (subscription vs ICA)

Every agent call is logged in `token_usage` by the PostToolUse hook. Rows whose
`ccproxy_profile` is set went through claude-proxy to **ICA**; rows without it
used the **Claude subscription**.

```bash
export COMMANDER_URL="${COMMANDER_URL:-http://localhost:8000}"
```

## 1. Preferred: the usage API (ships with the usage ticket)

```
GET /api/usage/summary?window=5h|today|7d|30d[&project=owner/repo]
```

Returns per provider `{input, output, cache_read, cache_write, total,
budget_tokens|null, pct|null, window}` plus `by_role[]` and `by_project[]`.

## 2. Fallback while the endpoint is missing (404)

Query the dashboard DB of the instance you are pointed at (prd =
`~/dev/commander/prd/apps/dashboard/commander.db`, uat = `…/uat/…`), read-only:

```bash
sqlite3 -readonly "$DB" "
SELECT CASE WHEN ccproxy_profile IS NULL OR ccproxy_profile='' THEN 'subscription' ELSE 'ica' END AS provider,
       SUM(input_tokens) AS input, SUM(output_tokens) AS output,
       SUM(COALESCE(cache_read_tokens,0)) AS cache_read,
       SUM(input_tokens+output_tokens) AS total, COUNT(*) AS calls
FROM token_usage
WHERE recorded_at >= strftime('%Y-%m-%dT%H:%M:%S', 'now', '-5 hours')
GROUP BY provider;"
```

Change the window (`-24 hours`, `start of day` in Asia/Bangkok = `-7 hours`
offset from UTC midnight, `-7 days`) as asked. Add
`, COALESCE(agent_role,'unknown')` to the GROUP BY for a per-role breakdown.

## 3. Percentages

There is no API that reports how much of the Claude subscription is left, so
`%` comes from budgets the operator sets in Global Settings → `usage_budgets`:

```json
{"subscription": {"window": "5h", "tokens": 3000000},
 "ica":          {"window": "today", "tokens": 2000000}}
```

`pct = total_in_window / tokens × 100`. With no budget configured, show token
counts only and say "no budget set" — never invent a limit. (Claude Code's own
`/usage` shows the subscription meter for *this* session only; mention it if the
operator wants the official number.)

## Output

Summary mode (one line, used by commander-status and commander-autopilot):

```
Usage (5h): subscription 1.23M tok · 41% │ ICA 0.86M tok · 62% today │ top: coder 58%
```

Detail mode: a small table per provider × role, then per project, then the
three most expensive sprints in the window (`GET /api/sprints/history` →
`summary.tokens` when present).

Flag **≥ 80 %** of any budget as a warning and **≥ 90 %** as "pause new
dispatches" — commander-autopilot reads that line.
