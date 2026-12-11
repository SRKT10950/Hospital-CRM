import { LightningElement, api } from 'lwc';

export default class EmptyState extends LightningElement {
  @api title = 'Nothing to display';
  @api description = '';
}
