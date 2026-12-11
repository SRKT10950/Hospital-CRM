import test from 'node:test';
import assert from 'node:assert/strict';

import { flattenAvailableBeds } from '../src/services/ipdService.js';

test('flattenAvailableBeds filters only available beds and formats labels', () => {
  const wards = [
    {
      id: 'w-1',
      name: 'General Ward',
      ward_type: 'general',
      beds: [
        { id: 'b-1', bed_number: 'G-01', status: 'available' },
        { id: 'b-2', bed_number: 'G-02', status: 'occupied' },
      ],
    },
  ];
  const beds = flattenAvailableBeds(wards);
  assert.equal(beds.length, 1);
  assert.equal(beds[0].id, 'b-1');
  assert.equal(beds[0].label, 'General Ward (general) - G-01');
});
