"""审计日志写入辅助函数。"""

from __future__ import annotations

from .models import AuditLog


def record_audit(
    action: str,
    *,
    user=None,
    obj=None,
    message: str = "",
    request=None,
    model_label: str = "",
    object_id: str = "",
    object_repr: str = "",
) -> AuditLog:
    """写入一条审计日志，尽力而为，不因附属信息异常影响主流程。"""
    ip_address = None
    if request is not None:
        raw_ip = (request.META.get("REMOTE_ADDR") or "").split(",")[0].strip()
        if raw_ip:
            ip_address = raw_ip[:45]
        if user is None:
            candidate = getattr(request, "user", None)
            if candidate is not None and getattr(candidate, "is_authenticated", False):
                user = candidate

    if user is not None and not getattr(user, "is_authenticated", False):
        user = None

    if obj is not None:
        model_label = model_label or obj._meta.label
        object_id = str(obj.pk) if getattr(obj, "pk", None) is not None else ""
        if not object_repr:
            object_repr = str(obj)

    return AuditLog.objects.create(
        user=user,
        action=action,
        model_label=str(model_label)[:80],
        object_id=str(object_id)[:64],
        object_repr=str(object_repr)[:200],
        message=str(message or ""),
        ip_address=ip_address,
    )
