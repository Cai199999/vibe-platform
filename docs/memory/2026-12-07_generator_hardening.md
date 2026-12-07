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

## 4. 契约质量：确定性修正（2026-12-07 追加）

畸形 DDL（`s_k_u` / `i_d` / `records` 子表 / 中文列名丢失）来自
BACKEND_BINDING 的确定性装配，不是模型随机输出：

- `_snake` 对连续大写逐字母拆分：`SKU -> s_k_u`、`ID -> i_d`；
  改为标准 acronym 处理（`SKU -> sku`、`productId -> product_id`）。
- `_column_map` 优先使用 ASCII `fields` 作列名，示例行只提供值；
  模型把 sample_data 键写成中文时不再丢失列。
- 新增中文字段别名映射（名称/库存/阈值/类型/数量/时间…）与实体
  短语消歧（库存流水/出入库 → movement，低库存 → product）。
- 写表单字段合并进所属实体，`productId` 进入外键列，关系推断
  才能生成 `products -> movements`。
- 中文样例 + 中文 fields 的装配测试覆盖 `products` / `movements` /
  `product_id`，禁止再出现 `s_k_u`/`records`。

真实验证（inventory 04-34）：DDL 为 `products(id,name,sku,stock,
threshold,created_at)` 与 `movements(id,product_id,type,quantity,
created_at)`，关系 `products 1-N movements`；UI 验收 1/1。
全量 Python **1118 项通过**。

## 交互时修改契约

- 保留并推荐现有交互：契约确认面板的 `REVISE`（写明修改点后重生成）
  与确认后的“追加修改需求”，都走 Architect 修订，不直接手改 JSON。
- 本轮只做服务端确定性修正；未新增“直接编辑契约 JSON”的编辑器。

## 仍未修复

- 库存低库存指标仍是静态占位。
- UI 文案仍直接使用组件名/字段名。
- `implementationPath` 仍只有后端阶段。
- 生成工程内仍无自动测试。
