import test from "node:test";
import assert from "node:assert/strict";
import { usageChipsHtml, loadUsage } from "../../apps/dashboard/static/src/overview/needs-attention.js";

const prov = (sp, ip) => ({ providers: {
  subscription: { total: 410, pct: sp, window: "5h", budget_tokens: 1000 },
  ica: { total: 1200000, pct: ip, window: "today", budget_tokens: 2000000 } } });

test("chip text formats per AC", () => {
  const h = usageChipsHtml(prov(41, 62));
  assert.match(h, /Subscription 41% · 5h/);
  assert.match(h, /ICA 1\.2M · 62% today/);
  assert.match(h, /title="[^"]*tokens/);
});
test("amber at 80, red at 90, ok below", () => {
  assert.match(usageChipsHtml(prov(79, 80)), /provider="subscription" data-level="ok"[\s\S]*provider="ica" data-level="amber"/);
  assert.match(usageChipsHtml(prov(90, 95)), /provider="subscription" data-level="red"[\s\S]*provider="ica" data-level="red"/);
});
test("null pct shows no percent", () => {
  assert.doesNotMatch(usageChipsHtml(prov(null, null)), /%/);
});
test("loadUsage fetches per-provider budget windows", async () => {
  const urls = [];
  const host = { innerHTML: "" };
  const root = { querySelector: () => host };
  const fetcher = async (u) => { urls.push(u);
    if (u === "/api/settings") return { usage_budgets: { subscription: { window: "7d" }, ica: { window: "30d" } } };
    return prov(10, 20); };
  await loadUsage(root, fetcher);
  assert.ok(urls.includes("/api/usage/summary?window=7d"));
  assert.ok(urls.includes("/api/usage/summary?window=30d"));
  assert.match(host.innerHTML, /Subscription/);
});
