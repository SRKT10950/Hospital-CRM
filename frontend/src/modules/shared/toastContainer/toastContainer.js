import { LightningElement } from 'lwc';
import { subscribeToasts } from '../../../services/toastService.js';

export default class ToastContainer extends LightningElement {
  toasts = [];
  _unsubscribe = null;

  connectedCallback() {
    this._unsubscribe = subscribeToasts((toast) => {
      const enriched = {
        ...toast,
        boxClass: `toast toast--${toast.variant}`,
      };
      this.toasts = [...this.toasts, enriched];
      if (toast.duration > 0) {
        setTimeout(() => this.dismiss(toast.id), toast.duration);
      }
    });
  }

  disconnectedCallback() {
    if (this._unsubscribe) {
      this._unsubscribe();
      this._unsubscribe = null;
    }
  }

  dismiss(id) {
    this.toasts = this.toasts.filter((t) => t.id !== id);
  }

  handleDismiss(event) {
    this.dismiss(event.currentTarget.dataset.id);
  }
}
