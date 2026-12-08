# 2026-12-08 · 确认契约无反应 / 重启后契约可确认

## 现象

用户冻结视觉后点击“确认契约，进入生成”没有反应。BFF 日志显示
`architect contract decision proxy status=404`，Python 日志对同一
Run / 契约连续返回 404。

## 根因

- AI Core 重建（本轮代码更新）后，进程内的 `_ACTIVE_RUNS` 丢失。
- 契约本身仍在 Redis 快照里，状态为 `AWAITING_CONTRACT_CONFIRMATION`。
- 决策接口要求活动 Run，于是 404；前端 catch 只把错误写进面板顶部，
  用户当前滚动位置看不到，表现为“点了没反应”。

## 修复

### 后端：从快照确认契约

- `decide_contract` 找不到活动 Run 且决策为 `CONFIRM` 时，读取
  `get_run_store().load_snapshot("architect", runId)`：
  - 校验 contractId；
  - 写入 qualityTier / agentPolicy，状态置 `CONFIRMED` 与 `decidedAt`；
  - 向持久化事件缓冲补发 `architect.contract.confirmed`
    （`recovered=true`），并回写快照；
  - 写 HITL 统一台账。
- `REVISE` / `CANCEL` 仍需要 LangGraph checkpoint，重启后继续返回
  “Run 已过期”，不伪装成可恢复。
- 旧 Run `arc_gyzqzsgfrc` / `ctr_7bbfee8ca1f74b29a6bd` 已通过该路径
  确认成功，快照状态 `CONFIRMED`，日志
  `architect contract confirmed from snapshot`。

### 前端：不再静默失败

- `useArchitect.decide` 捕获 404 / `ARCHITECT_RUN_NOT_FOUND` /
  `runExpired` 时，状态收敛为 `FAILED`、错误码 `RUN_EXPIRED`，并提示
  “请点击重新发起”；不再反复请求同一个已失效 Run。

## 验证

- `tests.test_architect_recovery` 2 项：快照确认成功、REVISE 仍拒绝。
- Architect 回归 **68** 项通过；前端 **117** 项 + build 通过。
- 实机：旧 Run 的 CONFIRM 返回 202，快照与契约均为 `CONFIRMED`。

## 边界

- 只恢复“契约确认”；重启后的契约修订与取消仍需重新发起。
- 事件回放依赖 Redis 事件缓冲；无持久化缓冲时前端需刷新读取快照。
