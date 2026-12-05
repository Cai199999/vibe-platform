#!/usr/bin/env python3
"""评测回归对比 CLI。

默认取目录中最新的两份报告：最新为 current，上一份为 baseline。
退化项会阻塞发布（退出码 2），并生成飞轮任务信号；可选直接写入
独立租户的飞轮计划，不污染正式计划。

用法：
    python3 scripts/regression_compare.py \
        --directory reports/g1 --pattern 'stability_*.json'

    # 显式指定两份报告，并把退化任务推给飞轮
    python3 scripts/regression_compare.py \
        --current reports/g1/stability_new.json \
        --baseline reports/g1/stability_old.json \
        --push-flywheel --tenant regression-gate
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ORCHESTRATOR = ROOT / "services" / "orchestrator"
if str(ORCHESTRATOR) not in sys.path:
    sys.path.insert(0, str(ORCHESTRATOR))

from ai_core.evaluation.regression import compare_latest, compare_reports  # noqa: E402


def _read(path: str) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _record_decision(
    *,
    base_url: str,
    tenant: str,
    result: dict,
    source: str,
) -> dict | None:
    body = json.dumps(
        {
            "kind": "regression_block",
            "subject": source,
            "outcome": "DENY",
            "actor": "regression-gate",
            "reason": "评测指标退化，阻塞发布",
            "policy": {
                "baseline": result.get("baseline") or "",
                "current": result.get("current") or "",
            },
            "evidence": [
                f"{item['metric']}: {item['baseline']} -> {item['current']}"
                for item in result.get("regressions") or []
            ],
            "metadata": {"signals": result.get("signals") or []},
        },
        ensure_ascii=False,
    ).encode("utf-8")
    request = urllib.request.Request(
        f"{base_url.rstrip('/')}/api/v1/internal/decisions",
        data=body,
        method="POST",
        headers={"Content-Type": "application/json", "X-Tenant-Id": tenant},
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            data = json.loads(response.read().decode("utf-8"))
            return data.get("decision") or {}
    except (urllib.error.HTTPError, OSError):
        return None


def _push_flywheel(
    *,
    base_url: str,
    tenant: str,
    signals: list[dict],
    source: str,
) -> dict:
    body = json.dumps(
        {"signals": signals, "version": "v1", "source": source},
        ensure_ascii=False,
    ).encode("utf-8")
    request = urllib.request.Request(
        f"{base_url.rstrip('/')}/api/v1/internal/flywheel/loop/plans",
        data=body,
        method="POST",
        headers={"Content-Type": "application/json", "X-Tenant-Id": tenant},
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"推送飞轮失败 HTTP {exc.code}: {detail}") from exc


def main() -> int:
    parser = argparse.ArgumentParser(description="评测回归对比")
    parser.add_argument("--directory", default="reports/g1")
    parser.add_argument("--pattern", default="stability_*.json")
    parser.add_argument("--current", default="")
    parser.add_argument("--baseline", default="")
    parser.add_argument("--output", default="")
    parser.add_argument("--push-flywheel", action="store_true")
    parser.add_argument("--tenant", default="regression-gate")
    parser.add_argument(
        "--base-url",
        default="http://localhost:8100",
    )
    args = parser.parse_args()

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    if args.current and args.baseline:
        result = compare_reports(
            _read(args.current),
            _read(args.baseline),
            current_version=Path(args.current).stem,
            baseline_version=Path(args.baseline).stem,
        )
        result["current"] = args.current
        result["baseline"] = args.baseline
    else:
        result = compare_latest(
            ROOT / args.directory,
            args.pattern,
        )

    output = (
        Path(args.output)
        if args.output
        else (ROOT / "reports" / "regression" / f"regression-{stamp}.json")
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    result["generatedAt"] = stamp
    output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    result["report"] = str(output)

    if result["blocked"]:
        result["decision"] = _record_decision(
            base_url=args.base_url,
            tenant=args.tenant,
            result=result,
            source=f"regression-{stamp}",
        )

    if args.push_flywheel and result.get("signals"):
        pushed = _push_flywheel(
            base_url=args.base_url,
            tenant=args.tenant,
            signals=result["signals"],
            source=f"regression-{stamp}",
        )
        result["flywheel"] = {
            "tenant": args.tenant,
            "planId": (pushed.get("plan") or {}).get("planId"),
            "taskCount": len((pushed.get("plan") or {}).get("tasks") or []),
        }
        output.write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    print(
        json.dumps(
            {
                "status": result["status"],
                "blocked": result["blocked"],
                "regressions": [
                    {
                        "metric": item["metric"],
                        "baseline": item["baseline"],
                        "current": item["current"],
                    }
                    for item in result.get("regressions") or []
                ],
                "signals": len(result.get("signals") or []),
                "decisionId": (result.get("decision") or {}).get("decisionId"),
                "flywheel": result.get("flywheel"),
                "report": result["report"],
            },
            ensure_ascii=False,
        )
    )
    return 2 if result["blocked"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
