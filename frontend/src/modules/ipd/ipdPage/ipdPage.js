import { LightningElement, api } from 'lwc';
import { hasPermission } from '../../../services/authService.js';
import {
  showErrorToast,
  showInfoToast,
  showSuccessToast,
  showWarningToast,
} from '../../../services/toastService.js';
import { listCatalogServices } from '../../../services/invoiceService.js';
import { startLiveSync } from '../../../services/liveSyncService.js';
import {
  amendAdmissionVital,
  captureDailyCharge,
  confirmAdmission,
  createAdmission,
  flattenAvailableBeds,
  getAdmission,
  getBedAvailability,
  listAdmissionVitals,
  listAdmissions,
  listDoctors,
  listVitalDefinitions,
  markDischargeReady,
  recordAdmissionVital,
  transferBed,
} from '../../../services/ipdService.js';

export default class IpdPage extends LightningElement {
  @api user = null;

  viewMode = 'census';
  bannerMessage = '';
  bannerTone = 'info';
  isLoading = false;
  isSaving = false;

  // Census & bed availability
  admissions = [];
  search = '';
  statusFilter = '';
  wards = [];
  doctors = [];
  services = [];

  // New admission modal
  showAdmitModal = false;
  admitPatientId = '';
  admitDoctorId = '';
  admitSource = 'direct';
  admitBedId = '';
  admitReason = '';

  // Active stay workspace
  activeAdmission = null;
  showConfirmModal = false;
  confirmBedId = '';
  showTransferModal = false;
  transferBedId = '';
  transferReason = '';
  showChargeModal = false;
  chargeServiceId = '';
  chargeQuantity = '1.00';
  chargeDate = new Date().toISOString().slice(0, 10);
  chargeNotes = '';

  // Vital signs & trends
  vitalDefinitions = [];
  vitals = [];
  showVitalModal = false;
  vitalDefId = '';
  vitalValue = '';
  vitalSystolic = '';
  vitalDiastolic = '';
  vitalUnit = '';
  vitalNote = '';
  showAmendVitalModal = false;
  amendVitalId = '';
  amendVitalReason = '';
  _stopLiveSync = null;
  _liveSyncInFlight = false;

  connectedCallback() {
    this.loadInitialData();
    this._stopLiveSync = startLiveSync(() => this.syncLiveCensus(), { domains: ['ipd', 'discharges'] });
  }

  disconnectedCallback() {
    this._stopLiveSync?.();
    this._stopLiveSync = null;
  }

  async loadInitialData() {
    await Promise.all([
      this.loadAdmissions(),
      this.loadAvailability(),
      this.loadCatalogs(),
    ]);
  }

  get canManage() {
    return hasPermission(this.user, 'ipd.manage');
  }

  get isCensusView() {
    return this.viewMode === 'census';
  }

  get isDetailView() {
    return this.viewMode === 'detail' && Boolean(this.activeAdmission);
  }

  get bannerClass() {
    return `banner banner--${this.bannerTone}`;
  }

  get availableBeds() {
    return flattenAvailableBeds(this.wards);
  }

  get formattedAdmissions() {
    return this.admissions.map((adm) => ({
      ...adm,
      bedLabel: adm.ward_name ? `${adm.ward_name} - ${adm.bed_number}` : 'Unassigned',
      statusTone:
        adm.status === 'admitted'
          ? 'success'
          : adm.status === 'discharge_ready'
            ? 'warning'
            : adm.status === 'cancelled'
              ? 'danger'
              : 'info',
      statusLabel: adm.status.replace('_', ' ').toUpperCase(),
    }));
  }

  get activeStatusLabel() {
    return (this.activeAdmission?.status || '').replace('_', ' ').toUpperCase();
  }

  get activeStatusTone() {
    const s = this.activeAdmission?.status;
    return s === 'admitted' ? 'success' : s === 'discharge_ready' ? 'warning' : 'info';
  }

  get canConfirmBed() {
    return this.canManage && this.activeAdmission?.status === 'requested';
  }

  get canTransferOrCharge() {
    return this.canManage && ['admitted', 'discharge_ready'].includes(this.activeAdmission?.status);
  }

  get canMarkDischargeReady() {
    return this.canManage && this.activeAdmission?.status === 'admitted';
  }

