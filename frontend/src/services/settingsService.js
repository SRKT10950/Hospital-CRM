import { apiRequest } from './apiClient.js';

export const SETTINGS_CATEGORIES = [
  {
    id: 'hospitals',
    label: 'Hospital Profile',
    endpoint: '/settings/hospitals/',
    columns: [
      { label: 'Code', fieldName: 'code' },
      { label: 'Display Name', fieldName: 'display_name' },
      { label: 'Currency', fieldName: 'currency' },
      { label: 'Inactivity (Yrs)', fieldName: 'patient_inactivity_years' },
      { label: 'Status', fieldName: 'statusLabel' },
    ],
    fields: [
      { name: 'code', label: 'Code', type: 'text', required: true },
      { name: 'legal_name', label: 'Legal Name', type: 'text', required: true },
      { name: 'display_name', label: 'Display Name', type: 'text', required: true },
      { name: 'short_name', label: 'Short Name', type: 'text' },
      { name: 'browser_title', label: 'Browser Title', type: 'text' },
      { name: 'registration_number', label: 'Registration Number', type: 'text' },
      { name: 'gstin', label: 'GSTIN / Tax ID', type: 'text' },
      { name: 'timezone', label: 'Timezone', type: 'text', defaultValue: 'Asia/Kolkata' },
      { name: 'currency', label: 'Currency', type: 'text', defaultValue: 'INR', required: true },
      { name: 'primary_color', label: 'Primary Color (#hex)', type: 'text', defaultValue: '#1f6688' },
      { name: 'secondary_color', label: 'Secondary Color (#hex)', type: 'text', defaultValue: '#174b68' },
      { name: 'accent_color', label: 'Accent Color (#hex)', type: 'text', defaultValue: '#167d78' },
      { name: 'patient_inactivity_years', label: 'Patient Inactivity (Years)', type: 'number', defaultValue: '2', required: true },
      { name: 'phone', label: 'Phone', type: 'text' },
      { name: 'email', label: 'Email', type: 'email' },
      { name: 'address', label: 'Address', type: 'text' },
      { name: 'pdf_header_text', label: 'PDF Header Note', type: 'text' },
      { name: 'pdf_footer_text', label: 'PDF Footer Note', type: 'text' },
    ],
  },
  {
    id: 'departments',
    label: 'Departments',
    endpoint: '/settings/departments/',
    columns: [
      { label: 'Code', fieldName: 'code' },
      { label: 'Name', fieldName: 'name' },
      { label: 'Hospital', fieldName: 'hospital_name' },
      { label: 'Status', fieldName: 'statusLabel' },
    ],
    fields: [
      { name: 'hospital', label: 'Hospital', type: 'select', refEndpoint: '/settings/hospitals/', refLabel: 'display_name', required: true },
      { name: 'code', label: 'Department Code', type: 'text', required: true },
      { name: 'name', label: 'Department Name', type: 'text', required: true },
    ],
  },
  {
    id: 'doctors',
    label: 'Doctors & Fees',
    endpoint: '/settings/doctors/',
    columns: [
      { label: 'Staff Code', fieldName: 'staff_code' },
      { label: 'Full Name', fieldName: 'full_name' },
      { label: 'Department', fieldName: 'department_name' },
      { label: 'Consultation Fee', fieldName: 'consultation_fee' },
      { label: 'Status', fieldName: 'statusLabel' },
    ],
    fields: [
      { name: 'department', label: 'Department', type: 'select', refEndpoint: '/settings/departments/', refLabel: 'name', required: true },
      { name: 'staff_code', label: 'Staff Code', type: 'text', required: true },
      { name: 'full_name', label: 'Full Name', type: 'text', required: true },
      { name: 'specialization', label: 'Specialization', type: 'text' },
      { name: 'consultation_fee', label: 'Consultation Fee', type: 'number', defaultValue: '0.00', required: true },
      { name: 'revisit_duration', label: 'Free Revisit Duration', type: 'number', defaultValue: '0' },
      { name: 'revisit_unit', label: 'Revisit Unit (days/weeks/months)', type: 'text', defaultValue: 'days' },
      { name: 'revisit_effective_date', label: 'Revisit Effective Date (YYYY-MM-DD)', type: 'text' },
    ],
  },
  {
    id: 'tax-codes',
    label: 'Tax Codes',
    endpoint: '/settings/tax-codes/',
    columns: [
      { label: 'Code', fieldName: 'code' },
      { label: 'Name', fieldName: 'name' },
      { label: 'Rate (%)', fieldName: 'rate_percent' },
      { label: 'Status', fieldName: 'statusLabel' },
    ],
    fields: [
      { name: 'code', label: 'Tax Code', type: 'text', required: true },
      { name: 'name', label: 'Name', type: 'text', required: true },
      { name: 'rate_percent', label: 'Rate (%)', type: 'number', defaultValue: '0.00', required: true },
    ],
  },
  {
    id: 'services',
    label: 'Service Catalogue',
    endpoint: '/settings/services/',
    columns: [
      { label: 'Code', fieldName: 'code' },
      { label: 'Service Name', fieldName: 'name' },
      { label: 'Category', fieldName: 'category' },
      { label: 'Base Fee', fieldName: 'base_fee' },
      { label: 'Status', fieldName: 'statusLabel' },
    ],
    fields: [
      { name: 'code', label: 'Service Code', type: 'text', required: true },
      { name: 'name', label: 'Service Name', type: 'text', required: true },
      {
        name: 'category',
        label: 'Category',
        type: 'select',
        defaultValue: 'consultation',
        options: [
          { value: 'consultation', label: 'Consultation' },
          { value: 'procedure', label: 'Procedure' },
          { value: 'lab', label: 'Laboratory' },
          { value: 'radiology', label: 'Radiology' },
          { value: 'bed_charge', label: 'Bed Charge' },
          { value: 'other', label: 'Other' },
        ],
        required: true,
      },
      { name: 'base_fee', label: 'Base Fee', type: 'number', defaultValue: '0.00', required: true },
      { name: 'tax_code', label: 'Tax Code', type: 'select', refEndpoint: '/settings/tax-codes/', refLabel: 'code' },
    ],
  },
  {
    id: 'wards',
    label: 'Wards',
    endpoint: '/settings/wards/',
    columns: [
      { label: 'Name', fieldName: 'name' },
      { label: 'Type', fieldName: 'ward_type' },
      { label: 'Hospital', fieldName: 'hospital_name' },
      { label: 'Status', fieldName: 'statusLabel' },
    ],
    fields: [
      { name: 'hospital', label: 'Hospital', type: 'select', refEndpoint: '/settings/hospitals/', refLabel: 'display_name', required: true },
      { name: 'name', label: 'Ward Name', type: 'text', required: true },
      {
        name: 'ward_type',
        label: 'Ward Type',
        type: 'select',
        defaultValue: 'general',
        options: [
          { value: 'general', label: 'General' },
          { value: 'semi_private', label: 'Semi-Private' },
          { value: 'private', label: 'Private' },
          { value: 'icu', label: 'ICU' },
          { value: 'emergency', label: 'Emergency' },
        ],
        required: true,
      },
    ],
  },
  {
    id: 'beds',
    label: 'Beds',
    endpoint: '/settings/beds/',
    columns: [
      { label: 'Ward', fieldName: 'ward_name' },
      { label: 'Bed Number', fieldName: 'bed_number' },
      { label: 'Bed Status', fieldName: 'status' },
      { label: 'Active', fieldName: 'statusLabel' },
    ],
    fields: [
      { name: 'ward', label: 'Ward', type: 'select', refEndpoint: '/settings/wards/', refLabel: 'name', required: true },
      { name: 'bed_number', label: 'Bed Number', type: 'text', required: true },
      {
        name: 'status',
        label: 'Bed Status',
        type: 'select',
        defaultValue: 'available',
        options: [
          { value: 'available', label: 'Available' },
          { value: 'occupied', label: 'Occupied' },
          { value: 'maintenance', label: 'Maintenance' },
          { value: 'reserved', label: 'Reserved' },
        ],
        required: true,
      },
    ],
  },
  {
    id: 'payment-methods',
    label: 'Payment Methods',
    endpoint: '/settings/payment-methods/',
    columns: [
      { label: 'Code', fieldName: 'code' },
      { label: 'Name', fieldName: 'name' },
      { label: 'Status', fieldName: 'statusLabel' },
    ],
    fields: [
      { name: 'code', label: 'Method Code', type: 'text', required: true },
      { name: 'name', label: 'Method Name', type: 'text', required: true },
      { name: 'requires_reference', label: 'Requires External Reference', type: 'checkbox', defaultValue: false },
    ],
  },
  {
    id: 'invoice-sequences',
    label: 'Invoice Numbering',
    endpoint: '/settings/invoice-sequences/',
    columns: [
      { label: 'Hospital', fieldName: 'hospital_name' },
      { label: 'Financial Year', fieldName: 'financial_year' },
      { label: 'Prefix', fieldName: 'prefix' },
      { label: 'Next Number', fieldName: 'next_number' },
      { label: 'Status', fieldName: 'statusLabel' },
    ],
    fields: [
      { name: 'hospital', label: 'Hospital', type: 'select', refEndpoint: '/settings/hospitals/', refLabel: 'display_name', required: true },
      { name: 'financial_year', label: 'Financial Year', type: 'text', required: true },
      { name: 'prefix', label: 'Prefix (supports {YYYY}, {MM}, {DD})', type: 'text', required: true },
      { name: 'next_number', label: 'Next Number', type: 'number', defaultValue: '1', required: true },
    ],
  },
  {
    id: 'vital-definitions',
    label: 'Vital Sign Units',
    endpoint: '/settings/vital-definitions/',
    columns: [
      { label: 'Code', fieldName: 'code' },
      { label: 'Label', fieldName: 'label' },
      { label: 'Type', fieldName: 'data_type' },
      { label: 'Default Unit', fieldName: 'default_unit' },
      { label: 'UCUM', fieldName: 'ucum_code' },
      { label: 'Status', fieldName: 'statusLabel' },
    ],
    fields: [
      { name: 'code', label: 'Vital Code', type: 'text', required: true },
      { name: 'label', label: 'Display Label', type: 'text', required: true },
      { name: 'data_type', label: 'Data Type (decimal/integer/bp_pair)', type: 'text', defaultValue: 'decimal', required: true },
      { name: 'default_unit', label: 'Default Unit', type: 'text', required: true },
      { name: 'ucum_code', label: 'UCUM Code', type: 'text' },
      { name: 'precision', label: 'Decimal Precision', type: 'number', defaultValue: '1' },
      { name: 'min_value', label: 'Approved Min', type: 'number' },
      { name: 'max_value', label: 'Approved Max', type: 'number' },
      { name: 'loinc_code', label: 'LOINC Code', type: 'text' },
    ],
  },
  {
    id: 'statuses',
    label: 'Workflow Statuses',
    endpoint: '/settings/statuses/',
    columns: [
      { label: 'Domain', fieldName: 'domain' },
      { label: 'Code', fieldName: 'code' },
      { label: 'Label', fieldName: 'label' },
      { label: 'Order', fieldName: 'sort_order' },
      { label: 'Status', fieldName: 'statusLabel' },
    ],
    fields: [
      {
        name: 'domain',
        label: 'Domain',
        type: 'select',
        defaultValue: 'appointment',
        options: [
          { value: 'appointment', label: 'Appointment' },
          { value: 'visit', label: 'Visit' },
          { value: 'opd_encounter', label: 'OPD Encounter' },
          { value: 'ipd_admission', label: 'IPD Admission' },
          { value: 'discharge', label: 'Discharge' },
          { value: 'invoice', label: 'Invoice' },
        ],
        required: true,
      },
      { name: 'code', label: 'Status Code', type: 'text', required: true },
      { name: 'label', label: 'Display Label', type: 'text', required: true },
      { name: 'sort_order', label: 'Sort Order', type: 'number', defaultValue: '0', required: true },
      { name: 'is_terminal', label: 'Terminal State', type: 'checkbox', defaultValue: false },
    ],
  },
  {
    id: 'audit',
    label: 'Audit History',
    endpoint: '/settings/audit/',
    readOnly: true,
    columns: [
      { label: 'Timestamp', fieldName: 'timestamp' },
      { label: 'Actor', fieldName: 'actor_username' },
      { label: 'Action', fieldName: 'action' },
      { label: 'Resource', fieldName: 'resource_type' },
      { label: 'Resource ID', fieldName: 'resource_id' },
    ],
    fields: [],
  },
];

export async function listSettingsItems(endpoint, { page = 1, pageSize = 25 } = {}) {
  return apiRequest(`${endpoint}?page=${page}&page_size=${pageSize}`);
}

export async function createSettingsItem(endpoint, payload) {
  return apiRequest(endpoint, { method: 'POST', body: payload });
}

export async function updateSettingsItem(endpoint, id, payload) {
  return apiRequest(`${endpoint}${id}/`, { method: 'PATCH', body: payload });
}

export async function toggleSettingsItemActive(endpoint, id, currentlyActive) {
  const action = currentlyActive ? 'deactivate' : 'activate';
  return apiRequest(`${endpoint}${id}/${action}/`, { method: 'POST' });
}
