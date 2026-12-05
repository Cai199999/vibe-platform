"""飞轮改进循环：计划 → 迭代 → 任务门禁 → 晋级 / 回滚。

循环只消费目标信号与任务证据，不要求用户临时选择任务：
启动、推进、验收和回退都由计划与门禁决定。任务执行器可以是代码、
评测或评审；本模块负责顺序、依赖、状态与审计。
"""

from __future__ import annotations

import logging
import operator
import threading
from pathlib import Path
from typing import Any, Iterable

from ai_core.decisions.ledger import (
    DECISION_FLYWHEEL_GATE,
    DecisionLedger,
)
from ai_core.flywheel.models import new_id, utc_now
from ai_core.flywheel.planner import decompose_signals
from ai_core.flywheel.service import FlywheelError
from ai_core.flywheel.store import FlywheelStore

_COMPARE = {
    ">=": operator.ge,
    ">": operator.gt,
    "==": operator.eq,
    "<=": operator.le,
    "<": operator.lt,
}
_MAX_ATTEMPTS = 3
logger = logging.getLogger(__name__)


def _record_iteration_decision(
    ledger: DecisionLedger,
    tenant_id: str,
    plan: dict[str, Any],
    iteration: dict[str, Any],
) -> None:
    """把迭代晋级/回滚写入统一决策台账；台账故障不影响主流程。"""
    try:
        results = iteration.get("results") or {}
        failed_task_ids = [
            task_id
            for task_id, result in results.items()
            if str((result or {}).get("status")) == "FAILED"
        ]
        ledger.record(
            tenant_id=tenant_id,
            kind=DECISION_FLYWHEEL_GATE,
            subject=f"iteration:{iteration.get('iterationId')}",
            outcome=(
                "PROMOTE" if str(iteration.get("status")) == "PROMOTED" else "ROLLBACK"
            ),
            actor="flywheel",
            reason=str(iteration.get("reason") or ""),
            policy={
                "planId": plan.get("planId"),
                "version": iteration.get("version"),
            },
            evidence=[
                f"{task_id}:{result.get('note') or result.get('status')}"
                for task_id, result in results.items()
            ],
            metadata={
                "taskIds": list(iteration.get("taskIds") or []),
                "failedTaskIds": failed_task_ids,
            },
        )
    except Exception:  # noqa: BLE001 - 审计故障不得阻断迭代
        logger.warning("decision ledger write failed", exc_info=True)


