import { LightningElement, api, track } from 'lwc';
import { hasPermission } from '../../../services/authService.js';
import {
  getAuthorizedPatientSummary,
  getDoctorDashboard,
  listDoctorAppointments,
  listDoctorFollowUps,
  listDoctorQueue,
} from '../../../services/doctorService.js';
import {
  finalizeEncounter,
  getEncounter,
  startEncounter,
  updateEncounter,
} from '../../../services/opdService.js';

const QUEUE_COLUMNS = [
  { label: 'Token #', fieldName: 'token_number' },
  { label: 'Visit #', fieldName: 'visit_number' },
  { label: 'MRN', fieldName: 'patient_mrn' },
  { label: 'Patient', fieldName: 'patient_name' },
  { label: 'Department', fieldName: 'department_name' },
  { label: 'Status', fieldName: 'status' },
];

const APPT_COLUMNS = [
  { label: 'MRN', fieldName: 'patient_mrn' },
  { label: 'Patient', fieldName: 'patient_name' },
  { label: 'Department', fieldName: 'department_name' },
  { label: 'Scheduled', fieldName: 'scheduled_at' },
  { label: 'Status', fieldName: 'status' },
];

const FU_COLUMNS = [
  { label: 'Visit #', fieldName: 'visit_number' },
  { label: 'MRN', fieldName: 'patient_mrn' },
  { label: 'Patient', fieldName: 'patient_name' },
  { label: 'Follow-Up At', fieldName: 'follow_up_at' },
  { label: 'Plan', fieldName: 'follow_up_plan' },
];

export default class DoctorPage extends LightningElement {
  @api user = null;

  @track activeTab = 'queue';
  @track filterDate = new Date().toISOString().slice(0, 10);
  @track page = 1;
  pageSize = 25;
  @track totalCount = 0;

  @track dashboard = {
    waiting: 0,
    in_consultation: 0,
    completed_today: 0,
    scheduled_appointments: 0,
    follow_ups_due: 0,
  };
  @track rows = [];
  @track isLoading = false;
  @track errorMessage = '';
  @track bannerMessage = '';
  @track bannerTone = 'success';

  @track patientSummary = null;
  @track activeEncounter = null;
  @track selectedVisitId = '';
  @track hasUnsavedChanges = false;
  @track docForm = {
    chief_complaint: '',
    allergies_snapshot: '',
    clinical_notes: '',
    diagnosis_summary: '',
    orders_notes: '',
    follow_up_plan: '',
  };

  connectedCallback() {
    this.refreshAll();
  }

  get canManageOpd() {
    return hasPermission(this.user, 'opd.manage');
  }

  get queueTabClass() {
    return this.activeTab === 'queue' ? 'tab-btn tab-btn--active' : 'tab-btn';
  }

  get apptTabClass() {
    return this.activeTab === 'appointments' ? 'tab-btn tab-btn--active' : 'tab-btn';
  }

  get fuTabClass() {
    return this.activeTab === 'followups' ? 'tab-btn tab-btn--active' : 'tab-btn';
  }

  get activeColumns() {
    if (this.activeTab === 'appointments') return APPT_COLUMNS;
    if (this.activeTab === 'followups') return FU_COLUMNS;
    return QUEUE_COLUMNS;
  }

  get activeActionLabel() {
    return this.activeTab === 'queue' ? 'Open Chart' : 'View Summary';
  }

  get hasRows() {
    return this.rows.length > 0;
  }

  get bannerClass() {
    return this.bannerTone === 'error' ? 'alert alert--error' : 'alert alert--success';
  }

  get isEncounterFinalized() {
    return this.activeEncounter?.status === 'finalized';
  }

  get canEditEncounter() {
    return this.canManageOpd && this.activeEncounter && !this.isEncounterFinalized;
  }

  get encounterStatusLabel() {
    return this.isEncounterFinalized ? 'Finalized' : 'In Progress';
  }

  get encounterStatusTone() {
    return this.isEncounterFinalized ? 'success' : 'warning';
  }

  get isQueueTab() {
    return this.activeTab === 'queue';
  }

  get hasActiveChart() {
    return Boolean(this.patientSummary);
  }

  get queueItems() {
    return (this.rows || []).map((r) => ({
      ...r,
      isSelected: r.id === this.selectedVisitId,
      cardClass: r.id === this.selectedVisitId ? 'queue-item queue-item--active' : 'queue-item',
      waitLabel: `${r.waiting_minutes ?? 0} min`,
      visitTypeLabel: (r.visit_type || 'opd').toUpperCase(),
    }));
  }

  get feeBadgeLabel() {
    if (!this.activeEncounter) return '';
    if (this.activeEncounter.is_free_revisit) {
      return `FREE REVISIT (Policy v${this.activeEncounter.revisit_policy_version || 1} · Waived ${this.activeEncounter.revisit_waiver_amount})`;
    }
    return `Consultation Fee: ${this.activeEncounter.effective_consultation_fee}`;
  }

  get feeBadgeTone() {
    return this.activeEncounter?.is_free_revisit ? 'success' : 'info';
  }

