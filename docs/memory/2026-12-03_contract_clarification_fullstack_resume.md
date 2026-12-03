# 2026-12-03 契约澄清闭环与全栈断点恢复

## 目标

让 Agent 无法解决的错误不再直接失败：

1. 记录错误原因；
2. 打包具体错误与业务目的；
3. 转入澄清状态；
4. 用户回答后继续修复，而不是反复重试或立刻要求重来。

同时继续用飞轮验证性能候选，但不牺牲质量。

## 交付

### 1. 契约校验接入 A2A 与目的澄清

- 契约校验失败写入 `error_router` 台账，发 `gate.error.routed`。
- 新增 `a2a.feedback`：`ConsistencyVerifier → Architect`，携带
  `issues / gateRoute / attempt / maxAttempts`，并写入 Architect 收件箱。
- `contract_repair_limit` 默认 1 → 3。
- 自动修复一次仍失败时进入 `AWAITING_CONTRACT_CLARIFICATION`，
  弹三个业务目的问题：
  - 这个功能最终要帮用户完成什么？
  - 页面上的哪些操作必须保留？
  - 数据希望怎么组织？
- 澄清 payload 同时带 `technicalErrors`（错误码 / 消息 / 阶段 / 负责 Agent /
  尝试次数），前端澄清表单展示具体错误。
- 用户回答后写入 `contract_feedback`，修订契约并重新校验。

### 2. 全栈失败非终态澄清

- `FullstackRunStatus` 增加：
  - `AWAITING_CLARIFICATION`
  - `HANDOFF_TO_ARCHITECT`
- `CODE` / `CONTRACT` 失败不再直接 `fullstack.failed`，改为：
  - 状态 `AWAITING_CLARIFICATION`；
  - 事件 `fullstack.clarification.required`；
  - SSE 保持打开；
  - 打包 `technicalErrors + purposeQuestions`。
- 环境 / 沙盒 / 内部错误仍走普通失败，不误触发澄清。
- BFF 新增：
  `POST /api/v1/runs/{runId}/fullstack/clarifications/{id}/answers`
  → Python 记录 `answers/comment`，返回 `revisionPrompt`。

### 3. CODE 断点恢复 / CONTRACT 交接

- `CONTRACT` 失败：
  - 用户回答后状态转 `HANDOFF_TO_ARCHITECT`；
  - 发 `fullstack.clarification.answered`；
  - 随后发终态 `fullstack.failed`，带 `revisionPrompt`；
  - 前端自动回到 Architect 修订契约。
- `CODE` 失败：
  - 用户回答后状态回到 `RUNNING`；
  - 发 `fullstack.resumed`；
  - 使用 LangGraph checkpoint 断点恢复：
    `graph.update_state(config, {"clarification_feedback": ...})`；
    `graph.invoke(None, config)`；
  - 澄清内容注入 LLM BackendCoder 修复 Prompt；
  - 不从 DBACoder 重新开始。
- 诊断开关 `FULLSTACK_DIAGNOSTIC_FAIL_NODE`（默认空）：
  指定节点在同一个 run 的首次执行失败一次，用于验证断点恢复。

### 4. 前端

- 契约澄清表单展示“具体错误”区块。
- 全栈失败弹窗同时展示：
  - 结构性矛盾；
  - 具体技术错误；
  - 目的问题；
  - 用户补充输入。
- 提交澄清后：
  - `resumed=true`：关闭弹窗，等待同一 Run 继续；
  - `HANDOFF_TO_ARCHITECT`：带着 `revisionPrompt` 回到 Architect。
- `useArchitect` 增加 `fullstack.clarification.required` 与
  `fullstack.resumed` 状态处理。

### 5. 飞轮性能实验

| 候选 | 结果 | 结论 |
|---|---|---|
| `perf-concise-v1` | 3 轮 2/3 通过，质量 0.667 | 拒绝；契约阶段失败 |
| `perf-concise-v2` | 3 轮 3/3，均值 504.3→414.8 秒（-17.8%），成本 -19.1% | 通过闸门，进入 10% 灰度 |
| `v2-sample50` | 50% 采样，质量 0.5 | 自动回滚 |

- v2 收益有环境噪声：Fullstack 不受提示词影响也快了 34%。
- 报告：
  - `reports/flywheel/perf-experiment-rounds1-3-20261203.json`
  - `reports/flywheel/perf-experiment-v2-rounds4-6-20261203.json`
  - `reports/flywheel/canary-sample50-20261203.json`
- 飞轮新增 `FLYWHEEL_FORCE_CANDIDATE`（默认空）用于离线评测。

## 验证

- `tests.test_fullstack` **81 项通过**。
- 新增 `CheckpointResumeTest`：
  - 首次在 BackendCoder 注入失败；
  - 状态 `AWAITING_CLARIFICATION`；
  - 回答后 `resumed=true`；
  - DBACoder 只跑 1 次、BackendCoder 2 次、只澄清 1 次；
  - 最终 `SUCCEEDED`。
- 前端 **110 项 + `vite build`** 通过。
- BFF 测试通过。
- 实测契约失败：`AWAITING_CLARIFICATION` → BFF 提交 →
  `HANDOFF_TO_ARCHITECT`，`revisionPrompt` 包含用户补充。
- 实测 CODE 失败：状态 `AWAITING_CLARIFICATION`，
  `failureKind=CODE`，SSE 保持打开。

## 边界与待办

- live HTTP 的 CODE 断点恢复未完成：新建 sandbox 启动常超过客户端超时，
  有一次返回 `FULLSTACK_ERROR 500`；断点恢复逻辑本身由
  `CheckpointResumeTest` 覆盖。
- 浏览器弹窗尚未实拍；澄清表单有渲染测试，全栈弹窗无组件级 E2E。
- 契约矛盾必须回 Architect 修订；这是产品边界，不做同一 Run 内重跑契约。
- 飞轮实验样本小，环境波动大；v2 的 17.8% 提速不能直接外推。
- 人工接受率仍 `PENDING`，回滚率仍未在真实流量触发。

## 提交

- 代码提交：`e3b4507 feat: 契约澄清闭环与全栈断点恢复`
- 本文档：`docs/memory/2026-12-03_contract_clarification_fullstack_resume.md`
