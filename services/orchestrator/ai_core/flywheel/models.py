"""飞轮领域常量与 ID / 时间工具。"""

from __future__ import annotations

import re
import secrets
from datetime import datetime, timezone

FEEDBACK_OUTCOMES = {"accepted", "rejected", "edited", "abandoned"}
FEEDBACK_CATEGORIES = {"quality", "cost", "latency", "security", "other"}
FEEDBACK_SOURCES = {"ui", "api", "import", "simulated"}

DATASET_SOURCES = {"real_trace", "simulated", "curated", "regression"}

CANDIDATE_KINDS = {"prompt", "rules", "model", "generator"}
CANDIDATE_STATUSES = {
    "DRAFT",
    "EVALUATED",
    "APPROVED",
    "CANARY",
    "PROMOTED",
    "REJECTED",
    "ROLLED_BACK",
}

# 允许的状态迁移；状态机集中在一处，避免 API 层层散落 if。
ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "DRAFT": {"EVALUATED", "REJECTED"},
    "EVALUATED": {"APPROVED", "REJECTED"},
    "APPROVED": {"CANARY", "REJECTED"},
    "CANARY": {"PROMOTED", "ROLLED_BACK"},
    "PROMOTED": {"ROLLED_BACK"},
    "REJECTED": set(),
    "ROLLED_BACK": set(),
}

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE_RE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
ID_CARD_RE = re.compile(r"(?<!\d)\d{15}(?:\d{3}[0-9Xx])?(?!\d)")
COMMENT_MAX_CHARS = 2000


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(6)}"


def new_version(prefix: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{prefix}_{stamp}_{secrets.token_hex(3)}"


def redact_text(text: str) -> tuple[str, bool]:
    """反馈文本脱敏：邮箱、手机号、身份证号；空文本保持空。"""
    raw = str(text or "")
    cleaned = EMAIL_RE.sub("[REDACTED_EMAIL]", raw)
    cleaned = PHONE_RE.sub("[REDACTED_PHONE]", cleaned)
    cleaned = ID_CARD_RE.sub("[REDACTED_ID]", cleaned)
    cleaned = cleaned[:COMMENT_MAX_CHARS]
    return cleaned, cleaned != raw


__all__ = [
    "ALLOWED_TRANSITIONS",
    "CANDIDATE_KINDS",
    "CANDIDATE_STATUSES",
    "DATASET_SOURCES",
    "FEEDBACK_CATEGORIES",
    "FEEDBACK_OUTCOMES",
    "FEEDBACK_SOURCES",
    "new_id",
    "new_version",
    "redact_text",
    "utc_now",
]
