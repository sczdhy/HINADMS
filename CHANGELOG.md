# 更新日志

## v0.1.1（2026-12-15）

### 修复

- 自动识别 GitHub Codespaces 运行环境（`CODESPACE_NAME` / `CODESPACES` / `GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN`），自动将转发域名及通配 `*.app.github.dev` 补充到 `ALLOWED_HOSTS`、`CSRF_TRUSTED_ORIGINS`，并启用 HTTPS 代理头识别，修复 Codespaces 中登录时 403 CSRF 校验失败。
- `docker-compose.yml` 自动透传 Codespaces 环境变量到容器；文档补充 Codespaces + Docker Compose 需使用 `--build --force-recreate` 重新构建镜像的说明。
- 兼容 Codespaces 端口转发层将 POST 请求 `Origin` 重写为 `https://localhost:8000` 的情况：在 Codespaces 环境中自动信任 localhost/127.0.0.1 的 8000 端口 Origin。
- 文档补充 Codespaces 启动、初始化演示账号与 CSRF 排障说明。

### 测试

- 新增 Codespaces 域名识别测试，测试总数 47。

## v0.1.0（2026-12-15）

首个可用版本。

### 新增

- 总览仪表盘：KPI、项目阶段分布、重点项目进度、待办任务、库存预警、BOM 总成本、最近文档与审计动态；支持暗色模式与按权限显示。
- 项目管理：项目台账、阶段/优先级/类型、经理与成员、进度、BOM 成本、逾期判定；项目页内联管理任务与 BOM；动作“按任务完成率同步进度”“导出项目 BOM CSV”。
- 任务管理：阶段、负责人、优先级、状态、截止日期、工时、逾期标识；完成/重新打开动作。
- 技术文档：分类、状态流转（草稿/审核中/已发布/已作废）、扩展名与大小校验、文件换版自动生成修订记录（SHA-256）、历史版本下载、受权限保护的下载视图、清单导出。
- 设备物料与库存：物料台账、低库存预警、出入库流水（事务内更新库存、超库存出库校验、流水不可修改/删除）、物料台账导出。
- BOM：价格快照、小计与项目合计、唯一约束、CSV 导出。
- 组织与权限：自定义用户（姓名/工号/部门/岗位/电话）、部门、内置角色（系统管理员/技术经理/工程师/只读访客）、按权限显示的侧边栏。
- 审计日志：登录/退出/登录失败、后台增删改、状态流转、下载、导出；只读审计列表。
- 管理命令：`init_roles`（生产初始化角色/部门/初始管理员）、`seed_demo`（幂等演示数据）。
- 部署与质量：Dockerfile、docker-compose、健康检查 `/healthz`、`.env.example`、GitHub Actions CI、45 个自动化测试、部署与安全清单文档。
