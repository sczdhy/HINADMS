"""初始化内置角色、部门与超级管理员（生产环境首次部署使用）。"""

import os

from django.core.management.base import BaseCommand
from django.db import transaction

from core.bootstrap import (
    DEFAULT_ADMIN_PASSWORD,
    DEFAULT_ADMIN_USERNAME,
    ensure_admin,
    sync_departments,
    sync_roles,
)


class Command(BaseCommand):
    help = "初始化内置角色（权限组）、部门与超级管理员；不会创建演示业务数据。"

    def add_arguments(self, parser):
        parser.add_argument("--admin-username", default=DEFAULT_ADMIN_USERNAME)
        parser.add_argument(
            "--admin-password",
            default=None,
            help="初始管理员密码；缺省读取 HINADMS_ADMIN_PASSWORD，再缺省使用内置演示密码。",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        departments = sync_departments()
        role_counts = sync_roles()
        admin, created = ensure_admin(
            username=options["admin_username"], password=options["admin_password"]
        )
        self.stdout.write(self.style.SUCCESS("部门已就绪："))
        for code, dept in departments.items():
            self.stdout.write(f"  - {code}: {dept.name}")
        self.stdout.write(self.style.SUCCESS("角色与权限已就绪："))
        for role, count in role_counts.items():
            self.stdout.write(f"  - {role}: {count} 项权限")
        if created:
            used_default = (
                options["admin_password"] is None
                and not os.environ.get("HINADMS_ADMIN_PASSWORD")
            )
            self.stdout.write(
                self.style.SUCCESS(f"已创建超级管理员：{admin.username}（ID={admin.pk}）")
            )
            if used_default:
                self.stdout.write(
                    self.style.WARNING(
                        f"当前使用内置初始密码 {DEFAULT_ADMIN_PASSWORD}，登录后请立即修改！"
                    )
                )
        else:
            self.stdout.write(f"超级管理员 {admin.username} 已存在，未做修改。")
