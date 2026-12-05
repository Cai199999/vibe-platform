"""RAG 召回评测：固定 query 集输出 Recall@K / MRR，并与基线对比。

评测集由 ``expected.docId`` + ``expected.section`` 组成；检索结果中第一个
同时命中两者（section 以前缀匹配，兼容“父 / 子”标题路径）的排名记为命中。
只依赖 ``RAGProvider`` 接口，不绑定 Markdown / Chroma / Hybrid 实现。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ai_core.flywheel.models import utc_now
from ai_core.ports.rag import RAGProvider

_MIN_REGRESSION_TOLERANCE = 0.01
_MRR_REGRESSION_TOLERANCE = 0.05


class RagEvalError(Exception):
    """评测集 / 基线文件不合法。"""


def load_query_set(path: str | Path) -> dict[str, Any]:
    """读取并校验固定评测集。"""
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    queries = payload.get("queries")
    if not isinstance(queries, list) or not queries:
        raise RagEvalError("评测集 queries 不能为空")
    seen: set[str] = set()
    for index, item in enumerate(queries, start=1):
        if not isinstance(item, dict):
            raise RagEvalError(f"第 {index} 条 query 不是对象")
        query_id = str(item.get("id") or "").strip()
        query = str(item.get("query") or "").strip()
        expected = item.get("expected")
        if not query_id or not query:
            raise RagEvalError(f"第 {index} 条 query 缺少 id / query")
        if query_id in seen:
            raise RagEvalError(f"query id 重复：{query_id}")
        seen.add(query_id)
        if not isinstance(expected, dict) or not str(expected.get("docId") or ""):
            raise RagEvalError(f"{query_id} 缺少 expected.docId")
        if not str(expected.get("section") or ""):
            raise RagEvalError(f"{query_id} 缺少 expected.section")
    payload.setdefault("topK", 5)
    return payload


def _matches(chunk: Any, expected: dict[str, Any]) -> bool:
    if str(getattr(chunk, "doc_id", "")) != str(expected["docId"]):
        return False
    section = str(getattr(chunk, "section", ""))
    expected_section = str(expected["section"])
    # section 是标题路径（"文档标题 / 1. 章节"）；按路径分段精确匹配，
    # 避免 "4. 订单" 误命中 "4. 订单明细"。
    return expected_section in {part.strip() for part in section.split(" / ")}


def evaluate_rag(
    provider: RAGProvider,
    query_set: dict[str, Any],
    *,
    top_k: int | None = None,
    baseline: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """执行召回评测并返回可落盘的报告数据。"""
    k = max(1, int(top_k or query_set.get("topK") or 5))
    per_query: list[dict[str, Any]] = []
    hits = 0
    reciprocal_sum = 0.0
    for item in query_set["queries"]:
        expected = item["expected"]
        chunks = provider.retrieve(str(item["query"]), top_k=k)
        rank: int | None = None
        for position, chunk in enumerate(chunks, start=1):
            if _matches(chunk, expected):
                rank = position
                break
        if rank is not None:
            hits += 1
            reciprocal_sum += 1.0 / rank
        per_query.append(
            {
                "id": item["id"],
                "query": item["query"],
                "expected": {
                    "docId": expected["docId"],
                    "section": expected["section"],
                },
                "rank": rank,
                "hit": rank is not None,
                "topK": [
                    {
                        "docId": getattr(chunk, "doc_id", ""),
                        "section": getattr(chunk, "section", ""),
                        "score": round(float(getattr(chunk, "score", 0.0)), 4),
                    }
                    for chunk in chunks[:k]
                ],
            }
        )

    total = len(per_query)
    metrics = {
        "queryCount": total,
        "hits": hits,
        "recallAtK": round(hits / total, 4) if total else 0.0,
        "mrr": round(reciprocal_sum / total, 4) if total else 0.0,
        "topK": k,
    }
    comparison = _compare_with_baseline(metrics, per_query, baseline)
    return {
        "version": query_set.get("version") or "rag-eval",
        "provider": getattr(provider, "name", type(provider).__name__),
        "generatedAt": utc_now(),
        "metrics": metrics,
        "comparison": comparison,
        "perQuery": per_query,
    }


def _compare_with_baseline(
    metrics: dict[str, Any],
    per_query: list[dict[str, Any]],
    baseline: dict[str, Any] | None,
) -> dict[str, Any]:
    if not baseline:
        return {
            "status": "NO_BASELINE",
            "regressions": [],
            "notes": ["没有历史基线，本次结果可作为后续对比基线"],
        }

    base_metrics = baseline.get("metrics") or {}
    base_ranks = {
        str(item.get("id")): item.get("rank")
        for item in baseline.get("perQuery") or []
        if isinstance(item, dict)
    }
    regressions: list[dict[str, Any]] = []
    for item in per_query:
        previous = base_ranks.get(str(item["id"]))
        current = item.get("rank")
        if previous is not None and current is None:
            regressions.append(
                {"id": item["id"], "reason": "hit_lost", "previousRank": previous}
            )
        elif (
            isinstance(previous, int)
            and isinstance(current, int)
            and current > previous
        ):
            regressions.append(
                {
                    "id": item["id"],
                    "reason": "rank_dropped",
                    "previousRank": previous,
                    "currentRank": current,
                }
            )

    base_recall = float(base_metrics.get("recallAtK") or 0.0)
    base_mrr = float(base_metrics.get("mrr") or 0.0)
    if metrics["recallAtK"] + _MIN_REGRESSION_TOLERANCE < base_recall:
        regressions.append(
            {
                "id": "*",
                "reason": "recall_dropped",
                "previous": base_recall,
                "current": metrics["recallAtK"],
            }
        )
    if metrics["mrr"] + _MRR_REGRESSION_TOLERANCE < base_mrr:
        regressions.append(
            {
                "id": "*",
                "reason": "mrr_dropped",
                "previous": base_mrr,
                "current": metrics["mrr"],
            }
        )

    if regressions:
        status = "REGRESSED"
    elif metrics["recallAtK"] > base_recall:
        status = "IMPROVED"
    else:
        status = "OK"
    return {
        "status": status,
        "baselineVersion": baseline.get("version") or "",
        "baselineMetrics": base_metrics,
        "regressions": regressions,
        "notes": [],
    }


__all__ = ["RagEvalError", "evaluate_rag", "load_query_set"]
