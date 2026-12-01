# 评测历史（版本化）

`business_eval.jsonl` 由 `scripts/business_eval.py` 每次跑完后追加一行，
用于把评测分数变化纳入 Git 历史；Markdown 正文仍写
`docs/business_eval_report.md`。

## 字段

| 字段 | 含义 |
|---|---|
| `generatedAt` | UTC 时间 |
| `suite` / `provider` / `service` | 评测集、模型、BFF 地址 |
| `elapsedSeconds` / `tokens` / `cost` | 本轮耗时、Token 与成本 |
| `caseCount` / `passed` | 用例数与业务通过数 |
| `contractPassed` | 契约理解通过数 |
| `artifactCases` / `artifactPassed` | 需要全栈产物的用例数与通过数 |
| `cases[]` | 每条用例的形态、契约/产物结果、耗时、Token、失败明细 |

## 约定

- 冒烟 / 调试运行使用 `--no-history`，避免污染趋势数据。
- 历史只追加不修改；需要重跑覆盖时请人工清理对应行并说明原因。
- 评测集与报告解耦：用例在 `config/eval_suite/`，趋势在本目录。
