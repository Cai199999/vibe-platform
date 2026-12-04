# 2026-12-04 · 契约澄清遗留问题复盘与修复

承接 `2026-12-03_contract_clarification_fullstack_resume.md` 的三个待办。
本文件先记录问题事实，再按顺序落修复。

## 问题 1：全栈澄清弹窗把 CODE 失败当契约矛盾

- 位置：`apps/platform-web/src/components/ArchitectPanel.jsx`
  `FullstackGeneration` 内的 `data-contract-clarification` 弹窗。
- 事实：文案写死为 CONTRACT 语义——标题“契约需要重新澄清”、
  正文“契约本身存在矛盾”、按钮“回到契约并重新澄清”。
- 但后端对 `failureKind=CODE` 的行为是同一 Run 断点恢复
  （`fullstack/service.py` 的 `answer_clarification`，`resumed=true`），
  且 payload 已下发 `failureKind`，注释明确要求前端据此分流。
- 影响：CODE 失败时向用户展示错误归因和错误动作，属于真实 UX 缺陷。
- 修复：弹窗按 `failureKind` 分支文案与按钮；补 CODE / CONTRACT
  两个组件渲染测试。

## 问题 2：canary 分桶在缺 base_run_id 时出现两个 key

- 位置：`services/orchestrator/ai_core/architect/service.py`
  `canary_experiment_key`。
- 事实：`base_run_id or run_id`。V0 永远没有 `base_run_id`，用自身
  run id；BACKEND_BINDING 有 base 用 base，没有则用自身 run id。
  两端只有在 base 恰好等于 V0 run id 时一致，否则同一任务落两个桶。
- 补充：仅把缺省值改成 `project_id` 不能修好——V0 会走 projectId，
  而 BACKEND_BINDING 仍走 base_run_id。必须无条件以 `project_id`
  作为实验单元。
- 修复：`project_id` 必填（`min_length=1`），直接用；更新测试与注释。

## 问题 3：live HTTP CODE 断点恢复的阻塞点在测试 harness

- 位置：`scripts/fullstack_generation_e2e_test.py` 的 `read_sse`。
- 事实：终态集合不含 `fullstack.clarification.required`。该事件改为
  非终态后，脚本会一直读到 300s deadline 并抛“SSE 读取超时”，
  容易被误判为客户端或 sandbox 超时。
- 反证：最近 sandbox 容器日志显示 Vite `ready in 419 ms`，镜像已缓存；
  但 G1 P50 为 455s，整段 300s 预算本身也不够。
- 修复：`read_sse` 支持调用方追加暂停/终态事件；新增 live 检查脚本：
  暂停在澄清事件 → 回答 → 带 `after_seq` 重连 → 等到终态。

## 顺序

1. 弹窗 failureKind 分支 + 组件渲染测试。
2. canary 改用 projectId + 单元测试。
3. harness 暂停点 + live 断点恢复检查脚本。

## 修复结果

### 1. 弹窗分流（完成）

- 抽出 `FullstackClarificationDialog`，按 `failureKind` 输出两套文案：
  - CODE：标题“生成失败，需要补充信息”、按钮“提交并继续修复”，
    明确“在同一 Run 内继续修复，不回到契约重跑”。
  - CONTRACT：保留“回到契约并重新澄清”。
- 新增 `data-failure-kind` 便于测试与排查。
- 新增 `FullstackClarificationDialog.test.jsx` 两条渲染测试。

### 2. canary 分桶（完成）

- `canary_experiment_key` 改为无条件使用 `project_id`；仅当
  project_id 异常为空时回退 base/run id。
- 测试覆盖：V0 与 BACKEND_BINDING 共享项目桶、缺 base 仍共享、
  不同项目独立。

### 3. live HTTP 断点恢复（完成）

- `read_sse` 新增 `extra_terminal_types`，支持在暂停事件处返回。
- 新增 `scripts/fullstack_clarification_live_check.py`：
  mock Architect → 确认契约 → backend 模式触发 BackendCoder 诊断失败 →
  暂停在 `fullstack.clarification.required` → 回答 → `afterSeq` 重连 →
  等待终态。
- 实测（`reports/clarification/live-code-resume-20261204-090744.json`）：
  `failureKind=CODE`、`resumed=true`、`finalStatus=SUCCEEDED`、
  `dbaStarts=1`、耗时 32.8s。
- 关键前提：全栈必须使用独立的 `fsk_*` runId；与 Architect run 共用
  事件缓冲会把 Architect 历史事件回放到全栈流首屏。

## 复盘中新发现并修复

### A. 沙盒重启失败被误判为 CODE，触发无关澄清

- 位置：`fullstack/graph.py` 的 `_sandbox_restart`。
- 事实：抛普通 `FullstackGenerationError`（默认 failure_kind=CODE），
  live 实测在 SandboxRestart 超时后 Run 进入 `AWAITING_CLARIFICATION`，
  向用户询问功能目的。
