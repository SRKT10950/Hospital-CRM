import { LightningElement, api } from 'lwc';
import { hasPermission } from '../../../services/authService.js';
import {
  showErrorToast,
  showInfoToast,
  showSuccessToast,
  showWarningToast,
} from '../../../services/toastService.js';
import {
  amendDischarge,
  completeDischarge,
  createDischargePlan,
  generateFinalInvoice,
  getDischarge,
  isDischargeReadyToAuthorize,
  listActiveAdmissions,
  listDischarges,
  updateDischargePlan,
} from '../../../services/dischargeService.js';

export default class DischargePage extends LightningElement {
  @api user = null;

  viewMode = 'list';
  bannerMessage = '';
  bannerTone = 'info';
  fieldErrors = {};
  isLoading = false;
  isSaving = false;

  discharges = [];
  search = '';
  statusFilter = '';

  // Create plan modal
  showPlanModal = false;
  activeAdmissions = [];
  planAdmissionId = '';
  planRequireFinancial = true;

  // Active workspace
  activeDischarge = null;
  summary = '';
  instructions = '';
  followUpPlan = '';
  clinicalCleared = false;
  financialCleared = false;
  pharmacyCleared = false;
  requireFinancialClearance = true;

  // Modals
  showCompleteModal = false;
  showAmendModal = false;
  amendSummary = '';
  amendInstructions = '';
  amendFollowUp = '';
  amendReason = '';

  connectedCallback() {
    this.loadDischarges();
  }

  get canManage() {
    return hasPermission(this.user, 'discharge.manage');
  }

  get canAuthorize() {
    return hasPermission(this.user, 'discharge.authorize');
  }

  get isListView() {
    return this.viewMode === 'list';
  }

  get isDetailView() {
    return this.viewMode === 'detail' && Boolean(this.activeDischarge);
  }

  get isCompleted() {
    return this.activeDischarge?.status === 'completed';
  }

  get isReadOnly() {
    return this.isCompleted || !this.canManage;
  }

  get bannerClass() {
    return `banner banner--${this.bannerTone}`;
  }

  get formattedDischarges() {
    return this.discharges.map((d) => ({
      ...d,
      statusTone: d.status === 'completed' ? 'success' : d.status === 'ready' ? 'warning' : 'info',
      statusLabel: d.status.toUpperCase(),
      clinicalLabel: d.clinical_cleared ? 'Cleared' : 'Pending',
      financialLabel: d.financial_cleared ? 'Cleared' : 'Pending',
    }));
  }

  get activeStatusLabel() {
    return (this.activeDischarge?.status || '').toUpperCase();
  }

  get activeStatusTone() {
    const s = this.activeDischarge?.status;
    return s === 'completed' ? 'success' : s === 'ready' ? 'warning' : 'info';
  }

  get finSummary() {
    return this.activeDischarge?.financial_summary || {};
  }

  get hasUnbilledCharges() {
    return Number(this.finSummary.unbilled_charges_count || 0) > 0;
  }

  get canCompleteNow() {
    if (!this.canAuthorize || !this.activeDischarge) return false;
    return isDischargeReadyToAuthorize({
      ...this.activeDischarge,
      summary: this.summary,
      instructions: this.instructions,
      clinical_cleared: this.clinicalCleared,
      financial_cleared: this.financialCleared,
      require_financial_clearance: this.requireFinancialClearance,
    });
  }

  get hasAmendments() {
    return (this.activeDischarge?.amendments || []).length > 0;
  }

  setBanner(msg, tone = 'info', fieldErrors = {}) {
    this.bannerMessage = msg;
    this.bannerTone = tone;
    this.fieldErrors = fieldErrors || {};
    if (!msg) return;
    if (tone === 'success') showSuccessToast(msg);
    else if (tone === 'danger') showErrorToast(msg);
    else if (tone === 'warning') showWarningToast(msg);
    else showInfoToast(msg);
  }

  clearBanner() {
    this.bannerMessage = '';
    this.fieldErrors = {};
  }

  async loadDischarges() {
    this.isLoading = true;
    try {
      const res = await listDischarges({ search: this.search, status: this.statusFilter });
      this.discharges = res?.results || [];
    } catch (err) {
      this.setBanner(err.message || 'Failed to load discharges.', 'danger');
    } finally {
      this.isLoading = false;
    }
  }

  handleSearchInput(event) {
    this.search = event.target.value;
    this.loadDischarges();
  }

  handleStatusFilterChange(event) {
    this.statusFilter = event.target.value;
    this.loadDischarges();
  }

  async openPlanModal() {
    this.clearBanner();
    try {
      const res = await listActiveAdmissions();
      this.activeAdmissions = (res?.results || []).filter((a) =>
        ['admitted', 'discharge_ready'].includes(a.status)
      );
      this.planAdmissionId = this.activeAdmissions[0]?.id || '';
      this.planRequireFinancial = true;
      this.showPlanModal = true;
    } catch (err) {
      this.setBanner(err.message || 'Failed to load admissions.', 'danger');
    }
  }

  closePlanModal() {
    this.showPlanModal = false;
  }

  handlePlanAdmissionChange(event) {
    this.planAdmissionId = event.target.value;
  }

  handlePlanFinChange(event) {
    this.planRequireFinancial = event.target.checked;
  }

