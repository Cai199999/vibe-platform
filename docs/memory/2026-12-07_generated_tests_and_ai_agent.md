# 2026-12-07 · 生成工程自动测试 + 真实 API Agent

## 生成工程自带自动测试

- 新增 `GENERATED_API_TEST_TEMPLATE` → 每个全栈工程写入
  `tests/api.test.mjs`（Node 内置 `node:test`，无新依赖）。
- 测试自行启动 `server/index.js`（临时 `DATA_DIR`、随机端口），覆盖：
  - `/api/health` 200；
  - 缺少必填字段返回 **422**；
  - 核心实体 CRUD：POST 201 → GET → PATCH 持久化 → DELETE →
    GET 404；
  - 集合分页；
  - AI 应用额外校验 `/api/v1/ai/chat`：无 Key 返回 503
    `AI_NOT_CONFIGURED`。
- 支持鉴权工程：检测 `server/auth.js` 后自动用
  `admin/admin123` 登录并带 Bearer。
- `package.json` 的 `test` 强制为 `node --test`
  （sandbox 模板 / 视觉 CodeGen / BackendCoder 合并三处一致）。
- `BuildVerifier` 在 `npm run build` 成功后执行 `npm run test`：
  - 成功发 `fullstack.tests.passed`，节点摘要带“自动测试通过”；
  - 失败按质量档位阻塞或告警。
- 真实验证：
  - todo 生成 31 个文件，BuildVerifier 摘要
    “npm run build 通过（6404ms），自动测试通过（1292ms）”；
  - 沙盒内手工 `npm test` **4/4 pass**。

## 真实 API Agent

- `includeAiCapability=true` 的契约生成：
  - 后端 `POST /api/v1/ai/chat`、`/api/v1/ai/analyze`，使用
    `openai` SDK；
  - 新增 `OPENAI_BASE_URL`，支持 DeepSeek / 自建 OpenAI 兼容网关；
  - `.env.example`、部署文档与 manifest 同步。
- G1 任务集新增 `ai_agent`（AI 客服 Agent，9 个任务）。
- 真实生成 `ai_agent`（157.9s，Architect ¥0.065152）：
  - 契约 `includeAiCapability=true`，生成 31 个文件；
  - 在沙盒内以 DeepSeek Key + `OPENAI_BASE_URL=https://api.deepseek.com`
    + `deepseek-chat` 启动真实服务；
  - `POST /api/v1/ai/chat` 返回 **200**，真实模型回复：
    “我是DeepSeek……能帮客服快速生成话术、总结对话、翻译多语言……”
  - 证明生成应用可以接真实 LLM API，而不是 Mock。
- 边界：AI 端到端验证使用平台 DeepSeek Key；未验证第三方 API
  （天气 / 支付等）的通用 OpenAPI 接入；`OPENAI_API_KEY` 仍需部署方
  注入。

## 验证

- 全量 Python **1120 项通过**（首次跑出 5 个 mock 期望差异，已补
  BuildVerifier 的 `verify("test")` 调用）。
- 生成工程测试 4/4；真实 Agent chat 200。
- 本轮 AI 运行关闭了 G1 UI 验收（`G1_UI_ACCEPTANCE=0`），未做聊天
  界面 Playwright 交互验收。

## AI Agent P0 优化（同日追加）

### 交互接线

- `compile_visual_document` 新增 `ai_chat_enabled`：AI 契约自动生成
  `src/AiChatPanel.jsx` 并在首个页面渲染。
- 面板真实调用 `/api/v1/ai/chat`：维护多轮 messages、loading
  “思考中…”、错误提示、Enter 发送 / Shift+Enter 换行、清空对话。
- 不再只有静态 `MessageInput/SendButton` 视觉节点。

### 后端稳态

- `OPENAI_TIMEOUT_MS`（默认 30s）请求超时；
- 429/5xx/网络错误最多 3 次、400ms×attempt 退避；
- `OPENAI_MAX_TOKENS`（默认 800）；
- `AI_CONTEXT_MAX_CHARS`（默认 24000）从最旧消息开始裁剪；
- 默认 system prompt（`OPENAI_SYSTEM_PROMPT` 可覆盖）；
- 响应返回 `usage`、`latencyMs`、`contextMessages`；
- env 示例 / 部署文档 / manifest 同步。

