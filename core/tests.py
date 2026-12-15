import json
from datetime import timedelta
from decimal import Decimal
from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import Department
from config.codespaces import codespace_host_and_origin, codespaces_trusted_values
from core.audit import record_audit
from core.bootstrap import sync_roles
from core.models import AuditLog
from core.testutils import TempMediaMixin
from documents.models import Document, DocumentCategory, DocumentRevision
from engineering.models import BomItem, Material, MaterialCategory, StockMovement
from projects.models import Project, Task

User = get_user_model()


class CodespacesDetectionTests(SimpleTestCase):
    def test_detects_codespace_host_and_https_origin(self):
        host, origin = codespace_host_and_origin(
            {
                "CODESPACE_NAME": "fuzzy-bassoon-4jj6rgr7v47h5r45",
                "GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN": "app.github.dev",
            }
        )
        self.assertEqual(host, "fuzzy-bassoon-4jj6rgr7v47h5r45-8000.app.github.dev")
        self.assertEqual(origin, "https://fuzzy-bassoon-4jj6rgr7v47h5r45-8000.app.github.dev")

        # 未提供转发域名时使用默认的 app.github.dev
        self.assertEqual(
            codespace_host_and_origin({"CODESPACE_NAME": "demo"}),
            ("demo-8000.app.github.dev", "https://demo-8000.app.github.dev"),
        )

        # 同时返回通配项，兼容端口预览与域名变化
        hosts, origins = codespaces_trusted_values(
            {"CODESPACE_NAME": "demo", "GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN": "app.github.dev"}
        )
        self.assertEqual(hosts, ["demo-8000.app.github.dev", ".app.github.dev"])
        self.assertEqual(origins[:2], ["https://demo-8000.app.github.dev", "https://*.app.github.dev"])
        # Codespaces 转发层可能将 Origin 重写为 localhost:8000
        self.assertIn("https://localhost:8000", origins)
        self.assertIn("http://127.0.0.1:8000", origins)

        # 只有 CODESPACES=true 时也信任通配域名
        hosts_only, origins_only = codespaces_trusted_values({"CODESPACES": "true"})
        self.assertEqual(hosts_only, [".app.github.dev"])
        self.assertEqual(origins_only[:1], ["https://*.app.github.dev"])
        self.assertIn("https://localhost:8000", origins_only)

    def test_returns_none_outside_codespaces(self):
        self.assertIsNone(codespace_host_and_origin({}))
        self.assertIsNone(codespace_host_and_origin({"CODESPACE_NAME": "   "}))
        self.assertEqual(codespaces_trusted_values({}), ([], []))
        self.assertEqual(codespaces_trusted_values({"CODESPACES": "false"}), ([], []))


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class BootstrapCommandTests(TempMediaMixin, TestCase):
    def test_init_roles_creates_roles_departments_and_admin(self):
        out = StringIO()
        call_command("init_roles", admin_password="Init@123456", stdout=out)
        self.assertEqual(Department.objects.count(), 6)
        for role in ["系统管理员", "技术经理", "工程师", "只读访客"]:
            self.assertTrue(Group.objects.get(name=role).permissions.exists())

        admin = User.objects.get(username="admin")
        self.assertTrue(admin.is_superuser)
        self.assertTrue(admin.is_staff)
        self.assertTrue(admin.check_password("Init@123456"))

        # 再次执行不重置已有管理员密码、不重复创建数据
        call_command("init_roles", admin_password="Other@123456", stdout=StringIO())
        admin.refresh_from_db()
        self.assertTrue(admin.check_password("Init@123456"))
        self.assertEqual(User.objects.filter(username="admin").count(), 1)
        self.assertIn("已创建超级管理员", out.getvalue())

    def test_seed_demo_is_idempotent(self):
        out = StringIO()
        call_command("seed_demo", stdout=out)

        def snapshot():
            return {
                "users": User.objects.count(),
                "departments": Department.objects.count(),
                "projects": Project.objects.count(),
                "tasks": Task.objects.count(),
                "documents": Document.objects.count(),
                "revisions": DocumentRevision.objects.count(),
                "materials": Material.objects.count(),
                "movements": StockMovement.objects.count(),
                "bom": BomItem.objects.count(),
            }

        first = snapshot()
        self.assertEqual(first["users"], 5)
        self.assertEqual(first["projects"], 5)
        self.assertEqual(first["documents"], 8)
        self.assertEqual(first["revisions"], 8)
        self.assertEqual(first["materials"], 18)
        self.assertGreater(first["tasks"], 10)
        self.assertGreater(first["bom"], 20)
        self.assertIn("演示账号", out.getvalue())

        # 业务数据关系正确
        self.assertFalse(StockMovement.objects.filter(kind=StockMovement.Kind.OUT, project__isnull=True).exists())
        plc = Material.objects.get(code="MAT-PLC-001")
        self.assertEqual(plc.stock, Decimal("6.00"))  # 期初 7 - 领用 1
        servo = Material.objects.get(code="MAT-SERVO-002")
        self.assertEqual(servo.stock, Decimal("0.00"))
        self.assertTrue(servo.is_low_stock)
        manager = User.objects.get(username="manager")
        self.assertTrue(manager.groups.filter(name="技术经理").exists())
        self.assertTrue(manager.check_password("Manager@Hinadms2026"))
        self.assertEqual(Project.objects.get(code="HN-2026-001").bom_items.count(), 10)

        # 幂等：第二次执行不会新增任何记录
        call_command("seed_demo", stdout=StringIO())
        self.assertEqual(snapshot(), first)


