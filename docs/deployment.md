# HINADMS 部署与运维指南

本文档覆盖 Docker Compose 与手工部署两种方式，以及 PostgreSQL 切换、备份恢复和安全清单。

## 1. 环境变量

所有配置集中在 `config/settings.py`，通过环境变量覆盖；完整示例见 `.env.example`。

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `DJANGO_DEBUG` | `1` | **生产必须为 `0`** |
| `DJANGO_SECRET_KEY` | 开发用占位值 | 生产必须替换为长随机字符串（如 `python -c "import secrets; print(secrets.token_urlsafe(50))"`） |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1,[::1],testserver` | 逗号分隔的实际访问域名/IP |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | 空 | HTTPS 访问时填写 `https://你的域名` |
| `DJANGO_BEHIND_PROXY` | `0` | 位于 Nginx/Caddy 之后设 `1`，信任 `X-Forwarded-Proto` |
| `DJANGO_SECURE_COOKIES` | `0` | HTTPS 站点设 `1` |
| `DJANGO_DB_PATH` | `db.sqlite3` | SQLite 文件路径；`data/db.sqlite3` 便于挂载卷 |
| `DB_ENGINE` | `sqlite` | 设为 `postgres` 切换 PostgreSQL，同时配置 `DB_NAME/DB_USER/DB_PASSWORD/DB_HOST/DB_PORT` |
| `DJANGO_MEDIA_ROOT` | `media` | 上传文档存储目录（生产必须持久化并纳入备份） |
| `HINADMS_MAX_UPLOAD_MB` | `50` | 单个技术文档上限（MB），同时调整反向代理的 `client_max_body_size` |
| `HINADMS_ADMIN_PASSWORD` | 内置演示密码 | `init_roles` 创建 `admin` 时使用；仅在 `admin` 不存在时生效；**生产必须设置** |
| `HINADMS_INIT_ROLES` | `1` | 仅 Docker 入口脚本：启动时幂等执行 `init_roles` |
| `HINADMS_SEED_DEMO` | `0` | 仅 Docker 入口脚本：设为 `1` 写入演示数据（生产保持 `0`） |

> 修改 `.env` 后需重启服务。项目本身不自动读取 `.env`；本地开发可在 PowerShell 中逐项 `$env:NAME="value"`，Docker Compose 会读取同目录 `.env`。

### GitHub Codespaces 自动适配

当检测到 `CODESPACE_NAME` 环境变量时，`config/settings.py` 会通过 `config/codespaces.py` 自动完成：

- 将 `<CODESPACE_NAME>-8000.<GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN>`（默认 `app.github.dev`）及通配 `.app.github.dev` 加入 `ALLOWED_HOSTS`；
- 将 `https://<CODESPACE_NAME>-8000.<domain>`、通配 `https://*.app.github.dev`，以及转发层可能重写出的本地 Origin（`https://localhost:8000`、`http://localhost:8000`、`https://127.0.0.1:8000`、`http://127.0.0.1:8000`）加入 `CSRF_TRUSTED_ORIGINS`；
- 启用 `SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")`，正确识别 Codespaces 转发层的 HTTPS。

因此在 Codespaces 中无需手工设置域名（同时兼容 `CODESPACES=true`）。如果仍遇到 **403 CSRF 验证失败**，请查看容器日志中的 `Origin checking failed - <Origin> does not match any trusted origins` 一行，把该 Origin 加入 `DJANGO_CSRF_TRUSTED_ORIGINS`，并确认已拉取最新代码并重新构建/重启了服务。显式配置示例：

```bash
export DJANGO_DEBUG=1
export DJANGO_ALLOWED_HOSTS=".app.github.dev,localhost,127.0.0.1"
export DJANGO_CSRF_TRUSTED_ORIGINS="https://*.app.github.dev,https://localhost:8000,http://localhost:8000"
export DJANGO_BEHIND_PROXY=1
python manage.py runserver 0.0.0.0:8000
```

`DEBUG=0` 时还必须先执行 `python manage.py collectstatic --noinput`，否则后台样式与脚本无法加载。

## 2. 方式 A：Docker Compose（推荐）

```bash
# 1) 首次体验（带演示数据与演示账号）
HINADMS_SEED_DEMO=1 docker compose up --build -d

# 2) 生产首次启动（不带演示数据；务必先改密码与密钥）
export DJANGO_SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_urlsafe(50))')"
export HINADMS_ADMIN_PASSWORD='你的强密码'
export DJANGO_ALLOWED_HOSTS='hinadms.example.com'
export DJANGO_CSRF_TRUSTED_ORIGINS='https://hinadms.example.com'
export DJANGO_BEHIND_PROXY=1
export DJANGO_SECURE_COOKIES=1
docker compose up --build -d
```

