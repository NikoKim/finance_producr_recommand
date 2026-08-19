from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query

from ..auth import CurrentUser, current_user, require_role
from ..config import get_business_date
from ..db import connect
from ..domain import ACTIONS, OUTCOMES, PRIMARY_CUSTOMER_TYPES, PRODUCT_CODES, PRODUCT_COLUMNS
from ..schemas import EnterpriseBusinessInput, EnterpriseBusinessUpdate, EnterpriseCreate, FeedbackCreate, RecommendationUpdate
from ..services.lifecycle import classify_lifecycle, company_age_months
from ..services.recommendation import generate_recommendations

router = APIRouter(prefix="/api/rm", tags=["relationship-manager"])


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def rm_user(user: CurrentUser = Depends(current_user)) -> CurrentUser:
    return require_role(user, "rm")


def _owned_enterprise(connection, enterprise_id: str, manager_id: str):
    row = connection.execute("SELECT * FROM enterprises WHERE id=? AND manager_id=?", (enterprise_id, manager_id)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="企业不存在或不属于当前客户经理")
    return row


def _page(page: int, page_size: int, total: int) -> dict:
    return {"page": page, "pageSize": page_size, "total": total, "pageCount": (total + page_size - 1) // page_size}


@router.get("/metadata")
def metadata(_: CurrentUser = Depends(rm_user)) -> dict:
    with connect() as connection:
        products = [dict(row) for row in connection.execute("SELECT code,name,category,description FROM products WHERE is_active=1 ORDER BY display_order")]
    return {
        "primaryCustomerTypes": PRIMARY_CUSTOMER_TYPES,
        "products": products,
        "actions": [{"code": code, "name": name} for code, name in ACTIONS if code != "none"],
        "outcomes": [{"code": code, "name": name, "value": value} for code, name, value in OUTCOMES],
        "units": {"money": "万元", "ratio": "%", "equipment": "台"},
    }


@router.get("/dashboard")
def dashboard(user: CurrentUser = Depends(rm_user)) -> dict:
    with connect() as connection:
        enterprise_count = connection.execute("SELECT COUNT(*) FROM enterprises WHERE manager_id=?", (user.id,)).fetchone()[0]
        opportunity_count = connection.execute(
            "SELECT COUNT(*) FROM recommendations r JOIN enterprises e ON e.id=r.enterprise_id WHERE e.manager_id=? AND r.status NOT IN ('成功','已关闭')", (user.id,)).fetchone()[0]
        high_count = connection.execute(
            "SELECT COUNT(*) FROM recommendations r JOIN enterprises e ON e.id=r.enterprise_id WHERE e.manager_id=? AND r.rank=1 AND r.final_score>=.7", (user.id,)).fetchone()[0]
        stage_rows = connection.execute("SELECT lifecycle_stage,COUNT(*) count FROM enterprises WHERE manager_id=? GROUP BY lifecycle_stage", (user.id,)).fetchall()
        recent = connection.execute(
            """SELECT r.id,r.enterprise_id,e.name enterprise_name,e.lifecycle_stage,p.name product_name,
                      r.final_score,r.uplift_score,r.recommended_action,r.status,r.due_date
               FROM recommendations r JOIN enterprises e ON e.id=r.enterprise_id JOIN products p ON p.code=r.product_code
               WHERE e.manager_id=? ORDER BY r.final_score DESC,r.rank LIMIT 8""", (user.id,)).fetchall()
    return {"businessDate": get_business_date().isoformat(), "enterpriseCount": enterprise_count,
            "openOpportunityCount": opportunity_count, "highPotentialCount": high_count,
            "lifecycleDistribution": {row["lifecycle_stage"]: row["count"] for row in stage_rows},
            "topOpportunities": [dict(row) for row in recent]}


@router.get("/opportunities")
def opportunities(page: int = Query(1, ge=1), pageSize: int = Query(20, ge=1, le=100), q: str = "",
                  lifecycle: str = "", status: str = "", user: CurrentUser = Depends(rm_user)) -> dict:
    clauses, params = ["e.manager_id=?"], [user.id]
    if q:
        clauses.append("(e.name LIKE ? OR e.id LIKE ? OR p.name LIKE ?)")
        params.extend([f"%{q}%"] * 3)
    if lifecycle:
        clauses.append("e.lifecycle_stage=?")
        params.append(lifecycle)
    if status:
        clauses.append("r.status=?")
        params.append(status)
    where = " AND ".join(clauses)
    with connect() as connection:
        total = connection.execute(f"SELECT COUNT(*) FROM recommendations r JOIN enterprises e ON e.id=r.enterprise_id JOIN products p ON p.code=r.product_code WHERE {where}", params).fetchone()[0]
        rows = connection.execute(f"""SELECT r.*,e.name enterprise_name,e.lifecycle_stage,e.lifecycle_confidence,
            e.primary_customer_type,p.name product_name,p.category FROM recommendations r
            JOIN enterprises e ON e.id=r.enterprise_id JOIN products p ON p.code=r.product_code
            WHERE {where} ORDER BY r.final_score DESC,r.rank LIMIT ? OFFSET ?""", (*params, pageSize, (page - 1) * pageSize)).fetchall()
    items = []
    for row in rows:
        item = dict(row)
        item["reasons"] = json.loads(item.pop("reasons_json"))
        items.append(item)
    return {"items": items, "pagination": _page(page, pageSize, total)}


@router.post("/enterprises", status_code=201)
def create_enterprise(payload: EnterpriseCreate, user: CurrentUser = Depends(rm_user)) -> dict:
    business_date = get_business_date()
    if payload.establishedDate > business_date:
        raise HTTPException(status_code=422, detail="成立时间不能晚于当前业务日期")
    age_months = company_age_months(payload.establishedDate.isoformat(), business_date)
    employee_count = max(4, round(payload.equipmentCount * .55))
    equipment_value = payload.equipmentCount * 55
    equipment_utilization = min(92, max(35, 72 + payload.turnoverYoy * .2))
    lifecycle = classify_lifecycle(age_months=age_months, equipment_yoy=payload.equipmentYoy,
        turnover_yoy=payload.turnoverYoy, receivables_growth=payload.receivablesGrowth,
        equipment_utilization=equipment_utilization, credit_utilization=payload.creditUtilization)
    enterprise_id = f"ENT-{uuid.uuid4().hex[:10].upper()}"
    now = _now()
    with connect() as connection:
        connection.execute("INSERT INTO enterprises VALUES (" + ",".join("?" for _ in range(26)) + ")", (
            enterprise_id, payload.name, payload.establishedDate.isoformat(), payload.equipmentCount, payload.equipmentYoy,
            payload.monthlyTurnover, payload.turnoverYoy, payload.receivables, payload.receivablesGrowth,
            payload.avgDailyBalance, payload.loanBalance, payload.creditUtilization, payload.primaryCustomerType,
            employee_count, 500, equipment_value, equipment_utilization, 2, 0, 0, lifecycle.stage,
            lifecycle.confidence, lifecycle.reason, user.id, now, now))
        connection.execute("INSERT INTO enterprise_manager_history(enterprise_id,manager_id,valid_from,reason) VALUES (?, ?, ?, '客户经理新增')",
            (enterprise_id, user.id, business_date.isoformat()))
        held = {item.productCode for item in payload.initialBusinesses}
        product_flags = [int(code in held) for code in PRODUCT_CODES]
        snapshot_values = (enterprise_id, business_date.replace(day=1).isoformat(), age_months, lifecycle.stage,
            employee_count, 500, payload.monthlyTurnover, payload.turnoverYoy / 4, payload.turnoverYoy,
            max(1, int(payload.monthlyTurnover / 35)), payload.turnoverYoy, .45, 8, payload.receivables,
            payload.receivablesGrowth, payload.equipmentCount, equipment_value, payload.equipmentYoy,
            max(0, payload.monthlyTurnover * payload.equipmentYoy / 300), 3.5, .35, .4, equipment_utilization,
            equipment_value * .006, payload.monthlyTurnover * .05, equipment_value * .001, 0,
            payload.monthlyTurnover * 1.05, payload.monthlyTurnover * .9, payload.avgDailyBalance,
            payload.monthlyTurnover * .68, max(0, payload.monthlyTurnover * payload.equipmentYoy / 300),
            employee_count * .85, payload.monthlyTurnover * .05, payload.monthlyTurnover * .18, 2,
            payload.creditUtilization, *product_flags)
        connection.execute("INSERT INTO enterprise_monthly_snapshots (enterprise_id,snapshot_month,company_age_months,lifecycle_stage,employee_count,registered_capital,monthly_revenue,revenue_growth_3m,revenue_growth_6m,customer_count,customer_growth,customer_concentration,supplier_count,receivables,receivables_growth,equipment_count,equipment_value,equipment_growth,equipment_purchase_amount,equipment_avg_age,new_equipment_ratio,used_equipment_ratio,equipment_utilization,repair_expense,fuel_expense,insurance_expense,equipment_sale_amount,inflow,outflow,avg_balance,engineering_income,equipment_payment,salary_outflow,tax_outflow,cross_bank_transfer,risk_rating,credit_utilization," + ",".join(PRODUCT_COLUMNS) + ") VALUES (" + ",".join("?" for _ in range(49)) + ")", snapshot_values)
        for item in payload.initialBusinesses:
            connection.execute("INSERT INTO enterprise_products VALUES (?, ?, ?, 'active', ?)",
                (enterprise_id, item.productCode, item.startedAt or business_date.isoformat(), item.note))
        connection.commit()
    generate_recommendations([enterprise_id])
    return {"id": enterprise_id, "lifecycleStage": lifecycle.stage, "lifecycleConfidence": lifecycle.confidence,
            "lifecycleReason": lifecycle.reason, "coldStart": True}


@router.get("/enterprises/{enterprise_id}")
def enterprise_detail(enterprise_id: str, user: CurrentUser = Depends(rm_user)) -> dict:
    with connect() as connection:
        enterprise = _owned_enterprise(connection, enterprise_id, user.id)
        snapshots = [dict(row) for row in connection.execute("SELECT * FROM enterprise_monthly_snapshots WHERE enterprise_id=? ORDER BY snapshot_month DESC LIMIT 24", (enterprise_id,))]
        products = [dict(row) for row in connection.execute("SELECT ep.*,p.name,p.category FROM enterprise_products ep JOIN products p ON p.code=ep.product_code WHERE ep.enterprise_id=? ORDER BY ep.started_at DESC", (enterprise_id,))]
        recommendations = []
        for row in connection.execute("SELECT r.*,p.name product_name,p.category FROM recommendations r JOIN products p ON p.code=r.product_code WHERE r.enterprise_id=? ORDER BY r.rank", (enterprise_id,)):
            item = dict(row)
            item["reasons"] = json.loads(item.pop("reasons_json"))
            recommendations.append(item)
        events = [dict(row) for row in connection.execute("SELECT * FROM enterprise_events WHERE enterprise_id=? ORDER BY event_date DESC LIMIT 20", (enterprise_id,))]
        feedback = [dict(row) for row in connection.execute("SELECT f.*,p.name product_name FROM activity_feedback f JOIN recommendations r ON r.id=f.recommendation_id JOIN products p ON p.code=r.product_code WHERE r.enterprise_id=? ORDER BY f.created_at DESC", (enterprise_id,))]
    latest = snapshots[0]
    lifecycle = classify_lifecycle(age_months=latest["company_age_months"], equipment_yoy=enterprise["equipment_yoy"],
        turnover_yoy=enterprise["turnover_yoy"], receivables_growth=enterprise["receivables_growth"],
        equipment_utilization=enterprise["equipment_utilization"], credit_utilization=enterprise["credit_utilization"])
    held_nodes = [{"code": item["product_code"], "name": item["name"], "category": item["category"],
                   "startedAt": item["started_at"], "state": "已办理"} for item in products if item["status"] == "active"]
    recommendation_nodes = [{"code": item["product_code"], "name": item["product_name"], "category": item["category"],
                             "rank": item["rank"], "state": "建议跟进"} for item in recommendations]
    origin_node = {"code": "START", "name": "企业起点", "category": "起点", "state": "当前"}
    graph_nodes = {origin_node["code"]: origin_node}
    graph_nodes.update({node["code"]: node for node in held_nodes})
    for node in recommendation_nodes:
        graph_nodes.setdefault(node["code"], node)
    source_nodes = [origin_node, *held_nodes]
    graph_edges = [{"from": source["code"], "to": target["code"], "count": 1} for source in source_nodes for target in recommendation_nodes if source["code"] != target["code"]]
    return {"enterprise": dict(enterprise), "snapshots": snapshots, "products": products,
            "recommendations": recommendations, "events": events, "feedback": feedback,
            "lifecycleTransitionProbabilities": lifecycle.transition_probabilities, "coldStart": len(snapshots) < 6,
            "businessGraph": {"nodes": list(graph_nodes.values()), "edges": graph_edges}}


@router.post("/enterprises/{enterprise_id}/businesses", status_code=201)
def add_business(enterprise_id: str, payload: EnterpriseBusinessInput, user: CurrentUser = Depends(rm_user)) -> dict:
    with connect() as connection:
        _owned_enterprise(connection, enterprise_id, user.id)
        product = connection.execute("SELECT * FROM products WHERE code=? AND is_active=1", (payload.productCode,)).fetchone()
        if not product:
            raise HTTPException(status_code=422, detail="业务不在可用产品目录中")
        if connection.execute("SELECT 1 FROM enterprise_products WHERE enterprise_id=? AND product_code=?", (enterprise_id, payload.productCode)).fetchone():
            raise HTTPException(status_code=409, detail="企业已存在该业务")
        started = payload.startedAt or get_business_date().isoformat()
        connection.execute("INSERT INTO enterprise_products VALUES (?, ?, ?, 'active', ?)", (enterprise_id, payload.productCode, started, payload.note))
        index = PRODUCT_CODES.index(payload.productCode) + 1
        connection.execute(f"UPDATE enterprise_monthly_snapshots SET product_{index:02d}=1 WHERE id=(SELECT id FROM enterprise_monthly_snapshots WHERE enterprise_id=? ORDER BY snapshot_month DESC LIMIT 1)", (enterprise_id,))
        connection.commit()
    generate_recommendations([enterprise_id])
    return {"enterpriseId": enterprise_id, "productCode": payload.productCode, "status": "active"}


@router.patch("/enterprises/{enterprise_id}/businesses/{product_code}")
def update_business(enterprise_id: str, product_code: str, payload: EnterpriseBusinessUpdate, user: CurrentUser = Depends(rm_user)) -> dict:
    with connect() as connection:
        _owned_enterprise(connection, enterprise_id, user.id)
        result = connection.execute("UPDATE enterprise_products SET status=?,note=? WHERE enterprise_id=? AND product_code=?",
            (payload.status, payload.note, enterprise_id, product_code))
        if not result.rowcount:
            raise HTTPException(status_code=404, detail="企业业务不存在")
        connection.commit()
    return {"enterpriseId": enterprise_id, "productCode": product_code, "status": payload.status}


@router.post("/recommendations/{recommendation_id}/feedback", status_code=201)
def create_feedback(recommendation_id: str, payload: FeedbackCreate, user: CurrentUser = Depends(rm_user)) -> dict:
    from ..domain import OUTCOME_VALUES
    value = OUTCOME_VALUES[payload.outcomeCode]
    with connect() as connection:
        row = connection.execute("SELECT r.*,e.manager_id FROM recommendations r JOIN enterprises e ON e.id=r.enterprise_id WHERE r.id=?", (recommendation_id,)).fetchone()
        if not row or row["manager_id"] != user.id:
            raise HTTPException(status_code=404, detail="推荐不存在或不属于当前客户经理")
        connection.execute("INSERT INTO activity_feedback(recommendation_id,manager_id,action_code,outcome_code,outcome_value,note,next_action_at,created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (recommendation_id, user.id, payload.actionCode, payload.outcomeCode, value, payload.note,
             payload.nextActionAt.isoformat() if payload.nextActionAt else None, _now()))
        connection.execute("INSERT INTO uplift_observations(enterprise_id,product_code,action_code,outcome_value,converted,observed_at) VALUES (?, ?, ?, ?, ?, ?)",
            (row["enterprise_id"], row["product_code"], payload.actionCode, value, int(value >= .78), get_business_date().isoformat()))
        status = "成功" if payload.outcomeCode == "completed" else ("已关闭" if payload.outcomeCode == "rejected" else "已联系")
        connection.execute("UPDATE recommendations SET status=?,updated_at=? WHERE id=?", (status, _now(), recommendation_id))
        connection.commit()
    return {"recommendationId": recommendation_id, "outcomeValue": value, "status": status}


