"""OTel Collector 替身：trace 级采样、文件轮转与保留策略。"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

_TEST_DIR = Path(__file__).resolve().parent
# 仓库内为 <root>/scripts，容器内为 /app/scripts；沿父目录查找即可兼容。
for _parent in _TEST_DIR.parents:
    _candidate = _parent / "scripts"
    if (_candidate / "otel_span_receiver.py").is_file():
        if str(_candidate) not in sys.path:
            sys.path.insert(0, str(_candidate))
        break

from otel_span_receiver import SpanStore, should_keep_trace  # noqa: E402


def _span(trace_id: str, name: str = "span") -> dict:
    return {"traceId": trace_id, "name": name, "service": "test"}


class TraceSamplingTest(unittest.TestCase):
    def test_boundaries_are_exact(self) -> None:
        self.assertTrue(should_keep_trace("abc", 1.0))
        self.assertFalse(should_keep_trace("abc", 0.0))

    def test_sampling_is_deterministic_per_trace(self) -> None:
        keep = "00000000000000000000000000000001"
        drop = "ffffffffffffffffffffffffffffffff"
        self.assertTrue(should_keep_trace(keep, 0.5))
        self.assertFalse(should_keep_trace(drop, 0.5))
        for _ in range(5):
            self.assertTrue(should_keep_trace(keep, 0.5))
            self.assertFalse(should_keep_trace(drop, 0.5))


class SpanStoreTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "otel" / "spans.jsonl"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _store(self, **overrides) -> SpanStore:
        options = {
            "max_bytes": 10_000,
            "retention_days": 7,
            "max_files": 10,
            "sampling_ratio": 1.0,
        }
        options.update(overrides)
        return SpanStore(self.path, **options)

    def test_sampling_drops_all_spans_of_a_trace_and_counts(self) -> None:
        store = self._store(sampling_ratio=0.5)
        kept, dropped = store.write(
            [
                _span("00000000000000000000000000000001", "a"),
                _span("00000000000000000000000000000001", "b"),
                _span("ffffffffffffffffffffffffffffffff", "c"),
            ]
        )

        self.assertEqual(kept, 2)
        self.assertEqual(dropped, 1)
        self.assertEqual(store.stats["droppedSpans"], 1)
        self.assertEqual(store.stats["droppedTraces"], 1)
        lines = self.path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 2)
        self.assertEqual(
            {json.loads(line)["traceId"] for line in lines},
            {"00000000000000000000000000000001"},
        )

    def test_rotation_keeps_configured_number_of_files(self) -> None:
        store = self._store(max_bytes=200, max_files=3)
        padding = "x" * 120
        for index in range(6):
            store.write([_span(f"{index:032x}", padding)])

        self.assertGreaterEqual(store.stats["rotations"], 1)
        files = [self.path] + store.rotated_files()
        existing = [item for item in files if item.exists()]
        self.assertLessEqual(len(existing), 3)
        self.assertTrue(self.path.exists())
        # 保留最新后缀：.1 必须存在，最老的 .3 已被清理。
        self.assertTrue(self.path.with_name(self.path.name + ".1").exists())
        self.assertFalse(self.path.with_name(self.path.name + ".3").exists())

    def test_retention_days_prunes_old_rotated_files(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        old = self.path.with_name(self.path.name + ".1")
        fresh = self.path.with_name(self.path.name + ".2")
        old.write_text("old\n", encoding="utf-8")
        fresh.write_text("fresh\n", encoding="utf-8")
        old_time = 10 * 86400
        import os

        os.utime(old, (old_time, old_time))

        store = self._store(retention_days=1)

        self.assertFalse(old.exists())
        self.assertTrue(fresh.exists())
        self.assertGreaterEqual(store.stats["prunedFiles"], 1)

    def test_max_files_prunes_excess_rotations(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        for index in range(1, 6):
            self.path.with_name(f"{self.path.name}.{index}").write_text(
                "x\n", encoding="utf-8"
            )

        store = self._store(max_files=3)

        self.assertEqual(
            [item.name for item in store.rotated_files()],
            [f"{self.path.name}.1", f"{self.path.name}.2"],
        )

    def test_summary_groups_by_service_and_tenant_app(self) -> None:
        store = self._store()
        base = {
            "traceId": "0" * 31 + "1",
            "service": "vibe-app",
            "resource": {
                "service.name": "vibe-app",
                "tenant.id": "tenant_a",
                "app.id": "proj_1",
                "app.name": "ToDo",
            },
            "status": {"code": 2, "message": "boom"},
            "startTimeUnixNano": 1_000_000_000,
            "endTimeUnixNano": 1_120_000_000,
            "name": "ai.chat",
        }
        store.write([base, {**base, "name": "ai.agent", "status": {"code": 0}}])

        summary = store.summary()
        app = summary["apps"]["tenant_a|proj_1"]
        self.assertEqual(app["spans"], 2)
        self.assertEqual(app["errors"], 1)
        self.assertEqual(app["errorRate"], 0.5)
        self.assertEqual(app["avgDurationMs"], 120.0)
        self.assertEqual(app["lastSpanName"], "ai.agent")
        self.assertIn("vibe-app", summary["services"])

    def test_summary_restores_from_jsonl_after_restart(self) -> None:
        store = self._store()
        store.write(
            [
                {
                    "traceId": "trace-1",
                    "service": "vibe-app",
                    "resource": {
                        "service.name": "vibe-app",
                        "tenant.id": "tenant_a",
                        "app.id": "proj_1",
                    },
                    "status": {"code": 0},
                    "startTimeUnixNano": 1,
                    "endTimeUnixNano": 1_000_001,
                    "name": "ai.chat",
                }
            ]
        )

        restarted = self._store()

        summary = restarted.summary()
        self.assertEqual(summary["apps"]["tenant_a|proj_1"]["spans"], 1)
        self.assertIn("vibe-app", summary["services"])

    def test_write_creates_parent_directory(self) -> None:
        store = self._store()
        kept, dropped = store.write([_span("00000000000000000000000000000001")])
        self.assertEqual((kept, dropped), (1, 0))
        self.assertTrue(self.path.exists())


if __name__ == "__main__":
    unittest.main()
