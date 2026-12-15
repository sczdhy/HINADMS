from django.contrib import admin
from django.db.models import Count
from django.utils.html import format_html

from core.admin_mixin import AuditedModelAdmin

from .models import BomItem, Material, MaterialCategory, StockMovement, Supplier, format_quantity
from .services import export_bom_items_csv, export_materials_csv


@admin.register(Supplier)
class SupplierAdmin(AuditedModelAdmin):
    list_display = ("name", "contact", "phone", "email", "material_count", "is_active", "updated_at")
    list_filter = ("is_active",)
    search_fields = ("name", "contact", "phone", "email", "address")
    readonly_fields = ("created_at", "updated_at")
    ordering = ("name",)
    fieldsets = (
        ("联系信息", {"fields": ("name", "contact", "phone", "email", "address")}),
        ("其他", {"fields": ("notes", "is_active", "created_at", "updated_at")}),
    )

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(material_count=Count("materials"))

    @admin.display(description="供货物料数", ordering="material_count")
    def material_count(self, obj):
        return obj.material_count


@admin.register(MaterialCategory)
class MaterialCategoryAdmin(AuditedModelAdmin):
    list_display = ("code", "name", "material_count", "description", "updated_at")
    search_fields = ("code", "name", "description")
    readonly_fields = ("created_at", "updated_at")
    ordering = ("code",)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(material_count=Count("materials"))

    @admin.display(description="物料数", ordering="material_count")
    def material_count(self, obj):
        return obj.material_count


@admin.register(Material)
class MaterialAdmin(AuditedModelAdmin):
    list_display = (
        "code",
        "name",
        "category",
        "brand_model",
        "stock_display",
        "safety_stock",
        "stock_status_badge",
        "price_display",
        "is_active",
    )
    list_display_links = ("code", "name")
    list_filter = ("category", "is_active", "supplier")
    search_fields = ("code", "name", "brand", "model", "specs", "location")
    autocomplete_fields = ("supplier",)
    readonly_fields = (
        "stock",
        "stock_value_display",
        "stock_status_display",
        "created_at",
        "updated_at",
    )
    list_select_related = ("category", "supplier")
    list_per_page = 30
    actions = ["export_materials_csv"]
    fieldsets = (
        (
            "基本信息",
            {"fields": ("code", "name", "category", "brand", "model", "specs")},
        ),
        (
            "库存与价格",
            {
                "fields": (
                    "stock",
                    "safety_stock",
                    "unit",
                    "reference_price",
                    "stock_value_display",
                    "stock_status_display",
                    "location",
                    "supplier",
                )
            },
        ),
        ("其他", {"fields": ("notes", "is_active", "created_at", "updated_at")}),
    )

    @admin.display(description="品牌 / 型号", ordering="brand")
    def brand_model(self, obj):
        parts = [part for part in (obj.brand, obj.model) if part]
        return " · ".join(parts) if parts else "—"

    @admin.display(description="参考单价", ordering="reference_price")
    def price_display(self, obj):
        return f"{obj.reference_price:,.2f}"

    @admin.display(description="当前库存", ordering="stock")
    def stock_display(self, obj):
        return format_html(
            '<strong>{}</strong> <span class="hina-muted">{}</span>',
            format_quantity(obj.stock),
            obj.unit,
        )

    @admin.display(description="库存状态")
    def stock_status_badge(self, obj):
        if obj.is_low_stock:
            gap = obj.safety_stock - obj.stock
            text = "缺货预警" if obj.stock <= 0 else f"低于安全库存 {format_quantity(gap)}"
            return format_html('<span class="hina-badge hina-tone-red">{}</span>', text)
        return format_html('<span class="hina-badge hina-tone-green">充足</span>')

    @admin.display(description="库存金额")
    def stock_value_display(self, obj):
        return f"¥{obj.stock_value:,.2f}"

    @admin.display(description="库存状态")
    def stock_status_display(self, obj):
        if obj.pk is None:
            return "新物料初始库存为 0，请保存后通过“出入库记录”登记入库。"
        return self.stock_status_badge(obj)

    @admin.action(description="导出所选设备物料台账（CSV）")
    def export_materials_csv(self, request, queryset):
        materials = queryset.select_related("category", "supplier")
        return export_materials_csv(
            materials, request=request, user=request.user, label=f"所选物料 {queryset.count()} 种"
        )


