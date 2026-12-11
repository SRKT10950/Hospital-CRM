import { createElement } from 'lwc';
import AppRoot from 'app/root';

const app = createElement('app-root', { is: AppRoot });
const container = document.getElementById('main');
if (container) {
  container.appendChild(app);
}

if ('serviceWorker' in navigator && location.protocol !== 'file:') {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/service-worker.js').catch(() => {
      // App remains usable when service workers are unavailable.
    });
  });
}
