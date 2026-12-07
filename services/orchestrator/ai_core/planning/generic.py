"""通用任务规划器：把任意工程任务拆成可执行、可回滚的步骤。

与 Architect 的契约规划不同，本模块不假设“生成一个应用”，而是面向
日常工程任务（修 bug、加接口、做迁移、跑评测、上线运维）。输出计划必须
包含依赖、验收标准与回滚点，供飞轮 / CI / 人工共同消费。

规划是确定性的：同一输入得到同一计划，不调用 LLM。复杂任务可以由上层
Agent 补充步骤，但不能绕过 ``validate_generic_plan`` 的完整性校验。
"""

from __future__ import annotations

import re
from typing import Any, Iterable

from ai_core.flywheel.models import new_id, utc_now

# 计划种类：keys 只用于归一化用户输入。
KIND_ALIASES: dict[str, tuple[str, ...]] = {
    "code_feature": ("feature", "功能", "接口", "api", "新增", "开发"),
    "bugfix": ("bug", "缺陷", "修复", "故障", "报错"),
    "migration": ("migration", "迁移", "schema", "ddl", "数据库变更"),
    "evaluation": ("eval", "评测", "评估", "指标", "benchmark", "回归"),
    "refactor": ("重构", "refactor", "治理", "清理"),
    "ops": ("运维", "部署", "发布", "告警", "ops", "release"),
    "analysis": ("调研", "分析", "选型", "research", "方案"),
}

