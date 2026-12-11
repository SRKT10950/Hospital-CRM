import assert from 'node:assert/strict';
import test from 'node:test';

import { ApiError, parseErrorPayload } from '../src/services/apiClient.js';
import { hasPermission } from '../src/services/authService.js';
import { getVisibleRoutes, matchRoute } from '../src/router/routes.js';

test('parseErrorPayload maps structured backend error envelope', () => {
  const err = parseErrorPayload(401, {
    error: {
      code: 'not_authenticated',
      message: 'Authentication credentials were not provided.',
      details: null,
      request_id: 'req-123',
    },
  });

  assert.ok(err instanceof ApiError);
  assert.equal(err.status, 401);
  assert.equal(err.code, 'not_authenticated');
  assert.equal(err.requestId, 'req-123');
});

test('parseErrorPayload expands generic Validation failed message into field details', () => {
  const err = parseErrorPayload(400, {
    error: {
      code: 'validation_error',
      message: 'Validation failed.',
      details: {
        amount: ['Amount must be greater than zero.'],
        external_reference: 'External reference is required for UPI.',
      },
      request_id: 'req-456',
    },
  });

  assert.equal(err.fieldErrors.amount, 'Amount must be greater than zero.');
  assert.equal(err.fieldErrors.external_reference, 'External reference is required for UPI.');
  assert.match(err.message, /Amount must be greater than zero/);
  assert.match(err.message, /External reference is required for UPI/);
});

test('hasPermission enforces permissions and superuser bypass', () => {
  assert.equal(hasPermission(null, null), false);
  assert.equal(hasPermission({ is_superuser: false, permissions: [] }, null), true);
  assert.equal(
    hasPermission({ is_superuser: false, permissions: ['patients.view'] }, 'patients.view'),
    true,
  );
  assert.equal(
    hasPermission({ is_superuser: false, permissions: ['patients.view'] }, 'billing.view'),
    false,
  );
  assert.equal(hasPermission({ is_superuser: true, permissions: [] }, 'billing.view'), true);
});

test('getVisibleRoutes filters navigation items by user permissions', () => {
  const receptionist = {
    is_superuser: false,
    permissions: ['patients.view', 'reception.view'],
  };
  const visible = getVisibleRoutes(receptionist).map((r) => r.id);
  assert.deepEqual(visible, ['dashboard', 'patients', 'reception']);

  const admin = { is_superuser: true, permissions: [] };
  assert.ok(getVisibleRoutes(admin).some((r) => r.id === 'settings'));
});

test('matchRoute resolves known paths and returns null for unknown paths', () => {
  assert.equal(matchRoute('/')?.id, 'dashboard');
  assert.equal(matchRoute('/patients/')?.id, 'patients');
  assert.equal(matchRoute('/nonexistent'), null);
});
