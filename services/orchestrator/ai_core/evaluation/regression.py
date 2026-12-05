"""评测回归对比。

把不同评测报告里的关键指标归一化后与上一版本比较：
- higher 类指标（成功率、召回率、MRR）低于基线超过容差即退化；
- lower 类指标（P50/P95、成本）高于基线超过容差即退化；
- 任一退化项都会阻塞发布，并生成可直接交给飞轮规划器的任务信号。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable


@dataclass(frozen=True)
class MetricRule:
    """单个指标的对比规则。"""

    name: str
    path: tuple[str, ...]
    direction: str  # higher | lower
    tolerance: float
    mode: str = "absolute"  # absolute | relative
    goal: str = "G1"
    title: str = ""

    def value(self, report: dict[str, Any]) -> float | None:
        current: Any = report
        for key in self.path:
            if not isinstance(current, dict) or key not in current:
                return None
            current = current[key]
        if isinstance(current, bool) or not isinstance(current, (int, float)):
            return None
        return float(current)


DEFAULT_RULES: tuple[MetricRule, ...] = (
    MetricRule(
        "successRate",
        ("successRate",),
        "higher",
        0.02,
        goal="G1",
        title="任务成功率下降",
    ),
    MetricRule(
        "autoAcceptRate",
        ("autoAcceptRate",),
        "higher",
        0.05,
        goal="G1",
        title="自动验收率下降",
    ),
    MetricRule(
        "p50DurationMs",
        ("p50DurationMs",),
        "lower",
        0.15,
        mode="relative",
        goal="G1",
        title="P50 耗时上升",
    ),
    MetricRule(
        "p95DurationMs",
        ("p95DurationMs",),
        "lower",
        0.15,
        mode="relative",
        goal="G1",
        title="P95 耗时上升",
    ),
    MetricRule(
        "costTotal",
        ("costTotal",),
        "lower",
        0.15,
        mode="relative",
        goal="G3",
        title="评测成本上升",
    ),
    MetricRule(
        "recallAtK",
        ("metrics", "recallAtK"),
        "higher",
        0.02,
        goal="G4",
        title="RAG 召回率下降",
    ),
    MetricRule(
        "mrr",
        ("metrics", "mrr"),
        "higher",
        0.02,
        goal="G4",
        title="RAG MRR 下降",
    ),
)


def _is_regressed(rule: MetricRule, baseline: float, current: float) -> bool:
    if rule.direction == "higher":
        allowed = baseline - (
            abs(baseline) * rule.tolerance
            if rule.mode == "relative"
            else rule.tolerance
        )
        return current < allowed
    allowed = baseline + (
        abs(baseline) * rule.tolerance if rule.mode == "relative" else rule.tolerance
    )
    return current > allowed


def compare_reports(
    current: dict[str, Any],
    baseline: dict[str, Any],
    *,
    rules: Iterable[MetricRule] | None = None,
    current_version: str = "",
    baseline_version: str = "",
) -> dict[str, Any]:
    """比较两份报告，返回指标差异、退化项与待生成任务。"""
    metrics: list[dict[str, Any]] = []
    regressions: list[dict[str, Any]] = []
    for rule in rules or DEFAULT_RULES:
        base_value = rule.value(baseline)
        current_value = rule.value(current)
        if base_value is None or current_value is None:
            continue
        regressed = _is_regressed(rule, base_value, current_value)
        item = {
            "metric": rule.name,
            "goal": rule.goal,
            "title": rule.title or rule.name,
            "baseline": round(base_value, 6),
            "current": round(current_value, 6),
            "delta": round(current_value - base_value, 6),
            "direction": rule.direction,
            "tolerance": rule.tolerance,
            "mode": rule.mode,
            "regressed": regressed,
        }
        metrics.append(item)
        if regressed:
            regressions.append(item)

    tasks = _build_tasks(regressions)
    return {
        "blocked": bool(regressions),
        "status": "REGRESSED" if regressions else "OK",
        "baselineVersion": baseline_version or str(baseline.get("version") or ""),
        "currentVersion": current_version or str(current.get("version") or ""),
        "metrics": metrics,
        "regressions": regressions,
        "signals": tasks,
    }


def _build_tasks(regressions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for item in regressions:
        grouped.setdefault(str(item["goal"]), []).append(item)
    signals: list[dict[str, Any]] = []
    for goal, items in grouped.items():
        gaps = [
            (
                f"{item['title']}：{item['baseline']} → {item['current']}"
                f"（容差 {item['tolerance']}）"
            )
            for item in items
        ]
        signals.append(
            {
                "goalId": goal,
                "title": "修复评测回归：" + "、".join(item["title"] for item in items),
                "score": 70,
                "target": 90,
                "gaps": gaps,
                "evidence": "自动回归对比：退化项阻塞发布",
            }
        )
    return signals


def latest_reports(
    directory: str | Path,
    pattern: str,
    *,
    exclude: str | Path | None = None,
    limit: int = 2,
) -> list[Path]:
    """按修改时间取最新的报告；返回 newest-first。"""
    root = Path(directory)
    if not root.exists():
        return []
    excluded = Path(exclude).resolve() if exclude else None
    items = [
        path
        for path in root.glob(pattern)
        if path.is_file() and (excluded is None or path.resolve() != excluded)
    ]
    items.sort(key=lambda path: path.stat().st_mtime, reverse=True)
    return items[: max(1, limit)]


def compare_latest(
    directory: str | Path,
    pattern: str,
    *,
    output: str | Path | None = None,
) -> dict[str, Any]:
    """对比目录中最新的两份报告；不足两份时返回 NO_BASELINE。"""
    reports = latest_reports(directory, pattern, limit=2)
    if len(reports) < 2:
        return {
            "blocked": False,
            "status": "NO_BASELINE",
            "metrics": [],
            "regressions": [],
            "signals": [],
            "baseline": "",
            "current": str(reports[0]) if reports else "",
        }
    current_path, baseline_path = reports[0], reports[1]
    current = json.loads(current_path.read_text(encoding="utf-8"))
    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    result = compare_reports(
        current,
        baseline,
        current_version=current_path.stem,
        baseline_version=baseline_path.stem,
    )
    result["baseline"] = str(baseline_path)
    result["current"] = str(current_path)
    if output:
        target = Path(output)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        result["report"] = str(target)
    return result
