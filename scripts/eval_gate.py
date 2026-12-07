#!/usr/bin/env python3
"""评测发布门禁：聚合 RAG / 规划器 / G1 稳定性的回归结果。

- 读取各评测的最新报告与基线；
- 任一来源退化则退出码 2（CI 直接阻塞）；
- 退化项生成飞轮任务信号，可选写入独立租户的飞轮计划（不污染正式计划）；
- 同时写统一决策台账（kind=regression_block）。

用法：
    python3 scripts/eval_gate.py
    python3 scripts/eval_gate.py --push-flywheel --tenant regression-gate
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
ORCHESTRATOR = ROOT / "services" / "orchestrator"
if str(ORCHESTRATOR) not in sys.path:
    sys.path.insert(0, str(ORCHESTRATOR))

from ai_core.evaluation.regression import compare_latest  # noqa: E402


def _read(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _latest(directory: Path, pattern: str) -> Path | None:
    if not directory.exists():
        return None
    items = [item for item in directory.glob(pattern) if item.is_file()]
    if not items:
        return None
    items.sort(key=lambda item: item.stat().st_mtime, reverse=True)
    return items[0]


def _benchmark_check(
    name: str,
    *,
    report_dir: Path,
    report_pattern: str,
    baseline_path: Path,
) -> dict[str, Any]:
    report_path = _latest(report_dir, report_pattern)
    if report_path is None:
        return {"name": name, "status": "NO_REPORT", "blocked": False, "regressions": []}
    report = _read(report_path)
    comparison = report.get("comparison") or {}
    status = str(comparison.get("status") or "UNKNOWN")
    regressions = list(comparison.get("regressions") or [])
    metrics = report.get("metrics") or {}
    baseline_metrics = (
        _read(baseline_path).get("metrics") if baseline_path.is_file() else {}
    )
    return {
        "name": name,
        "status": status,
        "blocked": status == "REGRESSED",
        "regressions": regressions,
        "report": str(report_path),
        "baseline": str(baseline_path) if baseline_path.is_file() else "",
        "metrics": metrics,
        "baselineMetrics": baseline_metrics,
    }


def _stability_check(directory: Path, pattern: str) -> dict[str, Any]:
    result = compare_latest(directory, pattern)
    status = str(result.get("status") or "UNKNOWN")
    return {
        "name": "g1-stability",
        "status": status,
        "blocked": bool(result.get("blocked")),
        "regressions": list(result.get("regressions") or []),
        "signals": list(result.get("signals") or []),
        "current": result.get("current") or "",
        "baseline": result.get("baseline") or "",
    }


def _signals(checks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    signals: list[dict[str, Any]] = []
    for check in checks:
        if not check.get("blocked"):
            continue
        if check.get("signals"):
            signals.extend(check["signals"])
            continue
        gaps = [
            f"{item.get('metric') or item.get('reason')}: "
            f"{item.get('baseline', item.get('previous'))} -> "
            f"{item.get('current', item.get('previousRank'))}"
            for item in check.get("regressions") or []
        ]
        signals.append(
            {
                "goalId": "G5",
                "title": f"修复评测回归：{check['name']}",
                "score": 70,
                "target": 92,
                "gaps": gaps or ["评测对比报告判定退化"],
                "evidence": check.get("report") or check.get("current") or "",
            }
        )
    return signals


def _post(path: str, body: dict[str, Any], tenant: str) -> dict[str, Any]:
    request = urllib.request.Request(
        path,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json", "X-Tenant-Id": tenant},
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.loads(response.read().decode("utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description="评测发布门禁")
    parser.add_argument("--rag-dir", default=str(ROOT / "reports" / "rag"))
    parser.add_argument("--planner-dir", default=str(ROOT / "reports" / "planner"))
    parser.add_argument("--stability-dir", default=str(ROOT / "reports" / "g1"))
    parser.add_argument(
        "--output",
        default=str(ROOT / "reports" / "regression" / "eval-gate-latest.json"),
    )
    parser.add_argument("--push-flywheel", action="store_true")
    parser.add_argument("--tenant", default="regression-gate")
    parser.add_argument("--base-url", default="http://localhost:8100")
    args = parser.parse_args()

    checks = [
        _benchmark_check(
            "rag-recall",
            report_dir=Path(args.rag_dir),
            report_pattern="rag-recall-*.json",
            baseline_path=Path(args.rag_dir) / "baseline.json",
        ),
        _benchmark_check(
            "generic-planner",
            report_dir=Path(args.planner_dir),
            report_pattern="generic-planner-*.json",
            baseline_path=Path(args.planner_dir) / "baseline.json",
        ),
        _stability_check(Path(args.stability_dir), "stability_*.json"),
    ]
    signals = _signals(checks)
    blocked = any(check["blocked"] for check in checks)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    result: dict[str, Any] = {
        "generatedAt": stamp,
        "blocked": blocked,
        "status": "REGRESSED" if blocked else "OK",
        "checks": checks,
        "signals": signals,
        "push": None,
        "decision": None,
    }

    if blocked:
        try:
            decision = _post(
                f"{args.base_url.rstrip('/')}/api/v1/internal/decisions",
                {
                    "kind": "regression_block",
                    "subject": f"eval-gate-{stamp}",
                    "outcome": "DENY",
                    "actor": "eval-gate",
                    "reason": "评测指标退化，阻塞发布",
                    "evidence": [
                        f"{check['name']}:{check['status']}"
                        for check in checks
                        if check["blocked"]
                    ],
                    "metadata": {"signals": signals},
                },
                args.tenant,
            )
            result["decision"] = decision.get("decision") or {}
        except (urllib.error.HTTPError, OSError) as exc:
            result["decisionError"] = str(exc)

        if args.push_flywheel and signals:
            try:
                pushed = _post(
                    f"{args.base_url.rstrip('/')}/api/v1/internal/flywheel/loop/plans",
                    {"signals": signals, "version": "v1", "source": f"eval-gate-{stamp}"},
                    args.tenant,
                )
                result["push"] = {
                    "tenant": args.tenant,
                    "planId": (pushed.get("plan") or {}).get("planId"),
                    "taskCount": len((pushed.get("plan") or {}).get("tasks") or []),
                }
            except (urllib.error.HTTPError, OSError) as exc:
                result["pushError"] = str(exc)

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    try:
        display_path = str(output.resolve().relative_to(ROOT))
    except ValueError:
        display_path = str(output)
    print(
        json.dumps(
            {
                "status": result["status"],
                "blocked": blocked,
                "checks": [
                    {"name": check["name"], "status": check["status"]}
                    for check in checks
                ],
                "signals": len(signals),
                "decisionId": (result.get("decision") or {}).get("decisionId"),
                "flywheel": result.get("push"),
                "report": display_path,
            },
            ensure_ascii=False,
        )
    )
    return 2 if blocked else 0


if __name__ == "__main__":
    raise SystemExit(main())
