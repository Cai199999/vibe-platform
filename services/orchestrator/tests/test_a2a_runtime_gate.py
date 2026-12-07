"""A2A 运行时门禁：越权边拒绝、决策台账与开关。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ai_core.a2a import A2AFeedbackLog, build_feedback
from ai_core.a2a_contract import A2AViolation
from ai_core.decisions.ledger import DECISION_A2A_EDGE, DecisionLedger


def _edge(
    *,
    source: str,
    target: str,
    kind: str,
    action: str,
    tenant: str = "",
):
    return build_feedback(
        run_id="run_gate",
        from_agent=source,
        to_agent=target,
        kind=kind,
        requested_action=action,
        summary="runtime gate drill",
        payload={"tenantId": tenant} if tenant else {},
    )


class _FakeArchive:
    def __init__(self) -> None:
        self.items: list[dict] = []

    def push(self, tenant: str, violation: dict) -> bool:
        self.items.insert(0, {**violation, "tenantId": tenant})
        return True

    def list(self, tenant: str, limit: int = 50) -> list[dict]:
        return [item for item in self.items if item.get("tenantId") == tenant][:limit]


class A2ARuntimeGateTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.ledger = DecisionLedger(Path(self._tmp.name) / "decisions")
        self.log = A2AFeedbackLog(
            gate_enabled=True,
            decision_ledger=self.ledger,
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_allowed_edge_is_published(self) -> None:
        item = self.log.publish(
            _edge(
                source="Applier",
                target="BackendCoder",
                kind="code_repair",
                action="REPAIR_CODE",
            )
        )

        self.assertEqual(item["runId"], "run_gate")
        self.assertEqual(len(self.log.list_for_run("run_gate")), 1)
        self.assertEqual(self.log.list_violations(), [])
        self.assertEqual(self.ledger.list("default"), [])

    def test_forbidden_edge_is_rejected_and_audited(self) -> None:
        with self.assertRaises(A2AViolation) as ctx:
            self.log.publish(
                _edge(
                    source="Applier",
                    target="Architect",
                    kind="code_repair",
                    action="REPAIR_CODE",
                )
            )

        violation = ctx.exception.violation
        self.assertIn("不在 A2A 允许矩阵内", ctx.exception.errors[0])
        self.assertTrue(violation["decisionId"].startswith("dec_"))
        self.assertEqual(len(self.log.list_for_run("run_gate")), 0)
        self.assertEqual(len(self.log.list_violations()), 1)

        records = self.ledger.list("default")
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["kind"], DECISION_A2A_EDGE)
        self.assertEqual(records[0]["outcome"], "DENY")
        self.assertIn("Applier->Architect", records[0]["subject"])
        self.assertTrue(self.ledger.verify("default")["valid"])

    def test_check_returns_denial_without_raising(self) -> None:
        result = self.log.check(
            _edge(
                source="Applier",
                target="Architect",
                kind="code_repair",
                action="REPAIR_CODE",
            ).to_dict()
        )

        self.assertFalse(result["allowed"])
        self.assertTrue(result["errors"])
        self.assertEqual(len(self.log.list_violations()), 1)
        self.assertEqual(len(self.ledger.list("default")), 1)

    def test_gate_can_be_disabled_for_legacy_paths(self) -> None:
        log = A2AFeedbackLog(gate_enabled=False, decision_ledger=self.ledger)
        item = log.publish(
            _edge(
                source="Applier",
                target="Architect",
                kind="code_repair",
                action="REPAIR_CODE",
            )
        )

        self.assertEqual(item["feedbackId"][:4], "a2a_")
        self.assertEqual(len(log.list_for_run("run_gate")), 1)
        self.assertEqual(log.list_violations(), [])

    def test_violations_are_shared_across_replicas(self) -> None:
        archive = _FakeArchive()
        replica_a = A2AFeedbackLog(
            gate_enabled=True,
            decision_ledger=self.ledger,
            archive=archive,
        )
        with self.assertRaises(A2AViolation):
            replica_a.publish(
                _edge(
                    source="Applier",
                    target="Architect",
                    kind="code_repair",
                    action="REPAIR_CODE",
                    tenant="tenant_a",
                )
            )
        # 第二个副本本地没有记录，但通过归档能看到同一越权事件。
        replica_b = A2AFeedbackLog(
            gate_enabled=True,
            decision_ledger=self.ledger,
            archive=archive,
        )
        items = replica_b.list_violations(tenant="tenant_a")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["tenantId"], "tenant_a")
        self.assertEqual(replica_b.list_violations(tenant="tenant_b"), [])

    def test_contract_validation_edges_are_allowed(self) -> None:
        self.log.publish(
            _edge(
                source="ConsistencyVerifier",
                target="Architect",
                kind="contract_validation",
                action="REVISE_CONTRACT",
            )
        )

        self.assertEqual(len(self.log.list_for_run("run_gate")), 1)
        self.assertEqual(self.log.list_violations(), [])


if __name__ == "__main__":
    unittest.main()
