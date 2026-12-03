"""Architect 灰度分桶 key：同一实验单元共享一个桶。"""

from __future__ import annotations

import unittest

from ai_core.architect.service import canary_experiment_key
from ai_core.domain.architect import ArchitectRunRequest, ArchitectSource


class CanaryExperimentKeyTest(unittest.TestCase):
    def test_uses_base_run_id_for_backend_binding(self) -> None:
        request = ArchitectRunRequest(
            project_id="p1",
            source=ArchitectSource(base_run_id="arc_base"),
        )
        self.assertEqual(
            canary_experiment_key(request, "arc_backend_binding"),
            "arc_base",
        )

    def test_falls_back_to_current_run_id(self) -> None:
        request = ArchitectRunRequest(project_id="p1")
        self.assertEqual(canary_experiment_key(request, "arc_v0"), "arc_v0")


if __name__ == "__main__":
    unittest.main()
