"""角色、部门与初始管理员初始化逻辑。"""

from __future__ import annotations

import os

from django.contrib.auth.models import Group, Permission
from django.db.models import Q

from accounts.models import Department, User

DEFAULT_ADMIN_USERNAME = "admin"
DEFAULT_ADMIN_PASSWORD = "Admin@Hinadms2026"

DEPARTMENTS = [
    ("TECH", "技术部", "方案设计、编程调试与技术支持"),
    ("ELEC", "电气部", "电气图纸设计、成套制造与现场接线"),
    ("AUTO", "自控部", "PLC/DCS 程序、组态与现场调试"),
    ("PMO", "项目管理部", "项目计划、交付、验收与客户协调"),
    ("PUR", "采购部", "设备物料采购、供应商与库存管理"),
    ("ADMIN", "综合管理部", "行政、人事、档案与系统管理"),
]

# 角色 -> {app_label: [动作前缀]}；动作前缀对应 Django 默认权限 codename 前缀。
ROLE_SPECS: dict[str, dict[str, list[str]]] = {
    "系统管理员": {
        "projects": ["view", "add", "change", "delete"],
        "documents": ["view", "add", "change", "delete"],
        "engineering": ["view", "add", "change", "delete"],
        "accounts": ["view", "add", "change", "delete"],
        "core": ["view", "delete"],
        "auth": ["view", "add", "change", "delete"],
    },
    "技术经理": {
        "projects": ["view", "add", "change", "delete"],
        "documents": ["view", "add", "change", "delete"],
        "engineering": ["view", "add", "change", "delete"],
        "accounts": ["view"],
        "core": ["view"],
    },
    "工程师": {
        "projects": ["view", "add", "change"],
        "documents": ["view", "add", "change"],
        "engineering": ["view", "add", "change"],
        "accounts": ["view"],
    },
    "只读访客": {
        "projects": ["view"],
        "documents": ["view"],
        "engineering": ["view"],
        "accounts": ["view"],
    },
}


def sync_roles() -> dict[str, int]:
    """创建/更新内置角色并返回各角色权限数量。"""
    result: dict[str, int] = {}
    for role_name, app_actions in ROLE_SPECS.items():
        group, _ = Group.objects.get_or_create(name=role_name)
        permission_ids: set[int] = set()
        for app_label, actions in app_actions.items():
            if not actions:
                continue
            action_q = Q()
            for action in actions:
                action_q |= Q(codename__startswith=f"{action}_")
            permission_ids.update(
                Permission.objects.filter(content_type__app_label=app_label)
                .filter(action_q)
                .values_list("id", flat=True)
            )
        group.permissions.set(permission_ids)
        result[role_name] = len(permission_ids)
    return result


def sync_departments() -> dict[str, Department]:
    departments: dict[str, Department] = {}
    for code, name, description in DEPARTMENTS:
        dept, _ = Department.objects.get_or_create(
            code=code, defaults={"name": name, "description": description}
        )
        departments[code] = dept
    return departments


def ensure_admin(
    username: str = DEFAULT_ADMIN_USERNAME, password: str | None = None
) -> tuple[User, bool]:
    """确保超级管理员存在；已存在时不会重置密码。"""
    existing = User.objects.filter(username=username).first()
    if existing is not None:
        return existing, False
    admin_dept = Department.objects.filter(code="ADMIN").first()
    resolved_password = (
        password or os.environ.get("HINADMS_ADMIN_PASSWORD") or DEFAULT_ADMIN_PASSWORD
    )
    user = User(
        username=username,
        name="系统管理员",
        employee_no="H0001",
        department=admin_dept,
        position="系统管理员",
        email="admin@hinadms.local",
        is_staff=True,
        is_superuser=True,
        is_active=True,
    )
    user.set_password(resolved_password)
    user.save()
    return user, True
