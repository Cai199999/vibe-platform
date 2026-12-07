# 2026-12-07 · 生成器硬化：过滤 / 关联字段 / 422 校验

针对真实产物评估中的三个 P1/P2 缺陷，修改生成模板并做了真实复验。

## 1. 查询过滤端到端贯通

- 前端 `runVisualAction`：GET 请求把表单 payload 拼成 query 参数。
- 后端 `db.js`：
  - `normalizeFilters` 只接受 DDL 中真实存在的列；
  - `keyword` 在文本列上 `LIKE`，其它列精确匹配；
  - SQLite 与 Sequelize 两条路径都应用 `WHERE`；
  - `listHandler` 与多实体集合路由传 `filters: request.query`。
- 实测（expense 03-47）：`?status=paid` 只返回 1 条；
  `?keyword=<marker>` 返回 2 条（修复前全部返回）。

## 2. 子表关联字段

- `QuickCreate` 支持 `relations`：打开弹窗时加载父集合，
  外键渲染为 `<select>`（选项 label 取父表 name/title/code 等）。
- graph 从 `contract.relations` 推导
  `{field, optionsEndpoint, labelField}`，并把外键补进字段列表。
- 实测：inventory 沙盒中先创建商品，再在“新增库存流水”弹窗选择商品，
  提交后 `product_id=1` 落库，详情返回 `stocks_records` 关联对象。
- 中途回归：外键 `<select required>` 会让 UI 自动验收无法提交
  （`UI_CLICK_NO_EFFECT`）。外键 DDL 为 NULL，已去掉 required；
  最终 inventory 生成 UI 验收 **1/1 PASS**。

## 3. 必填字段校验（422）

- 用户创建不再用“示例…”默认值兜底；`assertRequired` 缺少必填列时
  抛 `VALIDATION_REQUIRED_FIELDS`，错误中间件返回 **422** 与
  `fields/userMessage`。
- `created_at/updated_at/tenant_id` 由服务端自动补齐，不计入必填；
  只有种子数据允许 `allowDefaults`。
- 实测（expense 03-47）：空 POST 与缺 title 均返回
  `422 VALIDATION_REQUIRED_FIELDS`，正常 POST 201。

## 验证

- 全量 Python **1116 项通过**（新增 4 项模板/联动测试）。
- 定向：fullstack / visual codegen / binding **116 项**；
  codegen hardening / bindings **20 项**。
- 真实生成复验：expense ×2、inventory ×2；其中一次模型产出畸形
  DDL（`i_d`/`s_k_u`），导致关联与字段列表为空，属模型/契约质量，
  不是模板缺陷。

## 仍未修复

- 库存低库存指标仍是静态占位。
- UI 文案仍直接使用组件名/字段名。
- `implementationPath` 仍只有后端阶段。
- 生成工程内仍无自动测试。
