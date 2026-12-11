import { apiRequest } from './apiClient.js';

export function roundMoney(value) {
  const num = Number(value || 0);
  if (!Number.isFinite(num)) {
    return 0;
  }
  return Math.round((num + Number.EPSILON) * 100) / 100;
}

export function formatMoney(value, currency = 'INR') {
  const rounded = roundMoney(value);
  return `${currency} ${rounded.toFixed(2)}`;
}

export function computeTotalsPreview(lines = [], invoiceDiscountAmount = 0, servicesById = {}, taxCodesById = {}) {
  let subtotal = 0;
  let lineDiscountTotal = 0;
  let taxTotal = 0;
  let linesNetTotal = 0;

  const computedLines = lines.map((line) => {
    const qty = Number(line.quantity || 0);
    const service = line.service_catalog ? servicesById[line.service_catalog] : null;
    const unitPrice = service ? Number(service.base_fee || 0) : Number(line.unit_price || 0);
    const discount = roundMoney(line.discount_amount || 0);
    let taxRate = 0;
    if (service && service.tax_code && taxCodesById[service.tax_code]) {
      taxRate = Number(taxCodesById[service.tax_code].rate_percent || 0);
    } else if (line.tax_code && taxCodesById[line.tax_code]) {
      taxRate = Number(taxCodesById[line.tax_code].rate_percent || 0);
    } else if (line.tax_rate_snapshot !== undefined && line.tax_rate_snapshot !== null) {
      taxRate = Number(line.tax_rate_snapshot || 0);
    }

    const gross = roundMoney(qty * unitPrice);
    const taxable = Math.max(0, roundMoney(gross - discount));
    const taxAmount = roundMoney((taxable * taxRate) / 100);
    const lineTotal = roundMoney(taxable + taxAmount);

    subtotal = roundMoney(subtotal + gross);
    lineDiscountTotal = roundMoney(lineDiscountTotal + discount);
    taxTotal = roundMoney(taxTotal + taxAmount);
    linesNetTotal = roundMoney(linesNetTotal + lineTotal);

    return {
      ...line,
      resolved_unit_price: unitPrice,
      resolved_tax_rate: taxRate,
      tax_amount: taxAmount,
      line_total: lineTotal,
    };
  });

  const invDiscount = roundMoney(invoiceDiscountAmount || 0);
  const discountTotal = roundMoney(lineDiscountTotal + invDiscount);
  const grandTotal = Math.max(0, roundMoney(linesNetTotal - invDiscount));

  return {
    lines: computedLines,
    subtotal: subtotal.toFixed(2),
    discount_total: discountTotal.toFixed(2),
    tax_total: taxTotal.toFixed(2),
    grand_total: grandTotal.toFixed(2),
  };
}

export async function listInvoices({ search = '', status = '', sourceType = '', page = 1 } = {}) {
  const params = new URLSearchParams();
  if (search) params.set('search', search);
  if (status) params.set('status', status);
  if (sourceType) params.set('source_type', sourceType);
  params.set('page', String(page));
  return apiRequest(`/invoices/?${params.toString()}`);
}

export async function getInvoice(invoiceId) {
  return apiRequest(`/invoices/${invoiceId}/`);
}

export async function createDraftInvoice(payload) {
  return apiRequest('/invoices/', {
    method: 'POST',
    body: payload,
  });
}

export async function updateDraftInvoice(invoiceId, payload) {
  return apiRequest(`/invoices/${invoiceId}/`, {
    method: 'PATCH',
    body: payload,
  });
}

export async function postInvoice(invoiceId, idempotencyKey) {
  return apiRequest(`/invoices/${invoiceId}/post/`, {
    method: 'POST',
    body: { idempotency_key: idempotencyKey },
  });
}

export async function voidInvoice(invoiceId, reason) {
  return apiRequest(`/invoices/${invoiceId}/void/`, {
    method: 'POST',
    body: { reason },
  });
}

export async function createAdjustment(invoiceId, payload) {
  return apiRequest(`/invoices/${invoiceId}/adjustments/`, {
    method: 'POST',
    body: payload,
  });
}

export async function listCatalogServices() {
  return apiRequest('/settings/services/?page_size=100');
}

export async function listTaxCodes() {
  return apiRequest('/settings/tax-codes/?page_size=100');
}

export async function searchPatients(search = '') {
  const params = new URLSearchParams();
  if (search) params.set('search', search);
  params.set('page_size', '20');
  return apiRequest(`/patients/?${params.toString()}`);
}

export async function listPatientVisits(patientId) {
  return apiRequest(`/reception/visits/?patient_id=${encodeURIComponent(patientId)}&page_size=25`);
}
