import test from 'node:test';
import assert from 'node:assert/strict';

import { validatePaymentAllocation } from '../src/services/billingService.js';

test('validatePaymentAllocation allows valid split allocation within payment and invoice balances', () => {
  const openInvoicesById = {
    'inv-1': { id: 'inv-1', invoice_number: 'INV-1', balance_due: '500.00' },
    'inv-2': { id: 'inv-2', invoice_number: 'INV-2', balance_due: '300.00' },
  };
  const result = validatePaymentAllocation(
    700,
    [
      { invoice: 'inv-1', amount: '500.00' },
      { invoice: 'inv-2', amount: '200.00' },
    ],
    openInvoicesById
  );
  assert.equal(result.valid, true);
  assert.equal(result.totalAllocated, 700);
});

test('validatePaymentAllocation rejects over-allocation exceeding payment or invoice balance', () => {
  const openInvoicesById = {
    'inv-1': { id: 'inv-1', invoice_number: 'INV-1', balance_due: '200.00' },
  };

  const exceedsInvoice = validatePaymentAllocation(
    500,
    [{ invoice: 'inv-1', amount: '250.00' }],
    openInvoicesById
  );
  assert.equal(exceedsInvoice.valid, false);

  const exceedsPayment = validatePaymentAllocation(
    100,
    [{ invoice: 'inv-1', amount: '150.00' }],
    openInvoicesById
  );
  assert.equal(exceedsPayment.valid, false);
});
