# AGENTS.md — apps/dashboard/static

## Purpose

Vanilla HTML + JavaScript frontend for the Commander dashboard. HTML pages and
standalone `.js` files are served directly from disk by uvicorn, so edits take
effect on the **next page refresh** without a server restart. ES modules under
`src/` are bundled by esbuild and need a rebuild first (see Build).

## Build

- Entry point: `src/index.js`. Output: `dist/bundle.js` (IIFE, with `bundle.js.map`).
- Run `npm run build` from the repo root after editing anything under `src/`
  (`npm run watch` rebuilds on save). `dist/` is tracked in git: commit the
  rebuilt bundle.
- Pages that load `/static/dist/bundle.js`: `project.html` and `overview.html`.
  The other pages use inline scripts and the standalone `.js` files below.

## Key Files

- `project.html` — main project view: sprint board, activity/logs tabs, SSE live updates; loads the bundle
- `overview.html` — cross-project overview; loads the bundle
- `home.html` — home page
- `home-preview.html` — aggregated home page showing all projects
- `diagnostics.html` — system diagnostics page (DB state, GitHub connectivity)
- `report.html` — report page
- `src/` — ES module sources (`index.js`, `api.js`, `logpanel.js`, plus `shell/`, `sprint-board/`, `home/`, `overview/`, `run/`, `settings/`, `failures/`, `issues/`, `bulk-create/`, `toast/`)
- `dist/bundle.js` — generated bundle; do not hand-edit
- `css/tokens.css` — shared design tokens
- `vendor/tabler/` — vendored third-party assets
- `add-project-modal.js` — shared modal component for adding a new project
- `log-colorize.js` — log entry colorization utilities used by multiple pages
- `shell-sidebar.js`, `theme-init.js`, `visibility.js`, `diagnostics-banner.js` — standalone shell scripts (sidebar, theme bootstrap, visibility helpers, diagnostics banner)

## Conventions

- **esbuild bundling** — new modules go under `src/` as ES modules and are imported from `src/index.js`. Keep vanilla JS; no React, Vue, or Svelte.
- **No external CSS frameworks** — inline styles, `<style>` blocks, or `css/tokens.css`.
- **Inline page scripts and standalone `.js` files are not modules** — no `import`/`export` there; they share global scope and reach bundled code through globals the bundle exposes.
- **Live updates via SSE** — use `EventSource` and follow existing patterns in `project.html`.
- **Design** — follow impeccable rules; run `npx impeccable detect <file>` before committing UI changes.
- **Mobile layout** — test on Tailscale-connected mobile; the dashboard is mobile-accessible.

## Danger Zones

- `project.html` is very large — surgical edits only; always search for the relevant section before editing.
- SSE event names and payload shapes — changing them requires coordinating with the matching `server.py` SSE endpoint.
- Global JS variable names — inline page scripts have no module scope; check for collisions with each other and with globals the bundle exposes.
- SSE reconnection logic — fragile; do not modify without testing real disconnect/reconnect scenarios.

## What NOT to Touch

- `log-colorize.js` public API — `project.html` and other pages depend on its function signatures.
- `dist/bundle.js` by hand — regenerate it with `npm run build`.
- Inline CSS that controls mobile/Tailscale layout — do not remove without verifying on a mobile device.
- Sprint board column ordering and CSS classes — the sprint manager and tests reference these class names.

<!-- needs-review: sprint-sprint-1046 — directory had changes; review and update this file -->

<!-- needs-review: sprint-1069 — directory had changes; review and update this file -->
