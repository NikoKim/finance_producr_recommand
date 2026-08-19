from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class LifecycleResult:
    stage: str
    confidence: float
    reason: str
    transition_probabilities: dict[str, float]


def company_age_months(established_date: str, as_of: date) -> int:
    started = date.fromisoformat(established_date)
    return max(0, (as_of.year - started.year) * 12 + as_of.month - started.month)


def classify_lifecycle(
    *,
    age_months: int,
    equipment_yoy: float,
    turnover_yoy: float,
    receivables_growth: float,
    equipment_utilization: float,
    credit_utilization: float,
) -> LifecycleResult:
    growth = 0.45 * turnover_yoy + 0.35 * equipment_yoy + 0.20 * receivables_growth
    pressure = max(0.0, credit_utilization - 75) + max(0.0, 55 - equipment_utilization) * 0.7

    if turnover_yoy <= -12 or equipment_yoy <= -15 or (growth < -8 and pressure > 12):
        stage = "衰退期"
        strength = min(0.96, 0.68 + abs(min(growth, 0)) / 100 + pressure / 180)
        reason = "营收或设备规模收缩，且资金及设备利用压力上升"
    elif age_months < 24 and equipment_yoy < 28 and turnover_yoy < 30:
        stage = "初创期"
        strength = min(0.94, 0.72 + max(0, 24 - age_months) / 120)
        reason = "成立时间较短，经营与设备规模仍处于验证和积累阶段"
    elif growth >= 12 or equipment_yoy >= 20 or turnover_yoy >= 20:
        stage = "发展期"
        strength = min(0.96, 0.68 + max(growth, 12) / 180)
        reason = "设备、流水或应收持续增长，企业处于规模扩张阶段"
    else:
        stage = "成熟期"
        strength = min(0.94, 0.70 + min(age_months, 120) / 600 + equipment_utilization / 1000)
        reason = "经营规模和设备利用率稳定，增长波动处于成熟经营区间"

    probabilities = {name: 0.03 for name in ("初创期", "发展期", "成熟期", "衰退期")}
    probabilities[stage] = strength
    if stage == "初创期":
        probabilities["发展期"] = max(probabilities["发展期"], 1 - strength - 0.04)
    elif stage == "发展期":
        probabilities["成熟期"] = max(probabilities["成熟期"], 1 - strength - 0.04)
    elif stage == "成熟期":
        probabilities["衰退期"] = max(probabilities["衰退期"], 1 - strength - 0.04)
    else:
        probabilities["发展期"] = max(probabilities["发展期"], 1 - strength - 0.04)
    total = sum(probabilities.values())
    probabilities = {key: round(value / total, 4) for key, value in probabilities.items()}
    return LifecycleResult(stage, round(strength, 4), reason, probabilities)