  get activeBedDisplay() {
    if (!this.activeAdmission?.ward_name) return 'Unassigned';
    return `${this.activeAdmission.ward_name} - ${this.activeAdmission.bed_number}`;
  }

  get patientBannerData() {
    if (!this.activeAdmission) return null;
    return {
      legal_name: this.activeAdmission.patient_name,
      mrn: this.activeAdmission.patient_mrn,
      age: this.activeAdmission.patient_age,
      gender: this.activeAdmission.patient_gender,
      blood_group: this.activeAdmission.patient_blood_group,
      phone: this.activeAdmission.patient_phone,
    };
  }

  get summaryVitals() {
    const latestByCode = new Map();
    [...this.formattedVitals]
      .sort((a, b) => new Date(b.effective_at || 0) - new Date(a.effective_at || 0))
      .forEach((vital) => {
        if (!latestByCode.has(vital.vital_code_snapshot)) latestByCode.set(vital.vital_code_snapshot, vital);
      });
    return [...latestByCode.values()].slice(0, 6);
  }

  get hasSummaryVitals() {
    return this.summaryVitals.length > 0;
  }

  get totalCapturedCharges() {
    const sum = (this.activeAdmission?.daily_charges || []).reduce(
      (acc, c) => acc + Number(c.line_total || 0),
      0
    );
    return sum.toFixed(2);
  }

  setBanner(msg, tone = 'info') {
    this.bannerMessage = msg;
    this.bannerTone = tone;
    if (!msg) return;
    if (tone === 'success') showSuccessToast(msg);
    else if (tone === 'danger') showErrorToast(msg);
    else if (tone === 'warning') showWarningToast(msg);
    else showInfoToast(msg);
  }

  clearBanner() {
    this.bannerMessage = '';
  }

  async loadAdmissions(quiet = false) {
    if (!quiet) this.isLoading = true;
    try {
      const res = await listAdmissions({ search: this.search, status: this.statusFilter });
      this.admissions = res?.results || [];
    } catch (err) {
      if (!quiet) this.setBanner(err.message || 'Failed to load admissions.', 'danger');
    } finally {
      if (!quiet) this.isLoading = false;
    }
  }

  async syncLiveCensus() {
    if (this.viewMode !== 'census' || this.isLoading || this.isSaving || this.showAdmitModal || this._liveSyncInFlight) return;
    this._liveSyncInFlight = true;
    try {
      await Promise.all([this.loadAdmissions(true), this.loadAvailability()]);
    } finally {
      this._liveSyncInFlight = false;
    }
  }

  async loadAvailability() {
    try {
      const res = await getBedAvailability();
      this.wards = res?.results || [];
    } catch {
      this.wards = [];
    }
  }

  async loadCatalogs() {
    try {
      const [docRes, svcRes, vitRes] = await Promise.all([
        listDoctors(),
        listCatalogServices(),
        listVitalDefinitions(),
      ]);
      this.doctors = docRes?.results || docRes || [];
      this.services = svcRes?.results || svcRes || [];
      this.vitalDefinitions = vitRes?.results || vitRes || [];
    } catch {
      // Non-fatal
    }
  }

  get selectedVitalDef() {
    return this.vitalDefinitions.find((d) => d.id === this.vitalDefId) || null;
  }

  get isBpVital() {
    return this.selectedVitalDef?.data_type === 'bp_pair';
  }

  get formattedVitals() {
    return this.vitals.map((v) => ({
      ...v,
      valueDisplay:
        v.data_type === 'bp_pair'
          ? `${v.systolic_value}/${v.diastolic_value} ${v.unit_snapshot}`
          : `${v.value_numeric} ${v.unit_snapshot}`,
      effectiveDisplay: v.effective_at ? new Date(v.effective_at).toLocaleString() : '',
    }));
  }

  handleSearchInput(event) {
    this.search = event.target.value;
    this.loadAdmissions();
  }

  handleStatusFilterChange(event) {
    this.statusFilter = event.target.value;
    this.loadAdmissions();
  }

  openAdmitModal() {
    this.clearBanner();
    this.admitPatientId = '';
    this.admitDoctorId = '';
    this.admitSource = 'direct';
    this.admitBedId = '';
    this.admitReason = '';
    this.showAdmitModal = true;
  }

