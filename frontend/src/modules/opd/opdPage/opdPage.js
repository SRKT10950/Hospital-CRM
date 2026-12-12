import { LightningElement, api, track } from 'lwc';
import { hasPermission } from '../../../services/authService.js';
import { listSettingsItems } from '../../../services/settingsService.js';
import { startLiveSync } from '../../../services/liveSyncService.js';
import {
  OBSERVATION_CODES,
  addObservation,
  amendEncounter,
  finalizeEncounter,
  getEncounter,
  listOpdQueue,
  startEncounter,
  updateEncounter,
} from '../../../services/opdService.js';

const QUEUE_COLUMNS = [
  { label: 'Token #', fieldName: 'token_number' },
  { label: 'Visit #', fieldName: 'visit_number' },
  { label: 'MRN', fieldName: 'patient_mrn' },
  { label: 'Patient', fieldName: 'patient_name' },
  { label: 'Department', fieldName: 'department_name' },
  { label: 'Doctor', fieldName: 'doctor_name' },
  { label: 'Visit Status', fieldName: 'status' },
  { label: 'Encounter', fieldName: 'encounterStatusLabel' },
];

export default class OpdPage extends LightningElement {
  @api user = null;

  @track filterDate = new Date().toISOString().slice(0, 10);
  @track filterDept = '';
  @track page = 1;
  pageSize = 25;
  @track totalCount = 0;

  @track queue = [];
  @track departments = [];
  @track isLoading = false;
  @track errorMessage = '';
  @track bannerMessage = '';
  @track bannerTone = 'success';

  @track selectedEncounter = null;
  @track docForm = {
    chief_complaint: '',
    clinical_notes: '',
    diagnosis_summary: '',
    follow_up_at: '',
    follow_up_plan: '',
  };
  @track isSavingDoc = false;

  @track obsForm = {
    code: OBSERVATION_CODES[0].value,
    value: '',
    unit: OBSERVATION_CODES[0].unit,
  };

  @track finalizeModalOpen = false;
  @track amendModalOpen = false;
  @track amendForm = {
    amendment_reason: '',
    content: '',
    diagnosis_summary: '',
  };

  queueColumns = QUEUE_COLUMNS;
  _stopLiveSync = null;
  _liveSyncInFlight = false;

  connectedCallback() {
    this.loadDepartments();
    this.loadQueue();
    this._stopLiveSync = startLiveSync(() => this.syncLiveQueue(), { domains: ['reception', 'opd'] });
  }

  disconnectedCallback() {
    this._stopLiveSync?.();
    this._stopLiveSync = null;
  }

  get canManage() {
    return hasPermission(this.user, 'opd.manage');
  }

  get hasQueue() {
    return this.queue.length > 0;
  }

  get queueRows() {
    const statusMap = {
      in_progress: 'In Progress',
      referred_to_ipd: 'Referred to IPD',
      finalized: 'Finalized',
    };
    return this.queue.map((item) => ({
      ...item,
      encounterStatusLabel: statusMap[item.encounter_status] || item.encounter_status || 'Not Started',
    }));
  }

  get queueActionLabel() {
    return this.canManage ? 'Open' : 'View';
  }

  get departmentOptions() {
    return this.departments.map((d) => ({
      value: d.id,
      label: d.name,
      selected: d.id === this.filterDept,
    }));
  }

  get bannerClass() {
    return this.bannerTone === 'error' ? 'alert alert--error' : 'alert alert--success';
  }

  get isFinalized() {
    return this.selectedEncounter?.status === 'finalized';
  }

  get canEditDraft() {
    return this.canManage && !this.isFinalized;
  }

  get canFinalize() {
    return this.canManage && !this.isFinalized;
  }

  get canAmend() {
    return this.canManage && this.isFinalized;
  }

  get encounterStatusLabel() {
    const status = this.selectedEncounter?.status;
    if (status === 'finalized') return 'Finalized';
    if (status === 'referred_to_ipd') return 'Referred to IPD';
    return 'In Progress';
  }

  get encounterStatusTone() {
    const status = this.selectedEncounter?.status;
    if (status === 'finalized') return 'success';
    if (status === 'referred_to_ipd') return 'info';
    return 'warning';
  }

  get patientBannerData() {
    if (!this.selectedEncounter) return null;
    return {
      legal_name: this.selectedEncounter.patient_name,
      mrn: this.selectedEncounter.patient_mrn,
      age: this.selectedEncounter.patient_age,
      gender: this.selectedEncounter.patient_gender,
      blood_group: this.selectedEncounter.patient_blood_group,
      phone: this.selectedEncounter.patient_phone,
    };
  }

  get observationOptions() {
    return OBSERVATION_CODES.map((o) => ({
      ...o,
      selected: o.value === this.obsForm.code,
    }));
  }

  get hasObservations() {
    return Array.isArray(this.selectedEncounter?.observations) && this.selectedEncounter.observations.length > 0;
  }

  get hasNoteVersions() {
    return Array.isArray(this.selectedEncounter?.note_versions) && this.selectedEncounter.note_versions.length > 0;
  }

  async loadDepartments() {
    try {
      const res = await listSettingsItems('/settings/departments/?is_active=true', { page: 1, pageSize: 100 });
      this.departments = res.results || [];
    } catch {
      this.departments = [];
    }
  }

  async loadQueue(quiet = false) {
    if (!quiet) {
      this.isLoading = true;
      this.errorMessage = '';
    }
    try {
      const data = await listOpdQueue({
        date: this.filterDate,
        departmentId: this.filterDept,
        page: this.page,
      });
      this.queue = data.results || [];
      this.totalCount = data.count || 0;
    } catch (err) {
      if (!quiet) this.errorMessage = err?.message || 'Failed to load OPD queue.';
    } finally {
      if (!quiet) this.isLoading = false;
    }
  }

