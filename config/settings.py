"""HINADMS Django 配置。

所有环境相关项均可通过环境变量覆盖，便于本地开发、Docker 与生产部署。
"""

from __future__ import annotations

import os
from pathlib import Path

from django.templatetags.static import static
from django.urls import reverse_lazy

from config.codespaces import codespaces_trusted_values

BASE_DIR = Path(__file__).resolve().parent.parent


def _env_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _env_list(name: str, default: list[str] | None = None) -> list[str]:
    value = os.environ.get(name)
    if not value:
        return list(default or [])
    return [item.strip() for item in value.split(",") if item.strip()]


# ---------------------------------------------------------------------------
# 基础安全配置
# ---------------------------------------------------------------------------
SECRET_KEY = os.environ.get(
    "DJANGO_SECRET_KEY",
    "dev-only-insecure-secret-key-change-me-in-production",
)
DEBUG = _env_bool("DJANGO_DEBUG", True)
ALLOWED_HOSTS = _env_list(
    "DJANGO_ALLOWED_HOSTS", ["localhost", "127.0.0.1", "[::1]", "testserver"]
)
CSRF_TRUSTED_ORIGINS = _env_list("DJANGO_CSRF_TRUSTED_ORIGINS")

# 反向代理（Nginx / Caddy）终止 TLS 时使用。
if _env_bool("DJANGO_BEHIND_PROXY", False):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# GitHub Codespaces：自动信任其端口转发域名（含 *.app.github.dev 通配），
# 避免登录 POST 时因 HTTPS 反向代理的 Origin 校验而 CSRF 失败。
_codespace_hosts, _codespace_origins = codespaces_trusted_values()
for _host in _codespace_hosts:
    if _host not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append(_host)
for _origin in _codespace_origins:
    if _origin not in CSRF_TRUSTED_ORIGINS:
        CSRF_TRUSTED_ORIGINS.append(_origin)
if _codespace_hosts:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

if _env_bool("DJANGO_SECURE_COOKIES", False):
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

# ---------------------------------------------------------------------------
# 应用与中间件
# ---------------------------------------------------------------------------
INSTALLED_APPS = [
    "unfold",
    "unfold.contrib.filters",
    "unfold.contrib.forms",
    "unfold.contrib.inlines",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "core.apps.CoreConfig",
    "accounts.apps.AccountsConfig",
    "projects.apps.ProjectsConfig",
    "documents.apps.DocumentsConfig",
    "engineering.apps.EngineeringConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# ---------------------------------------------------------------------------
# 数据库：默认 SQLite，设置 DB_ENGINE=postgres 可切换 PostgreSQL
# ---------------------------------------------------------------------------
DB_ENGINE = os.environ.get("DB_ENGINE", "sqlite").strip().lower()
if DB_ENGINE in {"postgres", "postgresql"}:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.environ.get("DB_NAME", "hinadms"),
            "USER": os.environ.get("DB_USER", "hinadms"),
            "PASSWORD": os.environ.get("DB_PASSWORD", ""),
            "HOST": os.environ.get("DB_HOST", "127.0.0.1"),
            "PORT": os.environ.get("DB_PORT", "5432"),
            "CONN_MAX_AGE": 60,
        }
    }
else:
    db_path = Path(os.environ.get("DJANGO_DB_PATH", str(BASE_DIR / "db.sqlite3")))
    if not db_path.is_absolute():
        db_path = BASE_DIR / db_path
    db_path.parent.mkdir(parents=True, exist_ok=True)
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": db_path,
            "OPTIONS": {"timeout": 20},
        }
    }

# ---------------------------------------------------------------------------
# 认证
# ---------------------------------------------------------------------------
AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LOGIN_URL = "/admin/login/"
LOGIN_REDIRECT_URL = "/admin/"
LOGOUT_REDIRECT_URL = "/admin/login/"

