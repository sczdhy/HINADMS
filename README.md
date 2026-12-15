<div align="center">
  <img src="static/img/logo.svg" alt="HINADMS" width="72" height="72">
  <h1>HINADMS</h1>
  <p><strong>HINA 技术管理平台</strong> · 面向自动化工程公司的技术管理后台</p>
  <p>
    项目台账 · 任务工单 · 技术文档与版本 · 设备物料与库存流水 · 项目 BOM · 审计与权限
  </p>
  <p>
    <img alt="Python" src="https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white">
    <img alt="Django" src="https://img.shields.io/badge/Django-5.2%20LTS-092E20?logo=django&logoColor=white">
    <img alt="License" src="https://img.shields.io/badge/License-MIT-green.svg">
  </p>
</div>

## 简介

**HINADMS**（HINA Technical Management System）是面向自动化公司（电气成套、自控系统、系统集成、技改项目）的自托管技术管理后台。它把技术团队日常最核心的四类数据放在同一套权限与审计体系下：

- **项目 + 任务**：项目阶段、进度、负责人、合同额、任务逾期与工时；
- **技术文档**：方案、图纸、PLC/HMI 程序、调试记录等分类归档，文件换版自动留痕（修订号 + SHA-256），支持审核发布与受保护下载；
- **设备物料 + 库存流水**：物料编码、品牌型号、库位、供应商、参考价、安全库存；库存只能由不可篡改的出入库流水驱动；
- **项目 BOM**：按项目汇总物料、单价快照、小计与总成本，一键导出 CSV。

项目基于 **Django 5.2 LTS + django-unfold** 构建，默认 SQLite 零配置启动，可切换 PostgreSQL；提供 Docker 一键部署、演示数据、47 个自动化测试与 GitHub Actions CI。

> 技术选型调研与候选方案对比（RuoYi-Vue-Pro、JeecgBoot、Odoo、Paperless-ngx、OpenProject、Snipe-IT/GLPI 等）见 [docs/research.md](docs/research.md)。

## 界面预览

![HINADMS 总览仪表盘（浅色）](docs/screenshots/dashboard.png)

![HINADMS 总览仪表盘（暗色）](docs/screenshots/dashboard-dark.png)

## 功能模块

| 模块 | 主要能力 |
| --- | --- |
| 总览仪表盘 | 在行项目、待办任务（含逾期）、技术文档、库存预警、BOM 总成本 KPI；项目阶段分布；重点项目进度；待办任务、低库存、最近文档与审计动态；按权限显示；支持浅色/暗色主题 |
| 项目台账 | 项目编号唯一、客户/行业/类型/阶段/优先级、项目经理与成员、合同额、计划/实际日期、进度条、逾期标识、BOM 成本汇总；内联管理任务与 BOM；动作“按任务完成率同步进度”“导出项目 BOM CSV” |
| 任务与工单 | 项目、阶段、负责人、优先级、状态（待开始/进行中/已阻塞/已完成/已取消）、截止日期、预计/实际工时；完成自动记录完成时间；动作“标记完成”“重新打开” |
| 技术文档 | 文档编号、项目/通用、分类、版本号、状态（草稿/审核中/已发布/已作废）、标签、编制人/审核人；文件扩展名白名单与大小上限校验；**每次替换文件自动生成版本记录**（修订号、原始文件名、大小、SHA-256）；动作“提交审核 / 审核通过并发布 / 标记作废 / 导出清单 CSV” |
| 文档下载 | 仅登录且具备 `documents.view_document` 权限可下载；当前版本与历史版本均可下载；记录下载次数与下载审计日志；生产环境不直接暴露 `media/` |
| 设备物料 | 物料编码唯一、分类、品牌、型号、规格参数、单位、当前库存（只读）、安全库存、库位、默认供应商、参考单价；低库存标识；导出物料台账 CSV |
| 出入库记录 | 入库/出库流水事务内更新库存；出库校验库存不足；写入后不可修改或删除（错误用反向流水冲正）；支持关联项目、经办人、单据编号与备注 |
| BOM 清单 | 项目 + 物料唯一；单价留空时自动取物料参考单价作为价格快照；数量、小计与项目 BOM 合计；支持从项目页或 BOM 列表导出 CSV（UTF-8 BOM，Excel 直接打开） |
| 组织与权限 | 部门、用户（姓名/工号/岗位/电话）、内置角色（系统管理员、技术经理、工程师、只读访客）；侧边栏与页面按权限控制 |
| 审计日志 | 记录登录、退出、登录失败、后台新增/修改/删除、状态流转、下载、导出；审计日志只读，不可新增/修改/删除 |
| 初始化命令 | `init_roles`：创建角色、部门、初始管理员（生产首次部署用）；`seed_demo`：幂等写入完整演示数据 |
| 部署与质量 | Dockerfile、docker-compose.yml（健康检查、数据/媒体卷）、`.env.example`、GitHub Actions CI、部署与安全清单 |

