import { LightningElement, api, track } from 'lwc';
import { hasPermission } from '../../../services/authService.js';
import { listPaymentMethods } from '../../../services/billingService.js';
import {
  calculateAgeFromDob,
  createPatient,
  listPatients,
  updatePatient,
  validatePatientForm,
} from '../../../services/patientService.js';
import {
  applyAppointmentDiscount,
  cancelAppointment,
  checkInAppointment,
  createAppointment,
  getQueueSummary,
  listAppointments,
  listPublicAppointmentRequests,
  markAppointmentPayment,
  recordAppointmentVitals,
  reviewPublicAppointmentRequest,
  walkInCheckIn,
} from '../../../services/receptionService.js';
import { listSettingsItems } from '../../../services/settingsService.js';
import { showErrorToast, showSuccessToast } from '../../../services/toastService.js';
import { startLiveSync } from '../../../services/liveSyncService.js';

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

const EMPTY_VITALS = {
  bp_systolic: '',
  bp_diastolic: '',
  heart_rate: '',
  temperature_c: '',
  spo2: '',
  respiratory_rate: '',
  weight_kg: '',
  height_cm: '',
};

const STATUS_TONE_MAP = {
  scheduled: 'info',
  checked_in: 'warning',
  in_consultation: 'warning',
  completed: 'success',
  cancelled: 'neutral',
  no_show: 'neutral',
};

const STATUS_LABEL_MAP = {
  scheduled: 'Scheduled',
  checked_in: 'Checked In',
  in_consultation: 'In Consultation',
  completed: 'Completed',
  cancelled: 'Cancelled',
  no_show: 'No Show',
};

export default class ReceptionPage extends LightningElement {
  @api user = null;

  @track filterDate = new Date().toISOString().slice(0, 10);
  @track filterDept = '';
  @track filterStatus = '';
  @track viewAll = false;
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
  @track apptRows = [];
  @track departments = [];
  @track doctors = [];
  @track paymentMethods = [];
  @track publicRequests = [];
  @track requestsError = '';
  @track reviewingRequestId = '';
  @track showPublicRequests = false;

  @track isLoading = false;
  @track errorMessage = '';

  @track createModalOpen = false;
  @track createMode = 'appointment';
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

  @track vitalsModalOpen = false;
  @track vitalsTargetAppt = null;
  @track vitalsForm = { ...EMPTY_VITALS };
  @track isSavingVitals = false;

  @track paymentModalOpen = false;
  @track paymentTargetAppt = null;
  @track paymentIdempotencyKey = '';
  @track paymentForm = {
    payment_method: '',
    amount: '',
    discount_amount: '',
    discount_note: '',
    external_reference: '',
    notes: '',
  };
  @track isSavingPayment = false;

  @track discountModalOpen = false;
  @track discountTargetAppt = null;
  @track discountForm = {
    amount: '',
    note: '',
  };
  @track isSavingDiscount = false;

  @track cancelModalOpen = false;
  @track cancelTargetId = null;
  @track cancelReason = '';

  @track openActionMenuId = null;

  _stopLiveSync = null;
  _liveSyncInFlight = false;

  connectedCallback() {
    this.loadReferenceCatalogs();
    this.refreshAll();
    this._stopLiveSync = startLiveSync(() => this.syncLiveBoard(), {
      domains: ['reception', 'opd', 'billing', 'invoices', 'patients'],
    });
  }

