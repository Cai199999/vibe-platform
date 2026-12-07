"""BACKEND_BINDING 的多实体确定性装配。

在单实体版本之上补齐：

- 从 V0 组件的 ``sample_data`` / ``fields`` 推断多张业务表；
- 每张表生成完整 CRUD（GET / POST / PATCH / DELETE / 详情）；
- 表单按字段重合度归属实体；无归属的表单生成子表并声明关系；
- 组件存在登录 / 注册语义时补 users 表与 auth 路由。

仍然保持确定性：装配结果由调用方 ``validate_draft`` 复核，失败回退 LLM。
"""

from __future__ import annotations

import re
from typing import Any

from ai_core.architect.binding import (
    _AUTH_HINTS,
    _CN_ENTITY,
    _COMPONENT_NOISE,
    _DELETE_HINTS,
    _DETAIL_HINTS,
    _EXTRA_NOISE,
    _FILTER_HINTS,
    _UPDATE_HINTS,
    _ddl,
    _fields,
    _plural,
    _sample,
    _snake,
)
from ai_core.architect.llm import ArchitectContext, ContractDraft
from ai_core.domain.architect import (
    ArchitectApiRoute,
    ArchitectComponentInteraction,
    ArchitectImplementationPhase,
    ArchitectTableRelation,
    normalize_database_engine,
)

_DATA_ROLES = {"list", "table", "card"}
_FILTER_FIELDS = {
    "keyword",
    "status",
    "filter",
    "query",
    "search",
    "page",
    "size",
    "sort",
}
_HEAVY_COLUMNS = {"actions", "action"}

# 比单字领域词更具体的组件名短语：优先用于消歧“商品库存”与“库存流水”。
_CN_PHRASE_ENTITY = {
    "库存流水": "movement",
    "库存变动": "movement",
    "出入库": "movement",
    "入库": "movement",
    "出库": "movement",
    "低库存": "product",
}

# 模型偶尔把 fields 也写成中文；映射到稳定 ASCII 列名。
_CN_FIELD_ALIASES = {
    "ID": "id",
    "名称": "name",
    "标题": "title",
    "姓名": "name",
    "商品": "product_name",
    "商品名称": "product_name",
    "商品ID": "product_id",
    "类型": "type",
    "数量": "quantity",
    "库存": "stock",
    "当前库存": "stock",
    "阈值": "threshold",
    "时间": "created_at",
    "创建时间": "created_at",
    "更新时间": "updated_at",
    "状态": "status",
    "价格": "price",
    "金额": "amount",
    "申请人": "applicant",
    "审批人": "reviewer",
    "决定": "decision",
    "意见": "comment",
    "内容": "content",
    "标签": "tags",
    "描述": "description",
    "备注": "note",
    "公司": "company",
    "负责人": "owner",
    "关键词": "keyword",
    "开始日期": "start_date",
    "结束日期": "end_date",
}


def _column_name(key: Any) -> str:
    raw = str(key or "").strip()
    if raw in _CN_FIELD_ALIASES:
        return _CN_FIELD_ALIASES[raw]
    return _snake(raw)


def _component_text(component: dict[str, Any]) -> str:
    return (
        f"{component.get('name') or ''} " f"{component.get('description') or ''}"
    ).casefold()


def _entity_base(component: dict[str, Any]) -> str:
    """从组件名提取实体名：TaskForm / 任务列表 / ProductTable 等。"""
    raw = str(component.get("name") or "")
    for suffix in (
        "列表",
        "表单",
        "表格",
        "卡片",
        "弹窗",
        "按钮",
        "筛选",
        "搜索",
        "指标",
        "汇总",
        "详情",
        "页",
    ):
        raw = raw.replace(suffix, " ")
    tokens = re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])", raw)
    kept = [
        token
        for token in tokens
        if token.casefold() not in _COMPONENT_NOISE
        and token.casefold() not in _EXTRA_NOISE
        and len(token) > 1
    ]
    if kept:
        return _snake("".join(kept))
    name = str(component.get("name") or "")
    phrases = [
        (len(phrase), english)
        for phrase, english in _CN_PHRASE_ENTITY.items()
        if phrase in name
    ]
    if phrases:
        return max(phrases)[1]
    matches = [
        (len(chinese), english)
        for chinese, english in _CN_ENTITY.items()
        if chinese in name
    ]
    if matches:
        return max(matches)[1]
    return ""