  get hasObservations() {
    return Array.isArray(this.activeEncounter?.observations) && this.activeEncounter.observations.length > 0;
  }

  get hasRecentEncounters() {
    return (
      Array.isArray(this.patientSummary?.recent_encounters) &&
      this.patientSummary.recent_encounters.length > 0
    );
  }

  async refreshAll() {
    this.isLoading = true;
    this.errorMessage = '';
    try {
      const dash = await getDoctorDashboard(this.filterDate);
      this.dashboard = dash.counts || this.dashboard;

      let res;
      if (this.activeTab === 'appointments') {
        res = await listDoctorAppointments({ date: this.filterDate, page: this.page });
      } else if (this.activeTab === 'followups') {
        res = await listDoctorFollowUps({ page: this.page });
      } else {
        res = await listDoctorQueue({ date: this.filterDate, page: this.page });
      }
      this.rows = res.results || [];
      this.totalCount = res.count || 0;
    } catch (err) {
      this.errorMessage = err?.message || 'Failed to load doctor portal.';
    } finally {
      this.isLoading = false;
    }
  }

  showQueueTab() {
    this.activeTab = 'queue';
    this.page = 1;
    this.refreshAll();
  }

  showApptTab() {
    this.activeTab = 'appointments';
    this.page = 1;
    this.refreshAll();
  }

  showFollowUpTab() {
    this.activeTab = 'followups';
    this.page = 1;
    this.refreshAll();
  }

  handleDateChange(event) {
    this.filterDate = event.target.value;
    this.page = 1;
    this.refreshAll();
  }

  handlePageChange(event) {
    this.page = event.detail.page;
    this.refreshAll();
  }

  syncDocForm(enc) {
    this.docForm = {
      chief_complaint: enc?.chief_complaint || '',
      allergies_snapshot: enc?.allergies_snapshot || '',
      clinical_notes: enc?.clinical_notes || '',
      diagnosis_summary: enc?.diagnosis_summary || '',
      orders_notes: enc?.orders_notes || '',
      follow_up_plan: enc?.follow_up_plan || '',
    };
    this.hasUnsavedChanges = false;
  }

  confirmDiscardIfDirty() {
    if (this.hasUnsavedChanges && typeof window !== 'undefined' && typeof window.confirm === 'function') {
      return window.confirm('You have unsaved consultation edits. Discard them and switch?');
    }
    return true;
  }

  async handleQueueSelect(event) {
    const id = event.currentTarget.dataset.id;
    if (id === this.selectedVisitId) return;
    if (!this.confirmDiscardIfDirty()) return;
    const row = this.rows.find((r) => r.id === id);
    if (!row) return;
    await this.openChartForRow(row);
  }

  async handleRowAction(event) {
    const id = event.detail.id;
    if (!this.confirmDiscardIfDirty()) return;
    const row = this.rows.find((r) => r.id === id);
    if (!row) return;
    await this.openChartForRow(row);
  }

  async openChartForRow(row) {
    this.selectedVisitId = row.id;
    this.bannerMessage = '';
    try {
      this.patientSummary = await getAuthorizedPatientSummary(row.patient);
      if (this.activeTab === 'queue' && this.canManageOpd) {
        if (row.encounter_id) {
          this.activeEncounter = await getEncounter(row.encounter_id);
        } else {
          this.activeEncounter = await startEncounter({
            visitId: row.id,
            doctorId: row.assigned_doctor,
          });
        }
        this.syncDocForm(this.activeEncounter);
      } else {
        this.activeEncounter = null;
        this.hasUnsavedChanges = false;
      }
    } catch (err) {
      this.bannerTone = 'error';
      this.bannerMessage = err?.message || 'Unable to open patient chart.';
    }
  }

  backToDashboard() {
    if (!this.confirmDiscardIfDirty()) return;
    this.patientSummary = null;
    this.activeEncounter = null;
    this.selectedVisitId = '';
    this.hasUnsavedChanges = false;
    this.refreshAll();
  }

  handleDocInput(event) {
    this.docForm = { ...this.docForm, [event.target.name]: event.target.value };
    this.hasUnsavedChanges = true;
  }

  async saveEncounterDraft() {
    if (!this.activeEncounter) return;
    try {
      this.activeEncounter = await updateEncounter(this.activeEncounter.id, this.docForm);
      this.syncDocForm(this.activeEncounter);
      this.bannerTone = 'success';
      this.bannerMessage = 'Encounter draft saved.';
    } catch (err) {
      this.bannerTone = 'error';
      this.bannerMessage = err?.message || 'Unable to save draft.';
    }
  }

  async finalizeCurrentEncounter() {
    if (!this.activeEncounter) return;
    try {
      this.activeEncounter = await finalizeEncounter(this.activeEncounter.id);
      this.syncDocForm(this.activeEncounter);
      this.bannerTone = 'success';
      this.bannerMessage = 'Encounter finalized.';
    } catch (err) {
      this.bannerTone = 'error';
      this.bannerMessage = err?.message || 'Unable to finalize encounter.';
    }
  }
}
