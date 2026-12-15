from django.contrib.auth.models import AbstractUser
from django.db import models


class Department(models.Model):
    name = models.CharField("部门名称", max_length=100, unique=True)
    code = models.CharField("部门编码", max_length=20, unique=True)
    description = models.TextField("职责说明", blank=True)
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        verbose_name = "部门"
        verbose_name_plural = "部门"
        ordering = ["code"]

    def __str__(self) -> str:
        return self.name


class User(AbstractUser):
    """后台用户，在 Django 默认用户字段基础上补充组织信息。"""

    name = models.CharField("姓名", max_length=50, blank=True)
    employee_no = models.CharField("工号", max_length=30, blank=True, db_index=True)
    department = models.ForeignKey(
        Department,
        verbose_name="部门",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="members",
    )
    position = models.CharField("岗位", max_length=50, blank=True)
    phone = models.CharField("联系电话", max_length=30, blank=True)

    class Meta:
        verbose_name = "用户"
        verbose_name_plural = "用户"
        ordering = ["username"]

    @property
    def display_name(self) -> str:
        return self.name or self.get_full_name() or self.username

    def __str__(self) -> str:
        return self.display_name
