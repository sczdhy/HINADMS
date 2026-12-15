from __future__ import annotations

from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models, transaction

from projects.models import Project

MIN_QUANTITY = Decimal("0.01")


class Supplier(models.Model):
    name = models.CharField("供应商名称", max_length=200, unique=True)
    contact = models.CharField("联系人", max_length=60, blank=True)
    phone = models.CharField("联系电话", max_length=40, blank=True)
    email = models.EmailField("邮箱", blank=True)
    address = models.CharField("地址", max_length=240, blank=True)
    notes = models.TextField("备注", blank=True)
    is_active = models.BooleanField("启用", default=True)
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        verbose_name = "供应商"
        verbose_name_plural = "供应商"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class MaterialCategory(models.Model):
    name = models.CharField("分类名称", max_length=80, unique=True)
    code = models.CharField("分类编码", max_length=20, unique=True)
    description = models.CharField("说明", max_length=200, blank=True)
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        verbose_name = "物料分类"
        verbose_name_plural = "物料分类"
        ordering = ["code"]

    def __str__(self) -> str:
        return self.name


class Material(models.Model):
    """设备/物料台账。库存数量只能通过出入库流水变动。"""

    code = models.CharField("物料编码", max_length=40, unique=True)
    name = models.CharField("物料名称", max_length=200)
    category = models.ForeignKey(
        MaterialCategory,
        verbose_name="物料分类",
        on_delete=models.PROTECT,
        related_name="materials",
    )
    brand = models.CharField("品牌", max_length=80, blank=True)
    model = models.CharField("型号", max_length=120, blank=True)
    specs = models.TextField("规格参数", blank=True)
    unit = models.CharField("单位", max_length=16, default="台")
    stock = models.DecimalField(
        "当前库存",
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
        editable=False,
    )
    safety_stock = models.DecimalField(
        "安全库存",
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    location = models.CharField("库位", max_length=80, blank=True)
    supplier = models.ForeignKey(
        Supplier,
        verbose_name="默认供应商",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="materials",
    )
    reference_price = models.DecimalField(
        "参考单价（元）",
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    notes = models.TextField("备注", blank=True)
    is_active = models.BooleanField("启用", default=True)
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        verbose_name = "设备物料"
        verbose_name_plural = "设备物料"
        ordering = ["code"]
        indexes = [
            models.Index(fields=["category", "is_active"]),
            models.Index(fields=["stock", "safety_stock"]),
        ]

    def __str__(self) -> str:
        return f"{self.code} {self.name}"

    @property
    def is_low_stock(self) -> bool:
        return self.stock <= self.safety_stock

    @property
    def stock_gap(self) -> Decimal:
        return self.stock - self.safety_stock

    @property
    def stock_value(self) -> Decimal:
        return self.stock * self.reference_price


class StockMovement(models.Model):
    """出入库流水。写入后不可修改/删除，错误通过反向流水冲正。"""

    class Kind(models.TextChoices):
        IN = "in", "入库"
        OUT = "out", "出库"

    material = models.ForeignKey(
        Material, verbose_name="设备物料", on_delete=models.PROTECT, related_name="movements"
    )
    kind = models.CharField("类型", max_length=8, choices=Kind.choices)
    quantity = models.DecimalField(
        "数量",
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(MIN_QUANTITY)],
    )
    project = models.ForeignKey(
        Project,
        verbose_name="关联项目",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="stock_movements",
    )
    operator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="经办人",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="stock_movements",
    )
    reference = models.CharField("单据编号", max_length=100, blank=True)
    note = models.TextField("备注", blank=True)
    created_at = models.DateTimeField("登记时间", auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = "出入库记录"
        verbose_name_plural = "出入库记录"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["material", "created_at"]),
            models.Index(fields=["kind", "created_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.get_kind_display()} {self.material.code} × {format_quantity(self.quantity)}"

    def clean(self) -> None:
        errors = {}
        if self.quantity is not None and self.quantity < MIN_QUANTITY:
            errors["quantity"] = "数量必须大于 0。"
        if (
            self.kind == self.Kind.OUT
            and self.material_id
            and self.quantity is not None
            and self.quantity >= MIN_QUANTITY
        ):
            material = Material.objects.filter(pk=self.material_id).first()
            if material is not None and material.stock < self.quantity:
                errors["quantity"] = (
                    f"库存不足：{material.name} 当前库存 {format_quantity(material.stock)} {material.unit}，"
                    f"本次出库 {format_quantity(self.quantity)}。"
                )
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise ValidationError("出入库记录不可修改，请新增一笔反向流水进行冲正。")
        if self.quantity is None or self.quantity < MIN_QUANTITY:
            raise ValidationError({"quantity": "数量必须大于 0。"})
        with transaction.atomic():
            material = Material.objects.select_for_update().get(pk=self.material_id)
            delta = self.quantity if self.kind == self.Kind.IN else -self.quantity
            new_stock = material.stock + delta
            if new_stock < 0:
                raise ValidationError(
                    {
                        "quantity": (
                            f"库存不足：{material.name} 当前库存 {format_quantity(material.stock)} {material.unit}，"
                            f"本次出库 {format_quantity(self.quantity)}。"
                        )
                    }
                )
            material.stock = new_stock
            material.save(update_fields=["stock", "updated_at"])
            super().save(*args, **kwargs)


class BomItem(models.Model):
    """项目 BOM 行。"""

    project = models.ForeignKey(
        Project, verbose_name="所属项目", on_delete=models.CASCADE, related_name="bom_items"
    )
    material = models.ForeignKey(
        Material, verbose_name="设备物料", on_delete=models.PROTECT, related_name="bom_items"
    )
    quantity = models.DecimalField(
        "数量",
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(MIN_QUANTITY)],
    )
    unit_price = models.DecimalField(
        "单价（元）",
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.00"))],
        help_text="留空时自动采用物料参考单价（作为本行价格快照）。",
    )
    remark = models.CharField("备注", max_length=200, blank=True)
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        verbose_name = "BOM 行"
        verbose_name_plural = "BOM 清单"
        ordering = ["project_id", "material__code"]
        constraints = [
            models.UniqueConstraint(
                fields=["project", "material"], name="uniq_bom_project_material"
            )
        ]

    def __str__(self) -> str:
        return f"{self.project.code} / {self.material.code} × {format_quantity(self.quantity)}"

    def save(self, *args, **kwargs):
        if self.unit_price is None and self.material_id:
            self.unit_price = self.material.reference_price
        super().save(*args, **kwargs)

    @property
    def effective_unit_price(self) -> Decimal:
        if self.unit_price is not None:
            return self.unit_price
        if self.material_id:
            return self.material.reference_price
        return Decimal("0.00")

    @property
    def subtotal(self) -> Decimal:
        quantity = self.quantity if self.quantity is not None else Decimal("0.00")
        return quantity * self.effective_unit_price


def format_quantity(value: Decimal | None) -> str:
    """格式化数量：整数去掉小数位，小数去掉末尾 0。"""
    if value is None:
        return "0"
    if value == value.to_integral_value():
        return str(int(value))
    return format(value.normalize(), "f")
