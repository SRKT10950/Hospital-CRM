import { LightningElement, api, track } from 'lwc';
import { hasPermission } from '../../../services/authService.js';
import {
  calculateAgeFromDob,
  createPatient,
  listPatients,
  updatePatient,
  validatePatientForm,
} from '../../../services/patientService.js';
import { listSettingsItems } from '../../../services/settingsService.js';
import {
  checkInAppointment,
  createAppointment,
  cancelVisit,
  getQueueSummary,
  listAppointments,
  listQueue,
  walkInCheckIn,
} from '../../../services/receptionService.js';

const GENDER_OPTIONS = [
  { value: '', label: '-- Select Gender --' },
  { value: 'male', label: 'Male' },
  { value: 'female', label: 'Female' },
  { value: 'other', label: 'Other' },
  { value: 'prefer_not_to_say', label: 'Prefer not to say' },
];

const EMPTY_QUICK_PATIENT = {
  legal_name: '',
  gender: '',
  date_of_birth: '',
  age: '',
  phone: '',
};

const QUEUE_COLUMNS = [
  { label: 'Token #', fieldName: 'token_number' },
  { label: 'Visit #', fieldName: 'visit_number' },
  { label: 'MRN', fieldName: 'patient_mrn' },
  { label: 'Patient', fieldName: 'patient_name' },
  { label: 'Department', fieldName: 'department_name' },
  { label: 'Doctor', fieldName: 'doctor_name' },
  { label: 'Status', fieldName: 'status' },
];

const APPT_COLUMNS = [
  { label: 'MRN', fieldName: 'patient_mrn' },
  { label: 'Patient', fieldName: 'patient_name' },
  { label: 'Department', fieldName: 'department_name' },
  { label: 'Doctor', fieldName: 'doctor_name' },
  { label: 'Scheduled', fieldName: 'scheduled_at' },
  { label: 'Status', fieldName: 'status' },
];

export default class ReceptionPage extends LightningElement {
  @api user = null;

  @track activeTab = 'queue';
  @track filterDate = new Date().toISOString().slice(0, 10);
  @track filterDept = '';
  @track filterStatus = '';
  @track page = 1;
  pageSize = 25;
  @track totalCount = 0;

  @track summaryCounts = {
    total: 0,
    checked_in: 0,
    in_consultation: 0,
    completed: 0,
    cancelled: 0,
  };
  @track queueRows = [];
  @track apptRows = [];
  @track departments = [];
  @track doctors = [];

  @track isLoading = false;
  @track errorMessage = '';
  @track bannerMessage = '';
  @track bannerTone = 'success';

  @track createModalOpen = false;
  @track createMode = 'checkin';
  @track patientQuery = '';
  @track patientSearchDone = false;
  @track patientResults = [];
  @track selectedPatient = null;
  @track showQuickRegister = false;
  @track quickPatient = { ...EMPTY_QUICK_PATIENT };
  @track isCreatingPatient = false;
  @track isReactivating = false;
  @track modalForm = {
    department: '',
    doctor: '',
    visit_type: 'opd',
    scheduled_at: '',
    source: 'walk_in',
  };
  @track modalError = '';
  @track isSubmitting = false;

  @track cancelModalOpen = false;
  @track cancelTargetId = null;
  @track cancelReason = '';

  queueColumns = QUEUE_COLUMNS;
  apptColumns = APPT_COLUMNS;

  connectedCallback() {
    this.loadReferenceCatalogs();
    this.refreshAll();
  }

  get canManage() {
    return hasPermission(this.user, 'reception.manage');
  }

  get canRegisterPatient() {
    return hasPermission(this.user, 'patients.create');
  }

  get showSearchPanel() {
    return !this.showQuickRegister;
  }

  get showNoPatientFound() {
    return (
      !this.showQuickRegister &&
      this.patientSearchDone &&
      this.patientQuery.trim().length > 0 &&
      this.patientResults.length === 0 &&
      !this.selectedPatient
    );
  }

  get formattedPatientResults() {
    return (this.patientResults || []).map((p) => ({
      ...p,
      phoneDisplay: p.phone || 'No phone',
      statusLabel: p.is_active ? 'Active' : 'Inactive',
      statusTone: p.is_active ? 'success' : 'warning',
    }));
  }

