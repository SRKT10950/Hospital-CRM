import { LightningElement, api } from 'lwc';
import { buildApiUrl } from '../../../services/apiClient.js';
import { hasPermission } from '../../../services/authService.js';
import {
  showErrorToast,
  showInfoToast,
  showSuccessToast,
  showWarningToast,
} from '../../../services/toastService.js';
import {
  computeTotalsPreview,
  createAdjustment,
  createDraftInvoice,
  formatMoney,
  getInvoice,
  listCatalogServices,
  listInvoices,
  listPatientVisits,
  listTaxCodes,
  postInvoice,
  updateDraftInvoice,
  voidInvoice,
} from '../../../services/invoiceService.js';

function createEmptyLine() {
  return {
    key: `line-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
    service_catalog: '',
    description_snapshot: '',
    quantity: '1.00',
    unit_price: '0.00',
    discount_amount: '0.00',
    tax_code: '',
    isCustom: false,
  };
}

export default class InvoicePage extends LightningElement {
  @api user = null;

  invoices = [];
  totalCount = 0;
  page = 1;
  pageSize = 25;
  search = '';
  statusFilter = '';
  sourceFilter = '';
  isLoading = false;
  bannerMessage = '';
  bannerTone = 'info';
  fieldErrors = {};

  // Catalogs
  services = [];
  taxCodes = [];
  servicesById = {};
  taxCodesById = {};

  // Active workspace mode: 'list' | 'builder' | 'print'
  viewMode = 'list';
  activeInvoice = null;
  isSaving = false;

  // Draft builder form
  selectedPatientId = '';
  selectedPatientLabel = '';
  visitOptions = [];
  sourceType = 'direct';
  selectedVisitId = '';
  admissionId = '';
  invoiceDiscountAmount = '0.00';
  notes = '';
  draftLines = [createEmptyLine()];

  // Modals
  showPostModal = false;
  showVoidModal = false;
  voidReason = '';
  showAdjustModal = false;
  adjustType = 'credit_note';
  adjustAmount = '';
  adjustReason = '';

  connectedCallback() {
    this.loadInitialData();
  }

  async loadInitialData() {
    await Promise.all([this.loadCatalogs(), this.loadInvoices()]);
  }

  async loadCatalogs() {
    try {
      const [svcRes, taxRes] = await Promise.all([listCatalogServices(), listTaxCodes()]);
      this.services = svcRes?.results || svcRes || [];
      this.taxCodes = taxRes?.results || taxRes || [];
      const sMap = {};
      for (const s of this.services) {
        sMap[s.id] = s;
      }
      const tMap = {};
      for (const t of this.taxCodes) {
        tMap[t.id] = t;
      }
      this.servicesById = sMap;
      this.taxCodesById = tMap;
    } catch {
      // Non-fatal; catalog dropdowns will just be empty
    }
  }

  async loadInvoices() {
    this.isLoading = true;
    try {
      const res = await listInvoices({
        search: this.search,
        status: this.statusFilter,
        sourceType: this.sourceFilter,
        page: this.page,
      });
      this.invoices = (res?.results || []).map((inv) => ({
        ...inv,
        displayNumber: inv.invoice_number || `DRAFT-${String(inv.id).slice(0, 8)}`,
        grandTotalDisplay: formatMoney(inv.grand_total, inv.currency),
        netTotalDisplay: formatMoney(inv.net_total, inv.currency),
        statusTone: inv.status === 'posted' ? 'success' : inv.status === 'voided' ? 'danger' : 'warning',
        statusLabel: inv.status.toUpperCase(),
        sourceLabel: inv.source_type === 'opd' ? 'OPD' : inv.source_type === 'ipd' ? 'IPD' : 'Direct',
      }));
      this.totalCount = res?.count || 0;
    } catch (err) {
      this.setBanner(err.message || 'Failed to load invoices.', 'danger');
    } finally {
      this.isLoading = false;
    }
  }

  get canManage() {
    return hasPermission(this.user, 'invoices.manage');
  }

  get canPost() {
    return hasPermission(this.user, 'invoices.post') || this.canManage;
  }

  get canVoid() {
    return hasPermission(this.user, 'invoices.void') || this.canManage;
  }

  get canAdjust() {
    return hasPermission(this.user, 'invoices.adjust') || this.canManage;
  }

  get isListView() {
    return this.viewMode === 'list';
  }

  get isBuilderView() {
    return this.viewMode === 'builder';
  }

  get isPrintView() {
    return this.viewMode === 'print';
  }

  get isDraft() {
    return !this.activeInvoice || this.activeInvoice.status === 'draft';
  }

  get isPosted() {
    return this.activeInvoice?.status === 'posted';
  }

  get isVoided() {
    return this.activeInvoice?.status === 'voided';
  }

  get isReadOnly() {
    return !this.isDraft || !this.canManage;
  }

  get isOpdSource() {
    return this.sourceType === 'opd';
  }

  get isIpdSource() {
    return this.sourceType === 'ipd';
  }

  get showPatientSelector() {
    return !this.activeInvoice;
  }

  get bannerClass() {
    return `banner banner--${this.bannerTone}`;
  }

  get totalPages() {
    return Math.max(1, Math.ceil(this.totalCount / this.pageSize));
  }

  get previewTotals() {
    return computeTotalsPreview(
      this.draftLines,
      this.invoiceDiscountAmount,
      this.servicesById,
      this.taxCodesById
    );
  }

  get computedDraftLines() {
    const preview = this.previewTotals.lines;
    return preview.map((line, index) => ({
      ...line,
      rowNumber: index + 1,
      unitPriceDisplay: Number(line.resolved_unit_price || 0).toFixed(2),
      taxRateDisplay: `${Number(line.resolved_tax_rate || 0).toFixed(2)}%`,
      taxAmountDisplay: Number(line.tax_amount || 0).toFixed(2),
      lineTotalDisplay: Number(line.line_total || 0).toFixed(2),
      disableUnitPrice: !line.isCustom || this.isReadOnly,
      disableTaxCode: !line.isCustom || this.isReadOnly,
    }));
  }

  get activeCurrency() {
    return this.activeInvoice?.currency || 'INR';
  }

  get previewSubtotalDisplay() {
    return formatMoney(this.previewTotals.subtotal, this.activeCurrency);
  }

  get previewDiscountDisplay() {
    return formatMoney(this.previewTotals.discount_total, this.activeCurrency);
  }

  get previewTaxDisplay() {
    return formatMoney(this.previewTotals.tax_total, this.activeCurrency);
  }

  get previewGrandTotalDisplay() {
    return formatMoney(this.previewTotals.grand_total, this.activeCurrency);
  }

  get activeNetTotalDisplay() {
    return formatMoney(this.activeInvoice?.net_total ?? this.previewTotals.grand_total, this.activeCurrency);
  }

  get activeAdjustmentTotalDisplay() {
    return formatMoney(this.activeInvoice?.adjustment_total || 0, this.activeCurrency);
  }

  get activeHeaderTitle() {
    if (!this.activeInvoice) {
      return 'New Draft Invoice';
    }
    return this.activeInvoice.invoice_number || `Draft Invoice (${String(this.activeInvoice.id).slice(0, 8)})`;
  }

  get activeInvoicePdfUrl() {
    return this.activeInvoice ? buildApiUrl(`/invoices/${this.activeInvoice.id}/pdf/`) : '';
  }

  get activeStatusTone() {
    if (!this.activeInvoice || this.activeInvoice.status === 'draft') return 'warning';
    return this.activeInvoice.status === 'posted' ? 'success' : 'danger';
  }

  get activeStatusLabel() {
    return (this.activeInvoice?.status || 'draft').toUpperCase();
  }

  get hasAdjustments() {
    return (this.activeInvoice?.adjustments || []).length > 0;
  }

  get formattedAdjustments() {
    return (this.activeInvoice?.adjustments || []).map((adj) => ({
      ...adj,
      typeLabel: adj.adjustment_type === 'credit_note' ? 'Credit Note' : 'Debit Note',
      amountDisplay: formatMoney(adj.amount, this.activeCurrency),
      issuedAtDisplay: adj.issued_at ? new Date(adj.issued_at).toLocaleString() : '',
    }));
  }

  setBanner(message, tone = 'info', fieldErrors = {}) {
    this.bannerMessage = message;
    this.bannerTone = tone;
    this.fieldErrors = fieldErrors || {};
    if (!message) return;
    if (tone === 'success') showSuccessToast(message);
    else if (tone === 'danger') showErrorToast(message);
    else if (tone === 'warning') showWarningToast(message);
    else showInfoToast(message);
  }

  clearBanner() {
    this.bannerMessage = '';
    this.fieldErrors = {};
  }

  handleSearchInput(event) {
    this.search = event.target.value;
    this.page = 1;
    this.loadInvoices();
  }

  handleStatusFilterChange(event) {
    this.statusFilter = event.target.value;
    this.page = 1;
    this.loadInvoices();
  }

  handleSourceFilterChange(event) {
    this.sourceFilter = event.target.value;
    this.page = 1;
    this.loadInvoices();
  }

  handlePrevPage() {
    if (this.page > 1) {
      this.page -= 1;
      this.loadInvoices();
    }
  }

  handleNextPage() {
    if (this.page < this.totalPages) {
      this.page += 1;
      this.loadInvoices();
    }
  }

  startNewDraft() {
    this.clearBanner();
    this.activeInvoice = null;
    this.selectedPatientId = '';
    this.selectedPatientLabel = '';
    this.visitOptions = [];
    this.sourceType = 'direct';
    this.selectedVisitId = '';
    this.admissionId = '';
    this.invoiceDiscountAmount = '0.00';
    this.notes = '';
    this.draftLines = [createEmptyLine()];
    this.viewMode = 'builder';
  }

  async openInvoice(event) {
    const invoiceId = event.currentTarget.dataset.id;
    if (!invoiceId) return;
    this.clearBanner();
    this.isLoading = true;
    try {
      const inv = await getInvoice(invoiceId);
      this.hydrateInvoice(inv);
      this.viewMode = 'builder';
    } catch (err) {
      this.setBanner(err.message || 'Failed to load invoice.', 'danger');
    } finally {
      this.isLoading = false;
    }
  }

  hydrateInvoice(inv) {
    this.activeInvoice = inv;
    this.selectedPatientId = inv.patient;
    this.selectedPatientLabel = `${inv.patient_name} (${inv.patient_mrn})`;
    this.sourceType = inv.source_type || 'direct';
    this.selectedVisitId = inv.visit || '';
    this.admissionId = inv.admission_id || '';
    this.invoiceDiscountAmount = inv.invoice_discount_amount || '0.00';
    this.notes = inv.notes || '';
    this.draftLines = (inv.lines || []).map((line) => ({
      key: line.id,
      service_catalog: line.service_catalog || '',
      description_snapshot: line.description_snapshot || '',
      quantity: line.quantity || '1.00',
      unit_price: line.unit_price || '0.00',
      discount_amount: line.discount_amount || '0.00',
      tax_code: line.tax_code || '',
      tax_rate_snapshot: line.tax_rate_snapshot || '0.00',
      isCustom: !line.service_catalog,
    }));
    if (this.draftLines.length === 0) {
      this.draftLines = [createEmptyLine()];
    }
    if (inv.patient) {
      this.loadVisitsForPatient(inv.patient);
    }
  }

  backToList() {
    this.viewMode = 'list';
    this.activeInvoice = null;
    this.loadInvoices();
  }

  async handlePatientSelect(event) {
    const { patientId, label } = event.detail || {};
    this.selectedPatientId = patientId || '';
    this.selectedPatientLabel = label || '';
    this.selectedVisitId = '';
    if (this.selectedPatientId) {
      await this.loadVisitsForPatient(this.selectedPatientId);
    } else {
      this.visitOptions = [];
    }
  }

  async loadVisitsForPatient(patientId) {
    try {
      const res = await listPatientVisits(patientId);
      this.visitOptions = res?.results || [];
    } catch {
      this.visitOptions = [];
    }
  }

  handleSourceTypeChange(event) {
    this.sourceType = event.target.value;
    if (this.sourceType !== 'opd') {
      this.selectedVisitId = '';
    }
    if (this.sourceType !== 'ipd') {
      this.admissionId = '';
    }
  }

  handleVisitChange(event) {
    this.selectedVisitId = event.target.value;
  }

  handleAdmissionIdInput(event) {
    this.admissionId = event.target.value;
  }

  handleInvoiceDiscountInput(event) {
    this.invoiceDiscountAmount = event.target.value;
  }

  handleNotesInput(event) {
    this.notes = event.target.value;
  }

  addLine() {
    this.draftLines = [...this.draftLines, createEmptyLine()];
  }

  removeLine(event) {
    const key = event.currentTarget.dataset.key;
    if (this.draftLines.length <= 1) {
      this.draftLines = [createEmptyLine()];
      return;
    }
    this.draftLines = this.draftLines.filter((l) => l.key !== key);
  }

  handleLineServiceChange(event) {
    const key = event.currentTarget.dataset.key;
    const serviceId = event.target.value;
    const svc = serviceId ? this.servicesById[serviceId] : null;
    this.draftLines = this.draftLines.map((line) => {
      if (line.key !== key) return line;
      if (!serviceId) {
        return { ...line, service_catalog: '', isCustom: true };
      }
      return {
        ...line,
        service_catalog: serviceId,
        description_snapshot: svc?.name || '',
        unit_price: svc?.base_fee || '0.00',
        tax_code: svc?.tax_code || '',
        isCustom: false,
      };
    });
  }

  handleLineFieldInput(event) {
    const key = event.currentTarget.dataset.key;
    const field = event.currentTarget.dataset.field;
    const value = event.target.value;
    this.draftLines = this.draftLines.map((line) => {
      if (line.key !== key) return line;
      return { ...line, [field]: value };
    });
  }

  buildPayload() {
    const lines = this.draftLines
      .filter((l) => l.service_catalog || (l.description_snapshot && l.description_snapshot.trim()))
      .map((l) => {
        const base = {
          quantity: l.quantity || '1.00',
          discount_amount: l.discount_amount || '0.00',
        };
        if (l.service_catalog) {
          base.service_catalog = l.service_catalog;
          if (l.description_snapshot) {
            base.description_snapshot = l.description_snapshot;
          }
        } else {
          base.description_snapshot = l.description_snapshot.trim();
          base.unit_price = l.unit_price || '0.00';
          base.tax_code = l.tax_code || null;
        }
        return base;
      });

    const payload = {
      visit: this.sourceType === 'opd' ? this.selectedVisitId || null : null,
      admission_id: this.sourceType === 'ipd' ? this.admissionId.trim() || null : null,
      invoice_discount_amount: this.invoiceDiscountAmount || '0.00',
      notes: this.notes || '',
      lines,
    };
    if (!this.activeInvoice) {
      payload.patient = this.selectedPatientId;
    }
    return payload;
  }

  async saveDraft() {
    this.clearBanner();
    if (!this.activeInvoice && !this.selectedPatientId) {
      this.setBanner('Please select a patient before saving the draft.', 'danger', {
        patient: 'Please select a patient.',
      });
      return null;
    }
    this.isSaving = true;
    try {
      const payload = this.buildPayload();
      const saved = this.activeInvoice
        ? await updateDraftInvoice(this.activeInvoice.id, payload)
        : await createDraftInvoice(payload);
      this.hydrateInvoice(saved);
      this.setBanner('Draft invoice saved and totals recalculated by server.', 'success');
      return saved;
    } catch (err) {
      this.setBanner(err.message || 'Failed to save draft invoice.', 'danger', err.fieldErrors || {});
      return null;
    } finally {
      this.isSaving = false;
    }
  }

  async openPostConfirm() {
    const saved = await this.saveDraft();
    if (!saved) return;
    if (!saved.lines || saved.lines.length === 0) {
      this.setBanner('Add at least one line item before posting.', 'danger');
      return;
    }
    this.showPostModal = true;
  }

  closePostModal() {
    this.showPostModal = false;
  }

  async confirmPostInvoice() {
    if (!this.activeInvoice) return;
    this.isSaving = true;
    try {
      const idempotencyKey = `inv-post-${this.activeInvoice.id}-${Date.now()}`;
      const posted = await postInvoice(this.activeInvoice.id, idempotencyKey);
      this.hydrateInvoice(posted);
      this.showPostModal = false;
      this.setBanner(`Invoice ${posted.invoice_number} posted successfully.`, 'success');
    } catch (err) {
      this.setBanner(err.message || 'Failed to post invoice.', 'danger');
    } finally {
      this.isSaving = false;
    }
  }

  openVoidModal() {
    this.voidReason = '';
    this.showVoidModal = true;
  }

  closeVoidModal() {
    this.showVoidModal = false;
  }

  handleVoidReasonInput(event) {
    this.voidReason = event.target.value;
  }

  async confirmVoidInvoice() {
    if (!this.voidReason.trim()) {
      this.setBanner('Void reason is required.', 'danger');
      return;
    }
    this.isSaving = true;
    try {
      const voided = await voidInvoice(this.activeInvoice.id, this.voidReason.trim());
      this.hydrateInvoice(voided);
      this.showVoidModal = false;
      this.setBanner('Invoice voided.', 'warning');
    } catch (err) {
      this.setBanner(err.message || 'Failed to void invoice.', 'danger');
    } finally {
      this.isSaving = false;
    }
  }

  openAdjustModal() {
    this.adjustType = 'credit_note';
    this.adjustAmount = '';
    this.adjustReason = '';
    this.showAdjustModal = true;
  }

  closeAdjustModal() {
    this.showAdjustModal = false;
  }

  handleAdjustTypeChange(event) {
    this.adjustType = event.target.value;
  }

  handleAdjustAmountInput(event) {
    this.adjustAmount = event.target.value;
  }

  handleAdjustReasonInput(event) {
    this.adjustReason = event.target.value;
  }

  async confirmAdjustment() {
    if (!this.adjustAmount || Number(this.adjustAmount) <= 0 || !this.adjustReason.trim()) {
      this.setBanner('Enter a positive adjustment amount and reason.', 'danger');
      return;
    }
    this.isSaving = true;
    try {
      await createAdjustment(this.activeInvoice.id, {
        adjustment_type: this.adjustType,
        amount: this.adjustAmount,
        reason: this.adjustReason.trim(),
      });
      const refreshed = await getInvoice(this.activeInvoice.id);
      this.hydrateInvoice(refreshed);
      this.showAdjustModal = false;
      this.setBanner('Adjustment issued and net total updated.', 'success');
    } catch (err) {
      this.setBanner(err.message || 'Failed to issue adjustment.', 'danger');
    } finally {
      this.isSaving = false;
    }
  }

  openPrintView() {
    this.viewMode = 'print';
  }

  closePrintView() {
    this.viewMode = 'builder';
  }

  triggerBrowserPrint() {
    window.print();
  }
}
