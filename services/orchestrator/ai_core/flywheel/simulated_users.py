"""模拟用户：没有真实 trace 时的冷启动需求与澄清数据。

边界（设计文档 23 第 4 节）：

* 只用于稳定回归与冷启动，不能回答“用户是否愿意用”；
* 生成过程完全确定性（同 seed 同结果），断言不依赖模型自评；
* 输出显式标注 ``source=simulated``，与真实 trace 数据集隔离。

可选接入 ``llm_generator``：调用方传入一个纯函数把 case 变体化，
用于多模型交叉；默认不调用任何模型，保证离线可跑。
"""

from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass
from typing import Any, Callable, Iterable, Sequence

from ai_core.flywheel.models import DATASET_SOURCES


@dataclass(frozen=True)
class Persona:
    id: str
    role: str
    domain: str
    goal: str
    constraints: tuple[str, ...]
    tech_level: str
    scenarios: tuple[str, ...]
    expected_capabilities: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


DEFAULT_PERSONAS: tuple[Persona, ...] = (
    Persona(
        id="persona_ops",
        role="行政运营专员",
        domain="工单与资产管理",
        goal="把纸质登记改成可追踪的在线工单，并按资产编号查询历史",
        constraints=("不能停机迁移历史数据", "一线用户不会看技术文档"),
        tech_level="中等",
        scenarios=(
            "报修工单从提交到关闭需要可追踪的状态流转",
            "资产台账要能按部门与编号筛选，并导出月度报表",
        ),
        expected_capabilities=("工单状态流转", "资产筛选与导出", "角色权限"),
    ),
    Persona(
        id="persona_finance",
        role="财务专员",
        domain="报销与发票",
        goal="员工在线上传发票与报销单，财务按审批流复核",
        constraints=("发票必须能回读原件", "金额与抬头需要校验"),
        tech_level="较高",
        scenarios=(
            "报销单提交后按金额分级审批，驳回要写明原因",
            "发票上传后按抬头与金额自动汇总到月报",
        ),
        expected_capabilities=("文件上传与回读", "多级审批", "金额汇总"),
    ),
    Persona(
        id="persona_field",
        role="外勤工程师",
        domain="巡检与影像",
        goal="在现场用手机拍照上传巡检记录，并在位置视图查看点位",
        constraints=("弱网环境可重试", "定位可以手动修正"),
        tech_level="一般",
        scenarios=(
            "巡检点位在位置视图中展示，异常点位需要高亮",
            "现场照片按点位归档，支持按时间回看",
        ),
        expected_capabilities=("点位视图", "影像上传", "失败重试"),
    ),
    Persona(
        id="persona_admin",
        role="业务管理员",
        domain="权限与审计",
        goal="给不同角色分配读写权限，并查看关键操作审计记录",
        constraints=("普通用户不能看到其他部门数据", "审计记录只追加不可改"),
        tech_level="较高",
        scenarios=(
            "新员工入职后按角色批量开通权限，离职立即回收",
            "管理员可按时间与操作人检索审计记录并导出",
        ),
        expected_capabilities=("RBAC", "租户隔离", "审计查询与导出"),
    ),
)

CLARIFICATION_DEFAULTS: dict[str, str] = {
    "database": "MySQL 8",
    "auth": "JWT + RBAC",
    "upload": "multipart 上传并回读校验",
    "pages": "列表 + 表单 + 详情",
    "export": "CSV 导出",
}


def _digest(*parts: Any) -> bytes:
    raw = "|".join(str(part) for part in parts).encode("utf-8")
    return hashlib.sha256(raw).digest()


def _pick(options: Sequence[str], *parts: Any) -> str:
    return options[_digest(*parts)[0] % len(options)]


