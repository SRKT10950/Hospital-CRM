import { apiRequest } from './apiClient.js';

export async function fetchPublicBranding() {
  return apiRequest('/settings/branding/', { skipUnauthorizedHandler: true });
}

export function applyBrandingToDocument(branding) {
  if (!branding || typeof document === 'undefined') return;

  if (branding.browser_title) {
    document.title = branding.browser_title;
  }

  const rootStyle = document.documentElement?.style;
  if (rootStyle) {
    if (branding.primary_color) rootStyle.setProperty('--color-brand-600', branding.primary_color);
    if (branding.secondary_color) rootStyle.setProperty('--color-brand-700', branding.secondary_color);
    if (branding.accent_color) rootStyle.setProperty('--color-accent-600', branding.accent_color);
  }

  if (branding.favicon_url) {
    let link = document.querySelector('link[rel="icon"]');
    if (!link) {
      link = document.createElement('link');
      link.rel = 'icon';
      document.head.appendChild(link);
    }
    link.href = branding.favicon_url;
  }
}