### 验证

- 真实生成 `ai_agent`（160s，Architect ¥0.05058）：32 个文件，
  `AiChatPanel.jsx` 已注入，`<AiChatPanel />` 出现在 App.jsx。
- Playwright（mock 上游）：初始问候、用户消息回显、助手回复、
  清空对话、错误提示全部通过，0 page error。
- 真实 DeepSeek：200，810ms（服务端 `latencyMs=686`），
  usage 39+28=67 tokens，`contextMessages=2`；system prompt 生效，
  不编造退货政策。
- 生成测试含 “AI chat endpoint ... fails closed without key”，
  BuildVerifier 自动测试 **1681ms 通过**。
- 全量 Python **1122 项通过**。

### 仍未做

- 流式输出（SSE）；
- 对话落库与历史摘要；
- 金标 AI 质量评测（相关性/幻觉/多轮一致性）；
- 工具调用 / RAG。

## AI Agent P1（流式 / 持久化 / 工具 / 评测，同日追加）

### 流式与工具

- 新增 `POST /api/v1/ai/chat/stream`：SSE `token` / `done` /
  `error`，`done` 带 usage、latencyMs、contextMessages。
- 新增 `POST /api/v1/ai/agent`：DeepSeek/OpenAI 工具循环，
  tools = `search_conversations`（查历史会话）与 `get_current_time`，
  最多 4 轮，返回 `toolCalls` 轨迹。
- 真实 DeepSeek 流式：首 token **810ms**，总 **1078ms**，
  usage 75 tokens；Agent 工具调用：
  `search_conversations` 命中历史记录并引用会话 ID。
- AiChatPanel 默认走 SSE；勾选“使用工具”切换 Agent 端点，
  展示已调用工具。Playwright（mock SSE/agent）：流式回复、
  工具回复、工具轨迹、历史回灌全部通过，0 page error。

### 对话持久化

- 后端 `persistAiTurn`：核心表含 question/answer 时自动落库；
  其它表失败只告警。
- `GET /api/v1/ai/history` 返回最近 20 轮；面板同时支持从
  核心集合回灌（`persistEndpoint`）。
- 真实验证：流式调用后 history 返回 4 条（含种子 + 新对话），
  Agent 能检索到该轮问题与回答。

### AI 质量评测

- 新增 `scripts/ai_agent_eval.mjs`：6 条金标用例（问候、能力、
  不编造政策、简洁、工具查询、工具时间），断言关键词 / 禁止项 /
  字数 / 工具调用；输出 passRate、P50/P95、token。
- 沙盒真实评测：**6/6 PASS**，P50 **913ms**，P95 **1835ms**，
  1519 tokens，2 个工具用例命中。
- 生成测试新增 AI history 与 chat/stream/agent 无 Key 503 用例；
  BuildVerifier 自动测试 **1691ms 通过**。
- 全量 Python **1122 项通过**。

### 仍未做

- 历史摘要压缩（当前按字符预算裁剪）；
- 真实 RAG 语料检索（当前工具只查会话表）；
- 人工质量评分与多轮一致性金标。

## 可追踪与可检测（同日追加）

### 平台生成链路

- OTel drill 复验：trace `8bf66e06…`，10 span，覆盖
  `java-bff → python-ai → sandbox.docker_version`，`ok=true`。
- 平台已有可检测资产：告警（熔断/错误率）、门禁错误台账、
  统一决策台账、Run 事件/快照、Run/审批归档、Admin 指标。
- 缺口：完整生成链路有 traceId，但 LangGraph 节点/模型调用主要靠
 事件与日志，不是每个节点独立 span。

### 生成应用运行链路（新增）

