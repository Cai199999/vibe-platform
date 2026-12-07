"""HITL（人工决策）写入统一决策台账。

澄清回答、契约确认 / 修订 / 取消、安全路径选择、Diff 审批、Direct Ops
面板选择等都属于“人做了决定”。这里统一成 ``kind=human_approval``：

- ``runId``：可按键检索整条 Run 的所有人工决策；
- ``metadata.projectId``：可按项目回溯；
- ``subject``：具体对象（clarification / contract / decision / approval）；
- ``outcome``：ANSWER / CONFIRM / REVISE / CANCEL / APPROVE / REJECT / …
"""

from __future__ import annotations

import logging
from typing import Any, Iterable

from ai_core.decisions.ledger import DECISION_HUMAN_APPROVAL, get_decision_ledger

logger = logging.getLogger(__name__)


def record_human_decision(
    *,
    tenant_id: str | None,
    subject: str,
    outcome: str,
    run_id: str = "",
    project_id: str = "",
    actor: str = "user",
    reason: str = "",
    evidence: Iterable[str] = (),
    metadata: dict[str, Any] | None = None,
    ledger: Any | None = None,
) -> dict[str, Any] | None:
    """写一条 HITL 决策；失败只告警，绝不阻断用户操作。"""
    payload = dict(metadata or {})
    if project_id:
        payload.setdefault("projectId", project_id)
    try:
        target = ledger or get_decision_ledger()
        record = target.record(
            tenant_id=str(tenant_id or "default"),
            kind=DECISION_HUMAN_APPROVAL,
            subject=str(subject or ""),
            outcome=str(outcome or "").upper(),
            actor=str(actor or "user"),
            reason=str(reason or ""),
            run_id=str(run_id or ""),
            evidence=[str(item) for item in evidence if str(item)],
            metadata=payload,
        )
        return record.to_dict()
    except Exception:  # noqa: BLE001 - 台账故障不能阻断 HITL
        logger.warning("写入 HITL 决策台账失败 subject=%s outcome=%s", subject, outcome)
        return None


__all__ = ["record_human_decision"]
