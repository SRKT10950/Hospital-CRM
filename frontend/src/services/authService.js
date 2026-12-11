import { apiRequest, setCsrfToken } from './apiClient.js';

export function hasPermission(user, permissionCode) {
  if (!user) {
    return false;
  }
  if (!permissionCode) {
    return true;
  }
  if (user.is_superuser) {
    return true;
  }
  return Array.isArray(user.permissions) && user.permissions.includes(permissionCode);
}

export async function fetchCsrf() {
  const data = await apiRequest('/auth/csrf/', { method: 'GET', skipUnauthorizedHandler: true });
  if (data?.csrfToken) {
    setCsrfToken(data.csrfToken);
  }
  return data;
}

export async function login(username, password) {
  await fetchCsrf();
  const user = await apiRequest('/auth/login/', {
    method: 'POST',
    body: { username, password },
    skipUnauthorizedHandler: true,
  });
  await fetchCsrf();
  return user;
}

export async function logout() {
  return apiRequest('/auth/logout/', {
    method: 'POST',
    skipUnauthorizedHandler: true,
  });
}

export async function getCurrentUser() {
  return apiRequest('/auth/me/', {
    method: 'GET',
    skipUnauthorizedHandler: true,
  });
}

export async function getHealthStatus() {
  return apiRequest('/health/', {
    method: 'GET',
    skipUnauthorizedHandler: true,
  });
}
