import { LightningElement, api, track } from 'lwc';
import {
  bookPublicAppointment,
  getPublicBookingChallenge,
  getPublicBookingOptions,
  requestPublicAppointment,
} from '../../../services/publicBookingService.js';

export default class HomePage extends LightningElement {
  @api branding = null;

  @track bookingOpen = false;
  @track bookingLoading = false;
  @track bookingSubmitting = false;
  @track bookingError = '';
  @track bookingSuccess = '';
  @track bookingDepartments = [];
  @track bookingDoctors = [];
  @track bookingChallenge = '';
  @track bookingChallengeReady = false;
  @track bookingMode = 'returning';
  @track bookingForm = {
    legal_name: '',
    phone: '',
    email: '',
    patient_id: '',
    password: '',
    department: '',
    doctor: '',
    scheduled_at: '',
    website: '',
  };
  _challengeTimer = null;

  disconnectedCallback() {
    if (this._challengeTimer !== null) window.clearTimeout(this._challengeTimer);
  }

  get brandName() {
    // eslint-disable-next-line no-undef
    const envName = typeof __HOSPITAL_DISPLAY_NAME__ !== 'undefined' ? __HOSPITAL_DISPLAY_NAME__ : '';
    return this.branding?.short_name || this.branding?.display_name || envName || 'Hospital';
  }

  get logoUrl() {
    return this.branding?.logo_url || '';
  }

  get phone() {
    return this.branding?.phone || '';
  }

  get phoneHref() {
    return `tel:${this.phone.replace(/[^\d+]/g, '')}`;
  }

  get email() {
    return this.branding?.email || '';
  }

  get emailHref() {
    return `mailto:${this.email}`;
  }

  get address() {
    return this.branding?.address || '';
  }

  get hasContactDetails() {
    return Boolean(this.phone || this.email || this.address);
  }

  get appointmentHref() {
    return '#booking';
  }

  get appointmentLabel() {
    return 'Book OPD appointment';
  }

  get doctorOptions() {
    if (!this.bookingForm.department) return [];
    return this.bookingDoctors
      .filter((doctor) => doctor.department_id === this.bookingForm.department)
      .map((doctor) => ({ ...doctor, selected: doctor.id === this.bookingForm.doctor }));
  }

  get departmentOptions() {
    return this.bookingDepartments.map((department) => ({
      ...department,
      selected: department.id === this.bookingForm.department,
    }));
  }

  get departmentPlaceholderSelected() {
    return !this.bookingForm.department;
  }

  get doctorPlaceholderSelected() {
    return !this.bookingForm.doctor;
  }

  get doctorDisabled() {
    return !this.bookingForm.department;
  }

  get bookingSubmitDisabled() {
    return this.bookingSubmitting || !this.bookingChallenge || !this.bookingChallengeReady;
  }

  get isNewPatient() { return this.bookingMode === 'new'; }

  get isReturningPatient() { return this.bookingMode === 'returning'; }

  get newPatientTabClass() { return this.isNewPatient ? 'booking-mode booking-mode--active' : 'booking-mode'; }

  get returningPatientTabClass() { return this.isReturningPatient ? 'booking-mode booking-mode--active' : 'booking-mode'; }

  selectBookingMode(event) {
    this.bookingMode = event.currentTarget.dataset.mode;
    this.bookingError = '';
  }

  get minAppointmentDateTime() {
    return this.localDateTimeValue(Date.now() + 5 * 60 * 1000);
  }

  get maxAppointmentDateTime() {
    return this.localDateTimeValue(Date.now() + 90 * 24 * 60 * 60 * 1000);
  }

  localDateTimeValue(timestamp) {
    const date = new Date(timestamp);
    date.setMinutes(date.getMinutes() - date.getTimezoneOffset());
    return date.toISOString().slice(0, 16);
  }

  handleStaffLogin() {
    this.dispatchEvent(new CustomEvent('stafflogin'));
  }

  async openBooking() {
    this.bookingOpen = true;
    this.bookingLoading = true;
    this.bookingError = '';
    this.bookingSuccess = '';
    try {
      const [options, challenge] = await Promise.all([
        getPublicBookingOptions(),
        getPublicBookingChallenge(),
      ]);
      this.bookingDepartments = options.departments || [];
      this.bookingDoctors = options.doctors || [];
      this.setBookingChallenge(challenge.challenge || '');
    } catch (err) {
      this.bookingError = err?.message || 'Online booking is temporarily unavailable. Please contact the hospital.';
    } finally {
      this.bookingLoading = false;
    }
  }

  closeBooking() {
    this.bookingOpen = false;
    this.bookingError = '';
    this.bookingSuccess = '';
    if (this._challengeTimer !== null) window.clearTimeout(this._challengeTimer);
    this._challengeTimer = null;
    this.bookingChallengeReady = false;
  }

  stopDialogClick(event) {
    event.stopPropagation();
  }

  setBookingChallenge(token) {
    if (this._challengeTimer !== null) window.clearTimeout(this._challengeTimer);
    this.bookingChallenge = token;
    this.bookingChallengeReady = false;
    this._challengeTimer = token
      ? window.setTimeout(() => {
        this.bookingChallengeReady = true;
        this._challengeTimer = null;
      }, 2200)
      : null;
  }

  handleBookingField(event) {
    const field = event.target.dataset.field;
    if (!field) return;
    this.bookingForm = { ...this.bookingForm, [field]: event.target.value };
    if (field === 'department') this.bookingForm.doctor = '';
    this.bookingError = '';
  }

  async handleBookingSubmit(event) {
    event.preventDefault();
    if (!event.currentTarget.reportValidity()) return;
    this.bookingSubmitting = true;
    this.bookingError = '';
    try {
      const payload = {
        ...this.bookingForm,
        doctor: this.bookingForm.doctor || null,
        scheduled_at: new Date(this.bookingForm.scheduled_at).toISOString(),
        challenge: this.bookingChallenge,
      };
      const result = this.isNewPatient
        ? await requestPublicAppointment(payload)
        : await bookPublicAppointment(payload);
      this.bookingSuccess = result.message || (this.isNewPatient ? 'Your request has been received.' : 'Your appointment has been booked.');
      this.bookingForm = { ...this.bookingForm, legal_name: '', phone: '', email: '', patient_id: '', password: '', website: '' };
    } catch (err) {
      this.bookingError = err?.status === 429
        ? 'Too many booking attempts. Please wait before trying again.'
        : err?.message || 'We could not complete the booking. Please review your details or contact reception.';
      if (err?.requestId) this.bookingError += ` (Reference: ${err.requestId})`;
      try {
        const nextChallenge = await getPublicBookingChallenge();
        this.setBookingChallenge(nextChallenge.challenge || '');
      } catch {
        this.setBookingChallenge('');
      }
    } finally {
      this.bookingSubmitting = false;
    }
  }
}
