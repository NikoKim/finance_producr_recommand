from __future__ import annotations

import json
import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from ..db import connect
from ..domain import ACTIONS_MAP, PRODUCT_CODES, PRODUCT_INDEX
from .brec import load_active_brec, predict_sequences
from .uplift import load_active_uplift, recommend_actions

STAGE_PRODUCT_PRIORS = {
    "初创期": {"P01": .95, "P02": .90, "P04": .65, "P03": .35},
    "发展期": {"P06": .90, "P05": .82, "P07": .78, "P03": .58, "P09": .52},
    "成熟期": {"P11": .88, "P12": .76, "P10": .72, "P09": .68, "P08": .62},
    "衰退期": {"P07": .72, "P08": .68, "P05": .48, "P11": .40},
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _cohort_rates(connection) -> dict[tuple[str, str, str], float]:
    totals = {(row["lifecycle_stage"], row["primary_customer_type"]): row["count"] for row in connection.execute(
        "SELECT lifecycle_stage,primary_customer_type,COUNT(*) count FROM enterprises GROUP BY lifecycle_stage,primary_customer_type")}
    rates = {}
    rows = connection.execute(
        """SELECT e.lifecycle_stage,e.primary_customer_type,ep.product_code,COUNT(*) count
           FROM enterprise_products ep JOIN enterprises e ON e.id=ep.enterprise_id
           WHERE ep.status='active' GROUP BY e.lifecycle_stage,e.primary_customer_type,ep.product_code""").fetchall()
    for row in rows:
        total = totals.get((row["lifecycle_stage"], row["primary_customer_type"]), 1)
        rates[(row["lifecycle_stage"], row["primary_customer_type"], row["product_code"])] = row["count"] / total
    return rates


def _trigger_score(enterprise, latest, product_code: str) -> tuple[float, str | None]:
    if product_code == "P06" and (enterprise["equipment_yoy"] >= 18 or latest["equipment_payment"] > enterprise["monthly_turnover"] * .12):
        return min(1, .58 + max(0, enterprise["equipment_yoy"]) / 100), "设备数量与采购付款近期明显增长"
    if product_code in ("P07", "P08") and enterprise["receivables_growth"] >= 18:
        return min(1, .55 + enterprise["receivables_growth"] / 120), "应收账款增速较高，回款周期形成资金占用"
    if product_code == "P05" and enterprise["credit_utilization"] >= 70:
        return min(1, enterprise["credit_utilization"] / 100), "经营扩张且现有授信使用率较高"
    if product_code == "P03" and enterprise["employee_count"] >= 35:
        return min(1, .45 + enterprise["employee_count"] / 300), "员工规模已适合集中工资代发"
    if product_code == "P09" and latest["supplier_count"] >= 12:
        return min(1, .45 + latest["supplier_count"] / 50), "供应商数量较多，采购结算存在票据需求"
    if product_code == "P10" and enterprise["primary_customer_type"] in ("建筑总承包企业", "房地产开发企业", "设备经销商/厂商"):
        return .68, "上下游关系适合供应链协同融资"
    if product_code == "P11" and enterprise["monthly_turnover"] >= 650:
        return min(1, .55 + enterprise["monthly_turnover"] / 6000), "账户流水规模较大，需要提升资金归集效率"
    if product_code == "P12" and enterprise["avg_daily_balance"] >= 100:
        return min(1, .55 + enterprise["avg_daily_balance"] / 1500), "账户存在可管理的稳定闲置资金"
    return .12, None


def _blocked(enterprise, product_code: str, held: set[str], rule) -> str | None:
    if product_code in held and not rule["allow_repeat"]:
        return "企业已持有该业务"
    if not rule["min_risk_rating"] <= enterprise["risk_rating"] <= rule["max_risk_rating"]:
        return "风险评级不满足产品准入要求"
    if enterprise["credit_utilization"] > rule["max_credit_utilization"]:
        return "授信使用率超过产品准入上限"
    if enterprise["avg_daily_balance"] < rule["min_avg_daily_balance"]:
        return "账户日均余额不足"
    if enterprise["is_blacklisted"] and rule["blocked_when_blacklisted"]:
        return "企业处于风险名单"
    if enterprise["restricted_industry"] and rule["blocked_when_restricted"]:
        return "行业限制规则拦截"
    return None


def generate_recommendations(enterprise_ids: list[str] | None = None) -> dict:
    with connect() as connection:
        where, params = "", ()
        if enterprise_ids:
            placeholders = ",".join("?" for _ in enterprise_ids)
            where, params = f"WHERE id IN ({placeholders})", tuple(enterprise_ids)
        enterprises = connection.execute(f"SELECT * FROM enterprises {where} ORDER BY id", params).fetchall()
        if not enterprises:
            return {"enterpriseCount": 0, "recommendationCount": 0}
        ids = [row["id"] for row in enterprises]
        placeholders = ",".join("?" for _ in ids)
        snapshot_rows = connection.execute(
            f"SELECT * FROM enterprise_monthly_snapshots WHERE enterprise_id IN ({placeholders}) ORDER BY enterprise_id,snapshot_month", ids).fetchall()
        held_rows = connection.execute(f"SELECT enterprise_id,product_code FROM enterprise_products WHERE status='active' AND enterprise_id IN ({placeholders})", ids).fetchall()
        rules = {row["product_code"]: row for row in connection.execute("SELECT * FROM product_rules")}
        cohort = _cohort_rates(connection)
    histories = defaultdict(list)
    for row in snapshot_rows:
        histories[row["enterprise_id"]].append(row)
    held = defaultdict(set)
    for row in held_rows:
        held[row["enterprise_id"]].add(row["product_code"])
    probabilities = predict_sequences([histories[row["id"]] for row in enterprises])
    _, brec_version = load_active_brec()
    _, uplift_version = load_active_uplift()
    model_version = f"{brec_version or 'cohort-only'} + {uplift_version or 'uplift-fallback'}"
    candidates = []
    blocked_count = 0
    for enterprise_index, enterprise in enumerate(enterprises):
        history = histories[enterprise["id"]]
        latest = history[-1]
        history_months = len(history)
        brec_weight = min(.9, max(0, (history_months - 2) / 12 * .9))
        for product_code in PRODUCT_CODES:
            rejection = _blocked(enterprise, product_code, held[enterprise["id"]], rules[product_code])
            if rejection:
                blocked_count += 1
                continue
            product_index = PRODUCT_INDEX[product_code]
            brec_score = float(probabilities[enterprise_index, product_index])
            cohort_score = cohort.get((enterprise["lifecycle_stage"], enterprise["primary_customer_type"], product_code), .04)
            model_score = brec_weight * brec_score + (1 - brec_weight) * cohort_score
            trigger_score, trigger_reason = _trigger_score(enterprise, latest, product_code)
            business_score = STAGE_PRODUCT_PRIORS.get(enterprise["lifecycle_stage"], {}).get(product_code, .18)
            preliminary = .65 * model_score + .22 * trigger_score + .13 * business_score
            candidates.append({"enterprise": enterprise, "productCode": product_code, "brec": brec_score,
                "cohort": cohort_score, "trigger": trigger_score, "business": business_score,
                "preliminary": preliminary, "triggerReason": trigger_reason, "historyMonths": history_months})
    grouped = defaultdict(list)
    for candidate in candidates:
        grouped[candidate["enterprise"]["id"]].append(candidate)
    shortlist = []
    for values in grouped.values():
        shortlist.extend(sorted(values, key=lambda value: value["preliminary"], reverse=True)[:6])
    actions = recommend_actions([(item["enterprise"], item["productCode"]) for item in shortlist])
    for item, action in zip(shortlist, actions, strict=True):
        item["action"] = action
        item["final"] = min(1, .86 * item["preliminary"] + .14 * max(0, action["uplift"]) * 3)
    final_groups = defaultdict(list)
    for item in shortlist:
        final_groups[item["enterprise"]["id"]].append(item)
    now = _now()
    rows = []
    for enterprise_id, values in final_groups.items():
        for rank, item in enumerate(sorted(values, key=lambda value: value["final"], reverse=True)[:3], 1):
            reasons = [item["enterprise"]["lifecycle_reason"]]
            if item["triggerReason"]:
                reasons.append(item["triggerReason"])
            if item["historyMonths"] < 6:
                reasons.append("历史不足6个月，结果主要参考同生命周期相似企业")
            else:
                reasons.append(f"已结合最近{min(12, item['historyMonths'])}个月经营及产品序列")
            action = item["action"]
            rows.append((f"REC-{uuid.uuid4().hex[:16]}", enterprise_id, item["productCode"], rank,
                round(item["final"], 4), round(item["brec"], 4), round(item["cohort"], 4),
                round(item["trigger"], 4), round(item["business"], 4), action["uplift"],
                action["baselineValue"], action["expectedValue"], ACTIONS_MAP[action["actionCode"]],
                json.dumps(reasons, ensure_ascii=False), "待跟进", (datetime.now().date() + timedelta(days=rank * 3)).isoformat(),
                model_version, now, now))
    with connect() as connection:
        connection.executemany(
            """INSERT INTO recommendations VALUES (""" + ",".join("?" for _ in range(19)) + """)
               ON CONFLICT(enterprise_id,product_code) DO UPDATE SET
                 rank=excluded.rank,final_score=excluded.final_score,brec_score=excluded.brec_score,
                 cohort_score=excluded.cohort_score,trigger_score=excluded.trigger_score,
                 business_score=excluded.business_score,uplift_score=excluded.uplift_score,
                 baseline_value=excluded.baseline_value,expected_feedback_value=excluded.expected_feedback_value,
                 recommended_action=excluded.recommended_action,reasons_json=excluded.reasons_json,
                 model_version=excluded.model_version,updated_at=excluded.updated_at""",
            rows,
        )
        if enterprise_ids:
            placeholders = ",".join("?" for _ in enterprise_ids)
            connection.execute(
                f"""DELETE FROM recommendations WHERE enterprise_id IN ({placeholders}) AND updated_at<>?
                    AND NOT EXISTS (SELECT 1 FROM activity_feedback f WHERE f.recommendation_id=recommendations.id)""",
                (*enterprise_ids, now),
            )
        else:
            connection.execute(
                """DELETE FROM recommendations WHERE updated_at<>?
                    AND NOT EXISTS (SELECT 1 FROM activity_feedback f WHERE f.recommendation_id=recommendations.id)""",
                (now,),
            )
        connection.execute("INSERT INTO runtime_logs(created_at,level,event,message,trace_id) VALUES (?, 'INFO', 'recommendations.generated', ?, ?)",
            (now, f"为 {len(final_groups)} 家企业生成 {len(rows)} 条推荐，规则过滤 {blocked_count} 个候选", f"rec-{uuid.uuid4().hex[:8]}"))
        connection.commit()
    return {"enterpriseCount": len(final_groups), "recommendationCount": len(rows), "blockedCount": blocked_count, "modelVersion": model_version}


def start_refresh_scheduler() -> None:
    return None


def stop_refresh_scheduler() -> None:
    return None
