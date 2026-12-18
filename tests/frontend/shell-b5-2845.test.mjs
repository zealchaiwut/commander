// Behavioral tests for issue #2845 (shell: env chip, sidebar a11y, no pre-load Offline).
import test from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import fs from 'node:fs';
globalThis.document = { addEventListener() {}, getElementById: () => null, querySelectorAll: () => [], querySelector: () => null };
const { envChipState, liveState } = await import('../../apps/dashboard/static/src/shell/nav.js');

const require = createRequire(import.meta.url);
const sb = require('../../apps/dashboard/static/shell-sidebar.js');

test('test_shell_b5__env_chip_text_from_config_and_build', () => {
  const info = { env: 'uat', port: '8001', branch: 'develop', sha: '37ce439a1234' };
  assert.equal(sb.envChipText(info), 'UAT · :8001 · develop 37ce439a');
  const st = envChipState(info);
  assert.equal(st.text, 'UAT · :8001 · develop 37ce439a');
  assert.equal(st.banner, true);
  assert.equal(envChipState({ env: 'prd', port: '8000', sha: 'abcdef12' }).banner, false);
  assert.equal(envChipState(null), null);
  const html = sb.renderSidebar({ projects: [], env_info: info }, '/');
  assert.match(html, /UAT · :8001 · develop 37ce439a/);
  assert.match(html, /shell\.sidebar\.build-id[^>]*>develop@37ce439</);
});

test('test_shell_b5__tab_row_never_clips_more_menu_holds_rest', () => {
  const html = fs.readFileSync('apps/dashboard/static/project.html', 'utf8');
  const row = html.slice(html.indexOf('id="stab-plan"'), html.indexOf('id="stab-settings"') + 400);
  const moreAt = row.indexOf('id="stab-group-more"');
  assert.ok(moreAt > 0);
  const before = row.slice(0, moreAt), after = row.slice(moreAt);
  for (const t of ['stab-plan', 'stab-run', 'stab-history']) assert.ok(before.includes(`id="${t}"`), t);
  // #2908: the Issues tab is gone (now an Issues link by the repo name).
  for (const t of ['stab-deploy', 'stab-settings']) assert.ok(after.includes(`id="${t}"`), t);
  assert.ok(!html.includes('id="stab-tickets"'));
  // Wrap rule present so nothing clips at 800px.
  assert.match(html, /\.sub-tabs\s*\{[^}]*flex-wrap:\s*wrap/);
});

test('test_shell_b5__sidebar_links_have_accessible_names', () => {
  const html = sb.renderSidebar({
    projects: [{ name: 'Commander', slug: 'commander', status: 'idle' }, { name: 'Perf Coach', slug: 'perf-coach', status: 'running' }],
  }, '/');
  const links = [...html.matchAll(/<a [^>]*data-ref="shell\.sidebar\.project"[^>]*>/g)].map((m) => m[0]);
  assert.equal(links.length, 2);
  for (const l of links) {
    const m = /aria-label="([^"]*)"/.exec(l);
    assert.ok(m && m[1].trim().length > 0, l);
  }
  assert.match(links[0], /aria-label="Commander — /);
});

test('test_shell_b5__no_offline_or_empty_before_first_response', () => {
  assert.equal(liveState(undefined), 'pending');
  assert.equal(liveState(null), 'pending');
  assert.equal(liveState(false), 'offline');
  const sk = sb.renderSidebar({ loading: true }, '/');
  assert.match(sk, /ss-skel/);
  assert.doesNotMatch(sk, /Offline|No projects/i);
  const html = fs.readFileSync('apps/dashboard/static/project.html', 'utf8');
  const live = /<span class="proj-live"[^>]*>[\s\S]*?<\/span>\s*<\/span>/.exec(html)[0];
  assert.match(live, /hidden/);
  assert.doesNotMatch(live, />Offline</);
  assert.doesNotMatch(html, /setLiveState\(false\);\s*\n\s*es\.onerror/);
});
