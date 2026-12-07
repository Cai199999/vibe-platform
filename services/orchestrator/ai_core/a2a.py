"""Agent-to-Agent（A2A）反馈协议。

平台里的多 Agent 不是单向流水线：Applier / ConsistencyVerifier / DBACoder /
BackendCoder / Architect 之间需要携带诊断、请求修复、回传修订结果。这里提供
一个统一的反馈信封与运行级日志：

- 每个反馈都有 ``from_agent`` / ``to_agent`` / ``kind`` / ``requested_action``
  与 ``evidence``，便于前端渲染“谁向谁提出了什么”；
- ``A2AFeedbackLog`` 只做内存保存（单进程、按 run 隔离、有上限），
  失败事件 / 运行快照可以直接读取，不依赖数据库；
- 事件名统一为 ``a2a.feedback``，与既有 ``fullstack.*`` / ``architect.*``
  事件并行，不替换原有诊断事件。
"""

from __future__ import annotations

import logging
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterable

from ai_core.a2a_contract import A2AViolation, validate_a2a_feedback
from ai_core.a2a_violations import A2AViolationArchive
from ai_core.decisions import DECISION_A2A_EDGE, get_decision_ledger

MAX_FEEDBACK_PER_RUN = 100
MAX_VIOLATIONS = 200
logger = logging.getLogger(__name__)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class A2AFeedback:
    feedback_id: str
    run_id: str
    from_agent: str
    to_agent: str
    kind: str
    requested_action: str
    summary: str
    evidence: tuple[str, ...] = ()
    contract_id: str = ""
    payload: dict[str, Any] = field(default_factory=dict)
    created_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "feedbackId": self.feedback_id,
            "runId": self.run_id,
            "fromAgent": self.from_agent,
            "toAgent": self.to_agent,
            "kind": self.kind,
            "requestedAction": self.requested_action,
            "summary": self.summary,
            "evidence": list(self.evidence),
            "contractId": self.contract_id,
            "payload": dict(self.payload),
            "createdAt": self.created_at or _now(),
        }


def build_feedback(
    *,
    run_id: str,
    from_agent: str,
    to_agent: str,
    kind: str,
    requested_action: str,
    summary: str,
    evidence: Iterable[str] = (),
    contract_id: str = "",
    payload: dict[str, Any] | None = None,
) -> A2AFeedback:
    return A2AFeedback(
        feedback_id=f"a2a_{uuid.uuid4().hex[:20]}",
        run_id=str(run_id or ""),
        from_agent=str(from_agent or ""),
        to_agent=str(to_agent or ""),
        kind=str(kind or "feedback"),
        requested_action=str(requested_action or "REVIEW"),
        summary=str(summary or "")[:2000],
        evidence=tuple(str(item)[:1000] for item in evidence if str(item).strip()),
        contract_id=str(contract_id or ""),
        payload=dict(payload or {}),
        created_at=_now(),
    )


