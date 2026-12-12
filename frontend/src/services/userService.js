import { apiRequest } from './apiClient.js';

export async function listUsers({ search = '', isActive = '', page = 1 } = {}) {
  const params = new URLSearchParams();
  if (search) params.set('search', search);
  if (isActive !== '') params.set('is_active', String(isActive));
  params.set('page', String(page));
  return apiRequest(`/auth/users/?${params.toString()}`);
}

export async function listRoles() {
  return apiRequest('/auth/roles/?page_size=100');
}

export async function createUser(payload) {
  return apiRequest('/auth/users/', { method: 'POST', body: payload });
}

export async function updateUser(userId, payload) {
  return apiRequest(`/auth/users/${userId}/`, { method: 'PATCH', body: payload });
}

export async function deactivateUser(userId) {
  return apiRequest(`/auth/users/${userId}/deactivate/`, { method: 'POST', body: {} });
}

export async function reactivateUser(userId) {
  return apiRequest(`/auth/users/${userId}/reactivate/`, { method: 'POST', body: {} });
}
