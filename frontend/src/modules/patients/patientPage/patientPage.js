import { LightningElement, api, track } from 'lwc';
import { hasPermission } from '../../../services/authService.js';
import {
  calculateAgeFromDob,
  createPatient,
  deactivatePatient,
  getPatient,
  getPatientDuplicates,
  listPatients,
  mergePatients,
  updatePatient,
  validatePatientForm,
} from '../../../services/patientService.js';

const GENDER_OPTIONS = [
  { value: '', label: '-- Select Gender --' },
  { value: 'male', label: 'Male' },
  { value: 'female', label: 'Female' },
  { value: 'other', label: 'Other' },
  { value: 'prefer_not_to_say', label: 'Prefer not to say' },
];

const BLOOD_GROUP_OPTIONS = [
  { value: '', label: '-- Select Blood Group --' },
  { value: 'A+', label: 'A+' },
  { value: 'A-', label: 'A-' },
  { value: 'B+', label: 'B+' },
  { value: 'B-', label: 'B-' },
  { value: 'AB+', label: 'AB+' },
  { value: 'AB-', label: 'AB-' },
  { value: 'O+', label: 'O+' },
  { value: 'O-', label: 'O-' },
];

const EMPTY_FORM = {
  mrn: '',
  legal_name: '',
  preferred_name: '',
  date_of_birth: '',
  age: '',
  gender: '',
  blood_group: '',
  phone: '',
  email: '',
  address_line: '',
  city: '',
  state: '',
  password: '',
  last_visit_date: '',
};

const COLUMNS = [
  { label: 'MRN', fieldName: 'mrn' },
  { label: 'Legal Name', fieldName: 'legal_name' },
  { label: 'Age', fieldName: 'age' },
  { label: 'Gender', fieldName: 'genderLabel' },
  { label: 'Blood Group', fieldName: 'bloodGroupLabel' },
  { label: 'Phone', fieldName: 'phone' },
  { label: 'Last Visit', fieldName: 'lastVisitDisplay' },
  { label: 'Status', fieldName: 'statusLabel' },
];

export default class PatientPage extends LightningElement {
  @api user = null;

  @track patients = [];
  @track totalCount = 0;
  @track page = 1;
  pageSize = 25;
  @track searchTerm = '';
  @track activeFilter = 'true';

  @track isLoading = false;
  @track errorMessage = '';
  @track bannerMessage = '';
  @track bannerTone = 'success';

  @track formModalOpen = false;
  @track editingPatientId = null;
  @track form = { ...EMPTY_FORM };
  @track formError = '';
  @track isSaving = false;

  @track detailModalOpen = false;
  @track selectedPatient = null;
  @track duplicatesLoading = false;
  @track duplicatesChecked = false;
  @track duplicateCandidates = [];
  @track mergeTargetId = null;
  @track mergeReason = '';
  @track isMerging = false;

  columns = COLUMNS;

  connectedCallback() {
    this.loadPatients();
  }

  get canCreate() {
    return hasPermission(this.user, 'patients.create');
  }

  get canUpdate() {
    return hasPermission(this.user, 'patients.update');
  }

  get canMerge() {
    return hasPermission(this.user, 'patients.merge');
  }

  get hasPatients() {
    return this.patients.length > 0;
  }

  get tableRows() {
    const genderMap = Object.fromEntries(GENDER_OPTIONS.filter((o) => o.value).map((o) => [o.value, o.label]));
    return this.patients.map((p) => ({
      ...p,
      genderLabel: genderMap[p.gender] || '—',
      bloodGroupLabel: p.blood_group || '—',
      lastVisitDisplay: p.last_visit_date || 'No visits yet',
      statusLabel: p.is_active ? 'Active' : 'Inactive',
    }));
  }

  get formMrnDisplay() {
    return this.editingPatientId && this.form.mrn ? this.form.mrn : 'Auto-generated on save';
  }

  get genderOptions() {
    return GENDER_OPTIONS.map((opt) => ({
      ...opt,
      selected: opt.value === (this.form.gender || ''),
    }));
  }

  get bloodGroupOptions() {
    return BLOOD_GROUP_OPTIONS.map((opt) => ({
      ...opt,
      selected: opt.value === (this.form.blood_group || ''),
    }));
  }

  get hasDob() {
    return Boolean(this.form.date_of_birth);
  }

  get isAgeRequired() {
    return !this.hasDob;
  }

  get ageHint() {
    return this.hasDob
      ? 'Auto-calculated from Date of Birth.'
      : 'Required when Date of Birth is empty.';
  }

