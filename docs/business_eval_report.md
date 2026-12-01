# 业务 Eval 报告

- 时间：2026-12-01T13:42:33.939698+00:00
- 评测集：`/home/admin1/Workspace/vibe-platform/config/eval_suite/business_cases.yaml`
- 模型：`deepseek`
- 服务：`http://127.0.0.1:8080`
- 链路：VISUAL_V0 → 冻结视觉稿 → BACKEND_BINDING → 全栈 CodeGen
- 耗时：1938.6s
- Tokens：302796（¥1.142610）

## 汇总

| 指标 | 结果 |
|---|---|
| 业务通过率 | 4/4 = 100.0% |
| 契约理解准确率 | 4/4 = 100.0% |
| 产物语义通过率 | 3/3 = 100.0% |

## 用例明细

| 用例 | 形态 | 契约 | 产物 | 总耗时 | Tokens |
|---|---|---|---|---|---|
| biz_001 纯前端作品集展示 | lightweight_web | 通过 | 不适用 | 256.9s | 56964 |
| biz_002 客户管理 CRUD | full_stack_system | 通过 | 通过 | 542.4s | 114609 |
| biz_003 简历上传与列表 | full_stack_system | 通过 | 通过 | 717.6s | 65486 |
| biz_004 待办事项 CRUD | full_stack_system | 通过 | 通过 | 421.6s | 65737 |

## 失败明细

本套用例全部通过。