## 快速开始

### 环境要求

- Python **3.12+**（`django-unfold 0.110` 要求 Python ≥ 3.12）
- 可选：Docker / Docker Compose（推荐部署方式）
- 无需 Node.js 构建，无需 Redis 等外部服务

### 本地运行

```powershell
# Windows PowerShell
git clone https://github.com/sczdhy/HINADMS.git
cd HINADMS
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

```bash
# macOS / Linux
git clone https://github.com/sczdhy/HINADMS.git
cd HINADMS
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

打开 <http://127.0.0.1:8000/admin/> 即可进入 HINADMS 总览仪表盘。

### 演示账号

`python manage.py seed_demo` 会创建以下账号（**仅用于本地演示，请勿直接用于生产**）：

| 角色 | 用户名 | 密码 | 姓名 / 岗位 |
| --- | --- | --- | --- |
| 超级管理员 | `admin` | `Admin@Hinadms2026` | 系统管理员 |
| 技术经理 | `manager` | `Manager@Hinadms2026` | 张工 · 项目经理 |
| 工程师 | `engineer` | `Engineer@Hinadms2026` | 李工 · 自动化工程师 |
| 工程师 | `electric` | `Electric@Hinadms2026` | 王工 · 电气工程师 |
| 只读访客 | `viewer` | `Viewer@Hinadms2026` | 赵工 · 资料员 |

演示数据包含：6 个部门、5 个项目、17 项任务、8 份带版本记录的技术文档、18 种设备物料、20 笔出入库流水、35 行 BOM。

### 生产初始化（不写入演示数据）

```bash
python manage.py migrate
HINADMS_ADMIN_PASSWORD='你的强密码' python manage.py init_roles
python manage.py collectstatic --noinput
```

PowerShell：

```powershell
$env:HINADMS_ADMIN_PASSWORD = "你的强密码"
python manage.py init_roles
```

`init_roles` 幂等：只创建缺失的角色、部门与 `admin`；`admin` 已存在时不会重置密码。

### Docker 一键体验

```powershell
$env:HINADMS_SEED_DEMO = "1"
docker compose up --build -d
# 打开 http://127.0.0.1:8000/admin/
```

Linux/macOS 使用 `HINADMS_SEED_DEMO=1 docker compose up --build -d`。默认挂载 `hinadms_data`（SQLite）与 `hinadms_media`（上传文件）两个卷。生产部署、HTTPS、PostgreSQL、备份与安全清单见 [docs/deployment.md](docs/deployment.md)。

> **在 GitHub Codespaces 中用 Docker Compose 运行时**：
> - 拉取新代码后必须重新构建镜像：`docker compose up -d --build --force-recreate`（只执行 `docker compose up -d` 会继续使用旧镜像，修改不会生效）；
> - `docker-compose.yml` 已自动把 Codespaces 注入的 `CODESPACE_NAME`、`CODESPACES`、`GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN` 传入容器，应用会自动信任转发域名并修复 CSRF 403；
> - 需要演示数据时：`HINADMS_SEED_DEMO=1 docker compose up -d --build --force-recreate`；
> - 若已有旧数据卷且忘记管理员密码，可重置：`docker compose exec web python manage.py shell -c "from accounts.models import User; u=User.objects.get(username='admin'); u.set_password('Admin@Hinadms2026'); u.save()"`。

### GitHub Codespaces 云端演示

在 Codespaces 终端中执行：

```bash
python manage.py migrate
python manage.py seed_demo
python manage.py runserver 0.0.0.0:8000
```

然后在“端口”面板打开 8000 端口的转发地址（形如 `https://<codespace-name>-8000.app.github.dev/admin/`），使用 `admin / Admin@Hinadms2026` 登录。

