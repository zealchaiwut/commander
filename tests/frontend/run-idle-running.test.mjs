import { test } from "node:test";
import assert from "node:assert/strict";
import { runIdleUpdate } from "../../apps/dashboard/static/src/run/run-log-events.js";

test("idle card is not shown when the server says a run is live", async () => {
  const mount = { innerHTML: "old", firstChild: null };
  globalThis.document = { getElementById: (id) => (id === "run-idle-mount" ? mount : null) };
  const adopted = [];
  globalThis._smgmtAdoptRunning = (l) => adopted.push(l);
  const reply = (body) => async () => ({ ok: true, json: async () => body });

  await runIdleUpdate("o/r", reply({ running: true, sprint_label: "sprint-190", last_run: null }));
  await runIdleUpdate("o/r", reply({ last_run: { status: "running", sprint_label: "sprint-7" } }));

  assert.deepEqual(adopted, ["sprint-190", "sprint-7"]);
  assert.equal(mount.innerHTML, "");
});
