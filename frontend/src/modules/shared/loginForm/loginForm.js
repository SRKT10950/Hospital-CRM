import { LightningElement, api, track } from 'lwc';

export default class LoginForm extends LightningElement {
  @api branding = null;
  @api isSubmitting = false;
  @api errorMessage = '';

  @track username = '';
  @track password = '';
  @track localError = '';

  get brandName() {
    // eslint-disable-next-line no-undef
    const envName = typeof __HOSPITAL_DISPLAY_NAME__ !== 'undefined' ? __HOSPITAL_DISPLAY_NAME__ : '';
    return this.branding?.short_name || this.branding?.display_name || envName || 'Hospital Portal';
  }

  get logoUrl() {
    return this.branding?.logo_url || '';
  }

  get pageStyle() {
    if (this.branding?.login_background_url) {
      return `background-image: linear-gradient(rgb(18 56 78 / 65%), rgb(18 56 78 / 65%)), url('${this.branding.login_background_url}'); background-size: cover; background-position: center;`;
    }
    return '';
  }

  get displayError() {
    return this.localError || this.errorMessage;
  }

  handleUsernameInput(event) {
    this.username = event.target.value;
    this.localError = '';
  }

  handlePasswordInput(event) {
    this.password = event.target.value;
    this.localError = '';
  }

  handleSubmit(event) {
    event.preventDefault();
    const trimmedUser = this.username.trim();
    if (!trimmedUser || !this.password) {
      this.localError = 'Please enter both username and password.';
      return;
    }
    this.dispatchEvent(
      new CustomEvent('login', {
        detail: {
          username: trimmedUser,
          password: this.password,
        },
      }),
    );
  }
}
