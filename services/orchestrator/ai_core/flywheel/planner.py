"""目标信号 → 可执行改进计划。

输入是评测产出的目标分与差距（例如六目标复评），输出是版本化、
带优先级 / 依赖 / 验收标准 / 门禁的改进任务。计划由飞轮持久化，
后续循环只按计划推进，不再让用户临时决定做什么。
"""

from __future__ import annotations

import hashlib
import re
from typing import Any, Iterable

from ai_core.flywheel.models import new_id, utc_now

_RISK_PENALTY = {"low": 0, "medium": 4, "high": 8}
_EXECUTOR_BONUS = {"eval": 2, "review": 2, "config": 1, "code": 0}

# 已知目标的任务目录；关键词命中任一差距即生成任务。
# 目录只描述“怎么补”，不绑定具体实现，执行器可以是代码、评测或评审。
TASK_CATALOG: dict[str, list[dict[str, Any]]] = {
    "G1": [
        {
            "key": "human_acceptance",
            "title": "自动生成接受率抽样并留档",
            "executor": "review",
            "risk": "low",
            "keywords": ("接受率", "人工"),
            "acceptance": [
                "5 个产物均产生接受率记录",
                "接受率与复核人写入评测报告",
            ],
        },
        {
            "key": "rollback_drill",
            "title": "回滚演练：失败注入→回滚→状态恢复",
            "executor": "eval",
            "risk": "medium",
            "keywords": ("回滚",),
            "acceptance": [
                "至少一次失败注入后回滚成功",
                "回滚率与恢复耗时写入报告",
            ],
            "gate": {
                "metric": "rollbackRecoveryRate",
                "op": ">=",
                "value": 1.0,
            },
        },
        {
            "key": "multi_round_stability",
            "title": "多轮任务稳定性评测",
            "executor": "eval",
            "risk": "medium",
            "keywords": ("单轮", "多轮", "稳定"),
            "acceptance": [
                "连续 3 轮运行 5 任务",
                "成功率不低于 0.9 且延迟有 P50/P95",
            ],
            "gate": {"metric": "successRate", "op": ">=", "value": 0.9},
        },
        {
            "key": "task_set_expansion",
            "title": "扩展跨领域业务评测任务集",
            "executor": "eval",
            "risk": "medium",
            "keywords": ("任务集", "跨领域", "覆盖"),
            "acceptance": [
                "任务集扩展到至少 8 个跨领域场景",
                "全部任务纳入自动验收并输出 P50/P95 与成本",
            ],
            "gate": {"metric": "successRate", "op": ">=", "value": 0.8},
        },
        {
            "key": "feedback_dataset",
            "title": "真实用户反馈回流评测数据集",
            "executor": "code",
            "risk": "low",
            "keywords": ("反馈", "数据集"),
            "acceptance": [
                "用户反馈可脱敏进入数据集版本",
                "反馈 → 评测 → 灰度链路可追溯",
            ],
        },
    ],
    "G2": [
        {
            "key": "formal_migration",
            "title": "引入版本化数据库 migration",
            "executor": "code",
            "risk": "medium",
            "keywords": ("migration", "迁移", "建表"),
            "acceptance": [
                "schema 由 Flyway 或 Liquibase 版本管理",
                "空库可一键迁移到最新版本",
            ],
            "gate": {
                "metric": "migrationUpToDate",
                "op": "==",
                "value": 1,
            },
        },
        {
            "key": "real_idp",
            "title": "接入真实 IdP",
            "executor": "code",
            "risk": "high",
            "keywords": ("idp", "oidc", "身份源"),
            "acceptance": [
                "issuer / JWKS 指向真实 IdP",
                "登录换取 token 后可访问受保护接口",
            ],
            "gate": {"metric": "idpLoginOk", "op": "==", "value": 1},
        },
        {
            "key": "tenant_rls",
            "title": "租户隔离升级为数据库 RLS",
            "executor": "code",
            "risk": "high",
            "keywords": ("rls", "租户隔离", "租户"),
            "acceptance": [
                "跨租户查询被数据库层拦截",
                "审计记录包含租户与失败原因",
            ],
            "gate": {
                "metric": "crossTenantBlocked",
                "op": "==",
                "value": 1,
            },
        },
        {
            "key": "generated_auth_e2e",
            "title": "生成应用鉴权端到端验证",
            "executor": "eval",
            "risk": "medium",
            "keywords": ("鉴权", "登录 e2e", "rbac"),
            "acceptance": [
                "登录→带 token 访问→越权 403 全链路通过",
                "结果写入 G1 / 评测报告",
            ],
            "gate": {"metric": "authE2E", "op": "==", "value": 1},
        },
        {
            "key": "persistence_retention",
            "title": "Run / 审批 / 指标落库与保留策略",
            "executor": "code",
            "risk": "medium",
            "keywords": ("落库", "保留策略", "持久化"),
            "acceptance": [
                "Run / 审批 / 指标写入数据库",
                "定义保留周期与清理任务",
            ],
        },
    ],
    "G3": [
        {
            "key": "generic_planner",
            "title": "通用任务规划器",
            "executor": "code",
            "risk": "high",
            "keywords": ("通用规划", "任务拆解", "规划器"),
            "acceptance": [
                "非 Architect 任务也能产出可执行计划",
                "计划包含依赖、验收与回滚点",
            ],
            "gate": {
                "metric": "genericPlannerCases",
                "op": ">=",
                "value": 3,
            },
        },
        {
            "key": "plan_cost",
            "title": "计划级成本 / 质量协商",
            "executor": "code",
            "risk": "medium",
            "keywords": ("成本", "协商", "质量档"),
            "acceptance": [
                "计划阶段可选择成本 / 质量档位",
                "选择结果写入契约与运行记录",
            ],
        },
        {
            "key": "a2a_runtime_gate",
            "title": "A2A 允许矩阵运行时门禁",
            "executor": "code",
            "risk": "medium",
            "keywords": ("a2a", "允许矩阵", "门禁"),
            "acceptance": [
                "越权 A2A 边被运行时拒绝",
                "拒绝事件写入审计台账",
            ],
            "depends_on": ("decision_audit_unify",),
            "gate": {
                "metric": "a2aViolationsBlocked",
                "op": ">=",
                "value": 1,
            },
        },
    ],
    "G4": [
        {
            "key": "recall_eval",
            "title": "RAG 召回评估",
            "executor": "eval",
            "risk": "medium",
            "keywords": ("召回",),
            "acceptance": [
                "固定 query 集输出 Recall@K / MRR",
                "与上一版本对比并标注退化",
            ],
            "gate": {"metric": "recallAtK", "op": ">=", "value": 0.8},
        },
        {
            "key": "memory_decay",
            "title": "记忆冲突与衰减策略",
            "executor": "code",
            "risk": "medium",
            "keywords": ("衰减", "冲突", "过期"),
            "acceptance": [
                "过期记忆自动降权或淘汰",
                "冲突消解结果可追溯",
            ],
        },
        {
            "key": "memory_decision_ledger",
            "title": "记忆冲突决策接入统一台账",
            "executor": "code",
            "risk": "low",
            "keywords": ("记忆", "台账"),
            "acceptance": [
                "记忆冲突决策写入统一决策台账",
                "可按项目 / 租户追溯",
            ],
        },
    ],
    "G5": [
        {
            "key": "platform_otel",
            "title": "平台自身接入 OTel Span",
            "executor": "code",
            "risk": "medium",
            "keywords": ("otel", "span", "trace"),
            "acceptance": [
                "BFF → AI Core → 沙盒链路可在 Collector 查看",
                "关键节点带 traceId",
            ],
            "gate": {"metric": "otelSpans", "op": ">=", "value": 1},
        },
        {
            "key": "alerting",
            "title": "告警通道与阈值",
            "executor": "code",
            "risk": "low",
            "keywords": ("告警", "通知"),
            "acceptance": [
                "熔断或错误率超阈值触发通知",
                "告警包含 traceId 与处理建议",
            ],
        },
        {
            "key": "regression_compare",
            "title": "自动回归对比",
            "executor": "code",
            "risk": "medium",
            "keywords": ("回归", "对比"),
            "acceptance": [
                "每次评测自动与上一版本对比",
                "退化项阻塞发布并生成任务",
            ],
        },
    ],
    "G6": [
        {
            "key": "decision_audit_unify",
            "title": "统一决策协议与审计台账",
            "executor": "code",
            "risk": "low",
            "keywords": ("决策", "协议", "审计", "a2a"),
            "acceptance": [
                "所有 HITL 决策写入同一台账",
                "台账可按 Run / 项目回溯",
            ],
        },
        {
            "key": "collaboration_bridge_gate",
            "title": "协作 bridge 接入 A2A 运行时门禁",
            "executor": "code",
            "risk": "medium",
            "keywords": ("bridge", "绕过"),
            "acceptance": [
                "build_feedback 入口经过同一允许矩阵校验",
                "越权调用被拒并写入决策台账",
            ],
            "depends_on": ("decision_audit_unify",),
            "gate": {
                "metric": "a2aViolationsBlocked",
                "op": ">=",
                "value": 1,
            },
        },
    ],
}


