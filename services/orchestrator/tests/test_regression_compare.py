"""评测回归对比：退化判定、任务信号与最新报告选择。"""

from __future__ import annotations

import json
import os
import tempfile
import time
import unittest
from pathlib import Path

from ai_core.evaluation.regression import (
    compare_latest,
    compare_reports,
    latest_reports,
)


def _report(**overrides):
    data = {
        "successRate": 1.0,
        "autoAcceptRate": 1.0,
        "p50DurationMs": 100_000,
        "p95DurationMs": 150_000,
        "costTotal": 1.0,
    }
    data.update(overrides)
    return data


class RegressionCompareTest(unittest.TestCase):
    def test_identical_or_improved_reports_pass(self) -> None:
        result = compare_reports(
            _report(successRate=1.0, p95DurationMs=140_000, costTotal=0.9),
            _report(),
        )

        self.assertFalse(result["blocked"])
        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["regressions"], [])
        self.assertEqual(result["signals"], [])

    def test_success_rate_drop_blocks_and_generates_task(self) -> None:
        result = compare_reports(
            _report(successRate=0.8),
            _report(successRate=1.0),
        )

        self.assertTrue(result["blocked"])
        self.assertEqual(result["status"], "REGRESSED")
        self.assertEqual(
            [item["metric"] for item in result["regressions"]],
            ["successRate"],
        )
        self.assertEqual(result["signals"][0]["goalId"], "G1")
        self.assertIn("成功率", result["signals"][0]["gaps"][0])

    def test_lower_is_better_metric_uses_relative_tolerance(self) -> None:
        # 150s * 1.15 = 172.5s；175s 超过容差。
        regressed = compare_reports(
            _report(p95DurationMs=175_000),
            _report(p95DurationMs=150_000),
        )
        allowed = compare_reports(
            _report(p95DurationMs=160_000),
            _report(p95DurationMs=150_000),
        )

        self.assertTrue(regressed["blocked"])
        self.assertFalse(allowed["blocked"])

    def test_missing_metrics_are_skipped(self) -> None:
        result = compare_reports(
            {"metrics": {"recallAtK": 0.7}},
            {"metrics": {"recallAtK": 0.9}},
        )

        self.assertEqual(
            [item["metric"] for item in result["regressions"]],
            ["recallAtK"],
        )
        self.assertEqual(result["signals"][0]["goalId"], "G4")

    def test_latest_reports_orders_by_mtime_and_excludes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = root / "stability_a.json"
            second = root / "stability_b.json"
            other = root / "other.json"
            first.write_text("{}", encoding="utf-8")
            second.write_text("{}", encoding="utf-8")
            other.write_text("{}", encoding="utf-8")
            now = time.time()
            os.utime(first, (now - 20, now - 20))
            os.utime(second, (now - 10, now - 10))

            picked = latest_reports(
                root, "stability_*.json", exclude=second, limit=2
            )

            self.assertEqual(picked, [first])

    def test_compare_latest_returns_no_baseline(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "stability_only.json").write_text(
                json.dumps(_report()), encoding="utf-8"
            )

            result = compare_latest(root, "stability_*.json")

            self.assertEqual(result["status"], "NO_BASELINE")
            self.assertFalse(result["blocked"])


if __name__ == "__main__":
    unittest.main()
