from __future__ import annotations

import hashlib
import math
import random
from datetime import date, datetime, timezone

from .config import get_business_date
from .db import connect, initialize_database
from .domain import ACTIONS, PRIMARY_CUSTOMER_TYPES, PRODUCT_CODES, PRODUCT_COLUMNS, PRODUCTS
from .services.lifecycle import classify_lifecycle

SEED = 20260819
ENTERPRISE_COUNT = 10_000
COMPANY_PREFIXES = ["华东", "恒达", "远建", "鼎盛", "新城", "安泰", "汇力", "盛拓", "宏远", "中联", "嘉诚", "卓越"]
COMPANY_SUFFIXES = ["工程机械租赁", "设备租赁", "建筑机械服务", "重工设备租赁", "工程设备服务"]
STAGE_PROFILES = {
    "初创期": {"age": (6, 23), "equipment": (3, 22), "turnover": (25, 180), "growth": (4, 24), "util": (45, 72)},
    "发展期": {"age": (24, 72), "equipment": (18, 110), "turnover": (160, 850), "growth": (18, 55), "util": (62, 91)},
    "成熟期": {"age": (60, 180), "equipment": (70, 260), "turnover": (600, 2600), "growth": (-2, 12), "util": (72, 94)},
    "衰退期": {"age": (72, 240), "equipment": (28, 190), "turnover": (180, 1500), "growth": (-38, -10), "util": (28, 61)},
}
PRODUCT_STAGE_CHANCE = {
    "初创期": [0.85, 0.75, 0.08, 0.13, 0.05, 0.04, 0.02, 0.01, 0.03, 0.02, 0.02, 0.01],
    "发展期": [0.95, 0.92, 0.18, 0.22, 0.25, 0.28, 0.20, 0.12, 0.16, 0.13, 0.10, 0.04],
    "成熟期": [0.98, 0.97, 0.30, 0.22, 0.25, 0.16, 0.18, 0.18, 0.25, 0.23, 0.28, 0.20],
    "衰退期": [0.96, 0.94, 0.12, 0.10, 0.10, 0.03, 0.16, 0.12, 0.10, 0.08, 0.06, 0.02],
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _month_add(value: date, offset: int) -> date:
    serial = value.year * 12 + value.month - 1 + offset
    return date(serial // 12, serial % 12 + 1, 1)


def _password(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _stage_for_index(index: int, rng: random.Random) -> str:
    stages = ["初创期", "发展期", "成熟期", "衰退期"]
    return stages[index] if index < 4 else rng.choices(stages, weights=[15, 40, 35, 10], k=1)[0]


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _product_rules() -> list[tuple]:
    rows = []
    for code, _, _, _, is_credit in PRODUCTS:
        if is_credit:
            rows.append((code, 1, 3, 95, 0, 1, 1, 0))
        elif code == "P12":
            rows.append((code, 1, 4, 100, 80, 1, 0, 0))
        elif code == "P11":
            rows.append((code, 1, 4, 100, 20, 1, 0, 0))
        else:
            rows.append((code, 1, 5, 100, 0, 1, 0, 0))
    return rows


def _build_enterprise(index: int, rng: random.Random, business_date: date):
    scenario = _stage_for_index(index, rng)
    profile = STAGE_PROFILES[scenario]
    history_months = 12 + index % 13
    age_months = rng.randint(*profile["age"])
    established = _month_add(date(business_date.year, business_date.month, 1), -age_months)
    end_month = date(business_date.year, business_date.month, 1)
    start_month = _month_add(end_month, -(history_months - 1))
    manager_id = f"RM-{index % 3 + 1:03d}"
    primary_type = PRIMARY_CUSTOMER_TYPES[index % len(PRIMARY_CUSTOMER_TYPES)] if index < 32 else rng.choice(PRIMARY_CUSTOMER_TYPES)
    equipment = float(rng.randint(*profile["equipment"]))
    revenue = rng.uniform(*profile["turnover"])
    growth_anchor = rng.uniform(*profile["growth"])
    utilization = rng.uniform(*profile["util"])
    registered_capital = rng.choice([300, 500, 800, 1000, 2000, 3000, 5000]) * rng.uniform(0.85, 1.15)
    employee_count = max(4, int(equipment * rng.uniform(0.35, 0.8)))
    risk_rating = 5 if index % 997 == 0 else (4 if index % 83 == 0 else rng.choices([1, 2, 3], [20, 55, 25], k=1)[0])
    blacklisted = int(index % 1253 == 0)
    restricted = int(index % 881 == 0)
    holdings = [0] * 12
    snapshots = []
    product_started: dict[str, str] = {}
    previous_revenue = revenue / max(0.45, 1 + growth_anchor / 100)

    for month_index in range(history_months):
        month = _month_add(start_month, month_index)
        progress = month_index / max(1, history_months - 1)
        seasonal = 1 + 0.07 * math.sin((month.month - 3) / 12 * math.tau)
        noise = rng.uniform(0.94, 1.06)
        trend = {"初创期": 0.75 + 0.25 * progress, "发展期": 0.68 + 0.32 * progress,
                 "成熟期": 0.91 + 0.09 * progress, "衰退期": 1.20 - 0.20 * progress}[scenario]
        monthly_revenue = max(5, revenue * trend * seasonal * noise)
        current_equipment = max(1, round(equipment * trend * rng.uniform(0.97, 1.03)))
        revenue_growth = (monthly_revenue / max(previous_revenue, 1) - 1) * 100
        display_turnover_yoy = growth_anchor + rng.uniform(-5, 5)
        display_equipment_yoy = growth_anchor * 0.8 + rng.uniform(-5, 5)
        if scenario == "衰退期":
            display_turnover_yoy = min(-8, growth_anchor + rng.uniform(-4, 4))
            display_equipment_yoy = min(-6, growth_anchor * 0.75 + rng.uniform(-4, 4))
        receivables = monthly_revenue * rng.uniform(1.2, 3.6)
        receivables_growth = display_turnover_yoy + rng.uniform(-8, 18)
        credit_utilization = _clamp(35 + max(0, display_turnover_yoy) * 0.9 + rng.uniform(-15, 25), 2, 100)
        if index % 211 == 0:
            credit_utilization = 98
        avg_balance = max(2, monthly_revenue * rng.uniform(0.08, 0.55) * (1.1 - credit_utilization / 180))
        lifecycle = classify_lifecycle(
            age_months=max(0, (month.year - established.year) * 12 + month.month - established.month),
            equipment_yoy=display_equipment_yoy, turnover_yoy=display_turnover_yoy,
            receivables_growth=receivables_growth, equipment_utilization=utilization,
            credit_utilization=credit_utilization,
        )
        for product_index, chance in enumerate(PRODUCT_STAGE_CHANCE[lifecycle.stage]):
            if holdings[product_index]:
                continue
            monthly_chance = chance if month_index == 0 else chance / 18
            trigger_boost = 0.06 if product_index == 5 and display_equipment_yoy > 20 else 0
            trigger_boost += 0.05 if product_index in (6, 7) and receivables_growth > 25 else 0
            trigger_boost += 0.04 if product_index == 2 and employee_count > 45 else 0
            if rng.random() < monthly_chance + trigger_boost:
                holdings[product_index] = 1
                product_started[PRODUCT_CODES[product_index]] = month.isoformat()
        equipment_value = current_equipment * rng.uniform(35, 85)
        equipment_payment = max(0, monthly_revenue * max(display_equipment_yoy, 0) / 100 * rng.uniform(0.25, 0.75))
        outflow = monthly_revenue * rng.uniform(0.72, 1.15)
        snapshots.append((
            f"ENT-{index + 1:06d}", month.isoformat(), max(0, (month.year - established.year) * 12 + month.month - established.month),
            lifecycle.stage, employee_count, round(registered_capital, 2), round(monthly_revenue, 2),
            round(revenue_growth, 2), round(display_turnover_yoy, 2), max(1, int(monthly_revenue / rng.uniform(15, 55))),
            round(display_turnover_yoy + rng.uniform(-8, 8), 2), round(rng.uniform(0.18, 0.72), 4), rng.randint(3, 28),
            round(receivables, 2), round(receivables_growth, 2), current_equipment, round(equipment_value, 2),
            round(display_equipment_yoy, 2), round(equipment_payment, 2), round(rng.uniform(1.2, 7.5), 2),
            round(rng.uniform(0.12, 0.62), 4), round(rng.uniform(0.15, 0.72), 4), round(utilization, 2),
            round(equipment_value * rng.uniform(0.002, 0.012), 2), round(monthly_revenue * rng.uniform(0.025, 0.09), 2),
            round(equipment_value * rng.uniform(0.0006, 0.002), 2), round(max(0, rng.gauss(0, equipment_value * 0.006)), 2),
            round(monthly_revenue * rng.uniform(0.95, 1.18), 2), round(outflow, 2), round(avg_balance, 2),
            round(monthly_revenue * rng.uniform(0.52, 0.88), 2), round(equipment_payment, 2),
            round(employee_count * rng.uniform(0.55, 1.25), 2), round(monthly_revenue * rng.uniform(0.025, 0.075), 2),
            round(monthly_revenue * rng.uniform(0.08, 0.38), 2), risk_rating, round(credit_utilization, 2), *holdings,
        ))
        previous_revenue = monthly_revenue

    last = snapshots[-1]
    lifecycle = classify_lifecycle(age_months=age_months, equipment_yoy=last[17], turnover_yoy=last[8],
        receivables_growth=last[14], equipment_utilization=last[22], credit_utilization=last[36])
    enterprise = (
        f"ENT-{index + 1:06d}", f"{rng.choice(COMPANY_PREFIXES)}{index + 1:05d}{rng.choice(COMPANY_SUFFIXES)}有限公司",
        established.isoformat(), last[15], last[17], last[6], last[8], last[13], last[14], last[29],
        round(last[6] * last[36] / 100 * rng.uniform(0.8, 2.2), 2), last[36], primary_type, employee_count,
        round(registered_capital, 2), last[16], last[22], risk_rating, blacklisted, restricted,
        lifecycle.stage, lifecycle.confidence, lifecycle.reason, manager_id, _now(), _now(),
    )
    product_rows = [(enterprise[0], code, started, "active", "合成历史持有") for code, started in product_started.items()]
    return enterprise, snapshots, product_rows, manager_id


def seed_database(enterprise_count: int = ENTERPRISE_COUNT) -> None:
    initialize_database()
    rng = random.Random(SEED)
    business_date = get_business_date()
    with connect() as connection:
        if connection.execute("SELECT COUNT(*) FROM enterprises").fetchone()[0]:
            return
        users = [
            ("RM-001", "linxiaoyu", _password("demo123"), "林晓宇", "rm", "华东一部", 1),
            ("RM-002", "zhouning", _password("demo123"), "周宁", "rm", "华东二部", 1),
            ("RM-003", "chenyu", _password("demo123"), "陈宇", "rm", "重点客户部", 1),
            ("ADMIN-001", "admin", _password("admin123"), "模型维护员", "admin", "数据智能部", 1),
        ]
        connection.executemany("INSERT INTO system_users VALUES (?, ?, ?, ?, ?, ?, ?)", users)
        connection.executemany("INSERT INTO products VALUES (?, ?, ?, ?, ?, 1, ?)",
            [(code, name, category, desc, credit, order) for order, (code, name, category, desc, credit) in enumerate(PRODUCTS, 1)])
        connection.executemany("INSERT INTO product_rules VALUES (?, ?, ?, ?, ?, ?, ?, ?)", _product_rules())
        connection.commit()
        enterprise_sql = "INSERT INTO enterprises VALUES (" + ",".join(["?"] * 26) + ")"
        columns = "enterprise_id,snapshot_month,company_age_months,lifecycle_stage,employee_count,registered_capital,monthly_revenue,revenue_growth_3m,revenue_growth_6m,customer_count,customer_growth,customer_concentration,supplier_count,receivables,receivables_growth,equipment_count,equipment_value,equipment_growth,equipment_purchase_amount,equipment_avg_age,new_equipment_ratio,used_equipment_ratio,equipment_utilization,repair_expense,fuel_expense,insurance_expense,equipment_sale_amount,inflow,outflow,avg_balance,engineering_income,equipment_payment,salary_outflow,tax_outflow,cross_bank_transfer,risk_rating,credit_utilization," + ",".join(PRODUCT_COLUMNS)
        snapshot_sql = f"INSERT INTO enterprise_monthly_snapshots ({columns}) VALUES (" + ",".join(["?"] * 49) + ")"
        buffers = {name: [] for name in ("enterprises", "snapshots", "products", "histories", "observations", "events")}
        actions = [code for code, _ in ACTIONS]
        for index in range(enterprise_count):
            enterprise, company_snapshots, products, manager_id = _build_enterprise(index, rng, business_date)
            buffers["enterprises"].append(enterprise)
            buffers["snapshots"].extend(company_snapshots)
            buffers["products"].extend(products)
            buffers["histories"].append((enterprise[0], manager_id, business_date.isoformat(), None, "初始化分配"))
            for observation_index in range(2):
                action = actions[(index + observation_index) % len(actions)]
                product_code = PRODUCT_CODES[(index * 3 + observation_index) % len(PRODUCT_CODES)]
                base = 0.08 + 0.08 * (enterprise[20] == "发展期") + 0.05 * (enterprise[20] == "成熟期")
                effect = {"none": 0, "phone_interview": .05, "onsite_diagnosis": .08, "product_briefing": .07,
                          "financing_plan": .13, "material_coaching": .16, "approval_support": .20}[action]
                outcome = _clamp(base + effect + rng.gauss(0, .12), 0, 1)
                buffers["observations"].append((enterprise[0], product_code, action, round(outcome, 4), int(outcome >= .72), business_date.isoformat()))
            if index % 4 == 0:
                buffers["events"].append((enterprise[0], business_date.isoformat(), "equipment_purchase", "设备采购显著增加", "近期设备采购付款较历史均值明显上升", round(max(0.2, enterprise[4] / 100), 3)))
            if index % 5 == 0:
                buffers["events"].append((enterprise[0], business_date.isoformat(), "receivables_pressure", "应收账款增长", "工程收入增长同时应收账款增速较高", round(max(0.2, enterprise[8] / 100), 3)))
            if len(buffers["enterprises"]) >= 250:
                connection.executemany(enterprise_sql, buffers["enterprises"])
                connection.executemany(snapshot_sql, buffers["snapshots"])
                connection.executemany("INSERT INTO enterprise_products VALUES (?, ?, ?, ?, ?)", buffers["products"])
                connection.executemany("INSERT INTO enterprise_manager_history(enterprise_id,manager_id,valid_from,valid_to,reason) VALUES (?, ?, ?, ?, ?)", buffers["histories"])
                connection.executemany("INSERT INTO uplift_observations(enterprise_id,product_code,action_code,outcome_value,converted,observed_at) VALUES (?, ?, ?, ?, ?, ?)", buffers["observations"])
                connection.executemany("INSERT INTO enterprise_events(enterprise_id,event_date,event_type,title,detail,strength) VALUES (?, ?, ?, ?, ?, ?)", buffers["events"])
                connection.commit()
                buffers = {name: [] for name in buffers}
        if buffers["enterprises"]:
            connection.executemany(enterprise_sql, buffers["enterprises"])
            connection.executemany(snapshot_sql, buffers["snapshots"])
            connection.executemany("INSERT INTO enterprise_products VALUES (?, ?, ?, ?, ?)", buffers["products"])
            connection.executemany(
                "INSERT INTO enterprise_manager_history(enterprise_id,manager_id,valid_from,valid_to,reason) VALUES (?, ?, ?, ?, ?)",
                buffers["histories"],
            )
            connection.executemany(
                "INSERT INTO uplift_observations(enterprise_id,product_code,action_code,outcome_value,converted,observed_at) VALUES (?, ?, ?, ?, ?, ?)",
                buffers["observations"],
            )
            connection.executemany(
                "INSERT INTO enterprise_events(enterprise_id,event_date,event_type,title,detail,strength) VALUES (?, ?, ?, ?, ?, ?)",
                buffers["events"],
            )
            connection.commit()
        summary = connection.execute("SELECT COUNT(*), MIN(snapshot_month), MAX(snapshot_month) FROM enterprise_monthly_snapshots").fetchone()
        connection.execute("INSERT INTO datasets VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("DS-20260819", "机械设备租赁企业月度旅程数据", "rental-2026.08.19", enterprise_count, summary[0], summary[1], summary[2], _now(), "已校验"))
        connection.execute("INSERT INTO runtime_logs(created_at,level,event,message,trace_id) VALUES (?, 'INFO', 'seed.completed', ?, 'seed-20260819')",
            (_now(), f"已生成 {enterprise_count} 家企业及 {summary[0]} 条月度快照"))
        connection.commit()