  get bannerClass() {
    return this.bannerTone === 'error' ? 'alert alert--error' : 'alert alert--success';
  }

  get formModalTitle() {
    return this.editingPatientId ? 'Update Patient Master' : 'Register New Patient';
  }

  get saveButtonLabel() {
    return this.editingPatientId ? 'Update Patient' : 'Register Patient';
  }

  get passwordPlaceholder() {
    return this.editingPatientId
      ? 'Leave blank to keep current password'
      : 'Minimum 8 characters (optional)';
  }

  get formLastVisitDisplay() {
    return this.form.last_visit_date || 'Auto-updated on first OPD/IPD visit';
  }

  get selectedStatusLabel() {
    return this.selectedPatient?.is_active ? 'Active' : 'Inactive';
  }

  get selectedStatusTone() {
    return this.selectedPatient?.is_active ? 'success' : 'neutral';
  }

  get selectedPreferredName() {
    return this.selectedPatient?.preferred_name || '—';
  }

  get selectedDob() {
    return this.selectedPatient?.date_of_birth || '—';
  }

  get selectedAge() {
    return this.selectedPatient?.age !== null && this.selectedPatient?.age !== undefined
      ? `${this.selectedPatient.age} yrs`
      : '—';
  }

  get selectedGender() {
    const opt = GENDER_OPTIONS.find((o) => o.value === this.selectedPatient?.gender);
    return opt && opt.value ? opt.label : '—';
  }

  get selectedBloodGroup() {
    return this.selectedPatient?.blood_group || '—';
  }

  get selectedPhone() {
    return this.selectedPatient?.phone || '—';
  }

  get selectedEmail() {
    return this.selectedPatient?.email || '—';
  }

  get selectedLastVisit() {
    return this.selectedPatient?.last_visit_date || 'No visits recorded';
  }

  get selectedPasswordStatus() {
    return this.selectedPatient?.has_portal_password ? 'Configured (hashed)' : 'Not set';
  }

  get selectedCityState() {
    const parts = [this.selectedPatient?.city, this.selectedPatient?.state].filter(Boolean);
    return parts.length ? parts.join(', ') : '—';
  }

  get selectedAddress() {
    return this.selectedPatient?.address_line || '—';
  }

  get canEditSelected() {
    return this.canUpdate && this.selectedPatient && !this.selectedPatient.merged_into;
  }

  get canDeactivateSelected() {
    return this.canUpdate && this.selectedPatient?.is_active;
  }

  get hasDuplicates() {
    return this.duplicateCandidates.length > 0;
  }

  async loadPatients() {
    this.isLoading = true;
    this.errorMessage = '';
    try {
      const data = await listPatients({
        search: this.searchTerm,
        isActive: this.activeFilter,
        page: this.page,
        pageSize: this.pageSize,
      });
      this.patients = data.results || [];
      this.totalCount = data.count || 0;
    } catch (err) {
      this.errorMessage = err?.message || 'Failed to load patients.';
    } finally {
      this.isLoading = false;
    }
  }

  handleSearch(event) {
    this.searchTerm = event.detail.value || '';
    this.page = 1;
    this.loadPatients();
  }

  handleStatusFilterChange(event) {
    this.activeFilter = event.target.value;
    this.page = 1;
    this.loadPatients();
  }

  handlePageChange(event) {
    this.page = event.detail.page;
    this.loadPatients();
  }

  openCreateModal() {
    this.editingPatientId = null;
    this.form = { ...EMPTY_FORM };
    this.formError = '';
    this.formModalOpen = true;
  }

  openEditFromDetail() {
    if (!this.selectedPatient) return;
    this.editingPatientId = this.selectedPatient.id;
    this.form = {
      mrn: this.selectedPatient.mrn || '',
      legal_name: this.selectedPatient.legal_name || '',
      preferred_name: this.selectedPatient.preferred_name || '',
      date_of_birth: this.selectedPatient.date_of_birth || '',
      age:
        this.selectedPatient.age !== null && this.selectedPatient.age !== undefined
          ? String(this.selectedPatient.age)
          : '',
      gender: this.selectedPatient.gender || '',
      blood_group: this.selectedPatient.blood_group || '',
      phone: this.selectedPatient.phone || '',
      email: this.selectedPatient.email || '',
      address_line: this.selectedPatient.address_line || '',
      city: this.selectedPatient.city || '',
      state: this.selectedPatient.state || '',
      password: '',
      last_visit_date: this.selectedPatient.last_visit_date || '',
    };
    this.formError = '';
    this.detailModalOpen = false;
    this.formModalOpen = true;
  }

