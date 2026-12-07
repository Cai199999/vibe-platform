"""A2A 运行时门禁查询与演练 API。"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from ai_core.a2a import A2A_LOG
from ai_core.api.flywheel import tenant_id

router = APIRouter(prefix="/api/v1/internal/a2a/gate", tags=["a2a-gate"])


class _CamelModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="allow")


class A2AEdgeRequest(_CamelModel):
    feedbackId: str = ""
    runId: str = ""
    fromAgent: str
    toAgent: str
    kind: str
    requestedAction: str
    summary: str = ""
    evidence: list[str] = Field(default_factory=list)
    payload: dict[str, Any] = Field(default_factory=dict)
    tenantId: str = ""


@router.get("/violations")
def list_violations(
    limit: int = Query(default=50, ge=1, le=200),
    tenant: str = Depends(tenant_id),
) -> dict[str, Any]:
    items = A2A_LOG.list_violations(limit, tenant=tenant)
    return {"count": len(items), "tenantId": tenant, "items": items}


@router.post("/check")
def check_edge(payload: A2AEdgeRequest) -> dict[str, Any]:
    """运行时门禁演练：越权边返回 403，同时写决策审计台账。"""
    data = payload.model_dump()
    if not data.get("feedbackId"):
        data["feedbackId"] = f"a2a_{uuid.uuid4().hex[:20]}"
    if not data.get("summary"):
        data["summary"] = "runtime gate check"
    result = A2A_LOG.check(data)
    if result["allowed"]:
        return result
    raise HTTPException(
        status_code=403,
        detail={
            "code": "A2A_EDGE_DENIED",
            "errors": result["errors"],
            "violation": result["violation"],
        },
    )
