# HINADMS 技术选型调研

> 调研时间：2026-12；目标：为自动化工程公司（SC HINA TECH）选择一套可落地、可自托管、可持续演进的“技术管理后台”，并在此基础上实施 **HINADMS**。

## 1. 业务需求拆解

自动化公司（电气成套、自控系统、系统集成、技改项目）的技术管理具有以下典型场景：

| 领域 | 核心诉求 |
| --- | --- |
| 项目台账 | 项目编号、客户、合同额、阶段（方案→设计→采购→编程→装配→调试→验收→归档）、负责人、计划/实际日期、进度 |
| 任务/工单 | 按项目与阶段拆解任务，分配到人，跟踪截止日期、优先级、工时与逾期 |
| 技术文档 | 方案、电气图、自控图、PLC/HMI 程序、BOM、调试记录、竣工资料的归档；**版本可追溯**、审核发布、按权限下载 |
| 设备物料 | PLC、HMI、变频器、伺服、仪表、低压电器等编码、品牌型号、规格、库位、供应商、参考价、安全库存 |
| 库存流水 | 入库/出库必须留痕、不可篡改，出库校验库存，低库存预警 |
| 项目 BOM | 按项目汇总物料用量与单价，自动计算成本，支持导出采购/核价 |
| 权限与审计 | 角色区分（管理员/技术经理/工程师/只读），关键操作可审计，文件不可被未授权访问 |
| 部署与维护 | 公司内部团队可维护；最好无重型中间件；支持 Windows/Linux、Docker、SQLite/PostgreSQL |

## 2. 候选方案检索与对比

调研覆盖了“通用后台脚手架 / ERP/PLM / 文档管理 / 项目管理 / 设备资产”五类开源软件：

