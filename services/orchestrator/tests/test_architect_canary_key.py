"""Architect 灰度分桶 key：同一项目的 V0 与 BACKEND_BINDING 共享一个桶。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ai_core.architect.service import canary_experiment_key
from ai_core.domain.architect import ArchitectRunRequest, ArchitectSource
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


class CanaryExperimentKeyTest(unittest.TestCase):
    def test_shares_project_bucket_across_phases(self) -> None:
        v0 = ArchitectRunRequest(project_id="p1")
        backend_binding = ArchitectRunRequest(
            project_id="p1",
            source=ArchitectSource(base_run_id="arc_base"),
        )
        self.assertEqual(canary_experiment_key(v0, "arc_v0"), "p1")
        self.assertEqual(
            canary_experiment_key(backend_binding, "arc_backend_binding"),
            "p1",
        )

    def test_missing_base_run_id_still_shares_bucket(self) -> None:
        v0 = ArchitectRunRequest(project_id="p1")
        backend_binding = ArchitectRunRequest(project_id="p1")
        self.assertEqual(
            canary_experiment_key(v0, "arc_v0"),
            canary_experiment_key(backend_binding, "arc_backend_binding"),
        )

    def test_different_projects_are_independent(self) -> None:
        left = ArchitectRunRequest(project_id="p1")
        right = ArchitectRunRequest(project_id="p2")
        self.assertNotEqual(
            canary_experiment_key(left, "arc_left"),
            canary_experiment_key(right, "arc_right"),
        )


class CanaryRoutingIntegrationTest(unittest.TestCase):
    """真实 FlywheelService 路由：两阶段共用 project 桶。"""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.service = FlywheelService(Path(self.tmp.name), canary_percent=50)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _model_candidate(self) -> dict:
        candidate = self.service.register_candidate(
            "t",
            kind="model",
            version="m1",
            payload={"model": "deepseek-candidate"},
            baseline_metrics=BASELINE,
        )
        self.service.evaluate_candidate("t", candidate["id"], candidate_metrics=OK)
        self.service.approve_candidate("t", candidate["id"], approved_by="bob")
        self.service.start_canary("t", candidate["id"], percent=50)
        return candidate

    def test_same_project_key_routes_both_phases_to_same_candidate(self) -> None:
        candidate = self._model_candidate()
        # 50% 灰度下先找一个命中桶的项目，再验证两个阶段共用它。
        project_id = next(
            project
            for project in (f"p{index}" for index in range(200))
            if self.service.route("t", kind="model", key=project)
        )
        v0 = ArchitectRunRequest(project_id=project_id)
        backend_binding = ArchitectRunRequest(
            project_id=project_id,
            source=ArchitectSource(base_run_id="arc_v0"),
        )
        v0_key = canary_experiment_key(v0, "arc_v0")
        backend_key = canary_experiment_key(backend_binding, "arc_backend")
        self.assertEqual(v0_key, project_id)
        self.assertEqual(backend_key, project_id)

        v0_selection = self.service.route("t", kind="model", key=v0_key)
        backend_selection = self.service.route("t", kind="model", key=backend_key)
        self.assertIsNotNone(v0_selection)
        self.assertIsNotNone(backend_selection)
        self.assertEqual(v0_selection["candidateId"], candidate["id"])
        self.assertEqual(backend_selection["candidateId"], candidate["id"])

        routed = [
            item
            for item in self.service.list_ledger("t", limit=50)
            if item["type"] == "candidate.routed"
            and item["detail"]["key"] == project_id
        ]
        self.assertGreaterEqual(len(routed), 3)


if __name__ == "__main__":
    unittest.main()
