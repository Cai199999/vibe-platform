"""飞轮改进循环：目标拆解、迭代门禁与回滚。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ai_core.flywheel.loop import FlywheelLoop
from ai_core.flywheel.service import FlywheelError

SIGNALS = [
    {
        "goalId": "G1",
        "title": "真实业务任务与量化",
        "score": 78,
        "target": 90,
        "gaps": ["人工接受率 PENDING", "回滚率未触发"],
    },
    {
        "goalId": "G2",
        "title": "完整后端工程体系",
        "score": 68,
        "target": 90,
        "gaps": [
            "正式 migration 仍是 CREATE TABLE IF NOT EXISTS",
            "租户隔离无 RLS",
            "OIDC 未接真实 IdP",
        ],
    },
    {
        "goalId": "G3",
        "title": "任务规划与多 Agent",
        "score": 70,
        "target": 90,
        "gaps": ["缺通用任务规划器", "A2A 矩阵仍只读"],
    },
    {
        "goalId": "G6",
        "title": "人机协同",
        "score": 88,
        "target": 92,
        "gaps": ["A2A 矩阵仍只读"],
    },
]


class PlannerTests(unittest.TestCase):
    def test_decomposes_goals_into_prioritized_tasks(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            loop = FlywheelLoop(root)
            plan = loop.create_plan("tenant_a", SIGNALS, source="test")
            tasks = {item["key"]: item for item in plan["tasks"]}
            self.assertEqual(
                set(tasks),
                {
                    "human_acceptance",
                    "rollback_drill",
                    "formal_migration",
                    "tenant_rls",
                    "real_idp",
                    "generic_planner",
                    "a2a_runtime_gate",
                    "decision_audit_unify",
                },
            )
            self.assertGreater(
                tasks["formal_migration"]["priority"],
                tasks["human_acceptance"]["priority"],
            )
            self.assertEqual(
                tasks["a2a_runtime_gate"]["dependsOn"],
                [tasks["decision_audit_unify"]["taskId"]],
            )
            self.assertEqual(plan["summary"]["taskCount"], len(plan["tasks"]))
            self.assertEqual(plan["summary"]["byGoal"]["G2"], 3)

    def test_empty_signals_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            loop = FlywheelLoop(root)
            with self.assertRaises(FlywheelError) as raised:
                loop.create_plan("tenant_a", [])
            self.assertEqual(raised.exception.code, "LOOP_SIGNALS_EMPTY")

    def test_chinese_gaps_get_distinct_task_keys(self) -> None:
        signals = [
            {
                "goalId": "G1",
                "score": 80,
                "target": 90,
                "gaps": ["协同粒度仍偏粗"],
            },
            {
                "goalId": "G2",
                "score": 75,
                "target": 90,
                "gaps": ["上下文压缩仍不完整"],
            },
        ]
        with tempfile.TemporaryDirectory() as root:
            plan = FlywheelLoop(root).create_plan("tenant_a", signals)
        keys = [task["key"] for task in plan["tasks"]]
        self.assertEqual(len(keys), 2)
        self.assertEqual(len(set(keys)), 2)
        self.assertTrue(all(key.startswith("gap_zh_") for key in keys))

    def test_new_catalog_covers_post_review_gaps(self) -> None:
        signals = [
            {
                "goalId": "G1",
                "score": 82,
                "target": 90,
                "gaps": ["真实业务任务集只有 5 个，缺跨领域覆盖"],
            },
            {
                "goalId": "G2",
                "score": 78,
                "target": 90,
                "gaps": ["Run / 审批 / 指标未全部落库，缺保留策略"],
            },
            {
                "goalId": "G4",
                "score": 82,
                "target": 90,
                "gaps": ["记忆冲突决策未写入统一决策台账"],
            },
            {
                "goalId": "G6",
                "score": 91,
                "target": 92,
                "gaps": ["协作 bridge 直连 build_feedback，绕过运行时门禁"],
            },
        ]
        with tempfile.TemporaryDirectory() as root:
            plan = FlywheelLoop(root).create_plan("tenant_a", signals)
        tasks = {task["key"]: task for task in plan["tasks"]}
        self.assertIn("task_set_expansion", tasks)
        self.assertIn("persistence_retention", tasks)
        self.assertIn("memory_decision_ledger", tasks)
        self.assertIn("collaboration_bridge_gate", tasks)
        self.assertEqual(
            tasks["collaboration_bridge_gate"]["dependsOnKeys"],
            ["decision_audit_unify"],
        )


class LoopTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.loop = FlywheelLoop(self.root)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_iteration_promotes_after_gates_pass(self) -> None:
        plan = self.loop.create_plan("tenant_a", SIGNALS)
        tasks = {item["key"]: item for item in plan["tasks"]}
        iteration = self.loop.start_iteration("tenant_a", max_tasks=2)
        self.assertEqual(iteration["status"], "RUNNING")
        self.assertEqual(len(iteration["taskIds"]), 2)

        formal = tasks["formal_migration"]["taskId"]
        with self.assertRaises(FlywheelError) as raised:
            self.loop.complete_task("tenant_a", formal, metrics={})
        self.assertEqual(raised.exception.code, "LOOP_METRIC_MISSING")

        self.loop.complete_task(
            "tenant_a",
            formal,
            metrics={"migrationUpToDate": 1},
            evidence=["migration:1"],
        )
        tenant_task = tasks["tenant_rls"]["taskId"]
        if tenant_task not in iteration["taskIds"]:
            # 本轮选中的是 real_idp；把当前迭代剩余任务按实际选择完成。
            tenant_task = next(
                task_id for task_id in iteration["taskIds"] if task_id != formal
            )
        metrics_key = (
            "crossTenantBlocked"
            if tenant_task == tasks["tenant_rls"]["taskId"]
            else "idpLoginOk"
        )
        self.loop.complete_task("tenant_a", tenant_task, metrics={metrics_key: 1})
        finished = self.loop.finish_iteration("tenant_a")
        self.assertEqual(finished["status"], "PROMOTED")
        status = self.loop.status("tenant_a")
        self.assertIsNone(status["iteration"])
        self.assertEqual(status["progress"]["DONE"], 2)

    def test_failed_gate_rolls_back_and_task_retries(self) -> None:
        plan = self.loop.create_plan("tenant_a", SIGNALS)
        tasks = {item["key"]: item for item in plan["tasks"]}
        iteration = self.loop.start_iteration("tenant_a", max_tasks=1)
        task_id = iteration["taskIds"][0]
        self.assertEqual(task_id, tasks["formal_migration"]["taskId"])
        self.loop.complete_task("tenant_a", task_id, metrics={"migrationUpToDate": 0})
        finished = self.loop.finish_iteration("tenant_a")
        self.assertEqual(finished["status"], "ROLLED_BACK")
        status = self.loop.status("tenant_a")
        retried = next(
            item for item in status["plan"]["tasks"] if item["taskId"] == task_id
        )
        self.assertEqual(retried["status"], "TODO")
        self.assertEqual(retried["attempts"], 1)
        self.assertEqual(len(status["history"]), 1)

    def test_plan_survives_new_instance_and_tenant_isolated(self) -> None:
        self.loop.create_plan("tenant_a", SIGNALS)
        reloaded = FlywheelLoop(self.root)
        self.assertIsNotNone(reloaded.status("tenant_a")["plan"])
        self.assertIsNone(reloaded.status("tenant_b")["plan"])

    def test_finish_requires_all_tasks(self) -> None:
        self.loop.create_plan("tenant_a", SIGNALS)
        self.loop.start_iteration("tenant_a", max_tasks=1)
        with self.assertRaises(FlywheelError) as raised:
            self.loop.finish_iteration("tenant_a")
        self.assertEqual(raised.exception.code, "LOOP_TASKS_PENDING")


if __name__ == "__main__":
    unittest.main()