@router.patch("/recommendations/{recommendation_id}")
def update_recommendation(recommendation_id: str, payload: RecommendationUpdate, user: CurrentUser = Depends(rm_user)) -> dict:
    with connect() as connection:
        row = connection.execute("SELECT e.manager_id FROM recommendations r JOIN enterprises e ON e.id=r.enterprise_id WHERE r.id=?", (recommendation_id,)).fetchone()
        if not row or row["manager_id"] != user.id:
            raise HTTPException(status_code=404, detail="推荐不存在")
        connection.execute("UPDATE recommendations SET status=?,updated_at=? WHERE id=?", (payload.status, _now(), recommendation_id))
        connection.commit()
    return {"id": recommendation_id, "status": payload.status}


@router.get("/feedback")
def feedback_list(page: int = Query(1, ge=1), pageSize: int = Query(20, ge=1, le=100), user: CurrentUser = Depends(rm_user)) -> dict:
    with connect() as connection:
        total = connection.execute("SELECT COUNT(*) FROM activity_feedback WHERE manager_id=?", (user.id,)).fetchone()[0]
        rows = connection.execute("""SELECT f.*,e.name enterprise_name,p.name product_name FROM activity_feedback f
            JOIN recommendations r ON r.id=f.recommendation_id JOIN enterprises e ON e.id=r.enterprise_id
            JOIN products p ON p.code=r.product_code WHERE f.manager_id=? ORDER BY f.created_at DESC LIMIT ? OFFSET ?""",
            (user.id, pageSize, (page - 1) * pageSize)).fetchall()
    return {"items": [dict(row) for row in rows], "pagination": _page(page, pageSize, total)}
