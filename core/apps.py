from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core"
    verbose_name = "系统与审计"

    def ready(self) -> None:
        # 注册登录/退出信号，用于写入审计日志。
        from . import signals  # noqa: F401