@admin.register(StockMovement)
class StockMovementAdmin(AuditedModelAdmin):
    list_display = (
        "created_at",
        "material",
        "kind_badge",
        "quantity_display",
        "project",
        "operator",
        "reference",
        "short_note",
    )
    list_filter = ("kind", "created_at", "project", "operator")
    search_fields = (
        "material__code",
        "material__name",
        "reference",
        "note",
        "project__code",
        "project__name",
        "operator__name",
        "operator__username",
    )
    autocomplete_fields = ("material", "project", "operator")
    readonly_fields = ("created_at",)
    date_hierarchy = "created_at"
    list_select_related = ("material", "project", "operator")
    list_per_page = 30
    ordering = ("-created_at",)
    fieldsets = (
        ("物料与数量", {"fields": ("material", "kind", "quantity")}),
        ("业务关联", {"fields": ("project", "operator", "reference", "note")}),
        ("登记信息", {"fields": ("created_at",)}),
    )

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        if not obj.operator_id:
            obj.operator = request.user
        obj._audit_message = (
            f"{obj.get_kind_display()} {obj.material.code} × {format_quantity(obj.quantity)} "
            f"{obj.material.unit}（单据：{obj.reference or '无'}）"
        )
        super().save_model(request, obj, form, change)

    @admin.display(description="类型", ordering="kind")
    def kind_badge(self, obj):
        if obj.kind == StockMovement.Kind.IN:
            return format_html('<span class="hina-badge hina-tone-green">入库</span>')
        return format_html('<span class="hina-badge hina-tone-amber">出库</span>')

    @admin.display(description="数量", ordering="quantity")
    def quantity_display(self, obj):
        sign = "+" if obj.kind == StockMovement.Kind.IN else "−"
        return f"{sign}{format_quantity(obj.quantity)} {obj.material.unit}"

    @admin.display(description="备注")
    def short_note(self, obj):
        text = obj.note or ""
        return text if len(text) <= 36 else f"{text[:33]}…"


@admin.register(BomItem)
class BomItemAdmin(AuditedModelAdmin):
    list_display = (
        "project",
        "material",
        "quantity_display",
        "unit_price_display",
        "subtotal_display",
        "remark",
        "updated_at",
    )
    list_filter = ("project", "material__category")
    search_fields = (
        "project__code",
        "project__name",
        "material__code",
        "material__name",
        "remark",
    )
    autocomplete_fields = ("project", "material")
    readonly_fields = ("subtotal_display", "created_at", "updated_at")
    list_select_related = ("project", "material", "material__category")
    list_per_page = 30
    actions = ["export_selected_bom_csv"]
    fieldsets = (
        (
            "BOM 行",
            {
                "fields": (
                    "project",
                    "material",
                    "quantity",
                    "unit_price",
                    "subtotal_display",
                    "remark",
                )
            },
        ),
        ("记录信息", {"fields": ("created_at", "updated_at")}),
    )

    @admin.display(description="数量", ordering="quantity")
    def quantity_display(self, obj):
        return f"{format_quantity(obj.quantity)} {obj.material.unit}"

    @admin.display(description="单价", ordering="unit_price")
    def unit_price_display(self, obj):
        if obj.unit_price is None:
            if obj.material_id:
                return f"¥{obj.material.reference_price:,.2f}（参考价）"
            return "—"
        return f"¥{obj.unit_price:,.2f}"

    @admin.display(description="小计")
    def subtotal_display(self, obj):
        if not obj.pk and (not obj.material_id or obj.quantity is None):
            return "—"
        return f"¥{obj.subtotal:,.2f}"

    @admin.action(description="导出所选 BOM 行（CSV）")
    def export_selected_bom_csv(self, request, queryset):
        items = queryset.select_related("project", "material", "material__category")
        return export_bom_items_csv(
            items, request=request, user=request.user, label=f"所选 BOM 行 {queryset.count()} 条"
        )
