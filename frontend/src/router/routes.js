import { hasPermission } from '../services/authService.js';

export const ROUTES = [
  {
    id: 'dashboard',
    path: '/',
    label: 'Dashboard',
    requiredPermission: null,
  },
  {
    id: 'patients',
    path: '/patients',
    label: 'Patient Master',
    requiredPermission: 'patients.view',
  },
  {
    id: 'reception',
    path: '/reception',
    label: 'Reception',
    requiredPermission: 'reception.view',
  },
  {
    id: 'opd',
    path: '/opd',
    label: 'OPD',
    requiredPermission: 'opd.view',
  },
  {
    id: 'doctor',
    path: '/doctor',
    label: 'Doctor Portal',
    requiredPermission: 'doctor.view',
  },
  {
    id: 'invoices',
    path: '/invoices',
    label: 'Invoices',
    requiredPermission: 'invoices.view',
  },
  {
    id: 'billing',
    path: '/billing',
    label: 'Billing & Payments',
    requiredPermission: 'billing.view',
  },
  {
    id: 'ipd',
    path: '/ipd',
    label: 'IPD',
    requiredPermission: 'ipd.view',
  },
  {
    id: 'discharge',
    path: '/discharge',
    label: 'Discharge',
    requiredPermission: 'discharge.view',
  },
  {
    id: 'patient_record',
    path: '/patient-record',
    label: 'Patient Record',
    requiredPermission: 'patient_record.view',
  },
  {
    id: 'users',
    path: '/users',
    label: 'Users & Roles',
    requiredPermission: 'accounts.view',
  },
  {
    id: 'settings',
    path: '/settings',
    label: 'System Settings',
    requiredPermission: 'settings.manage',
  },
];

export function getVisibleRoutes(user) {
  return ROUTES.filter((route) => hasPermission(user, route.requiredPermission));
}

export function matchRoute(pathname) {
  const clean = (pathname || '/').replace(/\/+$/, '') || '/';
  return ROUTES.find((route) => route.path === clean) || null;
}
