import assert from 'node:assert/strict';
import test from 'node:test';

import { calculateAgeFromDob, validatePatientForm } from '../src/services/patientService.js';

test('validatePatientForm requires legal_name and age when DOB is empty', () => {
  const errors = validatePatientForm({ legal_name: '  ', date_of_birth: '', age: '' });
  assert.equal(errors.length, 2);
});

test('validatePatientForm validates phone, email, future DOB, and password length', () => {
  const errors = validatePatientForm({
    legal_name: 'Asha Rao',
    phone: '123',
    email: 'not-an-email',
    date_of_birth: '2099-01-01',
    password: 'short',
  });
  assert.equal(errors.length, 4);
});

test('validatePatientForm accepts valid patient with age and no DOB', () => {
  const errors = validatePatientForm({
    legal_name: 'Asha Rao',
    date_of_birth: '',
    age: '34',
    phone: '+91 9876543210',
    email: 'asha@example.org',
  });
  assert.deepEqual(errors, []);
});

test('calculateAgeFromDob computes exact age', () => {
  const ref = new Date(2026, 11, 11); // 2026-12-11
  assert.equal(calculateAgeFromDob('1990-05-12', ref), '36');
  assert.equal(calculateAgeFromDob('1990-12-25', ref), '35');
});
