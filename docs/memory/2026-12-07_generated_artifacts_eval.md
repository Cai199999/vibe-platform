# 2026-12-07 · 真实生成产物评估

评估 4 个真实 DeepSeek 全栈产物（todo / crm / inventory / expense），
产物包 `reports/generated/2026-12-07T03-11-14-110-auto/`。
方法：契约检查 + UI 验收记录 + 全字段 CRUD + 负向/过滤/分页 + 源码审查。

## 结论

**平均 73 / C**。后端、契约、交付明显强于前端业务交互：

| 应用 | 分数 |
| --- | ---: |
| ToDo | 74 |
| CRM | 73 |
| 库存 | 71 |
| 报销 | 74 |

## 通过项

- 4/4 UI 验收：新增 → 提交 → 刷新后数据仍在。
- 6/6 实体全字段 CRUD：POST 201 / GET 200 / PATCH 持久化 / DELETE。
- 分页、404、SQL 参数化正常；生成阶段 build 通过、0 page error。
- 契约含 DDL/路由/frontendRoutes/components/visualDocument；
  交付含 Dockerfile、compose、render、迁移、README、source map。

## 主要缺陷

1. **筛选 / 搜索未闭环（P1，4/4）**：前端 GET 不拼 query；后端
   list handler 忽略 `status/keyword`。实测 `?status=__none__` 仍返回全部。
2. **状态流转未接线（P1，ToDo）**：契约有 PATCH 状态交互，
   `VISUAL_ACTIONS` 只有 GET/POST。
3. **子表关联缺失（P1，报销/库存）**：审批表单无 `expense_id`；
   库存流水表单无 `product_id`，产生孤儿记录。
4. **低库存预警是静态占位（P1，库存）**：指标卡为 `—`，列表未按
   `stock < threshold` 过滤。
5. **缺少入参校验（P2，4/4）**：空 POST 返回 201 并用“示例…”兜底，
   而不是 422。
6. **技术名泄漏到 UI（P2）**：`StatusFilter`、`TaskCreateForm`、
   `请输入status`、`未命名项目 52`。
7. **implementationPath 仅后端阶段（P2）**。
8. **无生成测试（P3）**。

## 建议

优先“过滤参数贯通 + 子表关联字段 + 422 校验”，其次低库存计算与
状态 PATCH，再处理文案与实现路径。详细报告在产物包内
`evaluation.md` / `evaluation.json`。

## 边界

评分是人工判断分；沙盒预览 30 分钟空闲回收；未验证鉴权、并发与云端部署。
