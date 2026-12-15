"""BOM / 库存导出服务。"""

from __future__ import annotations

import csv
from decimal import Decimal

from django.http import HttpResponse
from django.utils import timezone

from core.audit import record_audit
from core.models import AuditLog

from .models import format_quantity


def _csv_response(filename: str, header: list[str], rows: list[list[str]]) -> HttpResponse:
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    # UTF-8 BOM，保证 Excel 打开中文不乱码。
    response.write("\ufeff")
    writer = csv.writer(response)
    writer.writerow(header)
    writer.writerows(rows)
    return response


def export_bom_items_csv(items, *, request, user, label: str = "") -> HttpResponse:
    """导出 BOM 行；items 可为 QuerySet 或列表。"""
    rows: list[list[str]] = []
    total = Decimal("0.00")
    count = 0
    for item in items:
        subtotal = item.subtotal
        total += subtotal
        count += 1
        rows.append(
            [
                item.project.code,
                item.project.name,
                item.material.code,
                item.material.name,
                item.material.category.name,
                item.material.brand,
                item.material.model,
                item.material.unit,
                format_quantity(item.quantity),
                f"{item.effective_unit_price:.2f}",
                f"{subtotal:.2f}",
                item.remark,
            ]
        )
    response = _csv_response(
        f"HINADMS_BOM_{timezone.localdate():%Y%m%d}.csv",
        [
            "项目编号",
            "项目名称",
            "物料编码",
            "物料名称",
            "物料分类",
            "品牌",
            "型号",
            "单位",
            "数量",
            "单价(元)",
            "小计(元)",
            "备注",
        ],
        rows,
    )
    record_audit(
        AuditLog.Action.EXPORT,
        user=user,
        request=request,
        object_repr=f"BOM 清单（{count} 行）",
        message=f"导出 BOM：{label}，共 {count} 行，合计 ¥{total:,.2f}",
    )
    return response


def export_materials_csv(materials, *, request, user, label: str = "") -> HttpResponse:
    rows: list[list[str]] = []
    count = 0
    for material in materials:
        count += 1
        rows.append(
            [
                material.code,
                material.name,
                material.category.name,
                material.brand,
                material.model,
                material.specs.replace("\n", " "),
                material.unit,
                format_quantity(material.stock),
                format_quantity(material.safety_stock),
                "预警" if material.is_low_stock else "充足",
                f"{material.reference_price:.2f}",
                f"{material.stock_value:.2f}",
                material.location,
                material.supplier.name if material.supplier else "",
                "启用" if material.is_active else "停用",
            ]
        )
    response = _csv_response(
        f"HINADMS_MATERIALS_{timezone.localdate():%Y%m%d}.csv",
        [
            "物料编码",
            "物料名称",
            "物料分类",
            "品牌",
            "型号",
            "规格参数",
            "单位",
            "当前库存",
            "安全库存",
            "库存状态",
            "参考单价(元)",
            "库存金额(元)",
            "库位",
            "默认供应商",
            "状态",
        ],
        rows,
    )
    record_audit(
        AuditLog.Action.EXPORT,
        user=user,
        request=request,
        object_repr=f"设备物料台账（{count} 种）",
        message=f"导出设备物料台账：{label}，共 {count} 种物料",
    )
    return response