  disconnectedCallback() {
    this._stopLiveSync?.();
    this._stopLiveSync = null;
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

  get hasApptRows() {
    return this.apptRows.length > 0;
  }

  get pendingPublicRequestCount() { return this.publicRequests.length; }

  get hasPublicRequests() { return this.publicRequests.length > 0; }

  get formattedPublicRequests() {
    return this.publicRequests.map((row) => ({
      ...row,
      requestedTime: row.scheduled_at ? new Date(row.scheduled_at).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' }) : '—',
    }));
  }

  get formattedApptRows() {
    return (this.apptRows || []).map((row) => {
      const effectiveStatus = row.visit_status === 'in_consultation' ? 'in_consultation' : row.status;
      const balanceNum = Number(row.invoice_balance_due || 0);
      const isOpen = row.status === 'scheduled' || row.status === 'checked_in';
      const isVisitDone = row.visit_status === 'completed' || row.visit_status === 'cancelled';
      const scheduledLabel = row.scheduled_at
        ? new Date(row.scheduled_at).toLocaleString([], {
            dateStyle: 'short',
            timeStyle: 'short',
          })
        : '—';

      const canCheckIn = row.status === 'scheduled';
      const canRecordVitals = isOpen && !isVisitDone;
      const canMarkPayment = Boolean(row.invoice_id && balanceNum > 0 && row.invoice_status !== 'voided');
      const canApplyDiscount = Boolean(row.invoice_id && balanceNum > 0 && row.invoice_status !== 'voided');
      const canCancel = row.status === 'scheduled';

      return {
        ...row,
        tokenDisplay: row.token_number ? `Token #${row.token_number}` : 'Unassigned',
        scheduledDisplay: scheduledLabel,
        doctorDisplay: row.doctor_name || 'Any Available',
        statusLabel: STATUS_LABEL_MAP[effectiveStatus] || effectiveStatus,
        statusTone: STATUS_TONE_MAP[effectiveStatus] || 'neutral',
        invoiceDisplay: row.invoice_number || 'Pending',
        balanceDisplay: row.invoice_id
          ? balanceNum > 0
            ? `Due: ₹${row.invoice_balance_due}`
            : 'Paid'
          : 'No invoice',
        canCheckIn,
        canRecordVitals,
        canMarkPayment,
        canApplyDiscount,
        canCancel,
        hasAnyAction: canCheckIn || canRecordVitals || canMarkPayment || canApplyDiscount || canCancel,
        isActionMenuOpen: this.openActionMenuId === row.id,
      };
    });
  }

  get departmentOptions() {
    return this.departments.map((d) => ({
      value: d.id,
      label: d.name,
      selected: d.id === this.filterDept,
    }));
  }

  get statusFilterOptions() {
    const opts = this.viewAll
      ? [
          { value: 'scheduled', label: 'Scheduled' },
          { value: 'checked_in', label: 'Checked In' },
          { value: 'completed', label: 'Completed' },
          { value: 'cancelled', label: 'Cancelled' },
          { value: 'no_show', label: 'No Show' },
        ]
      : [
          { value: 'scheduled', label: 'Scheduled' },
          { value: 'checked_in', label: 'Checked In' },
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

  get paymentMethodOptions() {
    return (this.paymentMethods || []).map((pm) => ({
      value: pm.id,
      label: pm.name,
      selected: pm.id === this.paymentForm.payment_method,
    }));
  }

  get hasPaymentDiscount() {
    const disc = Number(this.paymentForm.discount_amount || 0);
    return Number.isFinite(disc) && disc > 0;
  }

  get paymentDiscountFormatted() {
    const disc = Number(this.paymentForm.discount_amount || 0);
    return Number.isFinite(disc) && disc > 0 ? disc.toFixed(2) : '0.00';
  }

  get paymentNetPayableFormatted() {
    const balance = Number(this.paymentTargetAppt?.invoice_balance_due || 0);
    const disc = Number(this.paymentForm.discount_amount || 0);
    const net = Math.max(0, balance - (Number.isFinite(disc) && disc > 0 ? disc : 0));
    return net.toFixed(2);
  }

  get paymentDiscountNoteMark() {
    return this.hasPaymentDiscount ? '*' : '';
  }

  get paymentMethodMark() {
    return Number(this.paymentForm.amount || 0) > 0 ? '*' : '';
  }

  get paymentAmountMark() {
    return this.hasPaymentDiscount ? '' : '*';
  }

  get paymentSubmitLabel() {
    const amt = Number(this.paymentForm.amount || 0);
    if (this.hasPaymentDiscount && amt <= 0) {
      return 'Apply Full Discount';
    }
    return this.hasPaymentDiscount ? 'Apply Discount & Pay' : 'Record Payment';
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
      const [deptRes, docRes, pmRes] = await Promise.all([
        listSettingsItems('/settings/departments/?is_active=true', { page: 1, pageSize: 100 }),
        listSettingsItems('/settings/doctors/?is_active=true', { page: 1, pageSize: 100 }),
        listPaymentMethods().catch(() => ({ results: [] })),
      ]);
      this.departments = deptRes.results || [];
      this.doctors = docRes.results || [];
      this.paymentMethods = (pmRes.results || []).filter((pm) => pm.is_active !== false);
    } catch {
      this.departments = [];
      this.doctors = [];
      this.paymentMethods = [];
    }
  }

  async refreshAll({ quiet = false } = {}) {
    if (!quiet) {
      this.isLoading = true;
      this.errorMessage = '';
    }
    try {
      if (this.canManage) this.refreshPublicRequests();
      const [summary, a] = await Promise.all([
        getQueueSummary({
          date: this.filterDate,
          departmentId: this.filterDept,
        }),
        listAppointments({
          date: this.filterDate,
          departmentId: this.filterDept,
          status: this.filterStatus,
          viewAll: this.viewAll,
          page: this.page,
        }),
      ]);
      this.summaryCounts = summary.counts || this.summaryCounts;
      this.apptRows = a.results || [];
      this.totalCount = a.count || 0;
    } catch (err) {
      if (!quiet) {
        this.errorMessage = err?.message || 'Failed to load appointments.';
        showErrorToast(err, 'Failed to load appointments.');
      }
    } finally {
      if (!quiet) this.isLoading = false;
    }
  }

  async refreshPublicRequests() {
    try {
      const result = await listPublicAppointmentRequests();
      this.publicRequests = result.results || [];
      this.requestsError = '';
    } catch (err) {
      this.requestsError = err?.message || 'Could not load new patient requests.';
    }
  }

  togglePublicRequests() { this.showPublicRequests = !this.showPublicRequests; }

  async reviewPublicRequest(event) {
    const requestId = event.currentTarget.dataset.id;
    const action = event.currentTarget.dataset.action;
    this.reviewingRequestId = requestId;
    try {
      const result = await reviewPublicAppointmentRequest(requestId, action);
      showSuccessToast(result.message || 'Request updated.');
      await Promise.all([this.refreshPublicRequests(), this.refreshAll({ quiet: true })]);
    } catch (err) {
      showErrorToast(err, 'Could not review request.');
    } finally {
      this.reviewingRequestId = '';
    }
  }

  async syncLiveBoard() {
    const modalOpen = this.createModalOpen || this.vitalsModalOpen || this.paymentModalOpen ||
      this.discountModalOpen || this.cancelModalOpen;
    const saving = this.isSubmitting || this.isSavingVitals || this.isSavingPayment || this.isSavingDiscount;
    if (this.isLoading || this._liveSyncInFlight || modalOpen || saving) return;
    this._liveSyncInFlight = true;
    try {
      await this.refreshAll({ quiet: true });
    } finally {
      this._liveSyncInFlight = false;
    }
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

  handleViewAllToggle(event) {
    this.viewAll = Boolean(event.target.checked);
    this.filterStatus = '';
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
    const nowLocal = new Date();
    nowLocal.setMinutes(nowLocal.getMinutes() - nowLocal.getTimezoneOffset());
    this.modalForm = {
      department: '',
      doctor: '',
      visit_type: 'opd',
      scheduled_at: mode === 'appointment' ? nowLocal.toISOString().slice(0, 16) : '',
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
      showSuccessToast(`Patient ${created.mrn} registered and selected.`);
    } catch (err) {
      this.modalError = err?.message || 'Unable to register patient.';
      showErrorToast(err, 'Unable to register patient.');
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
      showSuccessToast('Patient reactivated.');
    } catch (err) {
      this.modalError = err?.message || 'Unable to reactivate patient.';
      showErrorToast(err, 'Unable to reactivate patient.');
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
        const created = await createAppointment({
          patient: this.selectedPatient.id,
          department: this.modalForm.department,
          doctor: this.modalForm.doctor || null,
          scheduled_at: new Date(this.modalForm.scheduled_at).toISOString(),
          source: this.modalForm.source,
        });
        const invNote = created.invoice_number ? ` Invoice ${created.invoice_number} generated.` : '';
        showSuccessToast(`Appointment booked for ${this.selectedPatient.legal_name}.${invNote}`);
      } else {
        const visit = await walkInCheckIn({
          patient: this.selectedPatient.id,
          department: this.modalForm.department,
          assigned_doctor: this.modalForm.doctor || null,
          visit_type: this.modalForm.visit_type,
        });
        showSuccessToast(`Checked in ${this.selectedPatient.legal_name} — Token #${visit.token_number}.`);
      }
      this.createModalOpen = false;
      this.refreshAll();
    } catch (err) {
      this.modalError = err?.message || 'Unable to complete request.';
      showErrorToast(err, 'Unable to complete request.');
    } finally {
      this.isSubmitting = false;
    }
  }

  toggleActionMenu(event) {
    event.stopPropagation();
    const id = event.currentTarget.dataset.id;
    this.openActionMenuId = this.openActionMenuId === id ? null : id;
  }

  closeActionMenu() {
    if (this.openActionMenuId !== null) {
      this.openActionMenuId = null;
    }
  }

  async handleCheckInClick(event) {
    event.stopPropagation();
    const id = event.currentTarget.dataset.id;
    this.openActionMenuId = null;
    try {
      const visit = await checkInAppointment(id, { visit_type: 'opd' });
      showSuccessToast(`Appointment checked in — Token #${visit.token_number}.`);
      this.refreshAll();
    } catch (err) {
      showErrorToast(err, 'Unable to check in appointment.');
    }
  }

  openVitalsModal(event) {
    event.stopPropagation();
    const id = event.currentTarget.dataset.id;
    this.openActionMenuId = null;
    this.vitalsTargetAppt = this.formattedApptRows.find((r) => r.id === id) || null;
    this.vitalsForm = { ...EMPTY_VITALS };
    this.vitalsModalOpen = true;
  }

  closeVitalsModal() {
    this.vitalsModalOpen = false;
    this.vitalsTargetAppt = null;
  }

  handleVitalsInput(event) {
    const field = event.target.name;
    this.vitalsForm = { ...this.vitalsForm, [field]: event.target.value };
  }

  async submitVitalsModal() {
    if (!this.vitalsTargetAppt) return;
    const payload = {};
    for (const [k, v] of Object.entries(this.vitalsForm)) {
      if (v !== '' && v !== null && v !== undefined) {
        payload[k] = Number(v);
      }
    }
    if (Object.keys(payload).length === 0) {
      showErrorToast('Enter at least one vital sign value.');
      return;
    }
    this.isSavingVitals = true;
    try {
      await recordAppointmentVitals(this.vitalsTargetAppt.id, payload);
      showSuccessToast(`Vitals recorded for ${this.vitalsTargetAppt.patient_name}.`);
      this.closeVitalsModal();
      this.refreshAll();
    } catch (err) {
      showErrorToast(err, 'Unable to record vitals.');
    } finally {
      this.isSavingVitals = false;
    }
  }

  openPaymentModal(event) {
    event.stopPropagation();
    const id = event.currentTarget.dataset.id;
    this.openActionMenuId = null;
    const target = this.formattedApptRows.find((r) => r.id === id) || null;
    this.paymentTargetAppt = target;
    this.paymentIdempotencyKey = target
      ? `rec-pay-${target.invoice_id}-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`
      : '';
    this.paymentForm = {
      payment_method: this.paymentMethods[0]?.id || '',
      amount: target ? target.invoice_balance_due : '',
      discount_amount: '',
      discount_note: '',
      external_reference: '',
      notes: '',
    };
    this.paymentModalOpen = true;
  }

  closePaymentModal() {
    this.paymentModalOpen = false;
    this.paymentTargetAppt = null;
    this.paymentIdempotencyKey = '';
  }

  handlePaymentInput(event) {
    const field = event.target.name;
    const value = event.target.value;
    const next = { ...this.paymentForm, [field]: value };
    if (field === 'discount_amount' && this.paymentTargetAppt) {
      const balance = Number(this.paymentTargetAppt.invoice_balance_due || 0);
      const disc = Number(value || 0);
      const validDisc = Number.isFinite(disc) && disc > 0 ? disc : 0;
      next.amount = Math.max(0, balance - validDisc).toFixed(2);
    }
    this.paymentForm = next;
  }

  async submitPaymentModal() {
    if (!this.paymentTargetAppt || this.isSavingPayment) return;
    const balanceNum = Number(this.paymentTargetAppt.invoice_balance_due || 0);
    const discountNum = Number(this.paymentForm.discount_amount || 0);
    const hasDiscount = Number.isFinite(discountNum) && discountNum > 0;
    const discountNote = (this.paymentForm.discount_note || '').trim();
    const amountNum = Number(this.paymentForm.amount || 0);

    if (discountNum < 0) {
      showErrorToast('Discount amount cannot be negative.');
      return;
    }
    if (hasDiscount) {
      if (discountNum > balanceNum) {
        showErrorToast(`Discount cannot exceed balance due (₹${balanceNum.toFixed(2)}).`);
        return;
      }
      if (!discountNote) {
        showErrorToast('Please enter a reason / note for the discount.');
        return;
      }
    }

    const remainingAfterDiscount = Math.max(0, balanceNum - (hasDiscount ? discountNum : 0));
    if (amountNum < 0 || (!hasDiscount && amountNum <= 0)) {
      showErrorToast('Enter a valid payment amount greater than zero.');
      return;
    }
    if (amountNum > remainingAfterDiscount + 0.001) {
      showErrorToast(`Payment amount cannot exceed payable balance (₹${remainingAfterDiscount.toFixed(2)}).`);
      return;
    }
    if (amountNum > 0 && !this.paymentForm.payment_method) {
      showErrorToast('Please select a payment method.');
      return;
    }

    this.isSavingPayment = true;
    try {
      await markAppointmentPayment(this.paymentTargetAppt.id, {
        discount_amount: hasDiscount ? discountNum.toFixed(2) : '0.00',
        discount_note: hasDiscount ? discountNote : '',
        payment_method: amountNum > 0 ? this.paymentForm.payment_method : null,
        amount: amountNum.toFixed(2),
        external_reference: this.paymentForm.external_reference || '',
        notes: this.paymentForm.notes || '',
        idempotency_key: this.paymentIdempotencyKey,
      });
      const msg = hasDiscount
        ? amountNum > 0
          ? `Discount of ₹${discountNum.toFixed(2)} applied and payment of ₹${amountNum.toFixed(2)} recorded for ${this.paymentTargetAppt.invoice_number}.`
          : `Full discount of ₹${discountNum.toFixed(2)} applied to ${this.paymentTargetAppt.invoice_number}.`
        : `Payment of ₹${amountNum.toFixed(2)} recorded for ${this.paymentTargetAppt.invoice_number}.`;
      showSuccessToast(msg);
      this.closePaymentModal();
      this.refreshAll();
    } catch (err) {
      showErrorToast(err, 'Unable to record payment.');
    } finally {
      this.isSavingPayment = false;
    }
  }

  openDiscountModal(event) {
    event.stopPropagation();
    const id = event.currentTarget.dataset.id;
    this.openActionMenuId = null;
    this.discountTargetAppt = this.formattedApptRows.find((r) => r.id === id) || null;
    this.discountForm = { amount: '', note: '' };
    this.discountModalOpen = true;
  }

  closeDiscountModal() {
    this.discountModalOpen = false;
    this.discountTargetAppt = null;
  }

  handleDiscountInput(event) {
    const field = event.target.name;
    this.discountForm = { ...this.discountForm, [field]: event.target.value };
  }

  async submitDiscountModal() {
    if (!this.discountTargetAppt) return;
    const amountNum = Number(this.discountForm.amount);
    const note = (this.discountForm.note || '').trim();
    const balanceNum = Number(this.discountTargetAppt.invoice_balance_due || 0);
    if (!Number.isFinite(amountNum) || amountNum <= 0) {
      showErrorToast('Enter a valid discount amount greater than zero.');
      return;
    }
    if (amountNum > balanceNum) {
      showErrorToast(`Discount cannot exceed balance due (₹${balanceNum.toFixed(2)}).`);
      return;
    }
    if (!note) {
      showErrorToast('Please enter a reason / note for the discount.');
      return;
    }
    this.isSavingDiscount = true;
    try {
      await applyAppointmentDiscount(this.discountTargetAppt.id, {
        amount: amountNum.toFixed(2),
        note,
      });
      showSuccessToast(`Discount of ₹${amountNum.toFixed(2)} applied to ${this.discountTargetAppt.invoice_number}.`);
      this.closeDiscountModal();
      this.refreshAll();
    } catch (err) {
      showErrorToast(err, 'Unable to apply discount.');
    } finally {
      this.isSavingDiscount = false;
    }
  }

  openCancelApptModal(event) {
    event.stopPropagation();
    this.cancelTargetId = event.currentTarget.dataset.id;
    this.openActionMenuId = null;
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
      showErrorToast('Cancellation reason is required.');
      return;
    }
    try {
      await cancelAppointment(this.cancelTargetId, this.cancelReason.trim());
      showSuccessToast('Appointment cancelled.');
      this.cancelModalOpen = false;
      this.refreshAll();
    } catch (err) {
      showErrorToast(err, 'Unable to cancel appointment.');
    }
  }
}
