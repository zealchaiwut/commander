# Design canvases (`docs/design/`)

UI work starts as a **mock discussed with Claude on a claude.ai canvas**. Once
the operator approves it, the canvas is exported here so every agent in the
pipeline (BA → coder → tester → reviewer) works from the same picture.

## Folder layout — one folder per canvas

```
docs/design/<slug>/
  canvas.md          # URL, status, decisions, artboards, data-ref object table
  <Artboard>.html    # static export of each artboard (opens in any browser, no runtime)
  <Artboard>.png     # 1440 px full-page render of the same file
```

Rules:

- **The files here are the source of truth for agents.** The canvas URL is
  behind the operator's claude.ai login; agents and `agent-browser` cannot open it.
- Every object worth referencing carries `data-ref="<area>.<object>"` (e.g.
  `run.failure-row`). Tickets, contracts and review findings cite
  `<Artboard>.html › <data-ref>`.
- Never hand-edit the exports. Change the canvas, then re-export (same slug,
  bump the `Exported` line in `canvas.md`).
- Placeholder data in a mock is listed in `canvas.md` and is not a requirement.

## How each agent uses it

| Agent | Uses the canvas to… |
|---|---|
| **BA** (`.claude/agents/ba.md`) | Put `## Design Refs` → `Canvas: docs/design/<slug>/<Artboard>.html › <data-ref>`; run **Path A** with the export as the mock; set `"canvas"` + `"mock"` in `design-contract.json`, selectors scoped to the cited `data-ref`s. |
| **Coder** (`coder.md`) | Open the PNG + HTML for the cited objects, match layout/tokens; keep the `data-ref` attribute on the real element so it can be compared later. |
| **Tester** (`tester.md`) | Step 6.5 contract gate as today; additionally screenshot each cited `data-ref` on UAT and attach next to the canvas PNG in the report. |
| **Reviewer** (`reviewer.md`) | Step 2.5 visual gap review: open UAT with `agent-browser`, compare each shipped object to the canvas export, file `[design-gap]` follow-ups with both screenshots and the `data-ref`. |

## Exporting a canvas (done from the claude.ai chat)

When a mock is approved, ask Claude in the chat to "export the canvas to
docs/design/<slug>". It adds `data-ref`s to the canvas objects, writes the
static HTML + PNGs + `canvas.md` here on a branch, and the tickets are then
created with the `commander-bulk-create` skill (canvas mode).
