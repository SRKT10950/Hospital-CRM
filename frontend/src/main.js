import { createElement } from 'lwc';
import AppRoot from 'app/root';

const app = createElement('app-root', { is: AppRoot });
const container = document.getElementById('main');
if (container) {
  container.appendChild(app);
}
