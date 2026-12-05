"""飞轮 API：租户隔离、数据集与候选审批链路。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from ai_core.flywheel.service import FlywheelService

BASELINE = {
    "quality": 0.9,
    "cost": 1.0,
    "p95": 100.0,
    "securityIncidents": 0,
    "rollbackRate": 0.01,
}
CANDIDATE_OK = {
    "quality": 0.9,
    "cost": 1.02,
    "p95": 105.0,
    "securityIncidents": 0,
    "rollbackRate": 0.01,
}


class FlywheelApiTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.service = FlywheelService(Path(self.tmp.name), canary_percent=10)
        self.patcher = patch(
            "ai_core.api.flywheel.get_flywheel_service",
            return_value=self.service,
        )
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        from ai_core.api.flywheel import router

        app = FastAPI()
        app.include_router(router)
        self.client = TestClient(app)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_feedback_is_tenant_scoped(self) -> None:
        response = self.client.post(
            "/api/v1/internal/flywheel/feedback",
            headers={"X-Tenant-Id": "tenant-a"},
            json={
                "projectId": "p1",
                "outcome": "rejected",
                "comment": "邮箱 a@b.com",
            },
        )
        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertTrue(body["created"])
        self.assertIn("[REDACTED_EMAIL]", body["feedback"]["comment"])

        mine = self.client.get(
            "/api/v1/internal/flywheel/feedback",
            headers={"X-Tenant-Id": "tenant-a"},
        )
        self.assertEqual(mine.json()["count"], 1)
        other = self.client.get(
            "/api/v1/internal/flywheel/feedback",
            headers={"X-Tenant-Id": "tenant-b"},
        )
        self.assertEqual(other.json()["count"], 0)

    def test_invalid_feedback_returns_400(self) -> None:
        response = self.client.post(
            "/api/v1/internal/flywheel/feedback",
            json={"comment": "无结论"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["detail"]["code"], "FEEDBACK_INCOMPLETE")

    def test_simulated_dataset_and_unknown_persona(self) -> None:
        response = self.client.post(
            "/api/v1/internal/flywheel/datasets/simulated",
            json={"perPersona": 1, "seed": 11},
        )
        self.assertEqual(response.status_code, 201)
        dataset = response.json()["dataset"]
        self.assertEqual(dataset["caseCount"], 4)
        self.assertTrue(dataset["coverage"]["hasSimulated"])

        bad = self.client.post(
            "/api/v1/internal/flywheel/datasets/simulated",
            json={"personaIds": ["persona_missing"]},
        )
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(bad.json()["detail"]["code"], "PERSONA_NOT_FOUND")

    def test_feedback_dataset_over_http(self) -> None:
        empty = self.client.post(
            "/api/v1/internal/flywheel/datasets/from-feedback",
            headers={"X-Tenant-Id": "tenant-empty"},
            json={"name": "feedback"},
        )
        self.assertEqual(empty.status_code, 409)
        self.assertEqual(empty.json()["detail"]["code"], "DATASET_NO_FEEDBACK")

        self.client.post(
            "/api/v1/internal/flywheel/feedback",
            headers={"X-Tenant-Id": "tenant-a"},
            json={
                "id": "fb_api_1",
                "projectId": "p1",
                "runId": "run_api",
                "outcome": "rejected",
                "rating": 2,
                "comment": "提交按钮没有反馈",
            },
        )
        response = self.client.post(
            "/api/v1/internal/flywheel/datasets/from-feedback",
            headers={"X-Tenant-Id": "tenant-a"},
            json={"name": "feedback", "version": "ds_fb_api"},
        )
        self.assertEqual(response.status_code, 201)
        dataset = response.json()["dataset"]
        self.assertEqual(dataset["caseCount"], 1)
        self.assertEqual(dataset["cases"][0]["source"], "user_feedback")
        self.assertEqual(dataset["cases"][0]["metadata"]["feedbackId"], "fb_api_1")
        self.assertEqual(dataset["sourceLabels"]["userFeedback"], 1)

        listed = self.client.get(
            "/api/v1/internal/flywheel/datasets",
            headers={"X-Tenant-Id": "tenant-a"},
        )
        self.assertEqual(listed.json()["count"], 1)

    def test_candidate_flow_over_http(self) -> None:
        created = self.client.post(
            "/api/v1/internal/flywheel/candidates",
            json={
                "kind": "prompt",
                "version": "v-api-1",
                "baselineMetrics": BASELINE,
                "createdBy": "alice",
            },
        )
        self.assertEqual(created.status_code, 201)
        candidate_id = created.json()["candidate"]["id"]

        evaluated = self.client.post(
            f"/api/v1/internal/flywheel/candidates/{candidate_id}/evaluate",
            json={"candidateMetrics": CANDIDATE_OK},
        )
        self.assertEqual(evaluated.status_code, 200)
        self.assertTrue(evaluated.json()["gate"]["passed"])

        early_canary = self.client.post(
            f"/api/v1/internal/flywheel/candidates/{candidate_id}/canary",
            json={},
        )
        self.assertEqual(early_canary.status_code, 409)

        approved = self.client.post(
            f"/api/v1/internal/flywheel/candidates/{candidate_id}/approve",
            json={"approvedBy": "bob", "note": "ok"},
        )
        self.assertEqual(approved.status_code, 200)

        canary = self.client.post(
            f"/api/v1/internal/flywheel/candidates/{candidate_id}/canary",
            json={"percent": 10, "actor": "bob"},
        )
        self.assertEqual(canary.json()["candidate"]["status"], "CANARY")

        metrics = self.client.post(
            f"/api/v1/internal/flywheel/candidates/{candidate_id}/canary-metrics",
            json={"metrics": CANDIDATE_OK},
        )
        self.assertFalse(metrics.json()["autoRolledBack"])

        promoted = self.client.post(
            f"/api/v1/internal/flywheel/candidates/{candidate_id}/promote",
            json={"actor": "bob"},
        )
        self.assertEqual(promoted.json()["candidate"]["status"], "PROMOTED")

        ledger = self.client.get(
            f"/api/v1/internal/flywheel/candidates/{candidate_id}/ledger"
        )
        self.assertEqual(ledger.status_code, 200)
        self.assertGreaterEqual(ledger.json()["count"], 6)

        summary = self.client.get("/api/v1/internal/flywheel/summary")
        self.assertEqual(summary.json()["candidates"]["byStatus"]["PROMOTED"], 1)

    def test_missing_candidate_returns_404(self) -> None:
        response = self.client.get("/api/v1/internal/flywheel/candidates/cand_none")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["detail"]["code"], "CANDIDATE_NOT_FOUND")


if __name__ == "__main__":
    unittest.main()
