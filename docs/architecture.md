# Architecture

System map for commander: the major components, how they talk to each other,
and where data lives. The auto-managed region below is no longer auto-updated: the documentor
was removed (#2960) and documentation is owned by lookout.

### Hot-endpoint snapshot and shared poller (sprint 1044)

`apps/dashboard/snapshot_cache.py` serves `/api/status`, `/api/sidebar`,
`/api/running`, `/api/sprints/dispatch/{id}` and `/api/sprints/{label}/timeline`
from memory. A background task started in the app lifespan refreshes every 5s;
until it starts, handlers fall back to per-request loading. On the client,
`static/src/shell/status-poller.js` is the only recurring poller (`/api/status`
every 10s plus the events feed) and every view reads from it.

<!-- Anything above this line is hand-maintained. -->

<!-- AUTO:architecture START -->
<!-- The documentor manages everything between these markers. Do not edit by hand. -->

_No architecture recorded yet. The documentor populates this after the next
sprint that touches structure._

<!-- AUTO:architecture END -->
