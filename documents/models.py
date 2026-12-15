from __future__ import annotations

import hashlib
import os
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import Max
from django.urls import reverse
from django.utils import timezone

from projects.models import Project


def format_file_size(size: int | None) -> str:
    if size is None:
        return "0 B"
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            if unit == "B":
                return f"{int(value)} B"
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} GB"


def _safe_filename(filename: str) -> str:
    """去掉路径与控制字符，限制长度，保留中文文件名。"""
    name = os.path.basename(str(filename).replace("\\", "/")).replace("\x00", "").strip()
    if not name:
        name = "file"
    stem, ext = os.path.splitext(name)
    stem = stem[:80] or "file"
    ext = ext[:16]
    return f"{stem}{ext}"[:110]


def validate_document_file(file) -> None:
    """校验扩展名与文件大小。"""
    name = getattr(file, "name", "") or ""
    ext = os.path.splitext(name)[1].lower().lstrip(".")
    allowed = settings.ALLOWED_DOCUMENT_EXTENSIONS
    if ext not in allowed:
        raise ValidationError(
            f"不支持的文件类型 .{ext or '未知'}；允许的类型：{', '.join(sorted(allowed))}。"
        )
    try:
        size = getattr(file, "size", None)
    except OSError:
        size = None  # 存储文件丢失时不在元数据保存阶段阻断，下载时会给出明确提示。
    if size is not None and size > settings.HINADMS_MAX_UPLOAD_BYTES:
        raise ValidationError(
            f"文件大小 {format_file_size(size)} 超过上限 {settings.HINADMS_MAX_UPLOAD_MB} MB。"
        )


def document_upload_to(instance, filename: str) -> str:
    safe_name = _safe_filename(filename)
    # 记录用户原始文件名（去掉路径），供版本记录展示。
    instance._original_filename = safe_name
    if instance.project_id:
        project_part = instance.project.code
    else:
        project_part = "GENERAL"
    project_part = "".join(
        ch if (ch.isalnum() or ch in {"-", "_"}) else "_" for ch in project_part
    )[:40] or "GENERAL"
    date_part = timezone.localdate().strftime("%Y/%m")
    return f"documents/{project_part}/{date_part}/{uuid.uuid4().hex[:10]}_{safe_name}"


class DocumentCategory(models.Model):
    name = models.CharField("分类名称", max_length=80, unique=True)
    code = models.CharField("分类编码", max_length=20, unique=True)
    description = models.CharField("说明", max_length=200, blank=True)
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        verbose_name = "文档分类"
        verbose_name_plural = "文档分类"
        ordering = ["code"]

    def __str__(self) -> str:
        return self.name


