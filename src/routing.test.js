import test from 'node:test';
import assert from 'node:assert/strict';
import {getActiveLabel, routeByLabel, titleByLabel} from './routing.js';

test('every sidebar destination has a unique direct URL', () => {
  const paths = Object.values(routeByLabel);
  assert.equal(paths.length, 20);
  assert.equal(new Set(paths).size, paths.length);
  for (const [label, path] of Object.entries(routeByLabel)) {
    assert.equal(getActiveLabel(path), label);
  }
});

test('root, trailing slash and unknown routes resolve explicitly', () => {
  assert.equal(getActiveLabel('/'), 'Home');
  assert.equal(getActiveLabel('/radar/'), 'Multi-Radar');
  assert.equal(getActiveLabel('/not-a-page'), 'Not Found');
});

test('requested main sections use distinct page headings', () => {
  const headings = ['Home', 'Multi-Radar', 'Satellite Data', 'Lightning Data', 'NWP Model Data', 'AI Nowcasting', 'Storm Tracking', 'Farmer Advisory', 'Market Prices', 'Alerts & Notifications', 'Data Sources', 'Settings'].map(label => titleByLabel[label]);
  assert.equal(new Set(headings).size, headings.length);
});
