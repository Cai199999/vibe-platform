"""VISUAL_V0 契约：虚拟树由确定性骨架生成，避免模型输出超限。"""

from __future__ import annotations

import json
import unittest

from ai_core.architect.graph import _with_v0_home_block
from ai_core.architect.llm import (
    ArchitectContext,
    ContractDraft,
    DeepSeekArchitectLLM,
)
from ai_core.domain.visual_document import validate_visual_document


def _context(output_phase: str = "VISUAL_V0") -> ArchitectContext:
    return ArchitectContext(
        project_id="proj_v0",
        project_name="AI 求职助理",
        source_files={},
        ui_history=[],
        slots={},
        app_shape="full_stack_system",
        round=0,
        threshold=0.85,
        output_phase=output_phase,
    )


def _draft() -> ContractDraft:
    return ContractDraft(
        contract_markdown="# V0 原型",
        page_layout=[
            {"region": "header", "title": "顶部导航"},
            {"region": "main", "title": "主内容区"},
        ],
        components=[
            {
                "name": "简历列表",
                "role": "list",
                "section": "主内容区",
                "description": "展示已上传简历与 JD 匹配结果",
            },
            {
                "name": "定制简历草稿",
                "role": "container",
                "section": "主内容区",
                "description": "展示针对某个 JD 的定制简历草稿",
            },
        ],
        frontend_routes=[{"path": "/", "name": "求职工作台"}],
    )


class VisualV0DeterministicTest(unittest.TestCase):
    def test_v0_builds_valid_visual_document(self) -> None:
        result = DeepSeekArchitectLLM._ensure_v0_visual(  # type: ignore[arg-type]
            object(), _context(), _draft()
        )

        self.assertTrue(result.visual_document)
        self.assertEqual(result.api_routes, [])
        self.assertEqual(result.database_ddl, "")
        self.assertEqual(result.relations, [])
        self.assertEqual(result.component_interactions, [])
        report = validate_visual_document(result.visual_document)
        self.assertTrue(report.ok, report.errors)
        root = result.visual_document.get("root") or {}
        self.assertEqual(root.get("type"), "page")
        # 模型漏 implementation_path 时按路由确定性补齐，避免整轮失败。
        self.assertEqual(len(result.implementation_path), 1)
        self.assertIn("求职工作台", result.implementation_path[0].title)
        self.assertTrue(any("确定性补齐" in item for item in result.assumptions))

    def test_home_block_fallback_adds_summary_component(self) -> None:
        """V0 首页只有卡片时，确定性补 summary，而不是直接失败。"""
        draft = ContractDraft(
            contract_markdown="# 客户管理",
            components=[
                {"name": "客户卡片", "role": "card", "page": "/"},
                {"name": "筛选栏", "role": "filter", "page": "/"},
            ],
        )
        patched = _with_v0_home_block(draft, project_id="proj_v0", title="客户管理")
        self.assertEqual(len(patched.components), 3)
        added = patched.components[-1]
        self.assertEqual(added["role"], "summary")
        self.assertEqual(added["page"], "/")
        # 原组件保持不变。
        self.assertEqual(draft.components[0]["name"], "客户卡片")
        # 虚拟树必须真的包含新增区块，而不是只改契约列表。
        report = validate_visual_document(patched.visual_document)
        self.assertTrue(report.ok, report.errors)
        self.assertIn(
            "数据概览", json.dumps(patched.visual_document, ensure_ascii=False)
        )

    def test_non_v0_phase_is_untouched(self) -> None:
        draft = _draft()
        result = DeepSeekArchitectLLM._ensure_v0_visual(  # type: ignore[arg-type]
            object(), _context("FULL"), draft
        )
        self.assertIs(result, draft)


if __name__ == "__main__":
    unittest.main()
