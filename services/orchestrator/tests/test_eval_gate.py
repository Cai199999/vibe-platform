"""评测发布门禁的检查与任务信号生成。"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

_TEST_DIR = Path(__file__).resolve().parent
for _parent in _TEST_DIR.parents:
    _candidate = _parent / "scripts"
    if (_candidate / "eval_gate.py").is_file():
        if str(_candidate) not in sys.path:
            sys.path.insert(0, str(_candidate))
        break

import eval_gate  # noqa: E402


class EvalGateTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _write(self, name: str, payload: dict) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload), encoding="utf-8")
        return path

    def test_benchmark_regression_blocks_and_creates_signal(self) -> None:
        self._write(
            "rag/baseline.json",
            {"version": "base", "metrics": {"recallAtK": 1.0}},
        )
        report = self._write(
            "rag/rag-recall-current.json",
            {
                "metrics": {"recallAtK": 0.8},
                "comparison": {
                    "status": "REGRESSED",
                    "regressions": [{"id": "rag_007", "reason": "hit_lost"}],
                },
            },
        )

        check = eval_gate._benchmark_check(
            "rag-recall",
            report_dir=self.root / "rag",
            report_pattern="rag-recall-*.json",
            baseline_path=self.root / "rag" / "baseline.json",
        )
        signals = eval_gate._signals([check])

        self.assertTrue(check["blocked"])
        self.assertEqual(check["status"], "REGRESSED")
        self.assertEqual(check["report"], str(report))
        self.assertEqual(len(signals), 1)
        self.assertEqual(signals[0]["goalId"], "G5")
        self.assertIn("rag-recall", signals[0]["title"])

    def test_ok_benchmark_does_not_block(self) -> None:
        self._write("planner/baseline.json", {"version": "base", "metrics": {}})
        self._write(
            "planner/generic-planner-current.json",
            {"metrics": {}, "comparison": {"status": "OK", "regressions": []}},
        )

        check = eval_gate._benchmark_check(
            "generic-planner",
            report_dir=self.root / "planner",
            report_pattern="generic-planner-*.json",
            baseline_path=self.root / "planner" / "baseline.json",
        )

        self.assertFalse(check["blocked"])
        self.assertEqual(eval_gate._signals([check]), [])

    def test_missing_report_is_not_blocking(self) -> None:
        check = eval_gate._benchmark_check(
            "rag-recall",
            report_dir=self.root / "missing",
            report_pattern="rag-recall-*.json",
            baseline_path=self.root / "missing" / "baseline.json",
        )

        self.assertEqual(check["status"], "NO_REPORT")
        self.assertFalse(check["blocked"])

    def test_stability_signals_are_preserved(self) -> None:
        check = {
            "name": "g1-stability",
            "status": "REGRESSED",
            "blocked": True,
            "regressions": [{"metric": "successRate"}],
            "signals": [{"goalId": "G1", "title": "稳定性退化"}],
        }

        signals = eval_gate._signals([check])

        self.assertEqual(signals, check["signals"])


if __name__ == "__main__":
    unittest.main()
