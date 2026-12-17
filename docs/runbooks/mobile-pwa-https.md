# Mobile PWA over HTTPS (tailscale serve)

**The operator applies this runbook. Ticket #2940 changes no mini config.**

Service workers and PWA install need a secure context. PRD is plain HTTP over Tailscale
(`http://zeals-mac-mini.taile3cbda.ts.net:8000`), where the dashboard still works but never
registers the service worker. HTTPS comes from `tailscale serve`.

## Enable

Prerequisite: HTTPS certificates enabled for the tailnet (admin console → DNS → HTTPS Certificates).

```bash
tailscale serve --bg 8000
tailscale serve status
```

The dashboard is then at `https://zeals-mac-mini.taile3cbda.ts.net/` (port 443, tailnet only).
If the host allow-list rejects it, add that hostname to the trusted hosts (see `trusted_hosts.py`).

## Verify installability

1. Open the https URL on the phone. In devtools, `window.isSecureContext` is `true`.
2. `navigator.serviceWorker.getRegistration()` resolves with an `activated` worker.
3. `/manifest.webmanifest` returns JSON with 192, 512 and maskable icons.
4. iOS: Share → Add to Home Screen. Android: menu → Install app. It opens standalone.
5. Set the phone offline and reopen: the shell loads and the header shows "Offline · last snapshot".

## Roll back

```bash
tailscale serve reset
```

The HTTP URL on port 8000 keeps working. To drop an installed worker, remove the home-screen app and
clear site data. Bumping `VERSION` in `apps/dashboard/static/sw.js` makes the next activate delete old caches.
