from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import CustomUser


@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    list_display = ["username", "email", "role", "is_active", "is_staff"]
    list_filter = ["role", "is_active"]
    fieldsets = UserAdmin.fieldsets + (
        ("Profile & Role", {"fields": ("role", "contact_number", "profile_photo")}),
    )

    def _is_admin_role(self, request):
        user = request.user
        return user.is_active and (user.is_superuser or getattr(user, "role", None) == CustomUser.Role.ADMIN)

    # Administrators (role) can manage accounts here without extra Django permissions.
    def has_module_permission(self, request):
        return self._is_admin_role(request)

    def has_view_permission(self, request, obj=None):
        return self._is_admin_role(request)

    def has_add_permission(self, request):
        return self._is_admin_role(request)

    def has_change_permission(self, request, obj=None):
        return self._is_admin_role(request)

    def has_delete_permission(self, request, obj=None):
        return request.user.is_active and request.user.is_superuser

    def get_readonly_fields(self, request, obj=None):
        readonly = list(super().get_readonly_fields(request, obj))
        if not request.user.is_superuser:  # no privilege escalation from the role-based access
            readonly += ["is_superuser", "is_staff", "groups", "user_permissions"]
        return readonly

    actions = ["approve_accounts"]

    @admin.action(description="Approve selected accounts")
    def approve_accounts(self, request, queryset):
        count = queryset.update(is_active=True)
        self.message_user(request, f"{count} account(s) approved.")
