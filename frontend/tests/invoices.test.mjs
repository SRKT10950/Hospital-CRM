import test from 'node:test';
import assert from 'node:assert/strict';

import { computeTotalsPreview, formatMoney } from '../src/services/invoiceService.js';

test('computeTotalsPreview calculates catalog pricing, line discounts, tax, and invoice discount', () => {
  const servicesById = {
    'svc-1': { id: 'svc-1', base_fee: '500.00', tax_code: 'tax-18' },
    'svc-2': { id: 'svc-2', base_fee: '300.00', tax_code: null },
  };
  const taxCodesById = {
    'tax-18': { id: 'tax-18', rate_percent: '18.00' },
  };

  const result = computeTotalsPreview(
    [
      { service_catalog: 'svc-1', quantity: '2.00', discount_amount: '100.00' },
      { service_catalog: 'svc-2', quantity: '1.00', discount_amount: '0.00' },
    ],
    '10.00',
    servicesById,
    taxCodesById
  );

  assert.equal(result.subtotal, '1300.00');
  assert.equal(result.discount_total, '110.00');
  assert.equal(result.tax_total, '162.00');
  assert.equal(result.grand_total, '1352.00');
});

test('formatMoney formats currency amounts to two decimal places', () => {
  assert.equal(formatMoney(1352, 'INR'), 'INR 1352.00');
  assert.equal(formatMoney('590.5', 'USD'), 'USD 590.50');
});
