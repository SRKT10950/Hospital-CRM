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
  allocatePayment,
  approveRefund,
  collectPayment,
  getDailySummary,
  getPatientBalance,
  getPayment,
  listPaymentMethods,
  listPayments,
  listRefunds,
  rejectRefund,
  requestRefund,
  roundMoney,
  validatePaymentAllocation,
} from '../../../services/billingService.js';

export default class BillingPage extends LightningElement {
  @api user = null;

  activeTab = 'collect';
  bannerMessage = '';
  bannerTone = 'info';
  fieldErrors = {};
  isLoading = false;
  isSaving = false;

  // Daily summary
  summaryDate = new Date().toISOString().slice(0, 10);
  dailySummary = null;

  // Payment methods
  paymentMethods = [];
  paymentMethodsById = {};

  // Collect & Patient Balance
  selectedPatientId = '';
  balanceSummary = null;
  selectedMethodId = '';
  paymentAmount = '';
  externalReference = '';
  paymentNotes = '';
  allocationInputs = {};

  // Payments list & Receipt / Allocate / Refund modals
  payments = [];
  paymentsCount = 0;
  paymentsPage = 1;
  paymentSearch = '';
  selectedPayment = null;
  showReceiptModal = false;
  showAllocateModal = false;
  allocateTargetInvoices = [];
  allocateModalInputs = {};
  showRefundModal = false;
  refundAmount = '';
  refundReason = '';

  // Refunds list
  refunds = [];
  refundStatusFilter = '';
  showRejectModal = false;
  rejectRefundId = '';
  rejectReason = '';

  connectedCallback() {
    this.loadInitialData();
  }

  async loadInitialData() {
    await Promise.all([
      this.loadPaymentMethods(),
      this.loadDailySummary(),
      this.loadPayments(),
      this.loadRefunds(),
    ]);
  }

  get canCollect() {
    return hasPermission(this.user, 'billing.collect');
  }

  get canRequestRefund() {
    return hasPermission(this.user, 'billing.refund_request') || this.canCollect;
  }

  get canApproveRefund() {
    return hasPermission(this.user, 'billing.refund_approve');
  }

  get isCollectTab() {
    return this.activeTab === 'collect';
  }

  get isPaymentsTab() {
    return this.activeTab === 'payments';
  }

  get isRefundsTab() {
    return this.activeTab === 'refunds';
  }

  get collectTabClass() {
    return this.isCollectTab ? 'tab-btn tab-btn--active' : 'tab-btn';
  }

  get paymentsTabClass() {
    return this.isPaymentsTab ? 'tab-btn tab-btn--active' : 'tab-btn';
  }

  get refundsTabClass() {
    return this.isRefundsTab ? 'tab-btn tab-btn--active' : 'tab-btn';
  }

  get bannerClass() {
    return `banner banner--${this.bannerTone}`;
  }

  get selectedMethodRequiresRef() {
    const m = this.paymentMethodsById[this.selectedMethodId];
    return Boolean(m?.requires_reference);
  }

  get selectedReceiptPdfUrl() {
    return this.selectedPayment ? buildApiUrl(`/billing/payments/${this.selectedPayment.id}/pdf/`) : '';
  }

