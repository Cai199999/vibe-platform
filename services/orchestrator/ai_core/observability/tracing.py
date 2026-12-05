"""OpenTelemetry 链路追踪。

覆盖三段链路：
- FastAPI 入站请求（自动提取 BFF 透传的 ``traceparent``）；
- httpx 出站调用（自动注入 ``traceparent``）；
- 沙盒 Docker 生命周期关键方法（手动 span，带 sandboxId / 操作名）。

OTLP/HTTP 导出由 ``OTEL_ENABLED=true`` 打开；未安装或未启用时全部降级为
no-op，不影响业务与单测。
"""

from __future__ import annotations

import functools
import logging
from contextlib import contextmanager
from typing import Any, Iterator

logger = logging.getLogger(__name__)

_TRACER: Any = None
_ENABLED = False

_SANDBOX_METHODS = (
    "create",
    "create_imported",
    "apply_patch",
    "verify",
    "git_commit",
    "begin_draft",
    "promote_draft",
    "destroy",
    "docker_version",
)


def configure_tracing(app: Any, settings: Any, exporter: Any = None) -> Any:
    """初始化 TracerProvider 并自动埋点；返回 provider（未启用时 None）。

    ``exporter`` 仅用于测试注入（例如 InMemorySpanExporter）；默认走 OTLP。
    """
    global _TRACER, _ENABLED
    if not bool(getattr(settings, "otel_enabled", False)):
        return None
    try:
        from opentelemetry import trace
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
            OTLPSpanExporter,
        )
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
        from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
        from opentelemetry.sdk.trace.sampling import ParentBased, TraceIdRatioBased
    except ImportError as exc:  # pragma: no cover - 依赖缺失时降级
        logger.warning("OpenTelemetry 未安装，跳过链路追踪：%s", exc)
        return None

    ratio = min(1.0, max(0.0, float(getattr(settings, "otel_sampling_ratio", 1.0))))
    provider = TracerProvider(
        resource=Resource.create(
            {
                "service.name": settings.service_name,
                "service.version": settings.service_version,
                "deployment.environment": settings.app_env,
            }
        ),
        sampler=ParentBased(TraceIdRatioBased(ratio)),
    )
    endpoint = str(getattr(settings, "otel_exporter_otlp_endpoint", "") or "")
    span_exporter = exporter or OTLPSpanExporter(
        endpoint=endpoint or None,
        timeout=3,
    )
    provider.add_span_processor(BatchSpanProcessor(span_exporter))
    trace.set_tracer_provider(provider)
    FastAPIInstrumentor.instrument_app(app, tracer_provider=provider)
    HTTPXClientInstrumentor().instrument(tracer_provider=provider)
    _TRACER = trace.get_tracer("vibe-platform-ai-core")
    _ENABLED = True
    instrument_sandbox_methods()
    logger.info(
        "OTel tracing enabled service=%s endpoint=%s sampling=%.2f",
        settings.service_name,
        endpoint or "env",
        ratio,
    )
    return provider


def shutdown_tracing(provider: Any) -> None:
    if provider is None:
        return
    try:
        provider.shutdown()
    except Exception:  # noqa: BLE001 - 退出阶段尽力刷盘
        logger.warning("OTel provider shutdown failed", exc_info=True)


@contextmanager
def span(name: str, attributes: dict[str, Any] | None = None) -> Iterator[Any]:
    """创建子 span；未启用时返回 None，调用方无需分支。"""
    if not _ENABLED or _TRACER is None:
        yield None
        return
    with _TRACER.start_as_current_span(
        name, attributes=_clean_attributes(attributes)
    ) as current:
        yield current


def _clean_attributes(attributes: dict[str, Any] | None) -> dict[str, Any]:
    if not attributes:
        return {}
    cleaned: dict[str, Any] = {}
    for key, value in attributes.items():
        if isinstance(value, (str, bool, int, float)):
            cleaned[str(key)] = value
        elif value is not None:
            cleaned[str(key)] = str(value)[:256]
    return cleaned


def instrument_sandbox_methods() -> None:
    """给沙盒关键方法包一层 span；重复调用保持幂等。"""
    if not _ENABLED:
        return
    try:
        from opentelemetry.trace import Status, StatusCode

        from ai_core.adapters.sandbox.local_docker import LocalDockerSandbox
    except ImportError as exc:  # pragma: no cover
        logger.warning("沙盒链路追踪未启用：%s", exc)
        return

    for name in _SANDBOX_METHODS:
        method = getattr(LocalDockerSandbox, name, None)
        if method is None or getattr(method, "__vibe_otel__", False):
            continue

        def wrapper(
            self: Any,
            *args: Any,
            _name: str = name,
            _method: Any = method,
            **kwargs: Any,
        ) -> Any:
            sandbox_id = ""
            if args:
                sandbox_id = str(args[0])
            elif "sandbox_id" in kwargs:
                sandbox_id = str(kwargs.get("sandbox_id") or "")
            with span(
                f"sandbox.{_name}",
                {"sandbox.operation": _name, "sandbox.id": sandbox_id[:64]},
            ) as current:
                try:
                    return _method(self, *args, **kwargs)
                except Exception as exc:
                    if current is not None:
                        current.record_exception(exc)
                        current.set_status(Status(StatusCode.ERROR, str(exc)[:200]))
                    raise

        wrapped = functools.wraps(method)(wrapper)
        wrapped.__vibe_otel__ = True  # type: ignore[attr-defined]
        setattr(LocalDockerSandbox, name, wrapped)
