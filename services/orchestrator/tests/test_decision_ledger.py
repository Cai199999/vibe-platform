"""统一决策台账：哈希链、租户隔离、篡改检测与飞轮集成。"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from ai_core.decisions.ledger import (
    DECISION_FLYWHEEL_GATE,
    GENESIS_HASH,
    DecisionLedger,
)
from ai_core.flywheel.loop import FlywheelLoop


class DecisionLedgerTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _ledger(self) -> DecisionLedger:
        return DecisionLedger(self.root / "decisions")

    def test_records_form_hash_chain_and_verify(self) -> None:
        ledger = self._ledger()
        first = ledger.record(
            tenant_id="tenant_a",
            kind=DECISION_FLYWHEEL_GATE,
            subject="iteration:iter_1",
            outcome="rollback",
            actor="flywheel",
            reason="门禁失败",
            evidence=["task_g1: FAILED"],
            metadata={"failedTaskIds": ["task_g1"]},
        )
        second = ledger.record(
            tenant_id="tenant_a",
            kind=DECISION_FLYWHEEL_GATE,
            subject="iteration:iter_2",
            outcome="promote",
            actor="flywheel",
        )

        self.assertEqual(first.prevHash, GENESIS_HASH)
        self.assertEqual(second.prevHash, first.hash)
        self.assertEqual(first.outcome, "ROLLBACK")
        self.assertTrue(ledger.verify("tenant_a")["valid"])
        self.assertEqual(ledger.summary("tenant_a")["total"], 2)
        self.assertEqual(
            ledger.list("tenant_a", limit=1)[0]["decisionId"],
            second.decisionId,
        )

    def test_tenants_are_isolated(self) -> None:
        ledger = self._ledger()
        ledger.record(
            tenant_id="tenant_a",
            kind=DECISION_FLYWHEEL_GATE,
            subject="a",
            outcome="ALLOW",
        )

        self.assertEqual(ledger.list("tenant_b"), [])
        self.assertTrue(ledger.verify("tenant_b")["valid"])
        self.assertEqual(ledger.verify("tenant_b")["total"], 0)

    def test_tampering_breaks_chain_verification(self) -> None:
        ledger = self._ledger()
        ledger.record(
            tenant_id="tenant_a",
            kind=DECISION_FLYWHEEL_GATE,
            subject="first",
            outcome="ALLOW",
        )
        ledger.record(
            tenant_id="tenant_a",
            kind=DECISION_FLYWHEEL_GATE,
            subject="second",
            outcome="DENY",
        )
        path = ledger.path("tenant_a")
        lines = path.read_text(encoding="utf-8").splitlines()
        tampered = json.loads(lines[0])
        tampered["reason"] = "被篡改"
        lines[0] = json.dumps(tampered, ensure_ascii=False)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")

        result = ledger.verify("tenant_a")

        self.assertFalse(result["valid"])
        self.assertEqual(result["error"], "HASH_MISMATCH")

    def test_filter_by_kind_and_outcome(self) -> None:
        ledger = self._ledger()
        ledger.record(
            tenant_id="t",
            kind="a2a_edge",
            subject="edge_1",
            outcome="DENY",
        )
        ledger.record(
            tenant_id="t",
            kind="flywheel_gate",
            subject="iter_1",
            outcome="PROMOTE",
        )

        self.assertEqual(len(ledger.list("t", kind="a2a_edge")), 1)
        self.assertEqual(len(ledger.list("t", outcome="PROMOTE")), 1)
        self.assertEqual(ledger.list("t", kind="a2a_edge")[0]["outcome"], "DENY")

    def test_flywheel_finish_writes_decision_record(self) -> None:
        loop = FlywheelLoop(root=self.root / "flywheel")
        plan = loop.create_plan(
            "tenant_loop",
            [
                {
                    "goalId": "G1",
                    "title": "回滚演练",
                    "score": 50,
                    "target": 90,
                    "gaps": ["回滚"],
                }
            ],
        )
        iteration = loop.start_iteration("tenant_loop", max_tasks=1)
        task_id = iteration["taskIds"][0]
        loop.complete_task(
            "tenant_loop",
            task_id,
            status="DONE",
            metrics={"rollbackRecoveryRate": 1.0},
        )
        loop.finish_iteration("tenant_loop", reason="演练通过")

        records = loop.decisions.list("tenant_loop")
        self.assertEqual(records[0]["kind"], DECISION_FLYWHEEL_GATE)
        self.assertEqual(records[0]["outcome"], "PROMOTE")
        self.assertEqual(records[0]["policy"]["planId"], plan["planId"])
        self.assertTrue(loop.decisions.verify("tenant_loop")["valid"])


if __name__ == "__main__":
    unittest.main()
