"""统一决策协议与审计台账 API。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field

from ai_core.api.flywheel import tenant_id
from ai_core.decisions import get_decision_ledger

router = APIRouter(prefix="/api/v1/internal/decisions", tags=["decisions"])


class _CamelModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="allow")


class DecisionRequest(_CamelModel):
    kind: str
    subject: str
    outcome: str
    actor: str = "system"
    reason: str = ""
    traceId: str = ""
    runId: str = ""
    policy: dict[str, Any] = Field(default_factory=dict)
    evidence: list[str] = Field(default_factory=list)
    alternatives: list[dict[str, Any]] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    decisionId: str = ""


@router.post("", status_code=201)
def record_decision(
    payload: DecisionRequest,
    tenant: str = Depends(tenant_id),
) -> dict[str, Any]:
    record = get_decision_ledger().record(
        tenant_id=tenant,
        kind=payload.kind,
        subject=payload.subject,
        outcome=payload.outcome,
        actor=payload.actor,
        reason=payload.reason,
        trace_id=payload.traceId,
        run_id=payload.runId,
        policy=payload.policy,
        evidence=payload.evidence,
        alternatives=payload.alternatives,
        metadata=payload.metadata,
        decision_id=payload.decisionId,
    )
    return {"tenantId": tenant, "decision": record.to_dict()}


@router.get("")
def list_decisions(
    limit: int = Query(default=100, ge=1, le=1000),
    kind: str = Query(default=""),
    outcome: str = Query(default=""),
    runId: str = Query(default=""),
    projectId: str = Query(default=""),
    tenant: str = Depends(tenant_id),
) -> dict[str, Any]:
    items = get_decision_ledger().list(
        tenant,
        limit=limit,
        kind=kind,
        outcome=outcome,
        run_id=runId,
        project_id=projectId,
    )
    return {"tenantId": tenant, "count": len(items), "items": items}


@router.get("/verify")
def verify_decisions(tenant: str = Depends(tenant_id)) -> dict[str, Any]:
    return get_decision_ledger().verify(tenant)


@router.get("/summary")
def decision_summary(tenant: str = Depends(tenant_id)) -> dict[str, Any]:
    return get_decision_ledger().summary(tenant)