PowerShell 写法：

```powershell
$env:HINADMS_SEED_DEMO = "1"
docker compose up --build -d
```

- 访问：`http://服务器IP:8000/admin/`
- 健康检查：`curl http://127.0.0.1:8000/healthz` 返回 `{"status": "ok", ...}`
- 持久化卷：`hinadms_data`（SQLite）、`hinadms_media`（上传文档）。升级镜像不会丢数据。
- 入口脚本 `docker-entrypoint.sh` 每次启动会执行：`migrate` → `collectstatic` → `init_roles`（幂等）→ 可选 `seed_demo` → gunicorn。
- 重置演示环境：`docker compose down -v` 会删除数据卷，慎用。
- **GitHub Codespaces + Docker Compose**：`docker-compose.yml` 会把宿主机的 `CODESPACE_NAME`、`CODESPACES`、`GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN` 透传进容器，应用自动信任转发域名并启用 HTTPS 代理头识别。更新代码后必须重新构建镜像，否则仍在使用旧镜像（表现为登录 403 CSRF 错误）：

```bash
git pull --ff-only origin main
docker compose up -d --build --force-recreate
docker compose logs -f web
```

如果日志显示 `Origin checking failed - https://localhost:8000 does not match any trusted origins`，说明 Codespaces 转发层将 Origin 重写为本地地址；最新代码已自动信任它。也可以在项目根目录的 `.env`（Docker Compose 自动读取）中显式补充后重建容器：

```dotenv
DJANGO_ALLOWED_HOSTS=.app.github.dev,localhost,127.0.0.1
DJANGO_CSRF_TRUSTED_ORIGINS=https://*.app.github.dev,https://localhost:8000,http://localhost:8000
CODESPACE_NAME=<你的 codespace 名称>
CODESPACES=true
```

若已有旧数据卷中的管理员密码不一致，可在容器内重置：

```bash
docker compose exec web python manage.py shell -c "from accounts.models import User; u=User.objects.get(username='admin'); u.set_password('Admin@Hinadms2026'); u.save(); print('ok')"
```

若需要演示数据（幂等，不会重置已有用户密码）：

```bash
docker compose exec web python manage.py seed_demo
```

## 3. 方式 B：手工部署（Linux + gunicorn + Nginx）

```bash
# Python 3.12+
sudo useradd --system --create-home --home-dir /opt/hinadms hinadms
sudo -u hinadms -H bash -lc '
  cd /opt/hinadms
  git clone https://github.com/sczdhy/HINADMS.git app && cd app
  python3.12 -m venv .venv
  . .venv/bin/activate
  pip install -r requirements.txt
'
```

配置环境变量文件 `/opt/hinadms/app/.env`（不提交 Git），然后在启动脚本或 systemd 中注入。示例 `/etc/systemd/system/hinadms.service`：

