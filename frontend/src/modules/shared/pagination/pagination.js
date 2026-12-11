import { LightningElement, api } from 'lwc';

export default class Pagination extends LightningElement {
  @api page = 1;
  @api pageSize = 25;
  @api totalCount = 0;

  get totalPages() {
    if (!this.totalCount || this.totalCount <= 0) {
      return 1;
    }
    return Math.max(1, Math.ceil(this.totalCount / this.pageSize));
  }

  get isFirstPage() {
    return this.page <= 1;
  }

  get isLastPage() {
    return this.page >= this.totalPages;
  }

  get summaryText() {
    return `${this.totalCount} total`;
  }

  handlePrev() {
    if (!this.isFirstPage) {
      this.dispatchEvent(new CustomEvent('pagechange', { detail: { page: this.page - 1 } }));
    }
  }

  handleNext() {
    if (!this.isLastPage) {
      this.dispatchEvent(new CustomEvent('pagechange', { detail: { page: this.page + 1 } }));
    }
  }
}
