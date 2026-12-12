import { apiRequest } from './apiClient.js';

export async function getQueueSummary({ date = '', departmentId = '' } = {}) {
  const params = new URLSearchParams();
  if (date) params.set('date', date);
  if (departmentId) params.set('department_id', departmentId);
  return apiRequest(`/reception/queue/summary/?${params.toString()}`);
}

export async function listQueue({ date = '', departmentId = '', status = '', page = 1, pageSize = 25 } = {}) {
  const params = new URLSearchParams();
  if (date) params.set('date', date);
  if (departmentId) params.set('department_id', departmentId);
  if (status) params.set('status', status);
  params.set('page', String(page));
  params.set('page_size', String(pageSize));
  return apiRequest(`/reception/queue/?${params.toString()}`);
}

export async function listAppointments({ date = '', departmentId = '', status = '', viewAll = false, page = 1 } = {}) {
  const params = new URLSearchParams();
  if (date) params.set('date', date);
  if (departmentId) params.set('department_id', departmentId);
  if (status) params.set('status', status);
  if (viewAll) params.set('view_all', 'true');
  params.set('page', String(page));
  return apiRequest(`/reception/appointments/?${params.toString()}`);
}

export async function createAppointment(payload) {
  return apiRequest('/reception/appointments/', { method: 'POST', body: payload });
}

export async function checkInAppointment(appointmentId, payload = {}) {
  return apiRequest(`/reception/appointments/${appointmentId}/check-in/`, {
    method: 'POST',
    body: payload,
  });
}

export async function walkInCheckIn(payload) {
  return apiRequest('/reception/visits/check-in/', { method: 'POST', body: payload });
}

export async function cancelAppointment(appointmentId, reason) {
  return apiRequest(`/reception/appointments/${appointmentId}/cancel/`, {
    method: 'POST',
    body: { reason },
  });
}

export async function cancelVisit(visitId, reason) {
  return apiRequest(`/reception/visits/${visitId}/cancel/`, {
    method: 'POST',
    body: { reason },
  });
}

export async function recordAppointmentVitals(appointmentId, payload) {
  return apiRequest(`/reception/appointments/${appointmentId}/record-vitals/`, {
    method: 'POST',
    body: payload,
  });
}

export async function applyAppointmentDiscount(appointmentId, { amount, note }) {
  return apiRequest(`/reception/appointments/${appointmentId}/apply-discount/`, {
    method: 'POST',
    body: { amount, note },
  });
}

export async function markAppointmentPayment(appointmentId, payload) {
  return apiRequest(`/reception/appointments/${appointmentId}/mark-payment/`, {
    method: 'POST',
    body: payload,
  });
}

export function listPublicAppointmentRequests() {
  return apiRequest('/reception/appointment-requests/');
}

export function reviewPublicAppointmentRequest(requestId, action) {
  return apiRequest(`/reception/appointment-requests/${requestId}/${action}/`, { method: 'POST', body: {} });
}
