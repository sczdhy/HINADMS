from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from core.models import AuditLog
from engineering.models import BomItem, Material, MaterialCategory, StockMovement, Supplier
from engineering.services import export_materials_csv
from projects.models import Project

User = get_user_model()


class StockMovementTests(TestCase):
    def setUp(self):
        self.category = MaterialCategory.objects.create(code="PLC", name="PLC 控制器")
        self.material = Material.objects.create(
            code="MAT-001",
            name="测试 PLC",
            category=self.category,
            unit="台",
            safety_stock=Decimal("5"),
            reference_price=Decimal("1000.00"),
        )

    def test_in_and_out_update_stock(self):
        StockMovement.objects.create(
            material=self.material, kind=StockMovement.Kind.IN, quantity=Decimal("10")
        )
        self.material.refresh_from_db()
        self.assertEqual(self.material.stock, Decimal("10.00"))

        StockMovement.objects.create(
            material=self.material, kind=StockMovement.Kind.OUT, quantity=Decimal("3.5")
        )
        self.material.refresh_from_db()
        self.assertEqual(self.material.stock, Decimal("6.50"))

    def test_out_more_than_stock_rejected(self):
        StockMovement.objects.create(
            material=self.material, kind=StockMovement.Kind.IN, quantity=Decimal("2")
        )
        with self.assertRaises(ValidationError):
            StockMovement.objects.create(
                material=self.material, kind=StockMovement.Kind.OUT, quantity=Decimal("3")
            )
        self.material.refresh_from_db()
        self.assertEqual(self.material.stock, Decimal("2.00"))

    def test_full_clean_reports_insufficient_stock(self):
        movement = StockMovement(
            material=self.material, kind=StockMovement.Kind.OUT, quantity=Decimal("20")
        )
        with self.assertRaises(ValidationError) as ctx:
            movement.full_clean()
        self.assertIn("库存不足", str(ctx.exception.message_dict["quantity"]))

    def test_movement_cannot_be_modified(self):
        movement = StockMovement.objects.create(
            material=self.material, kind=StockMovement.Kind.IN, quantity=Decimal("1")
        )
        movement.quantity = Decimal("5")
        with self.assertRaises(ValidationError):
            movement.save()

    def test_material_low_stock_and_value(self):
        StockMovement.objects.create(
            material=self.material, kind=StockMovement.Kind.IN, quantity=Decimal("3")
        )
        self.material.refresh_from_db()
        self.assertTrue(self.material.is_low_stock)
        self.assertEqual(self.material.stock_value, Decimal("3000.00"))


class BomItemTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="u1", password="pass-123456")
        cls.project = Project.objects.create(code="P-001", name="BOM 项目", manager=cls.user)
        cls.category = MaterialCategory.objects.create(code="HMI", name="人机界面")
        cls.material = Material.objects.create(
            code="MAT-HMI-001",
            name="触摸屏",
            category=cls.category,
            unit="台",
            reference_price=Decimal("1500.00"),
        )

    def test_blank_unit_price_uses_reference_price_snapshot(self):
        item = BomItem.objects.create(
            project=self.project, material=self.material, quantity=Decimal("2")
        )
        self.assertEqual(item.unit_price, Decimal("1500.00"))
        self.assertEqual(item.subtotal, Decimal("3000.00"))

        self.material.reference_price = Decimal("1800.00")
        self.material.save()
        item.refresh_from_db()
        self.assertEqual(item.subtotal, Decimal("3000.00"))

        new_item = BomItem.objects.create(
            project=Project.objects.create(code="P-002", name="新项目", manager=self.user),
            material=self.material,
            quantity=Decimal("1"),
        )
        self.assertEqual(new_item.unit_price, Decimal("1800.00"))

    def test_explicit_price_preserved(self):
        item = BomItem.objects.create(
            project=self.project,
            material=self.material,
            quantity=Decimal("2"),
            unit_price=Decimal("1400.00"),
        )
        self.assertEqual(item.subtotal, Decimal("2800.00"))

    def test_duplicate_material_in_project_rejected(self):
        BomItem.objects.create(project=self.project, material=self.material, quantity=Decimal("1"))
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                BomItem.objects.create(
                    project=self.project, material=self.material, quantity=Decimal("2")
                )

    def test_material_export_csv(self):
        from django.test import RequestFactory

        supplier = Supplier.objects.create(name="测试供应商")
        self.material.supplier = supplier
        self.material.save()
        request = RequestFactory().get("/")
        response = export_materials_csv(
            [self.material], request=request, user=self.user, label="测试导出"
        )
        self.assertIn("text/csv", response["Content-Type"])
        body = response.content.decode("utf-8-sig")
        self.assertIn("MAT-HMI-001", body)
        self.assertIn("预警", body)  # 库存 0 <= 安全库存 0
        self.assertTrue(AuditLog.objects.filter(action=AuditLog.Action.EXPORT).exists())


class EngineeringAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser(
            username="root2", password="pass-123456", email="root2@example.com"
        )
        cls.category = MaterialCategory.objects.create(code="LV2", name="低压电器")
        cls.material = Material.objects.create(
            code="MAT-LV-001",
            name="接触器",
            category=cls.category,
            unit="个",
            safety_stock=Decimal("2"),
        )

    def setUp(self):
        self.client.force_login(self.admin)

    def _payload(self, kind, quantity):
        return {
            "material": str(self.material.pk),
            "kind": kind,
            "quantity": quantity,
            "project": "",
            "operator": "",
            "reference": "TEST-001",
            "note": "测试流水",
            "created_at": "",
        }

    def test_admin_insufficient_stock_shows_error(self):
        response = self.client.post(
            reverse("admin:engineering_stockmovement_add"),
            self._payload(StockMovement.Kind.OUT, "10"),
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "库存不足")
        self.assertEqual(StockMovement.objects.count(), 0)
        self.material.refresh_from_db()
        self.assertEqual(self.material.stock, Decimal("0.00"))

    def test_admin_stock_movement_create_and_audit(self):
        response = self.client.post(
            reverse("admin:engineering_stockmovement_add"),
            self._payload(StockMovement.Kind.IN, "8"),
        )
        self.assertEqual(response.status_code, 302)
        self.material.refresh_from_db()
        self.assertEqual(self.material.stock, Decimal("8.00"))
        movement = StockMovement.objects.get()
        self.assertEqual(movement.operator, self.admin)
        log = AuditLog.objects.filter(action=AuditLog.Action.CREATE, model_label="engineering.StockMovement").first()
        self.assertIsNotNone(log)
        self.assertIn("入库", log.message)

        response = self.client.post(
            reverse("admin:engineering_stockmovement_add"),
            self._payload(StockMovement.Kind.OUT, "3"),
        )
        self.assertEqual(response.status_code, 302)
        self.material.refresh_from_db()
        self.assertEqual(self.material.stock, Decimal("5.00"))

    def test_stock_movement_is_read_only_in_admin(self):
        movement = StockMovement.objects.create(
            material=self.material, kind=StockMovement.Kind.IN, quantity=Decimal("1")
        )
        response = self.client.get(
            reverse("admin:engineering_stockmovement_change", args=[movement.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'name="_save"')

        response = self.client.post(
            reverse("admin:engineering_stockmovement_change", args=[movement.pk]),
            self._payload(StockMovement.Kind.IN, "99"),
        )
        self.assertEqual(response.status_code, 403)
