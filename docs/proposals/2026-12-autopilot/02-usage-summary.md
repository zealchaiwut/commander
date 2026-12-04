# Token usage by provider (subscription vs ICA) with budgets and an Overview chip

## What & Why

The operator needs to see how much of the Claude subscription and of ICA the agents have used, especially before and during overnight autopilot runs. `token_usage` already records every call and `ccproxy_profile` marks ICA rows, but nothing groups by provider or compares against a budget.

## Acceptance Criteria

- [ ] `GET /api/usage/summary?window=5h|today|7d|30d[&project=owner/repo]` returns `providers: {subscription: {...}, ica: {...}}` with `input, output, cache_read, cache_write, total, calls, budget_tokens, pct, window`, plus `by_role[]` and `by_project[]`. `today` = since 00:00 Asia/Bangkok.
- [ ] Rows with a non-empty `ccproxy_profile` count as `ica`; all others as `subscription` (unit test with seeded rows).
- [ ] New setting `usage_budgets` (JSON, default `null`): `{"subscription": {"window": "5h", "tokens": N}, "ica": {"window": "today", "tokens": N}}`; `pct` is `null` when no budget is set — never a made-up limit.
- [ ] Invalid `window` → 422; unknown project → 404 (project resolver rule).
- [ ] Overview header shows one chip per provider: `Subscription 41% · 5h` / `ICA 1.2M · 62% today`; amber at ≥ 80 %, red at ≥ 90 %; tooltip shows tokens.
- [ ] Global Settings has a "Usage budgets" section to edit both budgets.

## Design Refs

- UI surfaces
- Visual system

## UAT Test Steps

1. Call `GET /api/usage/summary?window=today`. Expected: both providers present with token counts; `pct` null.
2. Set a subscription budget of 1,000,000 tokens / 5h. Expected: `window=5h` returns a numeric `pct`; the Overview chip shows the same percentage.
3. Call with `window=bogus`. Expected: 422.

## Files to touch

## Out of Scope

- Reading the official Claude subscription meter (no API); dollar cost (already handled by `price_map`).
