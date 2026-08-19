from __future__ import annotations

PRODUCTS = [
    ("P01", "对公结算", "账户服务", "企业日常收付款及结算基础账户", 0),
    ("P02", "企业网银", "账户服务", "企业线上账户与支付管理", 0),
    ("P03", "工资代发", "交易服务", "员工工资批量代发服务", 0),
    ("P04", "经营贷", "融资服务", "面向日常经营周转的信用融资", 1),
    ("P05", "流动资金贷款", "融资服务", "补充企业中短期营运资金", 1),
    ("P06", "设备购置贷款", "融资服务", "用于新增工程机械设备购置", 1),
    ("P07", "应收账款融资", "融资服务", "基于工程应收账款提供融资", 1),
    ("P08", "保理", "融资服务", "应收账款转让、管理与融资", 1),
    ("P09", "银票/商票", "交易融资", "采购结算及票据融资服务", 1),
    ("P10", "供应链融资", "融资服务", "围绕核心上下游提供融资", 1),
    ("P11", "现金管理", "资金管理", "账户归集、预算与流动性管理", 0),
    ("P12", "企业理财", "财富管理", "企业闲置资金稳健增值", 0),
]

PRODUCT_CODES = [row[0] for row in PRODUCTS]
PRODUCT_COLUMNS = [f"product_{index:02d}" for index in range(1, 13)]
PRODUCT_INDEX = {code: index for index, code in enumerate(PRODUCT_CODES)}

PRIMARY_CUSTOMER_TYPES = [
    "房地产开发企业",
    "建筑总承包企业",
    "专业施工/分包企业",
    "市政/交通工程单位",
    "矿山/采石企业",
    "制造业企业",
    "设备经销商/厂商",
    "其他企业客户",
]

LIFECYCLE_STAGES = ["初创期", "发展期", "成熟期", "衰退期"]

ACTIONS = [
    ("none", "暂不触达"),
    ("phone_interview", "电话需求访谈"),
    ("onsite_diagnosis", "上门经营诊断"),
    ("product_briefing", "产品方案讲解"),
    ("financing_plan", "融资方案测算"),
    ("material_coaching", "材料准备辅导"),
    ("approval_support", "申请审批推动"),
]
ACTIONS_MAP = dict(ACTIONS)

OUTCOMES = [
    ("no_response", "未响应", 0.00),
    ("rejected", "明确拒绝", 0.00),
    ("deferred", "暂缓", 0.10),
    ("interested", "有兴趣", 0.30),
    ("meeting_booked", "预约沟通", 0.45),
    ("materials_agreed", "同意准备材料", 0.60),
    ("applied", "已申请", 0.78),
    ("approved", "已审批", 0.90),
    ("completed", "已办理", 1.00),
]
OUTCOME_VALUES = {code: value for code, _, value in OUTCOMES}

UPLOAD_REQUIRED_COLUMNS = [
    "enterprise_id",
    "enterprise_name",
    "snapshot_month",
    "established_date",
    "equipment_count",
    "equipment_yoy",
    "monthly_turnover",
    "turnover_yoy",
    "receivables",
    "receivables_growth",
    "avg_daily_balance",
    "loan_balance",
    "credit_utilization",
    "primary_customer_type",
]
UPLOAD_OPTIONAL_COLUMNS = [
    "manager_id",
    "employee_count",
    "registered_capital",
    "equipment_value",
    "equipment_utilization",
    "risk_rating",
    "is_blacklisted",
    "restricted_industry",
    *PRODUCT_COLUMNS,
]
