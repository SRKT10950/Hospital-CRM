import shutil
import tempfile
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.accounts.models import Permission, Role, RolePermission, UserRole
from apps.core.models import AuditEvent
from apps.settings_catalog.models import HospitalProfile

User = get_user_model()
TEMP_BRANDING_DIR = tempfile.mkdtemp(prefix="hcrm_test_brand_")


@override_settings(PRIVATE_STORAGE_ROOT=TEMP_BRANDING_DIR)
class HospitalBrandingTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_BRANDING_DIR, ignore_errors=True)

    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.hospital = HospitalProfile.objects.create(
            code="HOSP-BR",
            legal_name="Apex Care Hospital Pvt Ltd",
            display_name="Apex Care",
            short_name="Apex",
            browser_title="Apex Care CRM",
            gstin="29AABCU9603R1ZM",
            primary_color="#0f766e",
            secondary_color="#115e59",
            accent_color="#14b8a6",
        )
        self.admin = User.objects.create_user(username="brand_admin", password="Password123!")
        self.viewer = User.objects.create_user(username="brand_viewer", password="Password123!")

        p_manage = Permission.objects.create(code="settings.manage", name="Manage Settings", module="settings")
        p_view = Permission.objects.create(code="settings.view", name="View Settings", module="settings")

        admin_role = Role.objects.create(code="brand_admin", name="Brand Admin")
        RolePermission.objects.create(role=admin_role, permission=p_manage)
        UserRole.objects.create(user=self.admin, role=admin_role)

        viewer_role = Role.objects.create(code="brand_viewer", name="Brand Viewer")
        RolePermission.objects.create(role=viewer_role, permission=p_view)
        UserRole.objects.create(user=self.viewer, role=viewer_role)

    def test_public_branding_cache_and_invalidation_on_update(self):
        # Public endpoint works unauthenticated
        res = self.client.get("/api/v1/settings/branding/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["short_name"], "Apex")
        self.assertEqual(res.data["browser_title"], "Apex Care CRM")
        self.assertEqual(res.data["gstin"], "29AABCU9603R1ZM")

        # Update hospital via authenticated admin invalidates cache
        self.client.force_authenticate(user=self.admin)
        upd = self.client.patch(
            f"/api/v1/settings/hospitals/{self.hospital.id}/",
            {"short_name": "Apex Health", "primary_color": "#1d4ed8"},
            format="json",
        )
        self.assertEqual(upd.status_code, 200)

        res2 = self.client.get("/api/v1/settings/branding/")
        self.assertEqual(res2.data["short_name"], "Apex Health")
        self.assertEqual(res2.data["primary_color"], "#1d4ed8")

    def test_branding_upload_permissions_validation_and_streaming(self):
        png_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
        png_file = SimpleUploadedFile("logo.png", png_bytes, content_type="image/png")

        # Viewer without settings.manage cannot upload -> 403
        self.client.force_authenticate(user=self.viewer)
        denied = self.client.post(
            f"/api/v1/settings/hospitals/{self.hospital.id}/upload-branding/",
            {"asset_type": "logo", "file": png_file},
            format="multipart",
        )
        self.assertEqual(denied.status_code, 403)

        # Invalid MIME type rejected -> 400
        self.client.force_authenticate(user=self.admin)
        bad_file = SimpleUploadedFile("script.js", b"alert(1)", content_type="application/javascript")
        invalid = self.client.post(
            f"/api/v1/settings/hospitals/{self.hospital.id}/upload-branding/",
            {"asset_type": "logo", "file": bad_file},
            format="multipart",
        )
        self.assertEqual(invalid.status_code, 400)

        # Valid PNG upload succeeds, invalidates cache, and streams publicly
        png_file2 = SimpleUploadedFile("logo.png", png_bytes, content_type="image/png")
        ok = self.client.post(
            f"/api/v1/settings/hospitals/{self.hospital.id}/upload-branding/",
            {"asset_type": "logo", "file": png_file2},
            format="multipart",
        )
        self.assertEqual(ok.status_code, 200, ok.data)
        self.assertEqual(ok.data["url"], "/api/v1/settings/branding/assets/logo/")
        self.assertTrue(AuditEvent.objects.filter(action="settings.branding_uploaded").exists())

        stream = self.client.get("/api/v1/settings/branding/assets/logo/")
        self.assertEqual(stream.status_code, 200)
        self.assertEqual(b"".join(stream.streaming_content), png_bytes)

    def test_hospital_profile_and_branding_survive_cache_outage(self):
        self.client.force_authenticate(user=self.admin)

        with (
            patch("apps.settings_catalog.branding.cache.get", side_effect=ConnectionError("redis down")),
            patch("apps.settings_catalog.branding.cache.set", side_effect=ConnectionError("redis down")),
            patch("apps.settings_catalog.branding.cache.delete", side_effect=ConnectionError("redis down")),
        ):
            branding_resp = self.client.get("/api/v1/settings/branding/")
            self.assertEqual(branding_resp.status_code, 200)
            self.assertEqual(branding_resp.data["display_name"], "Apex Care")

            patch_resp = self.client.patch(
                f"/api/v1/settings/hospitals/{self.hospital.id}/",
                {"display_name": "Apex Care Updated"},
                format="json",
            )
            self.assertEqual(patch_resp.status_code, 200)
            self.assertEqual(patch_resp.data["display_name"], "Apex Care Updated")

            post_resp = self.client.post(
                "/api/v1/settings/hospitals/",
                {
                    "code": "HOSP-NEW",
                    "legal_name": "New Care Hospital Pvt Ltd",
                    "display_name": "New Care",
                    "currency": "INR",
                    "patient_inactivity_years": 2,
                },
                format="json",
            )
            self.assertEqual(post_resp.status_code, 201)
            self.assertEqual(post_resp.data["code"], "HOSP-NEW")