  get isSelectedPatientInactive() {
    return Boolean(this.selectedPatient && !this.selectedPatient.is_active);
  }

  get quickGenderOptions() {
    return GENDER_OPTIONS.map((opt) => ({
      ...opt,
      selected: opt.value === (this.quickPatient.gender || ''),
    }));
  }

  get quickHasDob() {
    return Boolean(this.quickPatient.date_of_birth);
  }

  get quickAgeRequiredMark() {
    return this.quickHasDob ? '' : '*';
  }

  get isQueueTab() {
    return this.activeTab === 'queue';
  }

  get queueTabClass() {
    return this.isQueueTab ? 'tab-btn tab-btn--active' : 'tab-btn';
  }

  get apptTabClass() {
    return !this.isQueueTab ? 'tab-btn tab-btn--active' : 'tab-btn';
  }

  get hasQueueRows() {
    return this.queueRows.length > 0;
  }

  get hasApptRows() {
    return this.apptRows.length > 0;
  }

  get queueActionLabel() {
    return this.canManage ? 'Cancel' : '';
  }

  get apptActionLabel() {
    return this.canManage ? 'Check In' : '';
  }

  get bannerClass() {
    return this.bannerTone === 'error' ? 'alert alert--error' : 'alert alert--success';
  }

  get departmentOptions() {
    return this.departments.map((d) => ({
      value: d.id,
      label: d.name,
      selected: d.id === this.filterDept,
    }));
  }

  get statusFilterOptions() {
    const opts = this.isQueueTab
      ? [
          { value: 'checked_in', label: 'Checked In' },
          { value: 'in_consultation', label: 'In Consultation' },
          { value: 'completed', label: 'Completed' },
          { value: 'cancelled', label: 'Cancelled' },
        ]
      : [
          { value: 'scheduled', label: 'Scheduled' },
          { value: 'checked_in', label: 'Checked In' },
          { value: 'cancelled', label: 'Cancelled' },
        ];
    return opts.map((o) => ({ ...o, selected: o.value === this.filterStatus }));
  }

  get isAppointmentMode() {
    return this.createMode === 'appointment';
  }

  get createModalTitle() {
    return this.isAppointmentMode ? 'Book Appointment' : 'Walk-In Check-In';
  }

  get submitModalLabel() {
    return this.isAppointmentMode ? 'Save Appointment' : 'Check In & Assign Token';
  }

  get hasPatientResults() {
    return this.patientResults.length > 0;
  }

  get modalDeptOptions() {
    return this.departments.map((d) => ({
      value: d.id,
      label: d.name,
      selected: d.id === this.modalForm.department,
    }));
  }

  get modalDoctorOptions() {
    return this.doctors
      .filter((doc) => !this.modalForm.department || doc.department === this.modalForm.department)
      .map((doc) => ({
        value: doc.id,
        label: doc.full_name,
        selected: doc.id === this.modalForm.doctor,
      }));
  }

  get sourceOptions() {
    return [
      { value: 'walk_in', label: 'Walk-In' },
      { value: 'phone', label: 'Phone' },
      { value: 'online', label: 'Online' },
      { value: 'referral', label: 'Referral' },
    ].map((o) => ({ ...o, selected: o.value === this.modalForm.source }));
  }

  get visitTypeOptions() {
    return [
      { value: 'opd', label: 'OPD' },
      { value: 'follow_up', label: 'Follow-Up' },
      { value: 'emergency', label: 'Emergency' },
    ].map((o) => ({ ...o, selected: o.value === this.modalForm.visit_type }));
  }

  async loadReferenceCatalogs() {
    try {
      const [deptRes, docRes] = await Promise.all([
        listSettingsItems('/settings/departments/?is_active=true', { page: 1, pageSize: 100 }),
        listSettingsItems('/settings/doctors/?is_active=true', { page: 1, pageSize: 100 }),
      ]);
      this.departments = deptRes.results || [];
      this.doctors = docRes.results || [];
    } catch {
      this.departments = [];
      this.doctors = [];
    }
  }

