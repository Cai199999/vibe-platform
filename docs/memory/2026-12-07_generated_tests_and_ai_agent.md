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
