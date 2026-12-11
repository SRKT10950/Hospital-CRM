import { apiRequest } from './apiClient.js';

export function isDischargeReadyToAuthorize(discharge) {
  if (!discharge || discharge.status === 'completed' || discharge.status === 'cancelled') {
    return false;
  }
  const hasClinical =
    Boolean(discharge.summary && discharge.summary.trim()) &&
    Boolean(discharge.instructions && discharge.instructions.trim()) &&
    Boolean(discharge.clinical_cleared);
  if (!hasClinical) return false;
  if (discharge.require_financial_clearance) {
    return Boolean(discharge.financial_cleared) && Boolean(discharge.financial_summary?.is_settled);
  }
  return true;
}

export async function listDischarges({ search = '', status = '', page = 1 } = {}) {
  const params = new URLSearchParams();
  if (search) params.set('search', search);
  if (status) params.set('status', status);
  params.set('page', String(page));
  return apiRequest(`/discharges/?${params.toString()}`);
}

export async function getDischarge(dischargeId) {
  return apiRequest(`/discharges/${dischargeId}/`);
}

export async function createDischargePlan(payload) {
  return apiRequest('/discharges/', {
    method: 'POST',
    body: payload,
  });
}

export async function updateDischargePlan(dischargeId, payload) {
  return apiRequest(`/discharges/${dischargeId}/`, {
    method: 'PATCH',
    body: payload,
  });
}

export async function generateFinalInvoice(dischargeId) {
  return apiRequest(`/discharges/${dischargeId}/generate-final-invoice/`, {
    method: 'POST',
    body: {},
  });
}

export async function completeDischarge(dischargeId) {
  return apiRequest(`/discharges/${dischargeId}/complete/`, {
    method: 'POST',
    body: {},
  });
}

export async function amendDischarge(dischargeId, payload) {
  return apiRequest(`/discharges/${dischargeId}/amend/`, {
    method: 'POST',
    body: payload,
  });
}

export async function listActiveAdmissions() {
  return apiRequest('/ipd/admissions/?page_size=100');
}
