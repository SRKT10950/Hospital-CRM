"""System Settings models: hospital, departments, doctors, services, tax, wards, beds, payments, sequences, statuses."""
from decimal import Decimal

from django.conf import settings
from django.db import models

from apps.core.models import BaseModel


class HospitalProfile(BaseModel):
    code = models.CharField(max_length=40, unique=True)
    legal_name = models.CharField(max_length=200)
    display_name = models.CharField(max_length=200)
    short_name = models.CharField(max_length=60, blank=True)
    browser_title = models.CharField(max_length=120, blank=True)
    registration_number = models.CharField(max_length=100, blank=True)
    tax_identifier = models.CharField(max_length=100, blank=True)
    gstin = models.CharField(max_length=20, blank=True)
    phone = models.CharField(max_length=32, blank=True)
    email = models.EmailField(blank=True)
    address = models.TextField(blank=True)
    timezone = models.CharField(max_length=64, default="Asia/Kolkata")
    currency = models.CharField(max_length=10, default="INR")
    primary_color = models.CharField(max_length=20, default="#1f6688")
    secondary_color = models.CharField(max_length=20, default="#174b68")
    accent_color = models.CharField(max_length=20, default="#167d78")
    pdf_header_text = models.TextField(blank=True)
    pdf_footer_text = models.TextField(blank=True)
    logo_storage_key = models.CharField(max_length=255, blank=True)
    favicon_storage_key = models.CharField(max_length=255, blank=True)
    login_bg_storage_key = models.CharField(max_length=255, blank=True)
    patient_inactivity_years = models.PositiveSmallIntegerField(default=2)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "hospital"
        ordering = ["display_name"]

    def __str__(self) -> str:
        return self.display_name


class Department(BaseModel):
    hospital = models.ForeignKey(HospitalProfile, on_delete=models.PROTECT, related_name="departments")
    code = models.CharField(max_length=40)
    name = models.CharField(max_length=150)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "department"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["hospital", "code"], name="uq_department_hospital_code"),
        ]

    def __str__(self) -> str:
        return f"{self.code} - {self.name}"


class DoctorProfile(BaseModel):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="doctor_profile",
    )
    department = models.ForeignKey(Department, on_delete=models.PROTECT, related_name="doctors")
    staff_code = models.CharField(max_length=40, unique=True)
    full_name = models.CharField(max_length=150)
    specialization = models.CharField(max_length=120, blank=True)
    consultation_fee = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    revisit_duration = models.PositiveIntegerField(default=0)
    revisit_unit = models.CharField(
        max_length=16,
        choices=[("days", "Days"), ("weeks", "Weeks"), ("months", "Months")],
        default="days",
    )
    revisit_effective_date = models.DateField(null=True, blank=True)
    revisit_policy_version = models.PositiveIntegerField(default=1)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "doctor_profile"
        ordering = ["full_name"]

    def __str__(self) -> str:
        return f"{self.staff_code} - {self.full_name}"


class TaxCode(BaseModel):
    code = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=120)
    rate_percent = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "tax_code"
        ordering = ["code"]

    def __str__(self) -> str:
        return f"{self.code} ({self.rate_percent}%)"


class ServiceCatalog(BaseModel):
    CATEGORY_CHOICES = [
        ("consultation", "Consultation"),
        ("procedure", "Procedure"),
        ("lab", "Laboratory"),
        ("radiology", "Radiology"),
        ("bed_charge", "Bed Charge"),
        ("other", "Other"),
    ]

    code = models.CharField(max_length=50, unique=True)
    name = models.CharField(max_length=180)
    category = models.CharField(max_length=40, choices=CATEGORY_CHOICES, default="consultation")
    base_fee = models.DecimalField(max_digits=12, decimal_places=2)
    tax_code = models.ForeignKey(TaxCode, null=True, blank=True, on_delete=models.PROTECT, related_name="services")
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "service_catalog"
        ordering = ["category", "name"]

    def __str__(self) -> str:
        return f"{self.code} - {self.name}"