# 每一步都带验收与回滚；没有回滚动作的步骤不允许进入计划。
TEMPLATES: dict[str, list[dict[str, Any]]] = {
    "code_feature": [
        {
            "key": "inspect",
            "title": "确认现状与改动边界",
            "executor": "code",
            "acceptance": ["列出受影响模块与调用点", "明确不改动的范围"],
            "rollback": {"action": "无需回滚（只读分析）", "point": "none"},
            "risk": "low",
        },
        {
            "key": "implement",
            "title": "实现功能与单元测试",
            "executor": "code",
            "acceptance": ["核心路径有自动化测试", "接口契约与错误码确定"],
            "rollback": {"action": "revert 提交", "point": "pre_implement"},
            "risk": "medium",
        },
        {
            "key": "verify",
            "title": "定向测试与回归",
            "executor": "eval",
            "acceptance": ["新增测试通过", "受影响的既有测试通过"],
            "rollback": {"action": "回到 pre_implement 提交", "point": "pre_implement"},
            "risk": "medium",
        },
        {
            "key": "release",
            "title": "发布或合并并记录",
            "executor": "ops",
            "acceptance": ["变更记录写入台账", "可观测指标已就绪"],
            "rollback": {"action": "按发布单回滚", "point": "release"},
            "risk": "high",
        },
    ],
    "bugfix": [
        {
            "key": "reproduce",
            "title": "稳定复现并记录输入",
            "executor": "code",
            "acceptance": ["有最小复现用例", "记录失败日志 / traceId"],
            "rollback": {"action": "无需回滚（只读复现）", "point": "none"},
            "risk": "low",
        },
        {
            "key": "locate",
            "title": "定位根因",
            "executor": "code",
            "acceptance": ["根因与证据写入问题记录", "排除同类缺陷"],
            "rollback": {"action": "无需回滚（只读分析）", "point": "none"},
            "risk": "low",
        },
        {
            "key": "fix",
            "title": "修复并补回归用例",
            "executor": "code",
            "acceptance": ["复现用例转为通过", "回归用例可重复执行"],
            "rollback": {"action": "revert 修复提交", "point": "pre_fix"},
            "risk": "medium",
        },
        {
            "key": "verify",
            "title": "验证修复与影响面",
            "executor": "eval",
            "acceptance": ["修复用例通过", "相关回归集无退化"],
            "rollback": {"action": "回到 pre_fix 提交", "point": "pre_fix"},
            "risk": "medium",
        },
    ],
    "migration": [
        {
            "key": "inventory",
            "title": "盘点现有 schema 与数据量",
            "executor": "code",
            "acceptance": ["列出受影响表 / 索引 / 数据量", "确认迁移窗口"],
            "rollback": {"action": "无需回滚（只读盘点）", "point": "none"},
            "risk": "low",
        },
        {
            "key": "backup",
            "title": "备份与回滚脚本",
            "executor": "ops",
            "acceptance": ["备份可恢复演练通过", "回滚脚本已评审"],
            "rollback": {"action": "使用备份恢复", "point": "pre_migration"},
            "risk": "high",
        },
        {
            "key": "dry_run",
            "title": "在影子库 / 空库演练",
            "executor": "eval",
            "acceptance": ["空库可一键迁移到最新", "重复执行幂等"],
            "rollback": {"action": "丢弃影子库", "point": "dry_run"},
            "risk": "medium",
        },
        {
            "key": "apply",
            "title": "正式执行迁移",
            "executor": "ops",
            "acceptance": ["migration 历史记录成功", "关键表行数符合预期"],
            "rollback": {"action": "执行回滚脚本或恢复备份", "point": "pre_migration"},
            "risk": "high",
        },
        {
            "key": "verify",
            "title": "迁移后校验",
            "executor": "eval",
            "acceptance": ["读写冒烟通过", "旧版本应用仍可启动或已下线"],
            "rollback": {"action": "回滚到备份", "point": "pre_migration"},
            "risk": "medium",
        },
    ],
    "evaluation": [
        {
            "key": "metrics",
            "title": "定义指标与通过阈值",
            "executor": "review",
            "acceptance": ["指标可计算且口径固定", "阈值与回退条件写入计划"],
            "rollback": {"action": "调整阈值需记录原因", "point": "metrics"},
            "risk": "low",
        },
        {
            "key": "dataset",
            "title": "准备固定评测集",
            "executor": "eval",
            "acceptance": ["数据集版本化", "样例覆盖主要路径与边界"],
            "rollback": {"action": "切回上一数据集版本", "point": "dataset"},
            "risk": "medium",
        },
        {
            "key": "run",
            "title": "执行评测并留档",
            "executor": "eval",
            "acceptance": ["原始结果落盘", "包含 P50 / P95 等分布指标"],
            "rollback": {"action": "丢弃本次结果重跑", "point": "pre_run"},
            "risk": "medium",
        },
        {
            "key": "compare",
            "title": "与基线对比并给出结论",
            "executor": "review",
            "acceptance": [
                "与基线对比并标注退化项",
                "退化项阻塞发布",
                "结论写入报告",
            ],
            "rollback": {"action": "回到上一基线版本", "point": "baseline"},
            "risk": "low",
        },
    ],
    "refactor": [
        {
            "key": "scope",
            "title": "划定重构范围与不变量",
            "executor": "code",
            "acceptance": ["行为不变量清单确认", "受影响调用点列全"],
            "rollback": {"action": "无需回滚（只读分析）", "point": "none"},
            "risk": "low",
        },
        {
            "key": "characterize",
            "title": "补特征测试锁定现状",
            "executor": "eval",
            "acceptance": ["重构前行为有测试保护", "测试全部通过"],
            "rollback": {"action": "revert 测试提交", "point": "pre_refactor"},
            "risk": "medium",
        },
        {
            "key": "refactor",
            "title": "小步重构",
            "executor": "code",
            "acceptance": ["每步可独立提交", "对外行为不变"],
            "rollback": {"action": "按提交逐步 revert", "point": "pre_refactor"},
            "risk": "medium",
        },
        {
            "key": "verify",
            "title": "回归并移除旧路径",
            "executor": "eval",
            "acceptance": ["全量相关测试通过", "死代码 / 兼容层已清理"],
            "rollback": {"action": "回到 pre_refactor", "point": "pre_refactor"},
            "risk": "medium",
        },
    ],
    "ops": [
        {
            "key": "assess",
            "title": "评估变更影响与窗口",
            "executor": "review",
            "acceptance": ["影响面与值班人确认", "变更窗口已批准"],
            "rollback": {"action": "取消变更", "point": "none"},
            "risk": "low",
        },
        {
            "key": "prepare",
            "title": "准备配置与回滚预案",
            "executor": "ops",
            "acceptance": ["配置差异可审计", "回滚步骤可执行"],
            "rollback": {"action": "恢复旧配置", "point": "pre_change"},
            "risk": "medium",
        },
        {
            "key": "execute",
            "title": "执行变更",
            "executor": "ops",
            "acceptance": ["变更记录写入台账", "关键指标实时可见"],
            "rollback": {"action": "执行回滚预案", "point": "pre_change"},
            "risk": "high",
        },
        {
            "key": "verify",
            "title": "变更后观察与收尾",
            "executor": "eval",
            "acceptance": ["错误率 / 延迟在阈值内", "告警静默且结论留档"],
            "rollback": {"action": "回滚到 pre_change", "point": "pre_change"},
            "risk": "medium",
        },
    ],
    "analysis": [
        {
            "key": "question",
            "title": "明确问题与决策标准",
            "executor": "review",
            "acceptance": ["问题边界与成功标准明确", "列出备选方案"],
            "rollback": {"action": "无需回滚（只读分析）", "point": "none"},
            "risk": "low",
        },
        {
            "key": "collect",
            "title": "收集证据与约束",
            "executor": "code",
            "acceptance": ["证据来源可追溯", "关键约束有数据支撑"],
            "rollback": {"action": "无需回滚（只读分析）", "point": "none"},
            "risk": "low",
        },
        {
            "key": "recommend",
            "title": "形成结论与建议",
            "executor": "review",
            "acceptance": ["结论与证据一致", "给出取舍与风险"],
            "rollback": {"action": "撤销结论并重评", "point": "analysis"},
            "risk": "low",
        },
    ],
}

