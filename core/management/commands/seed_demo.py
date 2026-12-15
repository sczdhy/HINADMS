"""写入演示数据：角色、部门、用户、项目、任务、文档、物料、出入库与 BOM。

命令是幂等的：已存在的记录不会重复创建，也不会重置已有用户的密码。
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import Group
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from core.bootstrap import (
    DEFAULT_ADMIN_PASSWORD,
    ensure_admin,
    sync_departments,
    sync_roles,
)
from documents.models import Document, DocumentCategory
from engineering.models import BomItem, Material, MaterialCategory, StockMovement, Supplier
from projects.models import Project, Task

DEMO_USERS = [
    ("manager", "Manager@Hinadms2026", "张工", "H0101", "PMO", "项目经理", "技术经理"),
    ("engineer", "Engineer@Hinadms2026", "李工", "H0201", "AUTO", "自动化工程师", "工程师"),
    ("electric", "Electric@Hinadms2026", "王工", "H0202", "ELEC", "电气工程师", "工程师"),
    ("viewer", "Viewer@Hinadms2026", "赵工", "H0301", "ADMIN", "资料员", "只读访客"),
]

MATERIAL_CATEGORIES = [
    ("PLC", "PLC 控制器", "可编程逻辑控制器及扩展模块"),
    ("HMI", "人机界面", "触摸屏与操作面板"),
    ("VFD", "变频器", "低压变频调速装置"),
    ("SERVO", "伺服系统", "伺服驱动器与伺服电机"),
    ("SENSOR", "传感器", "接近/光电/压力/液位等现场检测元件"),
    ("INSTR", "过程仪表", "流量、液位、分析等过程仪表"),
    ("LV", "低压电器", "断路器、接触器、继电器等"),
    ("POWER", "电源", "开关电源与 UPS"),
    ("NET", "通信网络", "工业交换机、网关与通信模块"),
    ("CABINET", "机柜辅材", "机柜、风扇、端子、线槽等"),
    ("OTHER", "其他", "未分类物料"),
]

SUPPLIERS = [
    {
        "name": "华东工控设备有限公司",
        "contact": "陈经理",
        "phone": "028-55501001",
        "email": "sales@hd-control.example",
        "address": "成都市高新区天府大道中段 100 号",
        "notes": "西门子授权系统集成商，PLC/HMI/变频器为主。",
    },
    {
        "name": "川渝自动化备件中心",
        "contact": "刘工",
        "phone": "028-55501002",
        "email": "spare@cy-auto.example",
        "address": "成都市金牛区金府路 88 号",
        "notes": "汇川、欧姆龙常用备件现货。",
    },
    {
        "name": "西南电气成套有限公司",
        "contact": "赵经理",
        "phone": "028-55501003",
        "email": "sales@xn-electric.example",
        "address": "成都市双流区西航港大道 66 号",
        "notes": "低压电器、机柜辅材及成套加工。",
    },
    {
        "name": "成都联创仪表有限公司",
        "contact": "孙工",
        "phone": "028-55501004",
        "email": "service@cd-instrument.example",
        "address": "成都市武侯区人民南路四段 28 号",
        "notes": "过程仪表、流量计与压力变送器。",
    },
]

# (编码, 名称, 分类, 品牌, 型号, 规格, 单位, 安全库存, 库位, 供应商索引, 参考单价, 期初入库, 出库记录[(数量, 项目编号, 单据号, 备注)])
MATERIALS = [
    ("MAT-PLC-001", "西门子 S7-1500 CPU 1512C-1 PN", "PLC", "西门子", "6ES7512-1CK01-0AB0", "PROFINET 接口，1.5 MB 程序存储，集成 2 路 AI", "台", "2", "A-01-01", 0, "12800.00", "7", [("1", "HN-2026-001", "LL-2026-001", "泵站主控柜领用")]),
    ("MAT-PLC-002", "西门子 ET 200SP 分布式 I/O 接口模块", "PLC", "西门子", "6ES7155-6AU01-0BN0", "IM 155-6 PN ST，最多扩展 32 个 I/O 模块", "台", "4", "A-01-02", 0, "2850.00", "10", []),
    ("MAT-PLC-003", "汇川 H5U 小型 PLC", "PLC", "汇川", "H5U-1614MTD-A8", "16 点输入 / 14 点晶体管输出，EtherCAT 主站", "台", "5", "A-01-03", 1, "980.00", "3", []),
    ("MAT-HMI-001", "西门子 SIMATIC HMI KTP700 Basic", "HMI", "西门子", "6AV2123-2GB03-0AX0", "7 英寸 TFT，65536 色，PROFINET 接口", "台", "3", "A-02-01", 0, "3650.00", "6", [("1", "HN-2026-001", "LL-2026-002", "泵站中控室操作面板")]),
    ("MAT-HMI-002", "汇川 IT7000 触摸屏", "HMI", "汇川", "IT7070E", "7 英寸，以太网 / 串口，IP65 前面板", "台", "4", "A-02-02", 1, "1450.00", "2", []),
    ("MAT-VFD-001", "西门子 G120C 变频器 5.5kW", "VFD", "西门子", "6SL3210-1KE21-3UF1", "3AC 380V，5.5kW，PROFINET 通信", "台", "2", "A-03-01", 0, "5200.00", "4", []),
    ("MAT-VFD-002", "汇川 MD500 变频器 7.5kW", "VFD", "汇川", "MD500T7.5G", "3AC 380V，7.5kW，V/F 与无传感矢量控制", "台", "2", "A-03-02", 1, "3100.00", "1", []),
    ("MAT-SERVO-001", "汇川 SV660N 伺服驱动器 750W", "SERVO", "汇川", "SV660NS2R8I", "EtherCAT 总线，额定功率 750W", "台", "3", "A-04-01", 1, "2350.00", "6", []),
    ("MAT-SERVO-002", "汇川 MS1H1 伺服电机 750W", "SERVO", "汇川", "MS1H1-75B30CB", "750W，带抱闸，23 位绝对值编码器", "台", "3", "A-04-02", 1, "1950.00", "0", []),
    ("MAT-SENSOR-001", "欧姆龙 E3Z 光电开关", "SENSOR", "欧姆龙", "E3Z-D62", "NPN 常开，检测距离 1m，PNP/NPN 可选", "个", "20", "A-05-01", 1, "128.00", "40", [("4", "HN-2026-002", "LL-2026-003", "锂电产线工位检测")]),
    ("MAT-SENSOR-002", "E+H 压力变送器 0-1.6MPa", "SENSOR", "恩德斯豪斯", "PMC11-AA1U1PBWBJA", "4-20mA，G1/2 过程连接，0-1.6MPa", "台", "4", "A-05-02", 3, "2680.00", "7", []),
    ("MAT-INSTR-001", "E+H 电磁流量计 DN80", "INSTR", "恩德斯豪斯", "5P1B80", "4-20mA + 脉冲输出，DN80，PTFE 衬里", "台", "2", "A-06-01", 3, "8900.00", "3", []),
    ("MAT-LV-001", "施耐德 LC1D 接触器 25A", "LV", "施耐德", "LC1D25M7C", "3P，25A，220V AC 线圈", "个", "10", "A-07-01", 2, "86.00", "28", []),
    ("MAT-LV-002", "施耐德 GV2 电动机保护断路器", "LV", "施耐德", "GV2ME14C", "6-10A，热磁保护，导轨安装", "个", "10", "A-07-02", 2, "165.00", "8", []),
    ("MAT-POWER-001", "明纬 NDR-240-24 导轨电源", "POWER", "明纬", "NDR-240-24", "24V DC，10A，240W，宽电压输入", "台", "6", "A-08-01", 2, "268.00", "12", []),
    ("MAT-NET-001", "菲尼克斯 FL SWITCH 2008 交换机", "NET", "菲尼克斯", "FL SWITCH 2008", "8 口百兆非网管工业交换机，DIN 导轨", "台", "4", "A-09-01", 2, "1180.00", "5", []),
    ("MAT-CAB-001", "威图壁挂机柜 600×800×300", "CABINET", "威图", "AE 1050 600×800×300", "碳钢喷塑，IP66，含安装板", "台", "1", "A-10-01", 2, "1850.00", "2", []),
    ("MAT-CAB-002", "机柜轴流风扇 120×120 220V", "CABINET", "卡固", "KA1238HA2", "120mm，220V AC，带防护网", "个", "8", "A-10-02", 2, "48.00", "14", []),
]

PROJECTS = [
    {
        "code": "HN-2026-001",
        "name": "某水厂泵站自控系统改造",
        "customer": "成都某水务集团",
        "industry": "水务",
        "project_type": "automation",
        "status": "commissioning",
        "priority": "high",
        "contract_amount": "1860000.00",
        "start_offset": -95,
        "deadline_offset": 20,
        "actual_end_offset": None,
        "progress": 78,
        "location": "成都市新津区",
        "description": "泵站 4 台水泵变频控制、PLC 主控系统、上位机监控及无人值守改造；含现场仪表更换与调试。",
        "members": ["engineer", "electric"],
        "tasks": [
            ("完成泵站 PLC 程序联调与参数备份", "commissioning", "engineer", "high", "in_progress", 3, 16, None),
            ("现场变频器参数核对与远程 I/O 测试", "commissioning", "electric", "high", "in_progress", -2, 12, None),
            ("整理竣工图纸与调试记录", "acceptance", "electric", "normal", "todo", 12, 8, None),
            ("上位机画面组态优化", "programming", "engineer", "normal", "done", -10, 10, 9),
            ("仪表点位表核对与验收", "commissioning", "engineer", "normal", "done", -5, 6, 5),
        ],
    },
    {
        "code": "HN-2026-002",
        "name": "锂电材料产线 PLC 集控项目",
        "customer": "四川某新材料公司",
        "industry": "新能源",
        "project_type": "integration",
        "status": "programming",
        "priority": "urgent",
        "contract_amount": "3200000.00",
        "start_offset": -70,
        "deadline_offset": 75,
        "actual_end_offset": None,
        "progress": 45,
        "location": "宜宾市三江新区",
        "description": "正极材料产线 6 条工段 PLC 集控、MES 数据对接及中控室建设。",
        "members": ["engineer", "electric"],
        "tasks": [
            ("完成 3# 工段 PLC 程序框架搭建", "programming", "engineer", "urgent", "in_progress", 7, 24, None),
            ("中控室网络架构与 VLAN 规划", "programming", "engineer", "high", "todo", 14, 8, None),
            ("MES 数据接口协议确认", "design", "manager", "normal", "blocked", 5, 6, None),
            ("主电机回路电气原理图设计", "design", "electric", "high", "done", -8, 12, 11),
        ],
    },
    {
        "code": "HN-2026-003",
        "name": "污水处理厂智能配电与监控系统",
        "customer": "眉山某环保科技公司",
        "industry": "环保",
        "project_type": "electrical",
        "status": "design",
        "priority": "normal",
        "contract_amount": "980000.00",
        "start_offset": -30,
        "deadline_offset": 110,
        "actual_end_offset": None,
        "progress": 20,
        "location": "眉山市东坡区",
        "description": "污水厂二期配电柜、智能电表采集与能效监控平台设计。",
        "members": ["electric"],
        "tasks": [
            ("配电柜一次系统图设计", "design", "electric", "high", "in_progress", 10, 16, None),
            ("智能电表选型与采集方案", "design", "engineer", "normal", "todo", 16, 8, None),
            ("能效平台功能清单评审", "design", "manager", "normal", "todo", 22, 4, None),
        ],
    },
    {
        "code": "HN-2026-004",
        "name": "老旧空压站变频节能改造",
        "customer": "德阳某机械制造公司",
        "industry": "机械制造",
        "project_type": "retrofit",
        "status": "accepted",
        "priority": "normal",
        "contract_amount": "460000.00",
        "start_offset": -150,
        "deadline_offset": -25,
        "actual_end_offset": -28,
        "progress": 100,
        "location": "德阳市旌阳区",
        "description": "3 台空压机变频恒压改造与群控系统，已通过节能验收。",
        "members": ["engineer", "electric"],
        "tasks": [
            ("空压机变频改造施工与调试", "commissioning", "engineer", "normal", "done", -40, 40, 42),
            ("节能验收资料整理", "acceptance", "electric", "normal", "done", -30, 8, 7),
        ],
    },
    {
        "code": "HN-2026-005",
        "name": "隧道通风监控系统备件采购与集成",
        "customer": "雅安某交通建设公司",
        "industry": "交通",
        "project_type": "integration",
        "status": "procurement",
        "priority": "low",
        "contract_amount": "285000.00",
        "start_offset": -15,
        "deadline_offset": 40,
        "actual_end_offset": None,
        "progress": 15,
        "location": "雅安市雨城区",
        "description": "隧道射流风机监控柜、备件采购及既有监控平台接入。",
        "members": ["electric"],
        "tasks": [
            ("风机监控柜备件询价与下单", "procurement", "electric", "normal", "in_progress", 4, 6, None),
            ("既有监控平台通信协议梳理", "design", "engineer", "normal", "todo", 9, 5, None),
            ("备件到货验收", "procurement", "electric", "normal", "todo", 20, 4, None),
        ],
    },
]

# 项目编号 -> [(物料编码, 数量, 单价或 None, 备注)]
BOM_ITEMS = {
    "HN-2026-001": [
        ("MAT-PLC-001", "2", None, "主控 PLC"),
        ("MAT-PLC-002", "4", None, "现场分布式 I/O"),
        ("MAT-HMI-001", "2", "3600.00", "中控室与就地操作面板"),
        ("MAT-VFD-001", "4", "5050.00", "4 台水泵变频"),
        ("MAT-INSTR-001", "4", None, "出水流量计量"),
        ("MAT-SENSOR-002", "6", None, "管网压力监测"),
        ("MAT-LV-001", "12", None, "控制柜接触器"),
        ("MAT-POWER-001", "4", None, "控制柜 24V 电源"),
        ("MAT-CAB-001", "2", None, "主控柜与现场柜"),
        ("MAT-CAB-002", "4", None, "机柜散热"),
    ],
    "HN-2026-002": [
        ("MAT-PLC-001", "4", None, "工段主控"),
        ("MAT-PLC-002", "8", None, "远程 I/O 站"),
        ("MAT-HMI-002", "6", None, "工段操作屏"),
        ("MAT-SERVO-001", "6", None, "伺服驱动"),
        ("MAT-SERVO-002", "6", None, "伺服电机"),
        ("MAT-VFD-001", "4", None, "风机与泵类负载"),
        ("MAT-SENSOR-001", "30", None, "工位检测"),
        ("MAT-NET-001", "6", None, "中控环网"),
        ("MAT-POWER-001", "8", None, "控制柜电源"),
        ("MAT-CAB-001", "3", None, "现场控制柜"),
    ],
    "HN-2026-003": [
        ("MAT-PLC-003", "3", None, "配电监控网关"),
        ("MAT-HMI-002", "3", None, "就地监控屏"),
        ("MAT-NET-001", "2", None, "监控环网"),
        ("MAT-LV-001", "18", None, "配电柜接触器"),
        ("MAT-LV-002", "12", None, "电机保护"),
        ("MAT-POWER-001", "4", None, "监控电源"),
        ("MAT-CAB-001", "3", None, "配电监控柜"),
        ("MAT-INSTR-001", "2", None, "进水/出水计量"),
    ],
    "HN-2026-004": [
        ("MAT-VFD-001", "3", "4900.00", "空压机变频改造"),
        ("MAT-PLC-003", "1", None, "群控 PLC"),
        ("MAT-HMI-002", "1", None, "就地操作屏"),
    ],
    "HN-2026-005": [
        ("MAT-SENSOR-001", "16", None, "风机状态检测"),
        ("MAT-NET-001", "2", None, "监控环网"),
        ("MAT-POWER-001", "2", None, "监控箱电源"),
        ("MAT-LV-001", "6", None, "控制回路"),
    ],
}

DOCUMENT_CATEGORIES = [
    ("PLAN", "方案设计", "技术方案、投标技术文件与需求规格"),
    ("ELE", "电气图纸", "一次/二次原理图、接线图与柜体布置图"),
    ("ICA", "自控图纸", "自控系统图、仪表点位表与网络拓扑"),
    ("PLC", "PLC 程序", "PLC 程序说明、变量表与归档程序包"),
    ("HMI", "HMI 组态", "触摸屏画面说明与组态备份"),
    ("SCADA", "上位机软件", "上位机/SCADA 设计说明与部署文档"),
    ("BOM", "BOM 清单", "项目物料清单与采购技术规格"),
    ("COMM", "调试记录", "出厂测试、现场调试与问题闭环记录"),
    ("ASBUILT", "竣工资料", "竣工图、操作手册与培训资料"),
    ("MAN", "管理规范", "公司级设计规范、模板与作业指导书"),
    ("OTHER", "其他", "其他技术资料"),
]


def _document_seeds() -> list[dict]:
    return [
        {
            "doc_no": "HN1-PLAN-001",
            "title": "泵站自控系统改造技术方案",
            "project": "HN-2026-001",
            "category": "PLAN",
            "version": "B.1",
            "status": "released",
            "author": "manager",
            "reviewer": "admin",
            "tags": "方案,泵站,自控",
            "days_ago": 12,
            "content": "# 泵站自控系统改造技术方案\n\n## 1. 项目概述\n本方案针对某水厂泵站 4 台水泵及配套阀门、仪表进行自控系统改造。\n\n## 2. 系统架构\n- PLC 主控：西门子 S7-1500 + ET 200SP 分布式 I/O\n- 变频驱动：G120C，PROFINET 通信\n- 上位监控：中控室操作站 + 触摸屏\n\n## 3. 控制策略\n根据管网压力与水池液位进行变频恒压供水，支持自动/手动/远程三种模式。\n",
        },
        {
            "doc_no": "HN1-ELE-002",
            "title": "泵站低压配电系统图",
            "project": "HN-2026-001",
            "category": "ELE",
            "version": "A.2",
            "status": "review",
            "author": "electric",
            "reviewer": "manager",
            "tags": "电气,配电,系统图",
            "days_ago": 2,
            "content": "# 泵站低压配电系统图（说明）\n\n- 进线柜：400A 塑壳断路器 + 多功能电表\n- 变频柜：4 回路 G120C 变频器，配输入电抗器\n- 控制柜：24V DC 双路冗余电源\n\n> 本文件为演示用文字版图纸说明，实际项目请上传 DWG/PDF 图纸。\n",
        },
        {
            "doc_no": "HN1-PLC-003",
            "title": "泵站 PLC 主控程序说明",
            "project": "HN-2026-001",
            "category": "PLC",
            "version": "A.1",
            "status": "draft",
            "author": "engineer",
            "reviewer": None,
            "tags": "PLC,西门子,SCL",
            "days_ago": 1,
            "content": "# 泵站 PLC 主控程序说明\n\n## 程序结构\n1. OB1 主循环\n2. FB100 恒压供水 PID\n3. FB200 水泵轮换与故障切换\n4. FB300 通信与报警\n\n## 调试记录\n联调时需核对模拟量量程与变频器启停时序。\n",
        },
        {
            "doc_no": "HN2-ICA-001",
            "title": "锂电产线集控系统网络架构图",
            "project": "HN-2026-002",
            "category": "ICA",
            "version": "A.0",
            "status": "review",
            "author": "engineer",
            "reviewer": "manager",
            "tags": "网络,集控,PROFINET",
            "days_ago": 4,
            "content": "# 锂电产线集控系统网络架构图（说明）\n\n- 中控室核心交换机：环网冗余，VLAN 10/20/30 隔离\n- 工段 PLC：S7-1500 通过 PROFINET 连接 ET 200SP 与变频器\n- MES 接口：通过独立 VLAN + 防火墙与中控采集服务器通信\n",
        },
        {
            "doc_no": "HN2-PLC-002",
            "title": "3# 工段 PLC 程序框架说明",
            "project": "HN-2026-002",
            "category": "PLC",
            "version": "A.0",
            "status": "draft",
            "author": "engineer",
            "reviewer": None,
            "tags": "PLC,锂电,框架",
            "days_ago": 3,
            "content": "# 3# 工段 PLC 程序框架说明\n\n- 设备层：伺服、变频、传感器\n- 控制层：工段 PLC 标准功能块（设备启停、报警、联锁）\n- 数据层：工段数据汇总并通过 S7 通信上传中控\n\n待办：与 MES 确认数据点表与采样周期。\n",
        },
        {
            "doc_no": "HN3-ELE-001",
            "title": "污水厂二期配电柜一次系统图",
            "project": "HN-2026-003",
            "category": "ELE",
            "version": "A.0",
            "status": "draft",
            "author": "electric",
            "reviewer": None,
            "tags": "配电,污水厂",
            "days_ago": 2,
            "content": "# 污水厂二期配电柜一次系统图（说明）\n\n- 10kV/0.4kV 变配电室出线柜 6 面\n- 动力柜 12 面，智能电表通过 RS485 采集\n- 能效平台通过 Modbus TCP 网关读取数据\n",
        },
        {
            "doc_no": "HN0-MAN-001",
            "title": "HINA 自动化项目设计规范（通用）",
            "project": None,
            "category": "MAN",
            "version": "A.1",
            "status": "released",
            "author": "manager",
            "reviewer": "admin",
            "tags": "规范,通用,模板",
            "days_ago": 20,
            "content": "# HINA 自动化项目设计规范（通用）\n\n## 1. 图面与编号\n- 项目编号统一采用 HN-年份-序号\n- 图纸、程序、BOM 版本号从 A.0 开始，发布后按 A.1/B.0 递增\n\n## 2. 文档归档\n- 方案、图纸、程序、调试记录均须上传至 HINADMS 并关联项目\n- 文档发布前须经过审核人确认\n\n## 3. BOM 与物料\n- 物料编码唯一，采购与出库均在系统中登记\n- 出库须关联项目与单据编号\n",
        },
        {
            "doc_no": "HN1-COMM-004",
            "title": "泵站现场调试记录",
            "project": "HN-2026-001",
            "category": "COMM",
            "version": "A.0",
            "status": "draft",
            "author": "engineer",
            "reviewer": None,
            "tags": "调试记录,泵站",
            "days_ago": 1,
            "content": "# 泵站现场调试记录\n\n- 日期：调试第一天\n- 内容：PLC 与 4 台变频器 PROFINET 通信正常，模拟量通道校验完成 6/8\n- 问题：2# 泵出口压力变送器零点漂移，待更换后复测\n",
        },
    ]


class Command(BaseCommand):
    help = "写入 HINADMS 演示数据（角色、用户、项目、任务、文档、物料、出入库、BOM）。"

    def add_arguments(self, parser):
        parser.add_argument(
            "--admin-password",
            default=None,
            help="仅当超级管理员不存在时生效；缺省使用环境变量 HINADMS_ADMIN_PASSWORD 或内置演示密码。",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        today = timezone.localdate()

        departments = sync_departments()
        role_counts = sync_roles()
        admin, admin_created = ensure_admin(password=options["admin_password"])
        groups = {group.name: group for group in Group.objects.all()}

        # ---------------- 演示用户 ----------------
        users: dict[str, User] = {"admin": admin}
        users_created = 0
        for username, password, name, emp_no, dept_code, position, role in DEMO_USERS:
            user = User.objects.filter(username=username).first()
            if user is None:
                user = User(
                    username=username,
                    name=name,
                    employee_no=emp_no,
                    department=departments[dept_code],
                    position=position,
                    email=f"{username}@hinadms.local",
                    is_staff=True,
                    is_active=True,
                )
                user.set_password(password)
                user.save()
                users_created += 1
            user.groups.add(groups[role])
            users[username] = user
        manager = users["manager"]

        # ---------------- 物料分类、供应商、物料 ----------------
        categories: dict[str, MaterialCategory] = {}
        for code, name, description in MATERIAL_CATEGORIES:
            category, _ = MaterialCategory.objects.get_or_create(
                code=code, defaults={"name": name, "description": description}
            )
            categories[code] = category

        suppliers: list[Supplier] = []
        for supplier_data in SUPPLIERS:
            supplier, _ = Supplier.objects.get_or_create(
                name=supplier_data["name"], defaults=supplier_data
            )
            suppliers.append(supplier)

        materials: dict[str, Material] = {}
        materials_created = 0
        for spec in MATERIALS:
            (
                code,
                name,
                category_code,
                brand,
                model,
                specs,
                unit,
                safety_stock,
                location,
                supplier_idx,
                reference_price,
                _initial_in,
                _outs,
            ) = spec
            material, created = Material.objects.get_or_create(
                code=code,
                defaults={
                    "name": name,
                    "category": categories[category_code],
                    "brand": brand,
                    "model": model,
                    "specs": specs,
                    "unit": unit,
                    "safety_stock": Decimal(safety_stock),
                    "location": location,
                    "supplier": suppliers[supplier_idx],
                    "reference_price": Decimal(reference_price),
                },
            )
            materials[code] = material
            if created:
                materials_created += 1

        # ---------------- 项目与任务 ----------------
        projects: dict[str, Project] = {}
        tasks_created = 0
        for spec in PROJECTS:
            project, created = Project.objects.get_or_create(
                code=spec["code"],
                defaults={
                    "name": spec["name"],
                    "customer": spec["customer"],
                    "industry": spec["industry"],
                    "project_type": spec["project_type"],
                    "status": spec["status"],
                    "priority": spec["priority"],
                    "manager": manager,
                    "contract_amount": Decimal(spec["contract_amount"]),
                    "start_date": today + timedelta(days=spec["start_offset"]),
                    "deadline": today + timedelta(days=spec["deadline_offset"]),
                    "actual_end_date": (
                        today + timedelta(days=spec["actual_end_offset"])
                        if spec["actual_end_offset"] is not None
                        else None
                    ),
                    "progress": spec["progress"],
                    "location": spec["location"],
                    "description": spec["description"],
                    "created_by": manager,
                },
            )
            projects[spec["code"]] = project
            if created:
                project.members.set([users[username] for username in spec["members"]])
            for (
                title,
                phase,
                assignee,
                priority,
                status,
                due_offset,
                est_hours,
                actual_hours,
            ) in spec["tasks"]:
                if project.tasks.filter(title=title).exists():
                    continue
                Task.objects.create(
                    project=project,
                    title=title,
                    description="",
                    phase=phase,
                    assignee=users[assignee],
                    priority=priority,
                    status=status,
                    due_date=today + timedelta(days=due_offset),
                    estimated_hours=Decimal(str(est_hours)) if est_hours is not None else None,
                    actual_hours=Decimal(str(actual_hours)) if actual_hours is not None else None,
                    created_by=manager,
                )
                tasks_created += 1

        # ---------------- 出入库流水（期初 + 领用出库，依赖项目已创建） ----------------
        movements_created = 0
        for spec in MATERIALS:
            code = spec[0]
            initial_in = Decimal(spec[11])
            outs = spec[12]
            material = materials[code]
            if material.movements.exists():
                continue
            if initial_in > 0:
                StockMovement.objects.create(
                    material=material,
                    kind=StockMovement.Kind.IN,
                    quantity=initial_in,
                    operator=manager,
                    reference="期初入库",
                    note="演示数据期初库存",
                )
                movements_created += 1
            for qty, project_code, reference, note in outs:
                StockMovement.objects.create(
                    material=material,
                    kind=StockMovement.Kind.OUT,
                    quantity=Decimal(qty),
                    project=projects.get(project_code),
                    operator=manager,
                    reference=reference,
                    note=note,
                )
                movements_created += 1

        # ---------------- BOM ----------------
        bom_created = 0
        for project_code, rows in BOM_ITEMS.items():
            project = projects[project_code]
            for material_code, qty, price, remark in rows:
                if BomItem.objects.filter(project=project, material=materials[material_code]).exists():
                    continue
                BomItem.objects.create(
                    project=project,
                    material=materials[material_code],
                    quantity=Decimal(qty),
                    unit_price=Decimal(price) if price is not None else None,
                    remark=remark,
                )
                bom_created += 1

        # ---------------- 技术文档 ----------------
        doc_categories: dict[str, DocumentCategory] = {}
        for code, name, description in DOCUMENT_CATEGORIES:
            category, _ = DocumentCategory.objects.get_or_create(
                code=code, defaults={"name": name, "description": description}
            )
            doc_categories[code] = category

        docs_created = 0
        for seed in _document_seeds():
            if Document.objects.filter(doc_no=seed["doc_no"]).exists():
                continue
            author = users[seed["author"]]
            reviewer = users.get(seed["reviewer"]) if seed["reviewer"] else None
            project = projects.get(seed["project"]) if seed["project"] else None
            doc = Document(
                doc_no=seed["doc_no"],
                title=seed["title"],
                project=project,
                category=doc_categories[seed["category"]],
                version=seed["version"],
                status=seed["status"],
                file=ContentFile(
                    seed["content"].encode("utf-8"),
                    name=f"{seed['doc_no']}_{seed['title']}.md",
                ),
                description=seed["content"].splitlines()[0].lstrip("# ").strip(),
                tags=seed["tags"],
                author=author,
                reviewer=reviewer,
                created_by=author,
                last_modified_by=author,
            )
            doc._uploaded_by = author
            doc.save()
            Document.objects.filter(pk=doc.pk).update(
                updated_at=timezone.now() - timedelta(days=seed["days_ago"])
            )
            docs_created += 1

        # ---------------- 汇总输出 ----------------
        self.stdout.write(self.style.SUCCESS("HINADMS 演示数据初始化完成"))
        self.stdout.write(
            f"  角色: {', '.join(f'{name}({count}项)' for name, count in role_counts.items())}"
        )
        self.stdout.write(
            f"  用户: {User.objects.count()} 个（本次新建 {users_created + (1 if admin_created else 0)} 个）"
        )
        self.stdout.write(
            f"  项目: {Project.objects.count()} 个（本次新建任务 {tasks_created} 项）"
        )
        self.stdout.write(
            f"  文档: {Document.objects.count()} 份（本次新建 {docs_created} 份）"
        )
        self.stdout.write(
            f"  物料: {Material.objects.count()} 种（本次新建 {materials_created} 种，出入库 {movements_created} 笔，BOM {bom_created} 行）"
        )
        self.stdout.write("")
        self.stdout.write(self.style.MIGRATE_HEADING("演示账号（首次登录后请修改密码）："))
        self.stdout.write(
            f"  超级管理员  admin     / {options['admin_password'] or DEFAULT_ADMIN_PASSWORD if admin_created else '（已存在，密码未重置）'}"
        )
        for username, password, name, _emp_no, _dept, position, role in DEMO_USERS:
            self.stdout.write(f"  {role:<6} {username:<9} / {password}  （{name} · {position}）")
