"""飞轮真实灰度路由：稳定分桶、CANARY 限制、租户隔离与模型覆盖。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ai_core.config import Settings
from ai_core.architect.llm import DeepSeekArchitectLLM
from ai_core.flywheel.routing import (
    bucket_for,
    override_model_settings,
    select_canary,
    validate_model_payload,
    validate_prompt_payload,
)
from ai_core.flywheel.service import FlywheelService

BASELINE = {
    "quality": 0.9,
    "cost": 1.0,
    "p95": 100.0,
    "securityIncidents": 0,
    "rollbackRate": 0.01,
}
OK = {
    "quality": 0.9,
    "cost": 1.02,
    "p95": 105.0,
    "securityIncidents": 0,
    "rollbackRate": 0.01,
}


class RoutingUnitTest(unittest.TestCase):
    def test_bucket_is_stable_and_bounded(self) -> None:
        first = bucket_for("cand_a", "run_1")
        self.assertEqual(first, bucket_for("cand_a", "run_1"))
        self.assertGreaterEqual(first, 0)
        self.assertLess(first, 100)
        self.assertNotEqual(first, bucket_for("cand_b", "run_1"))

    def test_select_only_canary_and_respects_percent(self) -> None:
        candidates = [
            {"id": "c1", "status": "APPROVED", "canaryPercent": 100},
            {
                "id": "c2",
                "status": "CANARY",
                "canaryPercent": 10,
                "version": "v1",
                "kind": "model",
                "payload": {"model": "deepseek-chat"},
            },
        ]
        hits = sum(
            1
            for index in range(1000)
            if select_canary(candidates, f"run_{index}")
        )
        self.assertGreater(hits, 60)
        self.assertLess(hits, 140)
        selected = select_canary(candidates, "run_0")
        if selected:
            self.assertEqual(selected["candidateId"], "c2")
            self.assertEqual(selected["version"], "v1")

    def test_model_payload_validation(self) -> None:
        self.assertEqual(
            validate_model_payload({"model": "deepseek-chat"}), "deepseek-chat"
        )
        self.assertEqual(validate_model_payload({"model": "bad model!"}), "")
        self.assertEqual(validate_model_payload(None), "")

    def test_prompt_payload_is_trimmed_and_bounded(self) -> None:
        self.assertEqual(
            validate_prompt_payload({"appendix": "  优先输出中文  "}),
            "优先输出中文",
        )
        self.assertEqual(validate_prompt_payload({}), "")
        self.assertEqual(len(validate_prompt_payload({"appendix": "x" * 5000})), 4000)

    def test_prompt_appendix_reaches_model_client(self) -> None:
        captured: dict[str, str] = {}

        class FakeClient:
            def generate(self, task, system, human):  # noqa: ANN001
                captured["system"] = system
                return "ok"

        llm = DeepSeekArchitectLLM(
            Settings(deepseek_api_key="test-key"), client=FakeClient()
        )
        llm.prompt_appendix = "灰度附加指令"
        llm._invoke("architect_contract", "SYS", "HUMAN")
        self.assertIn("SYS", captured["system"])
        self.assertIn("灰度附加指令", captured["system"])

    def test_model_settings_override_is_a_copy(self) -> None:
        settings = Settings(deepseek_model="baseline")
        patched = override_model_settings(settings, "candidate-model")
        self.assertEqual(patched.deepseek_model, "candidate-model")
        self.assertEqual(patched.model_coder_name, "candidate-model")
        self.assertEqual(settings.deepseek_model, "baseline")
        self.assertIsNot(settings, patched)


class RoutingServiceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.service = FlywheelService(Path(self.tmp.name), canary_percent=10)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _canary_model_candidate(self, tenant: str = "t") -> dict:
        candidate = self.service.register_candidate(
            tenant,
            kind="model",
            version="m1",
            payload={"model": "deepseek-candidate"},
            baseline_metrics=BASELINE,
        )
        self.service.evaluate_candidate(
            tenant, candidate["id"], candidate_metrics=OK
        )
        self.service.approve_candidate(
            tenant, candidate["id"], approved_by="bob"
        )
        self.service.start_canary(tenant, candidate["id"], percent=10)
        return candidate

    def test_route_selects_canary_and_records_ledger(self) -> None:
        self._canary_model_candidate("t")
        selected = [
            self.service.route("t", kind="model", key=f"run_{index}")
            for index in range(200)
        ]
        hits = [item for item in selected if item]
        self.assertTrue(hits)
        self.assertTrue(all(item["payload"]["model"] for item in hits))
        ledger = self.service.list_ledger("t", limit=500)
        routed = [item for item in ledger if item["type"] == "candidate.routed"]
        self.assertEqual(len(routed), len(hits))
        self.assertEqual(self.service.route("other", kind="model", key="run_1"), None)

    def test_prompt_candidate_routes_appendix(self) -> None:
        candidate = self.service.register_candidate(
            "t",
            kind="prompt",
            version="p1",
            payload={"appendix": "优先输出中文"},
            baseline_metrics=BASELINE,
        )
        self.service.evaluate_candidate(
            "t", candidate["id"], candidate_metrics=OK
        )
        self.service.approve_candidate("t", candidate["id"], approved_by="bob")
        self.service.start_canary("t", candidate["id"], percent=10)
        hits = [
            self.service.route("t", kind="prompt", key=f"run_{index}")
            for index in range(200)
        ]
        selected = [item for item in hits if item]
        self.assertTrue(selected)
        self.assertEqual(
            selected[0]["payload"]["appendix"], "优先输出中文"
        )

    def test_rollback_stops_routing(self) -> None:
        candidate = self._canary_model_candidate("t")
        keys = [f"run_{index}" for index in range(200)]
        self.assertTrue(any(self.service.route("t", kind="model", key=k) for k in keys))
        self.service.rollback_candidate(
            "t", candidate["id"], reason="演练", actor="bob"
        )
        self.assertFalse(any(self.service.route("t", kind="model", key=k) for k in keys))


if __name__ == "__main__":
    unittest.main()
