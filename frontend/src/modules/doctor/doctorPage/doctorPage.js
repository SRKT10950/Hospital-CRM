import { LightningElement, api, track } from 'lwc';
import { hasPermission } from '../../../services/authService.js';
import { referPatientForIpd } from '../../../services/ipdService.js';
import { startLiveSync } from '../../../services/liveSyncService.js';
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
  @track historyModalOpen = false;
  @track ipdReferralModalOpen = false;
  @track ipdReferralReason = '';
  @track isReferring = false;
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

  _stopLiveSync = null;
  _liveSyncInFlight = false;

  connectedCallback() {
    this.refreshAll();
    this._stopLiveSync = startLiveSync(() => this.syncLiveWorkspace(), { domains: ['reception', 'opd'] });
  }

  disconnectedCallback() {
    this._stopLiveSync?.();
    this._stopLiveSync = null;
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

  get canReferIpd() {
    return this.canManageOpd && this.isQueueTab && this.activeEncounter && !this.isEncounterFinalized;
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
      ariaCurrent: r.id === this.selectedVisitId ? 'true' : 'false',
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
    return this.chartVitals.length > 0;
  }

  get chartVitals() {
    const currentVitals = this.activeEncounter?.observations;
    if (Array.isArray(currentVitals) && currentVitals.length > 0) return currentVitals;
    const priorVitals = (this.patientSummary?.recent_encounters || []).find(
      (encounter) => Array.isArray(encounter.observations) && encounter.observations.length > 0,
    );
    return priorVitals?.observations || [];
  }

  get vitalsSourceLabel() {
    if (this.activeEncounter?.observations?.length) return 'Recorded for this visit';
    const priorEncounter = (this.patientSummary?.recent_encounters || []).find(
      (encounter) => Array.isArray(encounter.observations) && encounter.observations.length > 0,
    );
    return priorEncounter ? `Most recent readings from ${priorEncounter.visit_date}` : 'No previous readings';
  }

  get consultingLayoutClass() {
    return this.isQueueTab ? 'consulting-layout' : 'consulting-layout consulting-layout--solo';
  }

  get patientDetailGridClass() {
    return this.activeEncounter ? 'doc-grid doc-grid--with-form' : 'doc-grid doc-grid--chart-only';
  }

  get hasRecentEncounters() {
    return (
      Array.isArray(this.patientSummary?.recent_encounters) &&
      this.patientSummary.recent_encounters.length > 0
    );
  }

  openHistoryModal() {
    this.historyModalOpen = true;
  }

  closeHistoryModal() {
    this.historyModalOpen = false;
  }

  openIpdReferral() {
    this.ipdReferralReason = this.docForm.diagnosis_summary || '';
    this.ipdReferralModalOpen = true;
  }

  closeIpdReferral() {
    if (this.isReferring) return;
    this.ipdReferralModalOpen = false;
  }

  handleIpdReferralInput(event) {
    this.ipdReferralReason = event.target.value;
  }

  async submitIpdReferral() {
    const reason = this.ipdReferralReason.trim();
    if (!reason) {
      this.bannerTone = 'error';
      this.bannerMessage = 'Enter a reason for the IPD referral.';
      return;
    }
    const visit = this.rows.find((row) => row.id === this.selectedVisitId);
    if (!this.patientSummary?.patient?.id || !this.selectedVisitId) return;

    this.isReferring = true;
    try {
      const referral = await referPatientForIpd({
        patient: this.patientSummary.patient.id,
        admitting_doctor: this.activeEncounter?.doctor || visit?.assigned_doctor || null,
        source_visit: this.activeEncounter?.visit || this.selectedVisitId,
        admission_source: 'opd',
        reason_for_admission: reason,
        notes: [this.docForm.diagnosis_summary, this.docForm.clinical_notes]
          .filter(Boolean)
          .join('\n\n'),
      });
      this.ipdReferralModalOpen = false;
      this.bannerTone = 'success';
      this.bannerMessage = `IPD referral ${referral.admission_number} created.`;
    } catch (err) {
      this.bannerTone = 'error';
      this.bannerMessage = err?.message || 'Unable to create the IPD referral.';
    } finally {
      this.isReferring = false;
    }
  }

  async refreshAll({ quiet = false } = {}) {
    if (!quiet) {
      this.isLoading = true;
      this.errorMessage = '';
    }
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
      if (!quiet) this.errorMessage = err?.message || 'Failed to load doctor portal.';
    } finally {
      if (!quiet) this.isLoading = false;
    }
  }

  async syncLiveWorkspace() {
    if (this.isLoading || this._liveSyncInFlight) return;
    this._liveSyncInFlight = true;
    try {
      await this.refreshAll({ quiet: true });
    } finally {
      this._liveSyncInFlight = false;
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
    this.historyModalOpen = false;
    this.ipdReferralModalOpen = false;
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
      this.bannerMessage = 'Visit finalized. Select the next patient from the queue.';
      this.patientSummary = null;
      this.historyModalOpen = false;
      this.ipdReferralModalOpen = false;
      this.activeEncounter = null;
      this.selectedVisitId = '';
      this.hasUnsavedChanges = false;
      await this.refreshAll();
    } catch (err) {
      this.bannerTone = 'error';
      this.bannerMessage = err?.message || 'Unable to finalize encounter.';
    }
  }
}
