from __future__ import annotations

import io

from app.db import connect
from app.domain import PRIMARY_CUSTOMER_TYPES
from app.services.lifecycle import classify_lifecycle
from app.services.recommendation import generate_recommendations


def test_authentication_and_role_isolation(client, rm_headers, admin_headers):
    assert client.get("/api/rm/dashboard").status_code == 401
    assert client.get("/api/admin/overview", headers=rm_headers).status_code == 403
    assert client.get("/api/rm/dashboard", headers=admin_headers).status_code == 403


def test_seed_covers_enterprise_domain(client, admin_headers):
    response = client.get("/api/admin/overview", headers=admin_headers)
    assert response.status_code == 200
    payload = response.json()
    assert payload["counts"]["enterprises"] == 120
    assert payload["counts"]["enterprise_monthly_snapshots"] >= 120 * 12
    assert {row["name"] for row in payload["lifecycleDistribution"]} == {"初创期", "发展期", "成熟期", "衰退期"}
    with connect() as connection:
        assert connection.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 12
        assert connection.execute("SELECT COUNT(DISTINCT action_code) FROM uplift_observations").fetchone()[0] == 7


def test_lifecycle_algorithm_handles_growth_and_decline():
    growth = classify_lifecycle(age_months=40, equipment_yoy=35, turnover_yoy=28,
        receivables_growth=43, equipment_utilization=82, credit_utilization=78)
    decline = classify_lifecycle(age_months=120, equipment_yoy=-20, turnover_yoy=-18,
        receivables_growth=-10, equipment_utilization=42, credit_utilization=92)
    assert growth.stage == "发展期"
    assert decline.stage == "衰退期"
    assert abs(sum(growth.transition_probabilities.values()) - 1) < .001


def test_rm_can_create_enterprise_without_lifecycle_input(client, rm_headers):
    payload = {"name": "测试工程机械租赁有限公司", "establishedDate": "2024-01-01",
        "equipmentCount": 63, "equipmentYoy": 35, "monthlyTurnover": 320, "turnoverYoy": 28,
        "receivables": 850, "receivablesGrowth": 43, "avgDailyBalance": 96, "loanBalance": 500,
        "creditUtilization": 78, "primaryCustomerType": "建筑总承包企业",
        "initialBusinesses": [{"productCode": "P01", "note": "已开户"}]}
    response = client.post("/api/rm/enterprises", headers=rm_headers, json=payload)
    assert response.status_code == 201
    assert response.json()["lifecycleStage"] == "发展期"
    detail = client.get(f"/api/rm/enterprises/{response.json()['id']}", headers=rm_headers).json()
    assert detail["coldStart"] is True
    assert len(detail["recommendations"]) <= 3


def test_enterprise_validates_primary_customer_choice(client, rm_headers):
    payload = {"name": "无效企业", "establishedDate": "2024-01-01", "equipmentCount": 1,
        "equipmentYoy": 1, "monthlyTurnover": 1, "turnoverYoy": 1, "receivables": 1,
        "receivablesGrowth": 1, "avgDailyBalance": 1, "loanBalance": 1,
        "creditUtilization": 1, "primaryCustomerType": "手工输入类型", "initialBusinesses": []}
    assert client.post("/api/rm/enterprises", headers=rm_headers, json=payload).status_code == 422


def test_dataset_template_validate_and_upload(client, admin_headers):
    template = client.get("/api/admin/datasets/template", headers=admin_headers)
    assert template.status_code == 200
    files = {"file": ("template.csv", io.BytesIO(template.content), "text/csv")}
    validation = client.post("/api/admin/datasets/validate", headers=admin_headers, files=files)
    assert validation.status_code == 200
    assert validation.json()["rowCount"] == 1
    files = {"file": ("template.csv", io.BytesIO(template.content), "text/csv")}
    upload = client.post("/api/admin/datasets/upload", headers=admin_headers, files=files)
    assert upload.status_code == 201
    assert upload.json()["enterpriseCount"] == 1


def test_dataset_rejects_missing_columns(client, admin_headers):
    files = {"file": ("bad.csv", b"enterprise_id,name\nE1,bad\n", "text/csv")}
    response = client.post("/api/admin/datasets/validate", headers=admin_headers, files=files)
    assert response.status_code == 422
    assert "缺少必填字段" in response.json()["detail"]


def test_metadata_has_fixed_options(client, rm_headers):
    payload = client.get("/api/rm/metadata", headers=rm_headers).json()
    assert payload["primaryCustomerTypes"] == PRIMARY_CUSTOMER_TYPES
    assert len(payload["products"]) == 12
    assert len(payload["actions"]) == 6
    assert len(payload["outcomes"]) == 9


def test_admin_can_update_product_rule(client, admin_headers):
    products = client.get("/api/admin/products", headers=admin_headers).json()["items"]
    product = products[0]
    response = client.patch(f"/api/admin/products/{product['code']}/rule", headers=admin_headers, json={
        "minRiskRating": 1, "maxRiskRating": 4, "maxCreditUtilization": 90,
        "minAvgDailyBalance": 0, "blockedWhenBlacklisted": True,
        "blockedWhenRestricted": True, "allowRepeat": False})
    assert response.status_code == 200


def test_customer_manager_cannot_create_arbitrary_product(client, rm_headers):
    enterprise_id = "ENT-000001"
    response = client.post(f"/api/rm/enterprises/{enterprise_id}/businesses", headers=rm_headers,
        json={"productCode": "UNKNOWN", "note": "invalid"})
    assert response.status_code == 422


def test_feedback_survives_recommendation_refresh(client, rm_headers):
    payload = {"name": "反馈闭环测试企业", "establishedDate": "2023-01-01", "equipmentCount": 45,
        "equipmentYoy": 26, "monthlyTurnover": 260, "turnoverYoy": 23, "receivables": 520,
        "receivablesGrowth": 31, "avgDailyBalance": 80, "loanBalance": 260,
        "creditUtilization": 70, "primaryCustomerType": "建筑总承包企业", "initialBusinesses": []}
    created = client.post("/api/rm/enterprises", headers=rm_headers, json=payload).json()
    detail = client.get(f"/api/rm/enterprises/{created['id']}", headers=rm_headers).json()
    recommendation_id = detail["recommendations"][0]["id"]
    response = client.post(f"/api/rm/recommendations/{recommendation_id}/feedback", headers=rm_headers,
        json={"actionCode": "phone_interview", "outcomeCode": "interested", "note": "客户愿意继续沟通"})
    assert response.status_code == 201
    generate_recommendations([created["id"]])
    with connect() as connection:
        assert connection.execute("SELECT COUNT(*) FROM activity_feedback WHERE recommendation_id=?", (recommendation_id,)).fetchone()[0] == 1