  async refreshAll() {
    this.isLoading = true;
    this.errorMessage = '';
    try {
      const summary = await getQueueSummary({
        date: this.filterDate,
        departmentId: this.filterDept,
      });
      this.summaryCounts = summary.counts || this.summaryCounts;

      if (this.isQueueTab) {
        const q = await listQueue({
          date: this.filterDate,
          departmentId: this.filterDept,
          status: this.filterStatus,
          page: this.page,
          pageSize: this.pageSize,
        });
        this.queueRows = q.results || [];
        this.totalCount = q.count || 0;
      } else {
        const a = await listAppointments({
          date: this.filterDate,
          departmentId: this.filterDept,
          status: this.filterStatus,
          page: this.page,
        });
        this.apptRows = a.results || [];
        this.totalCount = a.count || 0;
      }
    } catch (err) {
      this.errorMessage = err?.message || 'Failed to load reception queue.';
    } finally {
      this.isLoading = false;
    }
  }

  showQueueTab() {
    this.activeTab = 'queue';
    this.filterStatus = '';
    this.page = 1;
    this.refreshAll();
  }

  showApptTab() {
    this.activeTab = 'appointments';
    this.filterStatus = '';
    this.page = 1;
    this.refreshAll();
  }

  handleDateChange(event) {
    this.filterDate = event.target.value;
    this.page = 1;
    this.refreshAll();
  }

  handleDeptFilterChange(event) {
    this.filterDept = event.target.value;
    this.page = 1;
    this.refreshAll();
  }

  handleStatusFilterChange(event) {
    this.filterStatus = event.target.value;
    this.page = 1;
    this.refreshAll();
  }

  handlePageChange(event) {
    this.page = event.detail.page;
    this.refreshAll();
  }

  openCheckInModal() {
    this.resetCreateModal('checkin');
  }

  openAppointmentModal() {
    this.resetCreateModal('appointment');
  }

  resetCreateModal(mode) {
    this.createMode = mode;
    this.patientQuery = '';
    this.patientSearchDone = false;
    this.patientResults = [];
    this.selectedPatient = null;
    this.showQuickRegister = false;
    this.quickPatient = { ...EMPTY_QUICK_PATIENT };
    this.modalForm = {
      department: '',
      doctor: '',
      visit_type: 'opd',
      scheduled_at: '',
      source: 'walk_in',
    };
    this.modalError = '';
    this.createModalOpen = true;
  }

  closeCreateModal() {
    this.createModalOpen = false;
  }

  async handlePatientSearch(event) {
    const query = (event.detail.value || '').trim();
    this.patientQuery = query;
    this.patientSearchDone = false;
    if (!query) {
      this.patientResults = [];
      return;
    }
    try {
      const res = await listPatients({ search: query, isActive: '', page: 1, pageSize: 10 });
      this.patientResults = res.results || [];
      this.patientSearchDone = true;
    } catch {
      this.patientResults = [];
      this.patientSearchDone = true;
    }
  }

  selectPatient(event) {
    const id = event.currentTarget.dataset.id;
    this.selectedPatient = this.patientResults.find((p) => p.id === id) || null;
    this.patientResults = [];
    this.patientSearchDone = false;
    this.modalError = '';
  }

  toggleQuickRegister() {
    this.showQuickRegister = !this.showQuickRegister;
    this.modalError = '';
  }

  openQuickRegisterFromQuery() {
    this.quickPatient = {
      ...EMPTY_QUICK_PATIENT,
      legal_name: this.patientQuery.trim(),
    };
    this.showQuickRegister = true;
    this.modalError = '';
  }

  handleQuickPatientInput(event) {
    const field = event.target.name;
    const value = event.target.value;
    const next = { ...this.quickPatient, [field]: value };
    if (field === 'date_of_birth') {
      next.age = value ? calculateAgeFromDob(value) : '';
    }
    this.quickPatient = next;
    this.modalError = '';
  }