  closeAdmitModal() {
    this.showAdmitModal = false;
  }

  handlePatientSelect(event) {
    this.admitPatientId = event.detail?.patientId || '';
  }

  handleAdmitField(event) {
    const field = event.currentTarget.dataset.field;
    this[field] = event.target.value;
  }

  async submitAdmitModal() {
    if (!this.admitPatientId) {
      this.setBanner('Select a patient to admit.', 'danger');
      return;
    }
    this.isSaving = true;
    try {
      const created = await createAdmission({
        patient: this.admitPatientId,
        admitting_doctor: this.admitDoctorId || null,
        admission_source: this.admitSource,
        bed: this.admitBedId || null,
        reason_for_admission: this.admitReason.trim(),
      });
      this.showAdmitModal = false;
      this.activeAdmission = created;
      this.viewMode = 'detail';
      await Promise.all([this.loadAdmissions(), this.loadAvailability()]);
      this.setBanner(`Admission ${created.admission_number} created.`, 'success');
    } catch (err) {
      this.setBanner(err.message || 'Failed to create admission.', 'danger');
    } finally {
      this.isSaving = false;
    }
  }

  async openAdmissionDetail(event) {
    const id = event.currentTarget.dataset.id;
    this.clearBanner();
    this.isLoading = true;
    try {
      const [adm, vitRes] = await Promise.all([getAdmission(id), listAdmissionVitals(id)]);
      this.activeAdmission = adm;
      this.vitals = vitRes?.results || [];
      this.viewMode = 'detail';
    } catch (err) {
      this.setBanner(err.message || 'Failed to load admission details.', 'danger');
    } finally {
      this.isLoading = false;
    }
  }

  backToCensus() {
    this.viewMode = 'census';
    this.activeAdmission = null;
    this.loadAdmissions();
    this.loadAvailability();
  }

  openConfirmModal() {
    this.confirmBedId = this.availableBeds[0]?.id || '';
    this.showConfirmModal = true;
  }

  closeConfirmModal() {
    this.showConfirmModal = false;
  }

  handleConfirmBedChange(event) {
    this.confirmBedId = event.target.value;
  }

  async submitConfirmBed() {
    if (!this.confirmBedId) {
      this.setBanner('Select an available bed.', 'danger');
      return;
    }
    this.isSaving = true;
    try {
      this.activeAdmission = await confirmAdmission(this.activeAdmission.id, this.confirmBedId);
      this.showConfirmModal = false;
      await this.loadAvailability();
      this.setBanner('Admission confirmed and bed assigned.', 'success');
    } catch (err) {
      this.setBanner(err.message || 'Failed to confirm bed.', 'danger');
    } finally {
      this.isSaving = false;
    }
  }

  openTransferModal() {
    this.transferBedId = this.availableBeds[0]?.id || '';
    this.transferReason = '';
    this.showTransferModal = true;
  }

  closeTransferModal() {
    this.showTransferModal = false;
  }

  handleTransferField(event) {
    const field = event.currentTarget.dataset.field;
    this[field] = event.target.value;
  }

  async submitTransfer() {
    if (!this.transferBedId || !this.transferReason.trim()) {
      this.setBanner('Select a target bed and enter a transfer reason.', 'danger');
      return;
    }
    this.isSaving = true;
    try {
      this.activeAdmission = await transferBed(
        this.activeAdmission.id,
        this.transferBedId,
        this.transferReason.trim()
      );
      this.showTransferModal = false;
      await this.loadAvailability();
      this.setBanner('Bed transfer completed.', 'success');
    } catch (err) {
      this.setBanner(err.message || 'Bed transfer failed.', 'danger');
    } finally {
      this.isSaving = false;
    }
  }

  openChargeModal() {
    this.chargeServiceId = this.services[0]?.id || '';
    this.chargeQuantity = '1.00';
    this.chargeNotes = '';
    this.showChargeModal = true;
  }

  closeChargeModal() {
    this.showChargeModal = false;
  }

  handleChargeField(event) {
    const field = event.currentTarget.dataset.field;
    this[field] = event.target.value;
  }

