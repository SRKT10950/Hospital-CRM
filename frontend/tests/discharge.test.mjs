import test from 'node:test';
import assert from 'node:assert/strict';

import { isDischargeReadyToAuthorize } from '../src/services/dischargeService.js';

test('isDischargeReadyToAuthorize enforces clinical and financial clearances when policy requires it', () => {
  const base = {
    status: 'ready',
    summary: 'Stable',
    instructions: 'Rest',
    clinical_cleared: true,
    financial_cleared: false,
    require_financial_clearance: true,
    financial_summary: { is_settled: false },
  };
  assert.equal(isDischargeReadyToAuthorize(base), false);

  assert.equal(
    isDischargeReadyToAuthorize({
      ...base,
      financial_cleared: true,
      financial_summary: { is_settled: true },
    }),
    true
  );

  assert.equal(
    isDischargeReadyToAuthorize({
      ...base,
      require_financial_clearance: false,
    }),
    true
  );
});