项目会自动读取 Codespaces 注入的 `CODESPACE_NAME` / `CODESPACES` 与 `GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN`，将转发域名及通配域名 `*.app.github.dev` 自动加入 `ALLOWED_HOSTS` 与 `CSRF_TRUSTED_ORIGINS`，并信任 Codespaces 转发层可能重写出的 `https://localhost:8000` 等本地 Origin，同时启用 HTTPS 代理头识别，无需手动配置 CSRF。

如果登录时出现 **403 CSRF 验证失败**：

1. 确认 Codespace 中已 `git pull` 到最新代码，并确保旧的 `runserver` 进程已经停止后重启；
2. 或者不依赖自动识别，直接用通配环境变量后重启：

```bash
export DJANGO_DEBUG=1
export DJANGO_ALLOWED_HOSTS=".app.github.dev,localhost,127.0.0.1"
export DJANGO_CSRF_TRUSTED_ORIGINS="https://*.app.github.dev,https://localhost:8000,http://localhost:8000"
export DJANGO_BEHIND_PROXY=1
python manage.py runserver 0.0.0.0:8000
```

> 若使用 `DJANGO_DEBUG=0`，请先执行 `python manage.py collectstatic --noinput`，否则后台静态资源无法加载。

Docker Compose 场景下，`docker-compose.yml` 已透传上述 Codespaces 变量；更新代码后必须执行 `docker compose up -d --build --force-recreate`。也可以在 `.env` 中显式设置：

```dotenv
CODESPACE_NAME=<你的 codespace 名称>
CODESPACES=true
DJANGO_ALLOWED_HOSTS=.app.github.dev,localhost,127.0.0.1
DJANGO_CSRF_TRUSTED_ORIGINS=https://*.app.github.dev,https://localhost:8000,http://localhost:8000
```

## 核心业务规则

- **项目进度**：`0–100` 整数并在数据库层有 CHECK 约束；截止日期不得早于开始日期；“按任务完成率同步进度”会排除已取消任务，完成率四舍五入为整数。
- **任务**：状态改为“已完成”时自动写入完成时间，“已完成”改为其他状态时清空完成时间；未完成且截止日期早于今天即判定为逾期。
- **技术文档版本**：上传或替换文件时，在事务内创建 `DocumentRevision`（修订号自增、版本号、原始文件名、字节数、SHA-256、上传人、说明）；只修改标题/标签/状态等元数据不会产生新版本；旧版本文件保留在原路径，可在文档编辑页内联查看并下载。
- **文档上传限制**：默认允许 50 MB 以内的文档/图纸/模型/压缩包/图片及常见 PLC/HMI 程序扩展名（完整白名单见 `config/settings.py` 的 `ALLOWED_DOCUMENT_EXTENSIONS`）；`HINADMS_MAX_UPLOAD_MB` 可调整上限；禁止 `.exe`、脚本等可执行扩展名。
- **文档状态流转**：草稿 →（提交审核）→ 审核中 →（审核通过并发布）→ 已发布；任意状态可标记为已作废；发布时若未指定审核人则自动记录操作人为审核人。
- **库存**：`Material.stock` 不可直接编辑，只读展示；库存变化只能通过新增 `StockMovement`；在 `transaction.atomic()` + `select_for_update()` 中检查并更新库存；出库超过当前库存时表单报错“库存不足：… 当前库存 …”；流水不可修改、不可删除。
- **低库存**：`当前库存 ≤ 安全库存` 即视为预警；仪表盘“库存预警”卡片与物料列表状态列同步显示。
- **BOM**：同一项目同一物料只能出现一行；单价留空时保存瞬间采用物料参考价作为本行价格快照，之后物料调价不影响历史 BOM 成本；项目 BOM 成本为各行 `数量 × 单价` 之和。
- **审计**：登录/退出/登录失败由 Django 信号记录；后台新增/修改/删除由 `AuditedModelAdmin` 记录（含修改字段名）；状态流转、下载、导出在对应动作中记录；`AuditLog` 后台只读。

## 角色与权限

