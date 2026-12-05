"""分级契约校验与装配。

LLM 起草的契约必须先通过确定性校验：
  - lightweight_web 不得出现 REST API / DDL；
  - script_automation 不得出现 UI / API / DDL；
  - full_stack_system 必须有 API、DDL、组件交互与技术栈。

校验失败时 Graph 允许有限次修复；修复后仍失败则终止，绝不把
“看起来像全栈”的错误契约交给用户确认。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from typing import Any

from ai_core.architect.llm import ContractDraft
from ai_core.architect.visual import build_visual_document_from_contract
from ai_core.domain.architect import (
    ArchitectAgentPolicy,
    ArchitectApiRoute,
    ArchitectCitation,
    ArchitectComponentInteraction,
    ArchitectContract,
    ArchitectImplementationPhase,
    ArchitectTableRelation,
    normalize_database_engine,
)
from ai_core.domain.relations import (
    normalize_table_relations,
    parse_ddl_table_columns,
)
from ai_core.domain.visual_document import (
    VisualDocument,
    find_forbidden_layout_tailwind,
    validate_visual_document,
)


@dataclass
class ContractValidation:
    valid: bool
    issues: list[str] = field(default_factory=list)
    draft: ContractDraft | None = None


def _normalize_component(raw: dict, index: int) -> dict:
    """统一占位组件标记，兼容 LLM 的两种字段写法。

    契约对外使用 camelCase（``isPlaceholder``），但模型偶尔按提示词输出
    ``is_placeholder``。这里一并接受并写成规范字段；占位组件统一标记为
    ``role=placeholder``，FrontendCoder 据此只渲染占位卡，不猜业务表单。
    """
    item = dict(raw)
    flag = item.get("isPlaceholder")
    if flag is None:
        flag = item.get("is_placeholder")
    is_placeholder = bool(flag)
    item["isPlaceholder"] = is_placeholder
    item.pop("is_placeholder", None)
    if is_placeholder:
        item["role"] = "placeholder"
        name = str(item.get("name") or item.get("title") or "待定区域").strip()
        item.setdefault("name", name)
        # 禁止在契约里输出 JSX；占位信息由 VisualDocument 表达。
        item.setdefault("placeholder", f"{name}（VisualNode 占位）")
        if not str(item.get("description") or "").strip():
            item["description"] = "需求未明确，等待补充；当前仅渲染占位区域。"
    return item


def _component_page_path(item: dict) -> str:
    """组件归属页面路径；未声明视为首页。"""
    raw = str(
        item.get("page") or item.get("pagePath") or item.get("route") or ""
    ).strip()
    if not raw:
        return "/"
    return raw if raw.startswith("/") else "/" + raw


def _visual_title(draft: ContractDraft) -> str:
    """为兜底 VisualDocument 推导页面标题。"""
    title = str(draft.tech_stack.get("frontendTitle") or "").strip()
    if title:
        return title
    match = re.search(r"^#\s+(.+)$", draft.contract_markdown, re.MULTILINE)
    if match:
        return match.group(1).split("·")[0].strip() or "未命名页面"
    return "未命名页面"


def validate_draft(
    shape: str,
    draft: ContractDraft,
    *,
    project_mode: str = "NEW_PROJECT",
    output_phase: str = "FULL",
) -> ContractValidation:
    issues: list[str] = []
    existing_source = project_mode == "EXISTING_SOURCE"
    visual_v0 = output_phase == "VISUAL_V0"
    backend_binding = output_phase == "BACKEND_BINDING"

    if len(draft.contract_markdown.strip()) < 200:
        issues.append("contract_markdown 太短，必须包含完整可执行契约")
    if not draft.implementation_path:
        issues.append("缺少 implementation_path，无法指导后续生成")

    api_routes = list(draft.api_routes)
    database_ddl = draft.database_ddl.strip()
    relations: list[ArchitectTableRelation] = list(draft.relations)
    interactions = list(draft.component_interactions)
    frontend_routes = list(draft.frontend_routes)
    page_layout = list(draft.page_layout)
    components = [
        _normalize_component(item, index)
        for index, item in enumerate(draft.components or [], start=1)
        if isinstance(item, dict)
    ]
    ui_logic = list(draft.ui_logic)
    frontend_data_model = list(draft.frontend_data_model)
    script_spec = dict(draft.script_spec)
    visual_document = dict(draft.visual_document or {})

    # V0 阶段跳过下面整块“前端骨架三字段”检查，但虚拟树本身是唯一前端
    # 产物：缺失或 Schema 不合法必须在契约校验阶段给出结构化 issue，
    # 不能拖到 assemble_contract 的 model_validate 变成内部错误。
    if visual_v0 and shape in {"lightweight_web", "full_stack_system"}:
        if not visual_document:
            issues.append("VISUAL_V0 阶段必须输出 visual_document 虚拟树")
        else:
            report = validate_visual_document(visual_document)
            if not report.ok:
                preview = "；".join(report.errors[:5])
                issues.append(
                    "visual_document 不符合 VisualDocument Schema：" + preview
                )

    # 页面完整度门禁：骨架模式（抽象需求）保持极简；明确业务需求不允许
    # 交回一张只有空页面 / 占位的画布。
    if (
        visual_v0
        and shape in {"lightweight_web", "full_stack_system"}
        and not draft.skeleton_mode
    ):
        business = [
            item
            for item in components
            if not item.get("isPlaceholder")
            and str(item.get("role") or "").lower() not in {"placeholder", ""}
        ]
        if len(business) < 2:
            issues.append(
                "V0 页面不能为空：首页至少需要 2 个业务区块"
                "（如指标 + 列表/表格/表单），components 需分别声明 page 与 region"
            )
        for route in frontend_routes:
            if not isinstance(route, dict):
                continue
            path = str(route.get("path") or "").strip()
            if not path or path == "/":
                continue
            normalized_path = path if path.startswith("/") else "/" + path
            if not any(
                _component_page_path(item) == normalized_path for item in business
            ):
                issues.append(f"V0 页面 {normalized_path} 缺少业务组件，禁止只建空页面")
        if shape == "full_stack_system":
            root_roles = {
                str(item.get("role") or "").lower()
                for item in business
                if _component_page_path(item) == "/"
            }
            if not root_roles & {
                "list",
                "table",
                "form",
                "summary",
                "metric",
                "kpi",
                "ai",
            }:
                issues.append(
                    "V0 首页缺少数据 / 操作区块："
                    "list/table/form/summary 至少需要一种"
                )

    # 前端骨架由 FrontendCoder 直接消费这三项，缺失时不允许进入确认。
    # V0 / BACKEND_BINDING 阶段不生成或重写前端骨架，因此跳过这些检查。
    if (
        shape in {"lightweight_web", "full_stack_system"}
        and not visual_v0
        and not backend_binding
    ):
        if not frontend_routes:
            issues.append("前端契约缺少 frontend_routes，无法生成页面路由")
        if not page_layout:
            issues.append("前端契约缺少 page_layout，无法生成页面布局")
        if not components:
            issues.append("前端契约缺少 components，无法生成组件骨架")
        if draft.skeleton_mode:
            # 骨架模式是“最小化生成”的硬约束：宁可只有一个占位组件，
            # 也绝不允许模型顺手补出登录 / 上传 / 详情等业务 UI。
            if len(components) != 1 or not components[0].get("isPlaceholder"):
                issues.append(
                    "skeleton_mode 契约只能包含一个 isPlaceholder=true 的占位组件"
                )
            business_components = [
                item
                for item in components
                if not item.get("isPlaceholder")
                and str(item.get("role") or "").lower() not in {"placeholder", ""}
            ]
            if business_components:
                issues.append("skeleton_mode 契约禁止生成具体业务组件")

        # 离线优先：visualDocument 是前端第一阶段唯一产物。
        # 模型已经给出时严格校验；旧契约 / Mock 漏写时用确定性
        # 构建器兜底，绝不回退到 JSX。
        if visual_document:
            report = validate_visual_document(visual_document)
            if not report.ok:
                preview = "；".join(report.errors[:5])
                issues.append(
                    "visual_document 不符合 VisualDocument Schema：" + preview
                )
        else:
            visual_document = build_visual_document_from_contract(
                title=_visual_title(draft),
                page_layout=page_layout,
                components=components,
                interactions=interactions,
                api_routes=api_routes,
                frontend_routes=draft.frontend_routes,
            )

    if shape == "lightweight_web":
        if api_routes:
            issues.append("lightweight_web 不允许包含 REST API 路由")
        if database_ddl:
            issues.append("lightweight_web 不允许包含数据库 DDL")
        if script_spec:
            issues.append("lightweight_web 不允许包含脚本执行规格")
        if not (interactions or ui_logic or frontend_data_model):
            issues.append("lightweight_web 必须包含 UI 交互或前端数据模型")
        # 即使模型多写了，装配时也要裁剪，保证契约分级干净。
        api_routes = []
        database_ddl = ""
        relations = []
        script_spec = {}

    elif shape == "script_automation":
        if api_routes:
            issues.append("script_automation 不允许包含 REST API 路由")
        if database_ddl:
            issues.append("script_automation 不允许包含数据库 DDL")
        if interactions or ui_logic or frontend_data_model:
            issues.append("script_automation 不允许包含 UI / 组件交互")
        if not script_spec:
            issues.append("script_automation 必须包含 script_spec")
        else:
            required = {"runtime", "input", "output", "exitCodes"}
            missing = sorted(required - set(script_spec))
            if missing:
                issues.append(f"script_spec 缺少字段: {', '.join(missing)}")
        api_routes = []
        database_ddl = ""
        relations = []
        interactions = []
        frontend_routes = []
        page_layout = []
        components = []
        ui_logic = []
        frontend_data_model = []
        visual_document = {}

    elif shape == "full_stack_system":
        if visual_v0:
            # V0 的边界由服务端装配保证：模型即使顺手写了后端字段，
            # 也直接剥离，而不是进入注定不收敛的修复循环。
            api_routes = []
            database_ddl = ""
            relations = []
            interactions = []
            script_spec = {}
        else:
            if not api_routes:
                issues.append("full_stack_system 必须包含 API 路由")
            elif any(not route.path.startswith("/api/") for route in api_routes):
                issues.append("API 路由必须以 /api/ 开头")
            # 存量项目可能只补接口、不动已有表；不强制凭空生成增量 DDL。
            if not database_ddl and not existing_source:
                issues.append("full_stack_system 必须包含数据库 DDL")
            elif database_ddl and not re.search(
                r"CREATE\s+TABLE", database_ddl, re.IGNORECASE
            ):
                issues.append("数据库 DDL 必须包含 CREATE TABLE")
            if re.search(r"FOREIGN\s+KEY", database_ddl, re.IGNORECASE):
                issues.append("数据库 DDL 禁止物理外键，关联字段由业务代码保证")
            # 主从表关联：显式定义必须与 DDL 严格对齐；漏写时按外键列推导。
            # 后端绑定阶段允许模型先写错，再确定性丢弃无效 relation 并推导，
            # 不再把“父键不存在”变成阻塞错误。
            tables = parse_ddl_table_columns(database_ddl)
            normalized_relations, relation_problems = normalize_table_relations(
                tables,
                draft.relations,
                derive_when_empty=True,
            )
            if (
                draft.relations
                and relation_problems
                and not existing_source
                and not backend_binding
            ):
                issues.extend(relation_problems)
            relations = normalized_relations
            # 存量 / 后端绑定阶段前端已经存在，不强制重新产出交互清单。
            if not interactions and not existing_source and not backend_binding:
                issues.append("full_stack_system 必须包含组件交互")
            if not draft.tech_stack.get("backend"):
                issues.append("full_stack_system 技术栈缺少 backend")
            if (
                not draft.tech_stack.get("database")
                and not existing_source
                and not backend_binding
            ):
                issues.append("full_stack_system 技术栈缺少 database")
            script_spec = {}

    else:
        issues.append(f"未知应用形态: {shape}")

    normalized = ContractDraft(
        contract_markdown=draft.contract_markdown.strip(),
        tech_stack=draft.tech_stack,
        api_routes=api_routes,
        database_ddl=database_ddl,
        relations=relations,
        component_interactions=interactions,
        frontend_routes=frontend_routes,
        page_layout=page_layout,
        components=components,
        visual_document=visual_document,
        ui_logic=ui_logic,
        frontend_data_model=frontend_data_model,
        script_spec=script_spec,
        implementation_path=draft.implementation_path,
        assumptions=draft.assumptions,
        include_ai_capability=draft.include_ai_capability,
        skeleton_mode=draft.skeleton_mode,
    )
    return ContractValidation(valid=not issues, issues=issues, draft=normalized)


def draft_to_dict(draft: ContractDraft) -> dict:
    """转换为可写入 LangGraph checkpoint 的纯 Python 结构。"""
    return {
        "contractMarkdown": draft.contract_markdown,
        "techStack": draft.tech_stack,
        "apiRoutes": [item.model_dump(by_alias=True) for item in draft.api_routes],
        "databaseDdl": draft.database_ddl,
        "relations": [item.model_dump(by_alias=True) for item in draft.relations],
        "componentInteractions": [
            item.model_dump(by_alias=True) for item in draft.component_interactions
        ],
        "frontendRoutes": draft.frontend_routes,
        "pageLayout": draft.page_layout,
        "components": draft.components,
        "visualDocument": draft.visual_document,
        "uiLogic": draft.ui_logic,
        "frontendDataModel": draft.frontend_data_model,
        "scriptSpec": draft.script_spec,
        "implementationPath": [
            item.model_dump(by_alias=True) for item in draft.implementation_path
        ],
        "assumptions": draft.assumptions,
        "includeAiCapability": draft.include_ai_capability,
        "skeletonMode": draft.skeleton_mode,
    }


def draft_from_dict(payload: dict) -> ContractDraft:
    """从 checkpoint 恢复契约草稿。"""
    routes = []
    for item in payload.get("apiRoutes") or []:
        if isinstance(item, dict):
            try:
                routes.append(ArchitectApiRoute.model_validate(item))
            except Exception:  # noqa: BLE001
                continue
    interactions = []
    for item in payload.get("componentInteractions") or []:
        if isinstance(item, dict):
            try:
                interactions.append(ArchitectComponentInteraction.model_validate(item))
            except Exception:  # noqa: BLE001
                continue
    relations = []
    for item in payload.get("relations") or []:
        if isinstance(item, dict):
            try:
                relations.append(ArchitectTableRelation.model_validate(item))
            except Exception:  # noqa: BLE001
                continue
    phases = []
    for item in payload.get("implementationPath") or []:
        if isinstance(item, dict):
            try:
                phases.append(ArchitectImplementationPhase.model_validate(item))
            except Exception:  # noqa: BLE001
                continue
    return ContractDraft(
        contract_markdown=str(payload.get("contractMarkdown") or ""),
        tech_stack=(
            dict(payload.get("techStack"))
            if isinstance(payload.get("techStack"), dict)
            else {}
        ),
        api_routes=routes,
        database_ddl=str(payload.get("databaseDdl") or ""),
        relations=relations,
        component_interactions=interactions,
        frontend_routes=[
            dict(item)
            for item in payload.get("frontendRoutes") or []
            if isinstance(item, dict)
        ],
        page_layout=[
            dict(item)
            for item in payload.get("pageLayout") or []
            if isinstance(item, dict)
        ],
        components=[
            dict(item)
            for item in payload.get("components") or []
            if isinstance(item, dict)
        ],
        visual_document=(
            dict(payload.get("visualDocument"))
            if isinstance(payload.get("visualDocument"), dict)
            else (
                dict(payload.get("visual_document"))
                if isinstance(payload.get("visual_document"), dict)
                else {}
            )
        ),
        ui_logic=[
            dict(item)
            for item in payload.get("uiLogic") or []
            if isinstance(item, dict)
        ],
        frontend_data_model=[
            dict(item)
            for item in payload.get("frontendDataModel") or []
            if isinstance(item, dict)
        ],
        script_spec=(
            dict(payload.get("scriptSpec"))
            if isinstance(payload.get("scriptSpec"), dict)
            else {}
        ),
        implementation_path=phases,
        assumptions=[
            str(item) for item in payload.get("assumptions") or [] if str(item).strip()
        ],
        include_ai_capability=bool(
            payload.get("includeAiCapability") or payload.get("include_ai_capability")
        ),
        skeleton_mode=bool(payload.get("skeletonMode") or payload.get("skeleton_mode")),
    )


_VISUAL_COMPONENT_TYPES = {"form", "list", "table", "component"}
_GENERIC_VISUAL_NAMES = {
    "提交",
    "确定",
    "取消",
    "保存",
    "按钮",
    "输入项",
    "表单标题",
    "列表占位",
    "组件标题",
    "组件说明",
    "页面标题",
    "页面占位",
    "导航标题",
    "导航占位",
    "品牌",
    "页面说明",
    "顶栏",
    "主内容区",
    "侧边栏",
    "主体布局",
}


def _visual_pages(payload: dict[str, Any]) -> list[dict[str, Any]]:
    pages = [item for item in payload.get("pages") or [] if isinstance(item, dict)]
    if pages:
        return pages
    root = payload.get("root")
    if isinstance(root, dict):
        return [
            {
                "pageId": root.get("id"),
                "path": "/",
                "title": root.get("name"),
                "root": root,
            }
        ]
    return []


def _walk_visual(
    node: dict[str, Any],
    ancestors: tuple[dict[str, Any], ...] = (),
) -> Any:
    yield node, ancestors
    for child in node.get("children") or []:
        if isinstance(child, dict):
            yield from _walk_visual(child, (*ancestors, node))


def _normalize_route_path(path: str) -> str:
    text = str(path or "/").strip()
    return "/" if text in {"", "/"} else text.rstrip("/")


_SUMMARY_VISUAL_ROLES = {"summary"}


def _is_business_component(node: dict[str, Any]) -> bool:
    name = str(node.get("name") or "").strip()
    if not name or name in _GENERIC_VISUAL_NAMES:
        return False
    node_type = str(node.get("type") or "")
    if node_type in _VISUAL_COMPONENT_TYPES:
        return True
    semantics = node.get("semantics") or {}
    if str(semantics.get("role") or "").lower() in _SUMMARY_VISUAL_ROLES:
        return True
    if node_type == "button":
        return str(semantics.get("importance") or "") == "core"
    return False


_UPLOAD_MARKERS = (
    "上传",
    "upload",
    "附件",
    "影像",
    "image",
    "file",
    "multipart",
)
_UPLOAD_COMPONENT_MARKERS = ("上传", "upload", "附件")


def _looks_upload(text: str) -> bool:
    value = str(text or "").casefold()
    return any(marker in value for marker in _UPLOAD_MARKERS)


def _is_upload_component(component: dict[str, Any]) -> bool:
    """只有上传控件才补交互；ImageRecordTable 这类列表不能误判。"""
    name = str(component.get("name") or "").casefold()
    role = str(component.get("role") or "").casefold()
    description = str(component.get("description") or "").casefold()
    if role in {"upload", "file"}:
        return True
    if any(marker in name for marker in _UPLOAD_COMPONENT_MARKERS):
        return True
    return role in {"form", "button", "component"} and any(
        marker in description for marker in _UPLOAD_COMPONENT_MARKERS
    )


def _synthesize_upload_interactions(
    components: list[dict[str, Any]],
    interactions: Any,
    api_routes: Any,
    *,
    existing_source: bool = False,
    shape: str = "",
) -> list[Any]:
    """上传组件缺少交互时，按契约里的 POST 上传路由确定性地补一条。

    模型经常列出 ``ImageUpload`` 组件和 multipart 路由，却漏写
    componentInteractions；补上后 Visual CodeGen 才会生成 UploadPanel。
    """
    result = list(interactions or [])
    if existing_source or shape != "full_stack_system":
        return result
    upload_routes = [
        route
        for route in api_routes or []
        if str(getattr(route, "method", "")).upper() == "POST"
        and _looks_upload(
            " ".join(
                [
                    str(getattr(route, "path", "")),
                    str(getattr(route, "description", "")),
                    str(getattr(route, "request", "")),
                ]
            )
        )
    ]
    if not upload_routes:
        return result
    seen = {
        str(getattr(item, "component", "") or "").strip()
        for item in result
    }
    for component in components:
        if not isinstance(component, dict):
            continue
        name = str(component.get("name") or "").strip()
        if not name or name in seen:
            continue
        if not _is_upload_component(component):
            continue
        route = next(
            (
                item
                for item in upload_routes
                if _looks_upload(
                    f"{getattr(item, 'path', '')} {getattr(item, 'description', '')}"
                )
                and any(
                    marker in f"{name} {getattr(item, 'path', '')}".casefold()
                    for marker in _UPLOAD_MARKERS
                )
            ),
            upload_routes[0],
        )
        result.append(
            ArchitectComponentInteraction(
                component=name,
                event="change",
                api_route=str(getattr(route, "path", "")),
                logic=(
                    "选择文件后校验大小与格式，上传中显示进度；"
                    "成功后刷新列表并提示；失败展示错误并允许重试。"
                ),
            )
        )
        seen.add(name)
    return result


def _filter_interactions_for_components(
    components: list[dict[str, Any]],
    interactions: Any,
) -> list[Any]:
    """丢弃引用不存在组件的交互，避免契约声明画布/源码里没有的组件。"""
    names = {
        str(item.get("name") or "")
        for item in components
        if isinstance(item, dict)
    }
    return [
        item
        for item in interactions or []
        if str(getattr(item, "component", "") or "").strip() in names
    ]


def _frontend_routes_from_visual(
    payload: dict[str, Any],
    draft_routes: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """后端绑定阶段以冻结虚拟树为前端事实源，恢复被模型漏写的页面路由。"""
    by_path = {
        _normalize_route_path(str(item.get("path") or "/")): item
        for item in draft_routes
        if isinstance(item, dict)
    }
    routes: list[dict[str, Any]] = []
    for page in _visual_pages(payload):
        path = str(page.get("path") or "/")
        existing = by_path.get(_normalize_route_path(path))
        if existing is not None:
            routes.append(existing)
            continue
        root = page.get("root") or {}
        name = str(page.get("title") or root.get("name") or "未命名页面")
        routes.append({"path": path, "name": name, "description": name})
    return routes or list(draft_routes)


def _components_from_visual(
    payload: dict[str, Any],
    draft_components: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """从冻结虚拟树恢复业务组件；模型新增但树中不存在的组件不再保留。"""
    by_name = {
        str(item.get("name") or "").strip(): item
        for item in draft_components
        if isinstance(item, dict) and str(item.get("name") or "").strip()
    }
    components: list[dict[str, Any]] = []
    seen: set[str] = set()
    for page in _visual_pages(payload):
        root = page.get("root") or {}
        if not isinstance(root, dict):
            continue
        for node, ancestors in _walk_visual(root):
            if not _is_business_component(node):
                continue
            name = str(node.get("name") or "").strip()
            if name in seen:
                continue
            seen.add(name)
            existing = by_name.get(name)
            if existing is not None:
                components.append(existing)
                continue
            semantics = node.get("semantics") or {}
            section = next(
                (
                    str(item.get("name") or "")
                    for item in reversed(ancestors)
                    if str(item.get("type") or "") == "section"
                ),
                "",
            )
            components.append(
                {
                    "name": name,
                    "role": str(
                        semantics.get("role") or node.get("type") or "component"
                    ),
                    "section": section,
                    "description": str(semantics.get("purpose") or ""),
                    "isPlaceholder": False,
                }
            )
    return components or list(draft_components)


def _default_agent_policy() -> ArchitectAgentPolicy:
    """把当前能力包的快速通道白名单冻结进契约。"""
    try:
        from ai_core.collaboration.fastpath import (
            DEFAULT_FAST_EDGES,
            load_fast_edges,
        )
        from ai_core.config import get_settings

        edges = (
            load_fast_edges(get_settings().collaboration_fastpath_edges_path)
            or DEFAULT_FAST_EDGES
        )
    except Exception:  # pragma: no cover - 配置不可用时用空策略
        edges = ()
    return ArchitectAgentPolicy(
        fast_path_edges=[list(edge) for edge in sorted(edges)],
    )


def assemble_contract(
    *,
    contract_id: str,
    run_id: str,
    shape: str,
    confidence_score: float,
    threshold: float,
    source_hash: str,
    draft: ContractDraft,
    citations: list[ArchitectCitation],
    quality_tier: str = "L2_STANDARD",
    project_mode: str = "NEW_PROJECT",
    output_phase: str = "FULL",
    frozen_visual_document: dict[str, Any] | None = None,
    solution_choice: dict[str, Any] | None = None,
    execution_policy: dict[str, Any] | None = None,
) -> ArchitectContract:
    existing_source = project_mode == "EXISTING_SOURCE"
    visual_v0 = output_phase == "VISUAL_V0"
    backend_binding = output_phase == "BACKEND_BINDING"
    if visual_v0:
        # 防御性装配：即使调用方跳过了 validate_draft，也绝不把
        # V0 的后端字段写进契约 / 前端 / 后续 CodeGen。
        draft = replace(
            draft,
            api_routes=[],
            database_ddl="",
            relations=[],
            component_interactions=[],
            tech_stack={},
        )
    markdown = draft.contract_markdown.strip()
    if citations and "参考规范" not in markdown:
        lines = ["", "", "## 参考规范", ""]
        for citation in citations:
            lines.append(
                f"- {citation.title} / {citation.section}"
                f"（`{citation.doc_id}`，相关度 {citation.score:.2f}）"
            )
        markdown += "\n".join(lines)

    choice = solution_choice or {}
    choice_label = str(choice.get("title") or choice.get("optionId") or "").strip()
    if choice_label and choice_label not in markdown:
        # 方案选择是用户明确做出的决策，必须进入契约正文，才能从契约侧
        # 审计“为什么采用这个复用方案”，而不是只留在运行元数据里。
        choice_lines = ["", "", "## 方案选择", ""]
        choice_lines.append(
            f"- 选项：{choice_label}" f"（`{choice.get('optionId') or 'n/a'}`）"
        )
        if choice.get("kind"):
            choice_lines.append(f"- 类型：{choice.get('kind')}")
        if choice.get("sourceUrl"):
            choice_lines.append(f"- 来源：{choice.get('sourceUrl')}")
        if choice.get("integrationPlan"):
            choice_lines.append(f"- 集成方案：{choice.get('integrationPlan')}")
        markdown += "\n".join(choice_lines)

    tech_stack = dict(draft.tech_stack)
    # 全栈契约必须把数据库引擎提升为一级字段：Coder 与部署配置都依赖它。
    # sqlite 仅用于本地测试；生产选型为 mysql / postgresql。
    database_engine = ""
    relations = list(draft.relations)
    if shape == "full_stack_system" and not visual_v0:
        database_engine = (
            normalize_database_engine(
                tech_stack.get("databaseEngine") or tech_stack.get("database")
            )
            or "mysql"
        )
        tech_stack["databaseEngine"] = database_engine
        if not relations and not existing_source:
            # 旧 checkpoint / 模型漏写 relations：按 DDL 外键列确定性推导。
            # 存量项目已有真实数据库，禁止从增量 DDL 凭空推导全量关系。
            relations, _ = normalize_table_relations(
                parse_ddl_table_columns(draft.database_ddl),
                [],
                derive_when_empty=True,
            )

    frontend_routes = list(draft.frontend_routes)
    components = list(draft.components)
    rebuilt_for_codegen = False
    if backend_binding:
        # 后端绑定阶段以用户冻结的虚拟树为准，绝不重新生成或覆盖。
        # 模型重写契约时容易漏掉部分页面 / 组件（Iter6 曾从 4 路由掉到 1），
        # 这里用冻结树确定性地补齐，避免结构化契约与画布事实分叉。
        visual_payload = dict(frozen_visual_document or {})
        if visual_payload:
            frontend_routes = _frontend_routes_from_visual(
                visual_payload, frontend_routes
            )
            components = _components_from_visual(visual_payload, components)
    else:
        visual_payload = dict(draft.visual_document or {})
        if visual_payload and not existing_source:
            # 模型手写的视觉树可能含 fixed / absolute 等绝对定位类，
            # FrontendCoder 的流式布局门禁会直接拒绝。这里在契约装配
            # 阶段就用同一份前缀表判定并确定性重建，避免用户确认后才
            # 在 CodeGen 阶段失败。
            try:
                candidate = VisualDocument.model_validate(visual_payload)
            except Exception:  # noqa: BLE001 - 非法树交给后续校验报告
                candidate = None
            if candidate is not None:
                forbidden = find_forbidden_layout_tailwind(candidate)
                if forbidden:
                    visual_payload = {}
                    rebuilt_for_codegen = True
    component_interactions = _filter_interactions_for_components(
        components,
        _synthesize_upload_interactions(
            components,
            draft.component_interactions,
            draft.api_routes,
            existing_source=existing_source,
            shape=shape,
        ),
    )
    if (
        not existing_source
        and not backend_binding
        and not visual_v0
        and shape in {"lightweight_web", "full_stack_system"}
        and not visual_payload
    ):
        # 旧 checkpoint / 直接调用 assemble 的兼容兜底。
        visual_payload = build_visual_document_from_contract(
            title=_visual_title(draft),
            page_layout=draft.page_layout,
            components=draft.components,
            interactions=draft.component_interactions,
            api_routes=draft.api_routes,
            frontend_routes=draft.frontend_routes,
        )
    visual_document = (
        VisualDocument.model_validate(visual_payload)
        if (
            not existing_source
            and shape in {"lightweight_web", "full_stack_system"}
            and visual_payload
        )
        else None
    )
    assumptions = list(draft.assumptions)
    if rebuilt_for_codegen:
        assumptions.append(
            "视觉树含绝对定位样式（fixed / absolute 等），已按组件清单"
            "确定性重建以通过 CodeGen 流式布局门禁。"
        )

    return ArchitectContract(
        contract_id=contract_id,
        run_id=run_id,
        app_shape=shape,  # type: ignore[arg-type]
        project_mode=project_mode,  # type: ignore[arg-type]
        output_phase=output_phase,  # type: ignore[arg-type]
        quality_tier=quality_tier,  # type: ignore[arg-type]
        agent_policy=_default_agent_policy(),
        # 计划级成本 / 质量协商结果随契约冻结，避免执行阶段被悄悄改写。
        execution_policy=dict(execution_policy or {}),
        status="AWAITING_CONFIRMATION",
        confidence_score=confidence_score,
        threshold=threshold,
        source_hash=source_hash,
        contract_markdown=markdown,
        tech_stack=tech_stack,
        database_engine=database_engine,
        api_routes=draft.api_routes,
        database_ddl=draft.database_ddl,
        relations=relations,
        component_interactions=component_interactions,
        frontend_routes=frontend_routes,
        page_layout=draft.page_layout,
        components=components,
        visual_document=visual_document,
        ui_logic=draft.ui_logic,
        frontend_data_model=draft.frontend_data_model,
        script_spec=draft.script_spec,
        implementation_path=draft.implementation_path,
        assumptions=assumptions,
        include_ai_capability=draft.include_ai_capability,
        skeleton_mode=draft.skeleton_mode,
        citations=citations,
        created_at=datetime.now(timezone.utc),
    )
