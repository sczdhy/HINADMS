"""HINADMS 根路由。"""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

from core import views as core_views

urlpatterns = [
    path("", RedirectView.as_view(url="/admin/", permanent=False), name="home"),
    path("healthz", core_views.healthz, name="healthz"),
    path("documents/", include("documents.urls")),
    path("admin/", admin.site.urls),
]

if settings.DEBUG:
    # 开发环境直接提供媒体文件预览；生产环境只允许通过受保护的下载视图访问。
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

admin.site.site_header = settings.SITE_HEADER
admin.site.site_title = settings.SITE_TITLE
admin.site.index_title = "工作台"
