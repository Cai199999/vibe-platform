# 2026-12-05 · 飞轮 v1.2：租户 RLS、计划级成本/质量、通用规划器

本轮按飞轮计划 `plan_4147c6356741` 推进 v1.2 的三个任务，均以证据写回
任务门禁并结束迭代，结果 `PROMOTED`。同时修复 VM 重启后平台容器不自启。

## 0. 容器自启

`docker-compose.yml` 的 python-ai / java-bff / platform-web 增加
`restart: unless-stopped`。VM 重启后 Docker 守护进程恢复，三个容器自动
拉起；中间件仍由 `~/Workspace/infra` 管理。

## 1. 租户隔离：RLS 等价实现

MySQL 8 没有原生 Row Level Security，不能直接写 `CREATE POLICY`。采用：

- `V2__tenant_guard.sql`：`projects`、`project_contracts`、
  `vibe_project_source`、`vibe_project_source_file` 四张租户表各建
  `BEFORE INSERT/UPDATE/DELETE` 触发器，共 12 个。触发器要求会话变量
  `@vibe_tenant_id` 非空且与 `OLD/NEW.tenant_id` 一致，否则
  `SIGNAL SQLSTATE '45000'`，消息前缀 `TENANT_GUARD`。
- `TenantGuardJdbcTemplate`：替换默认 JdbcTemplate，在
  `execute(StatementCallback)` 与
  `execute(PreparedStatementCreator, PreparedStatementCallback)` 两条主路径
  前用 `SET @vibe_tenant_id = ?` 绑定请求租户。所有 Repository 均使用该
  JdbcTemplate，没有绕过路径。
- `GlobalExceptionHandler`：捕获 `TENANT_GUARD` 异常链，返回 403
  `TENANT_ISOLATION_VIOLATION`，并写 `vibe_audit_event`
  （tenant_id + method/path + reason）。
- `scripts/tenant_rls_check.py`：真实 MySQL 验证。实测
  `crossTenantBlocked=1`、`readIsolated=1`：跨租户 UPDATE / DELETE /
  INSERT 均被 45000 拒绝；跨租户 SELECT 用当前租户谓词返回 0 行。

**诚实边界**：读取隔离不是数据库引擎级 RLS，而是仓储层强制
`tenant_id` 谓词；数据库层强制的是写路径。若未来切到 PostgreSQL，
可直接替换为原生 RLS，仓储接口不变。

## 2. 计划级成本 / 质量协商

新增 `ai_core/planning/negotiation.py`：

- 档位 `economy` / `balanced` / `quality`，分别映射 fast / standard /
  strong 模型层级、minimal / standard / full 验证、0.6 / 1.0 / 1.5 成本系数；
- 质量分级默认：L1→economy、L2→balanced、L3→quality；
- 预算不足时按 quality→balanced→economy 降级并记录 `adjustments`；
  连 economy 都超预算则 `status=REJECTED`；
- 输出 camelCase，可直接写入契约与事件。

接线：

- Architect 请求新增 `costProfile` / `budgetCny`；服务端启动时协商，
  写入 `state.execution_policy`、`architect.started` 事件，并在
  `assemble_contract` 时冻结为 `ArchitectContract.executionPolicy`。
- 飞轮 `create_plan` 接受 `execution_policy`，写入计划
  `executionPolicy`，`plan.created` 与 `iteration.started` 事件同步携带。
- 新增 `POST /api/v1/internal/planning/negotiate`；实测 quality + 0.15
  CNY 预算自动降级 economy（预估 0.12），`status=DEGRADED`。

## 3. 通用任务规划器

新增 `ai_core/planning/generic.py`：

- 7 类模板：code_feature / bugfix / migration / evaluation / refactor /
  ops / analysis；中文 / 英文关键词推断种类；
- 每步包含 `dependsOn`、`acceptance`、`rollback{point,action}`、`risk`；
- `validate_generic_plan` 校验步骤非空、ID 唯一、依赖存在、无环、
  每步有验收与回滚、至少一个真实回滚点；
- `POST /api/v1/internal/planning/generic` 实测“修复库存扣减 500” →
  bugfix 4 步 2 个回滚点，issues 为空。

## 验证

- Python 全量 **1056** 项通过（含新增 13 项规划器/协商/契约策略测试）；
- BFF **55** 项通过（新增 1 项租户守卫审计测试）；
- V2 迁移实机：`flyway_schema_history` 版本 2 success，12 个触发器存在；
- 飞轮：v1.2 三任务 DONE，`finish_iteration` → `PROMOTED`；
  计划进度 16 任务中 6 DONE / 10 TODO。

## 下一步

飞轮就绪任务（按优先级）：G4 RAG 召回评估、G4 记忆冲突与衰减、
G1 人工接受率抽样、G5 平台 OTel、G5 自动回归对比、G6 决策台账统一。
