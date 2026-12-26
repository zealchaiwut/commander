---
name: commander-bulk-create
description: Turn requirements (a list, a doc, or an approved Claude canvas under docs/design/) into Commander tickets via the bulk-create API — creating ONLY work an agent can finish end-to-end and rejecting anything that needs a human, with a clear error list. Use for "create tickets for…", "bulk create", "ticket this canvas/mock", "break this into tickets".
---

# Commander bulk create (agent-doable tickets only)

Commander's coder/tester agents run headless. A ticket they cannot finish
without a person burns a sprint slot, fails overnight, and wakes the operator
up. So **triage before you create**: only agent-doable work becomes a ticket;
everything else is reported back as an error.

```bash
export COMMANDER_URL="${COMMANDER_URL:-http://localhost:8000}"
export PROJECT="${PROJECT:-zealchaiwut/commander}"
AUTH=(-H "Authorization: Bearer ${COMMANDER_API_TOKEN}")   # fallback only
```

Use `cmdr` first; raw `curl` below is a labelled fallback.

## 1. Split the input into atomic requirements

One requirement = one user-visible change or one technical change that could
merge on its own (S–L size). Split anything XL. If the input is a canvas folder
(`docs/design/<slug>/`), read its `canvas.md` and produce one requirement per
**artboard object** (`data-ref`) that differs from today's UI — see §4.

## 2. Feasibility gate — agent-doable or not

A requirement is **agent-doable** only if ALL are true:

1. The change lives in this repo (code, tests, config files, docs, migrations).
2. Done-ness is checkable by pytest, HTTP calls, or `agent-browser` against UAT.
3. Every input the agent needs is in the repo, the ticket, or `docs/design/`.
4. It needs no secret, account, licence or payment the agent doesn't already have.
5. No product/design decision is still open (if two options are on the table, it's not ready).

It is **human-only** if ANY of these appear:

- create/rotate credentials, API keys, OAuth apps, DNS, certificates, billing;
- sign up for / configure a third-party service through its web console;
- deploy or merge to production (`develop → master`), restart prd, touch prd data;
- physical, legal, HR, purchasing, or "talk to someone / get approval";
- manual data entry, manual QA on a device, judging taste ("make it feel nicer")
  without a canvas or concrete spec;
- an undecided choice ("decide whether…", "pick a vendor", "evaluate X vs Y").

**Mixed** requirements: split into the agent-doable part (ticket) and the human
part (rejected, with the hand-off step named), e.g. "wire Slack alerts" →
ticket: "send alerts to the webhook URL in `SLACK_WEBHOOK_URL` (mocked in
tests)"; rejected: "create the Slack app and put its webhook in `.env`".

## 3. Report rejections as an error — before creating anything

Print this block (and exit non-zero from any wrapper script) when ≥ 1
requirement is rejected:

```
✗ BULK CREATE — 2 of 9 requirements need a human and were NOT ticketed

  #  Requirement                               Why not agent-doable              Human step
  3  Rotate the ICA API key monthly            needs credentials (rule: secrets)  rotate in ICA console, update .env
  7  Decide Overview: table vs cards           open product decision              decide, then re-run bulk create

✓ 7 agent-doable requirements → creating tickets…
```

Then continue with the agent-doable ones. If **all** are rejected, stop.
Once the server-side gate ships, drafts may also come back with
`state: "rejected_human"` and `error` set — merge those into this same block.

## 4. Canvas-backed (UI) requirements

When the requirement comes from an approved canvas (`docs/design/<slug>/`):

- prompt text must name the artboard and objects: `Design: docs/design/<slug>/canvas.md
  — artboard Run.html, objects run.header, run.tickets, run.failure-row`;
- ask the BA (prompt text) to use **Path A** of ba.md: the static export
  `docs/design/<slug>/<Artboard>.html` is the mock; emit
  `references/issue-<N>/design-contract.json` with `"mock"` pointing at it and
  `"canvas"` set to the artboard URL from `canvas.md`;
- one ticket per object group that can ship alone; never "implement the whole
  artboard" in one ticket.

## Ticket body format (required for every body this skill writes or edits)

Every ticket body follows `.github/ISSUE_TEMPLATE/feature.md`, these five
sections in this order:

```markdown
## What & Why
<what changes and why; keep any `Depends on: #N` line here, at line start>

## Acceptance Criteria
- [ ] <one independently testable criterion per checkbox>

