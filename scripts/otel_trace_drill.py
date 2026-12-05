#!/usr/bin/env python3
"""OTel 链路演练：BFF → AI Core → 沙盒同一 trace。

通过 BFF 健康检查触发一次真实调用链：
- BFF 入站 server span + 出站 RestClient span；
- traceparent 透传到 Python，FastAPI 生成同 trace 的 server span；
- Python 健康检查调用沙盒 provider，产生 ``sandbox.*`` 子 span。

Collector 替身（``scripts/otel_span_receiver.py``）把 span 落成 JSONL，
本脚本读取新增 span 并校验同一 traceId 覆盖三个环节。
"""

from __future__ import annotations

import argparse
import json
import subprocess
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPAN_PATH = "/app/data/otel/spans.jsonl"


def _http_get(url: str, timeout: float = 5.0) -> str:
    with urllib.request.urlopen(url, timeout=timeout) as response:
        return response.read().decode("utf-8", errors="replace")


def _container_lines(container: str) -> list[dict]:
    result = subprocess.run(
        ["docker", "exec", container, "sh", "-c", f"cat {SPAN_PATH}"],
        capture_output=True,
        text=True,
        timeout=10,
    )
    if result.returncode != 0:
        return []
    records: list[dict] = []
    for line in result.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return records


def main() -> int:
    parser = argparse.ArgumentParser(description="OTel 全链路演练")
    parser.add_argument("--bff-url", default="http://localhost:8080")
    parser.add_argument("--collector-url", default="http://localhost:4318")
    parser.add_argument("--collector-container", default="vibe-otel-collector")
    parser.add_argument("--timeout", type=float, default=20.0)
    args = parser.parse_args()

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    before = _container_lines(args.collector_container)
    marker = len(before)

    status = _http_get(f"{args.bff_url}/api/v1/health?deep=1", timeout=10)
    print(f"[otel-drill] bff health bytes={len(status)}")

    deadline = time.time() + args.timeout
    new_spans: list[dict] = []
    traces: dict[str, list[dict]] = {}
    chain_trace = ""
    chain_spans: list[dict] = []
    # Python 侧 BatchSpanProcessor 会晚于 BFF 几秒导出，必须持续轮询，
    # 不能看到第一批 span 就提前结束。
    while time.time() < deadline:
        new_spans = _container_lines(args.collector_container)[marker:]
        traces = {}
        for span in new_spans:
            traces.setdefault(str(span.get("traceId") or ""), []).append(span)
        for trace_id, spans in traces.items():
            services = {str(span.get("service")) for span in spans}
            names = {str(span.get("name")) for span in spans}
            has_sandbox = any(name.startswith("sandbox.") for name in names)
            if {"java-bff", "python-ai"} <= services and has_sandbox:
                chain_trace = trace_id
                chain_spans = spans
                break
        if chain_trace:
            break
        time.sleep(1)

    report = {
        "generatedAt": stamp,
        "ok": bool(chain_trace),
        "traceId": chain_trace,
        "newSpanCount": len(new_spans),
        "newTraceCount": len(traces),
        "chainSpanCount": len(chain_spans),
        "services": sorted({str(span.get("service")) for span in chain_spans}),
        "spanNames": sorted({str(span.get("name")) for span in chain_spans}),
        "httpStatus": status[:200],
    }
    output = ROOT / "reports" / "otel" / f"otel-trace-{stamp}.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        json.dumps(
            {**report, "report": str(output.relative_to(ROOT))}, ensure_ascii=False
        )
    )
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