class A2AFeedbackLog:
    """按 run_id 保存反馈；只保留最近 ``MAX_FEEDBACK_PER_RUN`` 条。"""

    def __init__(
        self,
        max_per_run: int = MAX_FEEDBACK_PER_RUN,
        *,
        gate_enabled: bool | None = None,
        decision_ledger: Any = None,
        archive: Any = None,
    ) -> None:
        self._lock = threading.Lock()
        self._max = max(1, int(max_per_run))
        self._by_run: dict[str, list[dict[str, Any]]] = {}
        # None 表示跟随 settings（默认开启）；测试可显式关闭或注入台账。
        self._gate_enabled = gate_enabled
        self._ledger = decision_ledger
        self._archive = archive
        self._archive_ready = archive is not None
        self._violations: list[dict[str, Any]] = []

    def publish(self, feedback: A2AFeedback | dict[str, Any]) -> dict[str, Any]:
        item = self._item(feedback)
        errors = self._gate_errors(item)
        if errors:
            violation = self._record_violation(item, errors)
            raise A2AViolation(item, errors, violation)
        run_id = str(item.get("runId") or "")
        with self._lock:
            items = self._by_run.setdefault(run_id, [])
            items.append(item)
            if len(items) > self._max:
                del items[: len(items) - self._max]
        return item

    def check(self, feedback: A2AFeedback | dict[str, Any]) -> dict[str, Any]:
        """运行时门禁检查：不写入运行日志，被拒时记录审计台账。"""
        item = self._item(feedback)
        errors = self._gate_errors(item)
        if not errors:
            return {"allowed": True, "errors": [], "item": item}
        violation = self._record_violation(item, errors)
        return {"allowed": False, "errors": errors, "violation": violation}

    def list_violations(
        self, limit: int = 50, tenant: str = ""
    ) -> list[dict[str, Any]]:
        """本副本 + Redis 归档合并，按时间倒序去重。

        不传 tenant 时只返回本副本记录；传 tenant 时同时读取跨副本
        归档，解决多副本各看各的问题。
        """
        size = max(1, min(MAX_VIOLATIONS, int(limit)))
        with self._lock:
            local = [dict(item) for item in self._violations]
        if tenant:
            local = [
                item
                for item in local
                if str(item.get("tenantId") or "default") == tenant
            ]
        merged: dict[str, dict[str, Any]] = {}
        archive = self._archive_instance()
        if tenant and archive is not None:
            try:
                for item in archive.list(tenant, size):
                    merged[str(item.get("violationId") or "")] = item
            except Exception:  # noqa: BLE001 - 归档故障不影响本地列表
                logger.warning("A2A violation archive list failed", exc_info=True)
        for item in local:
            merged[str(item.get("violationId") or "")] = item
        items = sorted(
            merged.values(),
            key=lambda item: str(item.get("at") or ""),
            reverse=True,
        )
        return [dict(item) for item in items[:size]]

    def _archive_instance(self) -> Any:
        if self._archive_ready:
            return self._archive
        self._archive_ready = True
        try:
            from ai_core.config import get_settings

            settings = get_settings()
            self._archive = A2AViolationArchive(
                enabled=bool(getattr(settings, "a2a_violation_archive_enabled", True)),
                prefix=str(
                    getattr(
                        settings,
                        "a2a_violation_redis_prefix",
                        "vibe:a2a:violations",
                    )
                ),
            )
        except Exception:  # noqa: BLE001 - 配置不可用时只保留本地列表
            self._archive = None
        return self._archive

    def clear_violations(self) -> None:
        with self._lock:
            self._violations.clear()

    @staticmethod
    def _item(feedback: A2AFeedback | dict[str, Any]) -> dict[str, Any]:
        return (
            feedback.to_dict() if isinstance(feedback, A2AFeedback) else dict(feedback)
        )

    def _gate_on(self) -> bool:
        if self._gate_enabled is not None:
            return bool(self._gate_enabled)
        try:
            from ai_core.config import get_settings

            return bool(getattr(get_settings(), "a2a_runtime_gate_enabled", True))
        except Exception:  # noqa: BLE001 - 配置读取失败按开启处理
            return True

    def _gate_errors(self, item: dict[str, Any]) -> list[str]:
        if not self._gate_on():
            return []
        return validate_a2a_feedback(item)

    def _record_violation(
        self,
        item: dict[str, Any],
        errors: list[str],
    ) -> dict[str, Any]:
        payload = item.get("payload")
        if not isinstance(payload, dict):
            payload = {}
        tenant = str(payload.get("tenantId") or item.get("tenantId") or "default")
        decision_id = ""
        try:
            ledger = self._ledger or get_decision_ledger()
            record = ledger.record(
                tenant_id=tenant,
                kind=DECISION_A2A_EDGE,
                subject=(
                    f"{item.get('fromAgent')}->{item.get('toAgent')}/"
                    f"{item.get('kind')}/{item.get('requestedAction')}"
                ),
                outcome="DENY",
                actor=str(item.get("fromAgent") or "system"),
                reason="; ".join(errors),
                trace_id=str(payload.get("traceId") or ""),
                run_id=str(item.get("runId") or ""),
                evidence=errors,
                metadata={
                    "feedbackId": item.get("feedbackId"),
                    "tenantId": tenant,
                },
            )
            decision_id = record.decisionId
        except Exception:  # noqa: BLE001 - 审计故障不得放行越权边
            logger.warning("a2a violation audit failed", exc_info=True)
            decision_id = ""

        violation = {
            "violationId": f"a2a_viol_{uuid.uuid4().hex[:16]}",
            "tenantId": tenant,
            "feedbackId": item.get("feedbackId"),
            "runId": item.get("runId"),
            "fromAgent": item.get("fromAgent"),
            "toAgent": item.get("toAgent"),
            "kind": item.get("kind"),
            "requestedAction": item.get("requestedAction"),
            "errors": list(errors),
            "decisionId": decision_id,
            "at": _now(),
        }
        with self._lock:
            self._violations.append(violation)
            if len(self._violations) > MAX_VIOLATIONS:
                del self._violations[: len(self._violations) - MAX_VIOLATIONS]
        archive = self._archive_instance()
        if archive is not None:
            archive.push(tenant, violation)
        return violation

    def list_for_run(self, run_id: str) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(item) for item in self._by_run.get(str(run_id), [])]

    def clear(self, run_id: str) -> None:
        with self._lock:
            self._by_run.pop(str(run_id), None)

    def reset(self) -> None:
        with self._lock:
            self._by_run.clear()


# 单进程单例：FullstackGraph / ArchitectGraph 共用。
A2A_LOG = A2AFeedbackLog()


__all__ = [
    "A2AFeedback",
    "A2AFeedbackLog",
    "A2A_LOG",
    "MAX_FEEDBACK_PER_RUN",
    "build_feedback",
]
