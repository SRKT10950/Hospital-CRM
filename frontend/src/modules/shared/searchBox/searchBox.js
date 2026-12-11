import { LightningElement, api } from 'lwc';

export default class SearchBox extends LightningElement {
  @api value = '';
  @api placeholder = 'Search...';
  @api label = 'Search';

  _debounceTimer = null;

  disconnectedCallback() {
    if (this._debounceTimer) {
      clearTimeout(this._debounceTimer);
      this._debounceTimer = null;
    }
  }

  handleInput(event) {
    this.value = event.target.value;
    const currentVal = this.value;
    this.dispatchEvent(new CustomEvent('change', { detail: { value: currentVal } }));
    if (this._debounceTimer) {
      clearTimeout(this._debounceTimer);
    }
    this._debounceTimer = setTimeout(() => {
      this.dispatchEvent(new CustomEvent('search', { detail: { value: currentVal } }));
    }, 250);
  }

  handleSubmit(event) {
    event.preventDefault();
    if (this._debounceTimer) {
      clearTimeout(this._debounceTimer);
      this._debounceTimer = null;
    }
    this.dispatchEvent(new CustomEvent('search', { detail: { value: this.value } }));
  }
}
