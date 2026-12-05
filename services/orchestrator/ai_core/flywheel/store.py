"""飞轮持久化：按租户隔离的 JSONL 反馈 / 台账 + JSON 数据集 / 候选注册表。

选择文件而不是 MySQL，是为了让飞轮在无中间件环境也能跑；数据目录默认
``data/flywheel``（容器内已挂载），与 RunStore 的 Redis 方案互补：

* 反馈与审计台账只追加（JSONL），便于回溯与导出；
* 数据集与候选是低频写，整文件原子替换（tmp + os.replace）；
* 读取失败按空处理并告警，不阻断主流程。
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import threading
from pathlib import Path
from typing import Any

from ai_core.flywheel.models import utc_now

logger = logging.getLogger(__name__)

_TENANT_SAFE_RE = re.compile(r"[^a-zA-Z0-9_-]+")


def _tenant_key(tenant_id: str) -> str:
    tenant = str(tenant_id or "default").strip() or "default"
    if tenant == "default":
        return "default"
    safe = _TENANT_SAFE_RE.sub("_", tenant)[:32]
    digest = hashlib.sha256(tenant.encode("utf-8")).hexdigest()[:12]
    return f"{safe}-{digest}"


def _read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
    except (OSError, json.JSONDecodeError):
        logger.warning("飞轮数据读取失败，按空处理 path=%s", path)
        return default


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    items: list[dict[str, Any]] = []
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                logger.warning("飞轮 JSONL 行损坏，已跳过 path=%s", path)
                continue
            if isinstance(item, dict):
                items.append(item)
    except OSError:
        logger.warning("飞轮 JSONL 读取失败 path=%s", path)
    return items


class FlywheelStore:
    """文件型飞轮存储，所有写入串行化。"""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self._lock = threading.RLock()

    # ------------------------------------------------------------
    # 路径
    # ------------------------------------------------------------
    def tenant_dir(self, tenant_id: str) -> Path:
        return self.root / _tenant_key(tenant_id)

    def _feedback_path(self, tenant_id: str) -> Path:
        return self.tenant_dir(tenant_id) / "feedback.jsonl"

    def _ledger_path(self, tenant_id: str) -> Path:
        return self.tenant_dir(tenant_id) / "ledger.jsonl"

    def _datasets_path(self, tenant_id: str) -> Path:
        return self.tenant_dir(tenant_id) / "datasets.json"

    def _candidates_path(self, tenant_id: str) -> Path:
        return self.tenant_dir(tenant_id) / "candidates.json"

    def _plans_path(self, tenant_id: str) -> Path:
        return self.tenant_dir(tenant_id) / "plans.json"

    def _loop_path(self, tenant_id: str) -> Path:
        return self.tenant_dir(tenant_id) / "loop.json"

    def _loop_ledger_path(self, tenant_id: str) -> Path:
        return self.tenant_dir(tenant_id) / "loop-ledger.jsonl"

    # ------------------------------------------------------------
    # 通用写
    # ------------------------------------------------------------
    def _append_jsonl(self, path: Path, record: dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            with path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    def _write_json(self, path: Path, payload: Any) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        with self._lock:
            tmp.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            os.replace(tmp, path)

    # ------------------------------------------------------------
    # 反馈
    # ------------------------------------------------------------
    def append_feedback(self, tenant_id: str, record: dict[str, Any]) -> dict[str, Any]:
        path = self._feedback_path(tenant_id)
        with self._lock:
            existing = {item.get("id") for item in _read_jsonl(path)}
            if record.get("id") in existing:
                return {"created": False, "record": record}
            self._append_jsonl(path, record)
        return {"created": True, "record": record}

    def list_feedback(
        self,
        tenant_id: str,
        *,
        project_id: str = "",
        run_id: str = "",
        case_id: str = "",
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        items = _read_jsonl(self._feedback_path(tenant_id))
        selected: list[dict[str, Any]] = []
        for item in reversed(items):
            if project_id and item.get("projectId") != project_id:
                continue
            if run_id and item.get("runId") != run_id:
                continue
            if case_id and item.get("caseId") != case_id:
                continue
            selected.append(item)
            if len(selected) >= max(1, limit):
                break
        return selected

    # ------------------------------------------------------------
    # 数据集
    # ------------------------------------------------------------
    def save_dataset(self, tenant_id: str, dataset: dict[str, Any]) -> None:
        path = self._datasets_path(tenant_id)
        with self._lock:
            data = _read_json(path, {})
            if not isinstance(data, dict):
                data = {}
            data[str(dataset["version"])] = dataset
            self._write_json(path, data)

    def get_dataset(self, tenant_id: str, version: str) -> dict[str, Any] | None:
        data = _read_json(self._datasets_path(tenant_id), {})
        item = data.get(version) if isinstance(data, dict) else None
        return item if isinstance(item, dict) else None

    def list_datasets(self, tenant_id: str, *, limit: int = 50) -> list[dict[str, Any]]:
        data = _read_json(self._datasets_path(tenant_id), {})
        if not isinstance(data, dict):
            return []
        items = sorted(
            (item for item in data.values() if isinstance(item, dict)),
            key=lambda item: str(item.get("createdAt") or ""),
            reverse=True,
        )
        return items[: max(1, limit)]

    # ------------------------------------------------------------
    # 候选
    # ------------------------------------------------------------
    def save_candidate(self, tenant_id: str, candidate: dict[str, Any]) -> None:
        path = self._candidates_path(tenant_id)
        with self._lock:
            data = _read_json(path, {})
            if not isinstance(data, dict):
                data = {}
            data[str(candidate["id"])] = candidate
            self._write_json(path, data)

    def get_candidate(self, tenant_id: str, candidate_id: str) -> dict[str, Any] | None:
        data = _read_json(self._candidates_path(tenant_id), {})
        item = data.get(candidate_id) if isinstance(data, dict) else None
        return item if isinstance(item, dict) else None

    def list_candidates(
        self,
        tenant_id: str,
        *,
        status: str = "",
        kind: str = "",
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        data = _read_json(self._candidates_path(tenant_id), {})
        if not isinstance(data, dict):
            return []
        items = [
            item
            for item in data.values()
            if isinstance(item, dict)
            and (not status or item.get("status") == status)
            and (not kind or item.get("kind") == kind)
        ]
        items.sort(key=lambda item: str(item.get("updatedAt") or ""), reverse=True)
        return items[: max(1, limit)]

    # ------------------------------------------------------------
    # 改进计划 / 循环
    # ------------------------------------------------------------
    def save_plan(self, tenant_id: str, plan: dict[str, Any]) -> None:
        path = self._plans_path(tenant_id)
        with self._lock:
            data = _read_json(path, {})
            if not isinstance(data, dict):
                data = {}
            data[str(plan["planId"])] = plan
            self._write_json(path, data)

    def get_plan(self, tenant_id: str, plan_id: str) -> dict[str, Any] | None:
        data = _read_json(self._plans_path(tenant_id), {})
        item = data.get(plan_id) if isinstance(data, dict) else None
        return item if isinstance(item, dict) else None

    def list_plans(self, tenant_id: str, *, limit: int = 20) -> list[dict[str, Any]]:
        data = _read_json(self._plans_path(tenant_id), {})
        if not isinstance(data, dict):
            return []
        items = [item for item in data.values() if isinstance(item, dict)]
        items.sort(key=lambda item: str(item.get("createdAt") or ""), reverse=True)
        return items[: max(1, limit)]

    def get_loop_state(self, tenant_id: str) -> dict[str, Any]:
        data = _read_json(self._loop_path(tenant_id), {})
        return data if isinstance(data, dict) else {}

    def save_loop_state(self, tenant_id: str, state: dict[str, Any]) -> None:
        self._write_json(self._loop_path(tenant_id), state)

    def append_loop_event(self, tenant_id: str, event: dict[str, Any]) -> None:
        self._append_jsonl(self._loop_ledger_path(tenant_id), event)

    def list_loop_events(
        self, tenant_id: str, *, limit: int = 100
    ) -> list[dict[str, Any]]:
        items = _read_jsonl(self._loop_ledger_path(tenant_id))
        return list(reversed(items))[: max(1, limit)]

    # ------------------------------------------------------------
    # 审计台账
    # ------------------------------------------------------------
    def append_ledger(self, tenant_id: str, event: dict[str, Any]) -> None:
        self._append_jsonl(self._ledger_path(tenant_id), event)

    def list_ledger(
        self,
        tenant_id: str,
        *,
        candidate_id: str = "",
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        items = _read_jsonl(self._ledger_path(tenant_id))
        if candidate_id:
            items = [item for item in items if item.get("candidateId") == candidate_id]
        return list(reversed(items))[: max(1, limit)]

    def reset(self) -> None:
        """仅测试使用：清空当前存储实例的目录。"""
        with self._lock:
            if not self.root.exists():
                return
            for child in self.root.iterdir():
                if child.is_dir():
                    for item in child.iterdir():
                        item.unlink(missing_ok=True)
                    child.rmdir()
                else:
                    child.unlink(missing_ok=True)


def build_ledger_event(
    *,
    tenant_id: str,
    candidate_id: str,
    event_type: str,
    actor: str,
    from_status: str = "",
    to_status: str = "",
    detail: dict[str, Any] | None = None,
) -> dict[str, Any]:
    from ai_core.flywheel.models import new_id

    return {
        "id": new_id("evt"),
        "tenantId": tenant_id,
        "candidateId": candidate_id,
        "type": event_type,
        "actor": actor or "system",
        "fromStatus": from_status,
        "toStatus": to_status,
        "detail": detail or {},
        "at": utc_now(),
    }


__all__ = ["FlywheelStore", "build_ledger_event"]
