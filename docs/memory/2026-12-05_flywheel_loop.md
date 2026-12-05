# 2026-12-05 · 飞轮接管任务拆分 / 循环规划 / 版本迭代

用户要求：任务拆分、loop 规划与版本迭代由飞轮完成，不再让用户临时
挑选任务。本轮把飞轮从“候选评测”扩展到“目标 → 计划 → 迭代 → 门禁”。

## 新增能力

- `ai_core/flywheel/planner.py`
  - 输入目标信号：`goalId / title / score / target / gaps / evidence`；
  - 按任务目录 + 差距关键词拆出任务；未命中的差距生成兜底任务；
  - 任务带优先级、风险、执行器（code / eval / review / config）、
    依赖、验收标准与可选门禁。
- `ai_core/flywheel/loop.py`
  - 计划持久化、按依赖选择就绪任务、启动迭代；
  - 完成任务时强制门禁指标（缺失返回 `LOOP_METRIC_MISSING`）；
  - 门禁失败 → 迭代 `ROLLED_BACK`，任务回到 `TODO`，最多 3 次后
    `BLOCKED`；全部通过 → `PROMOTED`；
  - 版本号形如 `v1.1`、`v1.2`，每轮自动递增。
- `ai_core/api/flywheel_loop.py`
  - `POST /plans`、`GET /status`、`POST /iterations`、
    `POST /tasks/{id}/complete`、`POST /iterations/finish`、`GET /ledger`。
- `scripts/flywheel_plan.py`：从信号 JSON 生成计划，可启动第一轮迭代。
- `config/flywheel/six_goals_signals.json`：六目标复评信号。

## 当前飞轮状态（tenant_local）

计划 `plan_4147c6356741`（v1，16 个任务）：

| 目标 | 任务数 |
| --- | ---: |
| G1 | 3 |
| G2 | 4 |
| G3 | 3 |
| G4 | 2 |
| G5 | 3 |
| G6 | 1 |

### v1.1（PROMOTED）

| 任务 | 结果 | 证据 |
| --- | --- | --- |
| 生成应用鉴权 E2E | DONE | iter10：无 token 401 / admin 登录 200 / admin POST 201 / viewer GET 200 / viewer POST 403 |
| 版本化 migration | DONE | Flyway V1 应用成功，`flyway_schema_history` baseline 0 + V1 success；BFF health 200；BFF 54 项测试通过 |
| 真实 IdP | DONE | `scripts/oidc_test_issuer.mjs` 提供 discovery + JWKS + RS256 token；BFF `VIBE_OIDC_ENABLED=true` 下无 token 401、有效 token 200（tenant_oidc）、坏 token 401 |

### v1.2（RUNNING）

- `task_g2_tenant_rls`：租户隔离升级为数据库 RLS（门禁 crossTenantBlocked）。
- `task_g3_plan_cost`：计划级成本 / 质量协商。
- `task_g3_generic_planner`：通用任务规划器（门禁 genericPlannerCases≥3）。

## 使用

```bash
# 生成计划并自动启动第一轮
python scripts/flywheel_plan.py --tenant tenant_local --start-iteration 3

# 任务完成后写回门禁指标
POST /api/v1/internal/flywheel/loop/tasks/{taskId}/complete
  {"status":"DONE","metrics":{"migrationUpToDate":1},"evidence":[...]}

# 结束本轮：全部通过 PROMOTED，否则 ROLLED_BACK
POST /api/v1/internal/flywheel/loop/iterations/finish
```

## 验证

- 飞轮循环单测 + API **8 项通过**；
- BFF 54 项通过（Flyway 之后复跑）；
- Flyway 实机：`flyway_schema_history` 版本 0 / 1 均 success=1；
- OIDC 实机：issuer token 被 BFF 接受并读取 `tenant_id`。

## 边界

- “真实 IdP”本轮用本地标准 OIDC issuer 验证集成，生产仍需替换为
  Keycloak / Auth0 等托管 IdP。
- 飞轮负责任务与迭代决策；代码执行仍由 Agent / CI 完成，执行结果
  必须带门禁指标写回。
- v1.2 的 RLS、计划级成本、通用规划器尚未完成，处于 RUNNING。

## 后续（同日）

- v1.2–v1.6 均已 PROMOTED；计划进度 **16/16 DONE**。
- v1.4 的告警、多轮稳定性与回滚演练见
  `docs/memory/2026-12-05_flywheel_v1_4.md`；
  v1.5 的回归对比 / 决策台账 / OTel 见
  `docs/memory/2026-12-05_flywheel_v1_5.md`；
  v1.6 的 A2A 运行时门禁见 `docs/memory/2026-12-05_flywheel_v1_6.md`。
