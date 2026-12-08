"""通用任务计划的持久化与回读 API。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from ai_core.api.planning import _planner_client, _store, router
from ai_core.planning.dynamic import build_dynamic_plan
from ai_core.planning.generic import validate_generic_plan
from ai_core.planning.store import GenericPlanStore, PlanStoreError
from ai_core.ports.model import ModelClientError


class GenericPlanStoreTest(unittest.TestCase):
    def test_plan_persists_and_status_can_resume(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = GenericPlanStore(tmp)
            plan = store.save(
                "tenant-a",
                {
                    "planId": "gplan_1",
                    "taskId": "gtask_1",
                    "title": "修复登录报错",
                    "kind": "bugfix",
                    "status": "PLANNED",
                },
            )
            self.assertEqual(plan["revision"], 1)
            self.assertTrue(plan["createdAt"])
            self.assertTrue(Path(tmp).exists())

            reloaded = GenericPlanStore(tmp).get("tenant-a", "gplan_1")
            self.assertIsNotNone(reloaded)
            self.assertEqual(reloaded["title"], "修复登录报错")

            running = store.update_status("tenant-a", "gplan_1", "running")
            self.assertEqual(running["status"], "RUNNING")
            self.assertEqual(running["revision"], 2)

            store.update_status("tenant-a", "gplan_1", "DONE")
            with self.assertRaises(PlanStoreError):
                store.update_status("tenant-a", "gplan_1", "PAUSED")

            self.assertIsNone(store.get("tenant-b", "gplan_1"))
            self.assertEqual(store.list("tenant-a")[0]["planId"], "gplan_1")
            self.assertEqual(store.list("tenant-b"), [])

    def test_invalid_status_and_missing_plan(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = GenericPlanStore(tmp)
            with self.assertRaises(PlanStoreError) as invalid:
                store.update_status("tenant-a", "gplan_x", "SLEEPING")
            self.assertEqual(invalid.exception.code, "PLAN_STATUS_INVALID")
            with self.assertRaises(PlanStoreError) as missing:
                store.update_status("tenant-a", "gplan_x", "RUNNING")
            self.assertEqual(missing.exception.code, "PLAN_NOT_FOUND")


class PlanningApiTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = GenericPlanStore(self.tmp.name)
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[_store] = lambda: self.store
        self.client = TestClient(app)
        self.headers = {"X-Tenant-Id": "tenant-plan"}

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_create_read_list_and_resume(self) -> None:
        created = self.client.post(
            "/api/v1/internal/planning/generic",
            headers=self.headers,
            json={
                "title": "给订单接口加分页",
                "objective": "支持 limit/offset 且保持幂等",
                "kind": "feature",
            },
        )
        self.assertEqual(created.status_code, 201)
        body = created.json()
        self.assertTrue(body["persisted"])
        plan_id = body["plan"]["planId"]
        self.assertEqual(body["plan"]["status"], "PLANNED")

        fetched = self.client.get(
            f"/api/v1/internal/planning/generic/{plan_id}", headers=self.headers
        )
        self.assertEqual(fetched.status_code, 200)
        self.assertEqual(fetched.json()["plan"]["planId"], plan_id)

        listed = self.client.get(
            "/api/v1/internal/planning/generic", headers=self.headers
        )
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.json()["plans"][0]["planId"], plan_id)

        resumed = self.client.post(
            f"/api/v1/internal/planning/generic/{plan_id}/status",
            headers=self.headers,
            json={"status": "running", "note": "从步骤 2 继续"},
        )
        self.assertEqual(resumed.status_code, 200)
        self.assertEqual(resumed.json()["plan"]["status"], "RUNNING")
        self.assertEqual(resumed.json()["plan"]["note"], "从步骤 2 继续")

        invalid = self.client.post(
            f"/api/v1/internal/planning/generic/{plan_id}/status",
            headers=self.headers,
            json={"status": "SLEEPING"},
        )
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(invalid.json()["detail"]["code"], "PLAN_STATUS_INVALID")

    def test_missing_plan_returns_404(self) -> None:
        missing = self.client.get(
            "/api/v1/internal/planning/generic/gplan_missing", headers=self.headers
        )
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(missing.json()["detail"]["code"], "PLAN_NOT_FOUND")

    def test_tenant_isolation(self) -> None:
        created = self.client.post(
            "/api/v1/internal/planning/generic",
            headers=self.headers,
            json={"title": "租户 A 的计划"},
        )
        plan_id = created.json()["plan"]["planId"]
        other = self.client.get(
            f"/api/v1/internal/planning/generic/{plan_id}",
            headers={"X-Tenant-Id": "tenant-other"},
        )
        self.assertEqual(other.status_code, 404)


class _FakePlannerClient:
    def __init__(self, payload: dict | None = None, *, raises: bool = False) -> None:
        self.payload = payload or {}
        self.raises = raises

    def generate_json(self, task, system, human, *, json_schema=None):  # noqa: ANN001
        if self.raises:
            raise ModelClientError("gateway down")
        import json

        return json.dumps(self.payload, ensure_ascii=False)


class DynamicPlanTest(unittest.TestCase):
    def _payload(self) -> dict:
        return {
            "steps": [
                {
                    "title": "盘点既有表结构与调用点",
                    "executor": "code",
                    "risk": "low",
                    "acceptance": ["列出所有读写该表的模块"],
                    "rollback": {"action": "无需回滚", "point": "none"},
                },
                {
                    "title": "双写并回填历史数据",
                    "executor": "code",
                    "risk": "high",
                    "acceptance": ["新旧字段一致性达到 100%"],
                    "rollback": {
                        "action": "关闭双写并清理新列",
                        "point": "pre_backfill",
                    },
                    "dependsOn": ["盘点既有表结构与调用点"],
                },
                {
                    "title": "切换读取并观察一周",
                    "executor": "eval",
                    "risk": "medium",
                    "acceptance": ["错误率不高于基线"],
                    "rollback": {"action": "切回旧字段", "point": "pre_switch"},
                    "dependsOn": ["双写并回填历史数据"],
                },
            ]
        }

    def test_model_decomposition_is_valid_and_dependent(self) -> None:
        plan = build_dynamic_plan(
            {"title": "订单表跨模块迁移", "kind": "migration"},
            client=_FakePlannerClient(self._payload()),
        )
        self.assertEqual(plan["decomposition"], "model")
        self.assertEqual(len(plan["steps"]), 3)
        self.assertEqual(validate_generic_plan(plan), [])
        self.assertEqual(plan["steps"][2]["dependsOn"], [plan["steps"][1]["stepId"]])
        self.assertEqual(len(plan["rollbackPoints"]), 2)

    def test_client_failure_falls_back_to_template(self) -> None:
        plan = build_dynamic_plan(
            {"title": "订单表跨模块迁移", "kind": "migration"},
            client=_FakePlannerClient(raises=True),
        )
        self.assertEqual(plan["decomposition"], "template_fallback")
        self.assertTrue(plan["fallbackReason"])
        self.assertEqual(validate_generic_plan(plan), [])

    def test_api_dynamic_plan_is_persisted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = GenericPlanStore(tmp)
            app = FastAPI()
            app.include_router(router)
            app.dependency_overrides[_store] = lambda: store
            app.dependency_overrides[_planner_client] = lambda: _FakePlannerClient(
                self._payload()
            )
            client = TestClient(app)
            headers = {"X-Tenant-Id": "tenant-dyn"}
            created = client.post(
                "/api/v1/internal/planning/generic",
                headers=headers,
                json={"title": "订单表跨模块迁移", "dynamic": True},
            )
            self.assertEqual(created.status_code, 201)
            body = created.json()
            self.assertEqual(body["plan"]["decomposition"], "model")
            fetched = client.get(
                f"/api/v1/internal/planning/generic/{body['plan']['planId']}",
                headers=headers,
            )
            self.assertEqual(fetched.status_code, 200)
            self.assertEqual(fetched.json()["plan"]["decomposition"], "model")


if __name__ == "__main__":
    unittest.main()
