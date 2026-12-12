import { LightningElement, api, track } from 'lwc';

export default class LayoutShell extends LightningElement {
  @api routes = [];
  @api currentPath = '/';
  @api pageTitle = 'Dashboard';
  @api user = null;
  @api branding = null;
  @api isLoggingOut = false;

  @track mobileNavOpen = false;

  get brandTitle() {
    // eslint-disable-next-line no-undef
    const envName = typeof __HOSPITAL_DISPLAY_NAME__ !== 'undefined' ? __HOSPITAL_DISPLAY_NAME__ : '';
    return this.branding?.short_name || this.branding?.display_name || envName || 'Hospital Portal';
  }

  get logoUrl() {
    return this.branding?.logo_url || '';
  }

  get shellClass() {
    return this.mobileNavOpen ? 'shell shell--nav-open' : 'shell';
  }

  get navItems() {
    const active = (this.currentPath || '/').replace(/\/+$/, '') || '/';
    let previousGroup = '';
    return (this.routes || []).map((route) => {
      const isCurrent = route.path === active;
      const showGroup = route.group !== previousGroup;
      previousGroup = route.group;
      return {
        ...route,
        showGroup,
        linkClass: isCurrent ? 'nav-link nav-link--active' : 'nav-link',
        ariaCurrent: isCurrent ? 'page' : null,
      };
    });
  }

  get displayName() {
    if (!this.user) {
      return '';
    }
    return this.user.full_name || this.user.username || 'Staff';
  }

  get userInitials() {
    const words = this.displayName.trim().split(/\s+/).filter(Boolean);
    if (!words.length) return 'ST';
    return words.slice(0, 2).map((word) => word[0]).join('').toUpperCase();
  }

  get roleSummary() {
    if (!this.user) {
      return '';
    }
    if (this.user.is_superuser) {
      return 'Administrator';
    }
    if (Array.isArray(this.user.roles) && this.user.roles.length > 0) {
      return this.user.roles.join(', ');
    }
    return 'Staff';
  }

  toggleMobileNav() {
    this.mobileNavOpen = !this.mobileNavOpen;
  }

  closeMobileNav() {
    this.mobileNavOpen = false;
  }

  handleNavClick(event) {
    event.preventDefault();
    const path = event.currentTarget.dataset.path;
    this.mobileNavOpen = false;
    this.dispatchEvent(new CustomEvent('navigate', { detail: { path } }));
  }

  handleLogoutClick() {
    this.dispatchEvent(new CustomEvent('logout'));
  }
}
