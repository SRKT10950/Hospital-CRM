import { LightningElement, api } from 'lwc';

export default class Modal extends LightningElement {
  @api open = false;
  @api title = '';

  _boundKeyDown = (event) => {
    if (this.open && event.key === 'Escape') {
      event.preventDefault();
      this.handleClose();
    }
  };

  connectedCallback() {
    if (typeof document !== 'undefined') {
      document.addEventListener('keydown', this._boundKeyDown);
    }
  }

  disconnectedCallback() {
    if (typeof document !== 'undefined') {
      document.removeEventListener('keydown', this._boundKeyDown);
    }
  }

  handleClose() {
    this.dispatchEvent(new CustomEvent('close'));
  }
}
