import { LightningElement, api } from 'lwc';

export default class PatientBanner extends LightningElement {
  @api patient = null;

  get ageDisplay() {
    if (!this.patient || this.patient.age === null || this.patient.age === undefined) {
      return '—';
    }
    return `${this.patient.age} yrs`;
  }

  get genderDisplay() {
    return this.patient?.gender || '—';
  }

  get bloodGroupDisplay() {
    return this.patient?.blood_group || '—';
  }

  get phoneDisplay() {
    return this.patient?.phone || '—';
  }
}
