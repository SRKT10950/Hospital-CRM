import { LightningElement, api } from 'lwc';
import { hasPermission } from '../../../services/authService.js';
import {
  showErrorToast,
  showInfoToast,
  showSuccessToast,
  showWarningToast,
} from '../../../services/toastService.js';
import {
  getPatientTimeline,
  listPatientDocuments,
  uploadPatientDocument,
} from '../../../services/patientRecordService.js';

export default class PatientRecordPage extends LightningElement {
  @api user = null;

  selectedPatientId = '';
  patient = null;
  permittedSections = [];
  activeSection = 'all';
  dateFrom = '';
  dateTo = '';
  purpose = 'care_delivery';
  page = 1;
  pageSize = 20;
  totalCount = 0;
  hasNext = false;
  timelineItems = [];
  documents = [];

  isLoading = false;
  isSaving = false;
  bannerMessage = '';
  bannerTone = 'info';

  // Upload document modal
  showUploadModal = false;
  docTitle = '';
  docType = 'other';
  docSensitivity = 'standard';
  selectedFile = null;

  get canUploadDocs() {
    return hasPermission(this.user, 'patient_record.manage_documents');
  }

  get hasPatient() {
    return Boolean(this.patient);
  }

  get bannerClass() {
    return `banner banner--${this.bannerTone}`;
  }

  get sectionTabs() {
    const tabs = [{ id: 'all', label: 'All Permitted' }];
    const labels = {
      opd: 'OPD',
      ipd: 'IPD',
      discharge: 'Discharge',
      billing: 'Billing & Invoices',
      documents: 'Documents',
    };
    for (const sec of this.permittedSections) {
      tabs.push({
        id: sec,
        label: labels[sec] || sec,
        btnClass: this.activeSection === sec ? 'tab-btn tab-btn--active' : 'tab-btn',
      });
    }
    tabs[0].btnClass = this.activeSection === 'all' ? 'tab-btn tab-btn--active' : 'tab-btn';
    return tabs;
  }

  get isDocumentsSection() {
    return this.activeSection === 'documents';
  }

  get hasPrevPage() {
    return this.page > 1;
  }

  get formattedTimeline() {
    return this.timelineItems.map((item) => ({
      ...item,
      timeDisplay: item.timestamp ? new Date(item.timestamp).toLocaleString() : '',
      sectionLabel: item.section.toUpperCase(),
      tone:
        item.section === 'opd'
          ? 'info'
          : item.section === 'ipd'
            ? 'warning'
            : item.section === 'discharge'
              ? 'success'
              : 'neutral',
    }));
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

  async handlePatientSelect(event) {
    this.selectedPatientId = event.detail?.patientId || '';
    this.page = 1;
    this.activeSection = 'all';
    this.clearBanner();
    if (!this.selectedPatientId) {
      this.patient = null;
      this.timelineItems = [];
      this.documents = [];
      return;
    }
    await this.loadChart();
  }

  async loadChart() {
    if (!this.selectedPatientId) return;
    this.isLoading = true;
    try {
      const sections = this.activeSection === 'all' ? [] : [this.activeSection];
      const [tlRes, docRes] = await Promise.all([
        getPatientTimeline(this.selectedPatientId, {
          sections,
          dateFrom: this.dateFrom,
          dateTo: this.dateTo,
          page: this.page,
          pageSize: this.pageSize,
          purpose: this.purpose,
        }),
        listPatientDocuments(this.selectedPatientId).catch(() => ({ results: [] })),
      ]);
      this.patient = tlRes.patient;
      this.permittedSections = tlRes.permitted_sections || [];
      this.timelineItems = tlRes.results || [];
      this.totalCount = tlRes.total_count || 0;
      this.hasNext = Boolean(tlRes.has_next);
      this.documents = docRes?.results || [];
    } catch (err) {
      this.setBanner(err.message || 'Failed to load patient record.', 'danger');
    } finally {
      this.isLoading = false;
    }
  }

  selectSection(event) {
    this.activeSection = event.currentTarget.dataset.section;
    this.page = 1;
    this.loadChart();
  }

  handleFilterChange(event) {
    const field = event.currentTarget.dataset.field;
    this[field] = event.target.value;
    this.page = 1;
    this.loadChart();
  }

  handlePrevPage() {
    if (this.page > 1) {
      this.page -= 1;
      this.loadChart();
    }
  }

  handleNextPage() {
    if (this.hasNext) {
      this.page += 1;
      this.loadChart();
    }
  }

  printChart() {
    window.print();
  }

  openUploadModal() {
    this.docTitle = '';
    this.docType = 'other';
    this.docSensitivity = 'standard';
    this.selectedFile = null;
    this.showUploadModal = true;
  }

  closeUploadModal() {
    this.showUploadModal = false;
  }

  handleDocField(event) {
    const field = event.currentTarget.dataset.field;
    this[field] = event.target.value;
  }

  handleFileChange(event) {
    this.selectedFile = event.target.files?.[0] || null;
  }

  async submitUpload() {
    if (!this.docTitle.trim() || !this.selectedFile) {
      this.setBanner('Enter a document title and choose a file.', 'danger');
      return;
    }
    this.isSaving = true;
    try {
      const formData = new FormData();
      formData.append('title', this.docTitle.trim());
      formData.append('document_type', this.docType);
      formData.append('sensitivity', this.docSensitivity);
      formData.append('file', this.selectedFile);
      await uploadPatientDocument(this.selectedPatientId, formData);
      this.showUploadModal = false;
      await this.loadChart();
      this.setBanner('Document uploaded to private storage.', 'success');
    } catch (err) {
      this.setBanner(err.message || 'Failed to upload document.', 'danger');
    } finally {
      this.isSaving = false;
    }
  }
}
