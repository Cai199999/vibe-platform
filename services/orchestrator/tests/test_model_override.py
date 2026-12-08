"""运行期模型覆盖：默认 flash，用户说 v4 时切换。"""

from __future__ import annotations

import unittest

from ai_core.adapters.model.override import (
    apply_model_request,
    clear_override,
    detect_model_request,
    get_override,
    set_override,
    status,
)
from ai_core.adapters.model.router import ModelRouter
from ai_core.config import Settings


class ModelOverrideTest(unittest.TestCase):
    def tearDown(self) -> None:
        clear_override(source="test")

    def test_detects_v4_and_flash_phrases(self) -> None:
        self.assertEqual(detect_model_request("这个项目使用 v4"), "v4")
        self.assertEqual(detect_model_request("请用V4-Pro 生成"), "v4")
        self.assertEqual(detect_model_request("换回 flash 吧"), "flash")
        self.assertEqual(detect_model_request("使用 deepseek-flash"), "flash")
        self.assertEqual(detect_model_request("做一个 CRM"), "")

    def test_override_wins_over_tier_config(self) -> None:
        settings = Settings(
            deepseek_api_key="test-key",
            deepseek_model="deepseek-flash",
            model_fast_name="deepseek-flash",
            model_strong_name="deepseek-flash",
            model_v4_name="deepseek-v4-pro",
        )
        router = ModelRouter(settings)
        self.assertEqual(router.resolve("architect_contract").model, "deepseek-flash")

        set_override("deepseek-v4-pro", source="test")
        self.assertEqual(router.resolve("architect_contract").model, "deepseek-v4-pro")
        self.assertEqual(router.resolve("architect_analyze").model, "deepseek-v4-pro")
        self.assertEqual(get_override(), "deepseek-v4-pro")

        clear_override(source="test")
        self.assertEqual(router.resolve("architect_contract").model, "deepseek-flash")
        self.assertEqual(get_override(), "")

    def test_apply_model_request_switches_and_resets(self) -> None:
        state = apply_model_request("这次使用 v4", source="test")
        self.assertTrue(state["active"])
        self.assertEqual(state["model"], "deepseek-v4-pro")

        reset = apply_model_request("还是换回 flash", source="test")
        self.assertFalse(reset["active"])
        self.assertEqual(reset["model"], "")
        self.assertEqual(status()["remainingSeconds"], 0)


if __name__ == "__main__":
    unittest.main()
