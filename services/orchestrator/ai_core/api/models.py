"""运行期模型覆盖 API（内部）。

默认所有任务使用 flash；用户主动要求 v4 时，通过该接口或 Architect
用户输入切换，带 TTL，到期自动回到默认。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from ai_core.adapters.model.override import (
    clear_override,
    set_override,
    status,
)

router = APIRouter(prefix="/api/v1/internal/models", tags=["models"])


class _CamelModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="allow")


class OverrideRequest(_CamelModel):
    model: str = ""
    ttlSeconds: int | None = Field(default=None, ge=60, le=86400)
    source: str = "api"


@router.get("/override")
def get_model_override() -> dict[str, Any]:
    return {"override": status()}


@router.post("/override")
def set_model_override(payload: OverrideRequest) -> dict[str, Any]:
    state = set_override(
        payload.model,
        source=payload.source or "api",
        ttl_seconds=payload.ttlSeconds,
    )
    return {"override": state}


@router.delete("/override")
def clear_model_override() -> dict[str, Any]:
    return {"override": clear_override(source="api")}
