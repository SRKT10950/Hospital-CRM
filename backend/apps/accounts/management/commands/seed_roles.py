"""Management command to seed CRM permissions and standard hospital roles."""
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.accounts.models import Permission, Role, RolePermission

PERMISSIONS = [
    ("accounts.view", "accounts", "View Users & Roles"),
    ("accounts.manage", "accounts", "Manage Users & Roles"),
    ("patients.view", "patients", "View Patients"),
    ("patients.create", "patients", "Create Patients"),
    ("patients.update", "patients", "Update Patients"),
    ("patients.merge", "patients", "Merge Duplicate Patients"),
    ("patient_record.view", "patient_record", "View Patient Record Timeline"),
    ("patient_record.view_documents", "patient_record", "View Patient Documents"),
    ("patient_record.manage_documents", "patient_record", "Upload / Manage Patient Documents"),
    ("patient_record.view_restricted", "patient_record", "View Restricted Patient Documents"),
    ("reception.view", "reception", "View Reception & Appointments"),
    ("reception.manage", "reception", "Manage Appointments, Check-In, Vitals & Discounts"),
    ("opd.view", "opd", "View OPD Queue & Encounters"),
    ("opd.manage", "opd", "Manage OPD Encounters & Observations"),
    ("opd.manage_all", "opd", "Manage All Doctors' OPD Encounters"),
    ("opd.override_fee", "opd", "Override OPD Consultation Fee"),
    ("doctor.view", "doctor_portal", "View Doctor Portal"),
    ("doctor.manage_delegations", "doctor_portal", "Manage Doctor Delegations"),
    ("ipd.view", "ipd", "View IPD Admissions & Beds"),
    ("ipd.manage", "ipd", "Manage IPD Admissions, Transfers, Vitals & Charges"),
    ("discharge.view", "discharge", "View Discharge Plans"),
    ("discharge.manage", "discharge", "Manage Discharge Plans & Summaries"),
    ("discharge.authorize", "discharge", "Authorize Final Discharge"),
    ("invoices.view", "invoices", "View Invoices"),
    ("invoices.manage", "invoices", "Create & Edit Draft Invoices"),
    ("invoices.post", "invoices", "Post Invoices"),
    ("invoices.void", "invoices", "Void Invoices"),
    ("invoices.adjust", "invoices", "Issue Credit / Debit Adjustments"),
    ("billing.view", "billing", "View Payments, Receipts & Refunds"),
    ("billing.collect", "billing", "Collect & Allocate Payments"),
    ("billing.refund_request", "billing", "Request Refunds"),
    ("billing.refund_approve", "billing", "Approve / Reject Refunds"),
    ("settings.view", "settings", "View System Settings & Catalogs"),
    ("settings.manage", "settings", "Manage System Settings & Catalogs"),
]

ALL_PERMISSION_CODES = [code for code, _, _ in PERMISSIONS]

ROLE_DEFINITIONS = [
    {
        "code": "doctor",
        "name": "Doctor",
        "description": "Access to Doctor Portal, OPD, and IPD.",
        "permissions": [
            "doctor.view",
            "doctor.manage_delegations",
            "opd.view",
            "opd.manage",
            "ipd.view",
            "ipd.manage",
            "patients.view",
            "patient_record.view",
            "patient_record.view_documents",
        ],
    },
    {
        "code": "receptionist",
        "name": "Receptionist",
        "description": "Access to Reception, OPD, IPD, and Discharge workflows.",
        "permissions": [
            "reception.view",
            "reception.manage",
            "opd.view",
            "opd.manage",
            "ipd.view",
            "ipd.manage",
            "discharge.view",
            "discharge.manage",
            "patients.view",
            "patients.create",
            "patients.update",
            "patient_record.view",
            "billing.view",
            "billing.collect",
            "invoices.view",
        ],
    },
    {
        "code": "hospital_admin",
        "name": "Hospital Admin",
        "description": "Full access to all hospital CRM modules and settings.",
        "permissions": ALL_PERMISSION_CODES,
    },
    {
        "code": "system_admin",
        "name": "System Admin",
        "description": "Full system administrator access to all CRM modules and settings.",
        "permissions": ALL_PERMISSION_CODES,
    },
    {
        "code": "nurse",
        "name": "Nurse",
        "description": "Access to IPD and OPD clinical workflows.",
        "permissions": [
            "ipd.view",
            "ipd.manage",
            "opd.view",
            "opd.manage",
            "patients.view",
            "patient_record.view",
            "patient_record.view_documents",
        ],
    },
    {
        "code": "finance",
        "name": "Finance",
        "description": "Access to Invoices and Billing.",
        "permissions": [
            "invoices.view",
            "invoices.manage",
            "invoices.post",
            "invoices.void",
            "invoices.adjust",
            "billing.view",
            "billing.collect",
            "billing.refund_request",
            "billing.refund_approve",
            "patients.view",
        ],
    },
]


class Command(BaseCommand):
    help = "Idempotently seed all CRM permissions and standard hospital roles."

    @transaction.atomic
    def handle(self, *args, **options):
        perm_by_code = {}
        created_perms = 0
        for code, module, name in PERMISSIONS:
            perm, created = Permission.objects.update_or_create(
                code=code,
                defaults={"module": module, "name": name},
            )
            perm_by_code[code] = perm
            if created:
                created_perms += 1

        self.stdout.write(f"Permissions synced: {len(perm_by_code)} total ({created_perms} created).")

        for role_def in ROLE_DEFINITIONS:
            role, created = Role.objects.update_or_create(
                code=role_def["code"],
                defaults={
                    "name": role_def["name"],
                    "description": role_def["description"],
                    "is_active": True,
                },
            )
            target_perm_ids = {perm_by_code[c].id for c in role_def["permissions"]}
            RolePermission.objects.filter(role=role).exclude(permission_id__in=target_perm_ids).delete()
            for perm_id in target_perm_ids:
                RolePermission.objects.get_or_create(role=role, permission_id=perm_id)
            action = "Created" if created else "Updated"
            self.stdout.write(
                f"  {action} role '{role.name}' ({role.code}) with {len(target_perm_ids)} permissions."
            )