  async syncLiveQueue() {
    if (this.selectedEncounter || this.isLoading || this._liveSyncInFlight) return;
    this._liveSyncInFlight = true;
    try {
      await this.loadQueue(true);
    } finally {
      this._liveSyncInFlight = false;
    }
  }

  handleDateChange(event) {
    this.filterDate = event.target.value;
    this.page = 1;
    this.loadQueue();
  }

  handleDeptChange(event) {
    this.filterDept = event.target.value;
    this.page = 1;
    this.loadQueue();
  }

  handlePageChange(event) {
    this.page = event.detail.page;
    this.loadQueue();
  }

  syncDocForm(enc) {
    this.docForm = {
      chief_complaint: enc.chief_complaint || '',
      clinical_notes: enc.clinical_notes || '',
      diagnosis_summary: enc.diagnosis_summary || '',
      follow_up_at: enc.follow_up_at ? enc.follow_up_at.slice(0, 16) : '',
      follow_up_plan: enc.follow_up_plan || '',
    };
  }

  async handleOpenVisit(event) {
    const visitId = event.detail.id;
    const row = this.queue.find((q) => q.id === visitId);
    if (!row) return;

    this.bannerMessage = '';
    try {
      let enc;
      if (row.encounter_id) {
        enc = await getEncounter(row.encounter_id);
      } else {
        enc = await startEncounter({ visitId: row.id, doctorId: row.assigned_doctor });
      }
      this.selectedEncounter = enc;
      this.syncDocForm(enc);
    } catch (err) {
      this.bannerTone = 'error';
      this.bannerMessage = err?.message || 'Unable to open encounter.';
    }
  }

  backToQueue() {
    this.selectedEncounter = null;
    this.loadQueue();
  }

  handleDocInput(event) {
    const name = event.target.name;
    this.docForm = { ...this.docForm, [name]: event.target.value };
  }

  async saveDraft() {
    if (!this.selectedEncounter) return;
    this.isSavingDoc = true;
    try {
      const payload = {
        ...this.docForm,
        follow_up_at: this.docForm.follow_up_at ? new Date(this.docForm.follow_up_at).toISOString() : null,
      };
      this.selectedEncounter = await updateEncounter(this.selectedEncounter.id, payload);
      this.syncDocForm(this.selectedEncounter);
      this.bannerTone = 'success';
      this.bannerMessage = 'Encounter draft saved.';
    } catch (err) {
      this.bannerTone = 'error';
      this.bannerMessage = err?.message || 'Unable to save draft.';
    } finally {
      this.isSavingDoc = false;
    }
  }

  handleObsInput(event) {
    const name = event.target.name;
    const value = event.target.value;
    if (name === 'code') {
      const found = OBSERVATION_CODES.find((o) => o.value === value);
      this.obsForm = { ...this.obsForm, code: value, unit: found?.unit || '' };
    } else {
      this.obsForm = { ...this.obsForm, [name]: value };
    }
  }

  async handleAddObservation() {
    if (!this.selectedEncounter || !this.obsForm.value) return;
    try {
      await addObservation(this.selectedEncounter.id, {
        code: this.obsForm.code,
        value: this.obsForm.value,
        unit: this.obsForm.unit,
      });
      this.obsForm = { ...this.obsForm, value: '' };
      this.selectedEncounter = await getEncounter(this.selectedEncounter.id);
      this.bannerTone = 'success';
      this.bannerMessage = 'Observation recorded.';
    } catch (err) {
      this.bannerTone = 'error';
      this.bannerMessage = err?.message || 'Unable to record observation.';
    }
  }

  openFinalizeConfirm() {
    this.finalizeModalOpen = true;
  }

  closeFinalizeConfirm() {
    this.finalizeModalOpen = false;
  }

  async confirmFinalize() {
    if (!this.selectedEncounter) return;
    try {
      this.selectedEncounter = await finalizeEncounter(this.selectedEncounter.id);
      this.syncDocForm(this.selectedEncounter);
      this.finalizeModalOpen = false;
      this.bannerTone = 'success';
      this.bannerMessage = 'OPD encounter finalized.';
    } catch (err) {
      this.finalizeModalOpen = false;
      this.bannerTone = 'error';
      this.bannerMessage = err?.message || 'Unable to finalize encounter.';
    }
  }

  openAmendModal() {
    this.amendForm = {
      amendment_reason: '',
      content: this.selectedEncounter?.clinical_notes || '',
      diagnosis_summary: this.selectedEncounter?.diagnosis_summary || '',
    };
    this.amendModalOpen = true;
  }

  closeAmendModal() {
    this.amendModalOpen = false;
  }

  handleAmendInput(event) {
    this.amendForm = { ...this.amendForm, [event.target.name]: event.target.value };
  }

  async submitAmendment() {
    if (!this.selectedEncounter) return;
    if (!this.amendForm.amendment_reason.trim() || !this.amendForm.content.trim()) {
      this.bannerTone = 'error';
      this.bannerMessage = 'Amendment reason and updated notes are required.';
      return;
    }
    try {
      await amendEncounter(this.selectedEncounter.id, this.amendForm);
      this.amendModalOpen = false;
      this.selectedEncounter = await getEncounter(this.selectedEncounter.id);
      this.syncDocForm(this.selectedEncounter);
      this.bannerTone = 'success';
      this.bannerMessage = 'Amendment recorded as new version.';
    } catch (err) {
      this.bannerTone = 'error';
      this.bannerMessage = err?.message || 'Unable to record amendment.';
    }
  }
}
