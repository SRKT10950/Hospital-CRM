import { apiRequest } from './apiClient.js';

export function getPublicBookingOptions() {
  return apiRequest('/reception/public-booking/options/', { skipUnauthorizedHandler: true });
}

export function getPublicBookingChallenge() {
  return apiRequest('/reception/public-booking/challenge/', { skipUnauthorizedHandler: true });
}

export function bookPublicAppointment(payload) {
  return apiRequest('/reception/public-booking/appointments/', {
    method: 'POST',
    body: payload,
    skipUnauthorizedHandler: true,
  });
}

export function requestPublicAppointment(payload) {
  return apiRequest('/reception/public-booking/requests/', {
    method: 'POST',
    body: payload,
    skipUnauthorizedHandler: true,
  });
}
