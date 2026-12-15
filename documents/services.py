"""技术文档导出服务。"""

from __future__ import annotations

import csv

from django.http import HttpResponse
from django.utils import timezone

from core.audit import record_audit
from core.models import AuditLog

from .models import format_file_size


def export_documents_csv(documents, *, request, user) -> HttpResponse:
    rows: list[list[str]] = []
    count = 0
    for doc in documents:
        count += 1
        try:
            size_text = format_file_size(doc.file.size)
        except (OSError, ValueError):
            size_text = "—"
        rows.append(
            [
                doc.doc_no,
                doc.title,
                doc.project.code if doc.project else "",
                doc.project.name if doc.project else "",
                doc.category.name,
                doc.version,
                doc.get_status_display(),
                doc.author.display_name if doc.author else "",
                doc.reviewer.display_name if doc.reviewer else "",
                doc.tags,
                str(doc.download_count),
                size_text,
                timezone.localtime(doc.updated_at).strftime("%Y-%m-%d %H:%M"),
            ]
        )
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = (
        f'attachment; filename="HINADMS_DOCUMENTS_{timezone.localdate():%Y%m%d}.csv"'
    )
    response.write("\ufeff")
    writer = csv.writer(response)
    writer.writerow(
        [
            "文档编号",
            "文档标题",
            "项目编号",
            "项目名称",
            "文档分类",
            "版本号",
            "状态",
            "编制人",
            "审核人",
            "标签",
            "下载次数",
            "文件大小",
            "更新时间",
        ]
    )
    writer.writerows(rows)
    record_audit(
        AuditLog.Action.EXPORT,
        user=user,
        request=request,
        object_repr=f"技术文档清单（{count} 份）",
        message=f"导出技术文档清单，共 {count} 份",
    )
    return response
