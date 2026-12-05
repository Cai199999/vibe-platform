"""通用任务规划：不依赖 Architect 的可执行计划与成本 / 质量协商。"""

from ai_core.planning.generic import (
    PlanningError,
    build_generic_plan,
    infer_task_kind,
    validate_generic_plan,
)
from ai_core.planning.negotiation import (
    PROFILES,
    negotiate_plan_profile,
    resolve_profile,
)

__all__ = [
    "PROFILES",
    "PlanningError",
    "build_generic_plan",
    "infer_task_kind",
    "negotiate_plan_profile",
    "resolve_profile",
    "validate_generic_plan",
]
