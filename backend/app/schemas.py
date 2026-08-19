from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from .domain import ACTIONS_MAP, OUTCOME_VALUES, PRIMARY_CUSTOMER_TYPES, PRODUCT_CODES


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class EnterpriseBusinessInput(BaseModel):
    productCode: str
    startedAt: str | None = None
    note: str = Field(default="", max_length=500)

    @field_validator("productCode")
    @classmethod
    def known_product(cls, value: str) -> str:
        if value not in PRODUCT_CODES:
            raise ValueError("业务必须从12类产品目录中选择")
        return value


class EnterpriseCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    establishedDate: date
    equipmentCount: int = Field(ge=0, le=100000)
    equipmentYoy: float = Field(ge=-100, le=1000)
    monthlyTurnover: float = Field(ge=0, le=10_000_000)
    turnoverYoy: float = Field(ge=-100, le=1000)
    receivables: float = Field(ge=0, le=100_000_000)
    receivablesGrowth: float = Field(ge=-100, le=2000)
    avgDailyBalance: float = Field(ge=0, le=100_000_000)
    loanBalance: float = Field(ge=0, le=100_000_000)
    creditUtilization: float = Field(ge=0, le=100)
    primaryCustomerType: str
    initialBusinesses: list[EnterpriseBusinessInput] = Field(default_factory=list, max_length=12)

    @field_validator("primaryCustomerType")
    @classmethod
    def known_customer_type(cls, value: str) -> str:
        if value not in PRIMARY_CUSTOMER_TYPES:
            raise ValueError("请选择有效的主要客户类型")
        return value


class EnterpriseBusinessUpdate(BaseModel):
    status: Literal["active", "closed"]
    note: str = Field(default="", max_length=500)


class FeedbackCreate(BaseModel):
    actionCode: str
    outcomeCode: str
    note: str = Field(default="", max_length=1000)
    nextActionAt: date | None = None

    @field_validator("actionCode")
    @classmethod
    def known_action(cls, value: str) -> str:
        if value not in ACTIONS_MAP or value == "none":
            raise ValueError("请选择已完成的客户经营活动")
        return value

    @field_validator("outcomeCode")
    @classmethod
    def known_outcome(cls, value: str) -> str:
        if value not in OUTCOME_VALUES:
            raise ValueError("请选择有效的活动反馈")
        return value


class RecommendationUpdate(BaseModel):
    status: Literal["待跟进", "已联系", "需求确认", "方案沟通", "材料准备", "申请审批", "成功", "已关闭"]


class TransferCreate(BaseModel):
    enterpriseId: str
    managerId: str
    reason: str = Field(min_length=2, max_length=500)


class TrainingCreate(BaseModel):
    modelType: Literal["brec", "uplift", "all"] = "all"
    epochs: int = Field(default=5, ge=1, le=50)


class ProductRuleUpdate(BaseModel):
    minRiskRating: int = Field(ge=1, le=5)
    maxRiskRating: int = Field(ge=1, le=5)
    maxCreditUtilization: float = Field(ge=0, le=100)
    minAvgDailyBalance: float = Field(ge=0)
    blockedWhenBlacklisted: bool
    blockedWhenRestricted: bool
    allowRepeat: bool
