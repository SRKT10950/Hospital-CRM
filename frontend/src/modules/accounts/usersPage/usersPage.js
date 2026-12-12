import { LightningElement, api } from 'lwc';
import { hasPermission } from '../../../services/authService.js';
import { showErrorToast, showSuccessToast } from '../../../services/toastService.js';
import { listSettingsItems } from '../../../services/settingsService.js';
import {
  createUser,
  deactivateUser,
  listRoles,
  listUsers,
  reactivateUser,
  updateUser,
} from '../../../services/userService.js';

export default class UsersPage extends LightningElement {
  @api user = null;

  users = [];
  roles = [];
  departments = [];
  search = '';
  isLoading = false;
  isSaving = false;

  showModal = false;
  editingUserId = '';
  formUsername = '';
  formFullName = '';
  formEmail = '';
  formPassword = '';
  selectedRoleIds = [];
  docDepartmentId = '';
  docSpecialization = '';
  docFee = '0.00';

  connectedCallback() {
    this.loadInitial();
  }

  async loadInitial() {
    await Promise.all([this.loadUsers(), this.loadRoles(), this.loadDepartments()]);
  }

  get canManage() {
    return hasPermission(this.user, 'accounts.manage');
  }

  get isEditMode() {
    return Boolean(this.editingUserId);
  }

  get modalTitle() {
    return this.isEditMode ? `Edit User: ${this.formUsername}` : 'Create Staff User';
  }

  get hasDoctorRoleSelected() {
    const selectedSet = new Set(this.selectedRoleIds);
    return this.roles.some((r) => selectedSet.has(r.id) && r.code.toLowerCase() === 'doctor');
  }

  get roleCheckboxes() {
    const selectedSet = new Set(this.selectedRoleIds);
    return this.roles.map((r) => ({
      ...r,
      checked: selectedSet.has(r.id),
    }));
  }

  get formattedUsers() {
    return this.users.map((u) => ({
      ...u,
      rolesDisplay: (u.roles || []).join(', ') || 'None',
      doctorDisplay: u.doctor_profile ? `${u.doctor_profile.staff_code} (${u.doctor_profile.department_name})` : '—',
      statusLabel: u.is_active ? 'ACTIVE' : 'INACTIVE',
      statusTone: u.is_active ? 'success' : 'danger',
      toggleLabel: u.is_active ? 'Deactivate' : 'Reactivate',
    }));
  }

  async loadUsers() {
    this.isLoading = true;
    try {
      const res = await listUsers({ search: this.search });
      this.users = res?.results || [];
    } catch (err) {
      showErrorToast(err, 'Failed to load users.');
    } finally {
      this.isLoading = false;
    }
  }

  async loadRoles() {
    try {
      const res = await listRoles();
      this.roles = res?.results || res || [];
    } catch {
      this.roles = [];
    }
  }

  async loadDepartments() {
    try {
      const res = await listSettingsItems('/settings/departments/');
      this.departments = res?.results || res || [];
    } catch {
      this.departments = [];
    }
  }

  handleSearch(event) {
    this.search = event.target.value;
    this.loadUsers();
  }

  openCreateModal() {
    this.editingUserId = '';
    this.formUsername = '';
    this.formFullName = '';
    this.formEmail = '';
    this.formPassword = '';
    this.selectedRoleIds = [];
    this.docDepartmentId = this.departments[0]?.id || '';
    this.docSpecialization = '';
    this.docFee = '0.00';
    this.showModal = true;
  }

  openEditModal(event) {
    const id = event.currentTarget.dataset.id;
    const u = this.users.find((item) => item.id === id);
    if (!u) return;
    this.editingUserId = u.id;
    this.formUsername = u.username;
    this.formFullName = u.full_name || '';
    this.formEmail = u.email || '';
    this.formPassword = '';
    this.selectedRoleIds = [...(u.role_ids || [])];
    this.docDepartmentId = u.doctor_profile?.department || this.departments[0]?.id || '';
    this.docSpecialization = u.doctor_profile?.specialization || '';
    this.docFee = u.doctor_profile?.consultation_fee || '0.00';
    this.showModal = true;
  }

  closeModal() {
    this.showModal = false;
  }

  handleField(event) {
    const field = event.currentTarget.dataset.field;
    this[field] = event.target.value;
  }

  handleRoleToggle(event) {
    const roleId = event.currentTarget.dataset.id;
    if (event.target.checked) {
      if (!this.selectedRoleIds.includes(roleId)) {
        this.selectedRoleIds = [...this.selectedRoleIds, roleId];
      }
    } else {
      this.selectedRoleIds = this.selectedRoleIds.filter((id) => id !== roleId);
    }
  }

  async saveUser() {
    this.isSaving = true;
    try {
      const payload = {
        full_name: this.formFullName.trim(),
        email: this.formEmail.trim() || null,
        role_ids: this.selectedRoleIds,
      };
      if (this.hasDoctorRoleSelected) {
        payload.doctor_profile = {
          department: this.docDepartmentId || null,
          specialization: this.docSpecialization.trim(),
          consultation_fee: this.docFee || '0.00',
        };
      }
      if (this.isEditMode) {
        if (this.formPassword) payload.password = this.formPassword;
        await updateUser(this.editingUserId, payload);
        showSuccessToast('User updated.');
      } else {
        payload.username = this.formUsername.trim();
        payload.password = this.formPassword;
        await createUser(payload);
        showSuccessToast('User created.');
      }
      this.showModal = false;
      await this.loadUsers();
    } catch (err) {
      showErrorToast(err, 'Failed to save user.');
    } finally {
      this.isSaving = false;
    }
  }

  async handleToggleActive(event) {
    const id = event.currentTarget.dataset.id;
    const u = this.users.find((item) => item.id === id);
    if (!u) return;
    this.isSaving = true;
    try {
      if (u.is_active) {
        await deactivateUser(id);
        showSuccessToast(`Deactivated ${u.username}.`);
      } else {
        await reactivateUser(id);
        showSuccessToast(`Reactivated ${u.username}.`);
      }
      await this.loadUsers();
    } catch (err) {
      showErrorToast(err, 'Failed to update user status.');
    } finally {
      this.isSaving = false;
    }
  }
}