# ---------------------------------------------------------------------------
# 国际化
# ---------------------------------------------------------------------------
LANGUAGE_CODE = "zh-hans"
TIME_ZONE = "Asia/Shanghai"
USE_I18N = True
USE_TZ = True

# ---------------------------------------------------------------------------
# 静态文件与媒体文件
# ---------------------------------------------------------------------------
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]

MEDIA_URL = "/media/"
_media_root = Path(os.environ.get("DJANGO_MEDIA_ROOT", str(BASE_DIR / "media")))
if not _media_root.is_absolute():
    _media_root = BASE_DIR / _media_root
MEDIA_ROOT = _media_root

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": (
            "django.contrib.staticfiles.storage.StaticFilesStorage"
            if DEBUG
            else "whitenoise.storage.CompressedManifestStaticFilesStorage"
        )
    },
}

# ---------------------------------------------------------------------------
# 文档上传策略
# ---------------------------------------------------------------------------
HINADMS_MAX_UPLOAD_MB = int(os.environ.get("HINADMS_MAX_UPLOAD_MB", "50"))
HINADMS_MAX_UPLOAD_BYTES = HINADMS_MAX_UPLOAD_MB * 1024 * 1024

ALLOWED_DOCUMENT_EXTENSIONS = {
    # 文档与表格
    "pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "txt", "md", "csv",
    "log", "json", "xml",
    # 工程图纸与三维模型
    "dwg", "dxf", "step", "stp", "iges", "igs", "stl",
    # 压缩包
    "zip", "rar", "7z",
    # 图片
    "png", "jpg", "jpeg", "gif", "bmp", "webp",
    # 自动化程序与组态（常见扩展名）
    "scl", "awl", "l5x", "gxw", "gx3", "smart", "hmi", "vw", "vhd",
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------------------------
# Unfold 后台主题与导航
# ---------------------------------------------------------------------------
def _can(perm: str):
    """生成 Unfold 侧边栏权限回调。"""

    def check(request) -> bool:
        return bool(
            request.user.is_authenticated
            and (request.user.is_superuser or request.user.has_perm(perm))
        )

    check.__name__ = f"can_{perm.replace('.', '_')}"
    return check


SITE_TITLE = "HINADMS · HINA 技术管理平台"
SITE_HEADER = "HINADMS"
SITE_SUBHEADER = "HINA 技术管理平台"
SITE_VERSION = "v0.1.0"

UNFOLD = {
    "SITE_TITLE": SITE_TITLE,
    "SITE_HEADER": SITE_HEADER,
    "SITE_SUBHEADER": SITE_SUBHEADER,
    "SITE_VERSION": SITE_VERSION,
    "SITE_URL": "/admin/",
    "SITE_ICON": {
        "light": lambda request: static("img/logo.svg"),
        "dark": lambda request: static("img/logo.svg"),
    },
    "SITE_LOGO": {
        "light": lambda request: static("img/logo-wide.svg"),
        "dark": lambda request: static("img/logo-wide-dark.svg"),
    },
    "SITE_FAVICONS": [
        {
            "rel": "icon",
            "sizes": "any",
            "type": "image/svg+xml",
            "href": lambda request: static("img/logo.svg"),
        }
    ],
    "SHOW_HISTORY": True,
    "SHOW_VIEW_ON_SITE": False,
    "SHOW_BACK_BUTTON": False,
    "SHOW_UI_WARNINGS": False,
    "DASHBOARD_CALLBACK": "core.dashboard.dashboard_callback",
    "STYLES": [lambda request: static("css/hina.css")],
    "BORDER_RADIUS": "8px",
    "COLORS": {
        "base": {
            "50": "#f8fafc",
            "100": "#f1f5f9",
            "200": "#e2e8f0",
            "300": "#cbd5e1",
            "400": "#94a3b8",
            "500": "#64748b",
            "600": "#475569",
            "700": "#334155",
            "800": "#1e293b",
            "900": "#0f172a",
            "950": "#020617",
        },
        "primary": {
            "50": "#eff6ff",
            "100": "#dbeafe",
            "200": "#bfdbfe",
            "300": "#93c5fd",
            "400": "#60a5fa",
            "500": "#3b82f6",
            "600": "#2563eb",
            "700": "#1d4ed8",
            "800": "#1e40af",
            "900": "#1e3a8a",
            "950": "#172554",
        },
        "font": {
            "subtle-light": "var(--color-base-500)",
            "subtle-dark": "var(--color-base-400)",
            "default-light": "var(--color-base-600)",
            "default-dark": "var(--color-base-300)",
            "important-light": "var(--color-base-900)",
            "important-dark": "var(--color-base-100)",
        },
    },
    "SIDEBAR": {
        "show_search": True,
        "show_all_applications": False,
        "navigation": [
            {
                "title": "工作台",
                "separator": False,
                "items": [
                    {
                        "title": "总览仪表盘",
                        "icon": "dashboard",
                        "link": reverse_lazy("admin:index"),
                    },
                ],
            },
            {
                "title": "技术管理",
                "separator": True,
                "items": [
                    {
                        "title": "项目台账",
                        "icon": "folder_open",
                        "link": reverse_lazy("admin:projects_project_changelist"),
                        "permission": _can("projects.view_project"),
                    },
                    {
                        "title": "任务与工单",
                        "icon": "task_alt",
                        "link": reverse_lazy("admin:projects_task_changelist"),
                        "permission": _can("projects.view_task"),
                    },
                    {
                        "title": "技术文档",
                        "icon": "description",
                        "link": reverse_lazy("admin:documents_document_changelist"),
                        "permission": _can("documents.view_document"),
                    },
                    {
                        "title": "文档分类",
                        "icon": "label",
                        "link": reverse_lazy("admin:documents_documentcategory_changelist"),
                        "permission": _can("documents.view_documentcategory"),
                    },
                    {
                        "title": "设备物料",
                        "icon": "memory",
                        "link": reverse_lazy("admin:engineering_material_changelist"),
                        "permission": _can("engineering.view_material"),
                    },
                    {
                        "title": "BOM 清单",
                        "icon": "receipt_long",
                        "link": reverse_lazy("admin:engineering_bomitem_changelist"),
                        "permission": _can("engineering.view_bomitem"),
                    },
                    {
                        "title": "出入库记录",
                        "icon": "swap_vert",
                        "link": reverse_lazy("admin:engineering_stockmovement_changelist"),
                        "permission": _can("engineering.view_stockmovement"),
                    },
                    {
                        "title": "供应商",
                        "icon": "local_shipping",
                        "link": reverse_lazy("admin:engineering_supplier_changelist"),
                        "permission": _can("engineering.view_supplier"),
                    },
                ],
            },
            {
                "title": "系统管理",
                "separator": True,
                "items": [
                    {
                        "title": "用户",
                        "icon": "person",
                        "link": reverse_lazy("admin:accounts_user_changelist"),
                        "permission": _can("accounts.view_user"),
                    },
                    {
                        "title": "部门",
                        "icon": "account_tree",
                        "link": reverse_lazy("admin:accounts_department_changelist"),
                        "permission": _can("accounts.view_department"),
                    },
                    {
                        "title": "角色与权限",
                        "icon": "shield_person",
                        "link": reverse_lazy("admin:auth_group_changelist"),
                        "permission": _can("auth.view_group"),
                    },
                    {
                        "title": "审计日志",
                        "icon": "history",
                        "link": reverse_lazy("admin:core_auditlog_changelist"),
                        "permission": _can("core.view_auditlog"),
                    },
                ],
            },
        ],
    },
}

# ---------------------------------------------------------------------------
# 日志
# ---------------------------------------------------------------------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": os.environ.get("DJANGO_LOG_LEVEL", "INFO")},
}