- AI 中间件为 `/api/v1/ai/*` 注入 `X-Trace-Id`：
  - 接受调用方 traceId，缺省生成 `ai_<time>_<rand>`；
  - 响应头与 `data.traceId` 同时返回；
  - 结构化日志 `{"event":"ai.request", traceId, path, status,
    latencyMs, promptTokens, completionTokens, toolCalls}`。
- 新增 `GET /api/v1/ai/metrics`：requests / errors / token 总量 /
  P50 / P95；指标查询自身不计入统计。
- AiChatPanel 每次请求带 `X-Trace-Id`，失败时显示 traceId。
- 真实验证：
  - 传入 `X-Trace-Id=trc_ai_e2e_1`，响应头与 body 均回显；
  - metrics 从 0 → 57 tokens，p95 888ms；
  - 历史回灌修复（兼容 `{data:{items}}`），UI 历史加载通过；
  - Agent/流式链路在日志中带 toolCalls 与 token。
- 边界：生成应用目前是**应用内** traceId + 日志 + 指标，
  未接入平台 Collector/告警；模型与工具调用没有独立 span。

### 评测扩充

- `ai_agent_eval.mjs` 增加多轮记忆用例；真实评测 **7/7 PASS**，
  P50 **1013ms** / P95 **2101ms**，1169 tokens，2 个工具用例。

## 端到端 OTel：生成应用语义 Span（同日追加）

### 生成应用侧

- `server/otel.js`：手动 `NodeTracerProvider` + `BatchSpanProcessor` +
  OTLP/protobuf exporter；仅当 `OTEL_EXPORTER_OTLP_ENDPOINT` 设置时启用。
- 从 W3C `traceparent` 提取父上下文；span：
  - `ai.chat` / `ai.chat.stream`：model、contextMessages、tokens、latency；
  - `ai.agent`：model、tool_calls、tokens、latency；
  - `ai.tool.<name>`：tool、result_count，作为 agent span 子节点。
- AiChatPanel 每次请求生成 32 位 traceId + `traceparent`，与
  `X-Trace-Id` 同步；失败时展示 traceId。
- 依赖：`@opentelemetry/api`、`sdk-trace-node/base`、`resources`、
  `exporter-trace-otlp-proto`。

### Collector 修复

- OTLP 导出器使用 `Transfer-Encoding: chunked`；原接收器只读
  `Content-Length`，导致 body 为空、span 丢失。现已支持 chunked 解码，
  并记录 decode 失败与 body 字节数。

### 真实验证

- 生成应用以 `OTEL_SERVICE_NAME=vibe-ai-agent-final` 上报；
- 使用同一 `traceparent`（traceId `e1b2c3d4…f94`）调用 chat 与 agent；
- Collector 收到同一 trace 的：
  - `ai.chat`：deepseek-chat，42 tokens，latency 867ms；
  - `ai.tool.get_current_time`；
  - `ai.agent`：430 tokens，tool_calls=1，latency 1539ms。
- 平台自身 drill 仍为 10 span（BFF→Python→sandbox）。

### 仍需补齐

- 平台 Admin 对生成应用 span/metrics 的租户路由、采样与告警规则；
- UI → 平台 BFF → 生成应用的单 trace（当前分别是平台链路与
  应用运行链路，已统一 W3C 格式和 Collector）。

## 平台接管生成应用运行态（同日追加）

- Collector 新增按 `service` 与 `tenant.id|app.id` 聚合：
  spans / errors / errorRate / avg / max duration / lastTraceId /
  lastSpanName；`GET /summary` 输出。
- 生成应用 OTel resource 增加 `tenant.id`、`app.id`、`app.name`
  （`VIBE_TENANT_ID` / `VIBE_APP_ID` / `VIBE_APP_NAME`）。
- BFF：
  - `GET /api/v1/admin/otel/apps` 只读代理 Collector `/summary`；
  - `OtelAppAlertService` 每 60s 按 app 检查错误率，
    超过阈值发布 `APP_ERROR_RATE_HIGH:<appId>` 告警，
    带 lastTraceId / lastSpanName，复用现有告警台账/Webhook；
  - 配置 `VIBE_OTEL_APP_ALERT_*`。
