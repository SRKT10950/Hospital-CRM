const DEFAULT_API_BASE =
  typeof __CRM_API_BASE_URL__ !== 'undefined'
    ? __CRM_API_BASE_URL__
    : 'http://localhost:8000/api/v1';

const RECONNECT_BASE_MS = 1000;
const RECONNECT_MAX_MS = 30000;

function getEventsUrl() {
  if (typeof window === 'undefined') return null;

  const configuredBase = new URL(DEFAULT_API_BASE, window.location.origin);
  const socketProtocol = configuredBase.protocol === 'https:' ? 'wss:' : 'ws:';
  const eventsBase = configuredBase.pathname.replace(/\/api\/v1\/?$/, '').replace(/\/$/, '');
  return `${socketProtocol}//${configuredBase.host}${eventsBase}/ws/events/`;
}

/** Subscribe to server-pushed change notifications. The callback should fetch only the
 * current view's data; it is never called on a timer. Reconnects trigger one catch-up read.
 */
export function startLiveSync(callback, { domains = null } = {}) {
  if (typeof window === 'undefined' || typeof callback !== 'function' || !('WebSocket' in window)) {
    return () => {};
  }

  let socket = null;
  let reconnectTimer = null;
  let notifyTimer = null;
  let reconnectDelay = RECONNECT_BASE_MS;
  let stopped = false;
  let hasConnected = false;
  const pendingDomains = new Set();
  let pendingReconnect = false;

  const notify = (event) => {
    if (event?.type === 'reconnected') pendingReconnect = true;
    else pendingDomains.add(event?.domain || 'system');
    if (notifyTimer !== null) window.clearTimeout(notifyTimer);
    notifyTimer = window.setTimeout(() => {
      notifyTimer = null;
      const domainsToNotify = [...pendingDomains];
      const didReconnect = pendingReconnect;
      pendingDomains.clear();
      pendingReconnect = false;
      if (
        !didReconnect &&
        Array.isArray(domains) &&
        !domainsToNotify.includes('system') &&
        !domains.some((domain) => domainsToNotify.includes(domain))
      ) return;
      callback({
        type: didReconnect ? 'reconnected' : 'data.changed',
        domains: domainsToNotify,
      });
    }, 180);
  };

  const connect = () => {
    if (stopped || document.visibilityState === 'hidden') return;
    socket = new WebSocket(getEventsUrl());

    socket.addEventListener('open', () => {
      const isReconnect = hasConnected;
      hasConnected = true;
      reconnectDelay = RECONNECT_BASE_MS;
      if (isReconnect) notify({ type: 'reconnected' });
    });

    socket.addEventListener('message', (event) => {
      try {
        notify(JSON.parse(event.data));
      } catch {
        // Ignore malformed events and keep the connection alive.
      }
    });

    socket.addEventListener('close', scheduleReconnect, { once: true });
    socket.addEventListener('error', () => socket?.close(), { once: true });
  };

  const scheduleReconnect = () => {
    if (stopped || document.visibilityState === 'hidden' || reconnectTimer !== null) return;
    const delay = reconnectDelay;
    reconnectDelay = Math.min(reconnectDelay * 2, RECONNECT_MAX_MS);
    reconnectTimer = window.setTimeout(() => {
      reconnectTimer = null;
      connect();
    }, delay);
  };

  const onVisibilityChange = () => {
    if (document.visibilityState === 'hidden') {
      if (reconnectTimer !== null) window.clearTimeout(reconnectTimer);
      reconnectTimer = null;
      socket?.close();
      socket = null;
    } else if (!socket || socket.readyState === WebSocket.CLOSED) {
      if (reconnectTimer !== null) window.clearTimeout(reconnectTimer);
      reconnectTimer = null;
      connect();
    }
  };

  document.addEventListener('visibilitychange', onVisibilityChange);
  connect();

  return () => {
    stopped = true;
    document.removeEventListener('visibilitychange', onVisibilityChange);
    if (reconnectTimer !== null) window.clearTimeout(reconnectTimer);
    if (notifyTimer !== null) window.clearTimeout(notifyTimer);
    socket?.close();
    socket = null;
  };
}
