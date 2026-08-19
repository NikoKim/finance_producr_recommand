from __future__ import annotations

import csv
import hashlib
import io
import uuid
from datetime import date, datetime, timezone

from ..config import get_database_path
from ..db import connect
from ..domain import PRIMARY_CUSTOMER_TYPES, PRODUCT_CODES, PRODUCT_COLUMNS, UPLOAD_OPTIONAL_COLUMNS, UPLOAD_REQUIRED_COLUMNS
from .lifecycle import classify_lifecycle, company_age_months


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def parse_csv(content: bytes) -> tuple[list[dict], dict]:
    if not content:
        raise ValueError("文件为空")
    if len(content) > 200 * 1024 * 1024:
        raise ValueError("文件不能超过200MB")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("CSV 必须使用 UTF-8 编码") from exc
    reader = csv.reader(io.StringIO(text))
    try:
        headers = next(reader)
    except StopIteration as exc:
        raise ValueError("CSV 没有表头") from exc
    normalized = [header.strip() for header in headers]
    if len(set(normalized)) != len(normalized):
        raise ValueError("CSV 存在重复表头")
    missing = [column for column in UPLOAD_REQUIRED_COLUMNS if column not in normalized]
    if missing:
        raise ValueError(f"缺少必填字段：{', '.join(missing)}")
    unknown = [column for column in normalized if column not in UPLOAD_REQUIRED_COLUMNS + UPLOAD_OPTIONAL_COLUMNS + ["manager_id"]]
    rows, errors = [], []
    for line_number, values in enumerate(reader, 2):
        if not any(value.strip() for value in values):
            continue
        if len(values) != len(normalized):
            errors.append(f"第{line_number}行字段数与表头不一致")
            continue
        row = dict(zip(normalized, values, strict=True))
        try:
            row["snapshot_month"] = date.fromisoformat(row["snapshot_month"][:10]).replace(day=1).isoformat()
            row["established_date"] = date.fromisoformat(row["established_date"][:10]).isoformat()
            if row["primary_customer_type"] not in PRIMARY_CUSTOMER_TYPES:
                raise ValueError("主要客户类型不在固定选项中")
            for column in ("equipment_count", "employee_count", "risk_rating", *PRODUCT_COLUMNS):
                if column in row and row[column] != "":
                    row[column] = int(float(row[column]))
            for column in ("equipment_yoy", "monthly_turnover", "turnover_yoy", "receivables", "receivables_growth",
                           "avg_daily_balance", "loan_balance", "credit_utilization", "registered_capital",
                           "equipment_value", "equipment_utilization"):
                if column in row and row[column] != "":
                    row[column] = float(row[column])
            if not 0 <= row["credit_utilization"] <= 100:
                raise ValueError("授信使用率必须为0到100")
            if row["equipment_count"] < 0 or row["monthly_turnover"] < 0 or row["receivables"] < 0:
                raise ValueError("数量和金额不能为负数")
        except (ValueError, TypeError) as exc:
            errors.append(f"第{line_number}行：{exc}")
        rows.append(row)
        if len(errors) >= 20:
            break
    if errors:
        raise ValueError("；".join(errors))
    if not rows:
        raise ValueError("CSV 没有有效数据行")
    duplicate_keys = len({(row["enterprise_id"], row["snapshot_month"]) for row in rows}) != len(rows)
    if duplicate_keys:
        raise ValueError("同一企业同一快照月份只能出现一次")
    summary = {"rowCount": len(rows), "enterpriseCount": len({row["enterprise_id"] for row in rows}),
               "columns": normalized, "unknownColumns": unknown, "preview": rows[:5]}
    return rows, summary