class DashboardAndAdminTests(TempMediaMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        sync_roles()
        cls.dept = Department.objects.create(name="技术部", code="TECH")
        cls.admin = User.objects.create_superuser(
            username="admin_t", password="pass-123456", email="admin_t@example.com", name="管理员"
        )
        cls.staff = User.objects.create_user(
            username="viewer_t", password="pass-123456", name="访客", is_staff=True
        )
        cls.staff.groups.add(Group.objects.get(name="只读访客"))
        cls.no_perm = User.objects.create_user(
            username="noperm_t", password="pass-123456", name="无权限", is_staff=True
        )
        today = timezone.localdate()
        cls.project = Project.objects.create(
            code="HN-UI-001",
            name="仪表盘演示项目",
            customer="测试客户",
            manager=cls.admin,
            status=Project.Status.PROGRAMMING,
            priority=Project.Priority.HIGH,
            deadline=today + timedelta(days=5),
            start_date=today - timedelta(days=10),
            progress=50,
        )
        cls.task = Task.objects.create(
            project=cls.project,
            title="仪表盘演示任务",
            assignee=cls.admin,
            status=Task.Status.IN_PROGRESS,
            due_date=today - timedelta(days=1),
            priority=Task.Priority.HIGH,
        )
        cls.doc_category = DocumentCategory.objects.create(code="PLAN", name="方案设计")
        cls.doc = Document(
            doc_no="UI-DOC-001",
            title="仪表盘演示文档",
            project=cls.project,
            category=cls.doc_category,
            version="A.0",
            author=cls.admin,
            created_by=cls.admin,
            file=ContentFile(b"dashboard-demo", name="demo.md"),
        )
        cls.doc._uploaded_by = cls.admin
        cls.doc.save()
        cls.mat_category = MaterialCategory.objects.create(code="PLC", name="PLC 控制器")
        cls.material = Material.objects.create(
            code="UI-MAT-001",
            name="仪表盘演示 PLC",
            category=cls.mat_category,
            unit="台",
            safety_stock=Decimal("5"),
            reference_price=Decimal("2000.00"),
        )
        StockMovement.objects.create(
            material=cls.material, kind=StockMovement.Kind.IN, quantity=Decimal("2")
        )
        cls.bom = BomItem.objects.create(
            project=cls.project, material=cls.material, quantity=Decimal("2")
        )
        cls.audit = record_audit(
            AuditLog.Action.OTHER, user=cls.admin, obj=cls.project, message="测试审计"
        )

    def test_healthz(self):
        response = self.client.get("/healthz")
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.content)
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["service"], "HINADMS")

    def test_dashboard_requires_login(self):
        response = self.client.get("/admin/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/admin/login/", response["Location"])

    def test_dashboard_renders_for_superuser(self):
        self.client.force_login(self.admin)
        response = self.client.get("/admin/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "HINA 技术管理平台")
        self.assertContains(response, "重点在行项目")
        self.assertContains(response, "仪表盘演示项目")
        self.assertContains(response, "仪表盘演示任务")
        self.assertContains(response, "仪表盘演示文档")
        self.assertContains(response, "仪表盘演示 PLC")
        self.assertContains(response, "hina-hero")
        dash = response.context["hina_dashboard"]
        labels = [kpi["label"] for kpi in dash["kpis"]]
        self.assertEqual(labels, ["在行项目", "待办任务", "技术文档", "库存预警", "BOM 成本合计"])
        self.assertGreaterEqual(dash["totals"]["bom_total"], Decimal("4000.00"))

    def test_dashboard_renders_for_viewer_role(self):
        self.client.force_login(self.staff)
        response = self.client.get("/admin/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "仪表盘演示项目")
        self.client.force_login(self.no_perm)
        response = self.client.get("/admin/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "尚未分配业务模块权限")
        self.assertEqual(response.context["hina_dashboard"]["kpis"], [])

    def test_admin_pages_render(self):
        self.client.force_login(self.admin)
        urls = [
            reverse("admin:index"),
            reverse("admin:projects_project_changelist"),
            reverse("admin:projects_project_add"),
            reverse("admin:projects_task_changelist"),
            reverse("admin:projects_task_add"),
            reverse("admin:documents_document_changelist"),
            reverse("admin:documents_document_add"),
            reverse("admin:documents_documentcategory_changelist"),
            reverse("admin:engineering_material_changelist"),
            reverse("admin:engineering_material_add"),
            reverse("admin:engineering_materialcategory_changelist"),
            reverse("admin:engineering_supplier_changelist"),
            reverse("admin:engineering_stockmovement_changelist"),
            reverse("admin:engineering_stockmovement_add"),
            reverse("admin:engineering_bomitem_changelist"),
            reverse("admin:engineering_bomitem_add"),
            reverse("admin:accounts_user_changelist"),
            reverse("admin:accounts_user_add"),
            reverse("admin:accounts_department_changelist"),
            reverse("admin:auth_group_changelist"),
            reverse("admin:core_auditlog_changelist"),
            reverse("admin:projects_project_change", args=[self.project.pk]),
            reverse("admin:projects_task_change", args=[self.task.pk]),
            reverse("admin:documents_document_change", args=[self.doc.pk]),
            reverse("admin:engineering_material_change", args=[self.material.pk]),
            reverse("admin:engineering_stockmovement_change", args=[StockMovement.objects.first().pk]),
            reverse("admin:engineering_bomitem_change", args=[self.bom.pk]),
            reverse("admin:accounts_user_change", args=[self.admin.pk]),
            reverse("admin:core_auditlog_change", args=[self.audit.pk]),
        ]
        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
        # 文档版本内联区域存在
        response = self.client.get(reverse("admin:documents_document_change", args=[self.doc.pk]))
        self.assertContains(response, "demo.md")

    def test_audit_log_admin_is_read_only(self):
        self.client.force_login(self.admin)
        url = reverse("admin:core_auditlog_changelist")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        response = self.client.get(reverse("admin:core_auditlog_add"))
        self.assertEqual(response.status_code, 403)
        response = self.client.post(
            reverse("admin:core_auditlog_change", args=[self.audit.pk]), {"message": "hack"}
        )
        self.assertEqual(response.status_code, 403)
        self.audit.refresh_from_db()
        self.assertEqual(self.audit.message, "测试审计")

    def test_login_logout_and_failure_are_audited(self):
        self.client.logout()
        self.assertTrue(self.client.login(username="admin_t", password="pass-123456"))
        self.assertTrue(
            AuditLog.objects.filter(action=AuditLog.Action.LOGIN, user=self.admin).exists()
        )
        self.client.logout()
        self.assertTrue(
            AuditLog.objects.filter(action=AuditLog.Action.LOGOUT, user=self.admin).exists()
        )
        self.assertFalse(self.client.login(username="admin_t", password="wrong-password"))
        failed = AuditLog.objects.filter(action=AuditLog.Action.LOGIN_FAILED).first()
        self.assertIsNotNone(failed)
        self.assertIn("admin_t", failed.message)

    def test_viewer_cannot_open_add_pages(self):
        self.client.force_login(self.staff)
        response = self.client.get(reverse("admin:projects_project_add"))
        self.assertEqual(response.status_code, 403)
        response = self.client.get(reverse("admin:projects_project_changelist"))
        self.assertEqual(response.status_code, 200)
