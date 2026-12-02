# Give the reviewer agent a browser and UAT so it can file design-gap follow-ups

## What & Why

`reviewer.md` now has a "visual gap review" step that compares shipped UI against the approved canvas export in `docs/design/` and files `[design-gap]` follow-ups with screenshots. The dispatch wrap-up currently tells the reviewer it cannot run anything and passes no UAT URL, so the step will always SKIP.

## Acceptance Criteria

- [ ] The wrap-up reviewer spawn passes `UAT_BASE_URL` and `UAT_DEPLOYED_SHA` (from the deploy service) in its env.
- [ ] `agent_browser_runner.is_available()` result is passed as `AGENT_BROWSER=1|0`.
- [ ] Reviewer output line accepts an optional `, <G> design gaps` suffix and the sprint summary parser stores it.
- [ ] A design-gap follow-up created by the reviewer has its screenshots committed under `references/issue-<N>/` on a `chore/design-gap-<N>` branch PR (same path BA attachments use), not inlined as base64.

## Design Refs

- Agent and ticket contracts
- Test and verify (design-facing)

## UAT Test Steps

1. Run a sprint that changes a canvas-referenced object. Expected: reviewer report has a "Visual gap review" section with PASS/gaps, or SKIP with a reason (UAT behind / no browser).
2. Force a gap (change a colour on UAT). Expected: a `[design-gap]` issue with canvas PNG crop + UAT screenshot and the `data-ref` named.

## Files to touch

## Out of Scope

- Pixel-diff scoring; mobile breakpoints.
