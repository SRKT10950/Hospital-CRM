import { apiRequest } from './apiClient.js';

export function calculateAgeFromDob(dobStr, referenceDate = new Date()) {
  if (!dobStr) {
    return '';
  }
  const parts = dobStr.split('-').map(Number);
  if (parts.length !== 3 || parts.some(Number.isNaN)) {
    return '';
  }
  const [year, month, day] = parts;
  let age = referenceDate.getFullYear() - year;
  const currentMonth = referenceDate.getMonth() + 1;
  const currentDay = referenceDate.getDate();
  if (currentMonth < month || (currentMonth === month && currentDay < day)) {
    age -= 1;
  }
  return age >= 0 ? String(age) : '0';
}

export function validatePatientForm(form) {
  const errors = [];
  if (!form.legal_name || !form.legal_name.trim()) {
    errors.push('Legal name is required.');
  }
  if (!form.date_of_birth) {
    const rawAge = form.age === '' || form.age === null || form.age === undefined ? '' : String(form.age).trim();
    if (!rawAge) {
      errors.push('Age is required when date of birth is empty.');
    } else {
      const numAge = Number(rawAge);
      if (!Number.isInteger(numAge) || numAge < 0 || numAge > 150) {
        errors.push('Age must be a whole number between 0 and 150.');
      }
    }
  }
  if (form.phone && form.phone.trim()) {
    const digits = form.phone.replace(/\D/g, '');
    if (!/^[0-9+\-()\s]{7,32}$/.test(form.phone.trim()) || digits.length < 7) {
      errors.push('Enter a valid phone number (at least 7 digits).');
    }
  }
  if (form.email && form.email.trim()) {
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.email.trim())) {
      errors.push('Enter a valid email address.');
    }
  }
  if (form.date_of_birth) {
    const today = new Date().toISOString().slice(0, 10);
    if (form.date_of_birth > today) {
      errors.push('Date of birth cannot be in the future.');
    }
  }
  if (form.password && form.password.length > 0 && form.password.length < 8) {
    errors.push('Portal password must be at least 8 characters.');
  }
  return errors;
}

export async function listPatients({ search = '', isActive = '', page = 1, pageSize = 25 } = {}) {
  const params = new URLSearchParams();
  if (search) params.set('search', search);
  if (isActive === 'true' || isActive === 'false') params.set('is_active', isActive);
  params.set('page', String(page));
  params.set('page_size', String(pageSize));
  return apiRequest(`/patients/?${params.toString()}`);
}

export async function getPatient(id) {
  return apiRequest(`/patients/${id}/`);
}

export async function createPatient(payload) {
  return apiRequest('/patients/', { method: 'POST', body: payload });
}

export async function updatePatient(id, payload) {
  return apiRequest(`/patients/${id}/`, { method: 'PATCH', body: payload });
}

export async function deactivatePatient(id) {
  return apiRequest(`/patients/${id}/deactivate/`, { method: 'POST' });
}

export async function deactivateStalePatients() {
  return apiRequest('/patients/deactivate-stale/', { method: 'POST' });
}

export async function getPatientDuplicates(id) {
  return apiRequest(`/patients/${id}/duplicates/`);
}

export async function findDuplicateCandidates({ legalName = '', phone = '', dateOfBirth = '', excludeId = '' } = {}) {
  const params = new URLSearchParams();
  if (legalName) params.set('legal_name', legalName);
  if (phone) params.set('phone', phone);
  if (dateOfBirth) params.set('date_of_birth', dateOfBirth);
  if (excludeId) params.set('exclude_id', excludeId);
  return apiRequest(`/patients/duplicates/?${params.toString()}`);
}

export async function mergePatients({ sourcePatientId, targetPatientId, reason }) {
  return apiRequest('/patients/merge/', {
    method: 'POST',
    body: {
      source_patient_id: sourcePatientId,
      target_patient_id: targetPatientId,
      reason,
    },
  });
}
