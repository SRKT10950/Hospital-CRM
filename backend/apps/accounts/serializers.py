"""Serializers for authentication and current user profile."""
from rest_framework import serializers

from apps.accounts.models import User


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField(required=True, allow_blank=False, trim_whitespace=True)
    password = serializers.CharField(required=True, allow_blank=False, write_only=True)


class UserProfileSerializer(serializers.ModelSerializer):
    roles = serializers.SerializerMethodField()
    permissions = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "email",
            "full_name",
            "is_superuser",
            "roles",
            "permissions",
        ]
        read_only_fields = fields

    def get_roles(self, obj: User) -> list[str]:
        return obj.get_role_codes()

    def get_permissions(self, obj: User) -> list[str]:
        return obj.get_permission_codes()
