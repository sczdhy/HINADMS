"""后台 ModelAdmin 审计混入。"""

from __future__ import annotations

from unfold.admin import ModelAdmin

from .audit import record_audit
from .models import AuditLog


class AuditedModelAdmin(ModelAdmin):
    """在 Django Admin 增删改记录后同步写入业务审计日志。"""

    def save_form(self, request, form, change):
        request._hina_changed_data = list(getattr(form, "changed_data", []) or [])
        return super().save_form(request, form, change)

    def log_addition(self, request, obj, message):
        result = super().log_addition(request, obj, message)
        note = getattr(obj, "_audit_message", "") or "新增记录"
        record_audit(
            AuditLog.Action.CREATE,
            user=request.user,
            obj=obj,
            message=note,
            request=request,
        )
        return result

    def log_change(self, request, obj, message):
        result = super().log_change(request, obj, message)
        changed = getattr(request, "_hina_changed_data", [])
        note = getattr(obj, "_audit_message", "")
        if not note:
            note = f"修改字段：{'、'.join(changed)}" if changed else "修改记录"
        record_audit(
            AuditLog.Action.UPDATE,
            user=request.user,
            obj=obj,
            message=note,
            request=request,
        )
        return result

    def log_deletion(self, request, obj, object_repr):
        result = super().log_deletion(request, obj, object_repr)
        record_audit(
            AuditLog.Action.DELETE,
            user=request.user,
            obj=obj,
            object_repr=str(object_repr),
            message="删除记录",
            request=request,
        )
        return result
