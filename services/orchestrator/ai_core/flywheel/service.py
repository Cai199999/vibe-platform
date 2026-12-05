"""飞轮服务：反馈 -> 数据集 -> 候选评测 -> 人工审批 -> 灰度 -> 回滚。

所有状态迁移都走 ``ALLOWED_TRANSITIONS``，每次迁移写审计台账。服务本身
不调用 LLM，也不改线上 Prompt；它只负责把“候选是否可晋级”变成可复现、
可追责的数据。
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, Iterable

from ai_core.flywheel.gates import GateThresholds, evaluate_gate
from ai_core.flywheel.models import (
    ALLOWED_TRANSITIONS,
    CANDIDATE_KINDS,
    FEEDBACK_CATEGORIES,
    FEEDBACK_OUTCOMES,
    FEEDBACK_SOURCES,
    new_id,
    new_version,
    redact_text,
    utc_now,
)
from ai_core.flywheel.routing import select_canary
from ai_core.flywheel.simulated_users import (
    Persona,
    build_simulated_cases,
    summarize_coverage,
)
from ai_core.flywheel.store import FlywheelStore, build_ledger_event


class FlywheelError(Exception):
    """领域错误；API 层映射为 HTTP 状态码。"""

    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def _normalize_cases(cases: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for index, case in enumerate(cases, start=1):
        if not isinstance(case, dict):
            raise FlywheelError("DATASET_INVALID_CASE", f"第 {index} 条用例不是对象")
        if not case.get("input"):
            raise FlywheelError("DATASET_INVALID_CASE", f"第 {index} 条用例缺少 input")
        item = dict(case)
        item.setdefault("id", f"case_{index}")
        item.setdefault("source", "curated")
        item.setdefault("expected", {})
        item.setdefault("tags", [])
        item.setdefault("metadata", {})
        normalized.append(item)
    if not normalized:
        raise FlywheelError("DATASET_EMPTY", "数据集至少需要一条用例")
    return normalized


class FlywheelService:
    def __init__(
        self,
        root: str | Path | None = None,
        *,
        canary_percent: int | None = None,
        force_candidate: str | None = None,
    ) -> None:
        if root is None:
            from ai_core.config import get_settings

            settings = get_settings()
            root = settings.flywheel_data_dir
            if canary_percent is None:
                canary_percent = settings.flywheel_canary_percent
            if force_candidate is None:
                force_candidate = settings.flywheel_force_candidate
        self.store = FlywheelStore(Path(root))
        self.canary_percent = int(canary_percent or 10)
        self.force_candidate = str(force_candidate or "").strip()

    # ------------------------------------------------------------
    # 反馈
    # ------------------------------------------------------------
    def submit_feedback(
        self, tenant_id: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        outcome = str(payload.get("outcome") or "").strip()
        if outcome and outcome not in FEEDBACK_OUTCOMES:
            raise FlywheelError(
                "FEEDBACK_INVALID_OUTCOME",
                f"outcome 必须是 {sorted(FEEDBACK_OUTCOMES)} 之一",
            )
        category = str(payload.get("category") or "quality").strip() or "quality"
        if category not in FEEDBACK_CATEGORIES:
            raise FlywheelError(
                "FEEDBACK_INVALID_CATEGORY",
                f"category 必须是 {sorted(FEEDBACK_CATEGORIES)} 之一",
            )
        source = str(payload.get("source") or "api").strip() or "api"
        if source not in FEEDBACK_SOURCES:
            raise FlywheelError(
                "FEEDBACK_INVALID_SOURCE",
                f"source 必须是 {sorted(FEEDBACK_SOURCES)} 之一",
            )
        rating = payload.get("rating")
        if rating is not None:
            try:
                rating = int(rating)
            except (TypeError, ValueError):
                raise FlywheelError("FEEDBACK_INVALID_RATING", "rating 必须是整数")
            if not 1 <= rating <= 5:
                raise FlywheelError("FEEDBACK_INVALID_RATING", "rating 必须在 1-5 之间")
        if not outcome and rating is None:
            raise FlywheelError(
                "FEEDBACK_INCOMPLETE", "至少提供 outcome 或 rating 之一"
            )

        comment, redacted = redact_text(str(payload.get("comment") or ""))
        record = {
            "id": str(payload.get("id") or new_id("fb")),
            "tenantId": tenant_id,
            "projectId": str(payload.get("projectId") or ""),
            "runId": str(payload.get("runId") or ""),
            "caseId": str(payload.get("caseId") or ""),
            "outcome": outcome,
            "rating": rating,
            "category": category,
            "source": source,
            "comment": comment,
            "redacted": redacted,
            "metadata": payload.get("metadata") or {},
            "createdAt": str(payload.get("createdAt") or utc_now()),
        }
        result = self.store.append_feedback(tenant_id, record)
        return {
            "created": result["created"],
            "feedback": result["record"],
        }

    def list_feedback(
        self,
        tenant_id: str,
        *,
        project_id: str = "",
        run_id: str = "",
        case_id: str = "",
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        return self.store.list_feedback(
            tenant_id,
            project_id=project_id,
            run_id=run_id,
            case_id=case_id,
            limit=limit,
        )

    # ------------------------------------------------------------
    # 数据集
    # ------------------------------------------------------------
    def create_dataset(
        self,
        tenant_id: str,
        *,
        name: str,
        cases: Iterable[dict[str, Any]],
        version: str = "",
        description: str = "",
        source_labels: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        normalized = _normalize_cases(cases)
        dataset_version = str(version or new_version("ds"))
        dataset = {
            "version": dataset_version,
            "name": str(name or "dataset"),
            "description": str(description or ""),
            "tenantId": tenant_id,
            "caseCount": len(normalized),
            "cases": normalized,
            "coverage": summarize_coverage(normalized),
            "sourceLabels": source_labels or {},
            "createdAt": utc_now(),
        }
        self.store.save_dataset(tenant_id, dataset)
        return dataset

    def create_simulated_dataset(
        self,
        tenant_id: str,
        *,
        name: str = "",
        personas: Iterable[Persona] | None = None,
        per_persona: int = 1,
        seed: int = 42,
        version: str = "",
    ) -> dict[str, Any]:
        cases = build_simulated_cases(personas, per_persona=per_persona, seed=seed)
        return self.create_dataset(
            tenant_id,
            name=name or f"simulated-seed-{seed}",
            cases=cases,
            version=version,
            description="模拟用户冷启动数据集（source=simulated）",
            source_labels={
                "simulated": len(cases),
                "seed": seed,
                "perPersona": per_persona,
            },
        )

    def create_feedback_dataset(
        self,
        tenant_id: str,
        *,
        name: str = "",
        version: str = "",
        limit: int = 1000,
        include_outcomes: Iterable[str] | None = None,
        description: str = "",
    ) -> dict[str, Any]:
        """把真实用户反馈转成数据集版本。

        命中已有 ``caseId`` 时复用原用例的 input / expected，只叠加反馈
        结果；未命中时用反馈正文作为 input。每条用例保留 feedbackId /
        runId / projectId，便于从数据集回溯到原始反馈与 Run。
        """
        outcomes = {
            str(item).strip() for item in (include_outcomes or ()) if str(item).strip()
        }
        feedback = self.store.list_feedback(tenant_id, limit=limit)
        case_index: dict[str, dict[str, Any]] = {}
        for dataset in self.store.list_datasets(tenant_id, limit=10_000):
            for case in dataset.get("cases") or []:
                case_id = str(case.get("id") or "")
                if case_id:
                    case_index.setdefault(case_id, case)

        cases: list[dict[str, Any]] = []
        seen: set[str] = set()
        outcome_counts: dict[str, int] = {}
        for item in feedback:
            outcome = str(item.get("outcome") or "")
            if outcomes and outcome not in outcomes:
                continue
            case_id = str(item.get("caseId") or "")
            fingerprint = f"case:{case_id}" if case_id else f"fb:{item.get('id')}"
            if fingerprint in seen:
                continue
            seen.add(fingerprint)

            base = case_index.get(case_id) if case_id else None
            if base:
                case_input = dict(base.get("input") or {})
                expected = dict(base.get("expected") or {})
                tags = [str(tag) for tag in (base.get("tags") or [])]
            else:
                comment = str(item.get("comment") or "").strip()
                if not comment and not case_id:
                    continue
                case_input = {
                    "feedback": comment or case_id,
                    "projectId": item.get("projectId") or "",
                    "runId": item.get("runId") or "",
                }
                expected = {}
                tags = []
            if outcome:
                expected["feedbackOutcome"] = outcome
                outcome_counts[outcome] = outcome_counts.get(outcome, 0) + 1
            rating = item.get("rating")
            if rating is not None:
                expected["minRating"] = rating
            category = str(item.get("category") or "quality")
            tags.append(category)
            source = str(item.get("source") or "api")
            if source not in tags:
                tags.append(source)

            cases.append(
                {
                    "id": f"fb_{item.get('id')}",
                    "input": case_input,
                    "expected": expected,
                    "source": "user_feedback",
                    "tags": sorted(set(tags)),
                    "metadata": {
                        "feedbackId": item.get("id"),
                        "caseId": case_id,
                        "projectId": item.get("projectId") or "",
                        "runId": item.get("runId") or "",
                        "rating": rating,
                        "outcome": outcome,
                        "redacted": bool(item.get("redacted")),
                        "createdAt": item.get("createdAt") or "",
                    },
                }
            )

        if not cases:
            raise FlywheelError(
                "DATASET_NO_FEEDBACK",
                "当前租户没有可用于数据集的用户反馈",
                409,
            )
        return self.create_dataset(
            tenant_id,
            name=name or "user-feedback",
            cases=cases,
            version=version,
            description=description or "真实用户反馈数据集（source=user_feedback）",
            source_labels={
                "userFeedback": len(cases),
                "outcomes": outcome_counts,
                "limit": int(limit),
            },
        )

    def get_dataset(self, tenant_id: str, version: str) -> dict[str, Any]:
        dataset = self.store.get_dataset(tenant_id, version)
        if not dataset:
            raise FlywheelError("DATASET_NOT_FOUND", "数据集版本不存在", 404)
        return dataset

    def list_datasets(self, tenant_id: str, *, limit: int = 50) -> list[dict[str, Any]]:
        return self.store.list_datasets(tenant_id, limit=limit)

    # ------------------------------------------------------------
    # 候选
    # ------------------------------------------------------------
    def register_candidate(
        self,
        tenant_id: str,
        *,
        kind: str,
        version: str,
        payload: dict[str, Any] | None = None,
        description: str = "",
        baseline_metrics: dict[str, Any] | None = None,
        created_by: str = "system",
    ) -> dict[str, Any]:
        candidate_kind = str(kind or "").strip()
        if candidate_kind not in CANDIDATE_KINDS:
            raise FlywheelError(
                "CANDIDATE_INVALID_KIND",
                f"kind 必须是 {sorted(CANDIDATE_KINDS)} 之一",
            )
        candidate_version = str(version or "").strip()
        if not candidate_version:
            raise FlywheelError("CANDIDATE_INVALID_VERSION", "version 不能为空")
        for existing in self.store.list_candidates(tenant_id, limit=1000):
            if (
                existing.get("kind") == candidate_kind
                and existing.get("version") == candidate_version
            ):
                raise FlywheelError(
                    "CANDIDATE_VERSION_EXISTS",
                    f"{candidate_kind} 版本 {candidate_version} 已注册",
                    409,
                )
        now = utc_now()
        candidate = {
            "id": new_id("cand"),
            "tenantId": tenant_id,
            "kind": candidate_kind,
            "version": candidate_version,
            "description": str(description or ""),
            "payload": payload or {},
            "status": "DRAFT",
            "baselineMetrics": baseline_metrics or {},
            "candidateMetrics": {},
            "gate": {},
            "canaryGate": {},
            "canaryPercent": 0,
            "createdBy": created_by or "system",
            "approvedBy": "",
            "rollbackReason": "",
            "createdAt": now,
            "updatedAt": now,
        }
        self.store.save_candidate(tenant_id, candidate)
        self._ledger(
            tenant_id,
            candidate,
            "candidate.registered",
            created_by,
            from_status="",
            to_status="DRAFT",
            detail={"kind": candidate_kind, "version": candidate_version},
        )
        return candidate

    def evaluate_candidate(
        self,
        tenant_id: str,
        candidate_id: str,
        *,
        candidate_metrics: dict[str, Any],
        baseline_metrics: dict[str, Any] | None = None,
        thresholds: GateThresholds | dict[str, Any] | None = None,
        actor: str = "system",
    ) -> dict[str, Any]:
        candidate = self._require_candidate(tenant_id, candidate_id)
        self._require_status(
            candidate, {"DRAFT", "EVALUATED"}, "CANDIDATE_NOT_EVALUATABLE"
        )
        baseline = baseline_metrics or candidate.get("baselineMetrics") or {}
        if not baseline:
            raise FlywheelError(
                "CANDIDATE_BASELINE_REQUIRED",
                "评测前必须提供基线指标 baselineMetrics",
            )
        gate = evaluate_gate(baseline, candidate_metrics, thresholds)
        previous = str(candidate.get("status"))
        candidate["baselineMetrics"] = baseline
        candidate["candidateMetrics"] = dict(candidate_metrics or {})
        candidate["gate"] = gate
        candidate["status"] = "EVALUATED"
        candidate["updatedAt"] = utc_now()
        self.store.save_candidate(tenant_id, candidate)
        self._ledger(
            tenant_id,
            candidate,
            "candidate.evaluated",
            actor,
            from_status=previous,
            to_status="EVALUATED",
            detail={
                "passed": gate["passed"],
                "recommendedAction": gate["recommendedAction"],
                "failed": gate["failed"],
            },
        )
        return {"candidate": candidate, "gate": gate}

    def approve_candidate(
        self,
        tenant_id: str,
        candidate_id: str,
        *,
        approved_by: str,
        note: str = "",
    ) -> dict[str, Any]:
        candidate = self._require_candidate(tenant_id, candidate_id)
        self._require_status(candidate, {"EVALUATED"}, "CANDIDATE_NOT_APPROVABLE")
        gate = candidate.get("gate") or {}
        if not gate.get("passed"):
            raise FlywheelError(
                "CANDIDATE_GATE_FAILED",
                "闸门未通过，不能审批进入灰度",
                409,
            )
        if not str(approved_by or "").strip():
            raise FlywheelError("CANDIDATE_APPROVER_REQUIRED", "必须记录审批人")
        candidate["status"] = "APPROVED"
        candidate["approvedBy"] = str(approved_by)
        candidate["updatedAt"] = utc_now()
        self.store.save_candidate(tenant_id, candidate)
        self._ledger(
            tenant_id,
            candidate,
            "candidate.approved",
            approved_by,
            from_status="EVALUATED",
            to_status="APPROVED",
            detail={"note": str(note or "")},
        )
        return candidate

    def start_canary(
        self,
        tenant_id: str,
        candidate_id: str,
        *,
        percent: int | None = None,
        actor: str = "system",
    ) -> dict[str, Any]:
        candidate = self._require_candidate(tenant_id, candidate_id)
        self._require_status(candidate, {"APPROVED"}, "CANDIDATE_NOT_APPROVED")
        traffic = int(percent if percent is not None else self.canary_percent)
        if not 1 <= traffic <= 50:
            raise FlywheelError("CANARY_PERCENT_INVALID", "灰度比例必须在 1-50 之间")
        candidate["status"] = "CANARY"
        candidate["canaryPercent"] = traffic
        candidate["updatedAt"] = utc_now()
        self.store.save_candidate(tenant_id, candidate)
        self._ledger(
            tenant_id,
            candidate,
            "candidate.canary_started",
            actor,
            from_status="APPROVED",
            to_status="CANARY",
            detail={"percent": traffic},
        )
        return candidate

    def record_canary_metrics(
        self,
        tenant_id: str,
        candidate_id: str,
        *,
        metrics: dict[str, Any],
        thresholds: GateThresholds | dict[str, Any] | None = None,
        actor: str = "system",
    ) -> dict[str, Any]:
        candidate = self._require_candidate(tenant_id, candidate_id)
        self._require_status(candidate, {"CANARY"}, "CANDIDATE_NOT_IN_CANARY")
        gate = evaluate_gate(
            candidate.get("baselineMetrics") or {}, metrics, thresholds
        )
        candidate["canaryMetrics"] = dict(metrics or {})
        candidate["canaryGate"] = gate
        auto_rolled_back = not gate["passed"]
        if auto_rolled_back:
            candidate["status"] = "ROLLED_BACK"
            candidate["rollbackReason"] = "自动回滚：灰度指标越界"
            candidate["rolledBackAt"] = utc_now()
        candidate["updatedAt"] = utc_now()
        self.store.save_candidate(tenant_id, candidate)
        self._ledger(
            tenant_id,
            candidate,
            (
                "candidate.canary_rolled_back"
                if auto_rolled_back
                else "candidate.canary_metrics"
            ),
            "system" if auto_rolled_back else actor,
            from_status="CANARY",
            to_status=str(candidate["status"]),
            detail={
                "auto": auto_rolled_back,
                "passed": gate["passed"],
                "failed": gate["failed"],
            },
        )
        return {
            "candidate": candidate,
            "gate": gate,
            "autoRolledBack": auto_rolled_back,
        }

    def promote_candidate(
        self,
        tenant_id: str,
        candidate_id: str,
        *,
        actor: str = "system",
    ) -> dict[str, Any]:
        candidate = self._require_candidate(tenant_id, candidate_id)
        self._require_status(candidate, {"CANARY"}, "CANDIDATE_NOT_IN_CANARY")
        canary_gate = candidate.get("canaryGate") or {}
        if not canary_gate:
            raise FlywheelError(
                "CANARY_METRICS_REQUIRED",
                "必须先回填灰度指标并通过闸门",
                409,
            )
        if not canary_gate.get("passed"):
            raise FlywheelError("CANARY_GATE_FAILED", "灰度指标越界，不能全量", 409)
        candidate["status"] = "PROMOTED"
        candidate["promotedAt"] = utc_now()
        candidate["updatedAt"] = candidate["promotedAt"]
        self.store.save_candidate(tenant_id, candidate)
        self._ledger(
            tenant_id,
            candidate,
            "candidate.promoted",
            actor,
            from_status="CANARY",
            to_status="PROMOTED",
            detail={"canaryPercent": candidate.get("canaryPercent")},
        )
        return candidate

    def rollback_candidate(
        self,
        tenant_id: str,
        candidate_id: str,
        *,
        reason: str,
        actor: str,
    ) -> dict[str, Any]:
        candidate = self._require_candidate(tenant_id, candidate_id)
        self._require_status(
            candidate, {"CANARY", "PROMOTED"}, "CANDIDATE_NOT_ROLLBACKABLE"
        )
        previous = str(candidate.get("status"))
        candidate["status"] = "ROLLED_BACK"
        candidate["rollbackReason"] = str(reason or "人工回滚")
        candidate["rolledBackAt"] = utc_now()
        candidate["updatedAt"] = candidate["rolledBackAt"]
        self.store.save_candidate(tenant_id, candidate)
        self._ledger(
            tenant_id,
            candidate,
            "candidate.rolled_back",
            actor,
            from_status=previous,
            to_status="ROLLED_BACK",
            detail={"reason": str(reason or "人工回滚"), "auto": False},
        )
        return candidate

    def reject_candidate(
        self,
        tenant_id: str,
        candidate_id: str,
        *,
        reason: str,
        actor: str,
    ) -> dict[str, Any]:
        candidate = self._require_candidate(tenant_id, candidate_id)
        self._require_status(
            candidate, {"DRAFT", "EVALUATED", "APPROVED"}, "CANDIDATE_NOT_REJECTABLE"
        )
        previous = str(candidate.get("status"))
        candidate["status"] = "REJECTED"
        candidate["rejectReason"] = str(reason or "")
        candidate["updatedAt"] = utc_now()
        self.store.save_candidate(tenant_id, candidate)
        self._ledger(
            tenant_id,
            candidate,
            "candidate.rejected",
            actor,
            from_status=previous,
            to_status="REJECTED",
            detail={"reason": str(reason or "")},
        )
        return candidate

    def get_candidate(self, tenant_id: str, candidate_id: str) -> dict[str, Any]:
        return self._require_candidate(tenant_id, candidate_id)

    def list_candidates(
        self,
        tenant_id: str,
        *,
        status: str = "",
        kind: str = "",
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        return self.store.list_candidates(
            tenant_id, status=status, kind=kind, limit=limit
        )

    def list_ledger(
        self,
        tenant_id: str,
        *,
        candidate_id: str = "",
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        return self.store.list_ledger(tenant_id, candidate_id=candidate_id, limit=limit)

    # ------------------------------------------------------------
    # 真实灰度路由
    # ------------------------------------------------------------
    def route(
        self,
        tenant_id: str,
        *,
        kind: str,
        key: str,
        actor: str = "flywheel-router",
    ) -> dict[str, Any] | None:
        """按 CANARY 候选的百分比为本次 Run 选择版本并记账。

        只做选择，不应用 payload；调用方（Architect）读取 ``payload.model``
        后自行切换模型。未命中返回 None，保持基线行为。
        """
        if not str(key or "").strip():
            return None
        if self.force_candidate:
            forced = self.store.get_candidate(tenant_id, self.force_candidate)
            if forced and str(forced.get("kind") or "") == kind:
                self.store.append_ledger(
                    tenant_id,
                    build_ledger_event(
                        tenant_id=tenant_id,
                        candidate_id=str(forced.get("id") or ""),
                        event_type="candidate.routed",
                        actor=actor,
                        from_status=str(forced.get("status") or ""),
                        to_status=str(forced.get("status") or ""),
                        detail={
                            "key": str(key),
                            "bucket": 0,
                            "percent": 100,
                            "version": str(forced.get("version") or ""),
                            "forced": True,
                        },
                    ),
                )
                return {
                    "candidateId": str(forced.get("id") or ""),
                    "version": str(forced.get("version") or ""),
                    "kind": str(forced.get("kind") or ""),
                    "percent": 100,
                    "bucket": 0,
                    "payload": forced.get("payload") or {},
                    "forced": True,
                }
        candidates = self.store.list_candidates(
            tenant_id, status="CANARY", kind=kind, limit=1000
        )
        selected = select_canary(candidates, str(key))
        if not selected:
            return None
        self.store.append_ledger(
            tenant_id,
            build_ledger_event(
                tenant_id=tenant_id,
                candidate_id=str(selected["candidateId"]),
                event_type="candidate.routed",
                actor=actor,
                from_status="CANARY",
                to_status="CANARY",
                detail={
                    "key": str(key),
                    "bucket": selected["bucket"],
                    "percent": selected["percent"],
                    "version": selected["version"],
                },
            ),
        )
        return selected

    # ------------------------------------------------------------
    # 看板摘要
    # ------------------------------------------------------------
    def summary(self, tenant_id: str) -> dict[str, Any]:
        feedback = self.store.list_feedback(tenant_id, limit=100_000)
        datasets = self.store.list_datasets(tenant_id, limit=10_000)
        candidates = self.store.list_candidates(tenant_id, limit=10_000)
        statuses: dict[str, int] = {}
        kinds: dict[str, int] = {}
        for item in candidates:
            status = str(item.get("status") or "UNKNOWN")
            kind = str(item.get("kind") or "unknown")
            statuses[status] = statuses.get(status, 0) + 1
            kinds[kind] = kinds.get(kind, 0) + 1
        sources: dict[str, int] = {}
        for item in feedback:
            source = str(item.get("source") or "unknown")
            sources[source] = sources.get(source, 0) + 1
        return {
            "tenantId": tenant_id,
            "feedback": {"total": len(feedback), "sources": sources},
            "datasets": {
                "total": len(datasets),
                "latest": datasets[0]["version"] if datasets else "",
            },
            "candidates": {
                "total": len(candidates),
                "byStatus": statuses,
                "byKind": kinds,
                "pendingApproval": statuses.get("EVALUATED", 0),
                "inCanary": statuses.get("CANARY", 0),
            },
            "training": "not-performed",
        }

    # ------------------------------------------------------------
    # 内部
    # ------------------------------------------------------------
    def _require_candidate(self, tenant_id: str, candidate_id: str) -> dict[str, Any]:
        candidate = self.store.get_candidate(tenant_id, candidate_id)
        if not candidate:
            raise FlywheelError("CANDIDATE_NOT_FOUND", "候选不存在", 404)
        return candidate

    def _require_status(
        self, candidate: dict[str, Any], allowed: set[str], code: str
    ) -> None:
        status = str(candidate.get("status") or "")
        if status not in allowed:
            raise FlywheelError(
                code,
                f"当前状态 {status} 不允许该操作（允许：{sorted(allowed)}）",
                409,
            )
        if status not in ALLOWED_TRANSITIONS:
            raise FlywheelError(
                "CANDIDATE_STATE_INVALID", f"未知候选状态 {status}", 500
            )

    def _ledger(
        self,
        tenant_id: str,
        candidate: dict[str, Any],
        event_type: str,
        actor: str,
        *,
        from_status: str,
        to_status: str,
        detail: dict[str, Any] | None = None,
    ) -> None:
        self.store.append_ledger(
            tenant_id,
            build_ledger_event(
                tenant_id=tenant_id,
                candidate_id=str(candidate.get("id") or ""),
                event_type=event_type,
                actor=actor or "system",
                from_status=from_status,
                to_status=to_status,
                detail=detail,
            ),
        )


_service: FlywheelService | None = None
_service_lock = threading.Lock()


def get_flywheel_service() -> FlywheelService:
    global _service
    if _service is None:
        with _service_lock:
            if _service is None:
                _service = FlywheelService()
    return _service


def reset_flywheel_service() -> None:
    """测试 / 多租户隔离用例使用。"""
    global _service
    with _service_lock:
        _service = None


__all__ = [
    "FlywheelError",
    "FlywheelService",
    "get_flywheel_service",
    "reset_flywheel_service",
]
