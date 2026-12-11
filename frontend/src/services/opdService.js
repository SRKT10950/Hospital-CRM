import { apiRequest } from './apiClient.js';

export const OBSERVATION_CODES = [
  { value: 'bp_systolic', label: 'BP Systolic', unit: 'mmHg' },
  { value: 'bp_diastolic', label: 'BP Diastolic', unit: 'mmHg' },
  { value: 'heart_rate', label: 'Heart Rate', unit: 'bpm' },
  { value: 'temperature_c', label: 'Temperature (C)', unit: 'C' },
  { value: 'spo2', label: 'SpO2', unit: '%' },
  { value: 'respiratory_rate', label: 'Respiratory Rate', unit: 'breaths/min' },
  { value: 'weight_kg', label: 'Weight (kg)', unit: 'kg' },
  { value: 'height_cm', label: 'Height (cm)', unit: 'cm' },
];

export async function listOpdQueue({ date = '', departmentId = '', status = '', page = 1 } = {}) {
  const params = new URLSearchParams();
  if (date) params.set('date', date);
  if (departmentId) params.set('department_id', departmentId);
  if (status) params.set('status', status);
  params.set('page', String(page));
  return apiRequest(`/opd/queue/?${params.toString()}`);
}

export async function startEncounter({ visitId, doctorId = null, chiefComplaint = '' }) {
  return apiRequest('/opd/encounters/', {
    method: 'POST',
    body: {
      visit: visitId,
      doctor: doctorId || null,
      chief_complaint: chiefComplaint,
    },
  });
}

export async function getEncounter(encounterId) {
  return apiRequest(`/opd/encounters/${encounterId}/`);
}

export async function updateEncounter(encounterId, payload) {
  return apiRequest(`/opd/encounters/${encounterId}/`, {
    method: 'PATCH',
    body: payload,
  });
}

export async function addObservation(encounterId, payload) {
  return apiRequest(`/opd/encounters/${encounterId}/observations/`, {
    method: 'POST',
    body: payload,
  });
}

export async function finalizeEncounter(encounterId) {
  return apiRequest(`/opd/encounters/${encounterId}/finalize/`, {
    method: 'POST',
  });
}

export async function amendEncounter(encounterId, payload) {
  return apiRequest(`/opd/encounters/${encounterId}/amend/`, {
    method: 'POST',
    body: payload,
  });
}
