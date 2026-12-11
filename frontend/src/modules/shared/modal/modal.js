import { LightningElement, api } from 'lwc';

export default class Modal extends LightningElement {
  @api open = false;
  @api title = '';

  handleClose() {
    this.dispatchEvent(new CustomEvent('close'));
  }
}
