"""通用任务规划与成本 / 质量协商 API（内部）。"""

from __future__ import annotations

from typing import Any, Callable

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from ai_core.api.flywheel import tenant_id
from ai_core.planning.dynamic import build_dynamic_plan
from ai_core.planning.generic import (
    PlanningError,
    build_generic_plan,
    validate_generic_plan,
)
from ai_core.planning.negotiation import negotiate_plan_profile
from ai_core.planning.store import (
    GenericPlanStore,
    PlanStoreError,
    get_generic_plan_store,
)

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
    # 复杂任务允许模型动态拆解；失败自动回退确定性模板。
    dynamic: bool = False


class PlanStatusRequest(_CamelModel):
    status: str = ""
    note: str = ""


class NegotiateRequest(_CamelModel):
    qualityTier: str = ""
    profile: str = ""
    budgetCny: float | None = None
    baseCostCny: float = 0.2
    taskCount: int = 1


def _call(fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    try:
        return fn(*args, **kwargs)
    except (PlanningError, PlanStoreError) as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc


def _store() -> GenericPlanStore:
    # 依赖函数便于测试覆盖；默认走进程级单例。
    return get_generic_plan_store()


def _planner_client() -> Any:
    # 默认由动态规划器按需创建 DeepSeek 客户端；测试可覆盖为假模型。
    return None


@router.post("/generic", status_code=201)
def create_generic_plan(
    payload: GenericPlanRequest,
    tenant: str = Depends(tenant_id),
    store: GenericPlanStore = Depends(_store),
    client: Any = Depends(_planner_client),
) -> dict[str, Any]:
    if payload.dynamic:
        plan = _call(build_dynamic_plan, payload.model_dump(), client=client)
    else:
        plan = _call(build_generic_plan, payload.model_dump())
    issues = validate_generic_plan(plan)
    stored = _call(store.save, tenant, plan)
    return {"plan": stored, "issues": issues, "persisted": True}


@router.get("/generic")
def list_generic_plans(
    limit: int = Query(20, ge=1, le=200),
    tenant: str = Depends(tenant_id),
    store: GenericPlanStore = Depends(_store),
) -> dict[str, Any]:
    plans = store.list(tenant, limit=limit)
    return {
        "tenantId": tenant,
        "plans": [
            {
                "planId": item.get("planId"),
                "taskId": item.get("taskId"),
                "title": item.get("title"),
                "kind": item.get("kind"),
                "status": item.get("status"),
                "revision": item.get("revision"),
                "updatedAt": item.get("updatedAt"),
            }
            for item in plans
        ],
    }


@router.get("/generic/{plan_id}")
def get_generic_plan(
    plan_id: str,
    tenant: str = Depends(tenant_id),
    store: GenericPlanStore = Depends(_store),
) -> dict[str, Any]:
    plan = store.get(tenant, plan_id)
    if plan is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "PLAN_NOT_FOUND", "message": f"未知计划 {plan_id}"},
        )
    return {"plan": plan}


@router.post("/generic/{plan_id}/status")
def update_generic_plan_status(
    plan_id: str,
    payload: PlanStatusRequest,
    tenant: str = Depends(tenant_id),
    store: GenericPlanStore = Depends(_store),
) -> dict[str, Any]:
    plan = _call(
        store.update_status,
        tenant,
        plan_id,
        payload.status,
        note=payload.note,
    )
    return {"plan": plan}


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
