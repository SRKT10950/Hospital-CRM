import { LightningElement, track } from 'lwc';
import { setUnauthorizedHandler } from '../../../services/apiClient.js';
import {
  getCurrentUser,
  getHealthStatus,
  hasPermission,
  login,
  logout,
} from '../../../services/authService.js';
import { getCurrentPath, navigate, subscribeRouteChange } from '../../../router/router.js';
import { getVisibleRoutes, matchRoute } from '../../../router/routes.js';
import { applyBrandingToDocument, fetchPublicBranding } from '../../../services/brandingService.js';

const DASHBOARD_DESCRIPTIONS = {
  patients: 'Search the patient registry and maintain complete demographic records.',
  reception: 'Coordinate arrivals, check-ins, and patient flow through the hospital.',
  opd: "Review today's outpatient queue and manage consultation encounters.",
  doctor: 'Open your assigned patient charts and document clinical care.',
  ipd: 'Manage admissions, bed assignments, inpatient vitals, and daily charges.',
  patient_record: 'Review the permitted longitudinal timeline and patient documents.',
  invoices: 'Prepare and track patient invoices across care services.',
  billing: 'Post payments and review balances across the revenue cycle.',
  discharge: 'Coordinate discharge readiness, summaries, and follow-up.',
  users: 'Manage staff accounts, roles, and access to hospital workflows.',
  settings: 'Configure departments, services, wards, beds, and hospital defaults.',
};

export default class Root extends LightningElement {
  @track isBootstrapping = true;
  @track user = null;
  @track currentPath = '/';
  @track isLoggingIn = false;
  @track isLoggingOut = false;
  @track loginError = '';

  @track healthLoading = false;
  @track healthData = null;
  @track healthError = '';
  @track branding = null;

  _unsubscribeRoute = null;

  connectedCallback() {
    this.currentPath = getCurrentPath();
    this._unsubscribeRoute = subscribeRouteChange((path) => {
      this.currentPath = path;
    });

    setUnauthorizedHandler(() => {
      this.user = null;
      this.loginError = 'Your session has expired. Please sign in again.';
    });

    this.loadBranding();
    this.bootstrapSession();
  }

  async loadBranding() {
    try {
      const data = await fetchPublicBranding();
      this.branding = data;
      applyBrandingToDocument(data);
    } catch {
      // Non-fatal; fallback tokens remain active
    }
  }

  disconnectedCallback() {
    if (this._unsubscribeRoute) {
      this._unsubscribeRoute();
      this._unsubscribeRoute = null;
    }
    setUnauthorizedHandler(null);
  }

  async bootstrapSession() {
    this.isBootstrapping = true;
    try {
      this.user = await getCurrentUser();
      this.loadHealth();
    } catch {
      this.user = null;
    } finally {
      this.isBootstrapping = false;
    }
  }

  async loadHealth() {
    this.healthLoading = true;
    this.healthError = '';
    try {
      this.healthData = await getHealthStatus();
    } catch (err) {
      this.healthError = err?.message || 'Unable to reach backend health endpoint.';
    } finally {
      this.healthLoading = false;
    }
  }

  get isUnauthenticated() {
    return !this.isBootstrapping && !this.user;
  }

  get showPublicHome() {
    return this.isUnauthenticated && this.currentPath !== '/login';
  }

  get visibleRoutes() {
    return getVisibleRoutes(this.user);
  }

  get dashboardName() {
    return this.user?.full_name || this.user?.username || 'care team';
  }

  get dashboardLinks() {
    return this.visibleRoutes
      .filter((route) => route.id !== 'dashboard')
      .map((route) => ({ ...route, description: DASHBOARD_DESCRIPTIONS[route.id] || 'Open this hospital workspace.' }));
  }

  get dashboardWorkspaceCount() {
    return this.dashboardLinks.length;
  }

  get activeRoute() {
    return matchRoute(this.currentPath);
  }

  get isDashboard() {
    return this.activeRoute?.id === 'dashboard';
  }

  get isPatientsRoute() {
    return this.activeRoute?.id === 'patients' && this.hasRouteAccess;
  }

  get isReceptionRoute() {
    return this.activeRoute?.id === 'reception' && this.hasRouteAccess;
  }

  get isOpdRoute() {
    return this.activeRoute?.id === 'opd' && this.hasRouteAccess;
  }

  get isDoctorRoute() {
    return this.activeRoute?.id === 'doctor' && this.hasRouteAccess;
  }

  get isInvoicesRoute() {
    return this.activeRoute?.id === 'invoices' && this.hasRouteAccess;
  }

  get isBillingRoute() {
    return this.activeRoute?.id === 'billing' && this.hasRouteAccess;
  }

  get isIpdRoute() {
    return this.activeRoute?.id === 'ipd' && this.hasRouteAccess;
  }

  get isDischargeRoute() {
    return this.activeRoute?.id === 'discharge' && this.hasRouteAccess;
  }

  get isPatientRecordRoute() {
    return this.activeRoute?.id === 'patient_record' && this.hasRouteAccess;
  }

  get isUsersRoute() {
    return this.activeRoute?.id === 'users' && this.hasRouteAccess;
  }

  get isSettingsRoute() {
    return this.activeRoute?.id === 'settings' && this.hasRouteAccess;
  }

  get hasRouteAccess() {
    if (!this.activeRoute) {
      return false;
    }
    return hasPermission(this.user, this.activeRoute.requiredPermission);
  }

  get displayName() {
    // eslint-disable-next-line no-undef
    const envName = typeof __HOSPITAL_DISPLAY_NAME__ !== 'undefined' ? __HOSPITAL_DISPLAY_NAME__ : '';
    return this.branding?.display_name || envName || 'Hospital Portal';
  }

  get bootstrapMessage() {
    return `Initializing ${this.displayName}...`;
  }

  get pageTitle() {
    if (this.activeRoute && this.hasRouteAccess) {
      return this.activeRoute.label;
    }
    return this.displayName;
  }

  get healthStatusLabel() {
    return this.healthData?.status === 'ok' ? 'Healthy' : 'Degraded';
  }

  get healthTone() {
    return this.healthData?.status === 'ok' ? 'success' : 'warning';
  }

  get rolesDisplay() {
    if (!this.user) {
      return 'None';
    }
    if (this.user.is_superuser) {
      return 'Superuser';
    }
    return Array.isArray(this.user.roles) && this.user.roles.length > 0
      ? this.user.roles.join(', ')
      : 'None assigned';
  }

  get permissionCount() {
    if (!this.user) {
      return 0;
    }
    if (this.user.is_superuser) {
      return 'All';
    }
    return Array.isArray(this.user.permissions) ? this.user.permissions.length : 0;
  }

  async handleLogin(event) {
    const { username, password } = event.detail;
    this.isLoggingIn = true;
    this.loginError = '';
    try {
      this.user = await login(username, password);
      if (this.currentPath === '/login') navigate('/');
      this.loadHealth();
    } catch (err) {
      this.loginError = err?.message || 'Sign in failed. Please check your credentials.';
    } finally {
      this.isLoggingIn = false;
    }
  }

  async handleLogout() {
    this.isLoggingOut = true;
    try {
      await logout();
    } finally {
      this.user = null;
      this.healthData = null;
      this.isLoggingOut = false;
      navigate('/');
    }
  }

  handleNavigate(event) {
    navigate(event.detail.path);
  }

  handleStaffLogin() {
    navigate('/login');
  }

  handleDashboardNavigate(event) {
    event.preventDefault();
    navigate(event.currentTarget.dataset.path);
  }
}
