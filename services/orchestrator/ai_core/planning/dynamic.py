"""复杂任务的动态拆解。

固定模板适合常见任务，但跨模块、跨阶段的复杂任务往往需要按实际
上下文决定步骤。这里让模型只负责“提出步骤”，依赖关系、验收项与
回滚点仍由应用层校验；模型输出不合法时回退到确定性模板，并在
计划中明确标注 ``decomposition``，避免把兜底结果伪装成模型规划。
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from ai_core.flywheel.models import new_id, utc_now
from ai_core.planning.generic import (
    PlanningError,
    build_generic_plan,
    infer_task_kind,
    validate_generic_plan,
)
from ai_core.ports.model import ModelClient, ModelClientError

logger = logging.getLogger(__name__)

_MAX_STEPS = 8
_MIN_STEPS = 2
_CODE_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL)

_SYSTEM_PROMPT = """你是资深工程负责人，负责把复杂工程任务拆成可执行步骤。
只输出一个 JSON 对象，不要输出 Markdown 说明。字段要求：
{
  "steps": [
    {
      "title": "步骤标题",
      "executor": "code|eval|ops|review",
      "risk": "low|medium|high",
      "acceptance": ["可验证的验收项"],
      "rollback": {"action": "回滚动作", "point": "回滚点标识"},
      "dependsOn": ["前置步骤标题或 stepId，可为空"]
    }
  ]
}
要求：2 到 8 个步骤；每步必须有验收项与回滚动作；依赖必须指向已出现的
步骤且不能成环；只读分析步骤的回滚 point 用 none。"""


def _repair_json_text(raw: str) -> str:
    """修正常见的“类 JSON”输出：尾逗号、单引号键、JS 字面量。"""
    text = re.sub(r",\s*([}\]])", r"\1", raw)
    text = re.sub(r"(?<![\w\"'])'([^'\n]*)'(?=\s*[:,\]}])", r'"\1"', text)
    text = re.sub(r"\btrue\b", "True", text)
    text = re.sub(r"\bfalse\b", "False", text)
    text = re.sub(r"\bnull\b", "None", text)
    return text


def _extract_json(text: str) -> dict[str, Any]:
    raw = str(text or "").strip()
    match = _CODE_FENCE_RE.search(raw)
    if match:
        raw = match.group(1).strip()
    if not raw.startswith("{"):
        start = raw.find("{")
        end = raw.rfind("}")
        if start >= 0 and end > start:
            raw = raw[start : end + 1]
    try:
        payload = json.loads(raw)
    except (ValueError, TypeError) as exc:
        # 模型偶尔输出 Python / JS 风格的引号或尾逗号；做一次宽松修复。
        try:
            import ast

            repaired = _repair_json_text(raw)
            payload = ast.literal_eval(repaired)
            if not isinstance(payload, dict):
                raise ValueError("顶层不是对象")
        except (ValueError, TypeError, SyntaxError) as repair_exc:
            raise PlanningError(
                "PLANNER_DYNAMIC_JSON_INVALID",
                f"模型输出不是合法 JSON：{exc}",
                502,
            ) from repair_exc
    if not isinstance(payload, dict):
        raise PlanningError(
            "PLANNER_DYNAMIC_JSON_INVALID", "模型输出必须是 JSON 对象", 502
        )
    return payload


def _normalize_steps(payload: dict[str, Any]) -> list[dict[str, Any]]:
    raw_steps = payload.get("steps")
    if not isinstance(raw_steps, list) or not raw_steps:
        raise PlanningError("PLANNER_DYNAMIC_STEPS_MISSING", "模型输出缺少 steps", 502)
    steps: list[dict[str, Any]] = []
    id_map: dict[str, str] = {}
    for index, item in enumerate(raw_steps[:_MAX_STEPS], start=1):
        if not isinstance(item, dict):
            raise PlanningError(
                "PLANNER_DYNAMIC_STEP_INVALID", f"第 {index} 个步骤不是对象", 502
            )
        title = str(item.get("title") or "").strip()
        if not title:
            raise PlanningError(
                "PLANNER_DYNAMIC_STEP_INVALID", f"第 {index} 个步骤缺少标题", 502
            )
        step_id = str(item.get("stepId") or "").strip() or f"step_{index}"
        if step_id in id_map.values():
            step_id = f"step_{index}"
        raw_key = str(item.get("key") or title)
        id_map[raw_key] = step_id
        id_map[str(item.get("stepId") or "")] = step_id
        acceptance = [
            str(value).strip()
            for value in item.get("acceptance") or []
            if str(value).strip()
        ]
        if not acceptance:
            acceptance = ["完成并记录可验证结果"]
        rollback = item.get("rollback")
        if not isinstance(rollback, dict):
            rollback = {}
        point = str(rollback.get("point") or "").strip() or "pre_step"
        action = str(rollback.get("action") or "").strip() or "revert 提交"
        executor = str(item.get("executor") or "code").strip().lower()
        if executor not in {"code", "eval", "ops", "review"}:
            executor = "code"
        risk = str(item.get("risk") or "medium").strip().lower()
        if risk not in {"low", "medium", "high"}:
            risk = "medium"
        steps.append(
            {
                "stepId": step_id,
                "title": title,
                "executor": executor,
                "risk": risk,
                "dependsOn_raw": item.get("dependsOn") or [],
                "acceptance": acceptance,
                "rollback": {"action": action, "point": point},
            }
        )
    if len(steps) < _MIN_STEPS:
        raise PlanningError(
            "PLANNER_DYNAMIC_STEPS_MISSING",
            f"复杂任务至少需要 {_MIN_STEPS} 个步骤",
            502,
        )
    # 依赖只保留已出现的步骤，模型偶尔会引用尚未出现的标题。
    known: dict[str, str] = {}
    for step in steps:
        known[step["title"]] = step["stepId"]
    for step in steps:
        deps: list[str] = []
        for dep in step.pop("dependsOn_raw") or []:
            key = str(dep).strip()
            target = known.get(key) or id_map.get(key)
            if target and target != step["stepId"] and target not in deps:
                deps.append(target)
        step["dependsOn"] = deps
    return steps


def _generate_steps(
    client: ModelClient,
    human: str,
) -> list[dict[str, Any]]:
    """调用模型拆解；结构不合法时用更严格提示重试一次。"""
    last_error: Exception | None = None
    prompt = human
    for attempt in range(2):
        try:
            raw = client.generate_json("planner", _SYSTEM_PROMPT, prompt)
            return _normalize_steps(_extract_json(raw))
        except (PlanningError, ValueError) as exc:
            last_error = exc
            logger.warning("动态拆解输出不合法（第 %s 次）：%s", attempt + 1, exc)
            prompt = (
                human
                + "\n\n上一次输出不是严格合法的 JSON（括号或引号不匹配）。"
                + "请重新输出一个完整、合法、可直接 json.loads 的对象，"
                + "不要省略任何括号，不要输出 JSON 之外的文字。"
            )
    raise PlanningError(
        "PLANNER_DYNAMIC_JSON_INVALID",
        f"模型连续两次输出非法计划：{last_error}",
        502,
    )


def build_dynamic_plan(
    request: dict[str, Any],
    *,
    client: ModelClient | None = None,
) -> dict[str, Any]:
    """优先用模型拆解；任何一步失败都回退到确定性模板并标注原因。"""
    template = build_generic_plan(request)
    if client is None:
        try:
            from ai_core.adapters.model.deepseek import DeepSeekClient

            client = DeepSeekClient()
        except Exception as exc:  # noqa: BLE001 - 配置缺失时确定性兜底
            template["decomposition"] = "template"
            template["fallbackReason"] = f"model_unavailable: {exc}"
            return template

    human = json.dumps(
        {
            "title": template["title"],
            "objective": template["objective"],
            "kind": template["kind"],
            "constraints": template["constraints"],
            "artifacts": template["artifacts"],
        },
        ensure_ascii=False,
    )
    try:
        steps = _generate_steps(client, human)
    except (PlanningError, ModelClientError, ValueError) as exc:
        logger.warning("动态拆解失败，回退模板计划：%s", exc)
        template["decomposition"] = "template_fallback"
        template["fallbackReason"] = str(exc)[:300]
        return template

    plan: dict[str, Any] = {
        "planId": new_id("gplan"),
        "taskId": template["taskId"],
        "title": template["title"],
        "objective": template["objective"],
        "kind": infer_task_kind(
            f"{template.get('kind', '')} {template['title']} {template['objective']}"
        ),
        "constraints": template["constraints"],
        "artifacts": template["artifacts"],
        "steps": steps,
        "dependencies": [
            {"from": step["stepId"], "to": dep, "kind": "finish_to_start"}
            for step in steps
            for dep in step["dependsOn"]
        ],
        "acceptance": ["所有步骤验收项均通过", "回滚点可在失败时独立执行"]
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
        "decomposition": "model",
    }
    issues = validate_generic_plan(plan)
    if issues:
        logger.warning("动态计划未通过校验，回退模板：%s", issues[:3])
        template["decomposition"] = "template_fallback"
        template["fallbackReason"] = "；".join(issues[:3])
        return template
    return plan