- 修复：新增 `FullstackSandboxError`（ENVIRONMENT / defect_kind=None），
  SandboxRestart 失败不再触发澄清。新增 `GraphTests` 回归测试。

### B. backend 模式重启探活失败：根 dev 脚本未拉起 API（已修复）

- 现象：容器内 Vite 正常，`127.0.0.1:3000` 始终 ECONNREFUSED；
  root `package.json` 的 `dev` 仍是 `vite`，`scripts/dev.mjs`
  未接线，Express 服务没有启动。
- 根因：`scripts/dev.mjs` 与根 `dev` 改写只发生在 FrontendCoder，
  backend 模式跳过该节点，新沙盒从未接线双服务启动。
- 修复：新增 `ensure_dev_runner_files`，BackendCoder 落盘前检查根
  `package.json`：
  - `dev` 为空或是纯 `vite`（含 `vite --host`）时，改写为
    `node scripts/dev.mjs` 并补齐 `dev:vite`；
  - 自定义启动命令（`next dev`、自带 `concurrently` 等）保持原样；
  - 幂等，已有 `dev.mjs` 时不会重复改写。
- 验证：
  - 单测覆盖接线 / 自定义命令 / 幂等三种情况；
  - live 脚本恢复 `restartSandbox=true` 后完整通过（42.5s），
    沙盒内 `node scripts/dev.mjs`、`server/index.js`、Vite 同时在跑，
    `/api/health` 返回 `{"status":"ok"}`。

## 验证

- 前端：**112 项通过**，`vite build` 通过。
- Python：`tests.test_fullstack` **85 项通过**，canary 3 项通过。
- live HTTP：`fsk_e2e_fs_60a4abba2437` 恢复后 SUCCEEDED，
  含 SandboxRestart 与 `/api/health` 探活（42.5s）；
  报告 `reports/clarification/live-code-resume-20261204-092017.json`。

## 边界

- 弹窗 E2E 仍只有组件级渲染测试，未做浏览器实拍。

## 补齐验证闭环（2026-12-04 续）

### A. 旧全栈 E2E 修复

- 根因一：Architect 请求携带 `source.files`，确定性判定落到
  `EXISTING_SOURCE`，fullstack 模式被门禁 422。两个旧脚本改为
  Architect 阶段不带源码，源码只随 FullstackGraph 回传。
- 根因二：契约里的 `visualDocument` 是 DRAFT，Visual CodeGen 只接受
  FROZEN。新增 `freeze_contract_visual_document`（自增 revision、
  写 frozenAt、按同一规则计算 contentHash）。
- 前端断言从旧 `src/fullstack-api.jsx` 更新为 Visual CodeGen 产物
  （`src/App.jsx`、`public/vibe-source-map.json`）。
- 实测：`scripts/fullstack_generation_e2e_test.py` **34s ALL PASSED**。

### B. 浏览器级澄清 E2E + 真实断线重连

- 新发现：澄清弹窗只挂在旧 `FullstackGeneration` 分支；Visual CodeGen
  是新项目主路径，CODE 失败时只有内联错误框，无法回答澄清。
- 修复：抽出共享 `FullstackClarification`（自动打开、提交、关闭后保留
  入口），`FullstackGeneration` 与 `VisualCodegen` 共用；错误卡片标题
  也按 `failureKind` 区分，CODE 不再显示“契约存在结构性矛盾”。
- 新发现：BFF 只有通用 `GET /runs/{id}/events/stream`；进程重启后
  AI Core 会补 `run.failed`，全栈前端无法识别。新增
  `GET /api/v1/runs/{id}/fullstack/events/stream`，前端重连改用它。
- 新增 `scripts/fullstack_clarification_ui_e2e.mjs`：新建空项目 →
  V0 → 冻结画布 → BACKEND_BINDING → CodeGen 注入失败 → CODE 弹窗 →
  经 BFF 回答 → 同一 Run 恢复 SUCCEEDED。
- 实测 PASS：16 个虚拟节点，截图
  `docs/screenshots/fullstack-clarification-code.png` 与
  `fullstack-clarification-resumed.png`。

### C. canary 真实路由

- `test_architect_canary_key.py` 新增真实 `FlywheelService`（临时目录）
  集成测试：50% 灰度下，同一 projectId 的 V0 / BACKEND_BINDING 命中
  同一候选，台账 `candidate.routed` 的 key 均为 projectId。
- 未跑真实百分比实验：线上只有 4 个 `ROLLED_BACK` 候选，重新起灰度
  需要重新评测与审批，不适合在验证收尾时污染持久数据。

## 验证总览（2026-12-04）

- Python：`test_fullstack` + canary **89 项通过**。
- 前端：**112 项 + build**。
- BFF：**54 项**。
- HTTP E2E：旧全栈链路 34s PASS；CODE 断点恢复 42.5s SUCCEEDED。
- 浏览器 E2E：CODE 弹窗 + BFF 回答 + 恢复 SUCCEEDED。
