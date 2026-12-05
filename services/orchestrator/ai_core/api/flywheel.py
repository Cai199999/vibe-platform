"""应用层飞轮 API：反馈、数据集、候选审批 / 灰度 / 回滚。"""

from __future__ import annotations

from typing import Any, Callable

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from ai_core.flywheel.service import FlywheelError, get_flywheel_service
from ai_core.flywheel.simulated_users import DEFAULT_PERSONAS

router = APIRouter(prefix="/api/v1/internal/flywheel", tags=["flywheel"])


class _CamelModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="allow")


class FeedbackRequest(_CamelModel):
    id: str = ""
    projectId: str = ""
    runId: str = ""
    caseId: str = ""
    outcome: str = ""
    rating: int | None = None
    category: str = "quality"
    source: str = "api"
    comment: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)
    createdAt: str = ""


class DatasetRequest(_CamelModel):
    name: str
    cases: list[dict[str, Any]]
    version: str = ""
    description: str = ""
    sourceLabels: dict[str, Any] = Field(default_factory=dict)


class SimulatedDatasetRequest(_CamelModel):
    name: str = ""
    version: str = ""
    perPersona: int = 1
    seed: int = 42
    personaIds: list[str] = Field(default_factory=list)


class FeedbackDatasetRequest(_CamelModel):
    name: str = ""
    version: str = ""
    limit: int = 1000
    includeOutcomes: list[str] = Field(default_factory=list)
    description: str = ""


class CandidateRequest(_CamelModel):
    kind: str
    version: str
    description: str = ""
    payload: dict[str, Any] = Field(default_factory=dict)
    baselineMetrics: dict[str, Any] = Field(default_factory=dict)
    createdBy: str = "system"


class EvaluateRequest(_CamelModel):
    candidateMetrics: dict[str, Any]
    baselineMetrics: dict[str, Any] | None = None
    thresholds: dict[str, Any] | None = None
    actor: str = "system"


class ApproveRequest(_CamelModel):
    approvedBy: str
    note: str = ""


class CanaryRequest(_CamelModel):
    percent: int | None = None
    actor: str = "system"


class CanaryMetricsRequest(_CamelModel):
    metrics: dict[str, Any]
    thresholds: dict[str, Any] | None = None
    actor: str = "system"


class ActorRequest(_CamelModel):
    actor: str = "system"
    reason: str = ""


def tenant_id(
    x_tenant_id: str = Header(default="default", alias="X-Tenant-Id"),
) -> str:
    return str(x_tenant_id or "default").strip() or "default"


