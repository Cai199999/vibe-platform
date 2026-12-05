#!/usr/bin/env python3
"""从 G1 / 评测 Run 抽样产物，生成接受率复核样本与报告。

默认只生成样本（decision=PENDING）；``--auto-review`` 会写入自动验收结论，
并在报告中明确标注 ``reviewerType=automated``，不会冒充人工接受率。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ORCHESTRATOR = ROOT / "services" / "orchestrator"
if str(ORCHESTRATOR) not in sys.path:
    sys.path.insert(0, str(ORCHESTRATOR))

from ai_core.evaluation.acceptance import (  # noqa: E402
    auto_review,
    build_acceptance_sample,
    render_markdown,
)


def _latest_run() -> Path:
    runs = sorted((ROOT / "reports" / "g1" / "runs").glob("*/summary.json"))
    if not runs:
        raise SystemExit("没有找到 G1 运行报告")
    return runs[-1].parent


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-dir", default="")
    parser.add_argument("--sample", type=int, default=5)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--auto-review", action="store_true")
    parser.add_argument("--reviewer", default="auto-eval")
    parser.add_argument("--sample-out", default="")
    parser.add_argument("--report", default="")
    args = parser.parse_args()

    run_dir = Path(args.run_dir) if args.run_dir else _latest_run()
    sample = build_acceptance_sample(
        run_dir, sample_size=args.sample, seed=args.seed
    )
    if args.auto_review:
        auto_review(sample, reviewer=args.reviewer)

    sample_path = (
        Path(args.sample_out)
        if args.sample_out
        else run_dir / "acceptance-sample.json"
    )
    report_path = (
        Path(args.report) if args.report else run_dir / "acceptance-report.md"
    )
    sample_path.write_text(
        json.dumps(sample, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    report_path.write_text(render_markdown(sample), encoding="utf-8")

    summary = {
        "runId": sample["runId"],
        "summary": sample["summary"],
        "sample": str(sample_path),
        "report": str(report_path),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