_DEFAULT_KIND = "code_feature"
# 关键词命中数相同时，优先更具体的任务类型：例如“迁移新增字段”同时
# 命中 migration 与 code_feature，应判为迁移而不是普通功能开发。
_KIND_SPECIFICITY = {
    kind: index
    for index, kind in enumerate(
        (
            "migration",
            "bugfix",
            "evaluation",
            "refactor",
            "ops",
            "analysis",
            "code_feature",
        )
    )
}


class PlanningError(Exception):
    """规划 / 协商失败；由 API 层翻译为统一错误信封。"""

    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def infer_task_kind(text: str) -> str:
    """按关键词推断任务种类；无法判断时按功能开发处理。"""
    lowered = str(text or "").casefold()
    best_kind = _DEFAULT_KIND
    best_hits = 0
    for kind, keywords in KIND_ALIASES.items():
        hits = sum(1 for keyword in keywords if keyword in lowered)
        if hits > best_hits or (
            hits > 0
            and hits == best_hits
            and _KIND_SPECIFICITY[kind]
            < _KIND_SPECIFICITY.get(best_kind, len(_KIND_SPECIFICITY))
        ):
            best_kind = kind
            best_hits = hits
    return best_kind


def _step_id(index: int, key: str) -> str:
    safe = re.sub(r"[^a-z0-9_]+", "_", key.casefold()).strip("_")
    return f"step_{index + 1}_{safe}"


def _normalize_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        value = [value]
    return [str(item).strip() for item in value if str(item).strip()]


