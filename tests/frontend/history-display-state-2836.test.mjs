import test from 'node:test';
import assert from 'node:assert/strict';

if (typeof globalThis.window === 'undefined') globalThis.window = globalThis;
globalThis.document = { getElementById: () => null, querySelector: () => null };
globalThis.escHtml = (s) => String(s);
globalThis.sprintLabelDisplay = (s) => String(s);
globalThis.CSS = { escape: (s) => s };

const { _histStateChip } = await import('../../apps/dashboard/static/src/sprint-board/history.js');

const cases = {
  failed: ['failed', 'FAILED'], partial: ['partial', 'PARTIAL'], completed: ['completed', 'COMPLETED'],
  needs_signoff: ['needs_signoff', 'NEEDS SIGN-OFF'], running: ['running', 'RUNNING'],
};
for (const [ds, [cls, text]] of Object.entries(cases)) {
  test(`chip text and class come only from display_state=${ds}`, () => {
    // lifecycle deliberately contradicts display_state
    const html = _histStateChip('completed', { display_state: ds, lifecycle_state: 'completed', failed_tickets: [] });
    assert.ok(html.includes(`class="hist-state ${cls}"`), html);
    assert.ok(html.includes(`>${text}<`), html);
  });
}
test('lifecycle completed but display_state failed shows FAILED', () => {
  const html = _histStateChip('completed', { display_state: 'failed' });
  assert.ok(!html.includes('COMPLETED'));
});
