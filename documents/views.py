"""受保护的技术文档下载视图。"""

from __future__ import annotations

import os

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import F
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404

from core.audit import record_audit
from core.models import AuditLog

from .models import Document, DocumentRevision


def _ensure_can_download(user) -> None:
    if not (user.is_superuser or user.has_perm("documents.view_document")):
        raise PermissionDenied("您没有下载技术文档的权限。")


def _download_name(doc: Document, version: str, original_name: str) -> str:
    ext = os.path.splitext(original_name)[1]
    stem = f"{doc.doc_no}_{doc.title}_{version}"
    cleaned = "".join(
        ch if (ch.isalnum() or ch in {"-", "_", ".", "(", ")"}) else "_" for ch in stem
    )
    return f"{cleaned[:140]}{ext}"[:180]


def _open_file_response(field_file, download_name: str) -> FileResponse:
    try:
        handle = field_file.open("rb")
    except (FileNotFoundError, OSError):
        raise Http404("文件不存在或已被移动，请联系管理员。")
    return FileResponse(handle, as_attachment=True, filename=download_name)


@login_required
def download_document(request, pk: int):
    doc = get_object_or_404(Document.objects.select_related("project"), pk=pk)
    _ensure_can_download(request.user)
    if not doc.file:
        raise Http404("该文档尚未上传文件。")
    response = _open_file_response(
        doc.file, _download_name(doc, doc.version, os.path.basename(doc.file.name))
    )
    Document.objects.filter(pk=doc.pk).update(download_count=F("download_count") + 1)
    record_audit(
        AuditLog.Action.DOWNLOAD,
        user=request.user,
        obj=doc,
        request=request,
        message=f"下载文档 {doc.doc_no} v{doc.version}（{doc.title}）",
    )
    return response


@login_required
def download_revision(request, pk: int):
    revision = get_object_or_404(
        DocumentRevision.objects.select_related("document", "document__project"), pk=pk
    )
    _ensure_can_download(request.user)
    if not revision.file:
        raise Http404("该版本没有可下载的文件。")
    doc = revision.document
    response = _open_file_response(
        revision.file,
        _download_name(doc, revision.version, revision.file_name or os.path.basename(revision.file.name)),
    )
    Document.objects.filter(pk=doc.pk).update(download_count=F("download_count") + 1)
    record_audit(
        AuditLog.Action.DOWNLOAD,
        user=request.user,
        obj=doc,
        request=request,
        message=(
            f"下载文档 {doc.doc_no} 历史版本 r{revision.revision_no}"
            f"（v{revision.version}，{revision.file_name}）"
        ),
    )
    return response
