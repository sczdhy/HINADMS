from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.models import AuditLog
from documents.models import DocumentCategory
from engineering.models import BomItem, Material, MaterialCategory, Supplier
from projects.models import Project, Task

User = get_user_model()


class ProjectModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.manager = User.objects.create_user(
            username="pm", password="pass-123456", name="项目经理"
        )
        cls.engineer = User.objects.create_user(
            username="eng", password="pass-123456", name="工程师"
        )

    def test_overdue_and_closed_flags(self):
        today = timezone.localdate()
        project = Project.objects.create(
            code="T-001",
            name="测试项目",
            manager=self.manager,
            status=Project.Status.COMMISSIONING,
            start_date=today - timedelta(days=20),
            deadline=today - timedelta(days=1),
        )
        self.assertTrue(project.is_overdue)
        self.assertFalse(project.is_closed)

        project.status = Project.Status.ACCEPTED
        self.assertFalse(project.is_overdue)
        self.assertTrue(project.is_closed)

        project.status = Project.Status.COMMISSIONING
        project.actual_end_date = today
        self.assertFalse(project.is_overdue)

    def test_clean_rejects_deadline_before_start(self):
        today = timezone.localdate()
        project = Project(
            code="T-002",
            name="日期校验",
            manager=self.manager,
            start_date=today,
            deadline=today - timedelta(days=1),
        )
        with self.assertRaises(ValidationError) as ctx:
            project.full_clean()
        self.assertIn("deadline", ctx.exception.message_dict)

    def test_progress_out_of_range_rejected(self):
        project = Project(code="T-003", name="进度校验", manager=self.manager, progress=120)
        with self.assertRaises(ValidationError) as ctx:
            project.full_clean()
        self.assertIn("progress", ctx.exception.message_dict)


class TaskModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.manager = User.objects.create_user(username="pm2", password="pass-123456")
        cls.project = Project.objects.create(
            code="T-100", name="任务测试项目", manager=cls.manager
        )

    def test_completed_at_follows_status(self):
        task = Task.objects.create(project=self.project, title="完成任务")
        self.assertIsNone(task.completed_at)

        task.status = Task.Status.DONE
        task.save()
        self.assertIsNotNone(task.completed_at)

        task.status = Task.Status.IN_PROGRESS
        task.save()
        self.assertIsNone(task.completed_at)

    def test_overdue_only_for_open_tasks(self):
        yesterday = timezone.localdate() - timedelta(days=1)
        task = Task.objects.create(
            project=self.project, title="逾期任务", due_date=yesterday, status=Task.Status.TODO
        )
        self.assertTrue(task.is_overdue)
        self.assertTrue(task.is_open)

        task.status = Task.Status.DONE
        task.save()
        self.assertFalse(task.is_overdue)
        self.assertFalse(task.is_open)


class ProjectAdminActionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser(
            username="root", password="pass-123456", email="root@example.com"
        )
        cls.manager = User.objects.create_user(username="pm3", password="pass-123456")

    def setUp(self):
        self.client.force_login(self.admin)

    def test_sync_progress_from_tasks_action(self):
        project = Project.objects.create(
            code="T-200", name="进度同步", manager=self.manager, progress=5
        )
        Task.objects.create(project=project, title="A", status=Task.Status.DONE)
        Task.objects.create(project=project, title="B", status=Task.Status.DONE)
        Task.objects.create(project=project, title="C", status=Task.Status.CANCELLED)
        Task.objects.create(project=project, title="D", status=Task.Status.IN_PROGRESS)

        response = self.client.post(
            reverse("admin:projects_project_changelist"),
            {"action": "sync_progress_from_tasks", "_selected_action": [str(project.pk)]},
        )
        self.assertEqual(response.status_code, 302)
        project.refresh_from_db()
        self.assertEqual(project.progress, 67)  # 2 完成 / 3 非取消任务
        self.assertTrue(
            AuditLog.objects.filter(
                action=AuditLog.Action.STATUS, object_id=str(project.pk), object_repr__contains="T-200"
            ).exists()
        )

    def test_export_bom_csv_action(self):
        project = Project.objects.create(code="T-201", name="BOM 导出", manager=self.manager)
        category = MaterialCategory.objects.create(code="PLC", name="PLC 控制器")
        material = Material.objects.create(
            code="MAT-1",
            name="测试 PLC",
            category=category,
            reference_price=Decimal("1000.00"),
            safety_stock=Decimal("1"),
        )
        BomItem.objects.create(project=project, material=material, quantity=Decimal("2"))

        response = self.client.post(
            reverse("admin:projects_project_changelist"),
            {"action": "export_bom_csv", "_selected_action": [str(project.pk)]},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/csv", response["Content-Type"])
        body = response.content.decode("utf-8-sig")
        self.assertIn("T-201", body)
        self.assertIn("MAT-1", body)
        self.assertIn("2000.00", body)
        self.assertTrue(
            AuditLog.objects.filter(action=AuditLog.Action.EXPORT, object_repr__contains="BOM").exists()
        )


class DocumentPlaceholderTests(TestCase):
    """确保跨应用导入在测试环境中可用（DocumentCategory 供 BOM 关联场景复用）。"""

    def test_category_str(self):
        category = DocumentCategory.objects.create(code="X", name="测试分类")
        self.assertEqual(str(category), "测试分类")
