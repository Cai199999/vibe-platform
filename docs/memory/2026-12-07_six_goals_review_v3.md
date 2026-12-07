# 2026-12-07 · 六目标复评 v3（飞轮 v1.7–v1.11 后）

依据 `docs/design/16_平台终极目标与路线图.md`，等权判断分；只评估
代码 / 测试 / 报告中的事实。外部待办（人工签署、真实 IdP、云部署）
不计入自动分，也不写入飞轮信号。

## 分数

| 目标 | v2 | 本轮 | 主要变化 |
| --- | ---: | ---: | --- |
| G1 真实业务任务与量化 | 82 | 85 | 任务集 5→8，新增 3 领域真实 3/3；完整 8 任务真实回归未跑 |
| G2 完整后端工程体系 | 78 | 85 | Run/审批归档 + 保留策略、读取租户守卫、反馈数据集 |
| G3 任务规划与多 Agent | 81 | 88 | 规划器 12 真实任务 12/12；A2A 越权跨副本归档 |
| G4 上下文工程 | 82 | 88 | RAG 12/12 / MRR 0.9167；记忆决策进统一台账 |
| G5 评估与可观测 | 88 | 91 | 回归门禁进 CI、Webhook 签名/重试、OTel 采样与保留 |
| G6 人机协同 | 91 | 94 | 10 个 HITL 入口统一入账；协作 bridge 接入门禁 |
| **综合** | **84** | **89** | 等权平均 88.5 |

## 本轮测试与证据

- **全量 CI PASS**：Python **1112**、前端 **115 + build**、
  BFF **71**、Eval gate OK。
  - 修复 BFF `GlobalExceptionHandlerTest` 在宿主 Java 25 上的
    Mockito 具体类 mock 失败：改用记录型 `AuditEventRepository`
    子类 + 手写 `ObjectProvider`，不再依赖 inline mock。
- **平台自评 99.0 A**（`reports/platform/platform-eval-20261207-030213.json`）：
  architecture / contract_loop / traceability / gates_repair /
  determinism / delivery / security / observability 均 100；
  production_readiness 90（仅云端部署未过）。
- RAG：**12/12、Recall@5 1.0、MRR 0.9167**（基线 0.7917，IMPROVED）。
- 通用规划器：12 个真实任务 **12/12**，分类 / 校验 / 关键步骤均 1.0。
- Eval gate：RAG OK / Planner OK / G1 稳定性 NO_BASELINE，退出 0；
  合成退化可阻塞并生成飞轮任务。
- A2A：越权 edge 403；跨进程归档 replica B 本地 0、merged 1；
  租户隔离。
- HITL：10 个入口入账；mock Architect 澄清 + 契约确认同一哈希链，
  按 Run / 项目过滤通过。

## 本轮关闭项（v1.7–v1.11）

- G1：跨领域任务集扩到 8 个；新增医疗/教育/物流真实 3/3，
  P50/P95 131.3s / 135.8s，成本 ¥0.224814。
- G2：Run/审批归档与保留、读取租户 JDBC 守卫、反馈数据集。
- G3：规划器真实任务评测；A2A 违规 Redis 跨副本归档。
- G4：RAG 字段级命中修复；记忆冲突/淘汰进统一决策台账。
- G5：评测回归 CI 门禁；Webhook HMAC/重试/投递台账；OTel
  trace 级采样与轮转保留。
- G6：Architect / Agent / Fullstack / Direct Ops 共 10 个 HITL
  入口统一台账；协作 bridge 共用允许矩阵。

## 剩余差距（写入 v3 信号）

- G1：完整 8 任务真实回归未跑（当前 mock 8/8 + 新增 3 任务真实 3/3）。
- G2：实时指标仍在内存，服务重启后看板不能从归档回读。
- G3：复杂任务缺动态拆解；普通任务计划未持久化。
- G4：用户画像 / 项目摘要变更无可追溯记录；企业长文档缺真实语料评测。
- G5：外部值班平台未接真实凭据；Collector 仍为 JSONL 替身。
- G6：长时 Run 缺原地接管；前端缺跨 Run / 项目时间线。

计划 `plan_7ea7f49f980b`（10 个任务）由 v3 信号生成，未启动迭代。

## 外部待办（不生成自动任务）

- 人工复核产物并签署接受率（需要真人）。
- 接入生产 IdP（需要 issuer / 客户端凭据）。
- 真实云上部署（需要云账号与网络）。

## 边界

- 分数是判断分，非自动评分；与 v2 同口径等权平均。
- G1 的“8 个任务”只有 3 个新增任务做了真实运行，其余为 mock /
  历史真实 5 任务数据，不能等同于完整 8 任务真实回归。
