"""AI Core 配置。

所有配置只从环境变量 / .env 读取，禁止在代码中硬编码宿主机绝对路径。
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """服务配置。

    命名规则：环境变量使用大写形式，例如 ``SANDBOX_IMAGE`` 对应 ``sandbox_image``。
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "local"
    service_name: str = "python-ai"
    service_version: str = "0.1.0"

    # 链路追踪：默认关闭；compose / 生产通过 OTEL_ENABLED=true 打开。
    otel_enabled: bool = False
    # 标准环境变量 OTEL_EXPORTER_OTLP_ENDPOINT 自动映射到该字段。
    otel_exporter_otlp_endpoint: str = "http://otel-collector:4318/v1/traces"
    otel_sampling_ratio: float = 1.0

    # Architect 中心制协作：报告失败是否阻断主流程（默认观察 + 告警）。
    collaboration_fail_closed: bool = False
    # 快速通道：Architect 在 Run 启动时预授权标准链路直连。
    collaboration_fastpath_enabled: bool = True
    collaboration_fastpath_ttl_seconds: float = 3600.0
    collaboration_fastpath_max_steps: int = 100
    collaboration_fastpath_edges_path: str = "config/collaboration/fastpath_edges.yaml"
    # 应用层评测飞轮：反馈 / 数据集 / 候选台账落盘目录（容器内 data/ 已挂载）。
    flywheel_enabled: bool = True
    flywheel_data_dir: str = "data/flywheel"
    # 通用任务计划持久化：按租户保存，支持重启后回读与状态恢复。
    generic_plan_dir: str = "data/plans"
    # 统一决策审计台账：按租户追加 JSONL + 哈希链。
    decision_ledger_dir: str = "data/decisions"
    # A2A 允许矩阵运行时门禁：越权边直接拒绝并写审计台账。
    a2a_runtime_gate_enabled: bool = True
    # 越权事件跨副本归档：Redis 不可用时回退进程内列表。
    a2a_violation_archive_enabled: bool = True
    a2a_violation_redis_prefix: str = "vibe:a2a:violations"
    # canary 初始流量百分比；候选必须人工审批后才能进入灰度。
    flywheel_canary_percent: int = 10
    # 仅评测用：强制指定候选 ID，跳过灰度分桶；默认空，不影响正常流量。
    flywheel_force_candidate: str = ""
    # 多服务生成原型的产物根目录（容器内 /tmp，接口直接回传摘要）。
    generated_apps_root: str = "/tmp/vibe-generated-apps"

    # Direct Ops 提交后把最新源码同步到 BFF 持久化快照。
    bff_base_url: str = "http://java-bff:8080"
    source_snapshot_sync_enabled: bool = True
    source_snapshot_sync_timeout_seconds: float = 3.0
    source_snapshot_queue_enabled: bool = True
    source_snapshot_queue_path: str = "data/source-sync-queue.json"
    source_snapshot_retry_interval_seconds: float = 15.0
    # Direct Ops 成功后异步同步快照；Git commit 仍同步完成。
    source_snapshot_async: bool = True

    # M1 只做占位；M2 由 ModelRouter 统一读取。
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-chat"

    # ------------------------------------------------------------
    # 模型分级路由（ModelRouter）
    # ------------------------------------------------------------
    # 解析优先级：任务级覆盖 > 层级模型 > deepseek_model。
    # 留空表示回退到上一级，避免强制配置。
    model_fast_name: str = ""
    model_strong_name: str = ""
    # 用户显式要求“使用 v4”时临时切换到的模型；默认不启用。
    model_v4_name: str = "deepseek-v4-pro"
    # 临时 v4 覆盖的有效期；到期自动回到默认 flash。
    model_override_ttl_seconds: int = 7200
    model_fast_temperature: float = 0.0
    model_strong_temperature: float = 0.2
    # 确定性节点：Planner / Architect 负责需求理解与提问，温度必须足够低，
    # 否则同一份输入会在“直接执行”和“随机反问”之间漂移。
    model_planner_temperature: float = 0.1
    model_architect_temperature: float = 0.1
    # 任务级覆盖：只配置需要偏离层级的节点。
    model_routing_name: str = ""
    model_validation_name: str = ""
    model_summary_name: str = ""
    # 用户消息意图分级（高优：需求变更 / 约束；低优：闲聊 / 重复）。
    model_intent_name: str = ""
    model_planner_name: str = ""
    model_coder_name: str = ""
    model_architect_analyze_name: str = ""
    model_architect_contract_name: str = ""
    model_architect_helper_name: str = ""
    # 澄清之前的“方案侦察”：只输出短 JSON（领域 / 能力 / 检索词）。
    model_solution_discovery_name: str = ""
    model_solution_discovery_temperature: float = 0.0

    # ------------------------------------------------------------
    # 方案侦察：在正式澄清前检索可复用方案（GitHub / 本地目录）
    # ------------------------------------------------------------
    # auto：优先 GitHub，失败回退本地；github：只联网；local：只本地；
    # off：关闭检索，仅给出自研方案。测试用 mock 注入确定性候选。
    github_token: str = ""
    reuse_search_provider: str = "auto"
    reuse_search_timeout_seconds: float = 6.0
    reuse_search_cache_ttl_seconds: int = 86400
    reuse_search_cache_dir: str = "data/reuse_search_cache"
    reuse_search_max_queries: int = 3
    # 代码生成任务（Coder / BackendCoder 修复）输出完整文件，JSON 字符串化
    # 后很容易超过网关默认 4096；单独抬高上限。
    coder_max_output_tokens: int = 8192

    # 复用宿主机 Docker Redis。RUN_STORE_BACKEND=redis 时用于 Run 事件 /
    # 快照 / 已确认契约持久化；不可用时自动回退内存。
    redis_host: str = "127.0.0.1"
    redis_port: int = 6379
    redis_password: str = ""
    redis_db: int = 0
    run_store_backend: str = "memory"  # memory | redis | auto
    run_store_redis_prefix: str = "vibe:run-store"
    run_event_ttl_seconds: int = 24 * 3600
    run_snapshot_ttl_seconds: int = 7 * 24 * 3600
    run_event_max: int = 2000
    # 多副本项目写锁：默认关闭，单进程使用本地锁；开启后走 Redis SET NX。
    distributed_lock_enabled: bool = False
    distributed_lock_ttl_seconds: int = 300

    # ------------------------------------------------------------
    # Sandbox（LocalDockerSandbox）
    # ------------------------------------------------------------
    # python-ai 容器内通过挂载的 /var/run/docker.sock 访问宿主 Docker。
    docker_host: str = "unix:///var/run/docker.sock"
    docker_api_timeout_seconds: int = 600

    # 预构建的 React + Vite 沙盒镜像。首次使用且镜像不存在时，会基于
    # sandbox_template 目录自动构建。
    sandbox_image: str = "vibe-platform/sandbox-react:dev"
    sandbox_template_dir: str = "/app/sandbox_template"
    sandbox_workdir: str = "/app"
    # 跨沙盒共享 npm 缓存卷：每个全栈任务都要给 server/ 安装依赖，
    # 冷缓存会把 BuildVerifier 拖到一分钟以上。空字符串表示不挂载。
    sandbox_npm_cache_volume: str = "vibe-sandbox-npm-cache"
    sandbox_dev_port: int = 5173
    # 草稿预览端口：与主预览同时发布，审批前 iframe 指向这里。
    sandbox_draft_port: int = 5174
    # 草稿 worktree 根目录（容器内）；不能放在 /app 之下，避免主 Vite
    # 文件监听把草稿产物当成源码。
    sandbox_draft_root: str = "/app-drafts"
    # 草稿预览启动超时；Vite 首次冷启动可能慢于主预览。
    sandbox_draft_start_timeout_seconds: int = 90
    # 孤儿草稿回收：python-ai 重启后内存态草稿登记丢失，容器内的 worktree
    # 与草稿预览进程会残留。只回收“未被当前进程登记且目录 mtime 超过 TTL”
    # 的草稿，活跃审批永远不碰。TTL <= 0 表示停用回收。
    sandbox_draft_orphan_ttl_days: int = 7
    sandbox_draft_gc_enabled: bool = True
    # 后台回收间隔；启动时会立即执行一次，便于重启后尽快收敛。
    sandbox_draft_gc_interval_seconds: int = 6 * 3600

    # 停止状态沙盒容器回收：python-ai 重启或异常退出后，已 Exited 的
    # 容器不会再被任何 Run 引用。只清理超过 TTL 且未在当前进程登记表
    # 中的容器，运行中的沙盒永远不碰。
    sandbox_container_gc_enabled: bool = True
    sandbox_container_orphan_ttl_days: int = 7
    sandbox_container_gc_interval_seconds: int = 6 * 3600

    # 运行中沙盒的空闲回收：最后一次 API / 文件操作超过 TTL 后销毁，
    # 防止“生成完不关页面”长期占内存。预览页本身不产生后端调用，
    # 因此 TTL 默认 30 分钟；需要长期预览可调大或关闭。
    sandbox_idle_gc_enabled: bool = True
    sandbox_idle_ttl_seconds: int = 1800
    sandbox_idle_gc_interval_seconds: int = 300

    # 全局 Run 并发舱壁：同一进程最多同时执行 N 个 Graph。超出上限的
    # Run 在各自后台线程排队，HTTP 仍立即返回 202，不改变交互语义。
    max_concurrent_runs: int = 8

    # 浏览器访问预览端口时使用的主机名。M1 为单机开发，默认 127.0.0.1。
    sandbox_preview_host: str = "127.0.0.1"

    sandbox_memory_mb: int = 768
    sandbox_cpu_limit: float = 1.0
    sandbox_pids_limit: int = 256
    sandbox_start_timeout_seconds: int = 90
    sandbox_verify_timeout_seconds: int = 180
    # 导入项目需要先执行 npm install；首次安装依赖远慢于启动预装模板。
    sandbox_import_timeout_seconds: int = 300

    # 单次响应返回的最大日志字符数，避免把超长构建日志塞进 HTTP 响应。
    sandbox_log_max_chars: int = 60_000

    # 单文件 / 单次请求的文件体积上限，防止误传大文件。
    sandbox_max_file_bytes: int = 1_048_576
    sandbox_max_total_bytes: int = 5_242_880

    # 项目导出包上限（已排除 node_modules / .git / dist，正常源码项目远小于该值）。
    sandbox_max_export_bytes: int = 33_554_432

    # ------------------------------------------------------------
    # 项目导入（Zip / 图片）
    # ------------------------------------------------------------
    # 上传包 / 图片硬上限；在 FastAPI 读完请求体后立刻校验，避免 zip 炸弹。
    import_max_archive_bytes: int = 33_554_432
    import_max_image_bytes: int = 12_582_912
    import_max_uncompressed_bytes: int = 134_217_728
    import_max_entries: int = 4_000
    # 返回给前端的文本源码预算；超出部分仍留在沙盒中，只是不进入浏览器状态。
    import_max_text_files: int = 400
    import_max_text_bytes: int = 8_388_608

    # 图片导入视觉模型。协议固定为 OpenAI Chat Completions 兼容的
    # image_url 消息；没有配置密钥时使用确定性 Mock，保证离线演示可用。
    vision_api_key: str = ""
    vision_base_url: str = "https://api.openai.com/v1"
    vision_model: str = "gpt-4o"
    vision_timeout_seconds: int = 90
    vision_max_image_side: int = 1600

    # ------------------------------------------------------------
    # Agent
    # ------------------------------------------------------------
    # LangGraph 单次执行的最大步数；3 次修复 + 7 个节点远低于该值。
    agent_graph_recursion_limit: int = 60

    # Supervisor：企业 CustomAgent Manifest 目录。
    # 只加载 JSON 声明，不执行代码；目录不存在时忽略。
    supervisor_custom_agents_dir: str = "config/custom_agents"
    # 内置 Agent Manifest 根目录；留空则使用 ai_core/ 下各 Agent 目录。
    # 仅允许指向声明文件，部署时应指向只读路径。
    supervisor_agent_manifest_dir: str = ""

    # HITL：Planner 置信度低于该阈值时触发澄清；请求可通过
    # options.confidenceThreshold 覆盖。
    agent_clarification_threshold: float = 0.7
    # 澄清最长等待时间；回答接口超时返回 CLARIFICATION_EXPIRED。
    agent_clarification_ttl_hours: int = 24
    # Diff 审批最长等待时间；超时决策返回 APPROVAL_EXPIRED 并回滚沙盒。
    agent_approval_ttl_hours: int = 24
    # Reflection：同一实现偏好累计多少次成功修改后，才作为默认值注入 Prompt。
    agent_preference_min_evidence: int = 2
    # Planner / Coder 结构化输出校验失败后的自修复重试次数。
    # 每次重试都会把上一次原始输出与校验错误回传模型，要求只修复不合法字段；
    # 0 表示关闭（首次失败直接走节点级重试 / 降级）。
    agent_json_retry_limit: int = 1
    # Coder 节点硬超时：结构化输出 + 模型调用整体超过该秒数立即熔断。
    # 30 秒足够生成常规页面，超时通常意味着标注范围过大或模型卡死。
    agent_coder_timeout_seconds: float = 30.0
    # 首次超时后的降级重试：压缩上下文 + FAST 模型，优先尽快返回局部补丁。
    # 仍失败时不再直接判死，而是返回可恢复错误，由前端提供“转后台运行”。
    agent_coder_retry_timeout_seconds: float = 20.0
    # 用户显式选择“转后台运行”时允许的更长时间；后台 Run 由 SSE 持续推送，
    # 用户可以继续圈选，完成后由 Toast 通知。
    agent_coder_background_timeout_seconds: float = 240.0
    # 每个 Run 的内存事件缓冲上限；生产切换 Redis Stream 后由 stream TTL 管理。
    agent_event_buffer_size: int = 2000

    # ------------------------------------------------------------
    # 项目级写锁 / Direct Ops
    # ------------------------------------------------------------
    # AI Run（promote / fullstack）与 Direct Ops 共享同一把项目写锁。
    # Direct Ops 追求低延迟，等待超过该时限直接返回 DIRECT_PROJECT_BUSY。
    project_write_lock_timeout_seconds: float = 30.0
    direct_ops_lock_timeout_seconds: float = 3.0
    direct_ops_max_text_chars: int = 2000
    direct_ops_changelog_limit: int = 200
    # ChangeLog 落盘路径；容器内 data/ 已挂载到宿主机，重启后仍可读取。
    direct_ops_changelog_path: str = "data/changelog.jsonl"

    # ------------------------------------------------------------
    # Token 成本优化
    # ------------------------------------------------------------
    # 对话历史超过阈值才压缩；摘要长度硬上限，防止压缩本身变成新负担。
    history_summary_token_threshold: int = 3000
    history_summary_max_chars: int = 200
    # Token 费用核算：价格单位「货币金额 / 100 万 tokens」。
    # 默认使用 DeepSeek 目录价，可在部署环境按实际账单覆盖，例如：
    # LLM_PRICING={"deepseek-chat":{"input":2,"cached_input":0.5,"output":8}}
    llm_pricing: dict[str, dict[str, float]] = {}
    llm_cost_currency: str = "CNY"
    # 分层压缩：旧消息摘要，最近 N 轮原文保留。1 轮 = user + assistant。
    history_recent_turns: int = 10
    # 每 N 轮生成一次局部摘要，写入 local_summary.md。
    history_local_summary_interval: int = 10
    history_local_summary_max_chars: int = 600
    # tiktoken 编码名；模型不可用时自动回退到字符密度估算。
    context_token_encoding: str = "cl100k_base"
    # 项目上下文记忆目录（容器内 /app/data/project_memory）。
    context_memory_dir: str = "data/project_memory"
    # 工具完整结果落盘；Prompt 只保留预览 + sha256。
    tool_output_preview_chars: int = 2000
    # 全局摘要 / 用户画像长度上限。
    context_global_summary_max_chars: int = 1200
    context_user_profile_max_chars: int = 600
    # 构建失败时回传给模型的代码上下文行数（报错行前后各 N 行）。
    error_context_lines: int = 10
    error_context_max_chars: int = 2000

    # 声明式 Skill 目录：*.skill.json，由 AgentRegistry 加载，并在 UI Agent
    # 运行时把 systemPrompt 追加进模型上下文。
    skills_dir: str = "config/skills"

    # 示例 Shell Tool：默认关闭。开启后也只允许只读命令、限定工作目录，
    # 绝不把宿主 AI Core 的任意命令执行能力直接暴露给模型。
    tool_shell_enabled: bool = False
    tool_shell_workdir: str = "/tmp/vibe-toolbox"
    tool_shell_timeout_seconds: int = 10
    tool_shell_max_output_chars: int = 20_000

    # DuckDuckGo 搜索 Tool：默认开启；端点 / 超时 / 结果数均由服务端控制。
    tool_web_search_enabled: bool = True
    tool_web_search_endpoint: str = "https://html.duckduckgo.com/html/"
    tool_web_search_fallback_endpoint: str = "https://lite.duckduckgo.com/lite/"
    tool_web_search_timeout_seconds: float = 8.0
    tool_web_search_max_results: int = 5
    tool_web_search_user_agent: str = (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    )

    # ------------------------------------------------------------
    # MCP（Model Context Protocol）
    # ------------------------------------------------------------
    # 标准 MCP stdio Server 列表。每项：
    #   {"name":"vibe_demo","transport":"stdio","command":"python",
    #    "args":["scripts/mcp_server_demo.py"],"enabled":true,
    #    "allowed_tools":["get_current_time"],"timeout_seconds":10}
    # 只允许服务端配置，绝不接受浏览器传入。
    mcp_enabled: bool = True
    mcp_call_timeout_seconds: float = 10.0
    mcp_servers: list[dict[str, Any]] = []

    # ConsistencyVerifier 的真实数据库结构验收：启动内置 SQLite MCP，
    # 把生成 DDL 执行到临时库并查询 sqlite_master / PRAGMA table_info。
    schema_mcp_enabled: bool = True
    # MCP 进程的 Python 解释器；留空使用当前 AI Core 的解释器。
    schema_mcp_python: str = ""
    # MCP Server 脚本；留空使用 ai_core/mcp_servers/sqlite_mcp.py。
    schema_mcp_script: str = ""
    schema_mcp_timeout_seconds: float = 15.0
    # 默认严格：MCP 不可用 / DDL 不可执行都阻断构建。排障环境可设 false。
    schema_mcp_strict: bool = True

    # ------------------------------------------------------------
    # L3 生产级：真实 MySQL 迁移验收
    # ------------------------------------------------------------
    # 复用 ~/Workspace/infra 的 MySQL；只在一次性临时库中执行迁移，
    # 绝不触碰 MYSQL_DATABASE 业务库。容器内 host 使用 host.docker.internal。
    mysql_host: str = "host.docker.internal"
    mysql_port: int = 3306
    mysql_database: str = "geo_ai_db"
    mysql_user: str = "root"
    mysql_password: str = "root"
    quality_mysql_verify_enabled: bool = True
    quality_mysql_timeout_seconds: float = 8.0

    # ------------------------------------------------------------
    # BackendCoder LLM 自愈
    # ------------------------------------------------------------
    # 模板默认生成；仅当 Applier 判为 CODE_DEFECT / 一致性要求重建 JOIN
    # 时，才把诊断反馈交给 LLM 重写 server/index.js。关闭后退化为纯模板。
    fullstack_llm_repair_enabled: bool = True
    # 生成完成后的可选测试验收（TestAgent）；默认关闭，避免拖慢正常生成。
    fullstack_test_agent_enabled: bool = False
    fullstack_test_agent_tier: str = "L1"
    fullstack_test_agent_timeout_seconds: int = 20

    # ------------------------------------------------------------
    # Architect（M2.5 全栈架构澄清与 Path 生成）
    # ------------------------------------------------------------
    architect_confidence_threshold: float = 0.85
    architect_max_clarification_rounds: int = 10
    architect_contract_repair_limit: int = 3
    # JSON 结构化输出：DeepSeek JSON Output + Pydantic 校验失败回传重试。
    architect_structured_output: bool = True
    # 契约单次输出包含完整 VisualDocument，DeepSeek 默认 4096 容易被截断；
    # 这里显式抬高上限（DeepSeek 支持 8192），并按任务只给 Architect 使用。
    architect_max_output_tokens: int = 8192
    architect_json_retry_limit: int = 2
    # 连接级瞬态错误（流式连接中断 / 网关 502 / 超时）在每次 JSON
    # 修复尝试内部最多再重试 N 次；与“格式不合法的修复重试”分开计。
    architect_llm_retry_limit: int = 2
    architect_graph_recursion_limit: int = 80
    # 混合 RAG：BM25（硬性规范）+ Chroma 向量检索（企业长文档）。
    architect_rag_provider: str = "hybrid"
    architect_rag_top_k: int = 5
    architect_knowledge_dir: str = "knowledge/fullstack"
    # 企业长文档目录：单独使用 Chroma 时读取该目录。
    enterprise_knowledge_dir: str = "knowledge/enterprise_docs"
    # Hybrid 在同一语料上做 BM25 + 向量双路召回，避免跨语料 RRF 排名失真。
    # knowledge/ 同时包含 fullstack 规范与 enterprise_docs 长文档。
    rag_knowledge_root: str = "knowledge"
    # 本地向量库持久化目录；容器内位于挂载的 /app/data 下。
    chroma_persist_dir: str = "data/chroma"
    chroma_collection_name: str = "enterprise_docs"
    chroma_hybrid_collection_name: str = "knowledge_corpus"
    # RRF 平滑常数与每路召回扩张倍数：candidate_k = top_k * multiplier。
    rag_hybrid_rrf_k: int = 60
    rag_hybrid_candidate_multiplier: int = 3
    # Planner 的 RAG 召回数量；与 Architect 解耦，避免计划 Prompt 过长。
    agent_rag_top_k: int = 3
    # 源码上下文预算：防止超大项目把 Prompt 撑爆。
    architect_source_max_bytes: int = 200_000
    architect_source_max_files: int = 80
    # 澄清阶段不能被沙盒读取拖死：超时后回退到请求中的 files。
    architect_source_timeout_seconds: float = 5.0


@lru_cache
def get_settings() -> Settings:
    """进程内单例，避免每次请求重复解析环境变量。"""
    return Settings()
