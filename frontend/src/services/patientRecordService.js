import { apiRequest } from './apiClient.js';

export function buildTimelineQuery({
  sections = [],
  dateFrom = '',
  dateTo = '',
  page = 1,
  pageSize = 20,
  purpose = 'care_delivery',
} = {}) {
  const params = new URLSearchParams();
  if (sections && sections.length > 0) {
    params.set('sections', sections.join(','));
  }
  if (dateFrom) params.set('date_from', dateFrom);
  if (dateTo) params.set('date_to', dateTo);
  params.set('page', String(page));
  params.set('page_size', String(pageSize));
  if (purpose) params.set('purpose', purpose);
  return params.toString();
}

export async function getPatientTimeline(patientId, options = {}) {
  const query = buildTimelineQuery(options);
  return apiRequest(`/patients/${encodeURIComponent(patientId)}/timeline/?${query}`);
}

export async function listPatientDocuments(patientId, { documentType = '', page = 1 } = {}) {
  const params = new URLSearchParams();
  if (documentType) params.set('document_type', documentType);
  params.set('page', String(page));
  return apiRequest(`/patients/${encodeURIComponent(patientId)}/documents/?${params.toString()}`);
}

export async function uploadPatientDocument(patientId, formData) {
  return apiRequest(`/patients/${encodeURIComponent(patientId)}/documents/`, {
    method: 'POST',
    body: formData,
  });
}
