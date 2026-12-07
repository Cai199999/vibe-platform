"""HITL 人工决策：统一台账写入、Run / 项目回溯与服务接线。"""

from __future__ import annotations

import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import Mock, patch

from ai_core.architect.service import (
    ActiveArchitectRun,
    ArchitectService,
)
from ai_core.architect.llm import MockArchitectLLM
from ai_core.decisions import DECISION_HUMAN_APPROVAL, DecisionLedger
from ai_core.decisions.hitl import record_human_decision
from ai_core.direct_ops import service as direct_ops_service
from ai_core.domain.architect import (
    ArchitectAnswer,
    ArchitectAnswersRequest,
    ArchitectClarification,
    ArchitectQuestion,
    ArchitectRunRequest,
)
from ai_core.architect import service as architect_service_module


class HumanDecisionLedgerTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.ledger = DecisionLedger(Path(self._tmp.name) / "decisions")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_records_kind_run_and_project_for_retrieval(self) -> None:
        record = record_human_decision(
            tenant_id="tenant_hitl",
            project_id="proj_hitl",
            run_id="run_hitl_1",
            subject="architect_contract:ctr_1",
            outcome="confirm",
            reason="同意",
            evidence=["qualityTier=L2_STANDARD"],
            metadata={"source": "architect"},
            ledger=self.ledger,
        )

        self.assertIsNotNone(record)
        self.assertEqual(record["kind"], DECISION_HUMAN_APPROVAL)
        self.assertEqual(record["outcome"], "CONFIRM")
        self.assertEqual(record["runId"], "run_hitl_1")
        self.assertEqual(record["metadata"]["projectId"], "proj_hitl")
        by_run = self.ledger.list("tenant_hitl", run_id="run_hitl_1")
        by_project = self.ledger.list("tenant_hitl", project_id="proj_hitl")
        self.assertEqual(len(by_run), 1)
        self.assertEqual(len(by_project), 1)
        self.assertEqual(self.ledger.list("tenant_hitl", run_id="other"), [])
        self.assertEqual(self.ledger.list("tenant_hitl", project_id="other"), [])

    def test_ledger_failure_does_not_raise(self) -> None:
        broken = Mock()
        broken.record.side_effect = RuntimeError("ledger down")

        result = record_human_decision(
            tenant_id="tenant_hitl",
            subject="x",
            outcome="ANSWER",
            ledger=broken,
        )

        self.assertIsNone(result)

    def test_architect_clarification_is_recorded(self) -> None:
        run_id = f"hitl_{uuid.uuid4().hex[:10]}"
        request = ArchitectRunRequest.model_validate(
            {
                "projectId": "project_hitl",
                "projectName": "HITL 测试",
                "tenantId": "tenant_hitl",
                "options": {"llmProvider": "mock", "ragProvider": "markdown"},
            }
        )
        active = ActiveArchitectRun(
            run_id=run_id,
            fingerprint="hitl-test",
            request=request,
            llm=MockArchitectLLM(),
            buffer=Mock(),
            status="AWAITING_CLARIFICATION",
            state={},
            source_hash="hash",
            app_shape="full_stack_system",
            round=1,
            max_rounds=5,
            confidence_score=0.7,
            threshold=0.85,
        )
        active.clarification = ArchitectClarification(
            clarification_id="clar_hitl",
            run_id=run_id,
            round=1,
            max_rounds=5,
            questions=[
                ArchitectQuestion(
                    question_id="q1",
                    slot="app.shape",
                    type="free_text",
                    prompt="业务目标是什么？",
                )
            ],
        )
        with architect_service_module._ACTIVE_LOCK:
            architect_service_module._ACTIVE_RUNS[run_id] = active
        self.addCleanup(lambda: architect_service_module._ACTIVE_RUNS.pop(run_id, None))

        service = ArchitectService(llm=MockArchitectLLM())
        answers = ArchitectAnswersRequest(
            answers=[ArchitectAnswer(question_id="q1", text="做订单管理")]
        )
        with patch.object(
            architect_service_module, "record_human_decision"
        ) as record, patch.object(architect_service_module.threading, "Thread", Mock()):
            service.answer_clarification(run_id, "clar_hitl", answers)

        record.assert_called_once()
        kwargs = record.call_args.kwargs
        self.assertEqual(kwargs["tenant_id"], "tenant_hitl")
        self.assertEqual(kwargs["project_id"], "project_hitl")
        self.assertEqual(kwargs["run_id"], run_id)
        self.assertEqual(kwargs["subject"], "architect_clarification:clar_hitl")
        self.assertEqual(kwargs["outcome"], "ANSWER")
        self.assertEqual(kwargs["metadata"]["answerCount"], 1)

    def test_direct_ops_decision_is_recorded(self) -> None:
        direct_ops_service._remember_decision(
            "ddec_hitl",
            {
                "payload": {
                    "tenantId": "tenant_hitl",
                    "projectId": "project_hitl",
                    "runId": "run_direct",
                },
                "anchor": {"file": "src/App.jsx"},
                "scope": "component_definition",
                "options": [{"optionId": "cancel", "action": "CANCEL"}],
                "created_at": direct_ops_service.time.time(),
            },
        )
        # cancel 分支不需要 sandbox / changelog，直接跳过构造函数。
        service = object.__new__(direct_ops_service.DirectOperationService)

        with patch.object(direct_ops_service, "record_human_decision") as record:
            result = service.decide("ddec_hitl", "cancel", "取消本次修改")

        self.assertEqual(result["status"], "CANCELLED")
        record.assert_called_once()
        kwargs = record.call_args.kwargs
        self.assertEqual(kwargs["tenant_id"], "tenant_hitl")
        self.assertEqual(kwargs["project_id"], "project_hitl")
        self.assertEqual(kwargs["run_id"], "run_direct")
        self.assertEqual(kwargs["outcome"], "CANCEL")
        self.assertEqual(kwargs["subject"], "direct_decision:ddec_hitl")


if __name__ == "__main__":
    unittest.main()
