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
    version: int | None = None


class EntryPayload(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)
    operator: str = ""
    request_key: str = ""
    remark: str | None = None


class ActionPayload(BaseModel):
    action: str
    operator: str = ""
    expected_version: int | None = None
    request_key: str = ""
    values: dict[str, Any] = Field(default_factory=dict)
    remark: str | None = None


class RelatedResult(BaseModel):
    module: str
    label: str
    id: int
    status: str
    summary: str = ""


class ReceiptResult(BaseModel):
    key: str
    action: str
    operator: str
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: str
