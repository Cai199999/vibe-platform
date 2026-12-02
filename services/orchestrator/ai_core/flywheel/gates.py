"""候选闸门：质量 / 成本 / 时延 / 安全 / 稳定性五类确定性比较。

阈值来自设计文档 23 第 6 节，全部可配置；缺失的基线指标按“不可比”
处理——质量必须存在，成本与时延在基线为 0 时跳过，安全与回滚率
默认 0 容忍（未报告按 0 计，但会在明细中留痕）。
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class GateThresholds:
    min_quality_ratio: float = 0.98
    min_quality: float = 0.0
    max_cost_ratio: float = 1.10
    max_p95_ratio: float = 1.20
    max_security_incidents: int = 0
    max_rollback_rate: float = 0.05

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "GateThresholds":
        if not data:
            return cls()
        values = asdict(cls())
        for key in values:
            if key in data and data[key] is not None:
                values[key] = data[key]
        return cls(**values)


def _number(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _check(
    name: str,
    ok: bool,
    *,
    baseline: Any,
    candidate: Any,
    limit: Any,
    detail: str = "",
) -> dict[str, Any]:
    return {
        "name": name,
        "ok": bool(ok),
        "baseline": baseline,
        "candidate": candidate,
        "limit": limit,
        "detail": detail,
    }


def evaluate_gate(
    baseline: dict[str, Any] | None,
    candidate: dict[str, Any] | None,
    thresholds: GateThresholds | dict[str, Any] | None = None,
) -> dict[str, Any]:
    """比较基线 / 候选指标，返回是否可进入灰度及逐项明细。

    指标键：``quality``（0-1）、``cost``（单任务金额或 tokens）、
    ``p95``（秒）、``securityIncidents``（次数）、``rollbackRate``（0-1）。
    """
    limits = (
        thresholds
        if isinstance(thresholds, GateThresholds)
        else GateThresholds.from_dict(thresholds)
    )
    base = baseline or {}
    cand = candidate or {}
    checks: list[dict[str, Any]] = []

    base_quality = _number(base.get("quality"), -1.0)
    cand_quality = _number(cand.get("quality"), -1.0)
    if base_quality < 0 or cand_quality < 0:
        checks.append(
            _check(
                "quality",
                False,
                baseline=base.get("quality"),
                candidate=cand.get("quality"),
                limit=limits.min_quality_ratio,
                detail="缺少质量指标，无法比较",
            )
        )
    else:
        required = max(base_quality * limits.min_quality_ratio, limits.min_quality)
        checks.append(
            _check(
                "quality",
                cand_quality + 1e-9 >= required,
                baseline=base_quality,
                candidate=cand_quality,
                limit=round(required, 4),
                detail=f"候选质量需 ≥ 基线 × {limits.min_quality_ratio}",
            )
        )

    base_cost = _number(base.get("cost"), 0.0)
    if base_cost > 0:
        cand_cost = _number(cand.get("cost"), -1.0)
        limit_cost = base_cost * limits.max_cost_ratio
        checks.append(
            _check(
                "cost",
                cand_cost >= 0 and cand_cost <= limit_cost + 1e-9,
                baseline=base_cost,
                candidate=cand.get("cost"),
                limit=round(limit_cost, 6),
                detail=f"成本不超过基线 × {limits.max_cost_ratio}",
            )
        )
    else:
        checks.append(
            _check(
                "cost",
                True,
                baseline=base.get("cost"),
                candidate=cand.get("cost"),
                limit=None,
                detail="基线未提供成本，跳过比较",
            )
        )

    base_p95 = _number(base.get("p95"), 0.0)
    if base_p95 > 0:
        cand_p95 = _number(cand.get("p95"), -1.0)
        limit_p95 = base_p95 * limits.max_p95_ratio
        checks.append(
            _check(
                "p95",
                cand_p95 >= 0 and cand_p95 <= limit_p95 + 1e-9,
                baseline=base_p95,
                candidate=cand.get("p95"),
                limit=round(limit_p95, 3),
                detail=f"P95 不超过基线 × {limits.max_p95_ratio}",
            )
        )
    else:
        checks.append(
            _check(
                "p95",
                True,
                baseline=base.get("p95"),
                candidate=cand.get("p95"),
                limit=None,
                detail="基线未提供 P95，跳过比较",
            )
        )

    incidents = _number(cand.get("securityIncidents"), 0.0)
    checks.append(
        _check(
            "security",
            incidents <= limits.max_security_incidents,
            baseline=base.get("securityIncidents", 0),
            candidate=cand.get("securityIncidents", 0),
            limit=limits.max_security_incidents,
            detail="安全事件 0 容忍",
        )
    )

    rollback_rate = _number(cand.get("rollbackRate"), 0.0)
    checks.append(
        _check(
            "stability",
            rollback_rate <= limits.max_rollback_rate + 1e-9,
            baseline=base.get("rollbackRate", 0),
            candidate=cand.get("rollbackRate", 0),
            limit=limits.max_rollback_rate,
            detail="回滚率低于阈值",
        )
    )

    passed = all(item["ok"] for item in checks)
    return {
        "passed": passed,
        "recommendedAction": "canary" if passed else "reject",
        "thresholds": asdict(limits),
        "baseline": dict(base),
        "candidate": dict(cand),
        "checks": checks,
        "failed": [item["name"] for item in checks if not item["ok"]],
    }


__all__ = ["GateThresholds", "evaluate_gate"]
