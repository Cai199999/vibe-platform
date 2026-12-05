#!/usr/bin/env python3
"""飞轮回滚演练：失败注入 → 回滚 → 状态恢复。

覆盖三条路径：
1. 灰度自动回滚：候选通过评测/审批后，注入越界指标触发自动回滚；
2. 人工回滚：灰度中由值班人主动回滚；
3. 迭代门禁回滚：任务门禁失败 → 迭代 ROLLED_BACK → 任务回到 TODO →
   下一轮修正指标后重新 PROMOTED，验证状态真正恢复。

输出 ``reports/flywheel/rollback-drill-<ts>.json``，并在 stdout 打印摘要。
默认使用独立租户 ``rollback-drill``，不会污染正式计划。
"""

from __future__ import annotations

import argparse
import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BASE_URL = os.environ.get("AI_CORE_BASE_URL", "http://localhost:8100").rstrip("/")
DEFAULT_TENANT = "rollback-drill"


def _request(
    method: str,
    path: str,
    *,
    tenant: str,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    url = f"{BASE_URL}{path}"
    body = None
    headers = {"X-Tenant-Id": tenant}
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"{method} {path} -> HTTP {exc.code}: {detail}") from exc
    if not raw:
        return {}
    data = json.loads(raw)
    return data if isinstance(data, dict) else {"items": data}


def _candidate_id(response: dict[str, Any]) -> str:
    candidate = response.get("candidate") or response
    for key in ("candidateId", "id"):
        value = candidate.get(key) if isinstance(candidate, dict) else None
        if value:
            return str(value)
    raise RuntimeError(f"响应缺少 candidateId: {response}")


def _candidate_status(response: dict[str, Any]) -> str:
    candidate = response.get("candidate") or response
    return str(candidate.get("status") or "")


def _now_ms() -> int:
    return int(time.time() * 1000)


def _elapsed_ms(start: int) -> int:
    return _now_ms() - start


def canary_auto_rollback(tenant: str, stamp: str) -> dict[str, Any]:
    """注入越界灰度指标，验证自动回滚与审计台账。"""
    started = _now_ms()
    base_quality = 0.9
    candidate = _request(
        "POST",
        "/api/v1/internal/flywheel/candidates",
        tenant=tenant,
        payload={
            "kind": "prompt",
            "version": f"drill-auto-{stamp}",
            "description": "回滚演练：自动回滚",
            "payload": {"promptVersion": "drill"},
            "baselineMetrics": {
                "quality": base_quality,
                "latency_ms": 1000,
                "error_rate": 0.01,
            },
            "createdBy": "drill-bot",
        },
    )
    cid = _candidate_id(candidate)
    _request(
        "POST",
        f"/api/v1/internal/flywheel/candidates/{cid}/evaluate",
        tenant=tenant,
        payload={
            "candidateMetrics": {
                "quality": base_quality,
                "latency_ms": 1050,
                "error_rate": 0.01,
            },
            "actor": "drill-bot",
        },
    )
    _request(
        "POST",
        f"/api/v1/internal/flywheel/candidates/{cid}/approve",
        tenant=tenant,
        payload={"approvedBy": "drill-bot", "note": "演练审批"},
    )
    _request(
        "POST",
        f"/api/v1/internal/flywheel/candidates/{cid}/canary",
        tenant=tenant,
        payload={"percent": 10, "actor": "drill-bot"},
    )
    result = _request(
        "POST",
        f"/api/v1/internal/flywheel/candidates/{cid}/canary-metrics",
        tenant=tenant,
        payload={
            "metrics": {
                "quality": 0.5,
                "latency_ms": 1200,
                "error_rate": 0.05,
            },
            "actor": "drill-bot",
        },
    )
    ledger = _request(
        "GET",
        f"/api/v1/internal/flywheel/candidates/{cid}/ledger",
        tenant=tenant,
    )
    events = [item.get("type") for item in ledger.get("items") or []]
    status = _candidate_status(result)
    ok = (
        result.get("autoRolledBack") is True
        and status == "ROLLED_BACK"
        and "candidate.canary_rolled_back" in events
    )
    return {
        "name": "canary_auto_rollback",
        "candidateId": cid,
        "injected": {"quality": 0.5, "baselineQuality": base_quality},
        "status": status,
        "autoRolledBack": bool(result.get("autoRolledBack")),
        "ledgerEvents": events,
        "ok": ok,
        "elapsedMs": _elapsed_ms(started),
    }


