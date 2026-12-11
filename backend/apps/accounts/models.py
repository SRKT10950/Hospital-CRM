"""Identity, role, and permission models."""
import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models

from apps.core.models import BaseModel


class User(AbstractUser):
    """Custom user model with UUID primary key and CRM role/permission helpers."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True, blank=True, null=True)
    full_name = models.CharField(max_length=150, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "accounts_user"
        ordering = ["username"]

    def save(self, *args, **kwargs):
        if self.email == "":
            self.email = None
        super().save(*args, **kwargs)

    def get_role_codes(self) -> list[str]:
        if not self.is_active:
            return []
        return list(
            Role.objects.filter(
                user_roles__user=self,
                user_roles__is_active=True,
                is_active=True,
            )
            .values_list("code", flat=True)
            .distinct()
            .order_by("code")
        )

    def get_permission_codes(self) -> list[str]:
        if not self.is_active:
            return []
        if self.is_superuser:
            return list(Permission.objects.values_list("code", flat=True).order_by("code"))
        return list(
            Permission.objects.filter(
                role_permissions__role__user_roles__user=self,
                role_permissions__role__user_roles__is_active=True,
                role_permissions__role__is_active=True,
            )
            .values_list("code", flat=True)
            .distinct()
            .order_by("code")
        )

    def has_crm_permission(self, permission_code: str) -> bool:
        if not self.is_active:
            return False
        if self.is_superuser:
            return True
        return Permission.objects.filter(
            code=permission_code,
            role_permissions__role__user_roles__user=self,
            role_permissions__role__user_roles__is_active=True,
            role_permissions__role__is_active=True,
        ).exists()


class Permission(BaseModel):
    """Granular CRM permission primitive."""

    code = models.CharField(max_length=100, unique=True)
    name = models.CharField(max_length=150)
    module = models.CharField(max_length=60, db_index=True)
    description = models.TextField(blank=True)

    class Meta:
        db_table = "accounts_permission"
        ordering = ["module", "code"]

    def __str__(self) -> str:
        return self.code


class Role(BaseModel):
    """Hospital staff role grouping CRM permissions."""

    code = models.CharField(max_length=60, unique=True)
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    permissions = models.ManyToManyField(
        Permission,
        through="RolePermission",
        related_name="roles",
    )

    class Meta:
        db_table = "accounts_role"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class RolePermission(BaseModel):
    """Mapping between a Role and a Permission."""

    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="role_permissions")
    permission = models.ForeignKey(Permission, on_delete=models.CASCADE, related_name="role_permissions")

    class Meta:
        db_table = "accounts_role_permission"
        constraints = [
            models.UniqueConstraint(fields=["role", "permission"], name="uq_role_permission"),
        ]

    def __str__(self) -> str:
        return f"{self.role.code} -> {self.permission.code}"


class UserRole(BaseModel):
    """Mapping between a User and a Role."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="user_roles")
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="user_roles")
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "accounts_user_role"
        constraints = [
            models.UniqueConstraint(fields=["user", "role"], name="uq_user_role"),
        ]

    def __str__(self) -> str:
        return f"{self.user.username} -> {self.role.code}"
