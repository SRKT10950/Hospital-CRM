import { matchRoute } from './routes.js';

const listeners = new Set();

export function getCurrentPath() {
  if (typeof window === 'undefined') {
    return '/';
  }
  return window.location.pathname || '/';
}

export function navigate(path) {
  if (typeof window === 'undefined') {
    return;
  }
  const target = path || '/';
  if (window.location.pathname !== target) {
    window.history.pushState({}, '', target);
  }
  const route = matchRoute(target);
  for (const listener of listeners) {
    listener(target, route);
  }
}

export function subscribeRouteChange(listener) {
  listeners.add(listener);
  const onPopState = () => {
    const current = getCurrentPath();
    listener(current, matchRoute(current));
  };
  if (typeof window !== 'undefined') {
    window.addEventListener('popstate', onPopState);
  }
  return () => {
    listeners.delete(listener);
    if (typeof window !== 'undefined') {
      window.removeEventListener('popstate', onPopState);
    }
  };
}
