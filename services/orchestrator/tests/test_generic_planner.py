"""通用任务规划器与计划级成本 / 质量协商。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from types import SimpleNamespace

from ai_core.architect.contract import assemble_contract  # noqa: F401 - 导入校验
from ai_core.architect.service import _negotiate_execution_policy
from ai_core.domain.architect import ArchitectContract
from ai_core.flywheel.loop import FlywheelLoop
from ai_core.planning.generic import (
    PlanningError,
    build_generic_plan,
    infer_task_kind,
    validate_generic_plan,
)
from ai_core.planning.negotiation import negotiate_plan_profile


class GenericPlannerTest(unittest.TestCase):
    def test_migration_plan_has_dependencies_and_rollback_points(self) -> None:
        plan = build_generic_plan(
            {
                "title": "Flyway 迁移 BFF schema",
                "objective": "把 CREATE TABLE IF NOT EXISTS 收敛到版本化 migration",
                "kind": "migration",
                "constraints": ["不能停机"],
                "artifacts": ["V2 migration"],
            }
        )

        self.assertEqual(plan["kind"], "migration")
        self.assertGreaterEqual(len(plan["steps"]), 4)
        step_ids = {step["stepId"] for step in plan["steps"]}
        self.assertIn("step_4_apply", step_ids)
        for step in plan["steps"]:
            for dep in step["dependsOn"]:
                self.assertIn(dep, step_ids)
            self.assertTrue(step["acceptance"])
            self.assertTrue(step["rollback"]["action"])
        self.assertGreaterEqual(len(plan["rollbackPoints"]), 3)
        self.assertEqual(validate_generic_plan(plan), [])

    def test_bugfix_plan_is_inferred_without_explicit_kind(self) -> None:
        plan = build_generic_plan(
            {
                "title": "修复登录接口 500",
                "objective": "复现报错并补齐回归用例",
            }
        )

        self.assertEqual(plan["kind"], "bugfix")
        titles = [step["title"] for step in plan["steps"]]
        self.assertTrue(any("复现" in title for title in titles))
        self.assertTrue(any("回归" in title for title in titles))
        self.assertEqual(validate_generic_plan(plan), [])

    def test_evaluation_plan_contains_threshold_and_baseline(self) -> None:
        plan = build_generic_plan(
            {
                "taskId": "task_eval_recall",
                "title": "RAG 召回评测",
                "objective": "输出 Recall@K 并与基线对比",
                "kind": "eval",
            }
        )

        self.assertEqual(plan["taskId"], "task_eval_recall")
        self.assertEqual(plan["kind"], "evaluation")
        acceptance = " ".join(
            item for step in plan["steps"] for item in step["acceptance"]
        )
        self.assertIn("阈值", acceptance)
        self.assertIn("基线", acceptance)
        self.assertEqual(validate_generic_plan(plan), [])

    def test_validation_rejects_cycle_and_missing_rollback(self) -> None:
        plan = build_generic_plan({"title": "新增导出接口"})
        plan["steps"][0]["dependsOn"] = [plan["steps"][1]["stepId"]]
        plan["steps"][1]["dependsOn"] = [plan["steps"][0]["stepId"]]
        plan["steps"][0]["rollback"] = {}
        issues = validate_generic_plan(plan)
        self.assertTrue(any("环" in issue for issue in issues))
        self.assertTrue(any("回滚" in issue for issue in issues))

    def test_empty_request_is_rejected(self) -> None:
        with self.assertRaises(PlanningError) as ctx:
            build_generic_plan({"title": "  "})
        self.assertEqual(ctx.exception.code, "PLANNER_TITLE_REQUIRED")

    def test_infer_kind_supports_chinese_and_english(self) -> None:
        self.assertEqual(infer_task_kind("数据库迁移"), "migration")
        self.assertEqual(infer_task_kind("run benchmark skill"), "evaluation")
        self.assertEqual(infer_task_kind("whatever"), "code_feature")


class NegotiationTest(unittest.TestCase):
    def test_quality_tier_selects_default_profile(self) -> None:
        economy = negotiate_plan_profile(quality_tier="L1_PROTOTYPE")
        quality = negotiate_plan_profile(quality_tier="L3")
        self.assertEqual(economy["profile"], "economy")
        self.assertEqual(quality["profile"], "quality")
        self.assertEqual(quality["modelTier"], "strong")
        self.assertEqual(quality["status"], "OK")

    def test_budget_downgrades_profile(self) -> None:
        result = negotiate_plan_profile(
            quality_tier="L3_PRODUCTION",
            requested_profile="quality",
            budget_cny=0.15,
            base_cost_cny=0.2,
            task_count=1,
        )
        self.assertEqual(result["profile"], "economy")
        self.assertEqual(result["status"], "DEGRADED")
        self.assertTrue(result["withinBudget"])
        self.assertTrue(result["adjustments"])

    def test_budget_can_reject_even_economy(self) -> None:
        result = negotiate_plan_profile(
            requested_profile="economy",
            budget_cny=0.01,
            base_cost_cny=0.2,
        )
        self.assertEqual(result["status"], "REJECTED")
        self.assertFalse(result["withinBudget"])

    def test_unknown_profile_is_rejected(self) -> None:
        with self.assertRaises(PlanningError):
            negotiate_plan_profile(requested_profile="ultra")


class ArchitectExecutionPolicyTest(unittest.TestCase):
    def test_service_helper_negotiates_from_request(self) -> None:
        request = SimpleNamespace(
            quality_tier="L3_PRODUCTION",
            cost_profile="economy",
            budget_cny=None,
        )
        policy = _negotiate_execution_policy(request)
        self.assertEqual(policy["profile"], "economy")
        self.assertEqual(policy["requestedQualityTier"], "L3_PRODUCTION")

    def test_contract_exposes_execution_policy(self) -> None:
        policy = negotiate_plan_profile(quality_tier="L2_STANDARD")
        contract = ArchitectContract(
            contract_id="ctr_test",
            run_id="run_test",
            app_shape="lightweight_web",
            confidence_score=0.9,
            contract_markdown="# test",
            execution_policy=policy,
        )
        payload = contract.model_dump(mode="json", by_alias=True)
        self.assertEqual(payload["executionPolicy"]["profile"], "balanced")
        self.assertEqual(payload["executionPolicy"]["status"], "OK")


class FlywheelPolicyPersistenceTest(unittest.TestCase):
    def test_plan_and_iteration_record_execution_policy(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            loop = FlywheelLoop(Path(tmp))
            policy = negotiate_plan_profile(quality_tier="L2_STANDARD")
            plan = loop.create_plan(
                "tenant_test",
                [
                    {
                        "goalId": "G3",
                        "title": "任务规划",
                        "score": 70,
                        "target": 90,
                        "gaps": ["缺通用任务规划器"],
                    }
                ],
                execution_policy=policy,
            )
            self.assertEqual(plan["executionPolicy"]["profile"], "balanced")
            stored = loop.store.get_plan("tenant_test", plan["planId"])
            self.assertEqual(stored["executionPolicy"]["profile"], "balanced")

            iteration = loop.start_iteration("tenant_test")
            self.assertEqual(
                iteration["tasks"][0]["taskId"], "task_g3_generic_planner"
            )
            events = loop.list_events("tenant_test")
            created = next(item for item in events if item["type"] == "plan.created")
            self.assertEqual(
                created["detail"]["executionPolicy"]["profile"], "balanced"
            )
            started = next(
                item for item in events if item["type"] == "iteration.started"
            )
            self.assertEqual(
                started["detail"]["executionPolicy"]["profile"], "balanced"
            )


if __name__ == "__main__":
    unittest.main()
