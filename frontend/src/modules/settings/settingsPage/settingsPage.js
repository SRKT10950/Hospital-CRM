import { LightningElement, api, track } from 'lwc';
import { hasPermission } from '../../../services/authService.js';
import {
  SETTINGS_CATEGORIES,
  createSettingsItem,
  listSettingsItems,
  toggleSettingsItemActive,
  updateSettingsItem,
} from '../../../services/settingsService.js';

export default class SettingsPage extends LightningElement {
  @api user = null;

  @track activeCategoryId = SETTINGS_CATEGORIES[0].id;
  @track items = [];
  @track totalCount = 0;
  @track page = 1;
  pageSize = 25;

  @track isLoading = false;
  @track errorMessage = '';
  @track bannerMessage = '';
  @track bannerTone = 'success';

  @track modalOpen = false;
  @track editingItem = null;
  @track formValues = {};
  @track refOptionsMap = {};
  @track formError = '';
  @track isSaving = false;

  connectedCallback() {
    this.loadItems();
  }

  get canManage() {
    return hasPermission(this.user, 'settings.manage');
  }

  get activeCategory() {
    return SETTINGS_CATEGORIES.find((c) => c.id === this.activeCategoryId) || SETTINGS_CATEGORIES[0];
  }

  get categories() {
    return SETTINGS_CATEGORIES.map((c) => ({
      ...c,
      tabClass: c.id === this.activeCategoryId ? 'cat-tab cat-tab--active' : 'cat-tab',
    }));
  }

  get canAdd() {
    return this.canManage && !this.activeCategory.readOnly;
  }

  get rowActionLabel() {
    return this.canManage && !this.activeCategory.readOnly ? 'Edit' : '';
  }

  get hasItems() {
    return this.items.length > 0;
  }

  get tableRows() {
    return this.items.map((item) => ({
      ...item,
      statusLabel: item.is_active === false ? 'Inactive' : 'Active',
    }));
  }

  get bannerClass() {
    return this.bannerTone === 'error' ? 'alert alert--error' : 'alert alert--success';
  }

  get modalTitle() {
    return this.editingItem
      ? `Edit ${this.activeCategory.label}`
      : `Add ${this.activeCategory.label}`;
  }

  get toggleActiveLabel() {
    return this.editingItem?.is_active ? 'Deactivate' : 'Activate';
  }

  get renderedFields() {
    return (this.activeCategory.fields || []).map((f) => {
      const val = this.formValues[f.name] ?? f.defaultValue ?? '';
      const rawOptions = f.options || this.refOptionsMap[f.name] || [];
      return {
        ...f,
        inputId: `cfg-${f.name}`,
        isCheckbox: f.type === 'checkbox',
        isSelect: f.type === 'select',
        checked: Boolean(val),
        value: val,
        selectOptions: rawOptions.map((o) => ({
          value: String(o.value),
          label: o.label,
          selected: String(o.value) === String(val),
        })),
      };
    });
  }

  async loadItems() {
    this.isLoading = true;
    this.errorMessage = '';
    try {
      const data = await listSettingsItems(this.activeCategory.endpoint, {
        page: this.page,
        pageSize: this.pageSize,
      });
      this.items = data.results || [];
      this.totalCount = data.count || 0;
    } catch (err) {
      this.errorMessage = err?.message || 'Failed to load configuration.';
    } finally {
      this.isLoading = false;
    }
  }

  async loadReferenceOptions() {
    const selectFields = (this.activeCategory.fields || []).filter((f) => f.refEndpoint);
    const nextMap = {};
    for (const f of selectFields) {
      try {
        const res = await listSettingsItems(f.refEndpoint, { page: 1, pageSize: 100 });
        nextMap[f.name] = (res.results || []).map((row) => ({
          value: row.id,
          label: row[f.refLabel] || row.name || row.code || row.id,
        }));
      } catch {
        nextMap[f.name] = [];
      }
    }
    this.refOptionsMap = nextMap;
  }

  handleCategorySelect(event) {
    this.activeCategoryId = event.currentTarget.dataset.id;
    this.page = 1;
    this.bannerMessage = '';
    this.loadItems();
  }

  handlePageChange(event) {
    this.page = event.detail.page;
    this.loadItems();
  }

  async openCreateModal() {
    this.editingItem = null;
    const defaults = {};
    for (const f of this.activeCategory.fields || []) {
      defaults[f.name] = f.defaultValue ?? '';
    }
    this.formValues = defaults;
    this.formError = '';
    await this.loadReferenceOptions();
    this.modalOpen = true;
  }

  async handleRowAction(event) {
    const id = event.detail.id;
    const found = this.items.find((i) => String(i.id) === String(id));
    if (!found) return;
    this.editingItem = found;
    const values = {};
    for (const f of this.activeCategory.fields || []) {
      values[f.name] = found[f.name] ?? f.defaultValue ?? '';
    }
    this.formValues = values;
    this.formError = '';
    await this.loadReferenceOptions();
    this.modalOpen = true;
  }

  closeModal() {
    this.modalOpen = false;
    this.editingItem = null;
  }

  handleFieldChange(event) {
    const name = event.target.name;
    const value = event.target.type === 'checkbox' ? event.target.checked : event.target.value;
    this.formValues = { ...this.formValues, [name]: value };
    this.formError = '';
  }

  async handleSubmit(event) {
    if (event) event.preventDefault();
    const payload = { ...this.formValues };
    for (const f of this.activeCategory.fields || []) {
      if (f.required && (payload[f.name] === '' || payload[f.name] === null || payload[f.name] === undefined)) {
        this.formError = `${f.label} is required.`;
        return;
      }
      if (f.type === 'select' && !f.required && payload[f.name] === '') {
        payload[f.name] = null;
      }
    }

    this.isSaving = true;
    this.formError = '';
    try {
      if (this.editingItem) {
        await updateSettingsItem(this.activeCategory.endpoint, this.editingItem.id, payload);
        this.bannerMessage = `${this.activeCategory.label} updated.`;
      } else {
        await createSettingsItem(this.activeCategory.endpoint, payload);
        this.bannerMessage = `${this.activeCategory.label} created.`;
      }
      this.bannerTone = 'success';
      this.modalOpen = false;
      this.loadItems();
    } catch (err) {
      this.formError = err?.message || 'Unable to save configuration.';
    } finally {
      this.isSaving = false;
    }
  }

  async handleToggleActive() {
    if (!this.editingItem) return;
    try {
      await toggleSettingsItemActive(
        this.activeCategory.endpoint,
        this.editingItem.id,
        this.editingItem.is_active,
      );
      this.bannerTone = 'success';
      this.bannerMessage = this.editingItem.is_active ? 'Configuration deactivated.' : 'Configuration activated.';
      this.modalOpen = false;
      this.loadItems();
    } catch (err) {
      this.formError = err?.message || 'Unable to update status.';
    }
  }
}
