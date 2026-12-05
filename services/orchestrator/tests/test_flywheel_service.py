"""应用层飞轮服务：反馈脱敏、数据集版本、候选状态机与闸门。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ai_core.flywheel.gates import GateThresholds, evaluate_gate
from ai_core.flywheel.service import FlywheelError, FlywheelService
from ai_core.flywheel.simulated_users import (
    DEFAULT_PERSONAS,
    build_simulated_cases,
)

BASELINE = {
    "quality": 0.9,
    "cost": 1.0,
    "p95": 100.0,
    "securityIncidents": 0,
    "rollbackRate": 0.01,
}

CANDIDATE_OK = {
    "quality": 0.9,
    "cost": 1.05,
    "p95": 110.0,
    "securityIncidents": 0,
    "rollbackRate": 0.01,
}


class FlywheelServiceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.service = FlywheelService(self.root, canary_percent=10)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    # ------------------------------------------------------------
    # 反馈
    # ------------------------------------------------------------
    def test_feedback_is_redacted_deduped_and_tenant_isolated(self) -> None:
        result = self.service.submit_feedback(
            "tenant-a",
            {
                "id": "fb_1",
                "projectId": "p1",
                "outcome": "rejected",
                "comment": "联系 a@b.com 或 13800138000，身份证 110101199001011234",
            },
        )
        self.assertTrue(result["created"])
        feedback = result["feedback"]
        self.assertTrue(feedback["redacted"])
        self.assertNotIn("a@b.com", feedback["comment"])
        self.assertNotIn("13800138000", feedback["comment"])
        self.assertIn("[REDACTED_EMAIL]", feedback["comment"])
        self.assertIn("[REDACTED_PHONE]", feedback["comment"])

        duplicate = self.service.submit_feedback(
            "tenant-a", {"id": "fb_1", "rating": 4}
        )
        self.assertFalse(duplicate["created"])
        self.assertEqual(len(self.service.list_feedback("tenant-a")), 1)
        self.assertEqual(self.service.list_feedback("tenant-b"), [])

    def test_feedback_requires_outcome_or_rating(self) -> None:
        with self.assertRaises(FlywheelError) as ctx:
            self.service.submit_feedback("t", {"comment": "没有结论"})
        self.assertEqual(ctx.exception.code, "FEEDBACK_INCOMPLETE")

        with self.assertRaises(FlywheelError) as ctx:
            self.service.submit_feedback("t", {"rating": 9})
        self.assertEqual(ctx.exception.code, "FEEDBACK_INVALID_RATING")

    def test_feedback_filters_by_project(self) -> None:
        self.service.submit_feedback("t", {"projectId": "p1", "rating": 5})
        self.service.submit_feedback("t", {"projectId": "p2", "rating": 3})
        items = self.service.list_feedback("t", project_id="p2")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["projectId"], "p2")

    # ------------------------------------------------------------
    # 数据集
    # ------------------------------------------------------------
    def test_dataset_version_is_stored_and_retrievable(self) -> None:
        dataset = self.service.create_dataset(
            "t",
            name="回归集",
            version="ds_20260101",
            cases=[
                {"id": "c1", "input": {"text": "报销"}, "source": "curated"},
                {"id": "c2", "input": {"text": "工单"}, "source": "regression"},
            ],
        )
        self.assertEqual(dataset["caseCount"], 2)
        self.assertEqual(dataset["coverage"]["sources"]["curated"], 1)
        loaded = self.service.get_dataset("t", "ds_20260101")
        self.assertEqual(loaded["name"], "回归集")
        self.assertEqual(len(self.service.list_datasets("t")), 1)

        with self.assertRaises(FlywheelError) as ctx:
            self.service.get_dataset("t", "missing")
        self.assertEqual(ctx.exception.status_code, 404)

    def test_empty_dataset_is_rejected(self) -> None:
        with self.assertRaises(FlywheelError) as ctx:
            self.service.create_dataset("t", name="empty", cases=[])
        self.assertEqual(ctx.exception.code, "DATASET_EMPTY")

    def test_feedback_dataset_reuses_case_and_keeps_traceability(self) -> None:
        self.service.create_dataset(
            "t",
            name="回归集",
            version="ds_base",
            cases=[
                {
                    "id": "case_login",
                    "input": {"title": "手机号登录"},
                    "expected": {"routes": ["/login"]},
                    "tags": ["auth"],
                }
            ],
        )
        self.service.submit_feedback(
            "t",
            {
                "id": "fb_login",
                "projectId": "p1",
                "runId": "run_1",
                "caseId": "case_login",
                "outcome": "rejected",
                "rating": 2,
                "comment": "验证码没有倒计时",
            },
        )
        dataset = self.service.create_feedback_dataset(
            "t", name="反馈集", version="ds_feedback"
        )
        self.assertEqual(dataset["caseCount"], 1)
        case = dataset["cases"][0]
        self.assertEqual(case["source"], "user_feedback")
        self.assertEqual(case["input"], {"title": "手机号登录"})
        self.assertEqual(case["expected"]["feedbackOutcome"], "rejected")
        self.assertEqual(case["expected"]["minRating"], 2)
        self.assertEqual(case["metadata"]["feedbackId"], "fb_login")
        self.assertEqual(case["metadata"]["runId"], "run_1")
        self.assertEqual(dataset["sourceLabels"]["userFeedback"], 1)
        self.assertEqual(dataset["sourceLabels"]["outcomes"]["rejected"], 1)
        self.assertEqual(self.service.get_dataset("t", "ds_feedback")["caseCount"], 1)

    def test_feedback_dataset_filters_outcomes_and_requires_feedback(self) -> None:
        with self.assertRaises(FlywheelError) as ctx:
            self.service.create_feedback_dataset("t")
        self.assertEqual(ctx.exception.code, "DATASET_NO_FEEDBACK")

        self.service.submit_feedback(
            "t",
            {"id": "fb_ok", "outcome": "accepted", "rating": 5, "comment": "很好"},
        )
        self.service.submit_feedback(
            "t",
            {"id": "fb_bad", "outcome": "rejected", "comment": "按钮错位"},
        )
        dataset = self.service.create_feedback_dataset(
            "t", include_outcomes=["rejected"]
        )
        self.assertEqual(dataset["caseCount"], 1)
        self.assertEqual(dataset["cases"][0]["metadata"]["feedbackId"], "fb_bad")

    # ------------------------------------------------------------
    # 闸门
    # ------------------------------------------------------------
    def test_gate_compares_quality_cost_latency_security(self) -> None:
        passed = evaluate_gate(BASELINE, CANDIDATE_OK)
        self.assertTrue(passed["passed"])
        self.assertEqual(passed["recommendedAction"], "canary")

        low_quality = dict(CANDIDATE_OK, quality=0.85)
        self.assertFalse(evaluate_gate(BASELINE, low_quality)["passed"])

        expensive = dict(CANDIDATE_OK, cost=1.5)
        self.assertIn("cost", evaluate_gate(BASELINE, expensive)["failed"])

        slow = dict(CANDIDATE_OK, p95=200)
        self.assertIn("p95", evaluate_gate(BASELINE, slow)["failed"])

        insecure = dict(CANDIDATE_OK, securityIncidents=1)
        self.assertIn("security", evaluate_gate(BASELINE, insecure)["failed"])

    def test_gate_thresholds_are_configurable(self) -> None:
        strict = GateThresholds(max_cost_ratio=1.01)
        self.assertFalse(evaluate_gate(BASELINE, CANDIDATE_OK, strict)["passed"])
        loose = GateThresholds(max_cost_ratio=2.0, min_quality_ratio=0.5)
        self.assertTrue(evaluate_gate(BASELINE, CANDIDATE_OK, loose)["passed"])

    def test_gate_skips_cost_when_baseline_missing(self) -> None:
        result = evaluate_gate({"quality": 0.8}, {"quality": 0.8, "cost": 9.9})
        self.assertTrue(result["passed"])
        cost_check = {item["name"]: item for item in result["checks"]}["cost"]
        self.assertTrue(cost_check["ok"])
        self.assertIn("跳过", cost_check["detail"])

    # ------------------------------------------------------------
    # 候选状态机
    # ------------------------------------------------------------
    def _register(self, version: str = "v1") -> dict:
        return self.service.register_candidate(
            "t",
            kind="prompt",
            version=version,
            payload={"system": "新提示词"},
            baseline_metrics=BASELINE,
            created_by="alice",
        )

    def test_force_candidate_is_evaluation_only_and_kind_scoped(self) -> None:
        candidate = self._register("forced-v1")
        forced = FlywheelService(
            self.root, canary_percent=10, force_candidate=candidate["id"]
        )

        selected = forced.route("t", kind="prompt", key="run_1")
        self.assertIsNotNone(selected)
        self.assertTrue(selected["forced"])
        self.assertEqual(selected["candidateId"], candidate["id"])
        self.assertEqual(selected["payload"]["system"], "新提示词")
        self.assertIsNone(forced.route("t", kind="model", key="run_1"))

        ledger = forced.list_ledger("t", candidate_id=candidate["id"])
        routed = [item for item in ledger if item.get("type") == "candidate.routed"]
        self.assertEqual(len(routed), 1)
        self.assertTrue(routed[0]["detail"]["forced"])

    def test_candidate_full_promotion_flow_and_ledger(self) -> None:
        candidate = self._register()
        self.assertEqual(candidate["status"], "DRAFT")

        evaluated = self.service.evaluate_candidate(
            "t", candidate["id"], candidate_metrics=CANDIDATE_OK
        )
        self.assertTrue(evaluated["gate"]["passed"])
        self.assertEqual(evaluated["candidate"]["status"], "EVALUATED")

        approved = self.service.approve_candidate(
            "t", candidate["id"], approved_by="bob", note="同意灰度"
        )
        self.assertEqual(approved["status"], "APPROVED")

        canary = self.service.start_canary("t", candidate["id"], percent=10)
        self.assertEqual(canary["status"], "CANARY")
        self.assertEqual(canary["canaryPercent"], 10)

        metrics = self.service.record_canary_metrics(
            "t", candidate["id"], metrics=CANDIDATE_OK
        )
        self.assertFalse(metrics["autoRolledBack"])

        promoted = self.service.promote_candidate("t", candidate["id"], actor="bob")
        self.assertEqual(promoted["status"], "PROMOTED")

        events = self.service.list_ledger("t", candidate_id=candidate["id"])
        types = {item["type"] for item in events}
        self.assertTrue(
            {
                "candidate.registered",
                "candidate.evaluated",
                "candidate.approved",
                "candidate.canary_started",
                "candidate.canary_metrics",
                "candidate.promoted",
            }.issubset(types)
        )
        self.assertEqual(events[0]["toStatus"], "PROMOTED")

        # 新实例从磁盘恢复，状态不丢。
        reloaded = FlywheelService(self.root)
        self.assertEqual(
            reloaded.get_candidate("t", candidate["id"])["status"], "PROMOTED"
        )

    def test_candidate_guards(self) -> None:
        candidate = self._register()
        with self.assertRaises(FlywheelError) as ctx:
            self.service.approve_candidate("t", candidate["id"], approved_by="bob")
        self.assertEqual(ctx.exception.code, "CANDIDATE_NOT_APPROVABLE")

        bad = dict(CANDIDATE_OK, securityIncidents=2)
        self.service.evaluate_candidate("t", candidate["id"], candidate_metrics=bad)
        with self.assertRaises(FlywheelError) as ctx:
            self.service.approve_candidate("t", candidate["id"], approved_by="bob")
        self.assertEqual(ctx.exception.code, "CANDIDATE_GATE_FAILED")

        with self.assertRaises(FlywheelError) as ctx:
            self.service.start_canary("t", candidate["id"])
        self.assertEqual(ctx.exception.code, "CANDIDATE_NOT_APPROVED")

    def test_canary_metrics_failure_rolls_back_automatically(self) -> None:
        candidate = self._register()
        self.service.evaluate_candidate(
            "t", candidate["id"], candidate_metrics=CANDIDATE_OK
        )
        self.service.approve_candidate("t", candidate["id"], approved_by="bob")
        self.service.start_canary("t", candidate["id"])

        result = self.service.record_canary_metrics(
            "t",
            candidate["id"],
            metrics=dict(CANDIDATE_OK, quality=0.5),
        )
        self.assertTrue(result["autoRolledBack"])
        self.assertEqual(result["candidate"]["status"], "ROLLED_BACK")

        with self.assertRaises(FlywheelError) as ctx:
            self.service.promote_candidate("t", candidate["id"])
        self.assertEqual(ctx.exception.code, "CANDIDATE_NOT_IN_CANARY")

    def test_manual_rollback_and_reject(self) -> None:
        candidate = self._register()
        self.service.evaluate_candidate(
            "t", candidate["id"], candidate_metrics=CANDIDATE_OK
        )
        rejected = self.service.reject_candidate(
            "t", candidate["id"], reason="指标不达标", actor="bob"
        )
        self.assertEqual(rejected["status"], "REJECTED")

        second = self._register("v2")
        self.service.evaluate_candidate(
            "t", second["id"], candidate_metrics=CANDIDATE_OK
        )
        self.service.approve_candidate("t", second["id"], approved_by="bob")
        self.service.start_canary("t", second["id"])
        rolled = self.service.rollback_candidate(
            "t", second["id"], reason="线上错误率上升", actor="bob"
        )
        self.assertEqual(rolled["status"], "ROLLED_BACK")
        self.assertEqual(rolled["rollbackReason"], "线上错误率上升")

    def test_duplicate_candidate_version_is_rejected(self) -> None:
        self._register("v1")
        with self.assertRaises(FlywheelError) as ctx:
            self._register("v1")
        self.assertEqual(ctx.exception.code, "CANDIDATE_VERSION_EXISTS")

    def test_summary_reports_pipeline_state(self) -> None:
        candidate = self._register()
        self.service.evaluate_candidate(
            "t", candidate["id"], candidate_metrics=CANDIDATE_OK
        )
        summary = self.service.summary("t")
        self.assertEqual(summary["feedback"]["total"], 0)
        self.assertEqual(summary["candidates"]["pendingApproval"], 1)
        self.assertEqual(summary["training"], "not-performed")

    # ------------------------------------------------------------
    # 模拟用户
    # ------------------------------------------------------------
    def test_simulated_cases_are_deterministic_and_labeled(self) -> None:
        first = build_simulated_cases(per_persona=2, seed=7)
        second = build_simulated_cases(per_persona=2, seed=7)
        self.assertEqual(first, second)
        self.assertEqual(len(first), len(DEFAULT_PERSONAS) * 2)
        self.assertTrue(all(case["source"] == "simulated" for case in first))
        self.assertTrue(all(case["metadata"]["seed"] == 7 for case in first))

        dataset = self.service.create_simulated_dataset(
            "t", personas=list(DEFAULT_PERSONAS)[:2], per_persona=1, seed=7
        )
        self.assertEqual(dataset["caseCount"], 2)
        self.assertTrue(dataset["coverage"]["hasSimulated"])
        self.assertEqual(dataset["sourceLabels"]["simulated"], 2)
        self.assertEqual(len(dataset["coverage"]["personas"]), 2)


if __name__ == "__main__":
    unittest.main()
