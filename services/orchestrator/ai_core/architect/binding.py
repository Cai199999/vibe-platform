"""BACKEND_BINDING 的确定性契约装配。

冻结虚拟树已经确定了页面、组件与字段；后端只需要把组件映射为
表 / 路由 / 交互。标准 CRUD 完全可以用确定性规则完成，避免再花
一分钟以上让模型重写一遍已知事实。

调用方必须在装配后用 ``validate_draft`` 复核；任何字段推断失败都
返回 ``None``，由调用方回退 LLM。
"""

from __future__ import annotations

import re
from typing import Any

from ai_core.architect.llm import ArchitectContext, ContractDraft
from ai_core.domain.architect import (
    ArchitectApiRoute,
    ArchitectComponentInteraction,
    ArchitectImplementationPhase,
    ArchitectTableRelation,
    normalize_database_engine,
)

_COMPONENT_NOISE = {
    "create",
    "list",
    "table",
    "card",
    "metrics",
    "metric",
    "kpi",
    "filter",
    "button",
    "form",
    "detail",
    "panel",
    "record",
    "item",
    "section",
    "summary",
    "action",
}
_CN_ENTITY = {
    "任务": "task",
    "待办": "task",
    "文章": "post",
    "博客": "post",
    "客户": "customer",
    "商品": "product",
    "库存": "stock",
    "报销": "expense",
    "审批": "approval",
    "订单": "order",
    "用户": "user",
    "成员": "member",
    "文件": "file",
    "图片": "image",
    "账单": "bill",
    "记录": "record",
}
_UPDATE_HINTS = (
    "修改",
    "更新",
    "切换",
    "状态",
    "审批",
    "编辑",
    "勾选",
    "update",
    "edit",
)
_DELETE_HINTS = ("删除", "移除", "delete", "remove")
_DETAIL_HINTS = ("详情", "查看", "detail", "view")
_FILTER_HINTS = ("筛选", "搜索", "查询", "过滤", "filter", "search")
_AUTH_HINTS = (
    "登录",
    "登入",
    "注册",
    "鉴权",
    "认证",
    "login",
    "sign in",
    "signin",
    "register",
)
_EXTRA_NOISE = {
    "submit",
    "new",
    "add",
    "edit",
    "update",
    "save",
    "search",
    "bar",
    "modal",
    "dialog",
    "detail",
    "view",
    "in",
    "out",
}


def _snake(value: str) -> str:
    """驼峰转 snake_case；连续大写按一个词处理（SKU -> sku，ID -> id）。"""
    text = str(value or "").strip()
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", text)
    text = re.sub(r"(?<=[A-Z])(?=[A-Z][a-z])", "_", text)
    text = re.sub(r"[^0-9a-zA-Z_]+", "_", text)
    return re.sub(r"_+", "_", text).strip("_").lower()


def _plural(word: str) -> str:
    if not word:
        return "records"
    if word.endswith("y") and len(word) > 1:
        return word[:-1] + "ies"
    if word.endswith("s"):
        return word
    return word + "s"


def _entity_name(components: list[dict[str, Any]]) -> str:
    cn_counts: dict[str, int] = {}
    counts: dict[str, int] = {}
    for component in components:
        raw = str(component.get("name") or "")
        for chinese, english in _CN_ENTITY.items():
            if chinese in raw:
                cn_counts[english] = cn_counts.get(english, 0) + 1
        tokens = re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])", raw)
        for token in tokens:
            key = token.lower()
            if key in _COMPONENT_NOISE or len(key) < 2:
                continue
            counts[key] = counts.get(key, 0) + 1
    if cn_counts:
        return sorted(cn_counts.items(), key=lambda item: (-item[1], item[0]))[0][0]
    if not counts:
        return ""
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))[0][0]