| 角色 | 项目/任务 | 技术文档 | 设备/BOM/库存 | 用户/部门 | 角色权限 | 审计日志 |
| --- | --- | --- | --- | --- | --- | --- |
| 系统管理员 | 增删改查 | 增删改查 | 增删改查 | 增删改查 | 增删改查 | 查看、删除 |
| 技术经理 | 增删改查 | 增删改查 | 增删改查 | 查看 | — | 查看 |
| 工程师 | 查看/新增/修改 | 查看/新增/修改 | 查看/新增/修改 | 查看 | — | — |
| 只读访客 | 查看 | 查看 | 查看 | 查看 | — | — |

> 超级管理员（`is_superuser=True`）不受上述分组限制。“角色与权限”页面可进一步微调各角色的模型级权限。

## 配置

常用环境变量见 [.env.example](.env.example)，完整说明（数据库、HTTPS、上传上限、代理、初始化开关等）见 [docs/deployment.md](docs/deployment.md)。关键项：

| 变量 | 说明 | 默认 |
| --- | --- | --- |
| `DJANGO_DEBUG` | 调试模式；生产设为 `0` | `1` |
| `DJANGO_SECRET_KEY` | 密钥；生产必须替换 | 开发占位值 |
| `DJANGO_ALLOWED_HOSTS` | 允许访问的主机名，逗号分隔 | `localhost,127.0.0.1,[::1],testserver` |
| `DJANGO_DB_PATH` | SQLite 路径 | `db.sqlite3` |
| `DB_ENGINE` | `sqlite` 或 `postgres` | `sqlite` |
| `DJANGO_MEDIA_ROOT` | 上传文件目录 | `media` |
| `HINADMS_MAX_UPLOAD_MB` | 单文档大小上限（MB） | `50` |
| `HINADMS_ADMIN_PASSWORD` | `init_roles` 创建 `admin` 的初始密码（仅首次生效） | 内置演示密码 |

## 测试与质量

```bash
python manage.py test
```

- 当前共 **47** 个测试，覆盖：项目/任务模型规则、后台动作（同步进度、BOM 导出）、文档版本与校验、受保护下载与权限、出入库库存校验与不可变性、BOM 价格快照与唯一约束、后台页面渲染、角色权限、审计日志、登录信号、Codespaces 域名识别、`init_roles` 与 `seed_demo` 幂等性。
- CI（`.github/workflows/ci.yml`）在 Python 3.12 上执行：缺少迁移检查、`manage.py check`、完整测试、生产模式 `collectstatic`。

## 项目结构

```text
HINADMS/
├── config/                 # Django 设置、根路由、WSGI/ASGI；Unfold 主题与侧边栏配置
├── accounts/               # 部门、自定义用户（姓名/工号/岗位/电话）、用户与角色后台
├── projects/               # 项目、任务、项目后台（任务与 BOM 内联）及测试
├── documents/              # 文档分类、文档、版本快照、受保护下载视图、导出与测试
├── engineering/            # 供应商、物料分类、物料、出入库流水、BOM、CSV 导出服务与测试
├── core/                   # 审计日志、后台审计混入、仪表盘回调、健康检查、引导命令与测试
│   └── management/commands/
│       ├── init_roles.py   # 角色/部门/初始管理员（生产）
│       └── seed_demo.py    # 幂等演示数据
├── templates/admin/index.html   # 自定义总览仪表盘（Unfold）
├── static/css/hina.css          # 仪表盘与后台扩展样式（含暗色模式）
├── static/img/                  # Logo（方形图标与横版）
├── docs/
│   ├── research.md         # 技术选型调研与候选方案对比
│   ├── deployment.md       # Docker / 手工部署、PostgreSQL、备份、安全清单
│   └── screenshots/        # 仪表盘截图
├── .github/workflows/ci.yml
├── Dockerfile / docker-compose.yml / docker-entrypoint.sh
├── requirements.txt / .env.example / .gitignore
└── manage.py
```

## 路线图（后续可扩展）

- 文档全文检索与在线预览（PDF/Office）、审批流与消息通知；
- Excel 批量导入物料/BOM、条码/二维码出入库、项目甘特图与里程碑；
- REST API / Webhook，与 MES、ERP、OA、企业微信/钉钉集成；
- 对象存储（S3/MinIO）替换本地 `media/`、SSO/LDAP 登录；
- 更多统计报表（项目毛利、工时统计、物料消耗分析）。

## 文档

- [技术选型调研](docs/research.md)
- [部署与运维指南](docs/deployment.md)
- [更新日志](CHANGELOG.md)

## License

[MIT](LICENSE) © 2026 sczdhy
