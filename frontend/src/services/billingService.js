import { apiRequest } from './apiClient.js';

export function roundMoney(value) {
  const num = Number(value || 0);
  if (!Number.isFinite(num)) {
    return 0;
  }
  return Math.round((num + Number.EPSILON) * 100) / 100;
}

export function validatePaymentAllocation(paymentAmount, allocations = [], openInvoicesById = {}) {
  const payAmt = roundMoney(paymentAmount);
  if (payAmt <= 0) {
    return { valid: false, error: 'Payment amount must be greater than zero.', totalAllocated: 0 };
  }
  let totalAllocated = 0;
  for (const alloc of allocations) {
    const amt = roundMoney(alloc.amount);
    if (amt < 0) {
      return { valid: false, error: 'Allocation amount cannot be negative.', totalAllocated };
    }
    if (amt === 0) continue;
    const inv = openInvoicesById[alloc.invoice];
    if (inv && amt > roundMoney(inv.balance_due)) {
      return {
        valid: false,
        error: `Allocation for ${inv.invoice_number || alloc.invoice} exceeds balance due (${inv.balance_due}).`,
        totalAllocated,
      };
    }
    totalAllocated = roundMoney(totalAllocated + amt);
  }
  if (totalAllocated > payAmt) {
    return {
      valid: false,
      error: `Total allocated (${totalAllocated.toFixed(2)}) exceeds payment amount (${payAmt.toFixed(2)}).`,
      totalAllocated,
    };
  }
  return { valid: true, error: '', totalAllocated };
}

export async function listPaymentMethods() {
  return apiRequest('/settings/payment-methods/?page_size=100');
}

export async function getPatientBalance(patientId) {
  return apiRequest(`/billing/patients/${encodeURIComponent(patientId)}/balance/`);
}

export async function getDailySummary(dateStr = '') {
  const query = dateStr ? `?date=${encodeURIComponent(dateStr)}` : '';
  return apiRequest(`/billing/daily-summary/${query}`);
}

export async function listPayments({ search = '', status = '', page = 1 } = {}) {
  const params = new URLSearchParams();
  if (search) params.set('search', search);
  if (status) params.set('status', status);
  params.set('page', String(page));
  return apiRequest(`/billing/payments/?${params.toString()}`);
}

export async function getPayment(paymentId) {
  return apiRequest(`/billing/payments/${paymentId}/`);
}

export async function collectPayment(payload) {
  return apiRequest('/billing/payments/', {
    method: 'POST',
    body: payload,
  });
}

export async function allocatePayment(paymentId, allocations) {
  return apiRequest(`/billing/payments/${paymentId}/allocate/`, {
    method: 'POST',
    body: { allocations },
  });
}

export async function listRefunds({ status = '', page = 1 } = {}) {
  const params = new URLSearchParams();
  if (status) params.set('status', status);
  params.set('page', String(page));
  return apiRequest(`/billing/refunds/?${params.toString()}`);
}

export async function requestRefund(payload) {
  return apiRequest('/billing/refunds/', {
    method: 'POST',
    body: payload,
  });
}

export async function approveRefund(refundId) {
  return apiRequest(`/billing/refunds/${refundId}/approve/`, {
    method: 'POST',
    body: {},
  });
}

export async function rejectRefund(refundId, reason) {
  return apiRequest(`/billing/refunds/${refundId}/reject/`, {
    method: 'POST',
    body: { reason },
  });
}