def _column_type(name: str, sample: Any) -> str:
    if isinstance(sample, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", sample):
        return "DATE"
    if isinstance(sample, str) and "T" in sample and sample[:4].isdigit():
        return "DATETIME"
    lowered = name.lower()
    if lowered.endswith("_id"):
        return "BIGINT"
    if lowered.endswith(("at", "date", "time", "timestamp")):
        return "DATETIME"
    if isinstance(sample, bool):
        return "BOOLEAN"
    if isinstance(sample, int):
        return "BIGINT"
    if isinstance(sample, float):
        return "DECIMAL(12,2)"
    return "VARCHAR(255)"


def _ddl(table: str, columns: list[tuple[str, Any]], engine: str) -> str:
    lines: list[str] = []
    for name, sample in columns:
        column = _snake(name)
        if column == "id":
            lines.append("  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY")
            continue
        nullable = "NOT NULL" if column in {"title", "name", "username"} else "NULL"
        lines.append(f"  {column} {_column_type(column, sample)} {nullable}")
    if not any(line.startswith("  id ") for line in lines):
        lines.insert(0, "  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY")
    created = next((line for line in lines if line.startswith("  created_at ")), None)
    if created is None:
        lines.append("  created_at DATETIME NOT NULL")
    suffix = " ENGINE=InnoDB DEFAULT CHARSET=utf8mb4" if engine == "mysql" else ""
    return f"CREATE TABLE {table} (\n" + ",\n".join(lines) + f"\n){suffix};"


def _fields(component: dict[str, Any]) -> list[str]:
    raw = component.get("fields") or component.get("fieldsList") or []
    return [str(item) for item in raw if str(item).strip()]


def _sample(component: dict[str, Any]) -> dict[str, Any]:
    rows = component.get("sampleData") or component.get("sample_data") or []
    if isinstance(rows, list) and rows and isinstance(rows[0], dict):
        return rows[0]
    return {}


def _build_binding_draft_single_entity(
    context: ArchitectContext,
    base_contract: dict[str, Any] | None,
) -> ContractDraft | None:
    """旧版单实体装配；多实体装配失败时作为兜底。"""
    if not base_contract:
        return None
    components = [
        item
        for item in (base_contract.get("components") or [])
        if isinstance(item, dict)
    ]
    if not components:
        return None

    entity = _entity_name(components) or "record"
    table = _plural(_snake(entity)) or "records"

    # 选择字段最完整的列表/卡片组件作为列事实源；指标卡字段少，
    # 不能让它覆盖真正的业务记录列。
    sampled = [item for item in components if _sample(item)]
    preferred = [
        item
        for item in sampled
        if str(item.get("role") or "").lower() in {"list", "table", "card"}
    ]
    pool = preferred or sampled
    if not pool:
        return None
    data_component = max(pool, key=lambda item: len(_sample(item)))
    sample = _sample(data_component)
    columns = list(sample.items())
    if not columns:
        return None

    slots = dict(context.slots or {})
    engine = (
        normalize_database_engine(
            slots.get("database.engine")
            or base_contract.get("databaseEngine")
            or "mysql"
        )
        or "mysql"
    )
    flows = str(slots.get("business.key_flows") or "创建、查询与更新业务记录")

    filter_components = [
        item
        for item in components
        if str(item.get("role") or "").lower() == "form"
        and ("筛选" in str(item.get("name") or "") + str(item.get("description") or ""))
    ]
    create_components = [
        item
        for item in components
        if str(item.get("role") or "").lower() == "form"
        and item not in filter_components
    ]
    text_blob = " ".join(
        f"{item.get('name') or ''} {item.get('description') or ''}"
        for item in components
    )
    list_components = [
        item
        for item in components
        if str(item.get("role") or "").lower() in {"list", "table", "card"}
    ]

    collection = f"/api/v1/{table}"
    routes: list[ArchitectApiRoute] = []
    query_fields = [field for item in filter_components for field in _fields(item)]
    routes.append(
        ArchitectApiRoute(
            method="GET",
            path=collection,
            request="查询参数："
            + ("、".join(query_fields) if query_fields else "page, size"),
            response="记录列表",
            description="查询记录" + ("（支持筛选）" if query_fields else ""),
        )
    )
    create_fields = [field for item in create_components for field in _fields(item)]
    routes.append(
        ArchitectApiRoute(
            method="POST",
            path=collection,
            request="、".join(create_fields) or "业务字段",
            response="创建后的记录",
            description="创建记录",
        )
    )
    if any(hint in text_blob for hint in _UPDATE_HINTS):
        routes.append(
            ArchitectApiRoute(
                method="PATCH",
                path=f"{collection}/{{id}}",
                request="待更新字段",
                response="更新后的记录",
                description="更新记录状态或字段",
            )
        )
    if any(hint in text_blob for hint in _DELETE_HINTS):
        routes.append(
            ArchitectApiRoute(
                method="DELETE",
                path=f"{collection}/{{id}}",
                response="删除结果",
                description="删除记录",
            )
        )
    if any(hint in text_blob for hint in _DETAIL_HINTS):
        routes.append(
            ArchitectApiRoute(
                method="GET",
                path=f"{collection}/{{id}}",
                response="单条记录",
                description="查看记录详情",
            )
        )

    interactions: list[ArchitectComponentInteraction] = []
    for component in list_components:
        interactions.append(
            ArchitectComponentInteraction(
                component=str(component.get("name") or "列表"),
                event="mount",
                api_route=f"GET {collection}",
                logic="加载列表数据，展示加载 / 空 / 错误状态",
            )
        )
    for component in filter_components:
        interactions.append(
            ArchitectComponentInteraction(
                component=str(component.get("name") or "筛选"),
                event="submit",
                api_route=f"GET {collection}",
                logic="按筛选条件重新请求列表，成功后刷新数据",
            )
        )
    for component in create_components:
        interactions.append(
            ArchitectComponentInteraction(
                component=str(component.get("name") or "表单"),
                event="submit",
                api_route=f"POST {collection}",
                logic="校验表单，提交成功后刷新列表并提示",
            )
        )
    if any(route.method == "PATCH" for route in routes):
        toggle = next(
            (
                item
                for item in components
                if any(
                    hint in str(item.get("description") or "") for hint in _UPDATE_HINTS
                )
            ),
            None,
        )
        interactions.append(
            ArchitectComponentInteraction(
                component=str((toggle or {}).get("name") or "状态控件"),
                event="click",
                api_route=f"PATCH {collection}/{{id}}",
                logic="提交状态变更，失败回滚并提示",
            )
        )

    markdown = (
        f"# {context.project_name or '业务系统'} · 后端绑定契约\n\n"
        f"## 业务目标\n\n{flows}\n\n"
        f"## 数据表\n\n"
        f"- `{table}`：字段 {', '.join(column for column, _ in columns)}\n\n"
        "## API\n\n"
        + "\n".join(
            f"- `{route.method} {route.path}` {route.description}" for route in routes
        )
        + "\n\n## 验收\n\n"
        "- 列表请求返回真实记录；创建成功后可查询到；更新/筛选按契约参数生效。\n"
    )

    return ContractDraft(
        contract_markdown=markdown,
        tech_stack={
            "frontend": "React 18 + Vite",
            "ui": "Tailwind CSS",
            "backend": "Node.js + Express",
            "framework": "Express",
            "database": engine,
        },
        api_routes=routes,
        database_ddl=_ddl(table, columns, engine),
        component_interactions=interactions,
        frontend_routes=[
            item
            for item in (base_contract.get("frontendRoutes") or [])
            if isinstance(item, dict)
        ],
        implementation_path=[
            ArchitectImplementationPhase(
                phase="Phase 1",
                title="数据库与后端 API",
                tasks=["创建表结构", "实现集合查询 / 创建", "实现更新与筛选"],
            )
        ],
        assumptions=[
            "单租户，不启用登录鉴权",
            f"数据库使用 {engine}",
        ],
        include_ai_capability=bool(base_contract.get("includeAiCapability")),
    )


def build_binding_draft(
    context: ArchitectContext,
    base_contract: dict[str, Any] | None,
) -> ContractDraft | None:
    """根据 V0 契约 + 冻结虚拟树装配后端契约；无法推断时返回 None。

    优先走多实体装配（每张表完整 CRUD + 子表关系 + 可选鉴权），
    失败时回退旧版单实体逻辑，保持历史契约能力。
    """
    from ai_core.architect.binding_entities import build_multi_entity_draft

    draft = build_multi_entity_draft(context, base_contract)
    if draft is not None:
        return draft
    return _build_binding_draft_single_entity(context, base_contract)


__all__ = ["build_binding_draft"]
