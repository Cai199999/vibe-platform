"""通用规划器的真实任务评测。

评测集只给任务标题 / 目标（不带 kind），检查三件事：

- 任务分类是否正确（``infer_task_kind`` 的输出 == expectedKind）；
- 计划是否通过 ``validate_generic_plan``（依赖、验收、回滚点齐全）；
- 模板关键步骤是否真的出现（防止“分类对了但计划缺步骤”）。

输出可直接作为飞轮 ``genericPlannerCases`` 门禁指标。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ai_core.flywheel.models import utc_now
from ai_core.planning.generic import build_generic_plan, validate_generic_plan

_TOLERANCE = 0.01


class PlannerEvalError(Exception):
    """评测集不合法。"""


def load_task_set(path: str | Path) -> dict[str, Any]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    tasks = payload.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        raise PlannerEvalError("评测集 tasks 不能为空")
    seen: set[str] = set()
    for index, item in enumerate(tasks, start=1):
        if not isinstance(item, dict):
            raise PlannerEvalError(f"第 {index} 条任务不是对象")
        task_id = str(item.get("id") or "").strip()
        title = str(item.get("title") or "").strip()
        if not task_id or not title:
            raise PlannerEvalError(f"第 {index} 条任务缺少 id / title")
        if task_id in seen:
            raise PlannerEvalError(f"任务 id 重复：{task_id}")
        seen.add(task_id)
        if not str(item.get("expectedKind") or "").strip():
            raise PlannerEvalError(f"{task_id} 缺少 expectedKind")
        required = item.get("requiredStepKeys") or []
        if not isinstance(required, list) or not all(
            isinstance(key, str) and key for key in required
        ):
            raise PlannerEvalError(f"{task_id} 的 requiredStepKeys 非法")
    payload.setdefault("version", "generic-planner-eval")
    return payload


def _step_keys(plan: dict[str, Any]) -> set[str]:
    keys: set[str] = set()
    for step in plan.get("steps") or []:
        step_id = str(step.get("stepId") or "")
        # step_3_fix -> fix；兼容 key 内含下划线。
        parts = step_id.split("_", 2)
        if len(parts) == 3:
            keys.add(parts[2])
    return keys


def evaluate_generic_planner(
    task_set: dict[str, Any],
    *,
    baseline: dict[str, Any] | None = None,
) -> dict[str, Any]:
    per_case: list[dict[str, Any]] = []
    passed = 0
    category_ok = 0
    validation_ok = 0
    required_ok = 0
    for item in task_set["tasks"]:
        expected_kind = str(item["expectedKind"])
        required = [str(key) for key in (item.get("requiredStepKeys") or [])]
        try:
            plan = build_generic_plan(
                {"title": item["title"], "objective": item.get("objective", "")}
            )
            issues = validate_generic_plan(plan)
            actual_kind = str(plan.get("kind") or "")
        except Exception as exc:  # noqa: BLE001 - 单条任务失败要进入报告
            per_case.append(
                {
                    "id": item["id"],
                    "title": item["title"],
                    "expectedKind": expected_kind,
                    "actualKind": "",
                    "categoryMatch": False,
                    "validationIssues": [f"规划失败：{exc}"],
                    "missingStepKeys": required,
                    "passed": False,
                }
            )
            continue
        keys = _step_keys(plan)
        missing = [key for key in required if key not in keys]
        category_match = actual_kind == expected_kind
        validation_pass = not issues
        required_pass = not missing
        case_passed = category_match and validation_pass and required_pass
        passed += int(case_passed)
        category_ok += int(category_match)
        validation_ok += int(validation_pass)
        required_ok += int(required_pass)
        per_case.append(
            {
                "id": item["id"],
                "title": item["title"],
                "expectedKind": expected_kind,
                "actualKind": actual_kind,
                "categoryMatch": category_match,
                "validationIssues": issues,
                "missingStepKeys": missing,
                "stepKeys": sorted(keys),
                "passed": case_passed,
            }
        )

    total = len(per_case)
    metrics = {
        "caseCount": total,
        "genericPlannerCases": passed,
        "passRate": round(passed / total, 4) if total else 0.0,
        "categoryAccuracy": round(category_ok / total, 4) if total else 0.0,
        "validationPassRate": round(validation_ok / total, 4) if total else 0.0,
        "requiredStepsPassRate": round(required_ok / total, 4) if total else 0.0,
    }
    return {
        "version": task_set.get("version") or "generic-planner-eval",
        "generatedAt": utc_now(),
        "metrics": metrics,
        "comparison": _compare(metrics, baseline),
        "perCase": per_case,
    }


def _compare(
    metrics: dict[str, Any], baseline: dict[str, Any] | None
) -> dict[str, Any]:
    if not baseline:
        return {"status": "NO_BASELINE", "regressions": []}
    previous = baseline.get("metrics") or {}
    regressions: list[dict[str, Any]] = []
    for key in (
        "passRate",
        "categoryAccuracy",
        "validationPassRate",
        "requiredStepsPassRate",
    ):
        before = float(previous.get(key) or 0.0)
        current = float(metrics.get(key) or 0.0)
        if current + _TOLERANCE < before:
            regressions.append({"metric": key, "previous": before, "current": current})
    status = "REGRESSED" if regressions else "OK"
    if not regressions and all(
        float(metrics.get(key) or 0.0) > float(previous.get(key) or 0.0)
        for key in ("passRate",)
    ):
        status = "IMPROVED"
    return {
        "status": status,
        "baselineVersion": baseline.get("version") or "",
        "baselineMetrics": previous,
        "regressions": regressions,
    }


__all__ = [
    "PlannerEvalError",
    "evaluate_generic_planner",
    "load_task_set",
]
