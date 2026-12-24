import test from "node:test";
import assert from "node:assert/strict";
import { finishedRows, buttonLabel, totals, dialogHtml, runBatch, signOffOne, renderButton, runningLine, openDialog }
  from "../../apps/dashboard/static/src/overview/signoff-all.js";

const row = (repo, sprint, project) => ({ kind: "uat_waiting", repo, sprint, project });
const snap = (rows, running = []) => ({ rows, running_sprints: running });
const three = snap([row("o/a", "sprint-1", "A"), row("o/b", "sprint-2", "B"), row("o/c", "sprint-3", "C")],
  [{ repo: "o/d", sprint: "sprint-9" }]);

test("AC1 button only with 2+ finished sprints; N counts finished only", () => {
  const host = { hidden: true, innerHTML: "", querySelector: () => ({}) };
  renderButton(host, snap([row("o/a", "sprint-1")]), () => {});
  assert.equal(host.hidden, true); assert.equal(host.innerHTML, "");
  renderButton(host, three, () => {});
  assert.equal(host.hidden, false);
  assert.match(host.innerHTML, /Sign off all · 3 sprints/);
  assert.equal(buttonLabel(2), "Sign off all · 2 sprints");
  // a row whose sprint is running does not count
  assert.equal(finishedRows(snap([row("o/a", "sprint-1"), row("o/b", "sprint-2")], [{ repo: "o/a", sprint: "sprint-1" }])).length, 1);
});

test("AC3 ticks drive totals and disable the button at zero", () => {
  const items = [{ close: 3, leftover: [5] }, { close: 2, leftover: [] }];
  assert.deepEqual(totals(items, [true, false]), { sprints: 1, close: 3, leftover: 1 });
  assert.match(dialogHtml(items, [true, true], "", ""), /data-act="go"[^>]*>Sign off 2 sprints/);
  assert.match(dialogHtml(items, [false, false], "", ""), /data-act="go"[^>]*disabled/);
  assert.match(dialogHtml(items, [true, true], "", ""), /type="checkbox"[^>]* checked/);
});

test("AC4 running sprints listed as not included", () => {
  assert.match(runningLine(three, () => "Lookout"), /^Not included, still running: Lookout 9/);
  assert.match(dialogHtml([], [], runningLine(three), ""), /Not included, still running/);
});

test("AC5/6 sequential, one failure does not stop the rest, Retry on failed", async () => {
  const calls = [];
  const items = [{ repo: "o/a", sprint: "sprint-1" }, { repo: "o/b", sprint: "sprint-2" }, { repo: "o/c", sprint: "sprint-3" }];
  let inflight = 0, maxIn = 0;
  const fetch = async (url) => {
    inflight++; maxIn = Math.max(maxIn, inflight); await new Promise((r) => setTimeout(r, 5)); inflight--;
    calls.push(url);
    if (url.includes("sprint-2")) return { ok: false, status: 500, json: async () => ({ detail: "boom" }) };
    return { ok: true, status: 200, json: async () => ({ closed: [1], errors: [] }) };
  };
  await runBatch(items, [0, 1, 2], { fetch, snapshot: async () => snap([]), win: {} }, () => {});
  assert.equal(maxIn, 1);
  assert.deepEqual(items.map((i) => i.status), ["done", "failed", "done"]);
  assert.equal(items[1].reason, "boom");
  assert.equal(calls.filter((u) => u.includes("uat-signoff")).length, 3);
  const html = dialogHtml(items, [true, true, true], "", "done");
  assert.match(html, /Signed off/); assert.match(html, />boom</);
  assert.equal((html.match(/data-act="retry"/g) || []).length, 1);
});

test("AC7 sprint that started running is skipped with reason, no sign-off call", async () => {
  const fetch = async () => { throw new Error("must not be called"); };
  const r = await signOffOne({ repo: "o/a", sprint: "sprint-1" },
    { fetch, snapshot: async () => snap([], [{ repo: "o/a", sprint: "sprint-1" }]), win: {} });
  assert.equal(r.skipped, true); assert.match(r.reason, /running/i);
});

test("AC8 token dialog cancel stops further sprints (one prompt)", async () => {
  let posts = 0;
  const fetch = async () => { posts++; throw new Error("API token required"); };
  const items = [{ repo: "o/a", sprint: "sprint-1" }, { repo: "o/b", sprint: "sprint-2" }, { repo: "o/c", sprint: "sprint-3" }];
  await runBatch(items, [0, 1, 2], { fetch, snapshot: async () => snap([]), win: {} }, () => {});
  assert.equal(posts, 1);
  assert.deepEqual(items.map((i) => i.status), ["failed", "failed", "failed"]);
});

test("AC2 dialog loads existing uat-preview per sprint and signoff sends project", async () => {
  const urls = [];
  const fetch = async (url, init) => {
    urls.push([url, init && init.method]);
    if (url.includes("uat-preview")) return { ok: true, json: async () => ({ count: 4, move_to_backlog: [{ number: 7 }] }) };
    return { ok: true, json: async () => ({}) };
  };
  const mk = () => ({ className: "", innerHTML: "", remove() {}, addEventListener() {}, appendChild() {} });
  const doc = { getElementById: () => ({}), createElement: mk, head: mk(), body: mk() };
  const d = openDialog(three, { fetch, doc, win: {}, snapshot: async () => snap([]), refresh() {} });
  await d.ready;
  assert.equal(urls.filter(([u]) => u.includes("/uat-preview?project=")).length, 3);
  assert.equal(d.items[0].close, 4); assert.deepEqual(d.items[0].leftover, [7]);
  assert.match(d.root.innerHTML, /4 tickets close/); assert.match(d.root.innerHTML, /#7 goes to the backlog/);
});
