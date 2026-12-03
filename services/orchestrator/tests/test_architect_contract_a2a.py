"""契约校验失败接入 A2A 与门禁分派。"""

from __future__ import annotations

import unittest
from dataclasses import replace
from unittest.mock import patch

from ai_core.agent.checkpoint import MemoryCheckpointerProvider
from ai_core.agent.events import RunEventBuffer
from ai_core.architect.contract import draft_to_dict
from ai_core.architect.graph import (
    ArchitectGraphRunner,
    _contract_purpose_questions,
)
from ai_core.architect.llm import ArchitectContext, MockArchitectLLM
from ai_core.collaboration.error_router import GateAssignment, GateError
from ai_core.domain.architect import ArchitectRunOptions


class _Sink:
    def __init__(self) -> None:
        self.events: list[tuple[str, dict]] = []

    def emit(
        self, event_type: str, payload: dict, dedupe_key: str | None = None
    ) -> None:
        self.events.append((event_type, payload))


class ContractA2ATest(unittest.TestCase):
    def test_default_repair_budget_matches_gate_budget(self) -> None:
        self.assertEqual(ArchitectRunOptions().contract_repair_limit, 3)

    def test_validation_failure_publishes_a2a_and_gate_route(self) -> None:
        runner = object.__new__(ArchitectGraphRunner)
        sink = _Sink()
        runner._event_sink = sink
        runner._pause_hook = None
        assignment = GateAssignment(
            error=GateError(
                code="CONTRACT_VALIDATION_FAILED",
                message="缺少 implementation_path",
                run_id="arc_1",
            ),
            owners=("Architect",),
            next_agents=("Architect",),
            assigned_to="Architect",
            exhausted=False,
        )
        state = {
            "run_id": "arc_1",
            "contract_id": "ctr_1",
            "contract_issues": ["缺少 implementation_path"],
        }
        with patch(
            "ai_core.collaboration.hub.ARCHITECT_HUB.ingest_feedback",
            return_value=None,
        ):
            runner._publish_contract_gate_feedback(
                state,
                ["缺少 implementation_path"],
                [assignment],
                attempt=1,
                max_attempts=3,
            )

        types = [event_type for event_type, _ in sink.events]
        self.assertIn("gate.error.routed", types)
        self.assertIn("a2a.feedback", types)
        a2a = next(payload for name, payload in sink.events if name == "a2a.feedback")
        self.assertEqual(a2a["fromAgent"], "ConsistencyVerifier")
        self.assertEqual(a2a["toAgent"], "Architect")
        self.assertEqual(a2a["payload"]["attempt"], 1)
        self.assertEqual(a2a["payload"]["maxAttempts"], 3)
        self.assertEqual(a2a["gateRoute"][0]["assignedTo"], "Architect")

    def test_contract_clarify_gate_merges_purpose_answers(self) -> None:
        runner = object.__new__(ArchitectGraphRunner)
        sink = _Sink()
        runner._event_sink = sink
        runner._pause_hook = None
        state = {
            "run_id": "arc_clarify",
            "contract_id": "ctr_clarify",
            "contract_clarification_count": 0,
            "round": 1,
            "max_rounds": 10,
            "app_shape": "full_stack_system",
        }
        questions = _contract_purpose_questions(state)
        state["contract_clarification_questions"] = [
            item.model_dump(mode="json", by_alias=True) for item in questions
        ]
        answers = {
            "answers": [
                {
                    "questionId": questions[0].question_id,
                    "text": "让外勤完成报修并追踪处理状态",
                },
                {
                    "questionId": questions[1].question_id,
                    "value": ["view", "status"],
                },
                {
                    "questionId": questions[2].question_id,
                    "value": "parent_child",
                },
            ]
        }
        with patch("ai_core.architect.graph.interrupt", return_value=answers):
            result = runner._contract_clarify_gate(state)

        self.assertEqual(result["status"], "REVISING_CONTRACT")
        self.assertEqual(result["contract_clarification_count"], 1)
        self.assertIn("让外勤完成报修", result["contract_feedback"])
        self.assertIn("parent_child", result["contract_feedback"])
        self.assertIn(
            "architect.clarification.required",
            [event_type for event_type, _ in sink.events],
        )

    def test_validation_node_repairs_three_times_then_escalates(self) -> None:
        llm = MockArchitectLLM()
        context = ArchitectContext(
            project_id="p_gate",
            project_name="契约门禁",
            source_files={},
            ui_history=[],
            slots={},
            app_shape="full_stack_system",
            round=1,
            threshold=0.85,
        )
        draft = llm.draft_contract(context)
        broken = replace(draft, frontend_routes=[])
        run_id = "arc_contract_gate"
        buffer = RunEventBuffer(run_id)
        runner = ArchitectGraphRunner(
            llm,
            event_sink=buffer,
            checkpointer_provider=MemoryCheckpointerProvider(),
        )
        state = {
            "run_id": run_id,
            "project_id": "p_gate",
            "project_name": "契约门禁",
            "app_shape": "full_stack_system",
            "project_mode": "NEW_PROJECT",
            "output_phase": "FULL",
            "contract_draft": draft_to_dict(broken),
            "contract_id": "ctr_gate",
            "repair_count": 0,
            "repair_limit": 3,
            "contract_issues": [],
        }
        with patch(
            "ai_core.collaboration.hub.ARCHITECT_HUB.ingest_feedback",
            return_value=None,
        ):
            first = runner._validate_contract(state)
            clarify = runner._validate_contract(
                {
                    **state,
                    "repair_count": 1,
                    "contract_clarification_count": 0,
                }
            )
            exhausted = runner._validate_contract(
                {
                    **state,
                    "repair_count": 3,
                    "contract_clarification_count": 1,
                }
            )

        self.assertEqual(first["status"], "REPAIRING_CONTRACT")
        self.assertEqual(first["repair_count"], 1)
        self.assertEqual(clarify["status"], "AWAITING_CONTRACT_CLARIFICATION")
        self.assertTrue(clarify["contract_clarification_questions"])
        self.assertEqual(runner._route_validation(clarify), "contract_clarify")
        self.assertEqual(exhausted["status"], "FAILED")
        self.assertEqual(exhausted["error_code"], "CONTRACT_VALIDATION_FAILED")

        events = buffer.snapshot(0)
        types = [event.type for event in events]
        self.assertIn("gate.error.routed", types)
        self.assertIn("a2a.feedback", types)
        routed = [event for event in events if event.type == "gate.error.routed"]
        self.assertEqual(routed[-1].payload["assignments"][0]["attempt"], 4)
        self.assertTrue(routed[-1].payload["assignments"][0]["exhausted"])


if __name__ == "__main__":
    unittest.main()
