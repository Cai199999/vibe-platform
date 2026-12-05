"""链路追踪：禁用降级、span 导出与属性过滤。"""

from __future__ import annotations

import unittest
from types import SimpleNamespace

from fastapi import FastAPI

from ai_core.observability import tracing


def _settings(enabled: bool) -> SimpleNamespace:
    return SimpleNamespace(
        otel_enabled=enabled,
        otel_exporter_otlp_endpoint="http://127.0.0.1:4318/v1/traces",
        otel_sampling_ratio=1.0,
        service_name="python-ai",
        service_version="test",
        app_env="test",
    )


class TracingTest(unittest.TestCase):
    def test_disabled_tracing_is_noop(self) -> None:
        self.assertIsNone(tracing.configure_tracing(FastAPI(), _settings(False)))
        with tracing.span("unit.disabled", {"component": "test"}) as current:
            self.assertIsNone(current)

    def test_span_is_exported_with_in_memory_exporter(self) -> None:
        try:
            from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
                InMemorySpanExporter,
            )
        except ImportError:
            self.skipTest("opentelemetry sdk 未安装")

        exporter = InMemorySpanExporter()
        provider = tracing.configure_tracing(
            FastAPI(),
            _settings(True),
            exporter=exporter,
        )
        self.assertIsNotNone(provider)
        with tracing.span("unit.span", {"component": "test", "count": 2}):
            pass
        provider.force_flush()

        spans = exporter.get_finished_spans()
        exported = [span for span in spans if span.name == "unit.span"]
        self.assertTrue(exported, [span.name for span in spans])
        self.assertEqual(exported[0].attributes["component"], "test")
        self.assertEqual(exported[0].attributes["count"], 2)
        tracing.shutdown_tracing(provider)


if __name__ == "__main__":
    unittest.main()
