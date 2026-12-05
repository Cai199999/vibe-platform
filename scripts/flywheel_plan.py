#!/usr/bin/env python3
"""根据目标信号生成飞轮改进计划，并可选启动第一轮迭代。

    python scripts/flywheel_plan.py \
        --signals config/flywheel/six_goals_signals.json \
        --tenant default --version v1 --start-iteration 3

计划写入飞轮存储（默认 data/flywheel），同时在 reports/flywheel/plans
留一份可读快照。任务拆分、优先级、依赖与门禁都由飞轮决定，不需要
用户临时挑选任务。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ORCH = ROOT / "services" / "orchestrator"
if str(ORCH) not in sys.path:
    sys.path.insert(0, str(ORCH))

from ai_core.flywheel.loop import FlywheelLoop  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--signals",
        default=str(ROOT / "config" / "flywheel" / "six_goals_signals.json"),
    )
    parser.add_argument("--tenant", default="default")
    parser.add_argument("--version", default="v1")
    parser.add_argument("--source", default="")
    parser.add_argument(
        "--root",
        default=str(ROOT / "services" / "orchestrator" / "data" / "flywheel"),
        help="飞轮数据根目录（与 python-ai 容器共享）",
    )
    parser.add_argument(
        "--out",
        default=str(ROOT / "reports" / "flywheel" / "plans"),
    )
    parser.add_argument(
        "--start-iteration",
        type=int,
        default=0,
        help="大于 0 时启动第一轮迭代，值即本轮最大任务数",
    )
    args = parser.parse_args()

    payload = json.loads(Path(args.signals).read_text(encoding="utf-8"))
    signals = payload.get("signals") if isinstance(payload, dict) else payload
    source = (
        args.source
        or (payload.get("source") if isinstance(payload, dict) else "")
        or args.signals
    )

    loop = FlywheelLoop(args.root or None)
    plan = loop.create_plan(
        args.tenant,
        signals or [],
        version=args.version,
        source=str(source),
    )
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    plan_path = out_dir / f"{plan['planId']}.json"
    plan_path.write_text(
        json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(
        json.dumps(
            {
                "planId": plan["planId"],
                "version": plan["version"],
                "taskCount": plan["summary"]["taskCount"],
                "byGoal": plan["summary"]["byGoal"],
                "byExecutor": plan["summary"]["byExecutor"],
                "topTasks": [
                    {
                        "taskId": item["taskId"],
                        "goalId": item["goalId"],
                        "title": item["title"],
                        "priority": item["priority"],
                        "risk": item["risk"],
                        "executor": item["executor"],
                        "gate": item["gate"],
                    }
                    for item in plan["tasks"][:8]
                ],
                "planPath": str(plan_path),
            },
            ensure_ascii=False,
            indent=2,
        )
    )

    if args.start_iteration > 0:
        iteration = loop.start_iteration(args.tenant, max_tasks=args.start_iteration)
        iteration_path = out_dir / f"{iteration['iterationId']}.json"
        iteration_path.write_text(
            json.dumps(iteration, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(
            json.dumps(
                {
                    "iterationId": iteration["iterationId"],
                    "version": iteration["version"],
                    "status": iteration["status"],
                    "tasks": [
                        {
                            "taskId": task["taskId"],
                            "title": task["title"],
                            "gate": task["gate"],
                        }
                        for task in iteration.get("tasks") or []
                    ],
                    "iterationPath": str(iteration_path),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