- 真实验证：
  - 生成应用以 `tenant_demo / proj_demo / DemoApp` 上报；
  - Collector `/summary` 出现 `tenant_demo|proj_demo`，Admin API
    同时列出 `unknown|python-ai`、`unknown|java-bff` 与该应用；
  - BFF 新增 2 项告警测试。
- 全量验证：Python **1123**、BFF **73** 通过。

### 边界

- Collector 聚合是**进程内**统计，重启归零；JSONL 仍保留历史 span，
  但 `/summary` 不重建历史。
- 平台 UI 尚未展示该面板；告警检查默认 60s。
- UI → 平台 BFF → 生成应用仍是两条 trace；下一步需要预览入口
  透传 traceparent。

## 预览入口 traceparent：平台与生成应用同一 Trace（同日追加）

- BFF `GET /api/v1/otel/preview-trace`：
  - 显式创建 `preview.open` span（Micrometer Tracer）；
  - 返回 W3C `traceparent` 与 traceId；no-op tracer 时回退随机 ID。
- `ScaledPreview` 打开预览前拉取该 traceparent，附加到 iframe URL。
- 生成应用 `AiChatPanel` 从 `location.search` 读取 `traceparent`，
  其 AI/Agent 请求沿用同一 traceId，仅生成新的 spanId。
- 真实验证：
  - BFF `preview.open` 与生成应用 `ai.chat` 出现在同一 trace
    `1db594fa0809efe33c05bb26fcee5c4e`；
  - 面板发出的 `X-Trace-Id` / `traceparent` 与 BFF 返回的 traceId 一致；
  - 生成应用 span 仍带 tenant/app 资源属性并进入 Collector。
- 现在链路为：平台 BFF `preview.open` → iframe traceparent →
  生成应用 `ai.chat` / `ai.agent` / `ai.tool.*` → Collector `/summary`
  → Admin `/api/v1/admin/otel/apps` 与按应用告警。

### 验证

- Python **1123**、BFF **73**、前端 **115 + build** 全通过。

## 应用内 RAG / 低库存过滤 / Agent 流式（同日追加）

### 应用内 RAG

- 生成应用自动带 `knowledge/README.md`；Agent 新增
  `search_knowledge` 工具：
  - 扫描 `knowledge/**/*.md|txt`（`AI_KNOWLEDGE_DIR` 可覆盖）；
  - 中文 bigram + 英文单词打分，返回 Top-3 片段；
  - 进程内缓存，修改后重启生效。
- 真实验证：写入公司售后政策后询问“普通商品退货期限”，
  Agent 调用 `search_knowledge`（running/done），回答引用
  `company-faq.md` 并给出 **15 天**，usage 763 tokens，2.4s。

### 低库存过滤

- 后端 list handler 支持 `?lowStock=1`：DDL 同时有 `stock` 与
  `threshold` 时按 `stock <= threshold` 过滤（SQLite/ORM 双路径）。
- Visual CodeGen：页面标题含“低库存/预警”且字段含
  `stock`+`threshold` 时，自动给 DataList 加 `query={{lowStock:1}}`。
- 真实 inventory 沙盒：创建 stock=2/threshold=10 与
  stock=50/threshold=10 两条，`lowStock=1` 只返回第一条。
- 边界：若模型没有生成“低库存”页/组件，摘要卡仍是静态占位。

### Agent 流式

- 新增 `POST /api/v1/ai/agent/stream`：
  - 流式工具调用累积 → 执行工具（SSE `tool` running/done）→
    最终答案 `token` 流 → `done` 带 usage/toolCalls/traceId；
  - 最多 4 轮，超限返回 exhausted。
- AiChatPanel“使用工具”切换到该端点，实时展示工具状态与回答。
- 真实 RAG 调用即为该端点：SSE 中同时出现 token 与
  `search_knowledge` 事件。
- 生成测试 AI 端点清单新增 `agent/stream` 无 Key 503。

### 验证

- 全量 Python **1126** 通过。
- 真实 inventory 与 AI Agent 生成各 **1/1 PASS**。