## Design Refs
- <DESIGN.md heading, canvas path or spec link; keep every link the input gave>

## UAT Test Steps
1. <step a person can walk through>
   **Expected:** <outcome>

## Out of Scope
- <what this ticket does not cover>
```

Top-level Acceptance Criteria items are `- [ ]` checkboxes; indented
sub-bullets under an item may stay plain. Template comments and empty
placeholders (`- [ ]`, `1.`) do not count as content.

**Lint before you post, every time.** Write the body to a file and run:

```bash
python scripts/lint_ticket_spec.py --body-file /tmp/body-N.md   # exit 0 = passes
```

- before every `gh issue create --body-file` and `gh issue edit --body-file`;
- before every `POST /api/tickets/create` (its `body` field);
- on every BA draft before `post-selected` (save each draft `body` to a file
  first).

If it fails, fix the body (add the missing section, turn plain AC bullets into
`- [ ]` items) and lint again. **Never post a body that fails the lint**: a
draft that still fails is not posted; list it under "Failed drafts" in §6.
When converting an existing body, move text, never drop it.

## 5. Submit to Commander with `cmdr bulk`

Use the **`cmdr` CLI** first (`docs/cmdr.md`):

```bash
export COMMANDER_PROJECT="${COMMANDER_PROJECT:-zealchaiwut/commander}"
cat > /tmp/bulk.json <<'JSON'
{"prompts": ["<requirement 1, with context>", "<requirement 2>"],
 "default_labels": ["enhancement"], "concurrency": 2}
JSON
cmdr bulk /tmp/bulk.json        # or: cmdr bulk -  (stdin); prints the job id
cmdr create-sprint --tickets 2490,2491   # optional: group the posted tickets
```

Exit 2 = invalid input (max 25 prompts). `cmdr bulk` submits the job; reviewing
and posting the drafts below still uses the raw fallback, since `cmdr` has no
command for it yet.

### Fallback — raw HTTP (labelled; only when `cmdr` lacks the command or exits 6)

Submit (real API — form fields, not JSON):

```bash
curl -s "${AUTH[@]}" -X POST "$COMMANDER_URL/api/tickets/bulk" \
  -F "repo=$PROJECT" \
  -F 'prompts=["<requirement 1, with context>", "<requirement 2>"]' \
  -F 'default_labels=["enhancement"]' \
  -F "concurrency=2" \
  -F "sprint_label="            # "", "NEW", or "sprint-N"
# → {"job_id": "…"}   (max 25 prompts per job; concurrency ≤ ICA cap when provider is ica)
```

Poll `GET /api/tickets/bulk/{job_id}` every 20 s until `status` is
`drafts_ready` (or `failed`). Each ticket has `state`
(`pending | drafting | draft_ready | failed | skipped | rejected_human`),
`title`, `body`, `suggested_labels`, `error`.

Review every `draft_ready` body against §2 once more (the BA can drift into
human work) and lint it (see Ticket body format). Then post only the good ones:

```bash
curl -s "${AUTH[@]}" -H "Content-Type: application/json" \
  -X POST "$COMMANDER_URL/api/tickets/bulk/{job_id}/post-selected" \
  -d '{"tickets": [{"index": 0}, {"index": 2, "labels": ["frontend"]}], "sprint_label": null}'
```

The estimator runs automatically per posted ticket.

## 6. Final output

```
Created 7 tickets: #2490 #2491 #2492 #2493 #2494 #2495 #2496 (backlog)
Rejected 2 (need a human): see table above
Failed drafts 0 (includes drafts whose body failed lint_ticket_spec.py)
Estimates: 5 sized; 1 failed (#2493: estimator exited 1 — retry queued); 1 waiting (#2494: no free ICA slot)
```

The estimator runs after posting and may not have finished. Before this output,
poll `GET /api/tickets/bulk/{job_id}` until no ticket is `estimating`, then list
every ticket whose `state` is `estimate_failed` (with its `estimate_error`, which
says whether a retry is queued) or still `estimating` (waiting for a free ICA
slot). Never write "all estimated" without checking. Failed estimates are retried
automatically (up to 3 times) when a slot frees.

## Follow-up tickets

A follow-up ticket gets the `follow-up` and `backlog` labels, never a `sprint-N` label, and uses the ticket template (`.github/ISSUE_TEMPLATE/feature.md`) with acceptance criteria. Sign-off moves leftover sprint-labelled tickets to the backlog (#3070).