class FlywheelLoop:
    """按版本化计划推进改进迭代。"""

    def __init__(self, root: str | Path | None = None) -> None:
        if root is None:
            from ai_core.config import get_settings

            root = get_settings().flywheel_data_dir
        self.store = FlywheelStore(Path(root))
        # 决策台账与飞轮数据同级，测试用临时目录时天然隔离。
        self.decisions = DecisionLedger(Path(root).parent / "decisions")

    # ------------------------------------------------------------
    # 计划
    # ------------------------------------------------------------
    def create_plan(
        self,
        tenant_id: str,
        signals: Iterable[dict[str, Any]],
        *,
        version: str = "v1",
        source: str = "",
        execution_policy: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        try:
            plan = decompose_signals(signals, version=version, source=source)
        except ValueError as exc:
            raise FlywheelError(
                "LOOP_SIGNALS_EMPTY",
                "改进计划至少需要一个目标信号",
                400,
            ) from exc
        plan["tenantId"] = tenant_id
        # 计划级成本 / 质量协商结果随计划持久化，迭代与运行记录共享同一份决策。
        if execution_policy:
            plan["executionPolicy"] = dict(execution_policy)
        self.store.save_plan(tenant_id, plan)
        state = self.store.get_loop_state(tenant_id)
        state.update(
            {
                "tenantId": tenant_id,
                "planId": plan["planId"],
                "updatedAt": utc_now(),
            }
        )
        # 新计划从干净迭代开始；历史保留，便于跨版本回溯。
        state["activeIteration"] = None
        state.setdefault("history", [])
        self.store.save_loop_state(tenant_id, state)
        self._event(
            tenant_id,
            "plan.created",
            planId=plan["planId"],
            detail={
                **(plan.get("summary") or {}),
                "executionPolicy": plan.get("executionPolicy") or {},
            },
        )
        return plan

    def status(self, tenant_id: str) -> dict[str, Any]:
        state = self.store.get_loop_state(tenant_id)
        plan = self._active_plan(tenant_id, state)
        tasks = list((plan or {}).get("tasks") or [])
        ready = self._ready_tasks(tasks)
        return {
            "tenantId": tenant_id,
            "plan": plan,
            "iteration": state.get("activeIteration"),
            "history": list(state.get("history") or [])[-10:],
            "progress": self._progress(tasks),
            "readyTaskIds": [task["taskId"] for task in ready],
        }

    def list_plans(self, tenant_id: str, *, limit: int = 20) -> list[dict[str, Any]]:
        return self.store.list_plans(tenant_id, limit=limit)

    # ------------------------------------------------------------
    # 迭代
    # ------------------------------------------------------------
    def start_iteration(self, tenant_id: str, *, max_tasks: int = 3) -> dict[str, Any]:
        state = self.store.get_loop_state(tenant_id)
        plan = self._require_plan(tenant_id, state)
        active = state.get("activeIteration")
        if isinstance(active, dict) and active.get("status") == "RUNNING":
            return active

        ready = self._ready_tasks(plan["tasks"])
        if not ready:
            raise FlywheelError(
                "LOOP_NO_READY_TASK",
                "当前计划没有可执行任务；请先完成任务或检查依赖",
                409,
            )
        selected = ready[: max(1, min(10, int(max_tasks or 3)))]
        number = len(state.get("history") or []) + 1
        now = utc_now()
        iteration = {
            "iterationId": new_id("iter"),
            "number": number,
            "planId": plan["planId"],
            "version": f"{plan.get('version') or 'v1'}.{number}",
            "status": "RUNNING",
            "taskIds": [task["taskId"] for task in selected],
            "results": {},
            "startedAt": now,
            "completedAt": "",
            "reason": "",
        }
        for task in plan["tasks"]:
            if task["taskId"] in iteration["taskIds"]:
                task["status"] = "RUNNING"
                task["updatedAt"] = now
        state["activeIteration"] = iteration
        state["updatedAt"] = now
        self.store.save_plan(tenant_id, plan)
        self.store.save_loop_state(tenant_id, state)
        self._event(
            tenant_id,
            "iteration.started",
            planId=plan["planId"],
            iterationId=iteration["iterationId"],
            taskIds=iteration["taskIds"],
            detail={
                "version": iteration["version"],
                "executionPolicy": plan.get("executionPolicy") or {},
            },
        )
        iteration["tasks"] = selected
        return iteration

    def complete_task(
        self,
        tenant_id: str,
        task_id: str,
        *,
        status: str = "DONE",
        metrics: dict[str, Any] | None = None,
        evidence: Iterable[str] | None = None,
        note: str = "",
    ) -> dict[str, Any]:
        state = self.store.get_loop_state(tenant_id)
        plan = self._require_plan(tenant_id, state)
        iteration = state.get("activeIteration")
        if not isinstance(iteration, dict) or iteration.get("status") != "RUNNING":
            raise FlywheelError("LOOP_NO_ITERATION", "当前没有进行中的迭代", 409)
        if task_id not in (iteration.get("taskIds") or []):
            raise FlywheelError(
                "LOOP_TASK_NOT_IN_ITERATION",
                f"任务 {task_id} 不在当前迭代中",
                400,
            )
        task = next(
            (item for item in plan["tasks"] if item["taskId"] == task_id),
            None,
        )
        if task is None:
            raise FlywheelError("LOOP_TASK_NOT_FOUND", f"未知任务 {task_id}", 404)

        outcome = str(status or "DONE").upper()
        if outcome not in {"DONE", "FAILED"}:
            raise FlywheelError(
                "LOOP_TASK_STATUS_INVALID", "任务状态只能是 DONE / FAILED", 400
            )
        metrics = dict(metrics or {})
        evidence_items = [str(item) for item in (evidence or []) if str(item)]
        if outcome == "DONE" and task.get("gate"):
            gate = task["gate"]
            metric = str(gate.get("metric") or "")
            if metric not in metrics:
                raise FlywheelError(
                    "LOOP_METRIC_MISSING",
                    f"任务门禁需要指标 {metric}",
                    400,
                )
            actual = metrics[metric]
            expected = gate.get("value")
            op = str(gate.get("op") or ">=")
            compare = _COMPARE.get(op)
            if compare is None:
                raise FlywheelError(
                    "LOOP_GATE_OP_INVALID", f"不支持的门禁运算符 {op}", 400
                )
            try:
                passed = bool(compare(actual, expected))
            except TypeError as exc:
                raise FlywheelError(
                    "LOOP_GATE_VALUE_INVALID",
                    f"门禁指标 {metric} 无法比较：{actual} {op} {expected}",
                    400,
                ) from exc
            if not passed:
                outcome = "FAILED"
                note = note or f"门禁未通过：{metric}={actual} 不满足 {op} {expected}"

        now = utc_now()
        task["status"] = outcome
        task["attempts"] = int(task.get("attempts") or 0) + 1
        task["updatedAt"] = now
        task["metrics"] = metrics
        if evidence_items:
            task["evidence"] = list(task.get("evidence") or []) + evidence_items
        if note:
            task["note"] = note
        iteration.setdefault("results", {})[task_id] = {
            "status": outcome,
            "metrics": metrics,
            "evidence": evidence_items,
            "note": note,
            "at": now,
        }
        state["activeIteration"] = iteration
        state["updatedAt"] = now
        self.store.save_plan(tenant_id, plan)
        self.store.save_loop_state(tenant_id, state)
        self._event(
            tenant_id,
            "task.completed",
            planId=plan["planId"],
            iterationId=iteration["iterationId"],
            taskId=task_id,
            detail={"status": outcome, "metrics": metrics, "note": note},
        )
        return task

    def finish_iteration(self, tenant_id: str, *, reason: str = "") -> dict[str, Any]:
        state = self.store.get_loop_state(tenant_id)
        plan = self._require_plan(tenant_id, state)
        iteration = state.get("activeIteration")
        if not isinstance(iteration, dict) or iteration.get("status") != "RUNNING":
            raise FlywheelError("LOOP_NO_ITERATION", "当前没有进行中的迭代", 409)
        selected = [
            task
            for task in plan["tasks"]
            if task["taskId"] in (iteration.get("taskIds") or [])
        ]
        pending = [task for task in selected if task["status"] == "RUNNING"]
        if pending:
            raise FlywheelError(
                "LOOP_TASKS_PENDING",
                "仍有任务未完成：" + "、".join(task["taskId"] for task in pending),
                409,
            )
        failed = [task for task in selected if task["status"] == "FAILED"]
        now = utc_now()
        if failed:
            iteration["status"] = "ROLLED_BACK"
            for task in failed:
                if int(task.get("attempts") or 0) >= _MAX_ATTEMPTS:
                    task["status"] = "BLOCKED"
                else:
                    task["status"] = "TODO"
                task["updatedAt"] = now
            iteration["reason"] = reason or (
                "门禁失败：" + "、".join(task["taskId"] for task in failed)
            )
        else:
            iteration["status"] = "PROMOTED"
            iteration["reason"] = reason
        iteration["completedAt"] = now
        state.setdefault("history", []).append(iteration)
        state["activeIteration"] = None
        state["updatedAt"] = now
        self.store.save_plan(tenant_id, plan)
        self.store.save_loop_state(tenant_id, state)
        _record_iteration_decision(self.decisions, tenant_id, plan, iteration)
        self._event(
            tenant_id,
            "iteration.finished",
            planId=plan["planId"],
            iterationId=iteration["iterationId"],
            detail={
                "status": iteration["status"],
                "reason": iteration["reason"],
            },
        )
        return iteration

    def list_events(self, tenant_id: str, *, limit: int = 100) -> list[dict[str, Any]]:
        return self.store.list_loop_events(tenant_id, limit=limit)

    # ------------------------------------------------------------
    # 内部
    # ------------------------------------------------------------
    def _active_plan(
        self, tenant_id: str, state: dict[str, Any]
    ) -> dict[str, Any] | None:
        plan_id = str(state.get("planId") or "")
        if plan_id:
            plan = self.store.get_plan(tenant_id, plan_id)
            if plan is not None:
                return plan
        plans = self.store.list_plans(tenant_id, limit=1)
        return plans[0] if plans else None

    def _require_plan(self, tenant_id: str, state: dict[str, Any]) -> dict[str, Any]:
        plan = self._active_plan(tenant_id, state)
        if plan is None:
            raise FlywheelError(
                "LOOP_PLAN_NOT_FOUND",
                "还没有改进计划，请先根据目标信号生成计划",
                404,
            )
        return plan

    def _ready_tasks(self, tasks: list[dict[str, Any]]) -> list[dict[str, Any]]:
        by_id = {task["taskId"]: task for task in tasks}
        ready: list[dict[str, Any]] = []
        for task in tasks:
            if task.get("status") != "TODO":
                continue
            deps = [by_id.get(dep) for dep in task.get("dependsOn") or []]
            if any(dep is None or dep.get("status") != "DONE" for dep in deps):
                continue
            ready.append(task)
        ready.sort(
            key=lambda item: (
                -int(item.get("priority") or 0),
                str(item.get("risk") or ""),
                item["taskId"],
            )
        )
        return ready

    def _progress(self, tasks: list[dict[str, Any]]) -> dict[str, Any]:
        counts: dict[str, int] = {}
        for task in tasks:
            status = str(task.get("status") or "TODO")
            counts[status] = counts.get(status, 0) + 1
        return {"total": len(tasks), **counts}

    def _event(
        self,
        tenant_id: str,
        event_type: str,
        *,
        planId: str = "",
        iterationId: str = "",
        taskId: str = "",
        detail: dict[str, Any] | None = None,
        **extra: Any,
    ) -> None:
        payload = {
            "id": new_id("levent"),
            "tenantId": tenant_id,
            "type": event_type,
            "planId": planId,
            "iterationId": iterationId,
            "taskId": taskId,
            "detail": detail or {},
            "at": utc_now(),
        }
        payload.update(extra)
        self.store.append_loop_event(tenant_id, payload)


_loop: FlywheelLoop | None = None
_loop_lock = threading.Lock()


def get_flywheel_loop() -> FlywheelLoop:
    global _loop
    if _loop is None:
        with _loop_lock:
            if _loop is None:
                _loop = FlywheelLoop()
    return _loop


def reset_flywheel_loop() -> None:
    global _loop
    with _loop_lock:
        _loop = None


__all__ = ["FlywheelLoop", "get_flywheel_loop", "reset_flywheel_loop"]
