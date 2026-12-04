# Cap concurrent ICA agent sessions with a configurable, cross-process slot gate

## What & Why

The ICA upstream allows only 2–3 concurrent Claude sessions. Commander starts `claude` from several places (dispatch coder/tester/reviewer, bulk-create BA, estimator, AC fill, backlog triage, split-XL, sprint review), so an overnight autopilot plus a bulk job can exceed the cap and every extra call fails. Add one setting and one gate that every spawn passes through when the effective provider is `ica`.

## Acceptance Criteria

- [ ] `ica_max_concurrency` is a known setting in `services/sprint_manager/settings_schema.py` (default `2`, allowed 1–5); `PUT /api/settings` with `0` or `6` returns 422; Global Settings shows it next to the LLM provider toggle.
- [ ] New `services/sprint_manager/llm_slots.py` exposes `acquire(provider, role, issue=None, timeout_s=…)` as a context manager using `fcntl.flock` on N slot files under `.commander/runtime/llm-slots/` — works across processes (server threads, `scripts/*.py` subprocesses).
- [ ] When the effective provider is `ica`, every `claude` spawn listed in "Files to touch" runs inside `llm_slots.acquire(...)`; with provider `anthropic` the gate is a no-op.
- [ ] With `ica_max_concurrency=2`, starting 4 estimator calls at once results in at most 2 live `claude` processes; the others wait (test with a fake spawn that sleeps and records overlap).
- [ ] `GET /api/llm/slots` returns `{"provider": "ica", "cap": 2, "in_use": [{"role","issue","since"}], "waiting": n}`.
- [ ] A waiting dispatch step shows `waiting for ICA slot` as its step status in `GET /api/sprints/dispatch/{run_id}` and in the Running view.
- [ ] A slot held by a dead process is released (flock is released on process exit) — test by killing a holder.

## Design Refs

- Invariants
- UI surfaces

## UAT Test Steps

1. Set provider to `ica` and `ica_max_concurrency` to 2. Expected: `GET /api/llm/slots` → `cap: 2, in_use: []`.
2. Start a bulk create with 5 prompts and concurrency 3. Expected: `GET /api/llm/slots` never shows more than 2 `in_use`; `waiting` > 0 while drafting.
3. Switch provider to `anthropic`. Expected: bulk create with concurrency 3 runs 3 at once; slots endpoint reports `provider: anthropic` and no gating.

## Files to touch

## Out of Scope

- Rate limiting by tokens/minute; per-project caps; changing claude-proxy itself.