  get receiptIssuedAt() {
    return this.selectedPayment?.received_at
      ? new Date(this.selectedPayment.received_at).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })
      : '—';
  }

  get receiptAllocations() {
    return (this.selectedPayment?.allocations || []).map((allocation) => ({
      ...allocation,
      amountDisplay: `${this.selectedPayment.currency} ${Number(allocation.amount || 0).toFixed(2)}`,
      allocatedAtDisplay: allocation.allocated_at
        ? new Date(allocation.allocated_at).toLocaleDateString()
        : this.receiptIssuedAt,
    }));
  }

  get hasReceiptAllocations() { return this.receiptAllocations.length > 0; }

  get openInvoicesRows() {
    return (this.balanceSummary?.open_invoices || []).map((inv) => ({
      ...inv,
      allocValue: this.allocationInputs[inv.id] ?? '',
    }));
  }

  get hasOpenInvoices() {
    return this.openInvoicesRows.length > 0;
  }

  get formattedPayments() {
    return this.payments.map((p) => ({
      ...p,
      statusTone: p.status === 'completed' ? 'success' : p.status === 'failed' ? 'danger' : 'warning',
      statusLabel: p.status.replace('_', ' ').toUpperCase(),
      hasUnallocated: Number(p.unallocated_amount || 0) > 0 && this.canCollect,
      canRefund: ['completed', 'partially_refunded'].includes(p.status) && this.canRequestRefund,
    }));
  }

  get formattedRefunds() {
    return this.refunds.map((r) => ({
      ...r,
      statusTone: r.status === 'processed' ? 'success' : r.status === 'rejected' ? 'danger' : 'warning',
      statusLabel: r.status.toUpperCase(),
      canAct: r.status === 'requested' && this.canApproveRefund,
    }));
  }

  get allocateModalRows() {
    return this.allocateTargetInvoices.map((inv) => ({
      ...inv,
      allocValue: this.allocateModalInputs[inv.id] ?? '',
    }));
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

  selectTab(event) {
    this.activeTab = event.currentTarget.dataset.tab;
    this.clearBanner();
    if (this.activeTab === 'payments') {
      this.loadPayments();
    } else if (this.activeTab === 'refunds') {
      this.loadRefunds();
    }
  }

  async loadPaymentMethods() {
    try {
      const res = await listPaymentMethods();
      const items = res?.results || res || [];
      this.paymentMethods = items.filter((m) => m.is_active !== false);
      const map = {};
      for (const m of this.paymentMethods) {
        map[m.id] = m;
      }
      this.paymentMethodsById = map;
      if (!this.selectedMethodId && this.paymentMethods.length > 0) {
        this.selectedMethodId = this.paymentMethods[0].id;
      }
    } catch {
      this.paymentMethods = [];
    }
  }

  async loadDailySummary() {
    try {
      this.dailySummary = await getDailySummary(this.summaryDate);
    } catch {
      this.dailySummary = null;
    }
  }

  handleSummaryDateChange(event) {
    this.summaryDate = event.target.value;
    this.loadDailySummary();
  }

  async handlePatientSelect(event) {
    this.selectedPatientId = event.detail?.patientId || '';
    this.allocationInputs = {};
    if (this.selectedPatientId) {
      await this.loadPatientBalance();
    } else {
      this.balanceSummary = null;
    }
  }

  async loadPatientBalance() {
    if (!this.selectedPatientId) return;
    this.isLoading = true;
    try {
      this.balanceSummary = await getPatientBalance(this.selectedPatientId);
    } catch (err) {
      this.setBanner(err.message || 'Failed to load patient balance.', 'danger');
    } finally {
      this.isLoading = false;
    }
  }

  handleMethodChange(event) {
    this.selectedMethodId = event.target.value;
  }

  handleAmountInput(event) {
    this.paymentAmount = event.target.value;
  }

  handleExternalRefInput(event) {
    this.externalReference = event.target.value;
  }

  handleNotesInput(event) {
    this.paymentNotes = event.target.value;
  }

  handleAllocInput(event) {
    const invId = event.currentTarget.dataset.id;
    this.allocationInputs = {
      ...this.allocationInputs,
      [invId]: event.target.value,
    };
  }

  autoAllocate() {
    let remaining = roundMoney(this.paymentAmount);
    if (remaining <= 0) {
      remaining = roundMoney(this.balanceSummary?.outstanding_balance || 0);
      this.paymentAmount = remaining.toFixed(2);
    }
    const next = {};
    for (const inv of this.balanceSummary?.open_invoices || []) {
      if (remaining <= 0) break;
      const due = roundMoney(inv.balance_due);
      const take = Math.min(remaining, due);
      next[inv.id] = take.toFixed(2);
      remaining = roundMoney(remaining - take);
    }
    this.allocationInputs = next;
  }

  async submitCollectPayment() {
    this.clearBanner();
    if (!this.selectedPatientId || !this.selectedMethodId) {
      this.setBanner('Select a patient and payment method.', 'danger');
      return;
    }
    const openMap = {};
    for (const inv of this.balanceSummary?.open_invoices || []) {
      openMap[inv.id] = inv;
    }
    const allocations = Object.entries(this.allocationInputs)
      .filter(([, amt]) => roundMoney(amt) > 0)
      .map(([invoice, amt]) => ({ invoice, amount: roundMoney(amt).toFixed(2) }));

    const check = validatePaymentAllocation(this.paymentAmount, allocations, openMap);
    if (!check.valid) {
      this.setBanner(check.error, 'danger');
      return;
    }

    this.isSaving = true;
    try {
      const created = await collectPayment({
        patient: this.selectedPatientId,
        payment_method: this.selectedMethodId,
        amount: roundMoney(this.paymentAmount).toFixed(2),
        external_reference: this.externalReference.trim(),
        notes: this.paymentNotes.trim(),
        idempotency_key: `ui-pay-${this.selectedPatientId}-${Date.now()}`,
        allocations,
      });
      this.paymentAmount = '';
      this.externalReference = '';
      this.paymentNotes = '';
      this.allocationInputs = {};
      await Promise.all([this.loadPatientBalance(), this.loadDailySummary(), this.loadPayments()]);
      this.selectedPayment = created;
      this.showReceiptModal = true;
      this.setBanner(`Payment collected. Receipt ${created.receipt?.receipt_number} issued.`, 'success');
    } catch (err) {
      this.setBanner(err.message || 'Failed to collect payment.', 'danger', err.fieldErrors || {});
    } finally {
      this.isSaving = false;
    }
  }

  async loadPayments() {
    try {
      const res = await listPayments({ search: this.paymentSearch, page: this.paymentsPage });
      this.payments = res?.results || [];
      this.paymentsCount = res?.count || 0;
    } catch {
      this.payments = [];
    }
  }

  handlePaymentSearch(event) {
    this.paymentSearch = event.target.value;
    this.paymentsPage = 1;
    this.loadPayments();
  }

  async openReceipt(event) {
    const paymentId = event.currentTarget.dataset.id;
    try {
      this.selectedPayment = await getPayment(paymentId);
      this.showReceiptModal = true;
    } catch (err) {
      this.setBanner(err.message || 'Failed to load receipt.', 'danger');
    }
  }

  closeReceiptModal() {
    this.showReceiptModal = false;
  }

  printReceipt() {
    if (!this.selectedPayment) return;
    const receiptEl = this.template.querySelector('.receipt-preview');
    if (!receiptEl) {
      showErrorToast('Receipt preview is not available to print.');
      return;
    }

    const iframe = document.createElement('iframe');
    iframe.style.position = 'fixed';
    iframe.style.right = '0';
    iframe.style.bottom = '0';
    iframe.style.width = '0';
    iframe.style.height = '0';
    iframe.style.border = '0';
    document.body.appendChild(iframe);

    const doc = iframe.contentWindow.document;
    doc.open();
    doc.write(`<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8" />
  <title>Receipt ${this.selectedPayment.receipt?.receipt_number || ''}</title>
  <style>
    @page { size: A4; margin: 16mm; }
    * { box-sizing: border-box; }
    body { margin: 0; font-family: system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif; color: #18232d; background: #ffffff; }
    .receipt-preview { display: grid; gap: 18px; padding: 8px; }
    .receipt-preview__header { display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 2px solid #174b68; padding-bottom: 14px; }
    .receipt-preview__brand { display: flex; align-items: center; gap: 12px; }
    .receipt-preview__brand img { max-height: 44px; max-width: 140px; object-fit: contain; }
    .receipt-preview__brand-mark { display: inline-flex; width: 40px; height: 40px; border-radius: 8px; background: #174b68; color: #fff; align-items: center; justify-content: center; font-weight: 700; }
    .receipt-preview__title { text-align: right; display: grid; gap: 2px; }
    .receipt-preview__title span { font-size: 11px; letter-spacing: 0.12em; color: #667784; font-weight: 700; }
    .receipt-preview__title strong { font-size: 26px; color: #174b68; }
    .receipt-preview__meta { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; background: #f5f8fa; border: 1px solid #d9e1e7; border-radius: 8px; padding: 12px 14px; }
    .receipt-preview__meta span { display: grid; gap: 2px; }
    .receipt-preview__meta small { font-size: 10px; letter-spacing: 0.08em; color: #667784; font-weight: 700; }
    .receipt-status { text-transform: capitalize; }
    .receipt-preview__parties { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
    .receipt-preview__party { border: 1px solid #d9e1e7; border-radius: 8px; padding: 12px 14px; display: grid; gap: 4px; font-size: 13px; }
    .receipt-preview__party h4 { margin: 0 0 4px; font-size: 11px; text-transform: uppercase; letter-spacing: 0.06em; color: #667784; }
    .receipt-preview__charges { display: grid; gap: 8px; }
    .receipt-preview__section-head small { font-size: 10px; letter-spacing: 0.08em; color: #667784; font-weight: 700; }
    .receipt-preview__section-head h4 { margin: 2px 0 0; font-size: 14px; }
    .receipt-preview__table { width: 100%; border-collapse: collapse; border: 1px solid #d9e1e7; }
    .receipt-preview__table th, .receipt-preview__table td { padding: 10px 12px; border-bottom: 1px solid #d9e1e7; text-align: left; font-size: 13px; }
    .receipt-preview__table th { background: #f5f8fa; font-size: 11px; text-transform: uppercase; color: #526270; }
    .receipt-preview__table td small { display: block; color: #667784; font-size: 11px; }
    .num { text-align: right; }
    .receipt-preview__bottom { display: grid; grid-template-columns: 1.4fr 1fr; gap: 16px; align-items: stretch; }
    .receipt-preview__payment-info { border: 1px solid #d9e1e7; border-radius: 8px; padding: 12px 14px; display: grid; gap: 6px; font-size: 13px; }
    .receipt-preview__payment-info h4 { margin: 0 0 4px; font-size: 11px; text-transform: uppercase; color: #667784; }
    .receipt-preview__payment-info p { margin: 0; display: flex; justify-content: space-between; gap: 12px; }
    .receipt-preview__total-card { background: #174b68; color: #ffffff; border-radius: 8px; padding: 16px; display: flex; flex-direction: column; justify-content: center; align-items: flex-end; gap: 4px; }
    .receipt-preview__total-card span { font-size: 12px; text-transform: uppercase; letter-spacing: 0.08em; opacity: 0.85; }
    .receipt-preview__total-card strong { font-size: 24px; }
    .receipt-preview__notes { border-top: 1px solid #d9e1e7; padding-top: 10px; font-size: 13px; }
    .receipt-preview__notes p { margin: 4px 0 0; color: #526270; }
  </style>
</head>
<body>${receiptEl.outerHTML}</body>
</html>`);
    doc.close();

    setTimeout(() => {
      try {
        iframe.contentWindow.focus();
        iframe.contentWindow.print();
      } finally {
        setTimeout(() => iframe.remove(), 2000);
      }
    }, 150);
  }

  async openAllocateModal(event) {
    const paymentId = event.currentTarget.dataset.id;
    try {
      const payment = await getPayment(paymentId);
      const bal = await getPatientBalance(payment.patient);
      this.selectedPayment = payment;
      this.allocateTargetInvoices = bal?.open_invoices || [];
      this.allocateModalInputs = {};
      this.showAllocateModal = true;
    } catch (err) {
      this.setBanner(err.message || 'Failed to load open invoices.', 'danger');
    }
  }

  closeAllocateModal() {
    this.showAllocateModal = false;
  }

  handleAllocateModalInput(event) {
    const invId = event.currentTarget.dataset.id;
    this.allocateModalInputs = {
      ...this.allocateModalInputs,
      [invId]: event.target.value,
    };
  }

  async confirmAllocateModal() {
    const allocations = Object.entries(this.allocateModalInputs)
      .filter(([, amt]) => roundMoney(amt) > 0)
      .map(([invoice, amt]) => ({ invoice, amount: roundMoney(amt).toFixed(2) }));

    if (allocations.length === 0) {
      this.setBanner('Enter at least one allocation amount.', 'danger');
      return;
    }
    this.isSaving = true;
    try {
      await allocatePayment(this.selectedPayment.id, allocations);
      this.showAllocateModal = false;
      await Promise.all([this.loadPayments(), this.loadPatientBalance()]);
      this.setBanner('Payment allocated to selected invoices.', 'success');
    } catch (err) {
      this.setBanner(err.message || 'Allocation failed.', 'danger');
    } finally {
      this.isSaving = false;
    }
  }

  async openRefundModal(event) {
    const paymentId = event.currentTarget.dataset.id;
    try {
      this.selectedPayment = await getPayment(paymentId);
      this.refundAmount = '';
      this.refundReason = '';
      this.showRefundModal = true;
    } catch (err) {
      this.setBanner(err.message || 'Failed to load payment.', 'danger');
    }
  }

  closeRefundModal() {
    this.showRefundModal = false;
  }

  handleRefundAmountInput(event) {
    this.refundAmount = event.target.value;
  }

  handleRefundReasonInput(event) {
    this.refundReason = event.target.value;
  }

  async confirmRefundRequest() {
    if (!this.refundAmount || Number(this.refundAmount) <= 0 || !this.refundReason.trim()) {
      this.setBanner('Enter a positive refund amount and reason.', 'danger');
      return;
    }
    this.isSaving = true;
    try {
      await requestRefund({
        payment: this.selectedPayment.id,
        amount: roundMoney(this.refundAmount).toFixed(2),
        reason: this.refundReason.trim(),
      });
      this.showRefundModal = false;
      await Promise.all([this.loadRefunds(), this.loadPayments()]);
      this.setBanner('Refund request submitted for approval.', 'success');
    } catch (err) {
      this.setBanner(err.message || 'Failed to request refund.', 'danger');
    } finally {
      this.isSaving = false;
    }
  }

  async loadRefunds() {
    try {
      const res = await listRefunds({ status: this.refundStatusFilter });
      this.refunds = res?.results || [];
    } catch {
      this.refunds = [];
    }
  }

  handleRefundStatusFilter(event) {
    this.refundStatusFilter = event.target.value;
    this.loadRefunds();
  }

  async handleApproveRefund(event) {
    const refundId = event.currentTarget.dataset.id;
    this.isSaving = true;
    try {
      await approveRefund(refundId);
      await Promise.all([this.loadRefunds(), this.loadPayments(), this.loadDailySummary()]);
      this.setBanner('Refund approved and processed.', 'success');
    } catch (err) {
      this.setBanner(err.message || 'Failed to approve refund.', 'danger');
    } finally {
      this.isSaving = false;
    }
  }

  openRejectModal(event) {
    this.rejectRefundId = event.currentTarget.dataset.id;
    this.rejectReason = '';
    this.showRejectModal = true;
  }

  closeRejectModal() {
    this.showRejectModal = false;
  }

  handleRejectReasonInput(event) {
    this.rejectReason = event.target.value;
  }

  async confirmRejectRefund() {
    if (!this.rejectReason.trim()) {
      this.setBanner('Rejection reason is required.', 'danger');
      return;
    }
    this.isSaving = true;
    try {
      await rejectRefund(this.rejectRefundId, this.rejectReason.trim());
      this.showRejectModal = false;
      await this.loadRefunds();
      this.setBanner('Refund request rejected.', 'warning');
    } catch (err) {
      this.setBanner(err.message || 'Failed to reject refund.', 'danger');
    } finally {
      this.isSaving = false;
    }
  }
}