class Document(models.Model):
    """技术文档主表；每次文件变更都会自动生成一条 DocumentRevision。"""

    class Status(models.TextChoices):
        DRAFT = "draft", "草稿"
        REVIEW = "review", "审核中"
        RELEASED = "released", "已发布"
        OBSOLETE = "obsolete", "已作废"

    doc_no = models.CharField("文档编号", max_length=60, unique=True)
    title = models.CharField("文档标题", max_length=200)
    project = models.ForeignKey(
        Project,
        verbose_name="所属项目",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="documents",
        help_text="公司级通用文档可不选择项目。",
    )
    category = models.ForeignKey(
        DocumentCategory,
        verbose_name="文档分类",
        on_delete=models.PROTECT,
        related_name="documents",
    )
    version = models.CharField("版本号", max_length=20, default="A.0")
    status = models.CharField(
        "状态", max_length=20, choices=Status.choices, default=Status.DRAFT, db_index=True
    )
    file = models.FileField("文件", upload_to=document_upload_to, max_length=300)
    description = models.TextField("文档说明", blank=True)
    tags = models.CharField(
        "标签", max_length=120, blank=True, help_text="多个标签用逗号分隔，便于搜索。"
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="编制人",
        on_delete=models.PROTECT,
        related_name="authored_documents",
    )
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="审核人",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_documents",
    )
    review_comment = models.TextField("审核意见", blank=True)
    download_count = models.PositiveIntegerField("下载次数", default=0, editable=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="上传人",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    last_modified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="最后修改人",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        verbose_name = "技术文档"
        verbose_name_plural = "技术文档"
        ordering = ["-updated_at"]
        indexes = [
            models.Index(fields=["status", "updated_at"]),
            models.Index(fields=["project", "category"]),
        ]

    def __str__(self) -> str:
        return f"{self.doc_no} {self.title}（{self.version}）"

    def get_absolute_url(self) -> str:
        return reverse("admin:documents_document_change", args=[self.pk])

    @property
    def status_tone(self) -> str:
        return {
            self.Status.DRAFT: "slate",
            self.Status.REVIEW: "amber",
            self.Status.RELEASED: "green",
            self.Status.OBSOLETE: "red",
        }.get(self.status, "slate")

    @property
    def file_size_display(self) -> str:
        try:
            return format_file_size(self.file.size)
        except (OSError, ValueError):
            return "文件缺失"

    def clean(self) -> None:
        errors = {}
        if self.file:
            try:
                validate_document_file(self.file)
            except ValidationError as exc:
                errors["file"] = exc.messages
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        old_file_name = None
        if self.pk:
            old_file_name = (
                Document.objects.filter(pk=self.pk).values_list("file", flat=True).first()
            )
        with transaction.atomic():
            super().save(*args, **kwargs)
            current_name = self.file.name if self.file else ""
            file_changed = bool(current_name) and (
                old_file_name is None or old_file_name != current_name
            )
            if file_changed:
                self._create_revision()

    def _create_revision(self) -> None:
        self.file.open("rb")
        hasher = hashlib.sha256()
        try:
            for chunk in iter(lambda: self.file.read(1024 * 1024), b""):
                hasher.update(chunk)
        finally:
            self.file.close()
        try:
            size = self.file.size or 0
        except OSError:
            size = 0
        next_no = (
            DocumentRevision.objects.filter(document_id=self.pk).aggregate(
                max_no=Max("revision_no")
            )["max_no"]
            or 0
        ) + 1
        original_name = getattr(self, "_original_filename", "") or os.path.basename(self.file.name)
        uploaded_by = (
            getattr(self, "_uploaded_by", None) or self.last_modified_by or self.created_by
        )
        note = "初始版本" if next_no == 1 else f"更新至版本 {self.version}"
        DocumentRevision.objects.create(
            document=self,
            revision_no=next_no,
            version=self.version,
            file=self.file.name,
            file_name=original_name,
            file_size=size,
            checksum=hasher.hexdigest(),
            note=note,
            uploaded_by=uploaded_by,
        )


class DocumentRevision(models.Model):
    """文档版本快照；文件路径与某个历史 Document.file 指向同一存储对象。"""

    document = models.ForeignKey(
        Document, verbose_name="文档", on_delete=models.CASCADE, related_name="revisions"
    )
    revision_no = models.PositiveIntegerField("修订号")
    version = models.CharField("版本号", max_length=20)
    file = models.FileField("文件", upload_to=document_upload_to, max_length=300)
    file_name = models.CharField("原始文件名", max_length=200)
    file_size = models.PositiveIntegerField("文件大小（字节）", default=0)
    checksum = models.CharField("SHA-256", max_length=64, blank=True)
    note = models.CharField("说明", max_length=200, blank=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="上传人",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="uploaded_revisions",
    )
    created_at = models.DateTimeField("上传时间", auto_now_add=True)

    class Meta:
        verbose_name = "文档版本"
        verbose_name_plural = "文档版本"
        ordering = ["-revision_no"]
        constraints = [
            models.UniqueConstraint(
                fields=["document", "revision_no"], name="uniq_document_revision_no"
            )
        ]

    def __str__(self) -> str:
        return f"{self.document.doc_no} r{self.revision_no}（{self.version}）"

    @property
    def size_display(self) -> str:
        return format_file_size(self.file_size)

    @property
    def short_checksum(self) -> str:
        return self.checksum[:12] if self.checksum else "—"