| 候选 | 类型/技术栈 | 优势 | 与自动化技术管理的差距 |
| --- | --- | --- | --- |
| [RuoYi-Vue-Pro](https://github.com/YunaiV/ruoyi-vue-pro) | 通用后台脚手架，Java + Spring Boot + MyBatis-Plus + Vue + Element | 国内生态成熟，RBAC、工作流、代码生成、多租户齐全 | 技术栈重（Java/MySQL/Redis），无 BOM/库存/文档版本领域模型，需要大量二次开发；小团队运维成本高 |
| [JeecgBoot](https://github.com/jeecgboot/JeecgBoot) | 低代码后台平台，Java + Vue | 表单/报表低代码、权限体系完善 | 同样偏重，低代码配置复杂；对工程文档、物料流水等业务约束仍需手写 |
| [Odoo](https://github.com/odoo/odoo) | 综合 ERP/CRM/PLM，Python + PostgreSQL | 模块化，可覆盖项目、采购、库存、文档 | 功能大而全、概念映射成本高；PLM/文档版本多在社区版受限；部署与升级复杂，中文工程习惯需适配 |
| [Paperless-ngx](https://github.com/paperless-ngx/paperless-ngx) / [Mayan EDMS](https://github.com/mayan-edms/Mayan-EDMS) | 文档管理系统（DMS） | OCR、标签、全文检索、文档版本强 | 缺少项目、任务、BOM、库存、物料台账，不能作为技术管理后台独立使用 |
| [OpenProject](https://github.com/OpenProject/OpenProject) | 项目管理，Ruby on Rails | 甘特图、敏捷、成本、权限成熟 | 不懂工程文档分类/版本、PLC 程序归档、物料库存与 BOM |
| [Snipe-IT](https://github.com/snipe/snipe-it) / [GLPI](https://github.com/glpi-project/glpi) | IT 资产/ITSM，PHP | 资产台账、借用、工单成熟 | 面向 IT 资产而非工程物料与项目 BOM，不覆盖技术文档与项目阶段 |
| **Django 5.2 LTS + [django-unfold](https://github.com/unfoldadmin/django-unfold)**（本方案） | 定制后台，Python | 内置认证/权限/会话/CSRF/ORM/迁移；Unfold 提供现代响应式管理界面（暗色、组件、权限导航）；开发与部署轻量；可精确落地 BOM、库存流水、文档版本等业务规则 | 需要自行编写领域模型与后台配置（本项目已完成），没有现成的低代码表单设计器 |

## 3. 结论：为什么选择“Django + Unfold 定制”

1. **领域匹配优先**：现有开源项目没有同时覆盖“项目 + 任务 + 技术文档版本 + 物料库存流水 + BOM”的自动化公司技术管理后台；直接套用 ERP/PLM 会引入高昂的概念映射和运维成本。
2. **约束必须由系统保证**：库存只能通过流水变动且不可改删、出库不得超库存、文档换版自动保留旧版与 SHA-256、BOM 单价快照——这些需要一个可测试的领域层，Django ORM + 事务可以清晰实现。
3. **轻量可维护**：Python 单一技术栈，无 Node 构建、无 Redis/消息队列依赖；默认 SQLite 零配置启动，生产可切换 PostgreSQL；Docker 单容器即可上线。
4. **后台能力成熟**：Django Admin 原生提供模型 CRUD、搜索、过滤、权限、CSRF、密码哈希与日志基础；Unfold 让界面达到现代 SaaS 后台水准，并支持自定义仪表盘与暗色模式。
5. **可演进**：后续可在同一套 Django 模型上增加 DRF API、工作流、SSO、对象存储、MES/ERP 对接，而不必推翻数据层。

## 4. 需求 → HINADMS 实现映射

| 需求 | HINADMS 实现 |
| --- | --- |
| 项目台账与阶段 | `projects.Project`：编号唯一、阶段/优先级/类型枚举、经理/成员、合同额、计划/实际日期、0–100 进度、逾期判定；列表页展示 BOM 成本与进度条 |
| 任务/工单 | `projects.Task`：阶段、负责人、优先级、状态、截止日期、工时；完成时自动写入完成时间；提供“标记完成/重新打开”；项目页内联管理，另有全局任务列表 |
| 项目进度自动化 | 项目列表动作“按任务完成率同步项目进度”（排除已取消任务），写入审计日志 |
| 技术文档与版本 | `documents.Document` + `DocumentRevision`：文件替换自动生成修订号、大小、SHA-256；元数据修改不产生新版本；审核发布动作；内联查看历史版本并下载 |
| 文档安全 | 扩展名白名单 + 50 MB 可配置上限；`/documents/<id>/download/` 受 `login_required` 与 `documents.view_document` 权限保护；生产环境不直接暴露上传目录；下载计数与审计 |
| 设备物料与库存 | `engineering.Material`：分类、品牌型号、规格、单位、安全库存、库位、供应商、参考价；库存字段只读，仅由 `StockMovement` 驱动 |
| 库存流水 | `StockMovement`：入库/出库，事务内 `select_for_update` 更新库存，超库存出库校验；后台不可修改/删除，错误用反向流水冲正；低库存 = 当前库存 ≤ 安全库存 |
| 项目 BOM | `engineering.BomItem`：项目 + 物料唯一；单价留空时自动取物料参考价作为快照；小计与项目 BOM 合计；CSV 导出（UTF-8 BOM，Excel 直接打开） |
| 仪表盘 | Unfold `DASHBOARD_CALLBACK` + 自定义模板：在行项目、待办任务/逾期、技术文档/审核中、库存预警、BOM 总成本、阶段分布、重点项目进度、任务、低库存、最近文档与审计动态；按权限隐藏模块；暗色模式适配 |
| 权限 | 内置角色：系统管理员 / 技术经理 / 工程师 / 只读访客；侧边栏菜单按权限显示，模型权限由 Django 校验 |
| 审计 | `core.AuditLog`：登录/退出/登录失败信号、后台增删改混入、状态流转、下载、导出；只读审计列表（不可新增/修改） |
| 初始化与演示 | `init_roles`（生产：角色/部门/初始管理员）、`seed_demo`（幂等演示数据：5 项目、17 任务、8 文档、18 物料、20 笔出入库、35 行 BOM） |
| 质量与交付 | 47 个自动化测试；GitHub Actions CI；Dockerfile / docker-compose；部署与安全清单文档；GitHub Codespaces 自动适配 |

## 5. 参考项目

- Django：<https://github.com/django/django>
- django-unfold：<https://github.com/unfoldadmin/django-unfold>（文档：<https://unfoldadmin.com/docs/>）
- RuoYi-Vue-Pro：<https://github.com/YunaiV/ruoyi-vue-pro>
- JeecgBoot：<https://github.com/jeecgboot/JeecgBoot>
- Odoo：<https://github.com/odoo/odoo>
- Paperless-ngx：<https://github.com/paperless-ngx/paperless-ngx>
- Mayan EDMS：<https://github.com/mayan-edms/Mayan-EDMS>
- OpenProject：<https://github.com/OpenProject/OpenProject>
- Snipe-IT：<https://github.com/snipe/snipe-it>
- GLPI：<https://github.com/glpi-project/glpi>
