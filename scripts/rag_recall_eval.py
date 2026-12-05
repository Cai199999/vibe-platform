#!/usr/bin/env python3
"""RAG 召回评测 CLI：Recall@K / MRR + 基线退化对比。

默认使用本地 Markdown + BM25（零外部依赖、确定性），适合 CI 门禁。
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

from ai_core.adapters.rag.markdown import MarkdownRAGProvider  # noqa: E402
from ai_core.evaluation.rag_recall import evaluate_rag, load_query_set  # noqa: E402


def _read_json(path: Path) -> dict | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--queries",
        default=str(ORCHESTRATOR / "config" / "rag_eval" / "queries.json"),
    )
    parser.add_argument(
        "--knowledge-root",
        default=str(ORCHESTRATOR / "knowledge" / "fullstack"),
    )
    parser.add_argument("--provider", default="markdown", choices=["markdown"])
    parser.add_argument("--top-k", type=int, default=0)
    parser.add_argument("--baseline", default=str(ROOT / "reports" / "rag" / "baseline.json"))
    parser.add_argument("--output-dir", default=str(ROOT / "reports" / "rag"))
    parser.add_argument("--write-baseline", action="store_true")
    args = parser.parse_args()

    query_set = load_query_set(args.queries)
    provider = MarkdownRAGProvider(args.knowledge_root)
    baseline = _read_json(Path(args.baseline))
    report = evaluate_rag(
        provider,
        query_set,
        top_k=args.top_k or int(query_set.get("topK") or 5),
        baseline=baseline,
    )

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    report_path = output_dir / f"rag-recall-{stamp}.json"
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    if args.write_baseline:
        Path(args.baseline).parent.mkdir(parents=True, exist_ok=True)
        Path(args.baseline).write_text(
            json.dumps(
                {
                    "version": report["version"],
                    "metrics": report["metrics"],
                    "perQuery": report["perQuery"],
                    "generatedAt": report["generatedAt"],
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

    summary = {
        "provider": report["provider"],
        "metrics": report["metrics"],
        "comparison": {
            "status": report["comparison"]["status"],
            "regressions": report["comparison"]["regressions"],
        },
        "report": str(report_path.relative_to(ROOT)),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