def _gap_text(signal: dict[str, Any]) -> str:
    gaps = signal.get("gaps") or []
    return " ".join(str(item) for item in gaps).casefold()


def _infer_executor(gap: str) -> str:
    text = gap.casefold()
    if any(word in text for word in ("评估", "评测", "e2e", "测试", "指标")):
        return "eval"
    if any(word in text for word in ("人工", "复核", "接受率", "评审")):
        return "review"
    return "code"


def _priority(impact: float, executor: str, risk: str) -> int:
    value = impact * 4 + 10 - _RISK_PENALTY.get(risk, 4)
    value += _EXECUTOR_BONUS.get(executor, 0)
    return max(1, min(100, int(round(value))))


def _task_id(goal: str, key: str) -> str:
    safe = re.sub(r"[^a-z0-9_]+", "_", key.casefold()).strip("_")
    return f"task_{goal.casefold()}_{safe}"


def _gap_slug(gap: str) -> str:
    """差距文本转稳定 key；纯中文等非 ASCII 文本用哈希避免全部退化成 gap__。"""
    base = re.sub(r"[^a-z0-9]+", "_", gap.casefold()).strip("_")
    if base:
        return base[:40]
    digest = hashlib.sha1(gap.encode("utf-8")).hexdigest()[:10]
    return f"zh_{digest}"


