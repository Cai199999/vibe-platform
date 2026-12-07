# 2026-12-07 · 平台与产物评估 v4

评估时间：飞轮 v1.11 完成、AI Agent P0/P1、全链路 OTel 之后。
依据：全量 CI、平台自评、六目标事实、真实验收/评测与生成产物。

## 测试与平台自评

- 全量 `ci_local.sh` **PASS**：
  - Python **1123**
  - 前端 **115 + build**
  - BFF **73**
  - Eval gate：RAG OK / Planner OK / G1 stability NO_BASELINE
- 平台自评 **99.0 A**：
  - architecture / contract_loop / traceability / gates_repair /
    determinism / delivery / security / observability 均 **100**
  - production_readiness **90**（仅真实云端部署未过）
  - `reports/platform/platform-eval-20261207-064650.json`

## 六目标复评 v4

| 目标 | v3 | v4 | 主要变化 |
| --- | ---: | ---: | --- |
| G1 真实业务任务与量化 | 85 | **86** | 任务集 8→9（新增 AI Agent）；仍未跑完整 9 任务真实回归 |
| G2 完整后端工程体系 | 85 | **85** | 本轮无新增；实时指标仍在内存，云部署外部 |
| G3 任务规划与多 Agent | 88 | **88** | 生成应用具备工具调用；规划器仍确定性模板 |
| G4 上下文工程 | 88 | **89** | AI 历史压缩/摘要、会话回灌；企业语料 RAG 未做 |
| G5 评估与可观测 | 91 | **95** | 平台→生成应用→模型/工具同一 trace；租户/应用聚合与告警 |
| G6 人机协同 | 94 | **94** | 无新增 HITL 面；长时 Run 原地接管仍缺 |
| **综合** | **89** | **90** | 等权平均 89.5 |

### G5 关键证据

- 同一 trace `1db594fa…` 同时包含 `java-bff preview.open` 与生成应用
  `ai.chat`；
- 生成应用 span：`ai.chat` / `ai.chat.stream` / `ai.agent` /
  `ai.tool.*`，带 model、tokens、latency、tool_calls、tenant/app；
- Collector `/summary` 按 service 与 `tenant.id|app.id` 聚合；
  BFF `/api/v1/admin/otel/apps` 可查；
- `OtelAppAlertService` 按应用错误率告警，带 lastTraceId；
- 预览入口 traceparent 贯通平台与生成应用。

## 产物评估

### 4 个真实业务应用（既有产物）

- 平均 **73 / C**（ToDo 74 / CRM 73 / 库存 71 / 报销 74）。
- 通过：UI 4/4、实体 CRUD 6/6、分页/404/注入防护、生成期 build。
- 当时缺陷：筛选未贯通、子表外键缺失、低库存静态占位、
  空 POST 201 样例兜底、技术名文案。
- 说明：生成器随后已修“筛选贯通 / 关联选择 / 422 / 契约列名”，
  但这些**旧产物未重新生成**，分数保持原值。

### 最新 AI Agent 产物

对象：`reports/generated/2026-12-07T06-15-16-645-auto/ai_agent/`

| 维度 | 分数 | 证据 |
| --- | ---: | --- |
| 优化 | 85 | SSE 首 token 约 0.8–1s；timeout/重试/max_tokens/上下文预算/摘要/usage；无缓存/RAG |
| 评测 | 78 | 7 条金标真实验收 7/7；生成工程自动测试；缺人工质量与深幻觉评测 |
| 交互 | 90 | 真实流式对话、工具开关、历史回灌、清空、错误 traceId |
| 可观测 | 94 | traceparent 全链路、AI/工具 span、metrics/日志、租户聚合与告警 |
| **综合** | **87** | 后端与可观测强；前端外围视觉仍有静态文案 |

AI 质量实测（真实 DeepSeek）：

- 7/7 PASS：问候、能力、不编造政策、简洁、多轮订单记忆、
  工具查询历史、工具取时间；
- P50 **875ms**、P95 **2578ms**、**1297 tokens**；
- 2 个工具用例全部命中。

## 外部与剩余待办

- 人工复核产物并签署接受率（需要真人）。
- 真实 IdP、真实云端部署（需要凭据/账号）。
- G1 完整 9 任务真实回归未执行（当前为分任务真实 + 部分历史）。
- AI：企业语料 RAG、人工质量评分、工具模式流式输出。
- OTel：Collector 聚合进程内、重启归零；Admin 尚无专用看板；
  UI→平台 BFF→应用已同 trace，平台其他 UI 操作未统一。
- 生成器：旧业务产物需重新生成才能体现筛选/关联/422 修复。

## 边界

- 分数为人工判断分，与 v3 同口径等权平均；不是自动评分。
- 产物评分只对已生成文件与实测负责，不推断“重新生成必然更好”。

## 后续复验：完整 9 任务真实回归

- 真实 DeepSeek 全量 **9/9 PASS**，自动验收 **9/9**
  （含新增 `ai_agent`）。
- P50 **215.7s** / P95 **322.1s**，Architect 成本 **¥0.75265**。
  运行期间并行执行构建/测试，延迟应视为上界。
- 产物：`reports/generated/2026-12-07T06-56-29-047-auto/`（9 个应用，
  每个 31–33 个文件）。
- 新业务产物复验（todo/crm/inventory/expense）：
  - 空 POST 全部 **422**；
  - `status` 过滤实测 `__none__` 返回 0；
  - inventory 生成 `products 1-N movements` 与 product_id 下拉；
  - 但库存首页仍有空白指标卡 + 静态低库存，UI 技术名文案仍在。
- 业务产物重评：ToDo/CRM/库存/报销约 **74–78**（均值约 **76**，
  高于旧产物的 73），主要提升来自 422/过滤/关联；UI 完成度仍限制上限。
- AI Agent 在同一轮真实回归中 PASS 且 UI 验收通过。

### 信号调整

- G1：86 → **89**（完整 9 任务真实 9/9；人工接受率仍 PENDING）。
- 其余目标不变；综合仍为 **90**。

## Collector / Admin 增强

- Collector 启动时从 JSONL 回放聚合，`/summary` 重启不再归零
  （实测恢复 python-ai 38k+ / java-bff 25k+ spans）。
- AdminPage 新增「生成应用运行态」面板：应用/租户、spans、错误率、
  平均/最大延迟、最近 traceId 与 span。
- 前端 **115 + build**、Python **1124** 通过。

## 后续复验：UI 文案 humanization

- Visual CodeGen 对 CamelCase 组件名做确定性中文化：
  - `StatusFilter → 状态筛选`、`TaskCreateForm → 任务新增表单`、
    `SendButton → 发送`、`ConversationList → 会话列表`；
  - 中英混排（`提交MessageInput → 提交消息输入`）只替换 ASCII 标识符；
  - 未知英文（如 `VibeStudio`）保持原样，避免误伤品牌名。
- 输入框 placeholder 同样处理：`请输入title → 请输入标题`、
  `请输入keyword → 请输入关键词`。
- 真实 todo 生成（UI 验收 1/1）截图确认文案：
  「任务状态统计」「任务列表表格」「状态筛选器」「新建任务表单」
  「提交新建任务表单」。
- 全量 Python **1125** 通过。
- 说明：该修复发生在完整 9 任务回归之后，回归产物里的旧文案
  不代表最新生成器。
