"""通用接口契约；模块字段由领域服务持有，不再为每个模块复制一份模型类。"""
from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PageResult(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int = 1
    size: int = 20


class ActionResult(BaseModel):
    ok: bool
    message: str
    entry: dict[str, Any] | None = None


class EntryPayload(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)
    remark: str | None = None


class ActionPayload(BaseModel):
    action: str
    remark: str | None = None


class DispatchRetestPayload(BaseModel):
    gas_id: int
    indicator: str  # 瓦斯 | 一氧化碳


class ScheduleRetestPayload(BaseModel):
    order_ids: list[int]
    plan_id: int


class RetestReceiptPayload(BaseModel):
    plan_id: int
    readings: dict[str, str] = Field(default_factory=dict)
    conclusion: str | None = None
    problem: str | None = None
    operator: str | None = None
