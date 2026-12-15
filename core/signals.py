from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.dispatch import receiver

from .audit import record_audit
from .models import AuditLog


@receiver(user_logged_in)
def on_user_logged_in(sender, request, user, **kwargs):
    record_audit(
        AuditLog.Action.LOGIN,
        user=user,
        request=request,
        message="登录后台",
    )


@receiver(user_logged_out)
def on_user_logged_out(sender, request, user, **kwargs):
    record_audit(
        AuditLog.Action.LOGOUT,
        user=user,
        request=request,
        message="退出后台",
    )


@receiver(user_login_failed)
def on_user_login_failed(sender, credentials, request=None, **kwargs):
    username = ""
    if isinstance(credentials, dict):
        username = credentials.get("username") or credentials.get("email") or ""
    record_audit(
        AuditLog.Action.LOGIN_FAILED,
        request=request,
        object_repr=str(username)[:200],
        message=f"账号 {username} 登录失败",
    )
