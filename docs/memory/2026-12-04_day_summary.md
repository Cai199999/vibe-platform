# 2026-12-04 · 当日工作固化

承接 2026-12-03 的契约澄清与断点恢复，今天完成了四件事：

1. 修复契约澄清遗留缺陷；
2. 补齐 HTTP / 浏览器 E2E 与 BFF 重连；
3. 全栈生成延迟优化；
4. 定位冻结后面板竞态（未修复）。

所有改动尚未提交，基线提交仍为 `5a54aba`。

## 一、契约澄清遗留修复

- 全栈澄清弹窗按 `failureKind` 分流：
  - CODE：`生成失败，需要补充信息` / `提交并继续修复`；
  - CONTRACT：保留“回到契约并重新澄清”。
  - 抽出共享 `FullstackClarification`，同时覆盖传统全栈卡片与
    Visual CodeGen 主路径。
- canary 分桶改为无条件使用 `project_id`，V0 与 BACKEND_BINDING
  不再因缺 `base_run_id` 落两个桶。
- live HTTP 断点恢复：
  - `read_sse` 支持 `extra_terminal_types`；
  - 新增 `scripts/fullstack_clarification_live_check.py`；
  - 实测 CODE → 澄清 → 恢复 → SUCCEEDED，DBACoder 只跑 1 次。
- 沙盒重启失败改为 `FullstackSandboxError`（ENVIRONMENT），
  不再触发无关的代码澄清。
- backend 模式补齐 `ensure_dev_runner_files`：
  纯 `vite` 的根 `dev` 改为 `node scripts/dev.mjs`，自定义命令不动。

## 二、E2E 与重连

- 旧全栈 E2E 修复：
  - Architect 阶段不再携带 `source.files`；
  - 契约 DRAFT 虚拟树先冻结再 CodeGen；
  - 断言更新为 Visual CodeGen 产物。
  - 实测 34s 全通过。
- 新增浏览器 E2E `scripts/fullstack_clarification_ui_e2e.mjs`：
  V0 → 冻结 → BACKEND_BINDING → CodeGen 注入失败 → CODE 弹窗 →
  BFF 回答 → 同一 Run 恢复 SUCCEEDED。
- BFF 新增 `GET /api/v1/runs/{id}/fullstack/events/stream`：
  进程重启后补 `fullstack.failed`，前端重连已切换。
- canary 增加真实 `FlywheelService` 集成测试：
  同一 projectId 两阶段命中同一候选，台账 key 为 projectId。

## 三、延迟优化

真实模型 G1 todo 基线：**520.1s / ¥0.2526**。

已落地：

- 分阶段紧凑 JSON schema，V0 禁止输出 `visual_document` 等随后被丢弃的字段；
- 澄清回答齐全后跳过重复 analyze；BACKEND_BINDING 一轮后直接起草；
- 新增 `ai_core/architect/binding.py`：确定性绑定 + LLM 兜底；
  - 复用最近 VISUAL_V0 契约的 components / sample_data / fields；
  - 中文组件名映射 ASCII 表名；
  - 校验与合同审计失败才回退 LLM；
- 绑定复用 V0 契约与 slots，跳过绑定阶段 analyze 与 RAG；
- 修复“确认视觉后 V0 契约仍为 AWAITING_CONFIRMATION”的查找问题；
- 目标实体 / 数据库确定性预填 slots；
- JSON 截取改为括号配对扫描，忽略尾部解释文字；
- 跨沙盒 npm 缓存卷 `vibe-sandbox-npm-cache`；
- `npm install --prefer-offline`。

实测结果：

| 指标 | 优化前 | 优化后 |
|---|---:|---:|
| 最好一次 | 520.1s | **186.1s** |
| 常见样本 | 455–520s | 235–323s |
| 绑定阶段（服务端） | 160–200s | 17–25s |
| CodeGen（热缓存） | 55–90s | 36.6s |
| 单任务成本 | ¥0.25 | ¥0.045–0.11 |

200s 未稳定达成；剩余方差主要来自 V0 起草（77–444s）和
冻结后的 UI 导航等待。

## 四、冻结后面板竞态（未修复）

现象：

- 冻结画布跳回 `/workspace?visualReview=1&project=X` 后，
  绑定 Run 可能不启动，或启动了但面板停留在 V0 状态；
- E2E 兜底重开额外花 40–60 秒；
- 同一份代码下 mock 也出现“有时通过、有时超时”，约一半概率；
- 真实样本 #1 323.3s 通过，#2 因该竞态超时，不是模型问题。

已尝试并回退：

- URL 项目激活 Tab；
- 全 Tab 扫描启动；
- 恢复时自动开面板；
- 800ms 后补开面板。

部分方案会让绑定 Run 的 POST 丢失（服务端 404），因此全部回退。
当前保留的只有：G1 当前 Tab 作用域、阶段耗时日志、10 秒兜底。

## 五、验证

- Python：CI 仓库布局下 **1029 项通过**；定向套件 157 项通过。
- 前端：**112 项 + build** 通过。
- BFF：**54 项**通过。
- 浏览器 E2E：全栈生成、澄清恢复、视觉链路均跑通过。
- 平台自评脚本仍为 99 A，但它只证明基线一致性，不代表生产就绪。

## 六、变更文件

主要新增：

- `services/orchestrator/ai_core/architect/binding.py`
- `scripts/fullstack_clarification_live_check.py`
- `scripts/fullstack_clarification_ui_e2e.mjs`
- 测试：`test_architect_binding.py`、`test_architect_latency_helpers.py`、
  `FullstackClarificationDialog.test.jsx`
- 文档：本文件、`2026-12-04_review_blockers_and_fixes.md`、
  `2026-12-04_fullstack_latency_200s.md`

主要修改：

- 后端：architect graph / llm / service / state、fullstack coders / graph、
  sandbox local_docker、config
- BFF：RunController / RunStreamService
- 前端：ArchitectPanel、fullstackStream、WorkspacePage
- 脚本：G1、旧全栈 E2E、视觉链路 E2E

## 七、待办

1. 修复冻结 → 工作台 → 绑定启动的幂等交接（当前头号阻塞）。
2. 修复后重跑 3–5 次真实采样，确认 P50 与 P95。
3. 预热沙盒池与依赖预装，压缩 CodeGen。
4. 5 任务集复跑，补人工接受率与回滚率。
5. 提交当前改动，避免工作丢失。