def generate_requirement(
    persona: Persona,
    index: int = 0,
    *,
    seed: int = 42,
) -> dict[str, Any]:
    """按角色生成一条确定性需求，含验收标准与澄清回答。"""
    scenario = _pick(persona.scenarios, seed, persona.id, index)
    title = f"{persona.domain}·{persona.expected_capabilities[0]}"
    statement = (
        f"我是{persona.role}，负责{persona.domain}。当前需求是：{scenario}。"
        f"目标是{persona.goal}。约束：{'；'.join(persona.constraints)}。"
    )
    criteria = [
        f"提供{capability}，并有可验证的页面或接口行为"
        for capability in persona.expected_capabilities
    ]
    criteria.append("关键写操作需要角色权限校验，未授权返回 401/403")
    criteria.append("列表与详情在刷新后仍能读回已写入的数据")

    clarifications = dict(CLARIFICATION_DEFAULTS)
    clarifications["tech_level"] = persona.tech_level
    if persona.domain == "巡检与影像":
        clarifications["map"] = "点位视图 + 手动修正"
    if persona.domain == "发票与报销":
        clarifications["audit"] = "审批留痕"

    return {
        "title": title,
        "statement": statement,
        "actor": persona.role,
        "constraints": list(persona.constraints),
        "clarifications": clarifications,
        "expectedCapabilities": list(persona.expected_capabilities),
    }


def build_simulated_cases(
    personas: Iterable[Persona] | None = None,
    *,
    per_persona: int = 1,
    seed: int = 42,
    llm_generator: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """生成模拟用例；可选 ``llm_generator`` 产生交叉模型变体。

    ``llm_generator`` 只接收单个 case 的 ``input``，返回要覆盖的字段；
    结果仍标注 ``source=simulated``，并记录 ``generator`` 名称，便于
    隔离真实 trace 与模拟数据。
    """
    selected = tuple(personas) if personas is not None else DEFAULT_PERSONAS
    if not selected:
        raise ValueError("至少需要一个 persona")
    count = max(1, int(per_persona))
    cases: list[dict[str, Any]] = []
    for persona in selected:
        for index in range(count):
            requirement = generate_requirement(persona, index, seed=seed)
            if llm_generator is not None:
                variant = llm_generator(dict(requirement)) or {}
                for key in ("title", "statement"):
                    if isinstance(variant.get(key), str) and variant[key].strip():
                        requirement[key] = variant[key].strip()
                requirement["generator"] = getattr(llm_generator, "__name__", "custom")
            cases.append(
                {
                    "id": f"sim_{persona.id}_{index + 1}",
                    "input": requirement,
                    "expected": {
                        "acceptanceCriteria": [
                            f"提供{capability}，并有可验证的页面或接口行为"
                            for capability in persona.expected_capabilities
                        ]
                        + ["关键写操作需要角色权限校验，未授权返回 401/403"],
                        "mustInclude": list(persona.expected_capabilities),
                    },
                    "source": "simulated",
                    "tags": [persona.role, persona.domain],
                    "metadata": {
                        "personaId": persona.id,
                        "role": persona.role,
                        "domain": persona.domain,
                        "seed": seed,
                    },
                }
            )
    return cases


def summarize_coverage(cases: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """数据集来源与角色覆盖摘要，供闸门与看板使用。"""
    sources: dict[str, int] = {}
    personas: dict[str, int] = {}
    for case in cases:
        source = str(case.get("source") or "unknown")
        if source not in DATASET_SOURCES:
            source = "unknown"
        sources[source] = sources.get(source, 0) + 1
        persona = str((case.get("metadata") or {}).get("personaId") or "none")
        personas[persona] = personas.get(persona, 0) + 1
    return {
        "total": len(cases),
        "sources": sources,
        "personas": personas,
        "hasSimulated": sources.get("simulated", 0) > 0,
    }


__all__ = [
    "CLARIFICATION_DEFAULTS",
    "DEFAULT_PERSONAS",
    "Persona",
    "build_simulated_cases",
    "generate_requirement",
    "summarize_coverage",
]
