from django.contrib import admin
from django.utils.html import format_html
from unfold.admin import ModelAdmin

from .models import AuditLog


@admin.register(AuditLog)
class AuditLogAdmin(ModelAdmin):
    list_display = (
        "created_at",
        "user_display",
        "action_badge",
        "model_label",
        "object_repr",
        "short_message",
        "ip_address",
    )
    list_filter = ("action", "created_at")
    search_fields = (
        "user__username",
        "user__name",
        "object_repr",
        "message",
        "model_label",
        "ip_address",
    )
    date_hierarchy = "created_at"
    ordering = ("-created_at",)
    list_per_page = 50
    list_select_related = ("user",)
    readonly_fields = (
        "created_at",
        "user",
        "action",
        "model_label",
        "object_id",
        "object_repr",
        "message",
        "ip_address",
    )
    fields = readonly_fields

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.display(description="操作人", ordering="user__username")
    def user_display(self, obj):
        if not obj.user:
            return "系统/匿名"
        return obj.user.display_name

    @admin.display(description="动作", ordering="action")
    def action_badge(self, obj):
        tones = {
            AuditLog.Action.CREATE: "green",
            AuditLog.Action.UPDATE: "blue",
            AuditLog.Action.DELETE: "red",
            AuditLog.Action.LOGIN: "cyan",
            AuditLog.Action.LOGOUT: "slate",
            AuditLog.Action.LOGIN_FAILED: "red",
            AuditLog.Action.DOWNLOAD: "violet",
            AuditLog.Action.EXPORT: "amber",
            AuditLog.Action.STATUS: "orange",
            AuditLog.Action.OTHER: "slate",
        }
        tone = tones.get(obj.action, "slate")
        return format_html(
            '<span class="hina-badge hina-tone-{}">{}</span>',
            tone,
            obj.get_action_display(),
        )

    @admin.display(description="详情")
    def short_message(self, obj):
        text = obj.message or ""
        return text if len(text) <= 60 else f"{text[:57]}…"

    def view_on_site(self, obj):
        return None
