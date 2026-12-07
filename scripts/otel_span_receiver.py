#!/usr/bin/env python3
"""本地 OTLP/HTTP Trace 接收器（Collector 替身）。

接收标准 OTLP/HTTP protobuf（``POST /v1/traces``），把 span 展开成 JSONL，
供本地演练验证 BFF → AI Core → 沙盒链路。生产环境应替换为真正的
OpenTelemetry Collector / Jaeger / Tempo。

运行（python-ai 镜像内已包含 opentelemetry-proto）：
    python /app/scripts/otel_span_receiver.py --port 4318 \
        --output /app/data/otel/spans.jsonl
"""

from __future__ import annotations

import argparse
import gzip
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import (
    ExportTraceServiceRequest,
)

DEFAULT_MAX_BYTES = 64 * 1024 * 1024
DEFAULT_RETENTION_DAYS = 7
DEFAULT_MAX_FILES = 10
DEFAULT_SAMPLING_RATIO = 1.0


def should_keep_trace(trace_id: str, ratio: float) -> bool:
    """按 traceId 做确定性采样：同一 trace 的所有 span 要么全留要么全丢。

    采样在 Collector 侧执行，便于在不重启业务进程的情况下调整比例；
    确定性哈希还保证分批导出的同一 trace 不会被拆成半条链路。
    """
    if ratio >= 1.0:
        return True
    if ratio <= 0.0:
        return False
    raw = str(trace_id or "").strip()
    try:
        value = int(raw[-8:], 16) & 0xFFFFFFFF
    except ValueError:
        value = 0
        for chunk in raw.encode("utf-8"):
            value = (value * 31 + chunk) & 0xFFFFFFFF
    return (value / 0xFFFFFFFF) < ratio


