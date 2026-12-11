import { LightningElement, api, track } from 'lwc';

export default class LoginForm extends LightningElement {
  @api isSubmitting = false;
  @api errorMessage = '';

  @track username = '';
  @track password = '';
  @track localError = '';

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
