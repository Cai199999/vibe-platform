"""计划级成本 / 质量协商。

在真正执行前，用确定性规则把“质量档位 + 预算”翻译成执行策略：

  - economy  成本优先：快速模型、最小验证，适合 Demo / 内部脚本；
  - balanced 平衡：默认；标准模型与完整门禁；
  - quality  质量优先：强模型、全量验证，适合上线交付。

预算不足时按 economy ← balanced ← quality 顺序降级，并记录调整原因；
连 economy 都超预算则返回 REJECTED，由调用方决定是否继续。协商结果
是纯数据，写入契约 / 计划与运行记录，不在此处调用任何模型。
"""

from __future__ import annotations

from typing import Any

from ai_core.domain.architect import normalize_quality_tier
from ai_core.flywheel.models import utc_now
from ai_core.planning.generic import PlanningError

PROFILES: dict[str, dict[str, Any]] = {
    "economy": {
        "label": "成本优先",
        "modelTier": "fast",
        "verification": "minimal",
        "costMultiplier": 0.6,
        "qualityTarget": 0.75,
    },
    "balanced": {
        "label": "平衡",
        "modelTier": "standard",
        "verification": "standard",
        "costMultiplier": 1.0,
        "qualityTarget": 0.85,
    },
    "quality": {
        "label": "质量优先",
        "modelTier": "strong",
        "verification": "full",
        "costMultiplier": 1.5,
        "qualityTarget": 0.95,
    },
}

_ORDER = ("economy", "balanced", "quality")
_DEFAULT_BY_QUALITY_TIER = {
    "L1_PROTOTYPE": "economy",
    "L2_STANDARD": "balanced",
    "L3_PRODUCTION": "quality",
}


def resolve_profile(value: Any) -> str:
    """把用户 / 契约输入归一为稳定档位；未知值返回空字符串。"""
    text = str(value or "").strip().casefold()
    aliases = {
        "cost": "economy",
        "cheap": "economy",
        "经济": "economy",
        "成本": "economy",
        "balance": "balanced",
        "standard": "balanced",
        "平衡": "balanced",
        "标准": "balanced",
        "premium": "quality",
        "high": "quality",
        "质量": "quality",
        "高质量": "quality",
    }
    if text in PROFILES:
        return text
    return aliases.get(text, "")


def _estimate(base_cost_cny: float, task_count: int, multiplier: float) -> float:
    count = max(1, int(task_count or 1))
    return round(max(0.0, float(base_cost_cny)) * count * float(multiplier), 6)


def negotiate_plan_profile(
    *,
    quality_tier: Any = "",
    requested_profile: Any = "",
    budget_cny: float | None = None,
    base_cost_cny: float = 0.2,
    task_count: int = 1,
) -> dict[str, Any]:
    """协商出本次计划使用的成本 / 质量档位。

    返回字段全部为 camelCase，可直接写入契约 / 计划 / 运行事件。
    """
    tier = normalize_quality_tier(quality_tier) or "L2_STANDARD"
    requested = resolve_profile(requested_profile)
    if str(requested_profile or "").strip() and not requested:
        raise PlanningError(
            "PLAN_PROFILE_INVALID",
            "未知的成本 / 质量档位；可选 economy / balanced / quality",
            400,
        )

    profile = requested or _DEFAULT_BY_QUALITY_TIER.get(tier, "balanced")
    adjustments: list[str] = []
    budget = None
    if budget_cny is not None:
        try:
            budget = float(budget_cny)
        except (TypeError, ValueError) as exc:
            raise PlanningError(
                "PLAN_BUDGET_INVALID", "预算必须是数字", 400
            ) from exc
        if budget < 0:
            raise PlanningError("PLAN_BUDGET_INVALID", "预算不能为负数", 400)

    def _estimated(for_profile: str) -> float:
        return _estimate(
            base_cost_cny, task_count, PROFILES[for_profile]["costMultiplier"]
        )

    estimate = _estimated(profile)
    status = "OK"
    if budget is not None and estimate > budget:
        original = profile
        index = _ORDER.index(profile)
        while index > 0 and estimate > budget:
            index -= 1
            candidate = _ORDER[index]
            if _estimated(candidate) <= budget or index == 0:
                profile = candidate
                estimate = _estimated(candidate)
                adjustments.append(
                    f"预算 {budget:.4f} CNY 不足以支持 {original}，"
                    f"自动降级为 {candidate}"
                )
                break
        status = "REJECTED" if estimate > budget else "DEGRADED"

    spec = PROFILES[profile]
    notes = list(adjustments)
    if status == "REJECTED":
        notes.append(
            f"即使成本优先档预估仍需 {estimate:.4f} CNY，超过预算 {budget:.4f} CNY"
        )

    return {
        "profile": profile,
        "profileLabel": spec["label"],
        "requestedProfile": requested or "",
        "requestedQualityTier": tier,
        "modelTier": spec["modelTier"],
        "verification": spec["verification"],
        "qualityTarget": spec["qualityTarget"],
        "budgetCny": budget,
        "estimatedCostCny": estimate,
        "withinBudget": status != "REJECTED",
        "status": status,
        "adjustments": adjustments,
        "notes": notes,
        "decidedAt": utc_now(),
    }


__all__ = ["PROFILES", "negotiate_plan_profile", "resolve_profile"]
