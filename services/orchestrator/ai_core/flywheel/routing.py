"""真实灰度流量选择：按候选记录的 canaryPercent 做稳定分桶。

只负责“这次 Run 选哪个候选”，不定义候选语义；调用方读取 payload 后
自行应用。当前 Architect 只消费 ``kind=model`` 的 ``payload.model``。
"""

from __future__ import annotations

import hashlib
import re
from typing import Any, Iterable

MODEL_RE = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")


def bucket_for(candidate_id: str, key: str) -> int:
    """稳定分桶：同一候选 + 同一 key 永远落在 0-99 的同一桶。"""
    digest = hashlib.sha256(f"{candidate_id}:{key}".encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big") % 100


def select_canary(
    candidates: Iterable[dict[str, Any]],
    key: str,
) -> dict[str, Any] | None:
    """从 CANARY 候选中选一个；多个候选按 id 稳定排序，取第一个命中桶。"""
    ordered = sorted(
        (
            item
            for item in candidates
            if isinstance(item, dict)
            and item.get("status") == "CANARY"
            and int(item.get("canaryPercent") or 0) > 0
        ),
        key=lambda item: str(item.get("id") or ""),
    )
    for candidate in ordered:
        percent = max(0, min(100, int(candidate.get("canaryPercent") or 0)))
        bucket = bucket_for(str(candidate.get("id") or ""), key)
        if bucket < percent:
            return {
                "candidateId": str(candidate.get("id") or ""),
                "version": str(candidate.get("version") or ""),
                "kind": str(candidate.get("kind") or ""),
                "percent": percent,
                "bucket": bucket,
                "payload": candidate.get("payload") or {},
            }
    return None


def validate_model_payload(payload: dict[str, Any] | None) -> str:
    """从候选 payload 读取并校验模型名；非法返回空字符串。"""
    model = str((payload or {}).get("model") or "").strip()
    return model if MODEL_RE.match(model) else ""


def validate_prompt_payload(payload: dict[str, Any] | None) -> str:
    """读取 prompt 候选的附加指令；限制长度，空值视为未配置。"""
    appendix = str((payload or {}).get("appendix") or "").strip()
    return appendix[:4000]


# 这些字段覆盖 Agent 任务级模型映射；任务级字段为空时回退 deepseek_model。
MODEL_SETTING_FIELDS = (
    "deepseek_model",
    "model_fast_name",
    "model_strong_name",
    "model_routing_name",
    "model_validation_name",
    "model_summary_name",
    "model_intent_name",
    "model_planner_name",
    "model_coder_name",
    "model_architect_analyze_name",
    "model_architect_contract_name",
    "model_architect_helper_name",
    "model_solution_discovery_name",
)


def override_model_settings(settings: Any, model: str) -> Any:
    """返回一份所有模型字段都指向候选模型的 Settings 副本。"""
    if not model:
        return settings
    return settings.model_copy(
        update={field: model for field in MODEL_SETTING_FIELDS}
    )


__all__ = [
    "MODEL_SETTING_FIELDS",
    "bucket_for",
    "override_model_settings",
    "select_canary",
    "validate_model_payload",
    "validate_prompt_payload",
]
