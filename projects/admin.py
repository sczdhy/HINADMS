from django.contrib import admin, messages
from django.utils import timezone
from django.utils.html import format_html
from unfold.admin import TabularInline

from core.admin_mixin import AuditedModelAdmin
from core.audit import record_audit
from core.models import AuditLog
from engineering.models import BomItem
from engineering.services import export_bom_items_csv

from .models import Project, Task

PRIORITY_TONES = {"low": "slate", "normal": "blue", "high": "amber", "urgent": "red"}
STATUS_TONES = {
    Project.Status.PROPOSAL: "slate",
    Project.Status.DESIGN: "blue",
    Project.Status.PROCUREMENT: "amber",
    Project.Status.PROGRAMMING: "violet",
    Project.Status.ASSEMBLY: "cyan",
    Project.Status.COMMISSIONING: "orange",
    Project.Status.ACCEPTED: "green",
    Project.Status.ARCHIVED: "slate",
}
TASK_STATUS_TONES = {
    Task.Status.TODO: "slate",
    Task.Status.IN_PROGRESS: "blue",
    Task.Status.BLOCKED: "red",
    Task.Status.DONE: "green",
    Task.Status.CANCELLED: "slate",
}


class TaskInline(TabularInline):
    model = Task
    extra = 0
    fields = ("title", "phase", "assignee", "priority", "status", "due_date")
    autocomplete_fields = ("assignee",)
    show_change_link = True


class BomItemInline(TabularInline):
    model = BomItem
    extra = 0
    fields = ("material", "quantity", "unit_price", "subtotal_display", "remark")
    readonly_fields = ("subtotal_display",)
    autocomplete_fields = ("material",)
    show_change_link = True

    @admin.display(description="小计")
    def subtotal_display(self, obj):
        if not obj or not obj.pk:
            return "—"
        return f"¥{obj.subtotal:,.2f}"


@admin.register(Project)
class ProjectAdmin(AuditedModelAdmin):
    list_display = (
        "code",
        "name",
        "customer",
        "status_badge",
        "priority_badge",
        "manager",
        "progress_bar",
        "deadline_display",
        "bom_cost_display",
    )
    list_display_links = ("code", "name")
    list_filter = ("status", "priority", "project_type", "manager")
    search_fields = ("code", "name", "customer", "industry", "description", "manager__name", "manager__username")
    autocomplete_fields = ("manager", "members")
    readonly_fields = (
        "created_by",
        "created_at",
        "updated_at",
        "bom_cost_display",
        "overdue_display",
    )
    date_hierarchy = "created_at"
    list_per_page = 20
    list_select_related = ("manager",)
    inlines = [TaskInline, BomItemInline]
    actions = ["sync_progress_from_tasks", "export_bom_csv"]
    fieldsets = (
        (
            "基本信息",
            {
                "fields": (
                    "code",
                    "name",
                    "customer",
                    "industry",
                    "project_type",
                    "status",
                    "priority",
                )
            },
        ),
        (
            "责任与周期",
            {
                "fields": (
                    "manager",
                    "members",
                    "start_date",
                    "deadline",
                    "actual_end_date",
                    "progress",
                    "location",
                )
            },
        ),
        ("商务与说明", {"fields": ("contract_amount", "description")}),
        ("实时汇总", {"fields": ("bom_cost_display", "overdue_display")}),
        ("记录信息", {"fields": ("created_by", "created_at", "updated_at")}),
    )

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .select_related("manager")
            .prefetch_related("bom_items__material")
        )

    def save_model(self, request, obj, form, change):
        if not obj.created_by_id:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)

    @admin.display(description="阶段", ordering="status")
    def status_badge(self, obj):
        tone = STATUS_TONES.get(obj.status, "slate")
        return format_html(
            '<span class="hina-badge hina-tone-{}">{}</span>', tone, obj.get_status_display()
        )

    @admin.display(description="优先级", ordering="priority")
    def priority_badge(self, obj):
        tone = PRIORITY_TONES.get(obj.priority, "slate")
        return format_html(
            '<span class="hina-badge hina-tone-{}">{}</span>', tone, obj.get_priority_display()
        )

    @admin.display(description="进度", ordering="progress")
    def progress_bar(self, obj):
        pct = max(0, min(100, int(obj.progress or 0)))
        tone = "green" if pct >= 100 else "blue"
        return format_html(
            '<span class="hina-progress-wrap">'
            '<span class="hina-progress"><span class="hina-progress-fill hina-tone-bg-{}" style="width:{}%"></span></span>'
            '<span class="hina-progress-text">{}%</span></span>',
            tone,
            pct,
            pct,
        )

    @admin.display(description="计划完成", ordering="deadline")
    def deadline_display(self, obj):
        if not obj.deadline:
            return "—"
        if obj.is_overdue:
            return format_html(
                '{} <span class="hina-badge hina-tone-red">逾期</span>', obj.deadline.strftime("%Y-%m-%d")
            )
        return obj.deadline.strftime("%Y-%m-%d")

    @admin.display(description="BOM 成本")
    def bom_cost_display(self, obj):
        return f"¥{obj.bom_cost:,.2f}"

    @admin.display(description="履约状态")
    def overdue_display(self, obj):
        if obj.is_closed:
            return format_html('<span class="hina-badge hina-tone-green">已关闭</span>')
        if obj.is_overdue:
            days = abs(obj.days_remaining or 0)
            return format_html(
                '<span class="hina-badge hina-tone-red">已逾期 {} 天</span>', days
            )
        return format_html('<span class="hina-badge hina-tone-green">正常</span>')

    @admin.action(description="按任务完成率同步项目进度")
    def sync_progress_from_tasks(self, request, queryset):
        updated = 0
        for project in queryset:
            tasks = project.tasks.exclude(status=Task.Status.CANCELLED)
            total = tasks.count()
            done = tasks.filter(status=Task.Status.DONE).count()
            progress = round(done * 100 / total) if total else 0
            if project.progress != progress:
                project.progress = progress
                project.save(update_fields=["progress", "updated_at"])
                updated += 1
            record_audit(
                AuditLog.Action.STATUS,
                user=request.user,
                obj=project,
                message=f"按任务完成率同步进度为 {progress}%（{done}/{total}）",
                request=request,
            )
        self.message_user(
            request,
            f"已处理 {queryset.count()} 个项目，其中 {updated} 个项目进度已更新。",
            messages.SUCCESS,
        )

    @admin.action(description="导出所选项目的 BOM（CSV，Excel 可直接打开）")
    def export_bom_csv(self, request, queryset):
        items = (
            BomItem.objects.filter(project__in=queryset)
            .select_related("project", "material")
            .order_by("project__code", "material__code")
        )
        return export_bom_items_csv(
            items, request=request, user=request.user, label=f"项目 {queryset.count()} 个"
        )