class SpanStore:
    """JSONL span 存储：按 trace 采样、按大小轮转、按天数 / 份数保留。"""

    def __init__(
        self,
        path: str | Path,
        *,
        max_bytes: int = DEFAULT_MAX_BYTES,
        retention_days: float = DEFAULT_RETENTION_DAYS,
        max_files: int = DEFAULT_MAX_FILES,
        sampling_ratio: float = DEFAULT_SAMPLING_RATIO,
    ) -> None:
        self.path = Path(path)
        self.max_bytes = max(0, int(max_bytes))
        self.retention_days = max(0.0, float(retention_days))
        self.max_files = max(0, int(max_files))
        self.sampling_ratio = max(0.0, min(1.0, float(sampling_ratio)))
        self.stats: dict[str, Any] = {
            "requests": 0,
            "spans": 0,
            "droppedSpans": 0,
            "droppedTraces": 0,
            "rotations": 0,
            "prunedFiles": 0,
        }
        self._lock = threading.Lock()
        # 按服务 / 租户+应用聚合，供平台 Admin 检测生成应用运行态。
        self.by_service: dict[str, dict[str, Any]] = {}
        self.by_app: dict[str, dict[str, Any]] = {}
        self.prune()
        self._restore_summary()

    # ------------------------------------------------------------
    # 保留策略
    # ------------------------------------------------------------
    def rotated_files(self) -> list[Path]:
        prefix = self.path.name + "."
        files: list[tuple[int, Path]] = []
        for item in self.path.parent.glob(prefix + "*"):
            suffix = item.name[len(prefix) :]
            if suffix.isdigit():
                files.append((int(suffix), item))
        return [item for _, item in sorted(files)]

    def prune(self, *, now: float | None = None) -> int:
        """删除过期与超额轮转文件；返回删除数量。"""
        removed = 0
        current = time.time() if now is None else now
        files = self.rotated_files()
        if self.retention_days > 0:
            cutoff = current - self.retention_days * 86400
            for item in list(files):
                try:
                    expired = item.stat().st_mtime < cutoff
                except OSError:
                    expired = False
                if expired:
                    try:
                        item.unlink()
                        removed += 1
                    except OSError:
                        pass
                    files.remove(item)
        # max_files 包含当前活动文件；轮转文件最多 max_files - 1 份。
        # 后缀越小越新，超额时删除后缀最大（最老）的文件。
        if self.max_files > 0:
            keep = max(0, self.max_files - 1)
            for item in files[keep:]:
                try:
                    item.unlink()
                    removed += 1
                except OSError:
                    pass
        if removed:
            self.stats["prunedFiles"] = int(self.stats.get("prunedFiles", 0)) + removed
        return removed

    def _rotate(self) -> None:
        if self.max_files == 0:
            return
        # 丢弃最老的一份，其余后缀整体后移。
        oldest = self.path.with_name(f"{self.path.name}.{self.max_files}")
        try:
            oldest.unlink()
        except OSError:
            pass
        for index in range(self.max_files - 1, 0, -1):
            source = self.path.with_name(f"{self.path.name}.{index}")
            if source.exists():
                source.replace(self.path.with_name(f"{self.path.name}.{index + 1}"))
        if self.path.exists():
            self.path.replace(self.path.with_name(f"{self.path.name}.1"))
        # 保留一个空的当前文件：轮转瞬间读取方仍能拿到有效路径。
        self.path.touch(exist_ok=True)
        self.stats["rotations"] = int(self.stats.get("rotations", 0)) + 1
        self.prune()

    def _restore_summary(self) -> None:
        """启动时从 JSONL 回放聚合，避免 Collector 重启后 /summary 归零。"""
        files = [self.path] if self.path.exists() else []
        files.extend(self.rotated_files())
        restored = 0
        for path in files:
            try:
                with path.open("r", encoding="utf-8") as handle:
                    for line in handle:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            record = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        if not isinstance(record, dict):
                            continue
                        self._aggregate(record)
                        restored += 1
                        if restored >= 200_000:
                            break
            except OSError:
                continue
            if restored >= 200_000:
                break

    # ------------------------------------------------------------
    # 聚合（供平台 Admin 查询）
    # ------------------------------------------------------------
    def _aggregate(self, record: dict[str, Any]) -> None:
        resource = record.get("resource") or {}
        service = str(
            record.get("service") or resource.get("service.name") or "unknown"
        )
        tenant = str(resource.get("tenant.id") or "unknown")
        app_id = str(resource.get("app.id") or service)
        app_name = str(resource.get("app.name") or app_id)
        try:
            duration_ms = max(
                0.0,
                (int(record.get("endTimeUnixNano") or 0)
                 - int(record.get("startTimeUnixNano") or 0))
                / 1_000_000,
            )
        except (TypeError, ValueError):
            duration_ms = 0.0
        error = int((record.get("status") or {}).get("code") or 0) == 2
        for table, key in (
            (self.by_service, service),
            (self.by_app, f"{tenant}|{app_id}"),
        ):
            group = table.setdefault(
                key,
                {
                    "service": service,
                    "tenantId": tenant,
                    "appId": app_id,
                    "appName": app_name,
                    "spans": 0,
                    "errors": 0,
                    "totalDurationMs": 0.0,
                    "maxDurationMs": 0.0,
                    "lastTraceId": "",
                    "lastSpanName": "",
                },
            )
            group["spans"] += 1
            group["errors"] += int(error)
            group["totalDurationMs"] += duration_ms
            group["maxDurationMs"] = max(group["maxDurationMs"], duration_ms)
            group["lastTraceId"] = str(record.get("traceId") or "")
            group["lastSpanName"] = str(record.get("name") or "")
        # 组数量有界，避免恶意 service 名无限增长。
        for table in (self.by_service, self.by_app):
            while len(table) > 200:
                table.pop(next(iter(table)))

    def summary(self) -> dict[str, Any]:
        with self._lock:
            services = {
                key: {
                    **value,
                    "avgDurationMs": round(
                        value["totalDurationMs"] / max(1, value["spans"]), 2
                    ),
                    "errorRate": round(
                        value["errors"] / max(1, value["spans"]), 4
                    ),
                }
                for key, value in self.by_service.items()
            }
            apps = {
                key: {
                    **value,
                    "avgDurationMs": round(
                        value["totalDurationMs"] / max(1, value["spans"]), 2
                    ),
                    "errorRate": round(
                        value["errors"] / max(1, value["spans"]), 4
                    ),
                }
                for key, value in self.by_app.items()
            }
        return {"services": services, "apps": apps}

    # ------------------------------------------------------------
    # 写入
    # ------------------------------------------------------------
    def write(self, records: list[dict[str, Any]]) -> tuple[int, int]:
        """写入一批 span；返回 (写入数, 采样丢弃数)。"""
        kept: list[dict[str, Any]] = []
        dropped_traces: set[str] = set()
        for record in records:
            trace_id = str(record.get("traceId") or "")
            if should_keep_trace(trace_id, self.sampling_ratio):
                kept.append(record)
            else:
                dropped_traces.add(trace_id)
        dropped = len(records) - len(kept)
        with self._lock:
            self.stats["requests"] = int(self.stats.get("requests", 0)) + 1
            self.stats["spans"] = int(self.stats.get("spans", 0)) + len(kept)
            self.stats["droppedSpans"] = (
                int(self.stats.get("droppedSpans", 0)) + dropped
            )
            self.stats["droppedTraces"] = int(self.stats.get("droppedTraces", 0)) + len(
                dropped_traces
            )
            for record in kept:
                self._aggregate(record)
            if not kept:
                return 0, dropped
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as handle:
                for record in kept:
                    handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            if self.max_bytes > 0:
                try:
                    size = self.path.stat().st_size
                except OSError:
                    size = 0
                if size >= self.max_bytes:
                    self._rotate()
        return len(kept), dropped


def _any_value(value: Any) -> Any:
    kind = value.WhichOneof("value")
    if kind == "string_value":
        return value.string_value
    if kind == "bool_value":
        return value.bool_value
    if kind == "int_value":
        return value.int_value
    if kind == "double_value":
        return value.double_value
    if kind == "array_value":
        return [_any_value(item) for item in value.array_value.values]
    if kind == "kvlist_value":
        return {item.key: _any_value(item.value) for item in value.kvlist_value.values}
    return None


def _attributes(items: Any) -> dict[str, Any]:
    return {item.key: _any_value(item.value) for item in items}


