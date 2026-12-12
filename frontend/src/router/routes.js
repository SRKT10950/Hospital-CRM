import { hasPermission } from '../services/authService.js';

export const ROUTES = [
  {
    id: 'dashboard',
    path: '/',
    label: 'Overview',
    group: 'Workspace',
    icon: '◫',
    requiredPermission: null,
  },
  {
    id: 'patients',
    path: '/patients',
    label: 'Patients',
    group: 'Care delivery',
    icon: '♙',
    requiredPermission: 'patients.view',
  },
  {
    id: 'reception',
    path: '/reception',
    label: 'Reception',
    group: 'Care delivery',
    icon: '⌂',
    requiredPermission: 'reception.view',
  },
  {
    id: 'opd',
    path: '/opd',
    label: 'OPD',
    group: 'Care delivery',
    icon: '⊙',
    requiredPermission: 'opd.view',
  },
  {
    id: 'doctor',
    path: '/doctor',
    label: 'Doctor Portal',
    group: 'Care delivery',
    icon: '✚',
    requiredPermission: 'doctor.view',
  },
  {
    id: 'invoices',
    path: '/invoices',
    label: 'Invoices',
    group: 'Revenue cycle',
    icon: '▤',
    requiredPermission: 'invoices.view',
  },
  {
    id: 'billing',
    path: '/billing',
    label: 'Billing & Payments',
    group: 'Revenue cycle',
    icon: '◉',
    requiredPermission: 'billing.view',
  },
  {
    id: 'ipd',
    path: '/ipd',
    label: 'IPD',
    group: 'Inpatient care',
    icon: '▣',
    requiredPermission: 'ipd.view',
  },
  {
    id: 'discharge',
    path: '/discharge',
    label: 'Discharge',
    group: 'Inpatient care',
    icon: '↗',
    requiredPermission: 'discharge.view',
  },
  {
    id: 'patient_record',
    path: '/patient-record',
    label: 'Clinical Records',
    group: 'Inpatient care',
    icon: '▱',
    requiredPermission: 'patient_record.view',
  },
  {
    id: 'users',
    path: '/users',
    label: 'Users & Roles',
    group: 'Administration',
    icon: '◉',
    requiredPermission: 'accounts.view',
  },
  {
    id: 'settings',
    path: '/settings',
    label: 'System Settings',
    group: 'Administration',
    icon: '⚙',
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
