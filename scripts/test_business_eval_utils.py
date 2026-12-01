#!/usr/bin/env python3
"""业务 Eval 纯函数单测：表名语义匹配与用例字段解析。

运行::

    python3 -m unittest scripts.test_business_eval_utils -v
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import business_eval  # noqa: E402


class TableMatchTest(unittest.TestCase):
    def test_plural_and_business_suffix(self) -> None:
        self.assertTrue(business_eval.table_matches("resumes", "resumes"))
        self.assertTrue(business_eval.table_matches("resume_submissions", "resumes"))
        self.assertTrue(business_eval.table_matches("customers", "customer"))
        self.assertTrue(business_eval.table_matches("user_profiles", "user"))

    def test_unrelated_tables_do_not_match(self) -> None:
        self.assertFalse(business_eval.table_matches("orders", "resumes"))
        self.assertFalse(business_eval.table_matches("customer_notes", "orders"))


class RouteMatchTest(unittest.TestCase):
    def test_api_version_prefix_is_ignored(self) -> None:
        routes = business_eval.actual_routes(
            {"apiRoutes": [{"method": "GET", "path": "/api/customers"}]}
        )
        expectation = business_eval.RouteExpectation("GET", "/api/v1/customers")
        self.assertTrue(business_eval.route_present(expectation, routes))

    def test_unrelated_route_still_rejected(self) -> None:
        routes = business_eval.actual_routes(
            {"apiRoutes": [{"method": "GET", "path": "/api/orders"}]}
        )
        expectation = business_eval.RouteExpectation("GET", "/api/v1/customers")
        self.assertFalse(business_eval.route_present(expectation, routes))


class FreezeVisualDocumentTest(unittest.TestCase):
    def test_freeze_sets_status_revision_and_hash(self) -> None:
        document = {
            "docId": "vdoc_demo",
            "status": "DRAFT",
            "revision": 0,
            "metadata": {"contentHash": ""},
            "review": {},
            "root": {"id": "root"},
        }
        frozen = business_eval.freeze_visual_document(document)
        self.assertEqual(frozen["status"], "FROZEN")
        self.assertEqual(frozen["revision"], 1)
        self.assertRegex(frozen["metadata"]["contentHash"], r"^sha256:[0-9a-f]{64}$")
        # 不修改入参（契约快照仍保持原样）。
        self.assertEqual(document["status"], "DRAFT")
        self.assertEqual(document["metadata"]["contentHash"], "")


class CaseParsingTest(unittest.TestCase):
    def test_upload_case_enables_runtime_acceptance(self) -> None:
        cases = {
            case.case_id: case
            for case in business_eval.load_cases(business_eval.DEFAULT_SUITE)
        }
        self.assertTrue(cases["biz_003"].runtime)
        self.assertTrue(cases["biz_003"].requires_upload)
        self.assertFalse(cases["biz_002"].runtime)


class ArchitectPayloadTest(unittest.TestCase):
    def _case(self) -> business_eval.CaseSpec:
        return business_eval.CaseSpec(
            case_id="biz_x",
            name="待办事项",
            tags=(),
            prompt="做一个待办事项应用",
            expected_app_shape="full_stack_system",
            expected_api_routes=(),
            expected_tables=(),
            expected_columns={},
            clarifications={},
            run_fullstack=True,
            requires_upload=False,
            requires_success_state=False,
            runtime=False,
        )

    def test_visual_v0_payload_is_frontend_only(self) -> None:
        payload = business_eval.architect_payload(
            self._case(),
            "deepseek",
            run_id="biz_x_v0",
            project_id="project_biz_x",
            output_phase="VISUAL_V0",
        )
        self.assertEqual(payload["outputPhase"], "VISUAL_V0")
        self.assertEqual(payload["projectMode"], "NEW_PROJECT")
        self.assertEqual(payload["projectId"], "project_biz_x")
        self.assertTrue(payload["qualityTier"])
        self.assertEqual(payload["source"], {"files": {}})
        self.assertNotIn("visualDocument", payload)

    def test_backend_binding_payload_carries_frozen_visual(self) -> None:
        frozen = {
            "schemaVersion": "1.0",
            "status": "FROZEN",
            "metadata": {"contentHash": "sha256:" + "a" * 64},
        }
        payload = business_eval.architect_payload(
            self._case(),
            "deepseek",
            run_id="biz_x_binding",
            project_id="project_biz_x",
            output_phase="BACKEND_BINDING",
            visual_document=frozen,
        )
        self.assertEqual(payload["outputPhase"], "BACKEND_BINDING")
        self.assertIs(payload["visualDocument"], frozen)
        self.assertTrue(
            any("后端" in item["content"] for item in payload["uiHistory"]),
            payload["uiHistory"],
        )


class HistoryTest(unittest.TestCase):
    def test_append_history_records_summary_and_failures(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            result = business_eval.CaseResult(case_id="biz_x", name="待办")
            result.app_shape = "lightweight_web"
            result.tokens = 12
            result.duration_s = 1.5
            result.checks.append(business_eval.Check("契约", True))
            result.checks.append(
                business_eval.Check("产物", False, "boom", category="artifact")
            )
            path = Path(directory) / "history.jsonl"
            business_eval.append_history(
                path,
                suite=Path("suite.yaml"),
                provider="deepseek",
                results=[result],
                total_tokens=12,
                total_cost=0.0,
                elapsed=1.5,
            )
            record = json.loads(path.read_text(encoding="utf-8").splitlines()[0])
            self.assertEqual(record["caseCount"], 1)
            self.assertEqual(record["passed"], 0)
            self.assertEqual(record["artifactCases"], 1)
            self.assertEqual(record["cases"][0]["failures"][0]["name"], "产物")


if __name__ == "__main__":
    unittest.main()
