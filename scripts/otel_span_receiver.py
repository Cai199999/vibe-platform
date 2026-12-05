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
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import (
    ExportTraceServiceRequest,
)

_LOCK = threading.Lock()
_COUNT = {"requests": 0, "spans": 0}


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
    output: Path

    def do_POST(self) -> None:  # noqa: N802 - http.server 约定
        if not self.path.startswith("/v1/traces"):
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length") or 0)
        payload = self.rfile.read(length)
        if self.headers.get("Content-Encoding") == "gzip":
            payload = gzip.decompress(payload)
        try:
            records = _decode(payload)
        except Exception as exc:  # noqa: BLE001 - 返回 OTLP 错误但不崩溃
            self.send_response(400)
            self.end_headers()
            self.wfile.write(str(exc).encode("utf-8"))
            return
        with _LOCK:
            self.output.parent.mkdir(parents=True, exist_ok=True)
            with self.output.open("a", encoding="utf-8") as handle:
                for record in records:
                    handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            _COUNT["requests"] += 1
            _COUNT["spans"] += len(records)
        print(
            f"[otel-receiver] received {len(records)} spans "
            f"total={_COUNT['spans']} -> {self.output}",
            flush=True,
        )
        self.send_response(200)
        self.send_header("Content-Type", "application/x-protobuf")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        body = json.dumps(_COUNT).encode("utf-8")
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
    args = parser.parse_args()

    Handler.output = Path(args.output)
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(
        f"[otel-receiver] listening on {args.host}:{args.port} -> {Handler.output}",
        flush=True,
    )
    server.serve_forever()


if __name__ == "__main__":
    main()
