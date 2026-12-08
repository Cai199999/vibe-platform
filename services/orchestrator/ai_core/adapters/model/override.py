"""运行期模型覆盖：默认 flash，用户显式要求时才切到 v4。

覆盖是进程级、带 TTL 的开关，不需要重启容器，也不会影响已经完成
的 Run。用户输入中出现“使用 v4 / 用 v4 / 换回 flash”等表述时，
Architect 启动阶段会自动调用这里的检测函数。
"""

from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from typing import Any

from ai_core.config import get_settings

_lock = threading.RLock()
_state: dict[str, Any] = {
    "model": "",
    "source": "",
    "expiresAt": 0.0,
    "updatedAt": "",
}

# 归一化时去掉空格并转小写，兼容“用 v4”“使用V4”“v4-pro”等写法。
_V4_MARKERS = (
    "使用v4",
    "用v4",
    "切到v4",
    "换成v4",
    "v4-pro",
    "v4pro",
    "deepseek-v4",
)
_FLASH_MARKERS = (
    "使用flash",
    "用flash",
    "换回flash",
    "回到flash",
    "使用deepseek-flash",
    "deepseek-flash",
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def set_override(
    model: str,
    *,
    source: str = "api",
    ttl_seconds: int | float | None = None,
) -> dict[str, Any]:
    target = str(model or "").strip()
    if not target:
        return clear_override(source=source)
    ttl = (
        get_settings().model_override_ttl_seconds
        if ttl_seconds is None
        else float(ttl_seconds)
    )
    ttl = max(60.0, min(float(ttl), 24 * 3600.0))
    with _lock:
        _state.update(
            {
                "model": target,
                "source": str(source or "api"),
                "expiresAt": time.time() + ttl,
                "updatedAt": _now_iso(),
            }
        )
        return status()


def clear_override(*, source: str = "api") -> dict[str, Any]:
    with _lock:
        _state.update(
            {
                "model": "",
                "source": str(source or "api"),
                "expiresAt": 0.0,
                "updatedAt": _now_iso(),
            }
        )
        return status()


def get_override() -> str:
    """返回当前生效的覆盖模型；过期或未启用时返回空串。"""
    with _lock:
        model = str(_state.get("model") or "")
        if not model:
            return ""
        if float(_state.get("expiresAt") or 0.0) <= time.time():
            _state.update(
                {"model": "", "source": "", "expiresAt": 0.0, "updatedAt": _now_iso()}
            )
            return ""
        return model


def status() -> dict[str, Any]:
    with _lock:
        model = str(_state.get("model") or "")
        expires_at = float(_state.get("expiresAt") or 0.0)
        remaining = max(0, int(expires_at - time.time())) if model else 0
        if model and remaining <= 0:
            model = ""
            remaining = 0
        return {
            "model": model,
            "active": bool(model),
            "source": str(_state.get("source") or ""),
            "updatedAt": str(_state.get("updatedAt") or ""),
            "remainingSeconds": remaining,
        }


def detect_model_request(text: str) -> str:
    """识别用户是否要求切换模型：返回 ``v4`` / ``flash`` / 空串。"""
    normalized = str(text or "").lower().replace(" ", "")
    if not normalized:
        return ""
    if any(marker in normalized for marker in _FLASH_MARKERS):
        return "flash"
    if any(marker in normalized for marker in _V4_MARKERS):
        return "v4"
    return ""


def apply_model_request(
    text: str, *, source: str = "user_text"
) -> dict[str, Any] | None:
    """按用户文本切换覆盖；没有明确要求时返回 None。"""
    request = detect_model_request(text)
    if request == "v4":
        return set_override(get_settings().model_v4_name, source=source)
    if request == "flash":
        return clear_override(source=source)
    return None


__all__ = [
    "apply_model_request",
    "clear_override",
    "detect_model_request",
    "get_override",
    "set_override",
    "status",
]
