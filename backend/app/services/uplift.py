from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np

from ..config import get_model_dir
from ..db import connect
from ..domain import ACTIONS, LIFECYCLE_STAGES, PRIMARY_CUSTOMER_TYPES, PRODUCT_CODES

TREATMENTS = [code for code, _ in ACTIONS if code != "none"]
FEATURES = [
    "equipment_count", "equipment_yoy", "monthly_turnover", "turnover_yoy", "receivables",
    "receivables_growth", "avg_daily_balance", "loan_balance", "credit_utilization",
    "equipment_utilization", "risk_rating", "stage_index", "customer_type_index", "product_index",
]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def feature_vector(enterprise, product_code: str) -> list[float]:
    return [
        enterprise["equipment_count"], enterprise["equipment_yoy"], enterprise["monthly_turnover"],
        enterprise["turnover_yoy"], enterprise["receivables"], enterprise["receivables_growth"],
        enterprise["avg_daily_balance"], enterprise["loan_balance"], enterprise["credit_utilization"],
        enterprise["equipment_utilization"], enterprise["risk_rating"],
        LIFECYCLE_STAGES.index(enterprise["lifecycle_stage"]),
        PRIMARY_CUSTOMER_TYPES.index(enterprise["primary_customer_type"]), PRODUCT_CODES.index(product_code),
    ]


def train_uplift(job_id: str | None = None) -> dict:
    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.metrics import mean_squared_error

    with connect() as connection:
        rows = connection.execute(
            """SELECT o.*, e.equipment_count,e.equipment_yoy,e.monthly_turnover,e.turnover_yoy,
                      e.receivables,e.receivables_growth,e.avg_daily_balance,e.loan_balance,
                      e.credit_utilization,e.equipment_utilization,e.risk_rating,e.lifecycle_stage,e.primary_customer_type
               FROM uplift_observations o JOIN enterprises e ON e.id=o.enterprise_id"""
        ).fetchall()
    matrix = np.array([feature_vector(row, row["product_code"]) for row in rows], dtype=float)
    outcomes = np.array([row["outcome_value"] for row in rows], dtype=float)
    actions = np.array([row["action_code"] for row in rows])
    control_indices = np.where(actions == "none")[0]
    if len(control_indices) < 100:
        raise RuntimeError("Uplift 对照组样本不足")
    control = HistGradientBoostingRegressor(max_iter=100, max_leaf_nodes=24, l2_regularization=.2, random_state=20260819)
    control.fit(matrix[control_indices], outcomes[control_indices])
    models = {"none": control}
    policy_gains = []
    treatment_uplifts = {}
    for treatment in TREATMENTS:
        indices = np.where(actions == treatment)[0]
        model = HistGradientBoostingRegressor(max_iter=100, max_leaf_nodes=24, l2_regularization=.2, random_state=20260819)
        model.fit(matrix[indices], outcomes[indices])
        models[treatment] = model
        gain = float(np.mean(model.predict(matrix[indices]) - control.predict(matrix[indices])))
        policy_gains.append(gain)
        treatment_uplifts[treatment] = round(gain, 4)
    predictions = np.zeros_like(outcomes)
    for action, model in models.items():
        indices = np.where(actions == action)[0]
        predictions[indices] = model.predict(matrix[indices])
    metrics = {
        "rmse": round(float(mean_squared_error(outcomes, predictions) ** .5), 4),
        "averagePolicyUplift": round(float(np.mean(policy_gains)), 4),
        "observationCount": len(rows), "treatmentCount": len(TREATMENTS), "controlCount": len(control_indices),
        "method": "multi-treatment T-learner", "treatmentUplifts": treatment_uplifts,
    }
    version = f"uplift-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    artifact = get_model_dir() / f"{version}.joblib"
    joblib.dump({"models": models, "features": FEATURES, "metrics": metrics}, artifact)
    with connect() as connection:
        connection.execute("UPDATE models SET status='archived' WHERE model_type='uplift' AND status='active'")
        connection.execute("INSERT INTO models VALUES (?, ?, 'uplift', 'active', ?, ?, ?, ?)",
            (f"MODEL-{uuid.uuid4().hex[:12]}", version, _now(), str(artifact), json.dumps(metrics, ensure_ascii=False),
             json.dumps({"control": "未触达", "treatments": TREATMENTS, "outcome": "反馈阶段价值0-1",
                         "trainingJobId": job_id}, ensure_ascii=False)))
        connection.commit()
    return {"version": version, "artifactPath": str(artifact), "metrics": metrics}


def load_active_uplift():
    with connect() as connection:
        row = connection.execute("SELECT * FROM models WHERE model_type='uplift' AND status='active' ORDER BY created_at DESC LIMIT 1").fetchone()
    if not row or not row["artifact_path"] or not Path(row["artifact_path"]).exists():
        return None, None
    return joblib.load(row["artifact_path"]), row["version"]


def recommend_actions(items: list[tuple[object, str]]) -> list[dict]:
    payload, _ = load_active_uplift()
    if not payload:
        return [{"actionCode": "financing_plan", "baselineValue": .12, "expectedValue": .25, "uplift": .13} for _ in items]
    matrix = np.array([feature_vector(enterprise, product_code) for enterprise, product_code in items], dtype=float)
    control = np.clip(payload["models"]["none"].predict(matrix), 0, 1)
    treatment_values = np.column_stack([np.clip(payload["models"][code].predict(matrix), 0, 1) for code in TREATMENTS])
    uplift = treatment_values - control[:, None]
    best = np.argmax(uplift, axis=1)
    results = []
    for index, treatment_index in enumerate(best):
        gain = float(uplift[index, treatment_index])
        if gain <= 0:
            results.append({"actionCode": "none", "baselineValue": round(float(control[index]), 4),
                            "expectedValue": round(float(control[index]), 4), "uplift": 0.0})
        else:
            results.append({"actionCode": TREATMENTS[treatment_index], "baselineValue": round(float(control[index]), 4),
                            "expectedValue": round(float(treatment_values[index, treatment_index]), 4), "uplift": round(gain, 4)})
    return results
