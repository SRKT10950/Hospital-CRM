import { LightningElement, api } from 'lwc';

export default class DataTable extends LightningElement {
  @api columns = [];
  @api rows = [];
  @api keyField = 'id';
  @api actionLabel = '';

  get hasAction() {
    return Boolean(this.actionLabel);
  }

  get formattedRows() {
    const cols = this.columns || [];
    return (this.rows || []).map((row, idx) => {
      const key = row[this.keyField] ?? `row-${idx}`;
      const cells = cols.map((col) => {
        const raw = row[col.fieldName];
        return {
          key: `${key}-${col.fieldName}`,
          value: raw === null || raw === undefined || raw === '' ? '—' : String(raw),
        };
      });
      return { key, cells };
    });
  }

  handleRowAction(event) {
    const id = event.currentTarget.dataset.id;
    this.dispatchEvent(new CustomEvent('rowaction', { detail: { id } }));
  }
}
