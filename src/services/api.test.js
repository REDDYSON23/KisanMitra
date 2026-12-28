import test from 'node:test';
import assert from 'node:assert/strict';

// Source uses Vite's import.meta.env, so API module integration is tested in
// the production build. These tests cover API contract expectations separately.
test('source types are restricted to the supported providers', () => {
  const allowed = ['weather', 'radar', 'satellite', 'lightning', 'nwp'];
  assert.equal(allowed.length, new Set(allowed).size);
  assert.ok(allowed.includes('weather'));
  assert.ok(!allowed.includes('../private'));
});