def canary_manual_rollback(tenant: str, stamp: str) -> dict[str, Any]:
    """灰度中人工回滚，验证值班操作与状态落库。"""
    started = _now_ms()
    candidate = _request(
        "POST",
        "/api/v1/internal/flywheel/candidates",
        tenant=tenant,
        payload={
            "kind": "prompt",
            "version": f"drill-manual-{stamp}",
            "description": "回滚演练：人工回滚",
            "payload": {"promptVersion": "drill"},
            "baselineMetrics": {
                "quality": 0.9,
                "latency_ms": 1000,
                "error_rate": 0.01,
            },
            "createdBy": "drill-bot",
        },
    )
    cid = _candidate_id(candidate)
    _request(
        "POST",
        f"/api/v1/internal/flywheel/candidates/{cid}/evaluate",
        tenant=tenant,
        payload={
            "candidateMetrics": {
                "quality": 0.9,
                "latency_ms": 1010,
                "error_rate": 0.01,
            },
            "actor": "drill-bot",
        },
    )
    _request(
        "POST",
        f"/api/v1/internal/flywheel/candidates/{cid}/approve",
        tenant=tenant,
        payload={"approvedBy": "drill-bot", "note": "演练审批"},
    )
    _request(
        "POST",
        f"/api/v1/internal/flywheel/candidates/{cid}/canary",
        tenant=tenant,
        payload={"percent": 10, "actor": "drill-bot"},
    )
    result = _request(
        "POST",
        f"/api/v1/internal/flywheel/candidates/{cid}/rollback",
        tenant=tenant,
        payload={"actor": "drill-operator", "reason": "演练：线上错误率上升"},
    )
    status = _candidate_status(result)
    return {
        "name": "canary_manual_rollback",
        "candidateId": cid,
        "reason": (result.get("candidate") or result).get("rollbackReason", ""),
        "status": status,
        "ok": status == "ROLLED_BACK",
        "elapsedMs": _elapsed_ms(started),
    }


