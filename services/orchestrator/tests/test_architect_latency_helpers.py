"""延迟优化的确定性助手：JSON 截取与目标槽位预填。"""

from __future__ import annotations

import unittest

from ai_core.architect.graph import _prefill_slots_from_goal
from ai_core.architect.llm import _extract_json


class ExtractJsonTest(unittest.TestCase):
    def test_ignores_trailing_text_and_braces_inside_strings(self) -> None:
        raw = (
            '{"ok": true, "note": "包含 } 和 { 的字符串"}\n解释：以上是结果 {not json}'
        )
        self.assertEqual(
            _extract_json(raw),
            {"ok": True, "note": "包含 } 和 { 的字符串"},
        )

    def test_strips_markdown_fence(self) -> None:
        raw = '```json\n{"app_shape": "full_stack_system"}\n```'
        self.assertEqual(_extract_json(raw), {"app_shape": "full_stack_system"})


class GoalPrefillTest(unittest.TestCase):
    def test_extracts_entities_and_database(self) -> None:
        text = (
            "做一个库存管理：商品列表、入库/出库、低库存预警；"
            "核心实体 Product(id, name, sku, stock)、"
            "StockMovement(id, productId, quantity)；数据持久化到 MySQL。"
        )
        slots = _prefill_slots_from_goal(text)
        self.assertIn("Product(id, name, sku, stock)", slots["data.entities"])
        self.assertIn("StockMovement(id, productId, quantity)", slots["data.entities"])
        self.assertEqual(slots["database.engine"], "mysql")

    def test_ignores_ambiguous_text(self) -> None:
        self.assertEqual(_prefill_slots_from_goal("做一个工作台"), {})


if __name__ == "__main__":
    unittest.main()
