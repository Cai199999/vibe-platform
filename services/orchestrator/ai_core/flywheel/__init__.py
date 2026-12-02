"""应用层评测飞轮：反馈采集、数据集版本、候选闸门与灰度回滚。

设计见 ``docs/design/23_评测飞轮与用户画像.md``。该包只做确定性编排与
持久化，不训练模型，也不允许候选绕过人工审批直接全量。
"""

from ai_core.flywheel.gates import GateThresholds, evaluate_gate
from ai_core.flywheel.service import (
    FlywheelError,
    FlywheelService,
    get_flywheel_service,
)
from ai_core.flywheel.simulated_users import (
    DEFAULT_PERSONAS,
    build_simulated_cases,
    generate_requirement,
)

__all__ = [
    "DEFAULT_PERSONAS",
    "FlywheelError",
    "FlywheelService",
    "GateThresholds",
    "build_simulated_cases",
    "evaluate_gate",
    "generate_requirement",
    "get_flywheel_service",
]
