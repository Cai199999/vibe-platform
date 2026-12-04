"""BACKEND_BINDING 确定性装配：标准 CRUD 不依赖 LLM。"""

from __future__ import annotations

import unittest

from ai_core.architect.binding import build_binding_draft
from ai_core.architect.contract import validate_draft
from ai_core.architect.llm import ArchitectContext


def _context() -> ArchitectContext:
    return ArchitectContext(
        project_id="proj_1",
        project_name="任务工作台",
        source_files={},
        ui_history=[],
        round=1,
        threshold=0.85,
        slots={
            "business.key_flows": "创建任务 -> 修改状态 -> 按状态筛选",
            "database.engine": "mysql",
        },
        app_shape="full_stack_system",
        output_phase="BACKEND_BINDING",
    )


def _base_contract() -> dict:
    return {
        "components": [
            {
                "name": "TaskMetrics",
                "role": "kpi",
                "sampleData": [{"metric": "待办", "value": 3}],
            },
            {
                "name": "TaskFilter",
                "role": "form",
                "description": "按状态筛选任务",
                "fields": ["status"],
            },
            {
                "name": "TaskList",
                "role": "card",
                "description": "任务卡片列表，含状态勾选",
                "fields": ["id", "title", "status", "priority", "dueDate", "createdAt"],
                "sampleData": [
                    {
                        "id": 1,
                        "title": "完成合同",
                        "status": "todo",
                        "priority": "high",
                        "dueDate": "2026-03-20",
                        "createdAt": "2026-03-18T09:00:00Z",
                    }
                ],
            },
            {
                "name": "CreateTaskForm",
                "role": "form",
                "description": "创建任务表单",
                "fields": ["title", "priority", "dueDate"],
            },
        ],
        "frontendRoutes": [{"path": "/", "name": "任务工作台"}],
        "includeAiCapability": False,
    }


class BindingDraftTest(unittest.TestCase):
    def test_builds_crud_contract_from_v0_components(self) -> None:
        draft = build_binding_draft(_context(), _base_contract())

        self.assertIsNotNone(draft)
        methods = {(route.method, route.path) for route in draft.api_routes}
        self.assertIn(("GET", "/api/v1/tasks"), methods)
        self.assertIn(("POST", "/api/v1/tasks"), methods)
        self.assertIn(("PATCH", "/api/v1/tasks/{id}"), methods)
        self.assertIn("CREATE TABLE tasks", draft.database_ddl)
        self.assertIn("title VARCHAR(255) NOT NULL", draft.database_ddl)
        self.assertIn("due_date DATE", draft.database_ddl)
        components = {item.component for item in draft.component_interactions}
        self.assertIn("TaskList", components)
        self.assertIn("CreateTaskForm", components)

        report = validate_draft(
            "full_stack_system",
            draft,
            project_mode="NEW_PROJECT",
            output_phase="BACKEND_BINDING",
        )
        self.assertTrue(report.valid, report.issues)

    def test_chinese_component_names_map_to_ascii_table(self) -> None:
        base = _base_contract()
        base["components"][2]["name"] = "任务列表"
        base["components"][3]["name"] = "新建任务表单"
        draft = build_binding_draft(_context(), base)

        self.assertIsNotNone(draft)
        self.assertIn("CREATE TABLE tasks", draft.database_ddl)
        self.assertTrue(draft.database_ddl.isascii())
        self.assertIn(
            ("GET", "/api/v1/tasks"),
            {(route.method, route.path) for route in draft.api_routes},
        )

    def test_returns_none_without_base_contract(self) -> None:
        self.assertIsNone(build_binding_draft(_context(), None))
        self.assertIsNone(build_binding_draft(_context(), {}))


if __name__ == "__main__":
    unittest.main()
