# 2026-12-08 · 按 Agent / 节点查看 Token 消耗

## 需求

管理端此前只有全局 Token / 成本 KPI，无法回答“每个 Agent 消耗了多少”。

## 实现

### 数据层

- `AdminMetricsService` 新增 `agentUsage`：
  - `scope=run`：按 Run 的 `agentId` 聚合，包含归档回灌，服务重启后仍可读；
  - `scope=node`：从事件 `payload.node` 聚合，覆盖 Architect 节点
    （契约起草 / 修复等）与 Fullstack 节点（DBACoder / BackendCoder /
    FrontendCoder / BuildVerifier 等），只统计当前进程收到的事件。
- 修复 Fullstack 用量漏计：`fullstack.completed` 的字段是 camelCase
  `tokenUsage`，此前只读 `usage`，导致全栈 Run 的 token 恒为 0。
- 节点中文名映射：已知节点显示中文，未知节点保留原始 node 名。

### API / UI

- `GET /api/v1/admin/metrics` 新增 `data.agentUsage[]`：
  `agentId / displayName / scope / inputTokens / outputTokens /
  totalTokens / calls / cost / currency / runs`。
- Admin 新增「Agent Token 消耗」面板：范围、输入、输出、合计、成本与
  消耗占比；Run 级与节点级分开展示，避免重复相加。
- 页脚文案更新：Run 级指标已从归档回灌，重启不清零；节点级仅本次进程。

## 验证

- BFF **77** 项测试通过（新增 2 条：节点归因、`tokenUsage` camelCase）。
- 前端 **117** 项 + build 通过。
- 实机 `GET /admin/metrics`：`agentUsage` 返回
  `architect_graph 全局架构师 213,334 tokens / ¥0.719012`。

## 边界

- 节点级消耗随进程重启归零；历史归档只有 Run 级用量，无法补出节点明细。
- 本次修复前归档的 Fullstack Run 存量用量为 0；修复后新 Run 正常累计。
