from django import forms
from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils.html import format_html
from unfold.admin import TabularInline

from core.admin_mixin import AuditedModelAdmin
from core.audit import record_audit
from core.models import AuditLog

from .models import (
    Document,
    DocumentCategory,
    DocumentRevision,
    format_file_size,
    validate_document_file,
)
from .services import export_documents_csv

STATUS_TONES = {
    Document.Status.DRAFT: "slate",
    Document.Status.REVIEW: "amber",
    Document.Status.RELEASED: "green",
    Document.Status.OBSOLETE: "red",
}


class DocumentAdminForm(forms.ModelForm):
    class Meta:
        model = Document
        fields = "__all__"

    def clean_file(self):
        file = self.cleaned_data.get("file")
        if not file:
            return file
        try:
            validate_document_file(file)
        except ValidationError as exc:
            raise forms.ValidationError(exc.messages)
        return file


class DocumentRevisionInline(TabularInline):
    model = DocumentRevision
    extra = 0
    can_delete = False
    fields = (
        "revision_no",
        "version",
        "file_name",
        "size_display",
        "short_checksum",
        "note",
        "uploaded_by",
        "created_at",
        "download_link",
    )
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False

    @admin.display(description="大小")
    def size_display(self, obj):
        return format_file_size(obj.file_size)

    @admin.display(description="SHA-256")
    def short_checksum(self, obj):
        return obj.short_checksum

    @admin.display(description="文件")
    def download_link(self, obj):
        if not obj.pk or not obj.file:
            return "—"
        url = reverse("document-revision-download", args=[obj.pk])
        return format_html('<a class="hina-link" href="{}">下载</a>', url)


@admin.register(DocumentCategory)
class DocumentCategoryAdmin(AuditedModelAdmin):
    list_display = ("code", "name", "document_count", "description", "updated_at")
    search_fields = ("code", "name", "description")
    readonly_fields = ("created_at", "updated_at")
    ordering = ("code",)

    def get_queryset(self, request):
        from django.db.models import Count

        return super().get_queryset(request).annotate(document_count=Count("documents"))

    @admin.display(description="文档数", ordering="document_count")
    def document_count(self, obj):
        return obj.document_count


@admin.register(Document)
class DocumentAdmin(AuditedModelAdmin):
    form = DocumentAdminForm

    list_display = (
        "doc_no",
        "title",
        "project",
        "category",
        "version",
        "status_badge",
        "author",
        "updated_at",
        "file_link",
    )
    list_display_links = ("doc_no", "title")
    list_filter = ("status", "category", "project", "author")
    search_fields = (
        "doc_no",
        "title",
        "description",
        "tags",
        "project__code",
        "project__name",
        "author__name",
        "author__username",
    )
    autocomplete_fields = ("project", "author", "reviewer")
    readonly_fields = (
        "file_link",
        "download_count",
        "created_by",
        "last_modified_by",
        "created_at",
        "updated_at",
    )
    list_select_related = ("project", "category", "author")
    date_hierarchy = "updated_at"
    list_per_page = 25
    inlines = [DocumentRevisionInline]
    actions = ["submit_for_review", "publish_documents", "obsolete_documents", "export_document_list_csv"]
    fieldsets = (
        (
            "文档信息",
            {
                "fields": (
                    "doc_no",
                    "title",
                    "project",
                    "category",
                    "version",
                    "status",
                    "tags",
                    "author",
                    "reviewer",
                )
            },
        ),
        (
            "文件与说明",
            {"fields": ("file", "file_link", "description", "review_comment")},
        ),
        (
            "归档与记录",
            {
                "fields": (
                    "download_count",
                    "created_by",
                    "last_modified_by",
                    "created_at",
                    "updated_at",
                )
            },
        ),
    )

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("project", "category", "author", "reviewer")

    def save_model(self, request, obj, form, change):
        if not obj.created_by_id:
            obj.created_by = request.user
        obj.last_modified_by = request.user
        obj._uploaded_by = request.user
        super().save_model(request, obj, form, change)

    @admin.display(description="状态", ordering="status")
    def status_badge(self, obj):
        tone = STATUS_TONES.get(obj.status, "slate")
        return format_html(
            '<span class="hina-badge hina-tone-{}">{}</span>', tone, obj.get_status_display()
        )

    @admin.display(description="文件")
    def file_link(self, obj):
        if not obj.pk or not obj.file:
            return "—"
        url = reverse("document-download", args=[obj.pk])
        try:
            size = format_file_size(obj.file.size)
        except (OSError, ValueError):
            size = "文件缺失"
        return format_html(
            '<a class="hina-link" href="{}">下载</a> <span class="hina-muted">{}</span>',
            url,
            size,
        )

    @admin.action(description="提交审核（草稿 → 审核中）")
    def submit_for_review(self, request, queryset):
        targets = queryset.filter(status=Document.Status.DRAFT)
        count = 0
        for doc in targets:
            doc.status = Document.Status.REVIEW
            doc.last_modified_by = request.user
            doc._uploaded_by = request.user
            doc.save(update_fields=["status", "last_modified_by", "updated_at"])
            record_audit(
                AuditLog.Action.STATUS,
                user=request.user,
                obj=doc,
                message="文档提交审核",
                request=request,
            )
            count += 1
        self.message_user(request, f"已将 {count} 份草稿文档提交审核。", messages.SUCCESS)

    @admin.action(description="审核通过并发布（审核中 → 已发布）")
    def publish_documents(self, request, queryset):
        targets = queryset.filter(status=Document.Status.REVIEW)
        count = 0
        for doc in targets:
            doc.status = Document.Status.RELEASED
            if not doc.reviewer_id:
                doc.reviewer = request.user
            doc.last_modified_by = request.user
            doc._uploaded_by = request.user
            doc.save(update_fields=["status", "reviewer", "last_modified_by", "updated_at"])
            record_audit(
                AuditLog.Action.STATUS,
                user=request.user,
                obj=doc,
                message="文档审核通过并发布",
                request=request,
            )
            count += 1
        self.message_user(request, f"已发布 {count} 份审核中的文档。", messages.SUCCESS)

    @admin.action(description="标记为已作废")
    def obsolete_documents(self, request, queryset):
        targets = queryset.exclude(status=Document.Status.OBSOLETE)
        count = 0
        for doc in targets:
            doc.status = Document.Status.OBSOLETE
            doc.last_modified_by = request.user
            doc._uploaded_by = request.user
            doc.save(update_fields=["status", "last_modified_by", "updated_at"])
            record_audit(
                AuditLog.Action.STATUS,
                user=request.user,
                obj=doc,
                message="文档标记为已作废",
                request=request,
            )
            count += 1
        self.message_user(request, f"已将 {count} 份文档标记为已作废。", messages.SUCCESS)

    @admin.action(description="导出所选文档清单（CSV）")
    def export_document_list_csv(self, request, queryset):
        docs = queryset.select_related("project", "category", "author", "reviewer")
        return export_documents_csv(docs, request=request, user=request.user)
