import assert from 'node:assert/strict';
import test from 'node:test';

import { SETTINGS_CATEGORIES } from '../src/services/settingsService.js';

test('SETTINGS_CATEGORIES includes all core configuration domains and audit', () => {
  const ids = SETTINGS_CATEGORIES.map((c) => c.id);
  for (const expected of [
    'hospitals',
    'departments',
    'doctors',
    'tax-codes',
    'services',
    'wards',
    'beds',
    'payment-methods',
    'invoice-sequences',
    'statuses',
    'audit',
  ]) {
    assert.ok(ids.includes(expected), `Missing settings category: ${expected}`);
  }
});
