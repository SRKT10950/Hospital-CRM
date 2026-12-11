import { apiRequest } from './apiClient.js';

export async function getDoctorDashboard(date = '') {
  const qs = date ? `?date=${encodeURIComponent(date)}` : '';
  return apiRequest(`/doctor/dashboard/${qs}`);
}

export async function listDoctorQueue({ date = '', status = '', page = 1 } = {}) {
  const params = new URLSearchParams();
  if (date) params.set('date', date);
  if (status) params.set('status', status);
  params.set('page', String(page));
  return apiRequest(`/doctor/queue/?${params.toString()}`);
}

export async function listDoctorAppointments({ date = '', page = 1 } = {}) {
  const params = new URLSearchParams();
  if (date) params.set('date', date);
  params.set('page', String(page));
  return apiRequest(`/doctor/appointments/?${params.toString()}`);
}

export async function listDoctorFollowUps({ page = 1 } = {}) {
  return apiRequest(`/doctor/follow-ups/?page=${page}`);
}

export async function getAuthorizedPatientSummary(patientId) {
  return apiRequest(`/doctor/patients/${patientId}/summary/`);
}