@admin.register(Task)
class TaskAdmin(AuditedModelAdmin):
    list_display = (
        "title",
        "project",
        "phase",
        "assignee",
        "priority_badge",
        "status_badge",
        "due_date",
        "overdue_badge",
    )
    list_filter = ("status", "priority", "phase", "project", "assignee")
    search_fields = (
        "title",
        "description",
        "project__code",
        "project__name",
        "assignee__name",
        "assignee__username",
    )
    autocomplete_fields = ("project", "assignee")
    readonly_fields = (
        "created_by",
        "completed_at",
        "created_at",
        "updated_at",
        "overdue_display",
    )
    date_hierarchy = "due_date"
    list_per_page = 30
    list_select_related = ("project", "assignee")
    actions = ["mark_done", "reopen_tasks"]
    fieldsets = (
        ("任务信息", {"fields": ("project", "title", "description")}),
        (
            "计划与责任",
            {
                "fields": (
                    "phase",
                    "assignee",
                    "priority",
                    "status",
                    "due_date",
                    "estimated_hours",
                    "actual_hours",
                )
            },
        ),
        (
            "完成与记录",
            {"fields": ("completed_at", "overdue_display", "created_by", "created_at", "updated_at")},
        ),
    )

    def save_model(self, request, obj, form, change):
        if not obj.created_by_id:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)

    @admin.display(description="优先级", ordering="priority")
    def priority_badge(self, obj):
        tone = PRIORITY_TONES.get(obj.priority, "slate")
        return format_html(
            '<span class="hina-badge hina-tone-{}">{}</span>', tone, obj.get_priority_display()
        )

    @admin.display(description="状态", ordering="status")
    def status_badge(self, obj):
        tone = TASK_STATUS_TONES.get(obj.status, "slate")
        return format_html(
            '<span class="hina-badge hina-tone-{}">{}</span>', tone, obj.get_status_display()
        )

    @admin.display(description="时效", ordering="due_date")
    def overdue_badge(self, obj):
        if obj.status in {Task.Status.DONE, Task.Status.CANCELLED}:
            return "—"
        if obj.is_overdue:
            days = (timezone.localdate() - obj.due_date).days
            return format_html('<span class="hina-badge hina-tone-red">逾期 {} 天</span>', days)
        if obj.due_date:
            days = (obj.due_date - timezone.localdate()).days
            if days <= 3:
                return format_html('<span class="hina-badge hina-tone-amber">剩余 {} 天</span>', days)
        return format_html('<span class="hina-badge hina-tone-green">正常</span>')

    @admin.display(description="时效概览")
    def overdue_display(self, obj):
        if obj.pk:
            return self.overdue_badge(obj)
        return "—"

    @admin.action(description="标记为已完成")
    def mark_done(self, request, queryset):
        targets = queryset.exclude(status__in=[Task.Status.DONE, Task.Status.CANCELLED])
        count = 0
        for task in targets:
            task.status = Task.Status.DONE
            task.save(update_fields=["status", "completed_at", "updated_at"])
            record_audit(
                AuditLog.Action.STATUS,
                user=request.user,
                obj=task,
                message="任务标记为已完成",
                request=request,
            )
            count += 1
        self.message_user(request, f"已将 {count} 项任务标记为已完成。", messages.SUCCESS)

    @admin.action(description="重新打开（已完成 → 进行中）")
    def reopen_tasks(self, request, queryset):
        targets = queryset.filter(status=Task.Status.DONE)
        count = 0
        for task in targets:
            task.status = Task.Status.IN_PROGRESS
            task.save(update_fields=["status", "completed_at", "updated_at"])
            record_audit(
                AuditLog.Action.STATUS,
                user=request.user,
                obj=task,
                message="任务重新打开为进行中",
                request=request,
            )
            count += 1
        self.message_user(request, f"已重新打开 {count} 项任务。", messages.SUCCESS)