def decompose_signals(
    signals: Iterable[dict[str, Any]],
    *,
    version: str = "v1",
    source: str = "",
) -> dict[str, Any]:
    """把目标分与差距拆成版本化任务；空信号抛 ValueError。"""
    items = [item for item in signals if isinstance(item, dict)]
    if not items:
        raise ValueError("LOOP_SIGNALS_EMPTY")

    plan_id = new_id("plan")
    created_at = utc_now()
    tasks: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    task_by_key: dict[str, str] = {}

    for signal in items:
        goal = str(signal.get("goalId") or signal.get("goal") or "").upper()
        if not goal:
            continue
        title = str(signal.get("title") or goal)
        score = float(signal.get("score") or 0)
        target = float(signal.get("target") or 90)
        impact = max(0.0, target - score)
        gaps = [str(item) for item in (signal.get("gaps") or []) if str(item).strip()]
        gap_text = _gap_text(signal)
        matched_gaps: set[str] = set()

        for template in TASK_CATALOG.get(goal, []):
            keywords = tuple(str(item).casefold() for item in template["keywords"])
            if not any(word in gap_text for word in keywords):
                continue
            for gap in gaps:
                if any(word in gap.casefold() for word in keywords):
                    matched_gaps.add(gap)
            key = str(template["key"])
            if key in seen_keys:
                continue
            seen_keys.add(key)
            task_id = _task_id(goal, key)
            task_by_key.setdefault(key, task_id)
            executor = str(template.get("executor") or "code")
            risk = str(template.get("risk") or "medium")
            tasks.append(
                {
                    "taskId": task_id,
                    "planId": plan_id,
                    "goalId": goal,
                    "goalTitle": title,
                    "key": key,
                    "title": str(template["title"]),
                    "gap": "；".join(
                        gap
                        for gap in gaps
                        if any(word in gap.casefold() for word in keywords)
                    ),
                    "executor": executor,
                    "risk": risk,
                    "priority": _priority(impact, executor, risk),
                    "dependsOnKeys": list(template.get("depends_on") or ()),
                    "dependsOn": [],
                    "acceptance": list(template.get("acceptance") or ()),
                    "gate": template.get("gate") or None,
                    "evidence": [],
                    "status": "TODO",
                    "attempts": 0,
                    "createdAt": created_at,
                    "updatedAt": created_at,
                }
            )

        for gap in gaps:
            if gap in matched_gaps:
                continue
            key = f"gap_{_gap_slug(gap)}"
            if key in seen_keys:
                continue
            seen_keys.add(key)
            task_id = _task_id(goal, key)
            task_by_key.setdefault(key, task_id)
            executor = _infer_executor(gap)
            tasks.append(
                {
                    "taskId": task_id,
                    "planId": plan_id,
                    "goalId": goal,
                    "goalTitle": title,
                    "key": key,
                    "title": f"关闭差距：{gap[:60]}",
                    "gap": gap,
                    "executor": executor,
                    "risk": "medium",
                    "priority": _priority(impact, executor, "medium"),
                    "dependsOnKeys": [],
                    "dependsOn": [],
                    "acceptance": ["差距关闭，证据写入评测报告"],
                    "gate": None,
                    "evidence": [],
                    "status": "TODO",
                    "attempts": 0,
                    "createdAt": created_at,
                    "updatedAt": created_at,
                }
            )

    # 依赖只保留计划内真实存在的任务；缺失依赖直接丢弃，避免任务永久不可达。
    for task in tasks:
        task["dependsOn"] = [
            task_by_key[key] for key in task["dependsOnKeys"] if key in task_by_key
        ]

    tasks.sort(key=lambda item: (-item["priority"], item["risk"], item["taskId"]))
    by_goal: dict[str, int] = {}
    by_executor: dict[str, int] = {}
    for task in tasks:
        by_goal[task["goalId"]] = by_goal.get(task["goalId"], 0) + 1
        by_executor[task["executor"]] = by_executor.get(task["executor"], 0) + 1

    return {
        "planId": plan_id,
        "version": version,
        "source": source,
        "createdAt": created_at,
        "signals": items,
        "tasks": tasks,
        "summary": {
            "taskCount": len(tasks),
            "byGoal": by_goal,
            "byExecutor": by_executor,
        },
    }


__all__ = ["TASK_CATALOG", "decompose_signals"]
