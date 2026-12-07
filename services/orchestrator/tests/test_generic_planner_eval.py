"""通用规划器真实任务评测：分类、校验、关键步骤与基线退化。"""

from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from ai_core.planning.evaluation import (
    PlannerEvalError,
    evaluate_generic_planner,
    load_task_set,
)
from ai_core.planning.generic import build_generic_plan, infer_task_kind

_TASK_SET = (
    Path(__file__).resolve().parents[1] / "config" / "planner_eval" / "tasks.json"
)


def _task(
    task_id: str, title: str, expected: str, keys: list[str] | None = None
) -> dict:
    return {
        "id": task_id,
        "title": title,
        "objective": title,
        "expectedKind": expected,
        "requiredStepKeys": keys or [],
    }


class GenericPlannerEvalTest(unittest.TestCase):
    def test_bundled_task_set_passes_all_cases(self) -> None:
        report = evaluate_generic_planner(load_task_set(_TASK_SET))

        metrics = report["metrics"]
        self.assertGreaterEqual(metrics["caseCount"], 8)
        self.assertEqual(metrics["genericPlannerCases"], metrics["caseCount"])
        self.assertEqual(metrics["categoryAccuracy"], 1.0)
        self.assertEqual(metrics["validationPassRate"], 1.0)
        self.assertEqual(report["comparison"]["status"], "NO_BASELINE")
        self.assertTrue(all(item["passed"] for item in report["perCase"]))

    def test_wrong_expected_kind_is_reported(self) -> None:
        task_set = {
            "version": "test",
            "tasks": [_task("x1", "修复登录 500", "ops", ["reproduce"])],
        }

        report = evaluate_generic_planner(task_set)

        case = report["perCase"][0]
        self.assertFalse(case["passed"])
        self.assertEqual(case["actualKind"], "bugfix")
        self.assertFalse(case["categoryMatch"])
        self.assertEqual(report["metrics"]["genericPlannerCases"], 0)

    def test_missing_required_step_is_reported(self) -> None:
        task_set = {
            "version": "test",
            "tasks": [_task("x2", "修复登录 500", "bugfix", ["not_a_step"])],
        }

        report = evaluate_generic_planner(task_set)

        self.assertEqual(report["perCase"][0]["missingStepKeys"], ["not_a_step"])
        self.assertEqual(report["metrics"]["passRate"], 0.0)

    def test_baseline_regression_is_flagged(self) -> None:
        task_set = load_task_set(_TASK_SET)
        baseline = {
            "version": "previous",
            "metrics": {
                "passRate": 1.0,
                "categoryAccuracy": 1.0,
                "validationPassRate": 1.0,
                "requiredStepsPassRate": 1.0,
            },
        }
        regressed = copy.deepcopy(task_set)
        regressed["tasks"][0]["expectedKind"] = "ops"

        report = evaluate_generic_planner(regressed, baseline=baseline)

        self.assertEqual(report["comparison"]["status"], "REGRESSED")
        self.assertTrue(report["comparison"]["regressions"])

    def test_duplicate_ids_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tasks.json"
            path.write_text(
                json.dumps(
                    {
                        "tasks": [
                            _task("dup", "修复 A", "bugfix"),
                            _task("dup", "修复 B", "bugfix"),
                        ]
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaises(PlannerEvalError):
                load_task_set(path)

    def test_specific_kind_wins_keyword_tie(self) -> None:
        self.assertEqual(
            infer_task_kind("给 users 表增加 phone 字段并写迁移"), "migration"
        )
        plan = build_generic_plan(
            {
                "title": "给 users 表增加 phone 字段并写迁移",
                "objective": "通过 Flyway 迁移新增字段并准备回滚",
            }
        )
        self.assertEqual(plan["kind"], "migration")
        self.assertIn("step_4_apply", {step["stepId"] for step in plan["steps"]})


if __name__ == "__main__":
    unittest.main()