  async submitPlanModal() {
    if (!this.planAdmissionId) {
      this.setBanner('Select an active admission.', 'danger');
      return;
    }
    this.isSaving = true;
    try {
      const created = await createDischargePlan({
        admission: this.planAdmissionId,
        require_financial_clearance: this.planRequireFinancial,
      });
      this.showPlanModal = false;
      this.hydrateDischarge(created);
      this.viewMode = 'detail';
      this.setBanner('Discharge plan created.', 'success');
    } catch (err) {
      this.setBanner(err.message || 'Failed to create discharge plan.', 'danger');
    } finally {
      this.isSaving = false;
    }
  }

  async openDischargeDetail(event) {
    const id = event.currentTarget.dataset.id;
    this.clearBanner();
    this.isLoading = true;
    try {
      const data = await getDischarge(id);
      this.hydrateDischarge(data);
      this.viewMode = 'detail';
    } catch (err) {
      this.setBanner(err.message || 'Failed to load discharge details.', 'danger');
    } finally {
      this.isLoading = false;
    }
  }

  hydrateDischarge(data) {
    this.activeDischarge = data;
    this.summary = data.summary || '';
    this.instructions = data.instructions || '';
    this.followUpPlan = data.follow_up_plan || '';
    this.clinicalCleared = Boolean(data.clinical_cleared);
    this.financialCleared = Boolean(data.financial_cleared);
    this.pharmacyCleared = Boolean(data.pharmacy_cleared);
    this.requireFinancialClearance = Boolean(data.require_financial_clearance);
  }

  backToList() {
    this.viewMode = 'list';
    this.activeDischarge = null;
    this.loadDischarges();
  }

  handleFieldInput(event) {
    const field = event.currentTarget.dataset.field;
    this[field] = event.target.value;
  }

  handleCheckboxChange(event) {
    const field = event.currentTarget.dataset.field;
    this[field] = event.target.checked;
  }

  async savePlan() {
    this.isSaving = true;
    try {
      const updated = await updateDischargePlan(this.activeDischarge.id, {
        summary: this.summary,
        instructions: this.instructions,
        follow_up_plan: this.followUpPlan,
        clinical_cleared: this.clinicalCleared,
        financial_cleared: this.financialCleared,
        pharmacy_cleared: this.pharmacyCleared,
        require_financial_clearance: this.requireFinancialClearance,
      });
      this.hydrateDischarge(updated);
      this.setBanner('Discharge checklist & summary saved.', 'success');
    } catch (err) {
      this.setBanner(err.message || 'Failed to save discharge plan.', 'danger');
    } finally {
      this.isSaving = false;
    }
  }

  async handleGenerateFinalInvoice() {
    this.isSaving = true;
    try {
      const inv = await generateFinalInvoice(this.activeDischarge.id);
      const refreshed = await getDischarge(this.activeDischarge.id);
      this.hydrateDischarge(refreshed);
      this.setBanner(
        `Draft IPD invoice created (${inv.grand_total}). Post & settle it in Invoices/Billing before discharge.`,
        'success'
      );
    } catch (err) {
      this.setBanner(err.message || 'Failed to generate final invoice.', 'danger');
    } finally {
      this.isSaving = false;
    }
  }

  async openCompleteModal() {
    this.isSaving = true;
    try {
      const updated = await updateDischargePlan(this.activeDischarge.id, {
        summary: this.summary,
        instructions: this.instructions,
        follow_up_plan: this.followUpPlan,
        clinical_cleared: this.clinicalCleared,
        financial_cleared: this.financialCleared,
        pharmacy_cleared: this.pharmacyCleared,
        require_financial_clearance: this.requireFinancialClearance,
      });
      this.hydrateDischarge(updated);
      this.showCompleteModal = true;
    } catch (err) {
      this.setBanner(err.message || 'Failed to save discharge details.', 'danger', err.fieldErrors || {});
    } finally {
      this.isSaving = false;
    }
  }

  closeCompleteModal() {
    this.showCompleteModal = false;
  }

  async confirmCompleteDischarge() {
    this.isSaving = true;
    try {
      const completed = await completeDischarge(this.activeDischarge.id);
      this.hydrateDischarge(completed);
      this.showCompleteModal = false;
      this.setBanner('Discharge completed and bed released.', 'success');
    } catch (err) {
      this.showCompleteModal = false;
      this.setBanner(err.message || 'Failed to complete discharge.', 'danger', err.fieldErrors || {});
    } finally {
      this.isSaving = false;
    }
  }

  openAmendModal() {
    this.amendSummary = this.activeDischarge.summary || '';
    this.amendInstructions = this.activeDischarge.instructions || '';
    this.amendFollowUp = this.activeDischarge.follow_up_plan || '';
    this.amendReason = '';
    this.showAmendModal = true;
  }

  closeAmendModal() {
    this.showAmendModal = false;
  }

  async confirmAmend() {
    if (!this.amendReason.trim()) {
      this.setBanner('Amendment reason is required.', 'danger');
      return;
    }
    this.isSaving = true;
    try {
      await amendDischarge(this.activeDischarge.id, {
        summary: this.amendSummary,
        instructions: this.amendInstructions,
        follow_up_plan: this.amendFollowUp,
        reason: this.amendReason.trim(),
      });
      const refreshed = await getDischarge(this.activeDischarge.id);
      this.hydrateDischarge(refreshed);
      this.showAmendModal = false;
      this.setBanner('Discharge amendment recorded.', 'success');
    } catch (err) {
      this.setBanner(err.message || 'Failed to amend discharge.', 'danger');
    } finally {
      this.isSaving = false;
    }
  }
}