class Ward(BaseModel):
    WARD_TYPE_CHOICES = [
        ("general", "General"),
        ("semi_private", "Semi-Private"),
        ("private", "Private"),
        ("icu", "ICU"),
        ("emergency", "Emergency"),
    ]

    hospital = models.ForeignKey(HospitalProfile, on_delete=models.PROTECT, related_name="wards")
    name = models.CharField(max_length=120)
    ward_type = models.CharField(max_length=40, choices=WARD_TYPE_CHOICES, default="general")
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "ward"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["hospital", "name"], name="uq_ward_hospital_name"),
        ]

    def __str__(self) -> str:
        return self.name


class Bed(BaseModel):
    STATUS_CHOICES = [
        ("available", "Available"),
        ("occupied", "Occupied"),
        ("maintenance", "Maintenance"),
        ("reserved", "Reserved"),
    ]

    ward = models.ForeignKey(Ward, on_delete=models.PROTECT, related_name="beds")
    bed_number = models.CharField(max_length=40)
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default="available")
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "bed"
        ordering = ["ward__name", "bed_number"]
        constraints = [
            models.UniqueConstraint(fields=["ward", "bed_number"], name="uq_bed_ward_number"),
        ]

    def __str__(self) -> str:
        return f"{self.ward.name} - {self.bed_number}"


class PaymentMethod(BaseModel):
    code = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=100)
    requires_reference = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "payment_method"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class InvoiceSequence(BaseModel):
    hospital = models.ForeignKey(HospitalProfile, on_delete=models.PROTECT, related_name="invoice_sequences")
    financial_year = models.CharField(max_length=20)
    prefix = models.CharField(max_length=20)
    next_number = models.PositiveIntegerField(default=1)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "invoice_sequence"
        ordering = ["-financial_year"]
        constraints = [
            models.UniqueConstraint(fields=["hospital", "financial_year"], name="uq_invoice_seq_hospital_fy"),
        ]

    def __str__(self) -> str:
        return f"{self.financial_year} ({self.prefix}{self.next_number})"


class ConfigurableStatus(BaseModel):
    DOMAIN_CHOICES = [
        ("appointment", "Appointment"),
        ("visit", "Visit"),
        ("opd_encounter", "OPD Encounter"),
        ("ipd_admission", "IPD Admission"),
        ("discharge", "Discharge"),
        ("invoice", "Invoice"),
    ]

    domain = models.CharField(max_length=50, choices=DOMAIN_CHOICES, db_index=True)
    code = models.CharField(max_length=50)
    label = models.CharField(max_length=100)
    sort_order = models.PositiveSmallIntegerField(default=0)
    is_terminal = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "configurable_status"
        ordering = ["domain", "sort_order", "label"]
        constraints = [
            models.UniqueConstraint(fields=["domain", "code"], name="uq_config_status_domain_code"),
        ]

    def __str__(self) -> str:
        return f"{self.domain}:{self.code}"


class VitalSignDefinition(BaseModel):
    DATA_TYPE_CHOICES = [
        ("decimal", "Decimal"),
        ("integer", "Integer"),
        ("bp_pair", "Blood Pressure (Systolic/Diastolic)"),
    ]

    code = models.CharField(max_length=40, unique=True)
    label = models.CharField(max_length=120)
    data_type = models.CharField(max_length=20, choices=DATA_TYPE_CHOICES, default="decimal")
    default_unit = models.CharField(max_length=32)
    allowed_units = models.JSONField(default=list, blank=True)
    ucum_code = models.CharField(max_length=40, blank=True)
    precision = models.PositiveSmallIntegerField(default=1)
    min_value = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    max_value = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    loinc_code = models.CharField(max_length=40, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "vital_sign_definition"
        ordering = ["label"]

    def __str__(self) -> str:
        return f"{self.code} ({self.default_unit})"
