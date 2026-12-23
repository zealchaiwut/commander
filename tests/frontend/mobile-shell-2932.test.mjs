// Behavioural tests for issue #2932 (mobile shell). Run: node --test tests/frontend/mobile-shell-2932.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const path = new URL("../../apps/dashboard/static/mobile-shell.js", import.meta.url).pathname;

function el(tag) {
  const e = { tag, children: [], attrs: {}, className: "", _html: "", textContent: "", hidden: false,
    classList: { set: new Set(), add(c) { this.set.add(c); } },
    setAttribute(k, v) { this.attrs[k] = v; }, appendChild(c) { this.children.push(c); return c; },
    insertBefore(c, ref) { const i = ref ? this.children.indexOf(ref) : 0; this.children.splice(i < 0 ? 0 : i, 0, c); return c; },
    get firstChild() { return this.children[0]; }, get nextSibling() { return null; },
    set innerHTML(v) { this._html = v; }, get innerHTML() { return this._html },
    querySelector(sel) { return (this.q ||= {})[sel] ||= el("x"); } };
  return e;
}
function run(url, status) {
  const u = new URL("http://x" + url);
  const doc = { body: el("body"), head: el("head"), readyState: "complete", createElement: el, addEventListener() {} };
  let timers = 0, handlers = [];
  globalThis.setInterval = () => { timers++; }; globalThis.setTimeout = () => { timers++; };
  globalThis.document = doc;
  globalThis.window = { location: u, addEventListener() {}, commanderStatus: { subscribe: f => handlers.push(f), onError() {} } };
  delete require.cache[require.resolve(path)];
  require(path);
  return { doc, timers, handlers, api: globalThis.window.commanderMobileShell };
}
const mod = () => (delete require.cache[require.resolve(path)], require(path));

test("AC1/3 tab bar has Now, Plan, Create in order; active tab marked", () => {
  const { doc } = run("/project/commander?view=plan");
  const bar = doc.body.children.find(c => c.attrs["data-ref"] === "m.tabbar");
  const tabs = [...bar.innerHTML.matchAll(/data-tab="(\w+)"[^>]*>.*?<\/svg>(\w+)</g)].map(m => m[2]);
  assert.deepEqual(tabs, ["Now", "Plan", "Create"]);
  assert.match(bar.innerHTML, /class="ms-tab on" data-tab="plan"/);
  assert.doesNotMatch(bar.innerHTML, /ms-tab on" data-tab="now"/);
  assert.match(bar.innerHTML, /href="\/project\/commander\/bulk-create"/);
});

test("AC2/8 CSS: bar >=56px with safe-area inset; body padding = bar + inset", () => {
  const { CSS } = mod();
  assert.match(CSS, /\.ms-bar\{[^}]*min-height:calc\(56px \+ env\(safe-area-inset-bottom/);
  assert.match(CSS, /padding-bottom:calc\(56px \+ env\(safe-area-inset-bottom,0px\)\)/);
  assert.match(CSS, /\.ms-tab\{[^}]*min-height:56px/);
});

test("AC10 everything visible only inside max-width:767px; hidden by default", () => {
  const { CSS } = mod();
  const [outside, inside] = CSS.split("@media (max-width:767px){");
  assert.match(outside, /\.ms-bar,\.ms-head,\.ms-desktop\{display:none\}/);
  assert.doesNotMatch(outside, /sidebar|overflow-x|padding-left/);
  assert.match(inside, /\.ms-bar\{display:flex/);
  assert.match(inside, /\.ms-head\{display:flex/);
});

test("AC6 sidebar and header actions hidden below 768", () => {
  const { CSS } = mod();
  const inside = CSS.split("@media (max-width:767px){")[1];
  assert.match(inside, /nav\[data-ref="shell\.sidebar"\][^{]*\{display:none!important/);
  assert.match(inside, /\.proj-header-actions[^{]*\{display:none!important/);
});

test("AC4 header: title, Live dot, usage + ICA chips", () => {
  const { doc } = run("/");
  const head = doc.body.children.find(c => c.attrs["data-ref"] === "m.header");
  for (const c of ["ms-title", "ms-live", "ms-usage", "ms-ica"]) assert.ok(head.innerHTML.includes(c), c);
});

test("AC5 chips fed by shared poller; no new timers", () => {
  const { doc, timers, handlers } = run("/");
  assert.equal(timers, 0);
  assert.equal(handlers.length, 1);
  const head = doc.body.children.find(c => c.attrs["data-ref"] === "m.header");
  handlers[0]({ usage: { providers: { subscription: { pct: 42.4 } } }, ica_slots: { provider: "ica", in_use: [1, 2], cap: 5 }, projects: [] });
  assert.equal(head.querySelector(".ms-usage").textContent, "Sub 42%");
  assert.equal(head.querySelector(".ms-ica").textContent, "ICA 2/5");
  assert.equal(head.querySelector(".ms-live").attrs["data-state"], "live");
});

test("AC7 desktop-only screens show Open on desktop; main views do not", () => {
  const m = mod();
  for (const p of ["/project/c/deploy", "/project/c/settings", "/project/c/tickets", "/settings/dev-report"]) assert.ok(m.isDesktopOnly(p, ""), p);
  // History became a mobile screen in #3061.
  assert.ok(!m.isDesktopOnly("/project/c/sprint-mgmt", "?view=history"));
  for (const p of ["/", "/project/c/sprint-mgmt", "/project/c/bulk-create"]) assert.ok(!m.isDesktopOnly(p, ""), p);
  const { doc } = run("/project/c/deploy");
  assert.ok(doc.body.classList.set.has("ms-desktop-only"));
  const n = doc.body.children.find(c => c.attrs["data-ref"] === "m.desktop-only");
  assert.equal(n.textContent, "Open on desktop");
});

test("AC9 no horizontal scroll rule at mobile", () => {
  const inside = mod().CSS.split("@media (max-width:767px){")[1];
  assert.match(inside, /overflow-x:hidden/);
});
