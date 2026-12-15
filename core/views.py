from django.db import connection
from django.http import JsonResponse


def healthz(request):
    """存活与数据库连通性探针，供 Docker / 负载均衡使用。"""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:  # pragma: no cover - 依赖真实数据库故障
        return JsonResponse({"status": "error", "service": "HINADMS"}, status=503)
    return JsonResponse({"status": "ok", "service": "HINADMS", "version": "0.1.0"})
