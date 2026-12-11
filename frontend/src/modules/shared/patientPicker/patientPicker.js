import { LightningElement, api } from 'lwc';
import { searchPatients } from '../../../services/invoiceService.js';

export default class PatientPicker extends LightningElement {
  @api label = 'Patient';
  @api placeholder = 'Search patient by name or MRN...';

  searchText = '';
  results = [];
  isOpen = false;
  selectedId = '';
  _debounceTimer = null;

  @api
  reset() {
    this.searchText = '';
    this.results = [];
    this.isOpen = false;
    this.selectedId = '';
  }

  get showDropdown() {
    return this.isOpen && this.results.length > 0;
  }

  get hasSelection() {
    return Boolean(this.selectedId);
  }

  handleInput(event) {
    const query = event.target.value;
    this.searchText = query;
    this.selectedId = '';

    if (this._debounceTimer) {
      clearTimeout(this._debounceTimer);
    }

    if (!query.trim()) {
      this.results = [];
      this.isOpen = false;
      this.dispatchEvent(
        new CustomEvent('select', { detail: { patientId: '', patient: null, label: '' } })
      );
      return;
    }

    this._debounceTimer = setTimeout(async () => {
      try {
        const res = await searchPatients(query.trim());
        this.results = res?.results || [];
        this.isOpen = this.results.length > 0;
      } catch {
        this.results = [];
        this.isOpen = false;
      }
    }, 180);
  }

  handleSelectItem(event) {
    const id = event.currentTarget.dataset.id;
    const patient = this.results.find((p) => p.id === id) || null;
    if (!patient) return;

    const label = `${patient.legal_name} (${patient.mrn})`;
    this.selectedId = patient.id;
    this.searchText = label;
    this.isOpen = false;
    this.results = [];

    this.dispatchEvent(
      new CustomEvent('select', {
        detail: {
          patientId: patient.id,
          patient,
          label,
        },
      })
    );
  }

  handleClear() {
    this.reset();
    this.dispatchEvent(
      new CustomEvent('select', { detail: { patientId: '', patient: null, label: '' } })
    );
  }
}
