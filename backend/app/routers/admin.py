from __future__ import annotations

import csv
import io
import json
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response

from ..auth import CurrentUser, current_user, require_role
from ..db import connect
from ..domain import PRODUCT_COLUMNS, UPLOAD_OPTIONAL_COLUMNS, UPLOAD_REQUIRED_COLUMNS
from ..schemas import ProductRuleUpdate, TrainingCreate, TransferCreate
from ..services.importer import import_csv, parse_csv
from ..services.recommendation import generate_recommendations
from ..services.training import create_training_job, run_training

router = APIRouter(prefix="/api/admin", tags=["admin"])


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def admin_user(user: CurrentUser = Depends(current_user)) -> CurrentUser:
    return require_role(user, "admin")


def _pagination(page: int, page_size: int, total: int) -> dict:
    return {"page": page, "pageSize": page_size, "total": total, "pageCount": (total + page_size - 1) // page_size}


@router.get("/overview")
def overview(_: CurrentUser = Depends(admin_user)) -> dict:
    with connect() as connection:
        counts = {table: connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                  for table in ("enterprises", "enterprise_monthly_snapshots", "recommendations", "activity_feedback", "uplift_observations")}
        stages = [dict(row) for row in connection.execute("SELECT lifecycle_stage name,COUNT(*) value FROM enterprises GROUP BY lifecycle_stage")]
        latest_models = [dict(row) for row in connection.execute("SELECT model_type,version,status,created_at,metrics_json FROM models WHERE status='active'")]
    for model in latest_models:
        model["metrics"] = json.loads(model.pop("metrics_json"))
    return {"counts": counts, "lifecycleDistribution": stages, "activeModels": latest_models}


@router.get("/datasets")
def datasets(page: int = Query(1, ge=1), pageSize: int = Query(20, ge=1, le=100), _: CurrentUser = Depends(admin_user)) -> dict:
    with connect() as connection:
        total = connection.execute("SELECT COUNT(*) FROM datasets").fetchone()[0]
        rows = connection.execute("SELECT * FROM datasets ORDER BY created_at DESC LIMIT ? OFFSET ?", (pageSize, (page - 1) * pageSize)).fetchall()
    return {"items": [dict(row) for row in rows], "pagination": _pagination(page, pageSize, total)}


@router.get("/datasets/template")
def dataset_template(_: CurrentUser = Depends(admin_user)) -> Response:
    output = io.StringIO()
    columns = UPLOAD_REQUIRED_COLUMNS + UPLOAD_OPTIONAL_COLUMNS
    writer = csv.DictWriter(output, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    example = {column: "" for column in columns}
    example.update({"enterprise_id": "ENT-IMPORT-001", "enterprise_name": "示例工程机械租赁有限公司",
        "snapshot_month": "2026-08-01", "established_date": "2022-05-18", "equipment_count": 63,
        "equipment_yoy": 35, "monthly_turnover": 320, "turnover_yoy": 28, "receivables": 850,
        "receivables_growth": 43, "avg_daily_balance": 96, "loan_balance": 500,
        "credit_utilization": 78, "primary_customer_type": "建筑总承包企业", "employee_count": 42,
        "registered_capital": 1000, "equipment_value": 3600, "equipment_utilization": 82,
        "risk_rating": 2, "is_blacklisted": 0, "restricted_industry": 0, "product_01": 1, "product_02": 1, "product_04": 1})
    writer.writerow(example)
    return Response("\ufeff" + output.getvalue(), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=rental_enterprise_snapshot_template.csv"})


@router.post("/datasets/validate")
async def validate_dataset(file: UploadFile = File(...), _: CurrentUser = Depends(admin_user)) -> dict:
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=422, detail="仅支持 CSV 文件")
    try:
        _, summary = parse_csv(await file.read())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return summary


@router.post("/datasets/upload", status_code=201)
async def upload_dataset(file: UploadFile = File(...), _: CurrentUser = Depends(admin_user)) -> dict:
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=422, detail="仅支持 CSV 文件")
    try:
        return import_csv(await file.read(), file.filename)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/enterprises")
def enterprises(page: int = Query(1, ge=1), pageSize: int = Query(20, ge=1, le=100), q: str = "",
                lifecycle: str = "", assigned: str = "", _: CurrentUser = Depends(admin_user)) -> dict:
    clauses, params = ["1=1"], []
    if q:
        clauses.append("(e.name LIKE ? OR e.id LIKE ?)")
        params.extend([f"%{q}%", f"%{q}%"])
    if lifecycle:
        clauses.append("e.lifecycle_stage=?")
        params.append(lifecycle)
    if assigned == "yes":
        clauses.append("e.manager_id IS NOT NULL")
    if assigned == "no":
        clauses.append("e.manager_id IS NULL")
    where = " AND ".join(clauses)
    with connect() as connection:
        total = connection.execute(f"SELECT COUNT(*) FROM enterprises e WHERE {where}", params).fetchone()[0]
        rows = connection.execute(f"""SELECT e.*,u.display_name manager_name,
            (SELECT COUNT(*) FROM enterprise_monthly_snapshots s WHERE s.enterprise_id=e.id) history_months
            FROM enterprises e LEFT JOIN system_users u ON u.id=e.manager_id WHERE {where}
            ORDER BY e.updated_at DESC LIMIT ? OFFSET ?""", (*params, pageSize, (page - 1) * pageSize)).fetchall()
    return {"items": [dict(row) for row in rows], "pagination": _pagination(page, pageSize, total)}


@router.get("/managers")
def managers(_: CurrentUser = Depends(admin_user)) -> dict:
    with connect() as connection:
        rows = connection.execute("SELECT id,display_name,team FROM system_users WHERE role='rm' AND is_active=1 ORDER BY display_name").fetchall()
    return {"items": [dict(row) for row in rows]}


@router.post("/assignments/transfer")
def transfer(payload: TransferCreate, _: CurrentUser = Depends(admin_user)) -> dict:
    with connect() as connection:
        enterprise = connection.execute("SELECT * FROM enterprises WHERE id=?", (payload.enterpriseId,)).fetchone()
        manager = connection.execute("SELECT * FROM system_users WHERE id=? AND role='rm' AND is_active=1", (payload.managerId,)).fetchone()
        if not enterprise or not manager:
            raise HTTPException(status_code=404, detail="企业或客户经理不存在")
        connection.execute("UPDATE enterprise_manager_history SET valid_to=? WHERE enterprise_id=? AND valid_to IS NULL", (_now(), payload.enterpriseId))
        connection.execute("INSERT INTO enterprise_manager_history(enterprise_id,manager_id,valid_from,reason) VALUES (?, ?, ?, ?)",
            (payload.enterpriseId, payload.managerId, _now(), payload.reason))
        connection.execute("UPDATE enterprises SET manager_id=?,updated_at=? WHERE id=?", (payload.managerId, _now(), payload.enterpriseId))
        connection.commit()
    return {"enterpriseId": payload.enterpriseId, "managerId": payload.managerId, "managerName": manager["display_name"]}


@router.get("/products")
def products(_: CurrentUser = Depends(admin_user)) -> dict:
    with connect() as connection:
        rows = connection.execute("SELECT p.*,r.* FROM products p JOIN product_rules r ON r.product_code=p.code ORDER BY p.display_order").fetchall()
    return {"items": [dict(row) for row in rows]}


@router.patch("/products/{product_code}/rule")
def update_product_rule(product_code: str, payload: ProductRuleUpdate, _: CurrentUser = Depends(admin_user)) -> dict:
    if payload.minRiskRating > payload.maxRiskRating:
        raise HTTPException(status_code=422, detail="最低风险评级不能大于最高风险评级")
    with connect() as connection:
        result = connection.execute("""UPDATE product_rules SET min_risk_rating=?,max_risk_rating=?,max_credit_utilization=?,
            min_avg_daily_balance=?,blocked_when_blacklisted=?,blocked_when_restricted=?,allow_repeat=? WHERE product_code=?""",
            (payload.minRiskRating, payload.maxRiskRating, payload.maxCreditUtilization, payload.minAvgDailyBalance,
             int(payload.blockedWhenBlacklisted), int(payload.blockedWhenRestricted), int(payload.allowRepeat), product_code))
        if not result.rowcount:
            raise HTTPException(status_code=404, detail="产品不存在")
        connection.commit()
    return {"productCode": product_code, "updated": True}


@router.get("/product-flow")
def product_flow(_: CurrentUser = Depends(admin_user)) -> dict:
    with connect() as connection:
        products = [dict(row) for row in connection.execute("SELECT code,name,category,display_order FROM products ORDER BY display_order")]
        snapshots = connection.execute("SELECT enterprise_id,snapshot_month," + ",".join(PRODUCT_COLUMNS) + " FROM enterprise_monthly_snapshots ORDER BY enterprise_id,snapshot_month").fetchall()
    transitions = {}
    previous_by_enterprise = {}
    for row in snapshots:
        previous = previous_by_enterprise.get(row["enterprise_id"])
        before = [index for index, column in enumerate(PRODUCT_COLUMNS) if previous and previous[column]]
        added = [index for index, column in enumerate(PRODUCT_COLUMNS) if row[column] and not (previous and previous[column])]
        # The first observed business is a real START -> product edge, not a missing path.
        for source in before or [-1]:
            for target in added:
                key = ("START" if source < 0 else f"P{source + 1:02d}", f"P{target + 1:02d}")
                transitions[key] = transitions.get(key, 0) + 1
        previous_by_enterprise[row["enterprise_id"]] = row
    edges = [{"from": source, "to": target, "count": count} for (source, target), count in sorted(transitions.items(), key=lambda item: item[1], reverse=True)]
    origin = {"code": "START", "name": "企业起点", "category": "起点", "display_order": -1}
    return {"nodes": [origin, *products], "edges": edges}


@router.get("/training-jobs")
def training_jobs(page: int = Query(1, ge=1), pageSize: int = Query(20, ge=1, le=100), _: CurrentUser = Depends(admin_user)) -> dict:
    with connect() as connection:
        total = connection.execute("SELECT COUNT(*) FROM training_jobs").fetchone()[0]
        rows = connection.execute("SELECT * FROM training_jobs ORDER BY started_at DESC LIMIT ? OFFSET ?", (pageSize, (page - 1) * pageSize)).fetchall()
    return {"items": [dict(row) for row in rows], "pagination": _pagination(page, pageSize, total)}


@router.post("/training-jobs", status_code=202)
def start_training(payload: TrainingCreate, background_tasks: BackgroundTasks, _: CurrentUser = Depends(admin_user)) -> dict:
    job_id = create_training_job(payload.modelType, payload.epochs)
    background_tasks.add_task(run_training, job_id, payload.modelType, payload.epochs)
    return {"id": job_id, "status": "pending"}


@router.get("/models")
def models(page: int = Query(1, ge=1), pageSize: int = Query(20, ge=1, le=100), _: CurrentUser = Depends(admin_user)) -> dict:
    with connect() as connection:
        total = connection.execute("SELECT COUNT(*) FROM models").fetchone()[0]
        rows = connection.execute("SELECT * FROM models ORDER BY created_at DESC LIMIT ? OFFSET ?", (pageSize, (page - 1) * pageSize)).fetchall()
    items = []
    for row in rows:
        item = dict(row)
        item["metrics"] = json.loads(item.pop("metrics_json"))
        item["config"] = json.loads(item.pop("config_json"))
        items.append(item)
    return {"items": items, "pagination": _pagination(page, pageSize, total)}


def _model_detail(item: dict) -> dict:
    """Expose only persisted evaluation measurements; no synthetic evaluation curves."""
    metrics = item["metrics"]
    model_type = item["model_type"]
    explanations = {
        "precisionAt1": "排在首位的建议中，后来实际办理该业务的比例。数值越高，首推越可靠。",
        "precisionAt3": "每家企业前三个建议中，后来实际办理的比例。用于衡量名单质量。",
        "recallAt3": "实际发生的业务中，进入前三个建议的比例。数值越高，遗漏机会越少。",
        "ndcgAt3": "同时考虑命中与排序位置的前三名质量。命中越靠前，数值越高。",
        "coverage": "前三名建议覆盖的产品类别占比。用于避免建议长期集中在少数产品。",
        "validationLoss": "验证集误差。训练中应逐轮下降；用于选择保存的最佳轮次。",
        "rmse": "活动结果预测值与实际反馈值的平均偏差，越低越好。",
        "averagePolicyUplift": "相对暂不联系，系统挑选的经营活动带来的平均反馈提升。",
        "observationCount": "本次活动效果训练实际使用的历史观察记录数。",
        "controlCount": "未触达对照组数量，是估计活动增益的基线。",
    }
    curves = []
    if model_type == "brec":
        history = metrics.get("validationLossHistory", [])
        if history:
            curves.append({"key": "validationLoss", "title": "验证误差", "unit": "误差", "points": [
                {"label": f"第{index + 1}轮", "value": value} for index, value in enumerate(history)
            ]})
        ranking = [("Top 1", metrics.get("precisionAt1")), ("Top 3", metrics.get("precisionAt3")),
                   ("召回 Top 3", metrics.get("recallAt3")), ("排序质量 Top 3", metrics.get("ndcgAt3"))]
        curves.append({"key": "ranking", "title": "测试集推荐质量", "unit": "比例", "points": [
            {"label": label, "value": value} for label, value in ranking if isinstance(value, (int, float))
        ]})
    else:
        action_names = {"phone_interview": "电话沟通", "onsite_diagnosis": "上门了解", "product_briefing": "方案介绍",
                        "financing_plan": "方案测算", "material_coaching": "资料协助", "approval_support": "审批推进"}
        gains = metrics.get("treatmentUplifts", {})
        if gains:
            curves.append({"key": "actionUplift", "title": "各经营活动带来的反馈提升", "unit": "提升", "points": [
                {"label": action_names.get(code, code), "value": value} for code, value in gains.items()
            ]})
        elif any(isinstance(metrics.get(key), (int, float)) for key in ("averagePolicyUplift", "rmse")):
            # Older persisted versions may only contain summary measurements. Plot those real values
            # instead of fabricating a per-action curve, and label the chart accordingly.
            summary = [("平均额外提升", metrics.get("averagePolicyUplift")), ("反馈预测偏差", metrics.get("rmse"))]
            curves.append({"key": "effectSummary", "title": "联系效果指标摘要", "unit": "指标值", "points": [
                {"label": label, "value": value} for label, value in summary if isinstance(value, (int, float))
            ]})
    item["metricExplanations"] = {key: text for key, text in explanations.items() if key in metrics}
    item["curves"] = curves
    return item


@router.get("/models/{model_id}")
def model_detail(model_id: str, _: CurrentUser = Depends(admin_user)) -> dict:
    with connect() as connection:
        row = connection.execute("SELECT * FROM models WHERE id=?", (model_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="模型不存在")
    item = dict(row)
    item["metrics"] = json.loads(item.pop("metrics_json"))
    item["config"] = json.loads(item.pop("config_json"))
    return _model_detail(item)


@router.post("/models/{model_id}/activate")
def activate_model(model_id: str, _: CurrentUser = Depends(admin_user)) -> dict:
    with connect() as connection:
        model = connection.execute("SELECT * FROM models WHERE id=?", (model_id,)).fetchone()
        if not model:
            raise HTTPException(status_code=404, detail="模型不存在")
        if not model["artifact_path"] or not Path(model["artifact_path"]).exists():
            raise HTTPException(status_code=422, detail="模型文件不存在，不能启用")
        connection.execute("UPDATE models SET status='archived' WHERE model_type=? AND status='active'", (model["model_type"],))
        connection.execute("UPDATE models SET status='active' WHERE id=?", (model_id,))
        connection.execute("INSERT INTO runtime_logs(created_at,level,event,message,trace_id) VALUES (?, 'INFO', 'model.activated', ?, ?)",
            (_now(), f"已启用 {model['model_type']} 模型 {model['version']}", model_id))
        connection.commit()
    return {"id": model_id, "modelType": model["model_type"], "status": "active"}


@router.post("/recommendations/regenerate", status_code=202)
def regenerate(background_tasks: BackgroundTasks, _: CurrentUser = Depends(admin_user)) -> dict:
    background_tasks.add_task(generate_recommendations)
    return {"status": "running"}


@router.get("/logs")
def logs(page: int = Query(1, ge=1), pageSize: int = Query(50, ge=1, le=200), level: str = "", _: CurrentUser = Depends(admin_user)) -> dict:
    where, params = ("WHERE level=?", [level]) if level else ("", [])
    with connect() as connection:
        total = connection.execute(f"SELECT COUNT(*) FROM runtime_logs {where}", params).fetchone()[0]
        rows = connection.execute(f"SELECT * FROM runtime_logs {where} ORDER BY created_at DESC LIMIT ? OFFSET ?", (*params, pageSize, (page - 1) * pageSize)).fetchall()
    return {"items": [dict(row) for row in rows], "pagination": _pagination(page, pageSize, total)}
