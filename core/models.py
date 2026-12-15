from django.conf import settings
from django.db import models


class AuditLog(models.Model):
    """关键操作审计日志：登录、增删改、状态流转、下载与导出。"""

    class Action(models.TextChoices):
        CREATE = "create", "新增"
        UPDATE = "update", "修改"
        DELETE = "delete", "删除"
        LOGIN = "login", "登录"
        LOGOUT = "logout", "退出"
        LOGIN_FAILED = "login_failed", "登录失败"
        DOWNLOAD = "download", "下载"
        EXPORT = "export", "导出"
        STATUS = "status", "状态流转"
        OTHER = "other", "其他"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="操作人",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_logs",
    )
    action = models.CharField("动作", max_length=20, choices=Action.choices, db_index=True)
    model_label = models.CharField("对象类型", max_length=80, blank=True)
    object_id = models.CharField("对象 ID", max_length=64, blank=True)
    object_repr = models.CharField("对象", max_length=200, blank=True)
    message = models.TextField("详情", blank=True)
    ip_address = models.GenericIPAddressField("IP 地址", null=True, blank=True)
    created_at = models.DateTimeField("时间", auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = "审计日志"
        verbose_name_plural = "审计日志"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["model_label", "object_id"]),
            models.Index(fields=["action", "created_at"]),
        ]

    def __str__(self) -> str:
        actor = self.user.display_name if self.user else "系统/匿名"
        return f"{self.created_at:%Y-%m-%d %H:%M} {actor} {self.get_action_display()} {self.object_repr}".strip()