```ini
[Unit]
Description=HINADMS (HINA Technical Management System)
After=network.target

[Service]
User=hinadms
Group=hinadms
WorkingDirectory=/opt/hinadms/app
Environment=DJANGO_DEBUG=0
Environment=DJANGO_SECRET_KEY=请替换为长随机字符串
Environment=DJANGO_ALLOWED_HOSTS=hinadms.example.com
Environment=DJANGO_CSRF_TRUSTED_ORIGINS=https://hinadms.example.com
Environment=DJANGO_BEHIND_PROXY=1
Environment=DJANGO_SECURE_COOKIES=1
Environment=DJANGO_DB_PATH=/opt/hinadms/data/db.sqlite3
Environment=DJANGO_MEDIA_ROOT=/opt/hinadms/data/media
Environment=HINADMS_ADMIN_PASSWORD=请替换为初始管理员强密码
ExecStartPre=/opt/hinadms/app/.venv/bin/python manage.py migrate --noinput
ExecStartPre=/opt/hinadms/app/.venv/bin/python manage.py collectstatic --noinput
ExecStartPre=/opt/hinadms/app/.venv/bin/python manage.py init_roles
ExecStart=/opt/hinadms/app/.venv/bin/gunicorn config.wsgi:application \
    --bind 127.0.0.1:8000 --workers 2 --timeout 60 --access-logfile -
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

首次部署：

```bash
sudo mkdir -p /opt/hinadms/data/media && sudo chown -R hinadms:hinadms /opt/hinadms
cd /opt/hinadms/app
sudo -u hinadms .venv/bin/python manage.py migrate
sudo -u hinadms env HINADMS_ADMIN_PASSWORD='你的强密码' .venv/bin/python manage.py init_roles
sudo -u hinadms .venv/bin/python manage.py collectstatic --noinput
sudo systemctl daemon-reload && sudo systemctl enable --now hinadms
```

Nginx 反向代理示例（TLS 可由 certbot 配置）：

```nginx
server {
    listen 80;
    server_name hinadms.example.com;

    # 与 HINADMS_MAX_UPLOAD_MB 匹配并留余量
    client_max_body_size 60m;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 120s;
    }
}
```

- 静态文件由 WhiteNoise 在 Django 进程内提供（`collectstatic` 已生成 `staticfiles/`），无需在 Nginx 单独配置 `/static/`。
- 上传文件目录 `media/` 不应由 Nginx 直接暴露；下载统一经过带权限校验的 `/documents/<id>/download/`。
- systemd 的 `Environment=` 中不要包含特殊字符未转义；更稳妥的做法是使用 `EnvironmentFile=/opt/hinadms/app/.env` 并设置合适的文件权限（`chmod 600`，属主 `hinadms`）。

## 4. 切换 PostgreSQL（可选）

```bash
DB_ENGINE=postgres
DB_NAME=hinadms
DB_USER=hinadms
DB_PASSWORD=强密码
DB_HOST=127.0.0.1
DB_PORT=5432
```

`requirements.txt` 已包含 `psycopg[binary]`。切换数据库后执行 `python manage.py migrate` 与 `python manage.py init_roles`。已有 SQLite 数据迁移到 PostgreSQL 可使用 `python manage.py dumpdata --natural-foreign --natural-primary -e contenttypes -e auth.Permission > data.json` 后在新库 `loaddata`，或用 `pgloader`。

## 5. 备份与恢复

需要备份的两部分：**数据库** + **`media/` 上传文件目录**（Docker 为 `hinadms_data` 与 `hinadms_media` 两个卷）。

```bash
# SQLite（停写或停服时复制最稳妥；或使用 sqlite3 .backup 在线备份）
sqlite3 data/db.sqlite3 ".backup 'backup/db-$(date +%F).sqlite3'"

# PostgreSQL
pg_dump -Fc -h 127.0.0.1 -U hinadms hinadms > backup/hinadms-$(date +%F).dump

# 上传文件
tar czf backup/media-$(date +%F).tar.gz -C /opt/hinadms/data media

# Docker 卷
docker run --rm -v hinadms_media:/data -v "$PWD/backup":/backup alpine \
    tar czf /backup/media-$(date +%F).tar.gz -C /data .
docker run --rm -v hinadms_data:/data -v "$PWD/backup":/backup alpine \
    tar czf /backup/data-$(date +%F).tar.gz -C /data .
```

恢复时先停服务 → 还原数据库与 `media/` → 启动服务 → 验证登录与文档下载。建议配置每日定时备份并异地保存。

## 6. 升级流程

1. 备份数据库与 `media/`；
2. 拉取新代码 / 构建新镜像；
3. 执行 `pip install -r requirements.txt`（或重建镜像）→ `python manage.py migrate` → `python manage.py collectstatic --noinput`；
4. 重启 gunicorn / 容器，检查 `/healthz` 与日志。

## 7. 安全清单（上线前逐项确认）

- [ ] `DJANGO_DEBUG=0`，`DJANGO_SECRET_KEY` 为随机长字符串且未提交 Git；
- [ ] `DJANGO_ALLOWED_HOSTS` 仅包含实际域名/IP，`DJANGO_CSRF_TRUSTED_ORIGINS` 使用 HTTPS；
- [ ] 全站 HTTPS（Nginx/Caddy + 证书自动续期），`DJANGO_SECURE_COOKIES=1`；
- [ ] 修改初始 `admin` 密码；演示账号（若写入）全部改密或删除；
- [ ] 生产不执行 `seed_demo`（`HINADMS_SEED_DEMO=0`）；
- [ ] 管理后台仅对办公网/VPN 开放（防火墙或 Nginx allow/deny）；
- [ ] `media/` 不直接暴露，上传目录纳入备份；按需调整 `HINADMS_MAX_UPLOAD_MB` 与 Nginx `client_max_body_size`；
- [ ] 定期备份数据库与 `media/`，并演练恢复；
- [ ] 关注 Django 安全公告，定期升级依赖并重跑测试；
- [ ] 监控 `/healthz`、磁盘余量与容器日志。
