# 2026-12-05 · 冻结交接竞态根因与修复

承接 2026-12-04 的“头号阻塞”：冻结画布 → 工作台 → BACKEND_BINDING
约一半概率不启动，或面板停留在旧状态。

## 根因

不是面板时序，也不是绑定 POST 丢失，而是 **工作区 localStorage 配额溢出**：

1. 服务端项目列表（MySQL 中约 100 个历史项目）被合并进工作区。
2. `WorkspacePage` 的源码回灌 effect 对**所有** `serverSynced` / 无本地
   源码的项目逐个 GET `project-sources`，把每个项目 20–30 个文件写进
   `projects[].files`。
3. `vibe.workspace.v1` 随之涨到 5–25 MB，超过浏览器 localStorage 配额。
4. 新建项目时的 `persistWorkspaceState` 与之后的 `[state]` effect 写入
   全部 `QuotaExceededError`，异常被静默吞掉；localStorage 停留在
   “只有演示项目”的旧快照。
5. 冻结后回到 `/workspace`，`useWorkspace` 从旧快照恢复：
   `activeTabId` = 演示项目，新建项目既不在 `openTabs` 也不在 `projects`。
6. 审查包按冻结项目的 `projectId` 存储，交接 effect 只 `peek(activeTabId)`，
   永远找不到 → 不启动绑定 Run；Architect 状态同样因写入失败丢失，
   面板显示空 IDLE。
7. E2E 兜底按项目名重开时，会命中服务端同名历史项目（带 28 个文件），
   于是截图里出现“存量源码模式”——这也解释了此前误判。

### 证据

诊断脚本 `scripts/diagnostics/freeze_handoff_probe.mjs` 在失败样本中记录：

```text
冻结前（画布页）activeTabId = 演示项目
openTabs = [演示项目]
持久化 projects = 101 个，新建项目 proj_xxx 不在其中
拦截到的 localStorage 写入 5–25 MB（setItem 实际抛配额错误）
冻结后 5 秒内无 BACKEND_BINDING POST
```

修复后同一脚本 3/3 通过：冻结后约 2.2 s 发出 BACKEND_BINDING POST，
2.8 s 内契约可见，`activeTabId` 始终等于冻结项目。

## 修复

- `useWorkspace.js`
  - 新增 `slimWorkspaceProjects`：只保留打开 Tab 的源码缓存。
  - `persistWorkspaceState` 超配额时降级为“仅结构”重试一次，保证
    `projects/openTabs/activeTabId` 一定落盘；失败才告警。
  - `normalizeState` 加载旧数据时立即瘦身，自动迁移历史大快照。
- `WorkspacePage.jsx`
  - 源码回灌只针对 `openTabs`，不再拉取全部服务端项目；`openTabs`
    加入依赖，打开历史项目时再按需回灌。
  - 冻结交接 effect 的 300 ms 启动计时器不再依赖 `projects`（改用
    `projectsRef`），避免远端项目列表更新时反复重置。
  - 若 `activeTabId` 没有审查包，则在**已打开 Tab** 内查找待消费包并
    切换过去；仍不扫描全部项目，避免把绑定 Run 启动到后台项目。
- `visualReview.js` 新增 `findPendingReviewProject`。
- `scripts/g1_task_suite_e2e.mjs` 成本改为汇总全部 Architect Run
  （VISUAL_V0 + BACKEND_BINDING），修复确定性绑定后成本显示为空的问题。

## 验证

- 前端 **115 项 + build** 通过（新增 `workspaceStorage.test.js` 2 项、
  `visualReview.test.js` 1 项）。
- 诊断探针 **3/3**：冻结后均发出 BACKEND_BINDING，契约 2.8 s 内可见。
- G1 mock todo 全链路 **1/1 PASS**，95.0 s。
- 真实 DeepSeek todo **4/4 PASS**：**143.6 / 138.3 / 130.2 / 129.4 s**，
  P50 **134.3 s**、P95 **143.6 s**（此前基线 455–520 s，最优 186 s）。
  最后一次成本 **¥0.069518**（2 个 Architect Run / 2 次调用）。
- 完整真实 5 任务集 **5/5 PASS**、自动验收 **5/5**：
  **P50 130.4 s / P95 200.8 s**，Architect 成本合计 **¥0.36533**
  （平均 ¥0.073066）。产物
  `reports/g1/runs/2026-12-05T01-47-15-921-auto/`，报告
  `reports/g1/g1_2026-12-05T01-47-15-922Z.md`。
  ToDo 200.8 s 为本轮最慢（V0 起草方差），其余 123–145 s。

## 边界

- 本轮为单轮 5 任务；人工接受率仍 PENDING、回滚率未触发。
- 截图里的表格数（tables=1）来自契约 DDL 计数口径，未在本轮调整。
- 服务端历史项目仍会出现在项目切换器（仅元数据），打开时才回灌源码。