def _column_map(component: dict[str, Any]) -> dict[str, Any]:
    """优先使用 ASCII ``fields`` 作为列名，示例行只提供值。

    模型常把 sample_data 的键写成中文（产品名称 / 库存），直接把示例键
    当列名会得到空列或 s_k_u 这类畸形名。``fields`` 是稳定的 ASCII
    契约；示例行按同名键或字段顺序取值。
    """
    sample = _sample(component)
    sample_values = list(sample.values())
    fields = _fields(component)
    keys = fields or list(sample.keys())
    columns: dict[str, Any] = {}
    for index, key in enumerate(keys):
        column = _column_name(key)
        if not column or column in _HEAVY_COLUMNS:
            continue
        value = sample.get(key)
        if value is None and sample_values and index < len(sample_values):
            value = sample_values[index]
        columns.setdefault(column, value)
    return columns


def _is_data_component(component: dict[str, Any]) -> bool:
    role = str(component.get("role") or "").casefold()
    return role in _DATA_ROLES and bool(_sample(component) or _fields(component))


def _collect_entities(
    components: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    groups: dict[str, dict[str, Any]] = {}
    for component in components:
        if not _is_data_component(component):
            continue
        base = _entity_base(component)
        columns = _column_map(component)
        if not base or not columns:
            continue
        group = groups.setdefault(
            base,
            {
                "base": base,
                "table": _plural(base),
                "components": [],
                "column_map": {},
            },
        )
        group["components"].append(component)
        for column, value in columns.items():
            group["column_map"].setdefault(column, value)

    ordered = sorted(
        groups.values(),
        key=lambda item: (
            -len(item["components"]),
            -len(item["column_map"]),
            item["base"],
        ),
    )
    merged: list[dict[str, Any]] = []
    for group in ordered:
        columns = set(group["column_map"])
        target = None
        for existing in merged:
            existing_columns = set(existing["column_map"])
            family = (
                group["base"] in existing["base"] or existing["base"] in group["base"]
            )
            if columns == existing_columns or (
                family and (columns <= existing_columns or existing_columns <= columns)
            ):
                target = existing
                break
        if target is not None:
            target["components"].extend(group["components"])
            for column, value in group["column_map"].items():
                target["column_map"].setdefault(column, value)
        else:
            merged.append(group)
    return merged


def _best_entity(
    fields: list[str],
    entities: list[dict[str, Any]],
    fallback: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    field_set = set(fields)
    best: dict[str, Any] | None = None
    score = 0
    for entity in entities:
        overlap = len(field_set & set(entity["column_map"]))
        if overlap > score:
            best = entity
            score = overlap
    return best or fallback


def _family_entity(base: str, entities: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not base:
        return None
    for entity in entities:
        if base == entity["base"] or base in entity["base"] or entity["base"] in base:
            return entity
    return None


def _entity_for_component(
    component: dict[str, Any], entities: list[dict[str, Any]]
) -> dict[str, Any] | None:
    base = _entity_base(component)
    family = _family_entity(base, entities)
    if family is not None:
        return family
    return _best_entity(list(_column_map(component)), entities)


def build_multi_entity_draft(
    context: ArchitectContext,
    base_contract: dict[str, Any] | None,
) -> ContractDraft | None:
    """按组件事实装配多实体契约；无法推断时返回 None。"""
    if not base_contract:
        return None
    components = [
        item
        for item in (base_contract.get("components") or [])
        if isinstance(item, dict)
    ]
    if not components:
        return None

    entities = _collect_entities(components)
    if not entities:
        return None
    primary = max(
        entities,
        key=lambda item: (len(item["components"]), len(item["column_map"])),
    )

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

    wants_auth = any(
        any(hint in _component_text(component) for hint in _AUTH_HINTS)
        for component in components
    )

    filter_forms: list[tuple[dict[str, Any], dict[str, Any]]] = []
    write_forms: list[tuple[dict[str, Any], dict[str, Any]]] = []
    pending_forms: list[tuple[dict[str, Any], list[str]]] = []
    for component in components:
        if str(component.get("role") or "").casefold() != "form":
            continue
        text = _component_text(component)
        if any(hint in text for hint in _AUTH_HINTS):
            continue
        fields = [_snake(item) for item in _fields(component) if item]
        is_filter = any(hint in text for hint in _FILTER_HINTS) or (
            bool(fields) and set(fields) <= _FILTER_FIELDS
        )
        entity = _best_entity(fields, entities) or _family_entity(
            _entity_base(component), entities
        )
        if is_filter:
            filter_forms.append((component, entity or primary))
        elif entity is not None:
            write_forms.append((component, entity))
        elif fields:
            pending_forms.append((component, fields))

    # 表单字段可能补充数据组件没列出的外键（例如 productId），
    # 合并后关系推断才能生成 products -> movements 的关联。
    for component, entity in write_forms:
        for column, value in _column_map(component).items():
            entity["column_map"].setdefault(column, value)

    # 无归属的表单生成子表：字段 + 主表外键。
    for component, fields in pending_forms:
        base = _entity_base(component) or "record"
        existing = _family_entity(base, entities)
        if existing is not None:
            write_forms.append((component, existing))
            continue
        foreign_key = f"{primary['base']}_id"
        columns: dict[str, Any] = {"id": 1}
        for field in fields:
            if field == "id":
                continue
            columns.setdefault(field, None)
        columns.setdefault(foreign_key, 1)
        child = {
            "base": base,
            "table": _plural(base),
            "components": [component],
            "column_map": columns,
            "parent": primary,
        }
        entities.append(child)
        write_forms.append((component, child))

    writable = bool(write_forms) or any(
        any(hint in _component_text(component) for hint in _UPDATE_HINTS)
        for component in components
    )

    routes: list[ArchitectApiRoute] = []
    for entity in entities:
        collection = f"/api/v1/{entity['table']}"
        entity["collection"] = collection
        routes.append(
            ArchitectApiRoute(
                method="GET",
                path=collection,
                request="查询参数：page, size",
                response="记录列表",
                description=f"查询 {entity['table']} 记录",
            )
        )
        routes.append(
            ArchitectApiRoute(
                method="GET",
                path=f"{collection}/{{id}}",
                response="单条记录",
                description=f"查看 {entity['table']} 详情",
            )
        )
        if not writable:
            continue
        routes.append(
            ArchitectApiRoute(
                method="POST",
                path=collection,
                request="业务字段",
                response="创建后的记录",
                description=f"创建 {entity['table']} 记录",
            )
        )
        routes.append(
            ArchitectApiRoute(
                method="PATCH",
                path=f"{collection}/{{id}}",
                request="待更新字段",
                response="更新后的记录",
                description=f"更新 {entity['table']} 记录",
            )
        )
        routes.append(
            ArchitectApiRoute(
                method="DELETE",
                path=f"{collection}/{{id}}",
                response="删除结果",
                description=f"删除 {entity['table']} 记录",
            )
        )

    interactions: list[ArchitectComponentInteraction] = []
    for component in components:
        if not _is_data_component(component):
            continue
        entity = _entity_for_component(component, entities)
        if entity is None:
            continue
        interactions.append(
            ArchitectComponentInteraction(
                component=str(component.get("name") or "列表"),
                event="mount",
                api_route=f"GET {entity['collection']}",
                logic="加载列表数据，展示加载 / 空 / 错误状态",
            )
        )
    for component, entity in filter_forms:
        interactions.append(
            ArchitectComponentInteraction(
                component=str(component.get("name") or "筛选"),
                event="submit",
                api_route=f"GET {entity['collection']}",
                logic="按筛选条件重新请求列表，成功后刷新数据",
            )
        )
    for component, entity in write_forms:
        interactions.append(
            ArchitectComponentInteraction(
                component=str(component.get("name") or "表单"),
                event="submit",
                api_route=f"POST {entity['collection']}",
                logic="校验表单，提交成功后刷新列表并提示",
            )
        )
    if writable:
        update_component = next(
            (
                component
                for component in components
                if str(component.get("role") or "").casefold() in _DATA_ROLES
                and any(hint in _component_text(component) for hint in _UPDATE_HINTS)
            ),
            None,
        )
        if update_component is None:
            update_component = next(
                (
                    component
                    for component in components
                    if str(component.get("role") or "").casefold() != "form"
                    and any(
                        hint in _component_text(component) for hint in _UPDATE_HINTS
                    )
                ),
                None,
            )
        if update_component is None:
            update_component = next(
                (
                    component
                    for component in primary["components"]
                    if str(component.get("role") or "").casefold() in _DATA_ROLES
                ),
                None,
            )
        if update_component is not None:
            interactions.append(
                ArchitectComponentInteraction(
                    component=str(update_component.get("name") or "列表"),
                    event="click",
                    api_route=f"PATCH {primary['collection']}/{{id}}",
                    logic="提交状态变更，失败回滚并提示",
                )
            )
    delete_component = next(
        (
            component
            for component in components
            if any(hint in _component_text(component) for hint in _DELETE_HINTS)
        ),
        None,
    )
    if writable and delete_component is not None:
        interactions.append(
            ArchitectComponentInteraction(
                component=str(delete_component.get("name") or "记录"),
                event="click",
                api_route=f"DELETE {primary['collection']}/{{id}}",
                logic="确认后删除记录，并刷新列表",
            )
        )

    relations: list[ArchitectTableRelation] = []
    seen_relations: set[tuple[str, str, str]] = set()

    def add_relation(parent: dict[str, Any], child: dict[str, Any], key: str) -> None:
        marker = (parent["table"], child["table"], key)
        if marker in seen_relations or parent is child:
            return
        seen_relations.add(marker)
        alias = _plural(child["base"])
        if alias == child["table"]:
            # Sequelize 关联别名不能与子表同名，否则响应里会多出一列
            # 与表名相同的关联字段（inventory 实测 stocks.stocks）。
            alias = f"{child['table']}_records"
        relations.append(
            ArchitectTableRelation(
                parent_table=parent["table"],
                child_table=child["table"],
                foreign_key=key,
                type="one_to_many",
                alias=alias,
            )
        )

    for entity in entities:
        parent = entity.get("parent")
        if parent is not None:
            add_relation(parent, entity, f"{parent['base']}_id")
        for column in entity["column_map"]:
            if column == "id" or not column.endswith("_id"):
                continue
            stem = column[:-3]
            parent_entity = next(
                (
                    item
                    for item in entities
                    if item is not entity
                    and (
                        item["base"] == stem
                        or item["table"] == stem
                        or item["table"] == _plural(stem)
                    )
                ),
                None,
            )
            if parent_entity is not None:
                add_relation(parent_entity, entity, column)

    ddl_parts: list[str] = []
    auth_assumption = "单租户，不启用登录鉴权"
    if wants_auth:
        existing_users = next(
            (entity for entity in entities if entity["table"] == "users"),
            None,
        )
        if existing_users is None:
            ddl_parts.append(
                _ddl(
                    "users",
                    [
                        ("id", 1),
                        ("username", ""),
                        ("password_hash", ""),
                        ("role", "viewer"),
                        ("created_at", "2026-01-01"),
                    ],
                    engine,
                )
            )
        else:
            # 业务本身已有 users 表时复用它，补上鉴权列，避免重复建表。
            for column, value in (
                ("username", ""),
                ("password_hash", ""),
                ("role", "viewer"),
            ):
                existing_users["column_map"].setdefault(column, value)
        routes = [
            ArchitectApiRoute(
                method="POST",
                path="/api/v1/auth/register",
                request="username、password",
                response="注册结果",
                description="注册账号",
                auth_required=False,
            ),
            ArchitectApiRoute(
                method="POST",
                path="/api/v1/auth/login",
                request="username、password",
                response="JWT",
                description="登录换取 Token",
                auth_required=False,
            ),
            ArchitectApiRoute(
                method="GET",
                path="/api/v1/auth/me",
                response="当前用户",
                description="读取当前登录用户",
            ),
        ] + routes
        auth_assumption = "已启用登录 / 注册与 JWT 鉴权（users 表）"
    for entity in entities:
        ddl_parts.append(
            _ddl(
                entity["table"],
                list(entity["column_map"].items()),
                engine,
            )
        )

    table_lines = [
        f"- `{entity['table']}`：字段 {', '.join(entity['column_map'])}"
        for entity in entities
    ]
    relation_lines = [
        f"- `{item.parent_table}` 1 ── N `{item.child_table}`（{item.foreign_key}）"
        for item in relations
    ]
    route_lines = [
        f"- `{route.method} {route.path}` {route.description}" for route in routes
    ]
    markdown = (
        f"# {context.project_name or '业务系统'} · 后端绑定契约\n\n"
        f"## 业务目标\n\n{flows}\n\n"
        "## 数据表\n\n"
        + "\n".join(table_lines)
        + "\n"
        + ("\n" + "\n".join(relation_lines) + "\n" if relation_lines else "")
        + "\n## API\n\n"
        + "\n".join(route_lines)
        + "\n\n## 验收\n\n"
        "- 列表请求返回真实记录；创建成功后可在集合中查询到。\n"
        "- 更新 / 删除按 id 生效；子表通过外键归属主表。\n"
    )

    phases = [
        ArchitectImplementationPhase(
            phase="Phase 1",
            title="数据库与后端 API",
            tasks=[
                "创建表结构：" + "、".join(entity["table"] for entity in entities),
                "实现每张表的集合查询、创建、更新、删除与详情",
                "实现筛选参数与主从表关系",
            ],
        )
    ]
    if wants_auth:
        phases.append(
            ArchitectImplementationPhase(
                phase="Phase 2",
                title="登录与鉴权",
                tasks=["注册 / 登录 / 当前用户接口", "JWT 中间件与写操作角色校验"],
            )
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
        database_ddl="\n\n".join(ddl_parts),
        relations=relations,
        component_interactions=interactions,
        frontend_routes=[
            item
            for item in (base_contract.get("frontendRoutes") or [])
            if isinstance(item, dict)
        ],
        implementation_path=phases,
        assumptions=[
            auth_assumption,
            f"数据库使用 {engine}",
            "多实体：" + "、".join(entity["table"] for entity in entities),
        ],
        include_ai_capability=bool(base_contract.get("includeAiCapability")),
    )


__all__ = ["build_multi_entity_draft"]
