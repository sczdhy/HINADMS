from __future__ import annotations

from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F, Q
from django.urls import reverse
from django.utils import timezone


class Project(models.Model):
    """自动化工程项目台账。"""

    class Status(models.TextChoices):
        PROPOSAL = "proposal", "前期方案"
        DESIGN = "design", "设计中"
        PROCUREMENT = "procurement", "采购中"
        PROGRAMMING = "programming", "编程组态"
        ASSEMBLY = "assembly", "装配制造"
        COMMISSIONING = "commissioning", "现场调试"
        ACCEPTED = "accepted", "已验收"
        ARCHIVED = "archived", "已归档"

    class Priority(models.TextChoices):
        LOW = "low", "低"
        NORMAL = "normal", "普通"
        HIGH = "high", "高"
        URGENT = "urgent", "紧急"

    class ProjectType(models.TextChoices):
        ELECTRICAL = "electrical", "电气成套"
        AUTOMATION = "automation", "自控系统"
        INTEGRATION = "integration", "系统集成"
        RETROFIT = "retrofit", "技改项目"
        PRODUCT = "product", "产品研发"
        OTHER = "other", "其他"

    code = models.CharField("项目编号", max_length=40, unique=True)
    name = models.CharField("项目名称", max_length=200)
    customer = models.CharField("客户名称", max_length=200, blank=True)
    industry = models.CharField("所属行业", max_length=60, blank=True)
    project_type = models.CharField(
        "项目类型", max_length=20, choices=ProjectType.choices, default=ProjectType.AUTOMATION
    )
    status = models.CharField(
        "项目阶段", max_length=20, choices=Status.choices, default=Status.PROPOSAL, db_index=True
    )
    priority = models.CharField(
        "优先级", max_length=10, choices=Priority.choices, default=Priority.NORMAL
    )
    manager = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="项目经理",
        on_delete=models.PROTECT,
        related_name="managed_projects",
    )
    members = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        verbose_name="项目成员",
        blank=True,
        related_name="projects",
    )
    contract_amount = models.DecimalField(
        "合同金额（元）", max_digits=14, decimal_places=2, default=Decimal("0.00")
    )
    start_date = models.DateField("开始日期", null=True, blank=True)
    deadline = models.DateField("计划完成日期", null=True, blank=True)
    actual_end_date = models.DateField("实际完成日期", null=True, blank=True)
    progress = models.PositiveSmallIntegerField(
        "完成进度（%）",
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text="0–100 的整数；可通过“按任务完成率同步进度”动作自动计算。",
    )
    location = models.CharField("项目地点", max_length=120, blank=True)
    description = models.TextField("项目说明", blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="创建人",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        verbose_name = "项目"
        verbose_name_plural = "项目"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "deadline"]),
            models.Index(fields=["manager", "status"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(progress__gte=0, progress__lte=100),
                name="project_progress_between_0_and_100",
            ),
            models.CheckConstraint(
                condition=Q(deadline__isnull=True)
                | Q(start_date__isnull=True)
                | Q(deadline__gte=F("start_date")),
                name="project_deadline_not_before_start",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.code} {self.name}"

    def get_absolute_url(self) -> str:
        return reverse("admin:projects_project_change", args=[self.pk])

    def clean(self) -> None:
        errors = {}
        if self.start_date and self.deadline and self.deadline < self.start_date:
            errors["deadline"] = "计划完成日期不能早于开始日期。"
        if self.start_date and self.actual_end_date and self.actual_end_date < self.start_date:
            errors["actual_end_date"] = "实际完成日期不能早于开始日期。"
        if errors:
            raise ValidationError(errors)

    @property
    def status_tone(self) -> str:
        return {
            self.Status.PROPOSAL: "slate",
            self.Status.DESIGN: "blue",
            self.Status.PROCUREMENT: "amber",
            self.Status.PROGRAMMING: "violet",
            self.Status.ASSEMBLY: "cyan",
            self.Status.COMMISSIONING: "orange",
            self.Status.ACCEPTED: "green",
            self.Status.ARCHIVED: "slate",
        }.get(self.status, "slate")

    @property
    def priority_tone(self) -> str:
        return {"low": "slate", "normal": "blue", "high": "amber", "urgent": "red"}.get(
            self.priority, "slate"
        )

    @property
    def is_closed(self) -> bool:
        return self.status in {self.Status.ACCEPTED, self.Status.ARCHIVED}

    @property
    def is_overdue(self) -> bool:
        return bool(
            self.deadline
            and self.actual_end_date is None
            and not self.is_closed
            and self.deadline < timezone.localdate()
        )

    @property
    def days_remaining(self) -> int | None:
        if not self.deadline:
            return None
        return (self.deadline - timezone.localdate()).days

    @property
    def bom_cost(self) -> Decimal:
        """项目 BOM 成本；在列表页由 prefetch_related 缓存避免 N+1 查询。"""
        cache = getattr(self, "_prefetched_objects_cache", {})
        if "bom_items" in cache:
            items = cache["bom_items"]
        else:
            items = list(self.bom_items.select_related("material"))
        return sum((item.subtotal for item in items), Decimal("0.00"))


class Task(models.Model):
    """项目任务/工单。"""

    class Phase(models.TextChoices):
        DESIGN = "design", "设计"
        PROCUREMENT = "procurement", "采购"
        PROGRAMMING = "programming", "编程调试"
        ASSEMBLY = "assembly", "装配"
        COMMISSIONING = "commissioning", "现场调试"
        ACCEPTANCE = "acceptance", "验收交付"
        OTHER = "other", "其他"

    class Priority(models.TextChoices):
        LOW = "low", "低"
        NORMAL = "normal", "普通"
        HIGH = "high", "高"
        URGENT = "urgent", "紧急"

    class Status(models.TextChoices):
        TODO = "todo", "待开始"
        IN_PROGRESS = "in_progress", "进行中"
        BLOCKED = "blocked", "已阻塞"
        DONE = "done", "已完成"
        CANCELLED = "cancelled", "已取消"

    project = models.ForeignKey(
        Project, verbose_name="所属项目", on_delete=models.CASCADE, related_name="tasks"
    )
    title = models.CharField("任务名称", max_length=200)
    description = models.TextField("任务说明", blank=True)
    phase = models.CharField("阶段", max_length=20, choices=Phase.choices, default=Phase.DESIGN)
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="负责人",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="tasks",
    )
    priority = models.CharField(
        "优先级", max_length=10, choices=Priority.choices, default=Priority.NORMAL
    )
    status = models.CharField(
        "状态", max_length=20, choices=Status.choices, default=Status.TODO, db_index=True
    )
    due_date = models.DateField("截止日期", null=True, blank=True)
    estimated_hours = models.DecimalField(
        "预计工时（h）", max_digits=6, decimal_places=1, null=True, blank=True
    )
    actual_hours = models.DecimalField(
        "实际工时（h）", max_digits=6, decimal_places=1, null=True, blank=True
    )
    completed_at = models.DateTimeField("完成时间", null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="创建人",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        verbose_name = "任务"
        verbose_name_plural = "任务"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["project", "status"]),
            models.Index(fields=["assignee", "status"]),
            models.Index(fields=["status", "due_date"]),
        ]

    def __str__(self) -> str:
        return f"{self.project.code} / {self.title}"

    def get_absolute_url(self) -> str:
        return reverse("admin:projects_task_change", args=[self.pk])

    def save(self, *args, **kwargs):
        if self.status == self.Status.DONE:
            if self.completed_at is None:
                self.completed_at = timezone.now()
        else:
            self.completed_at = None
        super().save(*args, **kwargs)

    @property
    def status_tone(self) -> str:
        return {
            self.Status.TODO: "slate",
            self.Status.IN_PROGRESS: "blue",
            self.Status.BLOCKED: "red",
            self.Status.DONE: "green",
            self.Status.CANCELLED: "slate",
        }.get(self.status, "slate")

    @property
    def priority_tone(self) -> str:
        return {"low": "slate", "normal": "blue", "high": "amber", "urgent": "red"}.get(
            self.priority, "slate"
        )

    @property
    def is_open(self) -> bool:
        return self.status in {self.Status.TODO, self.Status.IN_PROGRESS, self.Status.BLOCKED}

    @property
    def is_overdue(self) -> bool:
        return bool(
            self.due_date and self.is_open and self.due_date < timezone.localdate()
        )
