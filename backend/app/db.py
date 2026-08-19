from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .config import get_database_path

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS system_users (
    id TEXT PRIMARY KEY, username TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
    display_name TEXT NOT NULL, role TEXT NOT NULL CHECK (role IN ('rm', 'admin')),
    team TEXT, is_active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS auth_sessions (
    token TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES system_users(id) ON DELETE CASCADE,
    expires_at TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS products (
    code TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE, category TEXT NOT NULL,
    description TEXT NOT NULL, is_credit INTEGER NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1, display_order INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS product_rules (
    product_code TEXT PRIMARY KEY REFERENCES products(code) ON DELETE CASCADE,
    min_risk_rating INTEGER NOT NULL DEFAULT 1, max_risk_rating INTEGER NOT NULL DEFAULT 5,
    max_credit_utilization REAL NOT NULL DEFAULT 100, min_avg_daily_balance REAL NOT NULL DEFAULT 0,
    blocked_when_blacklisted INTEGER NOT NULL DEFAULT 1,
    blocked_when_restricted INTEGER NOT NULL DEFAULT 1, allow_repeat INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS enterprises (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, established_date TEXT NOT NULL,
    equipment_count INTEGER NOT NULL CHECK (equipment_count >= 0), equipment_yoy REAL NOT NULL,
    monthly_turnover REAL NOT NULL CHECK (monthly_turnover >= 0), turnover_yoy REAL NOT NULL,
    receivables REAL NOT NULL CHECK (receivables >= 0), receivables_growth REAL NOT NULL,
    avg_daily_balance REAL NOT NULL CHECK (avg_daily_balance >= 0),
    loan_balance REAL NOT NULL CHECK (loan_balance >= 0),
    credit_utilization REAL NOT NULL CHECK (credit_utilization BETWEEN 0 AND 100),
    primary_customer_type TEXT NOT NULL, employee_count INTEGER NOT NULL DEFAULT 1,
    registered_capital REAL NOT NULL DEFAULT 0, equipment_value REAL NOT NULL DEFAULT 0,
    equipment_utilization REAL NOT NULL DEFAULT 0, risk_rating INTEGER NOT NULL DEFAULT 2,
    is_blacklisted INTEGER NOT NULL DEFAULT 0, restricted_industry INTEGER NOT NULL DEFAULT 0,
    lifecycle_stage TEXT NOT NULL, lifecycle_confidence REAL NOT NULL,
    lifecycle_reason TEXT NOT NULL, manager_id TEXT REFERENCES system_users(id),
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_enterprises_manager ON enterprises(manager_id);
CREATE INDEX IF NOT EXISTS ix_enterprises_lifecycle ON enterprises(lifecycle_stage);
CREATE TABLE IF NOT EXISTS enterprise_manager_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    enterprise_id TEXT NOT NULL REFERENCES enterprises(id) ON DELETE CASCADE,
    manager_id TEXT NOT NULL REFERENCES system_users(id), valid_from TEXT NOT NULL,
    valid_to TEXT, reason TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS enterprise_monthly_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    enterprise_id TEXT NOT NULL REFERENCES enterprises(id) ON DELETE CASCADE,
    snapshot_month TEXT NOT NULL, company_age_months INTEGER NOT NULL,
    lifecycle_stage TEXT NOT NULL, employee_count INTEGER NOT NULL,
    registered_capital REAL NOT NULL, monthly_revenue REAL NOT NULL,
    revenue_growth_3m REAL NOT NULL, revenue_growth_6m REAL NOT NULL,
    customer_count INTEGER NOT NULL, customer_growth REAL NOT NULL,
    customer_concentration REAL NOT NULL, supplier_count INTEGER NOT NULL,
    receivables REAL NOT NULL, receivables_growth REAL NOT NULL,
    equipment_count INTEGER NOT NULL, equipment_value REAL NOT NULL,
    equipment_growth REAL NOT NULL, equipment_purchase_amount REAL NOT NULL,
    equipment_avg_age REAL NOT NULL, new_equipment_ratio REAL NOT NULL,
    used_equipment_ratio REAL NOT NULL, equipment_utilization REAL NOT NULL,
    repair_expense REAL NOT NULL, fuel_expense REAL NOT NULL,
    insurance_expense REAL NOT NULL, equipment_sale_amount REAL NOT NULL,
    inflow REAL NOT NULL, outflow REAL NOT NULL, avg_balance REAL NOT NULL,
    engineering_income REAL NOT NULL, equipment_payment REAL NOT NULL,
    salary_outflow REAL NOT NULL, tax_outflow REAL NOT NULL,
    cross_bank_transfer REAL NOT NULL, risk_rating INTEGER NOT NULL,
    credit_utilization REAL NOT NULL,
    product_01 INTEGER NOT NULL DEFAULT 0, product_02 INTEGER NOT NULL DEFAULT 0,
    product_03 INTEGER NOT NULL DEFAULT 0, product_04 INTEGER NOT NULL DEFAULT 0,
    product_05 INTEGER NOT NULL DEFAULT 0, product_06 INTEGER NOT NULL DEFAULT 0,
    product_07 INTEGER NOT NULL DEFAULT 0, product_08 INTEGER NOT NULL DEFAULT 0,
    product_09 INTEGER NOT NULL DEFAULT 0, product_10 INTEGER NOT NULL DEFAULT 0,
    product_11 INTEGER NOT NULL DEFAULT 0, product_12 INTEGER NOT NULL DEFAULT 0,
    UNIQUE(enterprise_id, snapshot_month)
);
CREATE INDEX IF NOT EXISTS ix_snapshots_enterprise_month
ON enterprise_monthly_snapshots(enterprise_id, snapshot_month);
CREATE TABLE IF NOT EXISTS enterprise_products (
    enterprise_id TEXT NOT NULL REFERENCES enterprises(id) ON DELETE CASCADE,
    product_code TEXT NOT NULL REFERENCES products(code), started_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active', note TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (enterprise_id, product_code)
);
CREATE TABLE IF NOT EXISTS enterprise_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    enterprise_id TEXT NOT NULL REFERENCES enterprises(id) ON DELETE CASCADE,
    event_date TEXT NOT NULL, event_type TEXT NOT NULL, title TEXT NOT NULL,
    detail TEXT NOT NULL, strength REAL NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_events_enterprise_date
ON enterprise_events(enterprise_id, event_date DESC);
CREATE TABLE IF NOT EXISTS recommendations (
    id TEXT PRIMARY KEY, enterprise_id TEXT NOT NULL REFERENCES enterprises(id) ON DELETE CASCADE,
    product_code TEXT NOT NULL REFERENCES products(code), rank INTEGER NOT NULL,
    final_score REAL NOT NULL, brec_score REAL NOT NULL, cohort_score REAL NOT NULL,
    trigger_score REAL NOT NULL, business_score REAL NOT NULL, uplift_score REAL NOT NULL,
    baseline_value REAL NOT NULL, expected_feedback_value REAL NOT NULL,
    recommended_action TEXT NOT NULL, reasons_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT '待跟进', due_date TEXT, model_version TEXT NOT NULL,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
    UNIQUE(enterprise_id, product_code)
);
CREATE INDEX IF NOT EXISTS ix_recommendations_enterprise_rank
ON recommendations(enterprise_id, rank);
CREATE TABLE IF NOT EXISTS activity_feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    recommendation_id TEXT NOT NULL REFERENCES recommendations(id) ON DELETE CASCADE,
    manager_id TEXT NOT NULL REFERENCES system_users(id), action_code TEXT NOT NULL,
    outcome_code TEXT NOT NULL, outcome_value REAL NOT NULL, note TEXT NOT NULL DEFAULT '',
    next_action_at TEXT, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS uplift_observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    enterprise_id TEXT NOT NULL REFERENCES enterprises(id) ON DELETE CASCADE,
    product_code TEXT NOT NULL REFERENCES products(code), action_code TEXT NOT NULL,
    outcome_value REAL NOT NULL, converted INTEGER NOT NULL, observed_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS datasets (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, version TEXT NOT NULL UNIQUE,
    enterprise_count INTEGER NOT NULL, snapshot_count INTEGER NOT NULL,
    started_month TEXT NOT NULL, ended_month TEXT NOT NULL, created_at TEXT NOT NULL,
    status TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS models (
    id TEXT PRIMARY KEY, version TEXT NOT NULL UNIQUE, model_type TEXT NOT NULL,
    status TEXT NOT NULL, created_at TEXT NOT NULL, artifact_path TEXT,
    metrics_json TEXT NOT NULL, config_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS training_jobs (
    id TEXT PRIMARY KEY, model_type TEXT NOT NULL, status TEXT NOT NULL,
    progress INTEGER NOT NULL, progress_stage TEXT NOT NULL, started_at TEXT NOT NULL,
    completed_at TEXT, error_message TEXT
);
CREATE TABLE IF NOT EXISTS runtime_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL, level TEXT NOT NULL,
    event TEXT NOT NULL, message TEXT NOT NULL, trace_id TEXT NOT NULL
);
"""


def connect(path: Path | None = None) -> sqlite3.Connection:
    connection = sqlite3.connect(path or get_database_path(), timeout=60, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    return connection


@contextmanager
def transaction(path: Path | None = None):
    connection = connect(path)
    try:
        connection.execute("BEGIN")
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize_database(path: Path | None = None) -> None:
    with connect(path) as connection:
        connection.executescript(SCHEMA)
        connection.commit()
