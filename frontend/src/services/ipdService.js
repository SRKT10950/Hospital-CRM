import { apiRequest } from './apiClient.js';

export function flattenAvailableBeds(wards = []) {
  const result = [];
  for (const ward of wards) {
    for (const bed of ward.beds || []) {
      if (bed.status === 'available') {
        result.push({
          id: bed.id,
          label: `${ward.name} (${ward.ward_type}) - ${bed.bed_number}`,
        });
      }
    }
  }
  return result;
}

export async function listAdmissions({ search = '', status = '', page = 1 } = {}) {
  const params = new URLSearchParams();
  if (search) params.set('search', search);
  if (status) params.set('status', status);
  params.set('page', String(page));
  return apiRequest(`/ipd/admissions/?${params.toString()}`);
}

export async function getAdmission(admissionId) {
  return apiRequest(`/ipd/admissions/${admissionId}/`);
}

export async function createAdmission(payload) {
  return apiRequest('/ipd/admissions/', {
    method: 'POST',
    body: payload,
  });
}

export async function referPatientForIpd(payload) {
  return apiRequest('/ipd/admissions/refer/', {
    method: 'POST',
    body: payload,
  });
}

export async function confirmAdmission(admissionId, bedId) {
  return apiRequest(`/ipd/admissions/${admissionId}/confirm/`, {
    method: 'POST',
    body: { bed: bedId },
  });
}

export async function transferBed(admissionId, toBedId, reason) {
  return apiRequest(`/ipd/admissions/${admissionId}/transfer/`, {
    method: 'POST',
    body: { to_bed: toBedId, reason },
  });
}

export async function captureDailyCharge(admissionId, payload) {
  return apiRequest(`/ipd/admissions/${admissionId}/charges/`, {
    method: 'POST',
    body: payload,
  });
}

export async function markDischargeReady(admissionId) {
  return apiRequest(`/ipd/admissions/${admissionId}/discharge-ready/`, {
    method: 'POST',
    body: {},
  });
}

export async function getBedAvailability() {
  return apiRequest('/ipd/beds/availability/');
}

export async function listDoctors() {
  return apiRequest('/settings/doctors/?page_size=100');
}

export async function listVitalDefinitions() {
  return apiRequest('/settings/vital-definitions/?is_active=true&page_size=100');
}

export async function listAdmissionVitals(admissionId, vitalCode = '') {
  const query = vitalCode ? `?vital_code=${encodeURIComponent(vitalCode)}` : '';
  return apiRequest(`/ipd/admissions/${admissionId}/vitals/${query}`);
}

export async function recordAdmissionVital(admissionId, payload) {
  return apiRequest(`/ipd/admissions/${admissionId}/vitals/`, {
    method: 'POST',
    body: payload,
  });
}

export async function amendAdmissionVital(vitalId, payload) {
  return apiRequest(`/ipd/vitals/${vitalId}/amend/`, {
    method: 'POST',
    body: payload,
  });
}
