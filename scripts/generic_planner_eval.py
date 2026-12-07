#!/usr/bin/env python3
"""通用规划器真实任务评测 CLI。

输出分类准确率、计划校验通过率、关键步骤覆盖率，并可与上一版基线
比较；``genericPlannerCases`` 可直接作为飞轮门禁指标。
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ORCHESTRATOR = ROOT / "services" / "orchestrator"
if str(ORCHESTRATOR) not in sys.path:
    sys.path.insert(0, str(ORCHESTRATOR))

from ai_core.planning.evaluation import (  # noqa: E402
    evaluate_generic_planner,
    load_task_set,
)


def _read_json(path: Path) -> dict | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description="通用规划器真实任务评测")
    parser.add_argument(
        "--tasks",
        default=str(ORCHESTRATOR / "config" / "planner_eval" / "tasks.json"),
    )
    parser.add_argument(
        "--baseline",
        default=str(ROOT / "reports" / "planner" / "baseline.json"),
    )
    parser.add_argument("--output-dir", default=str(ROOT / "reports" / "planner"))
    parser.add_argument("--min-pass-rate", type=float, default=0.8)
    parser.add_argument("--write-baseline", action="store_true")
    args = parser.parse_args()

    task_set = load_task_set(args.tasks)
    baseline = _read_json(Path(args.baseline))
    report = evaluate_generic_planner(task_set, baseline=baseline)
    metrics = report["metrics"]

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    report_path = output_dir / f"generic-planner-{stamp}.json"
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    if args.write_baseline:
        (output_dir / "baseline.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    print(
        json.dumps(
            {
                "metrics": metrics,
                "comparison": report["comparison"]["status"],
                "failed": [
                    item["id"] for item in report["perCase"] if not item["passed"]
                ],
                "report": str(report_path.relative_to(ROOT)),
            },
            ensure_ascii=False,
        )
    )
    return 0 if metrics["passRate"] >= args.min_pass_rate else 1


if __name__ == "__main__":
    raise SystemExit(main())
