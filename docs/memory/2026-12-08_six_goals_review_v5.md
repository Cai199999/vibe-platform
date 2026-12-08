# 2026-12-08 · 六目标复评 v5（飞轮 v1.12 / v1.13 后）

依据 `docs/design/16_平台终极目标与路线图.md` 等权评分；只采用代码、
测试与报告中的事实。外部待办（人工接受率、真实 IdP、云部署）不计入
自动分。

## 分数

| 目标 | v4 | 本轮 | 主要变化 |
| --- | ---: | ---: | --- |
| G1 真实业务任务与量化 | 89 | 89 | 无新增；9 任务真实 9/9 已入账，人工接受率仍 PENDING |
| G2 完整后端工程体系 | 85 | 88 | 看板重启从归档回灌，关闭“指标只在内存”差距；云端部署仍缺 |
| G3 任务规划与多 Agent | 89 | 92 | 普通计划持久化/回读/状态恢复；复杂任务动态拆解 + 模板兜底 |
| G4 上下文工程 | 90 | 92 | 企业长文档 5 篇/20 条评测 Recall@5 1.0；画像/摘要变更入统一台账 |
| G5 评估与可观测 | 95 | 95 | 无新增；外部值班真实凭据、Collector 长期指标后端仍缺 |
| G6 人机协同 | 94 | 94 | 无新增；长时 Run 原地接管、跨 Run HITL 时间线仍缺 |
| **综合** | **90** | **92** | 等权平均 91.7 |

## 本轮证据

### 测试与门禁

- Python **1136** 项全量通过（`unittest discover`，含新增 planning / RAG /
  台账用例）。
- 前端 **115** 项 + `vite build` 通过。
- BFF **75** 项通过（新增 2 条归档回灌用例）。
- Eval gate：`rag-recall OK / generic-planner OK / g1-stability NO_BASELINE`，
  未阻塞。
- 规划器评测 **12/12**（分类 / 校验 / 关键步骤均 1.0）。
- 平台自评 **99.0 A**：仅 production_readiness 90（云部署未过），
  其余维度 100。
  报告 `reports/platform/platform-eval-20261208-013318.json`。

### G2

- `AdminMetricsService.restoreArchiveIfNeeded()`：进程重启后首次快照从
  `vibe_run_archive` 回灌终态 Run，实时事件优先、回灌按时间正序保持淘汰
  顺序；演示数据 seed 前也先回灌。
- 实测：BFF 重建重启后 `/api/v1/admin/metrics` 返回 `totalRuns=91`、
  `successRate=0.989`、usage 不再归零。
- 仍缺：真实云端部署、原生 RLS（当前为租户守卫等价实现）。

### G3

- `planning/store.py`：按租户 `data/plans/<tenant>/plans.json` 原子写；
  支持列表 / 详情 / 状态推进，终态锁定、租户隔离。
- `planning/dynamic.py`：模型提出步骤，依赖/验收/回滚仍由
  `validate_generic_plan` 校验；非法输出重试一次后回退模板并标注
  `decomposition=template_fallback`。
- 实测：容器重建后旧计划仍可读回 `RUNNING rev2`；真实 DeepSeek 订单
  拆分得到 7 步依赖链（`decomposition=model`）。

### G4

- 企业语料：`knowledge/enterprise_docs` 5 篇（安全、数据治理、IT 服务、
  财务采购、人事），约 48KB；固定 20 条 query。
- BM25：**Recall@5 1.0 / MRR 0.975**；`EnterpriseCorpusRAGTest` 作为回归
  保护（≥0.9 / ≥0.85）。
- 用户画像 / 项目摘要写入时记录 `DECISION_MEMORY_DOCUMENT`（前后哈希、
  长度、projectId，不存正文）；真实探针 3 条记录 `verify=true`。
- 边界：企业语料为参照真实制度结构编写的代表性合成文档，不含客户数据；
  语义（Chroma）索引需重启 python-ai 后重建。

## 外部 / 未完成

- 人工接受率（需要真人签署）、真实 IdP、云部署。
- Collector 长期指标后端与可视化；外部值班平台真实凭据。
- 长时 Run 原地接管；跨 Run / 项目 HITL 时间线视图。
