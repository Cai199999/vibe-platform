"""BACKEND_BINDING 多实体 / 子表 / 鉴权确定性装配。"""

from __future__ import annotations

import unittest

from ai_core.architect.binding import build_binding_draft
from ai_core.architect.contract import validate_draft
from ai_core.architect.llm import ArchitectContext


def _context() -> ArchitectContext:
    return ArchitectContext(
        project_id="proj_multi",
        project_name="库存与审批工作台",
        source_files={},
        ui_history=[],
        round=1,
        threshold=0.85,
        slots={
            "business.key_flows": "商品入库 -> 出库 -> 审批",
            "database.engine": "mysql",
        },
        app_shape="full_stack_system",
        output_phase="BACKEND_BINDING",
    )


def _inventory_contract() -> dict:
    return {
        "components": [
            {
                "name": "ProductTable",
                "role": "table",
                "description": "商品列表展示库存与阈值状态",
                "sampleData": [
                    {"id": 1, "name": "商品A", "sku": "SKU001", "stock": 100}
                ],
            },
            {
                "name": "MovementTable",
                "role": "table",
                "description": "出入库流水记录展示",
                "sampleData": [
                    {
                        "id": 1,
                        "productId": 1,
                        "type": "IN",
                        "quantity": 50,
                        "createdAt": "2025-01-01 10:00",
                    }
                ],
            },
            {
                "name": "StockInModal",
                "role": "form",
                "description": "入库弹窗选择商品填写数量",
                "fields": ["productId", "quantity"],
            },
            {
                "name": "StockOutModal",
                "role": "form",
                "description": "出库弹窗选择商品填写数量",
                "fields": ["productId", "quantity"],
            },
        ],
        "frontendRoutes": [{"path": "/", "name": "库存"}],
        "includeAiCapability": False,
    }


def _expense_contract() -> dict:
    return {
        "components": [
            {
                "name": "ExpenseTable",
                "role": "table",
                "description": "报销单列表，含审批操作列",
                "sampleData": [
                    {
                        "id": 1,
                        "title": "差旅费",
                        "amount": 1200.5,
                        "applicant": "张三",
                        "status": "pending",
                        "createdAt": "2024-01-01 10:00:00",
                    }
                ],
            },
            {
                "name": "SubmitExpenseForm",
                "role": "form",
                "description": "提交新报销单表单",
                "fields": ["title", "amount", "applicant"],
            },
            {
                "name": "ApprovalModal",
                "role": "form",
                "description": "审批意见弹窗，填写审批人、决定与意见",
                "fields": ["reviewer", "decision", "comment"],
            },
        ],
        "frontendRoutes": [{"path": "/", "name": "报销"}],
        "includeAiCapability": False,
    }


def _routes(draft) -> set[tuple[str, str]]:
    return {(route.method, route.path) for route in draft.api_routes}


class MultiEntityBindingTest(unittest.TestCase):
    def test_builds_two_tables_with_full_crud_and_relation(self) -> None:
        draft = build_binding_draft(_context(), _inventory_contract())
        self.assertIsNotNone(draft)
        self.assertIn("CREATE TABLE products", draft.database_ddl)
        self.assertIn("CREATE TABLE movements", draft.database_ddl)

        routes = _routes(draft)
        for table in ("products", "movements"):
            for method in ("GET", "POST", "PATCH", "DELETE"):
                path = (
                    f"/api/v1/{table}"
                    if method in {"GET", "POST"}
                    else f"/api/v1/{table}/{{id}}"
                )
                self.assertIn((method, path), routes)
            self.assertIn(("GET", f"/api/v1/{table}/{{id}}"), routes)

        relation = next(
            item for item in draft.relations if item.child_table == "movements"
        )
        self.assertEqual(relation.parent_table, "products")
        self.assertEqual(relation.foreign_key, "product_id")
        self.assertNotEqual(relation.alias, "movements")

        interactions = {
            (item.component, item.api_route) for item in draft.component_interactions
        }
        self.assertIn(("StockInModal", "POST /api/v1/movements"), interactions)
        self.assertIn(("MovementTable", "GET /api/v1/movements"), interactions)

        report = validate_draft(
            "full_stack_system",
            draft,
            project_mode="NEW_PROJECT",
            output_phase="BACKEND_BINDING",
        )
        self.assertTrue(report.valid, report.issues)

    def test_unmatched_form_becomes_child_table(self) -> None:
        draft = build_binding_draft(_context(), _expense_contract())
        self.assertIsNotNone(draft)
        self.assertIn("CREATE TABLE expenses", draft.database_ddl)
        self.assertIn("CREATE TABLE approvals", draft.database_ddl)
        approvals = next(
            item for item in draft.relations if item.child_table == "approvals"
        )
        self.assertEqual(approvals.parent_table, "expenses")
        self.assertEqual(approvals.foreign_key, "expense_id")
        interactions = {
            (item.component, item.api_route) for item in draft.component_interactions
        }
        self.assertIn(("ApprovalModal", "POST /api/v1/approvals"), interactions)

    def test_login_component_adds_auth_routes_and_users_table(self) -> None:
        contract = _inventory_contract()
        contract["components"].append(
            {
                "name": "LoginForm",
                "role": "form",
                "description": "账号密码登录",
                "fields": ["username", "password"],
            }
        )
        draft = build_binding_draft(_context(), contract)
        self.assertIsNotNone(draft)
        self.assertIn("CREATE TABLE users", draft.database_ddl)
        routes = {route.path: route for route in draft.api_routes}
        self.assertIn("/api/v1/auth/login", routes)
        self.assertIn("/api/v1/auth/register", routes)
        self.assertIn("/api/v1/auth/me", routes)
        self.assertFalse(routes["/api/v1/auth/login"].auth_required)
        self.assertFalse(routes["/api/v1/auth/register"].auth_required)
        # 登录表单不应该变成业务子表。
        self.assertNotIn("CREATE TABLE logins", draft.database_ddl)

    def test_existing_users_table_is_reused_for_auth(self) -> None:
        contract = _inventory_contract()
        contract["components"].extend(
            [
                {
                    "name": "UserTable",
                    "role": "table",
                    "description": "用户列表",
                    "sampleData": [{"id": 1, "username": "admin", "role": "admin"}],
                },
                {
                    "name": "LoginForm",
                    "role": "form",
                    "description": "账号密码登录",
                    "fields": ["username", "password"],
                },
            ]
        )
        draft = build_binding_draft(_context(), contract)
        self.assertIsNotNone(draft)
        self.assertEqual(draft.database_ddl.count("CREATE TABLE users"), 1)
        self.assertIn("password_hash", draft.database_ddl)


if __name__ == "__main__":
    unittest.main()