  async handleCreateQuickPatient() {
    const errors = validatePatientForm(this.quickPatient);
    if (errors.length > 0) {
      this.modalError = errors.join(' ');
      return;
    }
    this.isCreatingPatient = true;
    this.modalError = '';
    try {
      const created = await createPatient({
        legal_name: this.quickPatient.legal_name.trim(),
        gender: this.quickPatient.gender || '',
        date_of_birth: this.quickPatient.date_of_birth || null,
        age:
          this.quickPatient.age !== '' && this.quickPatient.age !== null
            ? Number(this.quickPatient.age)
            : null,
        phone: this.quickPatient.phone || '',
      });
      this.selectedPatient = created;
      this.showQuickRegister = false;
      this.quickPatient = { ...EMPTY_QUICK_PATIENT };
      this.patientResults = [];
      this.patientSearchDone = false;
    } catch (err) {
      this.modalError = err?.message || 'Unable to register patient.';
    } finally {
      this.isCreatingPatient = false;
    }
  }

  async handleReactivateSelectedPatient() {
    if (!this.selectedPatient) return;
    this.isReactivating = true;
    this.modalError = '';
    try {
      this.selectedPatient = await updatePatient(this.selectedPatient.id, { is_active: true });
    } catch (err) {
      this.modalError = err?.message || 'Unable to reactivate patient.';
    } finally {
      this.isReactivating = false;
    }
  }

  handleFormField(event) {
    const name = event.target.name;
    this.modalForm = { ...this.modalForm, [name]: event.target.value };
    if (name === 'department') {
      this.modalForm = { ...this.modalForm, department: event.target.value, doctor: '' };
    }
    this.modalError = '';
  }

  async submitCreateModal() {
    if (!this.selectedPatient) {
      this.modalError = 'Please search and select a patient.';
      return;
    }
    if (!this.modalForm.department) {
      this.modalError = 'Please select a department.';
      return;
    }
    if (this.isAppointmentMode && !this.modalForm.scheduled_at) {
      this.modalError = 'Please select a scheduled date and time.';
      return;
    }

    this.isSubmitting = true;
    this.modalError = '';
    try {
      if (this.isAppointmentMode) {
        await createAppointment({
          patient: this.selectedPatient.id,
          department: this.modalForm.department,
          doctor: this.modalForm.doctor || null,
          scheduled_at: new Date(this.modalForm.scheduled_at).toISOString(),
          source: this.modalForm.source,
        });
        this.bannerMessage = `Appointment booked for ${this.selectedPatient.legal_name}.`;
      } else {
        const visit = await walkInCheckIn({
          patient: this.selectedPatient.id,
          department: this.modalForm.department,
          assigned_doctor: this.modalForm.doctor || null,
          visit_type: this.modalForm.visit_type,
        });
        this.bannerMessage = `Checked in ${this.selectedPatient.legal_name} — Token #${visit.token_number}.`;
      }
      this.bannerTone = 'success';
      this.createModalOpen = false;
      this.refreshAll();
    } catch (err) {
      this.modalError = err?.message || 'Unable to complete request.';
    } finally {
      this.isSubmitting = false;
    }
  }

  async handleAppointmentAction(event) {
    const id = event.detail.id;
    try {
      const visit = await checkInAppointment(id, { visit_type: 'opd' });
      this.bannerTone = 'success';
      this.bannerMessage = `Appointment checked in — Token #${visit.token_number}.`;
      this.refreshAll();
    } catch (err) {
      this.bannerTone = 'error';
      this.bannerMessage = err?.message || 'Unable to check in appointment.';
    }
  }

  handleCancelVisitPrompt(event) {
    this.cancelTargetId = event.detail.id;
    this.cancelReason = '';
    this.cancelModalOpen = true;
  }

  closeCancelModal() {
    this.cancelModalOpen = false;
    this.cancelTargetId = null;
  }

  handleCancelReasonInput(event) {
    this.cancelReason = event.target.value;
  }

  async confirmCancel() {
    if (!this.cancelReason.trim()) {
      this.bannerTone = 'error';
      this.bannerMessage = 'Cancellation reason is required.';
      return;
    }
    try {
      await cancelVisit(this.cancelTargetId, this.cancelReason.trim());
      this.bannerTone = 'success';
      this.bannerMessage = 'Visit cancelled.';
      this.cancelModalOpen = false;
      this.refreshAll();
    } catch (err) {
      this.bannerTone = 'error';
      this.bannerMessage = err?.message || 'Unable to cancel visit.';
    }
  }
}
