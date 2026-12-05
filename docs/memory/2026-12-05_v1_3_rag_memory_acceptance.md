# 2026-12-05 · 飞轮 v1.3：RAG 召回、记忆衰减、接受率抽样

按飞轮计划 `plan_4147c6356741` 推进 v1.3 三个任务，证据写回后迭代
`PROMOTED`。计划进度 9 DONE / 7 TODO。

## 1. RAG 召回评估（门禁 recallAtK ≥ 0.8）

- `config/rag_eval/queries.json`：12 条固定中文 query，真值由
  `docId + section` 组成，覆盖 REST API、数据库 Schema、脚手架、组件交互。
- `ai_core/evaluation/rag_recall.py`：
  - 只依赖 `RAGProvider` 接口；
  - section 按标题路径分段精确匹配（避免 `4. 订单` 误命中 `4. 订单明细`）；
  - 输出 Recall@K、MRR、逐 query 排名；
  - 与基线对比：命中丢失 / 排名下降 / Recall 降 >0.01 / MRR 降 >0.05
    标为 `REGRESSED`。
- `scripts/rag_recall_eval.py`：默认本地 Markdown + BM25，确定性、
  零外部依赖；`--write-baseline` 固化基线。

实测（Markdown BM25，Top-5）：

| 指标 | 值 |
| --- | --- |
| 命中 | 11 / 12 |
| Recall@5 | **0.9167** |
| MRR | **0.7917** |
| 基线对比 | OK（无退化） |

未命中 `rag_007`（“订单表需要哪些字段”）：订单章节正文是 SQL，中文
“订单”只出现在标题，BM25 排名落在第 6 名之后。保留该 miss，不调整
query 迁就指标。

## 2. 记忆冲突与衰减

`ai_core/context_memory.py` 新增：

- 有效票数 `effective = count * 0.5 ** (ageDays / 30)`；
- `stable_preferences` 用有效票数判断阈值与候选胜出，旧偏好自动降权；
  同一 key 冲突时有效票最高者胜出，平票按最近出现；
- `record_preferences` 自动执行冲突消解与淘汰，并写
  `preference_decisions.jsonl`（只追加）；
- `resolve_conflicts()` 显式输出 chosen / candidates / reason；
- `prune_preferences()`：`age > 180 天 && effective < 0.1` 的值自动淘汰。

追溯台账示例字段：`type / key / chosen / candidates[{value,count,
effectiveCount,lastSeen}] / reason / at`。

## 3. 接受率抽样与留档

- `ai_core/evaluation/acceptance.py`：从 Run 的 `summary.json` /
  `record.json` 确定性抽样（seed 固定），产物记录自动检查、证据路径与
  复核字段；`record_review` 强制 reviewer 非空、decision 只能
  ACCEPT/REJECT。
- `scripts/human_acceptance_sampling.py`：默认只生成 PENDING 样本；
  `--auto-review` 写入 `reviewerType=automated` 的自动结论。
- 最新真实 G1 Run（`2026-12-05T02-31-42-726-auto`）实测：

| 指标 | 值 |
| --- | --- |
| 抽样 | 5 |
| 自动复核 | 5 / 5 ACCEPT |
| 自动接受率 | 1.0 |
| 人工接受率 | **PENDING** |

报告：run 目录下 `acceptance-sample.json` + `acceptance-report.md`。
**没有伪造人工接受率**；报告明确区分 automated 与 human。

## 验证

- Python 全量 **1064** 项通过（新增 8 项：RAG 召回 / 退化检测 /
  接受率 / 记忆衰减 / 冲突追溯 / 淘汰）；
- 旧偏好测试（`test_tiered_decision`）保持通过：秒级浮点误差用
  1e-3 容差处理，不影响真实衰减语义；
- 飞轮 v1.3 三任务 DONE，`finish_iteration` → `PROMOTED`。

## 下一步（飞轮就绪）

G5 告警通道、G1 多轮稳定性、G1 回滚演练、G5 平台 OTel、
G5 自动回归对比、G6 决策台账统一。其中多轮稳定性需要真实模型预算，
回滚演练需要可用沙盒。
