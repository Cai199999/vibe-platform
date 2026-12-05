# 2026-12-05 · 契约到 UI 绑定 + 多实体 + UI 验收

承接同日的产物评估，落实三项优先级：

1. CodeGen 按 `componentInteractions` 绑定提交 / 更新 / 删除；
2. 契约补齐多实体、DELETE、详情与鉴权；
3. G1 自动验收接入 UI runner。

## 一、契约 → 界面绑定

### 根因

`apply_contract_interactions` 拿到的 `apiRoute` 是 `GET /api/v1/tasks`
这种带方法前缀的字符串，而 CodeGen 的 binding 只接受裸路径。结果：

- `endpoint_hint` 以 `GET ` 开头，被 `_interaction_index` 丢弃；
- `_action_for` 看到首字符不是 `/`，把动作误判为 `navigate`；
- 表单因此走 `onSubmit={(event) => event.preventDefault()}`，按钮只渲染不提交。

### 修复

- `codegen/bindings.py`：新增 `_split_api_route`，拆出 `METHOD` 与裸路径；
  方法提示优先于同形路由推断。
- `codegen/visual.py`：
  - `_interaction_index` 记录 `event`，同节点多交互时按
    “可用 endpoint > 表单 submit / 普通 click > 方法”评分选最优；
  - 表单绑定 submit 动作；`{id}` 等未解析路径参数不绑定，避免请求 404；
  - mount 动作不再挂到 `onClick`；
  - `submitVisualForm` 成功后 reset 表单；POST/PATCH/DELETE 分别提示；
  - 运行时支持 `payload.id` 替换路径参数；
  - 输入字段 camelCase 转 snake_case（`dueDate` → `due_date`）。

### 实测

- 真实 ToDo：自定义 `TaskForm` 填入标题/优先级/日期后点击提交，
  出现“提交成功”，数据库新增记录，列表自动刷新。
- 真实库存：入库/出库表单提交 `POST /api/v1/stocks` 成功。

## 二、多实体契约

新增 `ai_core/architect/binding_entities.py`，由 `build_binding_draft`
优先调用，失败回退旧单实体逻辑：

- 按组件名提取实体（去掉 List/Table/Form/弹窗等噪声），
  同签名或同词根的组件合并；
- 每张表生成 `GET / GET 详情 / POST / PATCH / DELETE` 五条路由；
- 按字段重合度把表单归属到实体；无归属的表单生成子表：
  字段 + `{主表}_id`，并声明 `one_to_many` 关系；
- 存在登录组件时补 `users` 表与 `/api/v1/auth/{register,login,me}`；
  已有 `users` 业务表时复用并补鉴权列，不重复建表；
- 关联别名与子表同名时追加 `_records`（修复响应里多出 `stocks` 列）。

### 实测

- 库存任务：`products` + `stocks` 两张表、各 5 条路由、
  `stocks.product_id → products.id`；入库/出库表单绑定
  `POST /api/v1/stocks`。
- 报销任务：`expenses` + `approvals` 两张表、
  `approvals.expense_id → expenses.id`；审批表单绑定
  `POST /api/v1/approvals`。
- CRUD 探针：GET 集合 / GET 详情 / POST 201 / PATCH 200 / DELETE 200。
- 鉴权：仅单测覆盖（users + auth 路由 + `auth_required=False`），
  未跑真实登录 E2E。

## 三、G1 UI 验收

- `scripts/g1_task_suite_e2e.mjs` 启动 `scripts/ui_test_runner.mjs`
  （独立端口 8771），每个任务将 previewUrl 交给 runner：
  打开页面 → 打开新增弹窗 → 填写 → 提交 → 刷新后确认数据仍在。
- 结果写入 `record.uiFlow`，并作为 `acceptance.checks.uiFlow`；
  `autoAccepted` 不再只看正文非空。
- `G1_UI_ACCEPTANCE=0` 可关闭；runner 不可用时如实标记 FAILED。

## 验证

- 定向 Python **147 项** + 新增多实体鉴权测试通过；
  本轮相关单测 **23 项**。
- 完整真实 5 任务：**5/5 PASS、自动验收 5/5、UI 验收 5/5**；
  **P50 149.8s / P95 188.3s**，成本合计 **¥0.3482**；
  库存与报销均生成 2 张表。产物
  `reports/g1/runs/2026-12-05T02-31-42-726-auto/`。
- 前端未改，沿用 115 项 + build 通过。

## 边界

- UI runner 走的是通用 `QuickCreate`；自定义视觉表单在 ToDo 与库存
  单点实测通过，尚未纳入 5 任务逐项断言。
- 鉴权只有单测，没有真实登录 / 权限 E2E。
- `sample_data` 占位值（`tasks_priority_3`）仍会进入种子数据。
- 沙盒运行时仍是 SQLite，契约 DDL 为 MySQL。
- 人工接受率仍 PENDING、回滚率未触发。
