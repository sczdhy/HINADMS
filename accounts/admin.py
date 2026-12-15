from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin as BaseGroupAdmin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import Group
from django.db.models import Count
from unfold.forms import AdminPasswordChangeForm, UserChangeForm, UserCreationForm

from core.admin_mixin import AuditedModelAdmin

from .models import Department, User

admin.site.unregister(Group)


@admin.register(User)
class UserAdmin(BaseUserAdmin, AuditedModelAdmin):
    form = UserChangeForm
    add_form = UserCreationForm
    change_password_form = AdminPasswordChangeForm

    list_display = (
        "username",
        "name",
        "employee_no",
        "department",
        "position",
        "is_active",
        "is_staff",
        "is_superuser",
        "last_login",
    )
    list_filter = ("is_active", "is_staff", "is_superuser", "department", "groups")
    search_fields = ("username", "name", "employee_no", "email", "department__name")
    ordering = ("username",)
    list_select_related = ("department",)
    fieldsets = BaseUserAdmin.fieldsets + (
        (
            "组织信息",
            {"fields": ("name", "employee_no", "department", "position", "phone")},
        ),
    )
    add_fieldsets = BaseUserAdmin.add_fieldsets + (
        (
            "组织信息",
            {"fields": ("name", "employee_no", "department", "position", "phone")},
        ),
    )


@admin.register(Group)
class GroupAdmin(BaseGroupAdmin, AuditedModelAdmin):
    list_display = ("name", "member_count")

    @admin.display(description="成员数")
    def member_count(self, obj):
        return getattr(obj, "member_count", obj.user_set.count())


@admin.register(Department)
class DepartmentAdmin(AuditedModelAdmin):
    list_display = ("code", "name", "member_count", "description", "updated_at")
    search_fields = ("code", "name", "description")
    readonly_fields = ("created_at", "updated_at")
    ordering = ("code",)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(member_count=Count("members"))

    @admin.display(description="成员数", ordering="member_count")
    def member_count(self, obj):
        return obj.member_count
