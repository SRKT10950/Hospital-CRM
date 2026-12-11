import test from 'node:test';
import assert from 'node:assert/strict';

import { buildTimelineQuery } from '../src/services/patientRecordService.js';

test('buildTimelineQuery builds bounded section, date, purpose, and pagination params', () => {
  const query = buildTimelineQuery({
    sections: ['opd', 'billing'],
    dateFrom: '2026-12-01',
    dateTo: '2026-12-11',
    page: 2,
    pageSize: 15,
    purpose: 'care_delivery',
  });
  const params = new URLSearchParams(query);
  assert.equal(params.get('sections'), 'opd,billing');
  assert.equal(params.get('date_from'), '2026-12-01');
  assert.equal(params.get('date_to'), '2026-12-11');
  assert.equal(params.get('page'), '2');
  assert.equal(params.get('page_size'), '15');
  assert.equal(params.get('purpose'), 'care_delivery');
});
