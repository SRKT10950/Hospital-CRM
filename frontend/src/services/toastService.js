const listeners = new Set();

export function subscribeToasts(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function showToast({ message, title = '', variant = 'info', duration = 4500 } = {}) {
  if (!message) return;
  const toast = {
    id: `toast-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
    title,
    message,
    variant,
    duration,
  };
  for (const listener of listeners) {
    listener(toast);
  }
}

export function showSuccessToast(message, title = 'Success') {
  showToast({ title, message, variant: 'success' });
}

export function showErrorToast(err, fallback = 'Action failed.') {
  const message = typeof err === 'string' ? err : err?.message || fallback;
  showToast({ title: 'Error', message, variant: 'error', duration: 6000 });
}

export function showInfoToast(message, title = 'Info') {
  showToast({ title, message, variant: 'info' });
}

export function showWarningToast(message, title = 'Warning') {
  showToast({ title, message, variant: 'warning', duration: 5500 });
}