  closeFormModal() {
    this.formModalOpen = false;
  }

  handleFieldInput(event) {
    const field = event.target.name;
    const value = event.target.value;
    const nextForm = { ...this.form, [field]: value };
    if (field === 'date_of_birth') {
      nextForm.age = value ? calculateAgeFromDob(value) : '';
    }
    this.form = nextForm;
    this.formError = '';
  }

  async handleFormSubmit(event) {
    if (event) event.preventDefault();
    const validationErrors = validatePatientForm(this.form);
    if (validationErrors.length > 0) {
      this.formError = validationErrors.join(' ');
      return;
    }

    const { last_visit_date: _ignored, mrn: _ignoredMrn, ...rest } = this.form;
    const payload = {
      ...rest,
      date_of_birth: this.form.date_of_birth || null,
      age: this.form.age !== '' && this.form.age !== null ? Number(this.form.age) : null,
    };
    if (!payload.password) {
      delete payload.password;
    }

    this.isSaving = true;
    this.formError = '';
    try {
      if (this.editingPatientId) {
        await updatePatient(this.editingPatientId, payload);
        this.bannerMessage = 'Patient record updated.';
      } else {
        await createPatient(payload);
        this.bannerMessage = 'Patient registered.';
      }
      this.bannerTone = 'success';
      this.formModalOpen = false;
      this.loadPatients();
    } catch (err) {
      this.formError = err?.message || 'Unable to save patient.';
    } finally {
      this.isSaving = false;
    }
  }

  async handleViewPatient(event) {
    const id = event.detail.id;
    this.duplicateCandidates = [];
    this.duplicatesChecked = false;
    this.mergeTargetId = null;
    this.mergeReason = '';
    try {
      this.selectedPatient = await getPatient(id);
      this.detailModalOpen = true;
    } catch (err) {
      this.bannerTone = 'error';
      this.bannerMessage = err?.message || 'Unable to load patient details.';
    }
  }

  closeDetailModal() {
    this.detailModalOpen = false;
    this.selectedPatient = null;
  }

  async handleDeactivate() {
    if (!this.selectedPatient) return;
    try {
      this.selectedPatient = await deactivatePatient(this.selectedPatient.id);
      this.bannerTone = 'success';
      this.bannerMessage = `Patient ${this.selectedPatient.mrn} deactivated.`;
      this.loadPatients();
    } catch (err) {
      this.bannerTone = 'error';
      this.bannerMessage = err?.message || 'Unable to deactivate patient.';
    }
  }

  async handleCheckDuplicates() {
    if (!this.selectedPatient) return;
    this.duplicatesLoading = true;
    this.duplicatesChecked = false;
    try {
      const res = await getPatientDuplicates(this.selectedPatient.id);
      this.duplicateCandidates = (res.results || []).map((item) => ({
        ...item.patient,
        reasonsText: (item.match_reasons || []).join(', '),
      }));
      this.duplicatesChecked = true;
    } catch (err) {
      this.bannerTone = 'error';
      this.bannerMessage = err?.message || 'Unable to check duplicates.';
    } finally {
      this.duplicatesLoading = false;
    }
  }

  openMergeConfirm(event) {
    this.mergeTargetId = event.currentTarget.dataset.id;
    this.mergeReason = '';
  }

  cancelMerge() {
    this.mergeTargetId = null;
    this.mergeReason = '';
  }

  handleMergeReasonInput(event) {
    this.mergeReason = event.target.value;
  }

  async confirmMerge() {
    if (!this.selectedPatient || !this.mergeTargetId) return;
    if (!this.mergeReason.trim()) {
      this.bannerTone = 'error';
      this.bannerMessage = 'Please provide a merge approval reason.';
      return;
    }
    this.isMerging = true;
    try {
      await mergePatients({
        sourcePatientId: this.mergeTargetId,
        targetPatientId: this.selectedPatient.id,
        reason: this.mergeReason.trim(),
      });
      this.bannerTone = 'success';
      this.bannerMessage = 'Duplicate patient merged into this record.';
      this.mergeTargetId = null;
      this.mergeReason = '';
      this.selectedPatient = await getPatient(this.selectedPatient.id);
      await this.handleCheckDuplicates();
      this.loadPatients();
    } catch (err) {
      this.bannerTone = 'error';
      this.bannerMessage = err?.message || 'Merge failed.';
    } finally {
      this.isMerging = false;
    }
  }
}
