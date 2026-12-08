"""通用任务计划的按租户持久化。

规划器本身是确定性的纯函数；这里负责把计划落到磁盘，让进程重启后
仍能回读、继续推进或复盘。存储格式与飞轮计划保持一致：每租户一个
``plans.json``，planId 为键，写入使用临时文件 + 原子替换。
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
from functools import lru_cache
from pathlib import Path
from typing import Any

from ai_core.flywheel.models import utc_now

# 计划可以推进的状态；创建时为 PLANNED，执行中可标记 RUNNING / PAUSED，
# 结束后只能落到终态 DONE / FAILED。
PLAN_STATUSES = frozenset({"PLANNED", "RUNNING", "PAUSED", "DONE", "FAILED"})
_TERMINAL_STATUSES = frozenset({"DONE", "FAILED"})


class PlanStoreError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


_TENANT_SAFE_RE = re.compile(r"[^A-Za-z0-9_-]+")


def _tenant_key(tenant_id: str) -> str:
    tenant = str(tenant_id or "default").strip() or "default"
    if tenant == "default":
        return "default"
    safe = _TENANT_SAFE_RE.sub("_", tenant)[:32]
    # 用稳定摘要而不是内置 hash：跨进程重启后仍能定位同一目录。
    digest = hashlib.sha256(tenant.encode("utf-8")).hexdigest()[:12]
    return f"{safe}-{digest}"


class GenericPlanStore:
    """按租户保存通用任务计划。"""

    def __init__(self, root: str | Path | None = None) -> None:
        if root is None:
            from ai_core.config import get_settings

            root = get_settings().generic_plan_dir
        self.root = Path(root)
        self._lock = threading.Lock()

    # --------------------------------------------------------
    # 路径 / 读写
    # --------------------------------------------------------
    def tenant_dir(self, tenant_id: str) -> Path:
        return self.root / _tenant_key(tenant_id)

    def _plans_path(self, tenant_id: str) -> Path:
        return self.tenant_dir(tenant_id) / "plans.json"

    def _read(self, tenant_id: str) -> dict[str, Any]:
        path = self._plans_path(tenant_id)
        if not path.exists():
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def _write(self, tenant_id: str, data: dict[str, Any]) -> None:
        path = self._plans_path(tenant_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        tmp.replace(path)

    # --------------------------------------------------------
    # 公共 API
    # --------------------------------------------------------
    def save(self, tenant_id: str, plan: dict[str, Any]) -> dict[str, Any]:
        plan_id = str(plan.get("planId") or "").strip()
        if not plan_id:
            raise PlanStoreError("PLAN_ID_REQUIRED", "计划缺少 planId")
        with self._lock:
            data = self._read(tenant_id)
            current = data.get(plan_id)
            stored = dict(plan)
            if isinstance(current, dict):
                stored.setdefault("createdAt", current.get("createdAt"))
                stored["revision"] = int(current.get("revision") or 0) + 1
            else:
                stored.setdefault("createdAt", utc_now())
                stored["revision"] = 1
            stored["updatedAt"] = utc_now()
            stored.setdefault("status", "PLANNED")
            data[plan_id] = stored
            self._write(tenant_id, data)
            return stored

    def get(self, tenant_id: str, plan_id: str) -> dict[str, Any] | None:
        data = self._read(tenant_id)
        item = data.get(str(plan_id))
        return item if isinstance(item, dict) else None

    def list(self, tenant_id: str, *, limit: int = 20) -> list[dict[str, Any]]:
        data = self._read(tenant_id)
        items = [item for item in data.values() if isinstance(item, dict)]
        items.sort(
            key=lambda item: str(item.get("updatedAt") or item.get("createdAt") or ""),
            reverse=True,
        )
        return items[: max(1, int(limit))]

    def update_status(
        self,
        tenant_id: str,
        plan_id: str,
        status: str,
        *,
        note: str = "",
    ) -> dict[str, Any]:
        target = str(status or "").strip().upper()
        if target not in PLAN_STATUSES:
            raise PlanStoreError(
                "PLAN_STATUS_INVALID",
                "计划状态只能是 " + " / ".join(sorted(PLAN_STATUSES)),
            )
        with self._lock:
            data = self._read(tenant_id)
            plan = data.get(str(plan_id))
            if not isinstance(plan, dict):
                raise PlanStoreError("PLAN_NOT_FOUND", f"未知计划 {plan_id}", 404)
            current = str(plan.get("status") or "PLANNED").upper()
            if current in _TERMINAL_STATUSES and target != current:
                raise PlanStoreError(
                    "PLAN_STATUS_LOCKED",
                    f"计划已处于终态 {current}，不能改为 {target}",
                    409,
                )
            plan["status"] = target
            plan["updatedAt"] = utc_now()
            if note:
                plan["note"] = note
            plan["revision"] = int(plan.get("revision") or 0) + 1
            data[str(plan_id)] = plan
            self._write(tenant_id, data)
            return plan


@lru_cache(maxsize=1)
def get_generic_plan_store() -> GenericPlanStore:
    """进程级单例；测试可直接构造独立目录。"""
    return GenericPlanStore()
