"""飞轮改进循环 API：计划、迭代、任务门禁与回滚。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Header, Query
from pydantic import BaseModel, ConfigDict, Field

from ai_core.flywheel.loop import get_flywheel_loop
from ai_core.flywheel.service import FlywheelError
from ai_core.api.flywheel import _call, tenant_id
from ai_core.planning.generic import PlanningError
from ai_core.planning.negotiation import negotiate_plan_profile

router = APIRouter(prefix="/api/v1/internal/flywheel/loop", tags=["flywheel-loop"])


class _CamelModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="allow")


class GoalSignal(_CamelModel):
    goalId: str
    title: str = ""
    score: float = 0
    target: float = 90
    gaps: list[str] = Field(default_factory=list)
    evidence: str = ""


class PlanRequest(_CamelModel):
    signals: list[GoalSignal]
    version: str = "v1"
    source: str = ""
    # 计划级成本 / 质量协商：留空时按质量档位取默认值。
    qualityTier: str = ""
    executionProfile: str = ""
    budgetCny: float | None = None
    baseCostCny: float = 0.2


class IterationRequest(_CamelModel):
    maxTasks: int = 3


class CompleteTaskRequest(_CamelModel):
    status: str = "DONE"
    metrics: dict[str, Any] = Field(default_factory=dict)
    evidence: list[str] = Field(default_factory=list)
    note: str = ""


class FinishIterationRequest(_CamelModel):
    reason: str = ""


@router.post("/plans", status_code=201)
def create_plan(
    payload: PlanRequest,
    tenant: str = Depends(tenant_id),
) -> dict[str, Any]:
    try:
        execution_policy = negotiate_plan_profile(
            quality_tier=payload.qualityTier,
            requested_profile=payload.executionProfile,
            budget_cny=payload.budgetCny,
            base_cost_cny=payload.baseCostCny,
            task_count=max(1, len(payload.signals)),
        )
    except PlanningError as exc:
        from fastapi import HTTPException

        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc
    plan = _call(
        get_flywheel_loop().create_plan,
        tenant,
        [item.model_dump() for item in payload.signals],
        version=payload.version,
        source=payload.source,
        execution_policy=execution_policy,
    )
    return {"tenantId": tenant, "plan": plan, "executionPolicy": execution_policy}


@router.get("/plans")
def list_plans(
    limit: int = Query(default=20, ge=1, le=100),
    tenant: str = Depends(tenant_id),
) -> dict[str, Any]:
    items = _call(get_flywheel_loop().list_plans, tenant, limit=limit)
    return {"tenantId": tenant, "count": len(items), "items": items}


@router.get("/status")
def loop_status(tenant: str = Depends(tenant_id)) -> dict[str, Any]:
    return _call(get_flywheel_loop().status, tenant)


@router.post("/iterations", status_code=201)
def start_iteration(
    payload: IterationRequest,
    tenant: str = Depends(tenant_id),
) -> dict[str, Any]:
    iteration = _call(
        get_flywheel_loop().start_iteration,
        tenant,
        max_tasks=payload.maxTasks,
    )
    return {"tenantId": tenant, "iteration": iteration}


@router.post("/tasks/{task_id}/complete")
def complete_task(
    task_id: str,
    payload: CompleteTaskRequest,
    tenant: str = Depends(tenant_id),
) -> dict[str, Any]:
    task = _call(
        get_flywheel_loop().complete_task,
        tenant,
        task_id,
        status=payload.status,
        metrics=payload.metrics,
        evidence=payload.evidence,
        note=payload.note,
    )
    return {"tenantId": tenant, "task": task}


@router.post("/iterations/finish")
def finish_iteration(
    payload: FinishIterationRequest,
    tenant: str = Depends(tenant_id),
) -> dict[str, Any]:
    iteration = _call(
        get_flywheel_loop().finish_iteration,
        tenant,
        reason=payload.reason,
    )
    return {"tenantId": tenant, "iteration": iteration}


@router.get("/ledger")
def loop_ledger(
    limit: int = Query(default=100, ge=1, le=500),
    tenant: str = Depends(tenant_id),
) -> dict[str, Any]:
    items = _call(get_flywheel_loop().list_events, tenant, limit=limit)
    return {"tenantId": tenant, "count": len(items), "items": items}