  async submitCharge() {
    if (!this.chargeServiceId) {
      this.setBanner('Select a service item.', 'danger');
      return;
    }
    this.isSaving = true;
    try {
      await captureDailyCharge(this.activeAdmission.id, {
        service_catalog: this.chargeServiceId,
        service_date: this.chargeDate,
        quantity: this.chargeQuantity || '1.00',
        notes: this.chargeNotes.trim(),
      });
      this.activeAdmission = await getAdmission(this.activeAdmission.id);
      this.showChargeModal = false;
      this.setBanner('Daily charge captured.', 'success');
    } catch (err) {
      this.setBanner(err.message || 'Failed to capture charge.', 'danger');
    } finally {
      this.isSaving = false;
    }
  }

  async handleDischargeReady() {
    this.isSaving = true;
    try {
      this.activeAdmission = await markDischargeReady(this.activeAdmission.id);
      this.setBanner('Admission marked as Discharge Ready.', 'success');
    } catch (err) {
      this.setBanner(err.message || 'Failed to update status.', 'danger');
    } finally {
      this.isSaving = false;
    }
  }

  openVitalModal() {
    const first = this.vitalDefinitions[0];
    this.vitalDefId = first?.id || '';
    this.vitalUnit = first?.default_unit || '';
    this.vitalValue = '';
    this.vitalSystolic = '';
    this.vitalDiastolic = '';
    this.vitalNote = '';
    this.showVitalModal = true;
  }

  closeVitalModal() {
    this.showVitalModal = false;
  }

  handleVitalDefChange(event) {
    this.vitalDefId = event.target.value;
    const def = this.selectedVitalDef;
    this.vitalUnit = def?.default_unit || '';
  }

  handleVitalField(event) {
    const field = event.currentTarget.dataset.field;
    this[field] = event.target.value;
  }

  async submitVital() {
    if (!this.vitalDefId) {
      this.setBanner('Select a vital sign type.', 'danger');
      return;
    }
    this.isSaving = true;
    try {
      const payload = {
        vital_definition: this.vitalDefId,
        unit: this.vitalUnit.trim(),
        note: this.vitalNote.trim(),
      };
      if (this.isBpVital) {
        payload.systolic_value = this.vitalSystolic;
        payload.diastolic_value = this.vitalDiastolic;
      } else {
        payload.value_numeric = this.vitalValue;
      }
      await recordAdmissionVital(this.activeAdmission.id, payload);
      const vitRes = await listAdmissionVitals(this.activeAdmission.id);
      this.vitals = vitRes?.results || [];
      this.showVitalModal = false;
      this.setBanner('Vital sign recorded.', 'success');
    } catch (err) {
      this.setBanner(err.message || 'Failed to record vital sign.', 'danger');
    } finally {
      this.isSaving = false;
    }
  }

  openAmendVitalModal(event) {
    const id = event.currentTarget.dataset.id;
    const v = this.vitals.find((item) => item.id === id);
    if (!v) return;
    this.amendVitalId = v.id;
    this.vitalDefId = v.vital_definition;
    this.vitalValue = v.value_numeric || '';
    this.vitalSystolic = v.systolic_value || '';
    this.vitalDiastolic = v.diastolic_value || '';
    this.vitalUnit = v.unit_snapshot || '';
    this.vitalNote = v.note || '';
    this.amendVitalReason = '';
    this.showAmendVitalModal = true;
  }

  closeAmendVitalModal() {
    this.showAmendVitalModal = false;
  }

  async submitAmendVital() {
    if (!this.amendVitalReason.trim()) {
      this.setBanner('Amendment reason is required.', 'danger');
      return;
    }
    this.isSaving = true;
    try {
      const payload = {
        unit: this.vitalUnit.trim(),
        note: this.vitalNote.trim(),
        reason: this.amendVitalReason.trim(),
      };
      if (this.isBpVital) {
        payload.systolic_value = this.vitalSystolic;
        payload.diastolic_value = this.vitalDiastolic;
      } else {
        payload.value_numeric = this.vitalValue;
      }
      await amendAdmissionVital(this.amendVitalId, payload);
      const vitRes = await listAdmissionVitals(this.activeAdmission.id);
      this.vitals = vitRes?.results || [];
      this.showAmendVitalModal = false;
      this.setBanner('Vital sign amended.', 'success');
    } catch (err) {
      this.setBanner(err.message || 'Failed to amend vital sign.', 'danger');
    } finally {
      this.isSaving = false;
    }
  }
}
