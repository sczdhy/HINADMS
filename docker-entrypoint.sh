#!/bin/sh
set -eu

echo "[HINADMS] 应用数据库迁移..."
python manage.py migrate --noinput

echo "[HINADMS] 收集静态文件..."
python manage.py collectstatic --noinput

if [ "${HINADMS_INIT_ROLES:-1}" = "1" ]; then
    echo "[HINADMS] 初始化角色、部门与初始管理员（幂等）..."
    python manage.py init_roles
fi

if [ "${HINADMS_SEED_DEMO:-0}" = "1" ]; then
    echo "[HINADMS] 写入演示数据（幂等）..."
    python manage.py seed_demo
fi

exec "$@"
