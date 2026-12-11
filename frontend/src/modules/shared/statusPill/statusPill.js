import { LightningElement, api } from 'lwc';

export default class StatusPill extends LightningElement {
  @api label = '';
  @api tone = 'neutral';

  get pillClass() {
    return `pill pill--${this.tone}`;
  }
}