def _call(fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    try:
        return fn(*args, **kwargs)
    except FlywheelError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc


@router.get("/summary")
def get_summary(tenant: str = Depends(tenant_id)) -> dict[str, Any]:
    return _call(get_flywheel_service().summary, tenant)


@router.get("/route")
def route_canary(
    kind: str = "model",
    key: str = "",
    tenant: str = Depends(tenant_id),
) -> dict[str, Any]:
    """按灰度比例选择候选；只返回选择结果，不改变调用方行为。"""
    selected = _call(
        get_flywheel_service().route,
        tenant,
        kind=kind,
        key=key,
    )
    return {"tenantId": tenant, "kind": kind, "key": key, "selected": selected}


# ------------------------------------------------------------
# 反馈
# ------------------------------------------------------------
@router.post("/feedback", status_code=201)
def submit_feedback(
    payload: FeedbackRequest,
    tenant: str = Depends(tenant_id),
) -> dict[str, Any]:
    result = _call(
        get_flywheel_service().submit_feedback,
        tenant,
        payload.model_dump(exclude_none=True),
    )
    return {"tenantId": tenant, **result}


@router.get("/feedback")
def list_feedback(
    projectId: str = "",
    runId: str = "",
    caseId: str = "",
    limit: int = Query(default=50, ge=1, le=500),
    tenant: str = Depends(tenant_id),
) -> dict[str, Any]:
    items = _call(
        get_flywheel_service().list_feedback,
        tenant,
        project_id=projectId,
        run_id=runId,
        case_id=caseId,
        limit=limit,
    )
    return {"tenantId": tenant, "count": len(items), "items": items}


# ------------------------------------------------------------
# 数据集
# ------------------------------------------------------------
@router.post("/datasets", status_code=201)
def create_dataset(
    payload: DatasetRequest,
    tenant: str = Depends(tenant_id),
) -> dict[str, Any]:
    dataset = _call(
        get_flywheel_service().create_dataset,
        tenant,
        name=payload.name,
        cases=payload.cases,
        version=payload.version,
        description=payload.description,
        source_labels=payload.sourceLabels,
    )
    return {"tenantId": tenant, "dataset": dataset}


@router.post("/datasets/simulated", status_code=201)
def create_simulated_dataset(
    payload: SimulatedDatasetRequest,
    tenant: str = Depends(tenant_id),
) -> dict[str, Any]:
    selected = None
    if payload.personaIds:
        by_id = {persona.id: persona for persona in DEFAULT_PERSONAS}
        missing = [pid for pid in payload.personaIds if pid not in by_id]
        if missing:
            raise HTTPException(
                status_code=400,
                detail={
                    "code": "PERSONA_NOT_FOUND",
                    "message": f"未知 persona: {missing}",
                },
            )
        selected = [by_id[pid] for pid in payload.personaIds]
    dataset = _call(
        get_flywheel_service().create_simulated_dataset,
        tenant,
        name=payload.name,
        personas=selected,
        per_persona=payload.perPersona,
        seed=payload.seed,
        version=payload.version,
    )
    return {"tenantId": tenant, "dataset": dataset}


@router.post("/datasets/from-feedback", status_code=201)
def create_feedback_dataset(
    payload: FeedbackDatasetRequest,
    tenant: str = Depends(tenant_id),
) -> dict[str, Any]:
    dataset = _call(
        get_flywheel_service().create_feedback_dataset,
        tenant,
        name=payload.name,
        version=payload.version,
        limit=max(1, min(10_000, int(payload.limit or 1000))),
        include_outcomes=payload.includeOutcomes,
        description=payload.description,
    )
    return {"tenantId": tenant, "dataset": dataset}


@router.get("/datasets")
def list_datasets(
    limit: int = Query(default=50, ge=1, le=200),
    tenant: str = Depends(tenant_id),
) -> dict[str, Any]:
    items = _call(get_flywheel_service().list_datasets, tenant, limit=limit)
    return {"tenantId": tenant, "count": len(items), "items": items}


@router.get("/datasets/{version}")
def get_dataset(
    version: str,
    tenant: str = Depends(tenant_id),
) -> dict[str, Any]:
    return _call(get_flywheel_service().get_dataset, tenant, version)


# ------------------------------------------------------------
# 候选
# ------------------------------------------------------------
@router.post("/candidates", status_code=201)
def register_candidate(
    payload: CandidateRequest,
    tenant: str = Depends(tenant_id),
) -> dict[str, Any]:
    candidate = _call(
        get_flywheel_service().register_candidate,
        tenant,
        kind=payload.kind,
        version=payload.version,
        payload=payload.payload,
        description=payload.description,
        baseline_metrics=payload.baselineMetrics,
        created_by=payload.createdBy,
    )
    return {"tenantId": tenant, "candidate": candidate}


@router.get("/candidates")
def list_candidates(
    status: str = "",
    kind: str = "",
    limit: int = Query(default=50, ge=1, le=200),
    tenant: str = Depends(tenant_id),
) -> dict[str, Any]:
    items = _call(
        get_flywheel_service().list_candidates,
        tenant,
        status=status,
        kind=kind,
        limit=limit,
    )
    return {"tenantId": tenant, "count": len(items), "items": items}


@router.get("/candidates/{candidate_id}")
def get_candidate(
    candidate_id: str,
    tenant: str = Depends(tenant_id),
) -> dict[str, Any]:
    return _call(get_flywheel_service().get_candidate, tenant, candidate_id)


@router.get("/candidates/{candidate_id}/ledger")
def get_candidate_ledger(
    candidate_id: str,
    limit: int = Query(default=100, ge=1, le=500),
    tenant: str = Depends(tenant_id),
) -> dict[str, Any]:
    items = _call(
        get_flywheel_service().list_ledger,
        tenant,
        candidate_id=candidate_id,
        limit=limit,
    )
    return {
        "tenantId": tenant,
        "candidateId": candidate_id,
        "count": len(items),
        "items": items,
    }


@router.post("/candidates/{candidate_id}/evaluate")
def evaluate_candidate(
    candidate_id: str,
    payload: EvaluateRequest,
    tenant: str = Depends(tenant_id),
) -> dict[str, Any]:
    return _call(
        get_flywheel_service().evaluate_candidate,
        tenant,
        candidate_id,
        candidate_metrics=payload.candidateMetrics,
        baseline_metrics=payload.baselineMetrics,
        thresholds=payload.thresholds,
        actor=payload.actor,
    )


@router.post("/candidates/{candidate_id}/approve")
def approve_candidate(
    candidate_id: str,
    payload: ApproveRequest,
    tenant: str = Depends(tenant_id),
) -> dict[str, Any]:
    candidate = _call(
        get_flywheel_service().approve_candidate,
        tenant,
        candidate_id,
        approved_by=payload.approvedBy,
        note=payload.note,
    )
    return {"candidate": candidate}


@router.post("/candidates/{candidate_id}/canary")
def start_canary(
    candidate_id: str,
    payload: CanaryRequest,
    tenant: str = Depends(tenant_id),
) -> dict[str, Any]:
    candidate = _call(
        get_flywheel_service().start_canary,
        tenant,
        candidate_id,
        percent=payload.percent,
        actor=payload.actor,
    )
    return {"candidate": candidate}


@router.post("/candidates/{candidate_id}/canary-metrics")
def record_canary_metrics(
    candidate_id: str,
    payload: CanaryMetricsRequest,
    tenant: str = Depends(tenant_id),
) -> dict[str, Any]:
    return _call(
        get_flywheel_service().record_canary_metrics,
        tenant,
        candidate_id,
        metrics=payload.metrics,
        thresholds=payload.thresholds,
        actor=payload.actor,
    )


@router.post("/candidates/{candidate_id}/promote")
def promote_candidate(
    candidate_id: str,
    payload: ActorRequest,
    tenant: str = Depends(tenant_id),
) -> dict[str, Any]:
    candidate = _call(
        get_flywheel_service().promote_candidate,
        tenant,
        candidate_id,
        actor=payload.actor,
    )
    return {"candidate": candidate}


@router.post("/candidates/{candidate_id}/rollback")
def rollback_candidate(
    candidate_id: str,
    payload: ActorRequest,
    tenant: str = Depends(tenant_id),
) -> dict[str, Any]:
    candidate = _call(
        get_flywheel_service().rollback_candidate,
        tenant,
        candidate_id,
        reason=payload.reason,
        actor=payload.actor,
    )
    return {"candidate": candidate}


@router.post("/candidates/{candidate_id}/reject")
def reject_candidate(
    candidate_id: str,
    payload: ActorRequest,
    tenant: str = Depends(tenant_id),
) -> dict[str, Any]:
    candidate = _call(
        get_flywheel_service().reject_candidate,
        tenant,
        candidate_id,
        reason=payload.reason,
        actor=payload.actor,
    )
    return {"candidate": candidate}


@router.get("/ledger")
def list_ledger(
    candidateId: str = "",
    limit: int = Query(default=100, ge=1, le=500),
    tenant: str = Depends(tenant_id),
) -> dict[str, Any]:
    items = _call(
        get_flywheel_service().list_ledger,
        tenant,
        candidate_id=candidateId,
        limit=limit,
    )
    return {"tenantId": tenant, "count": len(items), "items": items}
