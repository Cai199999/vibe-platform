# 设计文档索引

| 文档 | 状态 | 范围 |
|---|---|---|
| [01.功能模块梳理](01.功能模块梳理.md) | v1.2 | 产品模块、角色、边界与里程碑 |
| [02.整体架构设计](02.整体架构设计.md) | v1.2 | 系统上下文、Multi-Agent、全栈沙盒、数据与部署、数据/管理中台 |
| [03.API接口设计](03.API接口设计.md) | v1.2 | 公共/内部 API、Run 状态机、事件与错误码、§14 中台端点 |
| [04.M2 Agent 执行架构](04.M2_Agent_ToolCalling_SSE_HITL.md) | v2.0 设计稿 | Tool Calling、SSE 时间轴、HITL 澄清 |
| [05.Supervisor 多 Agent 协同](05.Supervisor_Multi_Agent.md) | v1.1 | 总调度、AgentRegistry、子图 Handoff、both 强门控、CustomAgent 沙盒隔离 |
| [06.Agent OS 数据中台与管理中台](06.Agent_OS_Data_Management.md) | v1.0 | Knowledge Service、多租户检索、Admin / Prompt Registry、Feedback 自优化闭环 |
| [08.Token 成本优化](08.Token_成本优化.md) | v1.0 | 模型分级路由、历史记忆压缩、错误上下文截断、同错终止 |
| [09.通用 AI 全栈研发平台升级](09.通用AI全栈研发平台升级.md) | v1.0 | 分级提问、10 轮澄清、Web 安全 Skill、AI-Native 产物、全栈 tar.gz 导入 |
| [23.评测飞轮与用户画像](23_评测飞轮与用户画像.md) | v0.1 | 应用层评测飞轮、模拟用户、企业治理、画像分层 |

## 阅读顺序

1. 先读 01 了解产品范围。
2. 02 定义整体架构与演进边界。
3. 03 是接口字段的单一真源；实现与联调以它为准。
4. 04 是 M2 执行层设计；与 03 冲突时，事件 envelope 与公共路径以 03 为准，
   M2 新增的工具/澄清细节以 04 为准。
5. 05 是多 Agent 总调度设计；Supervisor 只路由，子图协议仍以 04 为准。
6. 06 定义 M3 数据中台与管理中台；知识库 / Admin / Prompt / Feedback 的字段
   细节以 06 为准，03 §14 提供端点索引与错误码汇总。
7. 08 定义 Token 成本优化；模型路由、历史压缩与错误截断以 08 为准。
8. 09 定义平台化五项升级；DecisionImpact、AI-Native 契约与全栈导入以 09 为准。
9. 10 定义混合 RAG；BM25 + Chroma 双路召回、RRF 与知识库配置以 10 为准。

## 约定

- 文档中的 `AWAITING_CLARIFICATION`、`run_event`、SSE fallback 等契约在 M1
  已定义、M2 启用。
- 设计文档不包含密钥、真实连接串或环境变量值。
- 每个里程碑完成后在 `docs/memory/` 新增带日期的阶段总结。
