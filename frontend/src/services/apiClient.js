const DEFAULT_API_BASE =
  typeof __CRM_API_BASE_URL__ !== 'undefined'
    ? __CRM_API_BASE_URL__
    : 'http://localhost:8000/api/v1';

let unauthorizedHandler = null;
let cachedCsrfToken = '';

export function buildApiUrl(path) {
  const normalizedPath = path.startsWith('/') ? path : `/${path}`;
  return `${DEFAULT_API_BASE}${normalizedPath}`;
}

export function setCsrfToken(token) {
  cachedCsrfToken = token || '';
}

export function extractFieldErrors(details) {
  if (!details || typeof details !== 'object' || Array.isArray(details)) {
    return {};
  }
  const result = {};
  for (const [key, val] of Object.entries(details)) {
    if (Array.isArray(val) && val.length > 0) {
      result[key] = typeof val[0] === 'object' ? JSON.stringify(val[0]) : String(val[0]);
    } else if (val && typeof val === 'object') {
      const nested = extractFieldErrors(val);
      const firstNested = Object.values(nested)[0];
      if (firstNested) result[key] = firstNested;
    } else if (val !== null && val !== undefined && String(val).trim()) {
      result[key] = String(val);
    }
  }
  return result;
}

export function formatDetailsMessage(details, fallback = 'Request failed.') {
  if (Array.isArray(details) && details.length > 0) {
    return String(details[0]);
  }
  const fields = extractFieldErrors(details);
  const parts = Object.entries(fields).map(([key, msg]) => {
    if (key === 'non_field_errors' || key === '__all__') {
      return msg;
    }
    const label = key.replace(/_/g, ' ').replace(/^\w/, (c) => c.toUpperCase());
    return `${label}: ${msg}`;
  });
  return parts.length > 0 ? parts.join(' | ') : fallback;
}

export class ApiError extends Error {
  constructor({ status, code, message, details = null, requestId = '' }) {
    super(message || 'Request failed');
    this.name = 'ApiError';
    this.status = status;
    this.code = code || 'error';
    this.details = details;
    this.fieldErrors = extractFieldErrors(details);
    this.requestId = requestId;
  }
}

export function setUnauthorizedHandler(handler) {
  unauthorizedHandler = typeof handler === 'function' ? handler : null;
}

export function getCookie(name) {
  if (typeof document === 'undefined' || !document.cookie) {
    return '';
  }
  const prefix = `${name}=`;
  const parts = document.cookie.split(';');
  for (const part of parts) {
    const trimmed = part.trim();
    if (trimmed.startsWith(prefix)) {
      return decodeURIComponent(trimmed.slice(prefix.length));
    }
  }
  return '';
}

export function parseErrorPayload(status, payload) {
  if (payload && typeof payload === 'object' && payload.error) {
    const rawMsg = payload.error.message || '';
    const details = payload.error.details ?? null;
    const isGeneric = rawMsg === 'Validation failed.' || rawMsg === 'Request failed.' || !rawMsg;
    const resolvedMsg = isGeneric && details ? formatDetailsMessage(details, rawMsg) : rawMsg;
    return new ApiError({
      status,
      code: payload.error.code,
      message: resolvedMsg,
      details,
      requestId: payload.error.request_id || '',
    });
  }
  return new ApiError({
    status,
    code: status === 401 ? 'not_authenticated' : 'error',
    message: (payload && payload.detail) || `Request failed with status ${status}`,
    details: payload || null,
  });
}

const UNSAFE_METHODS = new Set(['POST', 'PUT', 'PATCH', 'DELETE']);

export async function apiRequest(path, options = {}) {
  const {
    method = 'GET',
    body,
    headers = {},
    skipUnauthorizedHandler = false,
    baseUrl = DEFAULT_API_BASE,
  } = options;

  const upperMethod = method.toUpperCase();
  const requestHeaders = {
    Accept: 'application/json',
    ...headers,
  };

  let serializedBody = body;
  if (body !== undefined && !(body instanceof FormData)) {
    requestHeaders['Content-Type'] = 'application/json';
    serializedBody = JSON.stringify(body);
  }

  if (UNSAFE_METHODS.has(upperMethod)) {
    const csrfToken = getCookie('csrftoken') || cachedCsrfToken;
    if (csrfToken) {
      requestHeaders['X-CSRFToken'] = csrfToken;
    }
  }

  const normalizedPath = path.startsWith('/') ? path : `/${path}`;
  const response = await fetch(`${baseUrl}${normalizedPath}`, {
    method: upperMethod,
    headers: requestHeaders,
    body: serializedBody,
    credentials: 'include',
    cache: upperMethod === 'GET' ? 'no-store' : 'default',
  });

  if (response.status === 204) {
    return null;
  }

  let payload = null;
  const contentType = response.headers.get('content-type') || '';
  if (contentType.includes('application/json')) {
    payload = await response.json();
  }

  if (!response.ok) {
    const apiError = parseErrorPayload(response.status, payload);
    if (!apiError.requestId) {
      apiError.requestId = response.headers.get('X-Request-ID') || '';
    }
    if (response.status === 401 && !skipUnauthorizedHandler && unauthorizedHandler) {
      unauthorizedHandler(apiError);
    }
    throw apiError;
  }

  return payload;
}