def import_csv(content: bytes, filename: str) -> dict:
    rows, summary = parse_csv(content)
    training_dir = get_database_path().parent / "training"
    training_dir.mkdir(parents=True, exist_ok=True)
    fingerprint = hashlib.sha256(content).hexdigest()[:12]
    stored_path = training_dir / f"rental-enterprise-{fingerprint}.csv"
    stored_path.write_bytes(content)
    grouped: dict[str, list[dict]] = {}
    for row in rows:
        grouped.setdefault(row["enterprise_id"], []).append(row)
    snapshot_columns = "enterprise_id,snapshot_month,company_age_months,lifecycle_stage,employee_count,registered_capital,monthly_revenue,revenue_growth_3m,revenue_growth_6m,customer_count,customer_growth,customer_concentration,supplier_count,receivables,receivables_growth,equipment_count,equipment_value,equipment_growth,equipment_purchase_amount,equipment_avg_age,new_equipment_ratio,used_equipment_ratio,equipment_utilization,repair_expense,fuel_expense,insurance_expense,equipment_sale_amount,inflow,outflow,avg_balance,engineering_income,equipment_payment,salary_outflow,tax_outflow,cross_bank_transfer,risk_rating,credit_utilization," + ",".join(PRODUCT_COLUMNS)
    snapshot_sql = f"INSERT OR REPLACE INTO enterprise_monthly_snapshots({snapshot_columns}) VALUES (" + ",".join("?" for _ in range(49)) + ")"
    with connect() as connection:
        for enterprise_id, company_rows in grouped.items():
            company_rows.sort(key=lambda value: value["snapshot_month"])
            latest = company_rows[-1]
            age = company_age_months(latest["established_date"], date.fromisoformat(latest["snapshot_month"]))
            equipment_utilization = float(latest.get("equipment_utilization") or 65)
            lifecycle = classify_lifecycle(age_months=age, equipment_yoy=latest["equipment_yoy"],
                turnover_yoy=latest["turnover_yoy"], receivables_growth=latest["receivables_growth"],
                equipment_utilization=equipment_utilization, credit_utilization=latest["credit_utilization"])
            manager_id = latest.get("manager_id") or None
            if manager_id and not connection.execute("SELECT 1 FROM system_users WHERE id=? AND role='rm'", (manager_id,)).fetchone():
                raise ValueError(f"企业 {enterprise_id} 的 manager_id 不存在")
            enterprise_values = (enterprise_id, latest["enterprise_name"], latest["established_date"], latest["equipment_count"],
                latest["equipment_yoy"], latest["monthly_turnover"], latest["turnover_yoy"], latest["receivables"],
                latest["receivables_growth"], latest["avg_daily_balance"], latest["loan_balance"], latest["credit_utilization"],
                latest["primary_customer_type"], int(latest.get("employee_count") or max(4, latest["equipment_count"] * .5)),
                float(latest.get("registered_capital") or 500), float(latest.get("equipment_value") or latest["equipment_count"] * 55),
                equipment_utilization, int(latest.get("risk_rating") or 2), int(latest.get("is_blacklisted") or 0),
                int(latest.get("restricted_industry") or 0), lifecycle.stage, lifecycle.confidence, lifecycle.reason,
                manager_id, _now(), _now())
            connection.execute("INSERT OR REPLACE INTO enterprises VALUES (" + ",".join("?" for _ in range(26)) + ")", enterprise_values)
            for row in company_rows:
                row_date = date.fromisoformat(row["snapshot_month"])
                row_age = company_age_months(row["established_date"], row_date)
                util = float(row.get("equipment_utilization") or 65)
                stage = classify_lifecycle(age_months=row_age, equipment_yoy=row["equipment_yoy"], turnover_yoy=row["turnover_yoy"],
                    receivables_growth=row["receivables_growth"], equipment_utilization=util, credit_utilization=row["credit_utilization"])
                employee = int(row.get("employee_count") or max(4, row["equipment_count"] * .5))
                revenue = row["monthly_turnover"]
                equipment_value = float(row.get("equipment_value") or row["equipment_count"] * 55)
                values = (enterprise_id, row["snapshot_month"], row_age, stage.stage, employee,
                    float(row.get("registered_capital") or 500), revenue, row["turnover_yoy"] / 4, row["turnover_yoy"],
                    max(1, int(revenue / 35)), row["turnover_yoy"], .45, 8, row["receivables"], row["receivables_growth"],
                    row["equipment_count"], equipment_value, row["equipment_yoy"], max(0, revenue * row["equipment_yoy"] / 300),
                    3.5, .35, .40, util, equipment_value * .006, revenue * .05, equipment_value * .001,
                    0, revenue * 1.05, revenue * .9, row["avg_daily_balance"], revenue * .68,
                    max(0, revenue * row["equipment_yoy"] / 300), employee * .85, revenue * .05, revenue * .18,
                    int(row.get("risk_rating") or 2), row["credit_utilization"],
                    *[int(row.get(column) or 0) for column in PRODUCT_COLUMNS])
                connection.execute(snapshot_sql, values)
            connection.execute("DELETE FROM enterprise_products WHERE enterprise_id=?", (enterprise_id,))
            for index, column in enumerate(PRODUCT_COLUMNS):
                if int(latest.get(column) or 0):
                    connection.execute("INSERT INTO enterprise_products VALUES (?, ?, ?, 'active', '数据集导入')",
                        (enterprise_id, PRODUCT_CODES[index], latest["snapshot_month"]))
        version = f"upload-{datetime.now().strftime('%Y.%m.%d-%H%M%S')}"
        connection.execute("INSERT INTO datasets VALUES (?, ?, ?, ?, ?, ?, ?, ?, '已校验')",
            (f"DS-{uuid.uuid4().hex[:12]}", filename, version, summary["enterpriseCount"], summary["rowCount"],
             min(row["snapshot_month"] for row in rows), max(row["snapshot_month"] for row in rows), _now()))
        connection.execute("INSERT INTO runtime_logs(created_at,level,event,message,trace_id) VALUES (?, 'INFO', 'dataset.uploaded', ?, ?)",
            (_now(), f"上传 {filename}：{summary['enterpriseCount']} 家企业、{summary['rowCount']} 条快照", f"upload-{fingerprint}"))
        connection.commit()
    return {**summary, "version": version, "storedPath": str(stored_path)}