def build_generic_plan(request: dict[str, Any]) -> dict[str, Any]:
    """把一项工程任务拆成带依赖 / 验收 / 回滚点的计划。"""
    if not isinstance(request, dict):
        raise PlanningError("PLANNER_REQUEST_INVALID", "计划请求必须是对象")
    title = str(request.get("title") or "").strip()
    objective = str(request.get("objective") or "").strip()
    if not title and not objective:
        raise PlanningError("PLANNER_TITLE_REQUIRED", "任务标题或目标不能为空")
    title = title or objective[:80]
    objective = objective or title

    kind = str(request.get("kind") or "").strip().casefold()
    if kind and kind not in TEMPLATES:
        # 允许中文 / 同义词入参，但输出只保留稳定枚举。
        kind = infer_task_kind(kind)
    if not kind:
        kind = infer_task_kind(f"{title} {objective}")

    constraints = _normalize_list(request.get("constraints"))
    artifacts = _normalize_list(request.get("artifacts"))

    steps: list[dict[str, Any]] = []
    previous_ids: list[str] = []
    for index, template in enumerate(TEMPLATES[kind]):
        step_id = _step_id(index, template["key"])
        acceptance = list(template.get("acceptance") or ())
        for constraint in constraints:
            acceptance.append(f"满足约束：{constraint}")
        if artifacts and index == len(TEMPLATES[kind]) - 1:
            acceptance.append("交付物：" + "、".join(artifacts))
        steps.append(
            {
                "stepId": step_id,
                "title": template["title"],
                "executor": template["executor"],
                "risk": template["risk"],
                "dependsOn": list(previous_ids),
                "acceptance": acceptance,
                "rollback": dict(template["rollback"]),
            }
        )
        previous_ids = [step_id]

    plan = {
        "planId": new_id("gplan"),
        "taskId": str(request.get("taskId") or new_id("gtask")),
        "title": title,
        "objective": objective,
        "kind": kind,
        "constraints": constraints,
        "artifacts": artifacts,
        "steps": steps,
        "dependencies": [
            {"from": step["stepId"], "to": dep, "kind": "finish_to_start"}
            for step in steps
            for dep in step["dependsOn"]
        ],
        "acceptance": [
            "所有步骤验收项均通过",
            "回滚点可在失败时独立执行",
        ]
        + [
            f"步骤 {step['stepId']} 可回滚到 {step['rollback']['point']}"
            for step in steps
        ],
        "rollbackPoints": [
            {
                "stepId": step["stepId"],
                "point": step["rollback"]["point"],
                "action": step["rollback"]["action"],
            }
            for step in steps
            if step["rollback"]["point"] != "none"
        ],
        "createdAt": utc_now(),
        "status": "PLANNED",
    }
    issues = validate_generic_plan(plan)
    if issues:
        raise PlanningError(
            "PLANNER_PLAN_INVALID",
            "计划不完整：" + "；".join(issues[:5]),
            500,
        )
    return plan


def validate_generic_plan(plan: dict[str, Any]) -> list[str]:
    """返回计划问题列表；空列表表示可执行。

    校验目标：步骤非空、ID 唯一、依赖存在且无环、每个步骤都有验收与
    回滚点、至少存在一个真正的回滚动作。
    """
    issues: list[str] = []
    steps = plan.get("steps")
    if not isinstance(steps, list) or not steps:
        return ["计划没有任何步骤"]

    ids: list[str] = []
    for index, step in enumerate(steps):
        if not isinstance(step, dict):
            issues.append(f"第 {index + 1} 步不是对象")
            continue
        step_id = str(step.get("stepId") or "").strip()
        if not step_id:
            issues.append(f"第 {index + 1} 步缺少 stepId")
        ids.append(step_id)
        if not _normalize_list(step.get("acceptance")):
            issues.append(f"{step_id or index} 缺少验收标准")
        rollback = step.get("rollback")
        if (
            not isinstance(rollback, dict)
            or not str(rollback.get("point") or "").strip()
        ):
            issues.append(f"{step_id or index} 缺少回滚点")
        elif not str(rollback.get("action") or "").strip():
            issues.append(f"{step_id or index} 缺少回滚动作")

    duplicates = {item for item in ids if ids.count(item) > 1}
    for item in sorted(duplicates):
        issues.append(f"stepId 重复：{item}")

    known = set(ids)
    graph: dict[str, list[str]] = {}
    for step in steps:
        if not isinstance(step, dict):
            continue
        step_id = str(step.get("stepId") or "")
        deps = [str(dep) for dep in (step.get("dependsOn") or [])]
        for dep in deps:
            if dep not in known:
                issues.append(f"{step_id} 依赖不存在的步骤 {dep}")
        graph[step_id] = deps

    # DFS 检测环。
    visiting: set[str] = set()
    visited: set[str] = set()

    def _visit(node: str) -> None:
        if node in visited:
            return
        if node in visiting:
            issues.append(f"依赖存在环：{node}")
            return
        visiting.add(node)
        for dep in graph.get(node, []):
            _visit(dep)
        visiting.discard(node)
        visited.add(node)

    for node in graph:
        _visit(node)

    if not any(
        isinstance(step.get("rollback"), dict)
        and str(step["rollback"].get("point") or "") not in {"", "none"}
        for step in steps
        if isinstance(step, dict)
    ):
        issues.append("计划没有任何真实回滚点")

    return issues


__all__ = [
    "KIND_ALIASES",
    "PlanningError",
    "TEMPLATES",
    "build_generic_plan",
    "infer_task_kind",
    "validate_generic_plan",
]
