"""Serializers for PatientDocument (never exposes storage_key)."""
from rest_framework import serializers

from apps.patient_record.models import PatientDocument


class PatientDocumentSerializer(serializers.ModelSerializer):
    uploaded_by_name = serializers.SerializerMethodField()
    download_url = serializers.SerializerMethodField()

    class Meta:
        model = PatientDocument
        fields = [
            "id",
            "patient",
            "document_type",
            "title",
            "original_filename",
            "content_type",
            "size_bytes",
            "sensitivity",
            "uploaded_by_name",
            "uploaded_at",
            "download_url",
        ]

    def get_uploaded_by_name(self, obj) -> str:
        return obj.uploaded_by.get_full_name() or obj.uploaded_by.username if obj.uploaded_by else ""

    def get_download_url(self, obj) -> str:
        return f"/api/v1/patients/{obj.patient_id}/documents/{obj.id}/download/"


class PatientDocumentUploadSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=200)
    document_type = serializers.ChoiceField(
        choices=[c[0] for c in PatientDocument.TYPE_CHOICES],
        default="other",
    )
    sensitivity = serializers.ChoiceField(
        choices=[c[0] for c in PatientDocument.SENSITIVITY_CHOICES],
        default="standard",
    )
    file = serializers.FileField()
