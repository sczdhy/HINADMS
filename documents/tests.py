import hashlib

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from core.models import AuditLog
from core.testutils import TempMediaMixin
from documents.admin import DocumentAdminForm
from documents.models import (
    Document,
    DocumentCategory,
    DocumentRevision,
    format_file_size,
    validate_document_file,
)
from projects.models import Project

User = get_user_model()


class DocumentModelTests(TempMediaMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(
            username="author", password="pass-123456", name="编制人"
        )
        cls.project = Project.objects.create(code="HN-TEST-001", name="文档测试项目", manager=cls.user)
        cls.category = DocumentCategory.objects.create(code="PLAN", name="方案设计")

    def _new_document(self, **overrides):
        data = {
            "doc_no": "DOC-001",
            "title": "测试方案",
            "project": self.project,
            "category": self.category,
            "version": "A.0",
            "status": Document.Status.DRAFT,
            "author": self.user,
            "file": ContentFile(b"version-one", name="plan.md"),
        }
        data.update(overrides)
        doc = Document(**data)
        doc._uploaded_by = self.user
        doc.save()
        return doc

    def test_initial_save_creates_revision(self):
        doc = self._new_document()
        revisions = list(doc.revisions.all())
        self.assertEqual(len(revisions), 1)
        revision = revisions[0]
        self.assertEqual(revision.revision_no, 1)
        self.assertEqual(revision.version, "A.0")
        self.assertEqual(revision.file_name, "plan.md")
        self.assertEqual(revision.checksum, hashlib.sha256(b"version-one").hexdigest())
        self.assertEqual(revision.file_size, len(b"version-one"))
        self.assertEqual(revision.note, "初始版本")
        self.assertEqual(revision.uploaded_by, self.user)
        self.assertTrue(doc.file.name.startswith("documents/HN-TEST-001/"))
        self.assertTrue(doc.file.name.endswith("plan.md"))

    def test_replacing_file_creates_new_revision_and_keeps_history(self):
        doc = self._new_document()
        old_path = doc.file.name

        doc.version = "B.0"
        doc.file = ContentFile(b"version-two-longer", name="plan_v2.md")
        doc._uploaded_by = self.user
        doc.save()

        revisions = list(doc.revisions.order_by("-revision_no"))
        self.assertEqual(len(revisions), 2)
        self.assertEqual(revisions[0].revision_no, 2)
        self.assertEqual(revisions[0].version, "B.0")
        self.assertEqual(revisions[0].file_name, "plan_v2.md")
        self.assertEqual(revisions[0].checksum, hashlib.sha256(b"version-two-longer").hexdigest())
        self.assertEqual(revisions[0].note, "更新至版本 B.0")

        old_revision = revisions[1]
        self.assertEqual(old_revision.file.name, old_path)
        with old_revision.file.open("rb") as handle:
            self.assertEqual(handle.read(), b"version-one")

        # 仅修改元数据不会产生新版本
        doc.title = "测试方案（修订标题）"
        doc.save()
        self.assertEqual(doc.revisions.count(), 2)

    def test_doc_no_is_unique(self):
        self._new_document()
        from django.db import IntegrityError, transaction

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self._new_document(title="重复编号")

    @override_settings(HINADMS_MAX_UPLOAD_BYTES=8, HINADMS_MAX_UPLOAD_MB=1)
    def test_validate_file_size_limit(self):
        with self.assertRaises(ValidationError) as ctx:
            validate_document_file(SimpleUploadedFile("big.pdf", b"0123456789"))
        self.assertIn("超过上限", str(ctx.exception))

    def test_validate_file_extension(self):
        with self.assertRaises(ValidationError) as ctx:
            validate_document_file(SimpleUploadedFile("virus.exe", b"x"))
        self.assertIn("不支持的文件类型", str(ctx.exception))

        # 常见工程扩展名与大小写不敏感
        validate_document_file(SimpleUploadedFile("drawing.DWG", b"x"))
        validate_document_file(SimpleUploadedFile("program.scl", b"x"))

    def test_admin_form_rejects_bad_extension(self):
        form = DocumentAdminForm(
            data={
                "doc_no": "FORM-001",
                "title": "非法附件",
                "project": self.project.pk,
                "category": self.category.pk,
                "version": "A.0",
                "status": Document.Status.DRAFT,
                "tags": "",
                "author": self.user.pk,
                "reviewer": "",
                "description": "",
                "review_comment": "",
            },
            files={"file": SimpleUploadedFile("payload.exe", b"MZ")},
        )
        self.assertFalse(form.is_valid())
        self.assertIn("file", form.errors)

    def test_format_file_size(self):
        self.assertEqual(format_file_size(0), "0 B")
        self.assertEqual(format_file_size(1536), "1.5 KB")
        self.assertEqual(format_file_size(5 * 1024 * 1024), "5.0 MB")


class DocumentDownloadTests(TempMediaMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.author = User.objects.create_user(
            username="doc_author", password="pass-123456", name="编制人"
        )
        cls.reader = User.objects.create_user(
            username="doc_reader", password="pass-123456", name="读者", is_staff=True
        )
        cls.no_perm = User.objects.create_user(
            username="doc_noperm", password="pass-123456", name="无权限用户", is_staff=True
        )
        reader_perm = Permission.objects.get(
            content_type__app_label="documents", codename="view_document"
        )
        cls.reader.user_permissions.add(reader_perm)

        cls.category = DocumentCategory.objects.create(code="PLC", name="PLC 程序")
        cls.doc = Document(
            doc_no="DL-001",
            title="下载测试文档",
            category=cls.category,
            version="A.1",
            author=cls.author,
            file=ContentFile(b"secret-content-v1", name="程序说明.md"),
        )
        cls.doc._uploaded_by = cls.author
        cls.doc.save()

    def test_anonymous_redirected_to_login(self):
        response = self.client.get(reverse("document-download", args=[self.doc.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/admin/login/", response["Location"])

    def test_user_without_permission_forbidden(self):
        self.client.force_login(self.no_perm)
        response = self.client.get(reverse("document-download", args=[self.doc.pk]))
        self.assertEqual(response.status_code, 403)

    def test_authorized_download_increments_count_and_audits(self):
        self.client.force_login(self.reader)
        response = self.client.get(reverse("document-download", args=[self.doc.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment", response["Content-Disposition"])
        content = b"".join(response.streaming_content)
        self.assertEqual(content, b"secret-content-v1")
        response.close()

        self.doc.refresh_from_db()
        self.assertEqual(self.doc.download_count, 1)
        log = AuditLog.objects.filter(
            action=AuditLog.Action.DOWNLOAD, model_label="documents.Document", object_id=str(self.doc.pk)
        ).first()
        self.assertIsNotNone(log)
        self.assertEqual(log.user, self.reader)
        self.assertIn("DL-001", log.message)

    def test_revision_download(self):
        revision = self.doc.revisions.get()
        self.client.force_login(self.reader)
        response = self.client.get(reverse("document-revision-download", args=[revision.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(b"".join(response.streaming_content), b"secret-content-v1")
        response.close()
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.download_count, 1)
        self.assertTrue(
            AuditLog.objects.filter(
                action=AuditLog.Action.DOWNLOAD, message__contains="历史版本 r1"
            ).exists()
        )

    def test_missing_file_returns_404(self):
        import os

        doc = Document(
            doc_no="DL-MISSING",
            title="文件缺失场景",
            category=self.category,
            version="A.0",
            author=self.author,
            file=ContentFile(b"will-be-removed", name="missing.txt"),
        )
        doc._uploaded_by = self.author
        doc.save()
        os.remove(doc.file.path)

        self.client.force_login(self.reader)
        response = self.client.get(reverse("document-download", args=[doc.pk]))
        self.assertEqual(response.status_code, 404)
        doc.refresh_from_db()
        self.assertEqual(doc.download_count, 0)


class DocumentAdminWorkflowTests(TempMediaMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser(
            username="doc_admin", password="pass-123456", email="da@example.com"
        )
        cls.category = DocumentCategory.objects.create(code="ELE", name="电气图纸")
        cls.project = Project.objects.create(code="HN-ADM-001", name="后台流程项目", manager=cls.admin)

    def setUp(self):
        self.client.force_login(self.admin)

    def _create_doc(self):
        doc = Document(
            doc_no="FLOW-001",
            title="状态流转测试",
            project=self.project,
            category=self.category,
            version="A.0",
            author=self.admin,
            file=ContentFile(b"flow-content", name="flow.txt"),
        )
        doc._uploaded_by = self.admin
        doc.save()
        return doc

    def test_admin_add_document_with_file_creates_revision(self):
        data = {
            "doc_no": "ADM-DOC-001",
            "title": "后台新增文档",
            "project": str(self.project.pk),
            "category": str(self.category.pk),
            "version": "A.0",
            "status": Document.Status.DRAFT,
            "tags": "测试,新增",
            "author": str(self.admin.pk),
            "reviewer": "",
            "description": "通过后台新增",
            "review_comment": "",
            "revisions-TOTAL_FORMS": "0",
            "revisions-INITIAL_FORMS": "0",
            "revisions-MIN_NUM_FORMS": "0",
            "revisions-MAX_NUM_FORMS": "1000",
        }
        files = {"file": SimpleUploadedFile("admin_upload.txt", b"hello admin", content_type="text/plain")}
        response = self.client.post(reverse("admin:documents_document_add"), {**data, **files})
        self.assertEqual(response.status_code, 302, getattr(response, "context_data", {}).get("errors"))
        doc = Document.objects.get(doc_no="ADM-DOC-001")
        self.assertEqual(doc.revisions.count(), 1)
        self.assertEqual(doc.revisions.get().file_size, len(b"hello admin"))
        self.assertEqual(doc.created_by, self.admin)
        self.assertEqual(doc.last_modified_by, self.admin)
        self.assertTrue(
            AuditLog.objects.filter(
                action=AuditLog.Action.CREATE, model_label="documents.Document", object_id=str(doc.pk)
            ).exists()
        )

    def test_workflow_actions(self):
        doc = self._create_doc()
        url = reverse("admin:documents_document_changelist")

        response = self.client.post(
            url, {"action": "submit_for_review", "_selected_action": [str(doc.pk)]}
        )
        self.assertEqual(response.status_code, 302)
        doc.refresh_from_db()
        self.assertEqual(doc.status, Document.Status.REVIEW)
        self.assertEqual(doc.revisions.count(), 1)  # 状态流转不应产生新版本
        self.assertTrue(
            AuditLog.objects.filter(action=AuditLog.Action.STATUS, object_id=str(doc.pk)).exists()
        )

        self.client.post(url, {"action": "publish_documents", "_selected_action": [str(doc.pk)]})
        doc.refresh_from_db()
        self.assertEqual(doc.status, Document.Status.RELEASED)
        self.assertEqual(doc.reviewer, self.admin)

        self.client.post(url, {"action": "obsolete_documents", "_selected_action": [str(doc.pk)]})
        doc.refresh_from_db()
        self.assertEqual(doc.status, Document.Status.OBSOLETE)

    def test_export_documents_csv_action(self):
        doc = self._create_doc()
        response = self.client.post(
            reverse("admin:documents_document_changelist"),
            {"action": "export_document_list_csv", "_selected_action": [str(doc.pk)]},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/csv", response["Content-Type"])
        body = response.content.decode("utf-8-sig")
        self.assertIn("FLOW-001", body)
        self.assertIn("状态流转测试", body)
        self.assertTrue(
            AuditLog.objects.filter(action=AuditLog.Action.EXPORT, object_repr__contains="技术文档").exists()
        )
