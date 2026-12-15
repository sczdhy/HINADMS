"""总览仪表盘数据回调（Unfold DASHBOARD_CALLBACK）。"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from django.db.models import Count, F
from django.urls import reverse
from django.utils import timezone

from documents.models import Document
from engineering.models import BomItem, Material
from projects.models import Project, Task

from .models import AuditLog

ACTIVE_PROJECT_STATUSES = [
    Project.Status.PROPOSAL,
    Project.Status.DESIGN,
    Project.Status.PROCUREMENT,
    Project.Status.PROGRAMMING,
    Project.Status.ASSEMBLY,
    Project.Status.COMMISSIONING,
]
CLOSED_PROJECT_STATUSES = [Project.Status.ACCEPTED, Project.Status.ARCHIVED]
OPEN_TASK_STATUSES = [Task.Status.TODO, Task.Status.IN_PROGRESS, Task.Status.BLOCKED]

PROJECT_STATUS_TONES = {
    Project.Status.PROPOSAL: "slate",
    Project.Status.DESIGN: "blue",
    Project.Status.PROCUREMENT: "amber",
    Project.Status.PROGRAMMING: "violet",
    Project.Status.ASSEMBLY: "cyan",
    Project.Status.COMMISSIONING: "orange",
    Project.Status.ACCEPTED: "green",
    Project.Status.ARCHIVED: "slate",
}


def _greeting(hour: int) -> str:
    if 5 <= hour < 9:
        return "早上好"
    if 9 <= hour < 12:
        return "上午好"
    if 12 <= hour < 14:
        return "中午好"
    if 14 <= hour < 18:
        return "下午好"
    return "晚上好"


def _deadline_note(deadline: date | None, today: date) -> tuple[str, str]:
    """返回 (提示文字, 语气)。"""
    if deadline is None:
        return "未设置截止日期", "slate"
    days = (deadline - today).days
    if days < 0:
        return f"已逾期 {-days} 天", "red"
    if days == 0:
        return "今天到期", "orange"
    if days <= 7:
        return f"剩余 {days} 天", "amber"
    return f"剩余 {days} 天", "slate"


def dashboard_callback(request, context):
    user = request.user
    now = timezone.localtime()
    today = now.date()

    def can(perm: str) -> bool:
        return bool(user.is_superuser or user.has_perm(perm))

    can_projects = can("projects.view_project")
    can_tasks = can("projects.view_task")
    can_docs = can("documents.view_document")
    can_materials = can("engineering.view_material")
    can_bom = can("engineering.view_bomitem")
    can_logs = can("core.view_auditlog")

    kpis: list[dict] = []
    project_status: list[dict] = []
    active_project_rows: list[dict] = []
    upcoming_tasks: list[dict] = []
    recent_documents: list[Document] = []
    low_stock_items: list[Material] = []
    recent_logs: list[AuditLog] = []
    kpi_totals = {
        "projects": 0,
        "active_projects": 0,
        "overdue_projects": 0,
        "open_tasks": 0,
        "overdue_tasks": 0,
        "documents": 0,
        "docs_in_review": 0,
        "materials": 0,
        "low_stock": 0,
        "bom_total": Decimal("0.00"),
    }

    # ---------------- 项目 ----------------
    if can_projects:
        project_qs = Project.objects.all()
        kpi_totals["projects"] = project_qs.count()
        active_qs = project_qs.exclude(status__in=CLOSED_PROJECT_STATUSES)
        active_count = active_qs.count()
        overdue_count = active_qs.filter(deadline__lt=today).count()
        kpi_totals["active_projects"] = active_count
        kpi_totals["overdue_projects"] = overdue_count

        kpis.append(
            {
                "label": "在行项目",
                "value": active_count,
                "hint": (
                    f"逾期 {overdue_count} 个 · 项目总数 {kpi_totals['projects']} 个"
                    if overdue_count
                    else f"项目总数 {kpi_totals['projects']} 个"
                ),
                "icon": "folder_open",
                "tone": "blue",
                "url": reverse("admin:projects_project_changelist"),
            }
        )

        status_counts = {
            row["status"]: row["count"]
            for row in project_qs.values("status").annotate(count=Count("id"))
        }
        status_total = sum(status_counts.values())
        for value, label in Project.Status.choices:
            count = status_counts.get(value, 0)
            project_status.append(
                {
                    "value": value,
                    "label": label,
                    "count": count,
                    "pct": max(1, round(count * 100 / status_total)) if count and status_total else 0,
                    "tone": PROJECT_STATUS_TONES.get(value, "slate"),
                    "url": f"{reverse('admin:projects_project_changelist')}?status__exact={value}",
                }
            )

        for project in (
            active_qs.select_related("manager")
            .order_by(F("deadline").asc(nulls_last=True), "-priority", "code")[:6]
        ):
            note, tone = _deadline_note(project.deadline, today)
            active_project_rows.append({"project": project, "note": note, "tone": tone})

    # ---------------- 任务 ----------------
    if can_tasks:
        task_qs = (
            Task.objects.filter(status__in=OPEN_TASK_STATUSES)
            .exclude(project__status__in=CLOSED_PROJECT_STATUSES)
        )
        open_tasks = task_qs.count()
        overdue_tasks = task_qs.filter(due_date__lt=today).count()
        kpi_totals["open_tasks"] = open_tasks
        kpi_totals["overdue_tasks"] = overdue_tasks
        kpis.append(
            {
                "label": "待办任务",
                "value": open_tasks,
                "hint": f"已逾期 {overdue_tasks} 项" if overdue_tasks else "暂无逾期任务",
                "icon": "task_alt",
                "tone": "violet",
                "url": reverse("admin:projects_task_changelist"),
            }
        )
        for task in (
            task_qs.select_related("project", "assignee")
            .order_by(F("due_date").asc(nulls_last=True), "-priority", "-created_at")[:6]
        ):
            note, tone = _deadline_note(task.due_date, today)
            upcoming_tasks.append({"task": task, "note": note, "tone": tone})

    # ---------------- 技术文档 ----------------
    if can_docs:
        doc_qs = Document.objects.all()
        doc_total = doc_qs.count()
        review_count = doc_qs.filter(status=Document.Status.REVIEW).count()
        kpi_totals["documents"] = doc_total
        kpi_totals["docs_in_review"] = review_count
        kpis.append(
            {
                "label": "技术文档",
                "value": doc_total,
                "hint": (
                    f"审核中 {review_count} 份" if review_count else "全部文档已处理"
                ),
                "icon": "description",
                "tone": "cyan",
                "url": reverse("admin:documents_document_changelist"),
            }
        )
        recent_documents = list(
            doc_qs.select_related("project", "category", "author").order_by("-updated_at")[:6]
        )

    # ---------------- 库存与 BOM ----------------
    if can_materials:
        material_qs = Material.objects.filter(is_active=True)
        low_qs = material_qs.filter(stock__lte=F("safety_stock"))
        low_count = low_qs.count()
        kpi_totals["materials"] = material_qs.count()
        kpi_totals["low_stock"] = low_count
        kpis.append(
            {
                "label": "库存预警",
                "value": low_count,
                "hint": f"在管物料 {kpi_totals['materials']} 种",
                "icon": "inventory_2",
                "tone": "orange" if low_count else "green",
                "url": reverse("admin:engineering_material_changelist"),
            }
        )
        low_stock_items = list(
            low_qs.select_related("category")
            .order_by("stock", "code")[:6]
        )

    if can_bom:
        bom_items = BomItem.objects.select_related("material")
        bom_total = sum((item.subtotal for item in bom_items), Decimal("0.00"))
        kpi_totals["bom_total"] = bom_total
        if bom_total >= Decimal("10000"):
            bom_value = f"¥{bom_total / Decimal('10000'):,.1f} 万"
            bom_hint = f"合计 ¥{bom_total:,.2f}"
        else:
            bom_value = f"¥{bom_total:,.2f}"
            bom_hint = "全部项目 BOM 预估金额"
        kpis.append(
            {
                "label": "BOM 成本合计",
                "value": bom_value,
                "hint": bom_hint,
                "icon": "receipt_long",
                "tone": "amber",
                "url": reverse("admin:engineering_bomitem_changelist"),
            }
        )

    if can_logs:
        recent_logs = list(AuditLog.objects.select_related("user")[:8])

    # ---------------- 快捷入口 ----------------
    quick_actions = []
    if can("projects.add_project"):
        quick_actions.append(
            {"label": "新建项目", "icon": "create_new_folder", "url": reverse("admin:projects_project_add")}
        )
    if can("documents.add_document"):
        quick_actions.append(
            {"label": "上传文档", "icon": "upload_file", "url": reverse("admin:documents_document_add")}
        )
    if can("projects.add_task"):
        quick_actions.append(
            {"label": "新建任务", "icon": "add_task", "url": reverse("admin:projects_task_add")}
        )
    if can("engineering.add_stockmovement"):
        quick_actions.append(
            {"label": "出入库登记", "icon": "swap_vert", "url": reverse("admin:engineering_stockmovement_add")}
        )

    weekdays = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]

    context.update(
        {
            "hina_dashboard": {
                "greeting": f"{_greeting(now.hour)}，{user.display_name}",
                "date_text": f"{now.year}年{now.month}月{now.day}日 {weekdays[now.weekday()]}",
                "quick_actions": quick_actions,
                "kpis": kpis,
                "has_business_kpis": bool(kpis),
                "can_projects": can_projects,
                "can_tasks": can_tasks,
                "can_docs": can_docs,
                "can_materials": can_materials,
                "can_logs": can_logs,
                "project_status": project_status,
                "active_project_rows": active_project_rows,
                "upcoming_tasks": upcoming_tasks,
                "recent_documents": recent_documents,
                "low_stock_items": low_stock_items,
                "recent_logs": recent_logs,
                "totals": kpi_totals,
                "has_any_business_data": bool(
                    kpi_totals["projects"] or kpi_totals["documents"] or kpi_totals["materials"]
                ),
            }
        }
    )
    return context