def loop_gate_rollback(tenant: str, stamp: str) -> dict[str, Any]:
    """门禁失败 → ROLLED_BACK → 任务回 TODO → 修正后 PROMOTED。"""
    started = _now_ms()
    plan_response = _request(
        "POST",
        "/api/v1/internal/flywheel/loop/plans",
        tenant=tenant,
        payload={
            "version": "v1",
            "source": f"rollback-drill-{stamp}",
            "signals": [
                {
                    "goalId": "G1",
                    "title": "回滚演练：失败注入→回滚→状态恢复",
                    "score": 50,
                    "target": 90,
                    "gaps": ["回滚"],
                    "evidence": "drill",
                }
            ],
        },
    )
    plan = plan_response.get("plan") or {}
    task_ids = [task.get("taskId") for task in plan.get("tasks") or []]
    if not task_ids:
        raise RuntimeError(f"计划缺少任务: {plan_response}")

    first = _request(
        "POST",
        "/api/v1/internal/flywheel/loop/iterations",
        tenant=tenant,
        payload={"maxTasks": 1},
    )
    iteration = first.get("iteration") or {}
    task_id = task_ids[0]
    injected = _request(
        "POST",
        f"/api/v1/internal/flywheel/loop/tasks/{task_id}/complete",
        tenant=tenant,
        payload={
            "status": "DONE",
            "metrics": {"rollbackRecoveryRate": 0.0},
            "evidence": ["drill: 注入门禁失败 rollbackRecoveryRate=0"],
            "note": "演练：模拟门禁失败",
        },
    )
    rolled_back = _request(
        "POST",
        "/api/v1/internal/flywheel/loop/iterations/finish",
        tenant=tenant,
        payload={"reason": "演练：门禁失败回滚"},
    )
    rolled = rolled_back.get("iteration") or {}
    injected_task = injected.get("task") or injected
    rollback_ok = (
        rolled.get("status") == "ROLLED_BACK"
        and injected_task.get("status") == "FAILED"
    )
    if not rollback_ok:
        return {
            "name": "loop_gate_rollback",
            "planId": plan.get("planId"),
            "taskId": task_id,
            "iterationId": iteration.get("iterationId"),
            "rollbackStatus": rolled.get("status"),
            "ok": False,
            "elapsedMs": _elapsed_ms(started),
            "detail": "门禁失败未触发回滚",
        }

    # 回滚后任务必须回到 TODO，才能在下一轮重新执行。
    status_response = _request(
        "GET", "/api/v1/internal/flywheel/loop/status", tenant=tenant
    )
    ready = status_response.get("readyTaskIds") or []
    recovered_todo = task_id in ready

    retry = _request(
        "POST",
        "/api/v1/internal/flywheel/loop/iterations",
        tenant=tenant,
        payload={"maxTasks": 1},
    )
    retry_iteration = retry.get("iteration") or {}
    _request(
        "POST",
        f"/api/v1/internal/flywheel/loop/tasks/{task_id}/complete",
        tenant=tenant,
        payload={
            "status": "DONE",
            "metrics": {"rollbackRecoveryRate": 1.0},
            "evidence": ["drill: 修正后 rollbackRecoveryRate=1.0"],
            "note": "演练：回滚后重试",
        },
    )
    promoted = _request(
        "POST",
        "/api/v1/internal/flywheel/loop/iterations/finish",
        tenant=tenant,
        payload={"reason": "演练：恢复后重新通过门禁"},
    )
    promoted_iteration = promoted.get("iteration") or {}
    promoted_ok = promoted_iteration.get("status") == "PROMOTED"
    return {
        "name": "loop_gate_rollback",
        "planId": plan.get("planId"),
        "taskId": task_id,
        "iterationId": iteration.get("iterationId"),
        "rollbackStatus": rolled.get("status"),
        "taskStatusAfterRollback": "TODO" if recovered_todo else "NOT_READY",
        "retryIterationId": retry_iteration.get("iterationId"),
        "recoveredStatus": promoted_iteration.get("status"),
        "ok": bool(rollback_ok and recovered_todo and promoted_ok),
        "elapsedMs": _elapsed_ms(started),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="飞轮回滚演练")
    parser.add_argument("--tenant", default=DEFAULT_TENANT)
    parser.add_argument(
        "--output",
        default="",
        help="报告路径；默认 reports/flywheel/rollback-drill-<ts>.json",
    )
    args = parser.parse_args()

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    drills = [
        canary_auto_rollback(args.tenant, stamp),
        canary_manual_rollback(args.tenant, stamp),
        loop_gate_rollback(args.tenant, stamp),
    ]
    successes = sum(1 for drill in drills if drill["ok"])
    recovery_rate = successes / len(drills) if drills else 0.0
    report = {
        "generatedAt": stamp,
        "baseUrl": BASE_URL,
        "tenant": args.tenant,
        "drills": drills,
        "rollbackRecoveryRate": round(recovery_rate, 4),
        "rollbackRate": round(successes / len(drills), 4),
        "recoveryMs": {drill["name"]: drill["elapsedMs"] for drill in drills},
        "ok": recovery_rate >= 1.0,
    }
    output = (
        Path(args.output)
        if args.output
        else Path(f"reports/flywheel/rollback-drill-{stamp}.json")
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "ok": report["ok"],
                "rollbackRecoveryRate": report["rollbackRecoveryRate"],
                "drills": [
                    {
                        "name": drill["name"],
                        "ok": drill["ok"],
                        "status": drill.get("status") or drill.get("recoveredStatus"),
                        "elapsedMs": drill["elapsedMs"],
                    }
                    for drill in drills
                ],
                "report": str(output),
            },
            ensure_ascii=False,
        )
    )
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
