"""统一决策协议与哈希链式审计台账。

所有“谁在什么上下文下做了什么决定”都落成同一种记录：

- ``kind``：决策类别（A2A 边、飞轮门禁、成本档位、回归阻塞、安全门禁…）；
- ``subject``：被决策对象（迭代、候选、A2A 边、评测版本…）；
- ``outcome``：ALLOW / DENY / PROMOTE / ROLLBACK / REVISE / ACCEPT…；
- ``policy`` / ``evidence`` / ``alternatives``：依据与备选方案；
- ``traceId`` / ``runId``：跨 BFF / AI Core / 沙盒排障锚点。

台账按租户追加写入 JSONL，每条记录包含 ``prevHash`` 与 ``hash``，
形成可校验的哈希链；篡改中间任一条都会让后续校验失败。
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

GENESIS_HASH = "0" * 64

DECISION_A2A_EDGE = "a2a_edge"
DECISION_FLYWHEEL_GATE = "flywheel_gate"
DECISION_COST_PROFILE = "cost_profile"
DECISION_REGRESSION_BLOCK = "regression_block"
DECISION_HUMAN_APPROVAL = "human_approval"
DECISION_SECURITY_GATE = "security_gate"
DECISION_MEMORY_PREFERENCE = "memory_preference"
DECISION_MEMORY_DOCUMENT = "memory_document"

_TENANT_SAFE_RE = re.compile(r"[^a-zA-Z0-9_-]+")


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _tenant_key(tenant_id: str) -> str:
    tenant = str(tenant_id or "default").strip() or "default"
    if tenant == "default":
        return "default"
    safe = _TENANT_SAFE_RE.sub("_", tenant)[:32]
    digest = hashlib.sha256(tenant.encode("utf-8")).hexdigest()[:12]
    return f"{safe}-{digest}"


def _canonical(payload: dict[str, Any]) -> str:
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def _digest(payload: dict[str, Any]) -> str:
    return hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class DecisionRecord:
    decisionId: str
    tenantId: str
    kind: str
    subject: str
    outcome: str
    actor: str = "system"
    reason: str = ""
    traceId: str = ""
    runId: str = ""
    policy: dict[str, Any] = field(default_factory=dict)
    evidence: tuple[str, ...] = ()
    alternatives: tuple[dict[str, Any], ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)
    at: str = ""
    prevHash: str = GENESIS_HASH
    hash: str = ""

    def body(self) -> dict[str, Any]:
        """参与哈希计算的主体（不含 hash 自身）。"""
        return {
            "decisionId": self.decisionId,
            "tenantId": self.tenantId,
            "kind": self.kind,
            "subject": self.subject,
            "outcome": self.outcome,
            "actor": self.actor,
            "reason": self.reason,
            "traceId": self.traceId,
            "runId": self.runId,
            "policy": self.policy,
            "evidence": list(self.evidence),
            "alternatives": [dict(item) for item in self.alternatives],
            "metadata": self.metadata,
            "at": self.at,
            "prevHash": self.prevHash,
        }

    def to_dict(self) -> dict[str, Any]:
        data = self.body()
        data["hash"] = self.hash
        return data


class DecisionLedger:
    """按租户写入的哈希链决策台账。"""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self._lock = threading.RLock()

    def path(self, tenant_id: str) -> Path:
        return self.root / _tenant_key(tenant_id) / "decisions.jsonl"

    def record(
        self,
        *,
        tenant_id: str,
        kind: str,
        subject: str,
        outcome: str,
        actor: str = "system",
        reason: str = "",
        trace_id: str = "",
        run_id: str = "",
        policy: dict[str, Any] | None = None,
        evidence: Iterable[str] = (),
        alternatives: Iterable[dict[str, Any]] = (),
        metadata: dict[str, Any] | None = None,
        decision_id: str = "",
    ) -> DecisionRecord:
        with self._lock:
            previous = self._last_hash(tenant_id)
            record = DecisionRecord(
                decisionId=decision_id
                or f"dec_{hashlib.sha256((_utc_now() + subject + outcome + actor).encode()).hexdigest()[:20]}",
                tenantId=tenant_id,
                kind=str(kind or "unknown"),
                subject=str(subject or ""),
                outcome=str(outcome or "").upper(),
                actor=str(actor or "system"),
                reason=str(reason or ""),
                traceId=str(trace_id or ""),
                runId=str(run_id or ""),
                policy=dict(policy or {}),
                evidence=tuple(str(item) for item in evidence if str(item)),
                alternatives=tuple(dict(item) for item in alternatives),
                metadata=dict(metadata or {}),
                at=_utc_now(),
                prevHash=previous,
            )
            record = replace(record, hash=_digest(record.body()))
            path = self.path(tenant_id)
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record.to_dict(), ensure_ascii=False) + "\n")
            return record

    def list(
        self,
        tenant_id: str,
        *,
        limit: int = 100,
        kind: str = "",
        outcome: str = "",
        run_id: str = "",
        project_id: str = "",
    ) -> list[dict[str, Any]]:
        items = [
            item
            for item in self._read(tenant_id)
            if (not kind or item.get("kind") == kind)
            and (not outcome or item.get("outcome") == outcome)
            and (not run_id or str(item.get("runId") or "") == run_id)
            and (
                not project_id
                or str((item.get("metadata") or {}).get("projectId") or "")
                == project_id
            )
        ]
        return list(reversed(items))[: max(1, min(1000, int(limit)))]

    def verify(self, tenant_id: str) -> dict[str, Any]:
        items = self._read(tenant_id)
        previous = GENESIS_HASH
        for index, item in enumerate(items):
            body = {key: value for key, value in item.items() if key != "hash"}
            if item.get("prevHash") != previous:
                return {
                    "valid": False,
                    "tenantId": tenant_id,
                    "checked": index,
                    "total": len(items),
                    "error": "PREV_HASH_MISMATCH",
                    "decisionId": item.get("decisionId"),
                }
            if _digest(body) != item.get("hash"):
                return {
                    "valid": False,
                    "tenantId": tenant_id,
                    "checked": index,
                    "total": len(items),
                    "error": "HASH_MISMATCH",
                    "decisionId": item.get("decisionId"),
                }
            previous = str(item.get("hash"))
        return {
            "valid": True,
            "tenantId": tenant_id,
            "checked": len(items),
            "total": len(items),
            "head": previous,
        }

    def summary(self, tenant_id: str) -> dict[str, Any]:
        items = self._read(tenant_id)
        by_kind: dict[str, int] = {}
        by_outcome: dict[str, int] = {}
        for item in items:
            by_kind[str(item.get("kind") or "")] = (
                by_kind.get(str(item.get("kind") or ""), 0) + 1
            )
            by_outcome[str(item.get("outcome") or "")] = (
                by_outcome.get(str(item.get("outcome") or ""), 0) + 1
            )
        return {
            "tenantId": tenant_id,
            "total": len(items),
            "byKind": by_kind,
            "byOutcome": by_outcome,
            "head": items[-1].get("hash") if items else GENESIS_HASH,
        }

    def _last_hash(self, tenant_id: str) -> str:
        items = self._read(tenant_id)
        if not items:
            return GENESIS_HASH
        return str(items[-1].get("hash") or GENESIS_HASH)

    def _read(self, tenant_id: str) -> list[dict[str, Any]]:
        path = self.path(tenant_id)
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
                    continue
                if isinstance(item, dict):
                    items.append(item)
        except OSError:
            return []
        return items


_LEDGER: DecisionLedger | None = None
_LEDGER_LOCK = threading.Lock()


def get_decision_ledger() -> DecisionLedger:
    global _LEDGER
    with _LEDGER_LOCK:
        if _LEDGER is None:
            from ai_core.config import get_settings

            _LEDGER = DecisionLedger(get_settings().decision_ledger_dir)
        return _LEDGER


def reset_decision_ledger() -> None:
    global _LEDGER
    with _LEDGER_LOCK:
        _LEDGER = None
