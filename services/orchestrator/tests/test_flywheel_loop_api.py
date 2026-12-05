"""飞轮改进循环 API：计划、迭代与门禁。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from ai_core.flywheel.loop import FlywheelLoop

SIGNAL = {
    "goalId": "G2",
    "title": "完整后端工程体系",
    "score": 68,
    "target": 90,
    "gaps": ["正式 migration 仍是 CREATE TABLE IF NOT EXISTS"],
}


class FlywheelLoopApiTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.loop = FlywheelLoop(Path(self.tmp.name))
        self.patcher = patch(
            "ai_core.api.flywheel_loop.get_flywheel_loop",
            return_value=self.loop,
        )
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        from ai_core.api.flywheel_loop import router

        app = FastAPI()
        app.include_router(router)
        self.client = TestClient(app)
        self.headers = {"X-Tenant-Id": "tenant-loop"}

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_plan_iteration_and_gate(self) -> None:
        created = self.client.post(
            "/api/v1/internal/flywheel/loop/plans",
            headers=self.headers,
            json={"signals": [SIGNAL], "version": "v1"},
        )
        self.assertEqual(created.status_code, 201)
        plan = created.json()["plan"]
        self.assertEqual(plan["summary"]["taskCount"], 1)

        status = self.client.get(
            "/api/v1/internal/flywheel/loop/status", headers=self.headers
        )
        self.assertEqual(status.status_code, 200)
        self.assertEqual(status.json()["readyTaskIds"], [plan["tasks"][0]["taskId"]])

        started = self.client.post(
            "/api/v1/internal/flywheel/loop/iterations",
            headers=self.headers,
            json={"maxTasks": 1},
        )
        self.assertEqual(started.status_code, 201)
        iteration = started.json()["iteration"]
        task_id = iteration["taskIds"][0]

        missing = self.client.post(
            f"/api/v1/internal/flywheel/loop/tasks/{task_id}/complete",
            headers=self.headers,
            json={"status": "DONE"},
        )
        self.assertEqual(missing.status_code, 400)
        self.assertEqual(missing.json()["detail"]["code"], "LOOP_METRIC_MISSING")

        completed = self.client.post(
            f"/api/v1/internal/flywheel/loop/tasks/{task_id}/complete",
            headers=self.headers,
            json={"status": "DONE", "metrics": {"migrationUpToDate": 1}},
        )
        self.assertEqual(completed.status_code, 200)
        self.assertEqual(completed.json()["task"]["status"], "DONE")

        finished = self.client.post(
            "/api/v1/internal/flywheel/loop/iterations/finish",
            headers=self.headers,
            json={"reason": "ok"},
        )
        self.assertEqual(finished.status_code, 200)
        self.assertEqual(finished.json()["iteration"]["status"], "PROMOTED")

        ledger = self.client.get(
            "/api/v1/internal/flywheel/loop/ledger", headers=self.headers
        )
        self.assertGreaterEqual(ledger.json()["count"], 3)

    def test_tenant_isolation(self) -> None:
        self.client.post(
            "/api/v1/internal/flywheel/loop/plans",
            headers={"X-Tenant-Id": "tenant-a"},
            json={"signals": [SIGNAL]},
        )
        other = self.client.get(
            "/api/v1/internal/flywheel/loop/status",
            headers={"X-Tenant-Id": "tenant-b"},
        )
        self.assertIsNone(other.json()["plan"])


if __name__ == "__main__":
    unittest.main()