def _span_record(span: Any, resource: dict[str, Any]) -> dict[str, Any]:
    return {
        "service": resource.get("service.name", ""),
        "resource": resource,
        "scope": "",
        "traceId": span.trace_id.hex(),
        "spanId": span.span_id.hex(),
        "parentSpanId": span.parent_span_id.hex(),
        "name": span.name,
        "kind": int(span.kind),
        "startTimeUnixNano": int(span.start_time_unix_nano),
        "endTimeUnixNano": int(span.end_time_unix_nano),
        "attributes": _attributes(span.attributes),
        "status": {"code": int(span.status.code), "message": span.status.message},
        "events": [
            {
                "name": event.name,
                "timeUnixNano": int(event.time_unix_nano),
                "attributes": _attributes(event.attributes),
            }
            for event in span.events
        ],
    }


def _decode(payload: bytes) -> list[dict[str, Any]]:
    request = ExportTraceServiceRequest()
    request.ParseFromString(payload)
    records: list[dict[str, Any]] = []
    for resource_spans in request.resource_spans:
        resource = _attributes(resource_spans.resource.attributes)
        for scope_spans in resource_spans.scope_spans:
            for span in scope_spans.spans:
                record = _span_record(span, resource)
                record["scope"] = scope_spans.scope.name
                records.append(record)
    return records


class Handler(BaseHTTPRequestHandler):
    store: SpanStore

    def do_POST(self) -> None:  # noqa: N802 - http.server 约定
        if not self.path.startswith("/v1/traces"):
            self.send_error(404)
            return
        length_header = self.headers.get("Content-Length")
        transfer_encoding = str(self.headers.get("Transfer-Encoding") or "").lower()
        if length_header is not None:
            payload = self.rfile.read(int(length_header or 0))
        elif "chunked" in transfer_encoding:
            chunks: list[bytes] = []
            while True:
                size_line = self.rfile.readline().strip()
                size = int(size_line.split(b";")[0] or b"0", 16)
                if size == 0:
                    self.rfile.readline()
                    break
                chunks.append(self.rfile.read(size))
                self.rfile.read(2)
            payload = b"".join(chunks)
        else:
            payload = b""
        if self.headers.get("Content-Encoding") == "gzip":
            payload = gzip.decompress(payload)
        try:
            records = _decode(payload)
        except Exception as exc:  # noqa: BLE001 - 返回 OTLP 错误但不崩溃
            print(
                f"[otel-receiver] decode failed bytes={len(payload)} "
                f"contentType={self.headers.get('Content-Type')} error={exc}",
                flush=True,
            )
            self.send_response(400)
            self.end_headers()
            self.wfile.write(str(exc).encode("utf-8"))
            return
        kept, dropped = self.store.write(records)
        print(
            f"[otel-receiver] received {len(records)} spans kept={kept} "
            f"dropped={dropped} bytes={len(payload)} "
            f"total={self.store.stats['spans']} -> {self.store.path}",
            flush=True,
        )
        self.send_response(200)
        self.send_header("Content-Type", "application/x-protobuf")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        if self.path.startswith("/summary"):
            body = json.dumps(self.store.summary(), ensure_ascii=False).encode(
                "utf-8"
            )
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        body = json.dumps(
            {
                **self.store.stats,
                "retentionDays": self.store.retention_days,
                "maxBytes": self.store.max_bytes,
                "maxFiles": self.store.max_files,
                "samplingRatio": self.store.sampling_ratio,
                "rotatedFiles": [item.name for item in self.store.rotated_files()],
            },
            ensure_ascii=False,
        ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return


def main() -> None:
    parser = argparse.ArgumentParser(description="OTLP/HTTP trace receiver")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=4318)
    parser.add_argument("--output", default="data/otel/spans.jsonl")
    parser.add_argument(
        "--max-bytes", type=int, default=DEFAULT_MAX_BYTES, help="0 关闭按大小轮转"
    )
    parser.add_argument(
        "--retention-days",
        type=float,
        default=DEFAULT_RETENTION_DAYS,
        help="轮转文件保留天数；0 关闭按时间清理",
    )
    parser.add_argument(
        "--max-files",
        type=int,
        default=DEFAULT_MAX_FILES,
        help="保留的 span 文件总数（含当前文件）；0 关闭",
    )
    parser.add_argument(
        "--sampling-ratio",
        type=float,
        default=DEFAULT_SAMPLING_RATIO,
        help="按 traceId 确定性采样比例 [0,1]",
    )
    args = parser.parse_args()

    Handler.store = SpanStore(
        args.output,
        max_bytes=args.max_bytes,
        retention_days=args.retention_days,
        max_files=args.max_files,
        sampling_ratio=args.sampling_ratio,
    )
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(
        f"[otel-receiver] listening on {args.host}:{args.port} -> {Handler.store.path} "
        f"(maxBytes={Handler.store.max_bytes} retentionDays="
        f"{Handler.store.retention_days} maxFiles={Handler.store.max_files} "
        f"sampling={Handler.store.sampling_ratio})",
        flush=True,
    )
    server.serve_forever()


if __name__ == "__main__":
    main()
