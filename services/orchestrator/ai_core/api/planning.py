"""通用任务规划与成本 / 质量协商 API（内部）。"""

from __future__ import annotations

from typing import Any, Callable

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from ai_core.api.flywheel import tenant_id  # noqa: F401 - 复用租户依赖
from ai_core.planning.generic import (
    PlanningError,
    build_generic_plan,
    validate_generic_plan,
)
from ai_core.planning.negotiation import negotiate_plan_profile

router = APIRouter(prefix="/api/v1/internal/planning", tags=["planning"])


class _CamelModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="allow")


class GenericPlanRequest(_CamelModel):
    taskId: str = ""
    title: str = ""
    objective: str = ""
    kind: str = ""
    constraints: list[str] = Field(default_factory=list)
    artifacts: list[str] = Field(default_factory=list)


class NegotiateRequest(_CamelModel):
    qualityTier: str = ""
    profile: str = ""
    budgetCny: float | None = None
    baseCostCny: float = 0.2
    taskCount: int = 1


def _call(fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    try:
        return fn(*args, **kwargs)
    except PlanningError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc


@router.post("/generic", status_code=201)
def create_generic_plan(payload: GenericPlanRequest) -> dict[str, Any]:
    plan = _call(build_generic_plan, payload.model_dump())
    return {"plan": plan, "issues": validate_generic_plan(plan)}


@router.post("/negotiate")
def negotiate(payload: NegotiateRequest) -> dict[str, Any]:
    result = _call(
        negotiate_plan_profile,
        quality_tier=payload.qualityTier,
        requested_profile=payload.profile,
        budget_cny=payload.budgetCny,
        base_cost_cny=payload.baseCostCny,
        task_count=payload.taskCount,
    )
    return {"negotiation": result}
