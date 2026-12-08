# vibe-platform · 当前状态简报

> 2026-11-18 · 历史细节见 docs/memory/

## 架构
React+Vite → Java21 BFF → Python3.12 FastAPI/LangGraph → Docker 沙盒；中间件复用 ~/Workspace/infra；六边形分层。

## 已闭环
- 画布/Direct Ops：圈选、拖拽、HITL、Diff、回滚；NodeIdentity/ScopePolicy、错误信封。
- 生成链路：Architect 契约、多 Agent、语义路由、RAG、审计门禁。
- 离线可视化：多页面 VisualDocument + 页面 Tab + 高保真/模拟预览 + 冻结/审查。
- 阶段三 CodeGen：Tailwind JSX + node-id/source；Babel 门禁；自带 inspect SDK 与 /api 代理；写回源码、v0 快照、ChangeLog。
- 存量只读投影：Babel 分析 → 导入 .jsx/.tsx 只读树；不转虚拟树。
- 双轨制：前后端分流；新建强制选从零/导入；空工作区可直达导入；Resolver 以 files/sandbox 事实判定（仅声明存量不再生效）；Fullstack Run 带 projectMode，存量禁止 frontend/fullstack CodeGen，仅后端增量；Architect 首屏切换为存量文案。
- 源码持久化：导入先 PUT BFF，MySQL 存元数据/文件树，MinIO 存正文；重开/清缓存从后端回灌，ReadOnly 投影可直接补拉。
- 写回闭环：Direct Ops Git commit 成功后自动同步快照；sourceSync 异步 + 持久化队列，commit 仍同步完成。Git add/commit/rev-parse 合并为单次容器执行。失败不回滚代码，队列后台重试。
- 删除快路径：安全叶子点击即乐观删除 + 左下角撤回；共享/循环/定义节点仍先确认再 execute，HITL/失败自动恢复。
- 交互规范：`docs/design/15_交互语义与节点身份规范.md` 冻结身份优先级、L0-L3 分级与操作矩阵。
- 两阶段：V0 只出虚拟树 → 画布 delta → BACKEND_BINDING；最终契约带冻结树。
- 审查门禁：FROZEN repeat 未绑定仅 warning；CodeGen 用示例数据；二次 Architect 全量审查交互/repeat+delta。
- 方案文档 01–05；质量分级一次；禁物理外键、分层。
- 源码级可视化：前端 Agent 语义工具复用 Direct Ops（文本/移动/增删/撤回），不 fork Utopia。
- 构建期身份：inspect_plugin / CodeGen 注入 data-oid + vibe-source-map.json；SDK 与 resolver oid 优先，旧 file/line 仅兜底，地图过期 fail-closed。
- 跨文件调用点：importerGraph + callSiteOid 双索引；UPDATE_PROPS 只改调用点 JSX（App.jsx），不触碰组件定义（UserCard.jsx）。
- 高级编辑只走前端 Agent 工具：`update_props` / `update_class` / `update_style`；画布不再暴露 ⚙/🎨/🖌 按钮。
- 低级移动落位使用 manifest.childOids 的 AST 兄弟序号，不再按 DOM children 猜；DOM/AST 不一致时回退。SDK 回传 parentOid，服务端也可从 `[data-oid]` 选择器回补，修复“移动成功但没动 / 找不到落点”。
- 多调用点消歧：优先 React dev `_debugSource` 精确定位；无 Fiber 时按源码顺序 + 运行时实例序号，仍不确定保持 HITL。
- 多实例：SDK 上报 instancePath（父 oid 链 + 同模板序号）；模板/重复实例修改返回 HITL_REQUIRED + 范围选项。
- 数据源删除：静态数组（字面量/同文件变量）可确定性删除对应元素；动态数据仍明确 HANDOFF_TO_AI。
- 容器作用域：Source Map 标注 containerScope=local/component_definition/repeated_template/call_site_slot；local 与 call_site_slot 直接落位，跨文件仍拒绝。仅被 `src/main.*` / `src/index.*` 渲染的入口组件按 local（页面根）处理，存量项目拖拽不再误触 HITL。
- 低级操作不转 Agent：父容器删除/移动连同子树直接执行；共享/循环/多实例不再 handoff，由 SDK 悬停高亮全部子节点提示影响范围。
- SourceSync 边界：删除文件从快照移除；失败任务落盘 JSON 队列，后台指数退避重试。
- 本地 CI：`scripts/ci_local.sh` 串行跑 Python / 前端 + build / BFF；`RUN_E2E=1` 浏览器 E2E、`RUN_CANVAS_E2E=1` 画布套件、`RUN_CHAOS_E2E=1` 生产故障、`RUN_PLATFORM_FAULTS=1` 平台故障矩阵。
- 终极路线：`docs/design/16_平台终极目标与路线图.md` 固化六维目标；M1 闭环进行中。
- 拖拽容错：落点出容器/缝隙时按 48px 几何距离吸附最近容器，不再直接“未能定位父容器”。
- 旧工程兼容：SDK 支持 `file:line` / `file:line:column` 两段与三段锚点，缺失时向上找源码祖先；页面根兜底取真实容器，不再报“标注缺少目标文件”。
- 拖拽实时预览：拖动中按指针求候选父容器与 AST 视觉缝隙，画虚线框 + 插入线；松手复用同一计算，所见即所写。
- 澄清可靠性：Architect 输出上限 8192、JSON 修复重试 2 次，`finish_reason=length` 留告警；LLM 失败文案不再声称“已保留进度”。V0 契约在 validate_draft 校验 visual_document，缺失/非法走结构化打回而非内部错误。
- 两阶段守卫：BACKEND_BINDING 缺冻结树服务端 422 `ARCHITECT_VISUAL_REQUIRED`；前端缺冻结树时不消费审查包并阻断，旧骨架入口按 `outputPhase=BACKEND_BINDING` 门禁，不再误报缺 frontendRoutes/components。
- 代码自愈收敛：Applier 诊断带 source 归属，db.js 缺陷回 DBACoder 重建（不再空转 BackendCoder），index.js 缺陷走 LLM；修复以被拦截候选为基线并只读注入 db.js，Coder 输出上限 8192。
- 生成画布可编辑性：Visual CodeGen 全栈模式不再注入无源码锚点的 FullstackDataPanel / ApiErrorBanner；生成工程自带 inspect_plugin（新增组件文件也会获得 data-oid/source map）；DOM 兜底跨容器移动修正 siblingIndex off-by-one；resolver 支持仅 `data-node-id` 的节点用 manifest.nodeId 反查文件；drag-commit 延后到 Vite HMR 后再清 inline translate，避免“成功后又回弹”。
- 循环模板：CodeGen 的 repeat 样本改为静态数组常量，删除单项走 DELETE_DATA_ITEM 只移除一个元素；map 内删除/移动改为 HITL（只删数据项 / 删除整模板 / 交给 AI），不再“删一个全删”或移动后回退。
- Applier 别名比较：URL 段（job-descriptions）与 Sequelize alias（job_descriptions/jobdescriptions）按去分隔符归一后比较，修复真实 LLM 运行中“2 处 JOIN 别名缺陷反复修不掉”的门禁误报。
- 低级操作免弹窗：静态数组循环项删除自动转 DELETE_DATA_ITEM 只删一条；动态循环/多实例删除与所有循环项移动直接返回可执行错误，不再弹“安全路径”决策面板。
- 视觉所见即所得：CREATE_NEW 生成按 relativeTarget.widthPx/heightPx 近似匹配圈选尺寸（±25%），并沿用当前控件/页面圆角字号颜色；Tailwind skill 不再强制 rounded-full。
- 同父容器排序：拖到兄弟容器边缘按排序处理（共同父容器 + AST 缝隙），只有落在兄弟中央才嵌套；E2E 验证首位顺序按鼠标位置变化。
- 回退根因：grid 只按 y 判定（横向位置被忽略）→ 按行/列阅读顺序；插件 oid 依赖兄弟序号，移动后身份漂移 → 用 data-*/id/name/key 稳定 oid；resolver 的 callSiteOid/file/range 不再覆盖节点自身 oid，组件定义内部移动/删除不再误判跨文件。
- 循环项编辑：CodeGen repeat 包装层带 data-repeat-template/index；拖拽循环项自动转 MOVE_DATA_ITEM 重排静态数据数组，resolver 回传 instance 序号；E2E 验证列表项拖到首位 [丙,甲,乙] 源码与 HMR 一致。
- 拖拽落位（Onlook 式）：拖拽开始即把源节点 `position:fixed` 脱离文档流，原位置放同尺寸 stub 占位；落点几何排除源节点与 stub，只用指针与剩余兄弟的中点/网格缝隙计算序号，修复“抓上半部向下拖永远回原位 / 自动吸到最近组件”。drag-end 后恢复文档流并保留 inline translate，仍由 drag-commit 在 HMR 后清零。
- 新增组件尺寸契约：ADD_COMPONENT 接收圈选 `size.widthPx/heightPx`，写入 `w-[Npx] h-[Npx] min-h-[30px]`；无圈选时按类型兜底（Container 120 / Card 96 / 其他 30），`visual.css` 补 `.vibe-direct-*` 基础 min-height 与 padding，杜绝空 div 长条。
- SET_SIZE 尺寸模式：画布悬浮工具栏提供 Hug / Fill / Fixed；后端按父容器 display/flex-direction 映射 `w-fit`、`w-full`、`flex-1 min-w-0`、`self-stretch`、`min-h-full`、`h-full`，先移除冲突尺寸类；动态 className 返回 `ROUTE_TO_LLM`。
- Alt 自由定位：SDK 按住 Alt 拖拽跳过流式落点，按源节点视觉矩形与最近源码父容器算 `freeLeft/freeTop`；新增 `MOVE_FREE` + AST `position_free`，一次写节点 `position:absolute; left/top; width/height; transform:none; margin:0` 与父容器 `position:relative`；跨文件 / 循环项拒绝，仅该动作放行绝对定位，UPDATE_STYLE 仍禁止 `position:absolute`。
- A2A 双向反馈：新增统一 `a2a.feedback` 事件与运行级日志；Applier/ConsistencyVerifier 把诊断回传 BackendCoder/DBACoder，契约矛盾或代码自愈 2/2 耗尽时自动向 Architect 发 `REVISE_CONTRACT/REVIEW_CONTRACT`；Architect 修订开始与契约确认时回传 BackendCoder；失败事件带完整 `a2aFeedback`，前端错误卡片展示交互时间线并可一键触发契约修订。
- JOIN 别名校验收敛：只收集真正传给 `listRelatedRecords/createRelatedRecord/include.as` 的别名，`/:id/crawl` 等动作端点不再被误报；代码别名若来自契约嵌套路由但缺 relation，直接判 `CONTRACT_DEFECT`；诊断与候选产物同时与上一轮完全一致时短路重试并升级 Architect，避免 2/2 空转。
- Direct Ops 离线缓冲：删除 / 拖拽移动先入队（SDK 乐观隐藏 / 保留 translate），点【提交修改】按入队顺序逐条提交，每条重新取 revision；成功后由 HMR 生效，不再逐条重建 iframe；【撤销】恢复隐藏节点与位移。缓冲与暂存布局共用同一保存动作，仍不改变各 Direct Op 后端逻辑。
- 草稿/预览收敛：`begin_draft` 的 clean-tree 检查排除构建期生成物 `vibe-source-map.json`（`.gitignore` / `.git/info/exclude` 同步补充）；prepare 阶段失败时保留上一次有效 `sandboxId/previewUrl/commitHash`，不再把画布冲成空白。
- 样式预设取色：`style.*` 澄清里的“和现有主按钮一致 / 和登录按钮一样”等 quick option 不再 `skipReference`，进入既有 reference 取色流程，Coder 获得真实 `tailwindClasses/computed style`；普通业务 quick option 仍一键提交。
- 架构师默认样式：契约新增 `componentStyles`，确认时从 VisualDocument 用 CodeGen 的 `_tailwind_classes` 抽取 `primary_button/secondary_button/login_button/input...`；前端样式 quick option 优先直接生成结构化 reference（无需再点选），无默认时回退取色。修复 clarification answer 的 `reference` 在 projectActions 映射中被丢弃的问题。
- V0 大契约：V0 不再让模型输出完整 VisualDocument，改为只出 frontend_routes/page_layout/components，虚拟树由 `build_visual_document_from_contract` 确定性生成；输出预算（markdown≤1200 字、components≤12、routes≤5），修复多实体产品在 8192 token 处截断。实测 AI 求职助理 MVP（3 实体、5 页面、17 路由）完成 V0→契约→前端 CodeGen→全栈生成。
- 生产级容灾加固：BFF 三档超时（健康 3s / 交互 15s / Run 300s）+ 三条独立舱壁/熔断通道（fast-fail `AI_CORE_BUSY` / `AI_CORE_CIRCUIT_OPEN`），traceId 全链路透传；Supervisor/Architect 状态操作改走 15s 交互客户端。Python 侧全局 Run 并发舱壁（`MAX_CONCURRENT_RUNS`）、LLM 连接错误纳入瞬态重试、visual-agent 模型不可用改 503 `VISUAL_LLM_UNAVAILABLE`、停止沙盒容器 TTL GC、MinIO→MySQL 失败补偿删除。
- 运行态持久化 Phase 2：`RunEventBuffer` 事件异步落 Redis（TTL 24h，默认内存回退），Run 快照与已确认契约落 Redis（7d）；进程重启后 SSE 可从持久化事件回放，缺终态时补发 `RUN_INTERRUPTED`，`GET /runs/{id}` 回退快照并把进行中状态收敛为 FAILED；`find_architect_contract` 支持 Redis 回源。BFF `run→sandbox` 映射写 Redis（7d）。项目写锁支持 Redis SET NX + TTL 续期（崩溃后最多 300s 释放），Redis 不可用自动回退本地锁。

## 最新验证
生产级容灾加固后：Python 836 项、BFF 32 项、前端 82 项全通过。运行态持久化实测：Python health `run_store=redis`；跨进程写入/读取事件、快照与已确认契约成功；真实 Architect Run 写入 72 条事件与 AWAITING_CLARIFICATION 快照；模拟重启的第二实例 GET 快照返回 `FAILED / RUN_INTERRUPTED`，SSE 回放包含 `architect.failed + RUN_INTERRUPTED`；Redis 项目锁跨进程互斥验证通过（holder=redis，contender=ProjectBusyError）；Chroma 模型缓存已挂载命名卷，避免重建重复下载。故障注入（暂停 python-ai，220 并发请求 Supervisor）：BFF 健康检查 3.0s 返回 503 DEGRADED、纯 MySQL 接口 0.29s 返回，64 个请求占用舱壁后恢复为 200，其余 156 个 0ms 快速失败 503 `AI_CORE_BUSY`；不再出现 200 线程耗尽。短通道连续 4 次失败后熔断打开（第 5 次 7ms 返回），冷却后半开探测成功自动 CLOSED。LLM DNS 黑洞下 Architect 连接错误按瞬态重试 3 次后以 `ARCHITECT_LLM_ERROR retryable=true` 收敛；`MAX_CONCURRENT_RUNS=8` 已在 Python health 暴露为 `run_capacity=0/8`。
前端 72 项 Vitest；Python 795 项全通过；BFF 23 项 Maven 测试；浏览器 E2E PASS：OID 4/4、删除预览消失 257ms、刷新回灌 3.9s、跨文件 Props 命中 App.jsx 调用点且 UserCard.jsx 未改、Direct MOVE 由真实 SDK 拖段落算出 siblingIndex=2，源码与预览同步重排；拖动中候选父容器框与插入线几何断言通过，松手后提示清零。两阶段全链路 E2E PASS：V0 → 冻结 → BACKEND_BINDING 澄清 → 确认（无旧骨架入口）→ Visual CodeGen → live 画布 → 删除组件 + 跨父容器拖拽均 SUCCEEDED（HMR 后父容器已切换）→ 模拟前端工程师新增组件并被 Direct Ops 编辑生效 → 刷新回灌；call-site E2E 增加定义映射完成等待。Direct MOVE E2E 新增上半部抓取回归：`MOVE_E2E_GRAB_RATIO=0.25` 向下拖到末尾仍得到 siblingIndex=2，拖拽中 stub 存在且 pointer-events:none。Direct MOVE E2E 追加尺寸闭环：尺寸面板发出 Fill/Fixed 消息，SET_SIZE 写入 `w-full h-[80px]`，ADD_COMPONENT 带圈选尺寸写入 `w-[200px] h-[50px] min-h-[30px]`；Alt 拖拽发出 `free:true + mode:free`，MOVE_FREE 写入节点 absolute 与父容器 relative。A2A：Applier→DBACoder / BackendCoder、Consistency→Coder、Coder→Architect（契约修订/复核）、Architect→BackendCoder（修订开始/契约确认）均有单测覆盖，失败事件携带 `a2aFeedback`。别名校验：动作端点不产生 JOIN 别名；契约嵌套路由缺 relation 判 CONTRACT_DEFECT；诊断+候选双指纹相同才短路重试。Direct MOVE E2E 追加离线缓冲：删除入队 → 提交修改 → 源码已删且 iframe marker 未丢（noReload=true），证明不再全量重建。草稿检查：真实沙盒中修改 `vibe-source-map.json` 后 raw status 为 M、带 exclude 的 status 为空，确认不再阻塞 begin_draft。

## 真假边界
DeepSeek 真实调用；鉴权 Mock；BFF 持久化项目/源码快照与 Run/审批归档（实时指标仍在内存，库内用于重启回读与保留治理）；沙盒无 gVisor；未云端部署。

## 下一步
P0：多调用点运行时消歧、rename/add 全量同步、身份模型正式文档；P1：class/style、wrap、预览/构建验证；存量 Phase 2；Redis/云端。

## 面试演示（2026-11-23 · 苍穹数码）
- 叙事：以“日常开发工作流”演示新建 GIS 业务应用；主脚本 `docs/DEMO_GIS_5MIN.md`。
- 预生成：`docs/demo/gis-visual-document.json`（260 节点，4 页：总览/任务看板/成果质检/影像上传）；V0 状态 `docs/demo/demo-v0-storage.json`，live 状态 `docs/demo/demo-storage.json`。
- 离线资产：`docs/demo/vibe-architecture.html`、`docs/demo/vibe-request-flow.html`（Archify，Apache-2.0，validate/deliver/check/browser-check 全通过）。
- 打开：`node docs/demo/open-demo.mjs`；用 `DEMO_STATE`/`DEMO_PATH` 选择 V0 或 live。
- 边界：地图为内联 SVG 示意底图；存量模式仍只读；鉴权 Mock；未上云/无 gVisor。
- Architect 文档中心：本地 localStorage（按项目隔离，最多 10 份 / 单份 200KB / 最多 3 份启用），入口在面板右上角与「追加修改需求」区；上传时规则优先 + DeepSeek 兜底判断长期复用 / 一次性 / 无明确语义，长期入库、一次性仅本次、无明确语义询问；启用的文档随 start / REVISE 发送 `knowledgeDocuments`，Python 按 Markdown 分节 + 中文 bigram 合并进 `retrieved_chunks`。示例文档 `docs/demo/gis-requirements-sample.md`。
- V0 页面根：画布不再渲染根节点的外壳 / 删除按钮，页面根只作为隐式容器与 drop target；`deleteVisualNodeFromDocument` 拒绝删除根节点，默认选中首个子节点，点页面空白处取消选中。
- GIS 真实 E2E：V0 虚拟树编辑 PASS（文案修改、39→40→39 增删、localStorage 校验）；live 缓冲删除 `DELETE_NODE SUCCEEDED`（noReload）；`UPDATE_STYLE` 200 SUCCEEDED；全链路生成 fullstack 7/7 PASS。旧 `architect_visual_chain_e2e.mjs` 的 Direct Ops 仍按即时响应编写，需改成离线缓冲流程。
- 删除组件稳定性：Direct Ops 待提交删除按 `oid+instance` 记账（不再按 selector，避免同 class 兄弟互清记录）；分析响应绑定发起时的 target；提交遇 HITL 先恢复乐观隐藏节点。E2E：同一缓冲连续删除 2 个同 selector 兄弟 + 刷新后再删 1 个，均 SUCCEEDED、noReload、pageErrors 0；前端 82 项测试通过。注意 `sandbox_template/inspect_sdk.js` 改动要 `docker compose up -d --build python-ai` 才持久（本次用 `docker cp` 热更新验证）。
- A2A 协议 Phase 1：`docs/design/17_A2A协议与问题叙事.md`；允许矩阵 + 4 组前后端共用 fixtures + 只读校验器 `ai_core/a2a_contract.py` + 前端纯函数 `a2aNarrative.js`；5 Python / 6 前端测试；默认不接运行时，不影响 V0/live。
- G1 任务集：`scripts/g1_task_suite_e2e.mjs`；mock 3/3 PASS（P50 65.7s / P95 73.6s），已扩到 5 个任务（ToDo/博客/CRM/库存/报销）。
- G4 上下文：`tests/test_g4_context.py` 3 项 PASS（project summary 进入 analyze/contract prompt，不重复问已确认数据库）；`scripts/g4_context_e2e.mjs` 真实多轮 E2E。
- Architect 需求优先：prompt 增加“需求与目的优先、技术选型给优缺点、分层契约 Markdown、请求拆解”；未新增 schema 字段，Supervisor 路由不变。
- 项目规模 / 质量分级（不可跳过）移到用户输入需求之后：Architect 起始必选 L1/L2/L3；`architect.start` 带 `qualityTier`，`architect.started` 返回 `qualityTierRequired`；BACKEND_BINDING 用 sessionStorage 按项目续传；契约确认不再重复询问。
- 项目 Tab 关闭：IndexedDB 草稿 hydration 加 1.5s 兜底；草稿守卫 z-index 200，避免被 Architect 面板遮住；带未保存草稿关闭会弹「放弃并关闭」，E2E PASS。
- 前端 Agent 新增组件：UI Agent `CREATE_NEW` run SUCCEEDED；沙箱 `src/App.jsx` 真实写入 `button.vibe-added-button`（红色「提交」）。注意演示项目没有 sandbox 时「保存布局」会提示“当前页面尚未生成代码”，新增组件必须在 live 项目测试；新增 E2E 的状态 overlay 选择器仍待更新。
- GeoAI 复用目录：`scripts/fetch_geoai_reuse_catalog.py` 拉取 8 个 GitHub 项目（opengeos/geoai、geoai.js、raster-vision、eo-learn、golem、qgis-samgeo、torchgeo、geospatial-ml 清单），生成 `knowledge/geoai_reuse/catalog.md`；`knowledge/` 只读挂载进 python-ai；GIS 查询 RAG Top-2/4 命中该目录；prompt 增加 REUSE/ADAPT/BUILD 与契约复用建议。真实 DeepSeek 单次契约验证：契约第 6 节「复用建议」输出 BUILD/ADAPT/REUSE，含 geoai.js URL、MIT 许可证与集成成本。4 项 catalog/prompt 测试通过；完整 README 存 `docs/reuse/geoai/readmes/`。
- G2 鉴权分两条线：平台登录仍 Mock（`docs/design/18_G2_JWT与审计.md`）；生成应用目前只生成 `server/security.js` 的 bcrypt/sanitize，没有 users 表、`/auth/login`、JWT 校验或 RBAC（`docs/design/19_生成应用JWT与RBAC.md`）。不要把两者混为一谈。

## 2026-11-24 · 方案侦察 + GIS 基线 + 领域定制层
- 澄清前新增方案侦察：`/architect/solutions/discover`（GitHub + 本地复用目录 + 自研；用户选择后以 `solutionChoice` 进入现有链路），前端 ArchitectPanel 增加方案卡片；Python 11 / 前端 6 测试通过。
- 领域定制层：`config/domain_profiles/*.yaml`（行业词/检索词/本地目录/排序/mock）、`config/codegen/stack_dependencies.yaml`（techStack→依赖）、`config/architect/brief_signals.yaml`（抽象需求信号）；核心 `ai_core` 不再含 GIS 词，`tests/test_no_domain_hardcoding.py` 守卫。
- GIS 基线：Iter0 69.8 C → Iter1 90.3 A → Iter2 98.0 A → **Iter3/6 100.0 A**（`samples/gis-baseline-iter6/`）。关键修复：契约 interactions→binding、techStack/正文→依赖、package.json 合并、可执行栈注入、config-driven 地图扩展、页面级 DataList、核心 CRUD 对齐 `/api/v1/facilities`、README/docker-compose。
- 评测集：`config/gis_eval/launch_checklist.yaml` + `scripts/gis_launch_eval.py`；冒烟 `scripts/gis_smoke_e2e.py`；分析 `reports/gis/baseline-analysis.md`。
- 平台自评：`config/platform_eval/checklist.yaml` + `scripts/platform_eval.py`；基线 **90.0 A**（架构/契约/溯源/门禁/确定性/交付/安全/可观测全 100；生产就绪 0：多实体 CRUD、JWT/RBAC、地图打点、云端部署未完成）。
- 画布地基：`config/canvas_eval/checklist.yaml` + `scripts/canvas_foundation_e2e.mjs`；真实 DeepSeek 生成新 GIS（不导出），live 画布 **6/6 PASS**（identity/select/delete-undo/delete-commit/move-commit/identity-after；0 page errors；nodeIdDrift=0）；mock 6/6。一次 DeepSeek 契约非法（logs 子表缺失）被门禁拦截，记入 `reports/canvas/baseline-analysis.md`。
- 画布套件：`scripts/canvas_eval_suite.sh`（foundation + cross-file-call-site + repeat-grid-size-free）mock 全 PASS；add-component SKIP（待 Python Playwright）；CI `RUN_CANVAS_E2E=1 ./scripts/ci_local.sh`，真实 GIS 用 `CANVAS_PROVIDER=auto`。
- 生产基线/故障注入：Iter6 杀 Express → 100% 错误、手动恢复 4.07s；修复 dev.mjs API 1s 自动重启、compose `restart: unless-stopped`、DataList 1s/2s 退避重试 → Iter7 自动恢复 **1.28s**、恢复后 0 错误；`reports/production/baseline-analysis.md`；78 项定向测试通过。边界：仍只有 facilities 真实 CRUD，未做 JWT/地图打点/云端。
- 故障矩阵：浏览器 DataList 后端崩溃后 **1.38s** 自动恢复 20 行、无错误页；DB 独占锁写错误 16.7%→0（`busy_timeout` 5s→15s，写 P95 5.7s，模板回归已加断言）；Redis 不可用 health 200/`run_store=memory`；LLM 不可达 `architect.failed + ARCHITECT_LLM_ERROR`。脚本：`gis_resilience_browser_e2e.mjs`、`gis_db_lock_chaos.py`、`platform_fault_matrix.py`；已接入 CI：`RUN_CHAOS_E2E=1`（含浏览器与 DB 锁）、`RUN_PLATFORM_FAULTS=1`（Redis/LLM，一次性容器）。
- 冒烟 E2E：Iter6 preview PASS（真实地图、DataList、`POST 201` 后 `GET` 命中）。诚实边界：只有 facilities 核心表是真实 CRUD，工单/影像仍是 Mock；JWT/RBAC 未做完整中间件；地图未按设施数据打点；未真正上云。下一步 Iter7：多实体 CRUD + 鉴权 + 地图打点 + 云端部署。
- 证据链：`ai_core/evidence_chain.py` + `scripts/evidence_chain.py`，只读比对 discovery / V0 / 最终契约 / 冻结画布 / source map，输出 ok/mock/weak/missing；`--strict` 可做 CI 门禁。Iter6 基线 **GAPS**（critical 9 / warning 11）：V0 的 `/login`、`/facilities`、`/tasks` 与 3 个工单组件在最终契约丢失；13 API 中 8 个 Mock；方案选择未写入契约。已修 `assemble_contract`：BACKEND_BINDING 用冻结树确定性补齐 routes/components（Iter6 数据恢复 4 路由 / 10 组件），回归测试覆盖。报告 `reports/traceability/baseline-analysis.md`。
- 证据链复验（Iter9 codegen replay）：真实 BACKEND_BINDING 重放 **4 路由 / 10 组件、漂移 0**；契约重放 + 代码生成证据链 **PASS**（critical 0，API 真实/ Mock 10/2，源码映射 60/60）。本轮修复：`contract_audit` 接受 relation alias；多实体真实 CRUD（独立顶层表 + 主从嵌套 + 真实 `/api/v1/health`）；核心表按 CRUD 密度评分，避免 `GET /users` 抢走 facilities；方案选择写入契约正文。Node 冒烟：facilities 200、inspection GET 200/ POST 201、images 200。
- JWT/RBAC 补完：契约含 login/register/me 时生成 `server/auth.js`（Bcrypt + JWT + Bearer 门禁 + `requireWriteRole`）、前端 `src/auth.jsx` 登录门禁与全局 Authorization 注入；登录/注册/健康检查公开，viewer 只读、admin/inspector 可写；首次登录懒创建 admin/admin123（`ADMIN_PASSWORD`/`JWT_SECRET` 可覆盖）。Iter6 契约重新生成 Mock 数 **8→0**；冒烟：无 token 401、admin 登录 200、token 访问 200、viewer GET 200/ POST 403、admin POST 201、register 无 token 401/ admin token 201。剩余：多实体前端 DataList、上传 POST 前端调用、完整沙盒 E2E。报告 `reports/traceability/iter9-codegen-check-analysis.md`。
- Iter9 评估（`samples/gis-baseline-iter9`，codegen replay）：平台自评 **97.0 A**（生产就绪 70%：多实体 + JWT/RBAC 已补，地图打点/云端仍缺）；GIS 可上线评测 **100 A**；证据链 **PASS**（critical 0 / warning 1：影像上传 POST 前端未接）；API 真实 13 / Mock 0；前端 `vite build` 通过。证据链已修正同路径 GET/POST 混淆（上传类 change 优先核对 POST）。报告 `reports/iter9-evaluation.md`；Python **882** + 前端 87 + BFF，`ci_local.sh` PASS。
- 六维终极目标评估（`docs/design/16...`）：G1 70 / G2 57 / G3 58 / G4 67 / G5 70 / G6 85，综合 **68**（2026-11-25 更新 G1）。强项 G5/G6（可观测/人机协同），相对弱项 G2/G3（平台级鉴权/租户/审计、可协商规划）。报告 `reports/six-goals-evaluation.md`。
- G1 真实评测（已完成，2026-11-25）：真实 DeepSeek 5 任务单轮 **5/5 PASS**、自动验收 5/5，P50/P95 **161.8s / 224.7s**，Architect 成本合计 **0.676568 CNY**（均 0.135314）。库存别名门禁修复（`check_orm_schema` 接受 childTable）在全量运行中复验通过。数据：`reports/g1/runs/2026-11-25T00-57-16-592-auto/`（含 `manifest.sha256`）；迭代记录 `reports/g1/real-evaluation.md`。诚实边界：人工接受率 PENDING、回滚率未触发、仅单轮、未接 CI 回归。`ci_local.sh` PASS（Python 884 / 前端 87 / BFF 32）。
- Agent 协作原型（2026-11-25）：`ai_core/collaboration/` 新增 AgentReport、ArchitectInbox、澄清桥、风险门禁、动作台账、A2A 改道、**快速通道**（Architect 预授权标准边，零异常直连且每步仍报摘要；错误/重试/澄清/风险拦截立即收回）。**已接入 fullstack 运行时**：`_publish_a2a` 同步写入 `ARCHITECT_HUB` 收件箱并发 `agent.report`；`_write_bundle` 把 Applier 写操作写入动作台账并发 `agent.action`。**查询接口**：Python `GET /api/v1/internal/collaboration/runs/{runId}`、BFF `GET /api/v1/architect/collaboration/runs/{runId}`，返回 inbox / actions / fastPathGrants。**持久化**：hub 每次写入后用现有 `RunStore.save_snapshot("collaboration", runId)` 落 Redis/内存，查询时按需回灌（完整载荷不持久化）。**快速通道自动化**：Fullstack Run 启动时由 `ARCHITECT_HUB` 预授权（`COLLABORATION_FASTPATH_ENABLED/TTL/MAX_STEPS`），**白名单来源优先级**：契约 `agentPolicy.fastPathEdges`（Architect 确认时从 YAML 冻结）> `FullstackRunOptions.fastPathEdges` > `config/collaboration/fastpath_edges.yaml` > 内置默认；**YAML 支持 mtime 热加载**（`FastPathPolicy.reload()`，授权时自动检查，失败保留旧白名单）。`_publish_a2a` 带 grant 与 retry 状态，Run 结束收回；`COLLABORATION_FAIL_CLOSED=1` 可让报告失败阻断。容器实测 `contract_edges=6`。**前端**：ArchitectPanel 新增“协作时间线”（`agent.report/action/fastpath` 事件归一，最近 8 条），支持“从服务端加载完整记录”并语义去重合并；刷新/切换 Run 自动拉取一次，支持全部/汇报/操作/快速通道筛选；保留 A2A 区块。ContractViewer 概览新增“Agent 协作策略”，只读展示 `agentPolicy`（澄清/风险/用户语言 + 快速通道白名单）；契约确认区可勾选白名单子集，`CONFIRM` 请求携带 `agentPolicy`，服务端在确认时写回契约。证据链新增 `agent policy` 项（未冻结为 weak）。前端 **94 项 + build**；`ci_local.sh` 全量 **PASS**（Python 全量 / 前端 94 / BFF 32）。`test_collaboration.py` 25 项 + API 2 项、fullstack 71 项、前端 **93 项 + build** 通过（此前组合回归 115 项）。
- 全流程原型（2026-11-25）：`ai_core/prototype/` + `scripts/full_flow_prototype.py` 串起需求→契约→拓扑回写→多产物生成→快速通道→迁移→真实消费/幂等→Node 语法→交付打包（Helm/SBOM/manifest）→飞轮；实测 `status=ok`、28 个产物、工单分类 `IT/财务`、重复事件只写回一次、Helm/SBOM 校验通过。`test_full_flow_prototype.py` 4 项，相关回归 **30 项通过**。边界：未接真实 LLM、未启动 compose 容器、前端仅静态壳、飞轮为候选判定。
- 多服务 compose 沙盒（2026-11-25，已完成）：`scripts/compose_sandbox_e2e.py` 真实 `docker compose build/up` 启动 migration + **Redpanda(Kafka)** + api + consumer + agent + web + otel，API `POST /api/tickets` → Kafka `ticket.created` → consumer 消费 → **LangGraph Agent（classify → suggest 两节点）** → SQLite 写回；Agent HTTP `/classify` 实测 `IT/0.88`，Collector 收到 `ticket-agent` + `agent_graph` span；Kafka 重复消息验证幂等（before/after 均 1/1）；Helm/SBOM/manifest 打包校验。文件事件卷保留为本地回退（`KAFKA_BROKERS` 为空时）。实测 `ok=True`，阶段 `compose_up / health / generated_tests / consume / idempotency / otel_spans / delivery`，无残留容器。报告 `reports/compose-e2e/<ts>/report.json`。
- 测试生成（2026-11-25）：生成 `tests/test_app.py` unittest，覆盖分类、写回与幂等；Dockerfile 复制 tests，compose E2E 在沙盒内真实执行 `unittest discover` 并作为独立阶段。进度图 `test_gen` 更新为“部分实现”。
- 应用层飞轮原型（2026-11-25）：`ai_core/prototype/flywheel.py` 用固定 fixtures 真实评测 baseline 0.75 → 候选 1.0，闸门阈值 0.85 通过才允许 `canary`；产物写入 `flywheel/registry.json`，明确 `training=not-performed`。测试 2 项。
- 镜像发布链路（2026-11-25）：`scripts/registry_delivery_e2e.py` 构建 api/consumer/agent/web 四个镜像，推送本地 `registry:2`，校验 tags 与 digest，并回写 `dist/manifest.json` 的 `registry` 字段。实测 `ok=True`，四个镜像 digest 均已记录；报告 `reports/registry-e2e/<ts>/report.json`。边界：本地 registry，未接企业镜像仓库/签名/扫描策略。
- 多服务生成产品入口（2026-11-25）：Python `POST /api/v1/internal/generated-apps/generate` + `GET /runs/{id}`，BFF `POST /api/v1/architect/multi-service/generate`；前端 ArchitectPanel 增加“多服务生成（原型）”按钮，返回状态/产物数/幂等/镜像摘要。当前使用固定工单蓝图（Kafka + consumer + LangGraph Agent + OTel），同步生成并跑 SQLite 冒烟；**不是 compose 实时预览**。BFF 实测 `runId=ff_20261125T084822Z_0370ef45`、`status=ok`、产物 41、幂等第二发 true、交付校验 true。测试：Python 2 项、前端客户端 2 项；BFF 37、前端 96。
- K8s / OTel 交付清单（2026-11-25）：生成物新增 Helm `Service / Job / ConfigMap / PVC / OTel Collector`，迁移以 pre-install/pre-upgrade Job 执行；`scripts/k8s_manifest_check.py` 结构校验通过（Deployment=2 / ConfigMap=2 / Job=1 / Service=1 / PVC=1）。**OTel SDK 已注入**：Python consumer/agent 上报 `consume_event/classify`，Node API 上报 `POST /api/tickets`；compose 增加 Collector，E2E 阶段 `otel_spans` 实测命中 `ticket-consumer`、`consume_event`、`ticket-api`。边界：未装 helm/kubectl、未做真实集群部署；调试容器 `debugotel/debug2/debug3/debug4` 因守卫规则未自动清理。
- 平台鉴权底座（2026-11-25）：BFF 新增可开关 OIDC Resource Server（`VIBE_OIDC_ENABLED` + issuer/JWKS，启用缺配置启动失败）、`TenantContext/TenantFilter`（**JWT claim `tenant_id` 优先**，与 `X-Tenant-Id` 不一致返回 403；校验/回写/清理）、`AuditFilter + vibe_audit_event` MySQL 只追加审计（POST/PUT/PATCH/DELETE，不记请求体，失败仅告警）、**审计查询 API** `GET /api/v1/audit/events`（管理员、按租户、limit≤200）。BFF **37 项测试通过**；实机 POST 422 后 MySQL 记录 `tenant_audit / user_audit / POST /api/v1/architect/documents/classify / 422`。边界：无 RLS、未接真实 IdP、审计无导出/保留策略。设计见 `docs/design/22_平台鉴权租户与审计.md`。

## 2026-11-26 · 生成体验修复（页面完整度 / 横向布局 / 模拟预览）
- RUN_NOT_FOUND：全栈与 Architect SSE 客户端把 404 / `RUN_NOT_FOUND` / `FULLSTACK_RUN_NOT_FOUND` / `ARCHITECT_RUN_NOT_FOUND` 归类为“Run 已过期”，立即停止重连；`useArchitect` 清空旧 `runId/lastSeq/steps` 并提示重新生成，全栈错误卡片显示专用文案。启动时仍即时写入 started 事件，Redis 有历史时回放为 `RUN_INTERRUPTED`。
- V0 页面完整度：`components` 支持 `page/region/sample_data/fields`；确定性构建器按页面归位组件，生成 header/sidebar/main/footer、指标卡、表格/列表真实示例行、表单字段，并把主区域按“指标区/工作区/内容区”横向分带（保持组件原顺序）。V0 门禁（非 skeleton_mode）要求首页 ≥2 业务区块、每个路由至少 1 个业务组件、全栈首页含 list/table/form/summary 之一。
- 画布/预览：表格节点优先渲染真实子行（不再叠假表头）；预览改为“浏览器窗口”样式（地址栏 + React 模拟页 + 多页 Tab/navigate/模拟数据），样式与画布保持一致。
- 验证：Python **930** 项、前端 **102** 项、`npm run build` 全通过。

## 2026-11-26 · 页面删除 + 门禁错误路由
- 虚拟树页面删除：页面 Tab 增加 ×；至少保留一页；删除活动页自动回退相邻页，指向该页的 navigate 交互一并清理；可撤销。
- RUN_NOT_FOUND 误判修复：只有“续传旧 Run”的 404 才判定过期；启动新 Run 的 404 保留真实接口/配置错误，不再显示“上次记录过期”。
- 门禁错误统一路由：`ai_core/collaboration/error_router.py` 汇总错误目录（错误码 → 负责 Agent）、分派计划、尝试账本与高频统计；单错误最多修复 **3** 次（`MAX_FIX_ATTEMPTS`），超过必须回到 Architect；Applier / Consistency / Coder 等门禁的自愈上限统一为 3。
- 可观测：每条门禁错误写 `logger.warning` + `data/gate-errors.jsonl`；A2A 反馈附带 `gateRoute` 并发 `gate.error.routed`；`GET /api/v1/internal/collaboration/errors/catalog|stats`、`/runs/{id}/errors`，BFF 代理 `/api/v1/architect/collaboration/errors/*`；Architect 契约 prompt 注入错误目录与分派规则。
- 验证：Python **942** 项、前端 **105** 项、BFF 测试、`npm run build` 全通过。

## 2026-11-26 · 运营化补强（Admin 指标 / 限流 / 审计导出）
- Admin 看板：新增 Token/成本 KPI（输入、输出、总额、成本、均值、覆盖率）；BFF 从 Run 事件 `payload.usage` 聚合，按 `type+node+ts+tokens+cost+calls` 指纹去重，兼容 SSE 重放；演示数据补齐 usage。
- 门禁错误看板：BFF `GET /api/v1/admin/gate-errors/stats` 透传 Python 账本；Admin 新增“门禁错误 Top”面板（次数、阶段、耗尽数、最大修复次数）。
- 平台级限流：`RateLimitFilter` 按租户令牌桶，默认 **600 次/分钟**；健康检查、CORS 预检与静态资源豁免；超限 429 `RATE_LIMITED` + `Retry-After`；compose 与 `.env.example` 增加开关。
- 审计导出：`GET /api/v1/audit/events/export` 按当前租户导出 CSV（≤5000 条，仅管理员）。
- Fullstack LLM 修复调用采集 usage 并写入 `fullstack.applier.llm_repair` 事件，供 Admin 统计。
- 验证：Python **942** 项、前端 **105** 项、BFF **45** 项、`npm run build` 全通过；`/admin/metrics`、`/admin/gate-errors/stats`、`/audit/events/export` 实机 200。

## 2026-11-26 · G1 回归（页面完整度 + 3 次自愈）
- 最终真实 5 任务 **5/5 PASS**、自动验收 5/5；P50 / P95 **189.2s / 252.9s**；Architect 成本 **0.697752 CNY**（均 0.13955）。对比 11-25：P50 +17%、成本 +3.1%，V0 节点 22–52（页面更完整），门禁错误 0 条、3 次自愈未触发。产物 `reports/g1/runs/2026-11-26T02-54-55-004-auto/`。
- 同日首轮 4/5 为验收时序误判：fullstack 成功后 8s 截图，Vite 首次编译未完成导致 iframe 空白；沙盒 200、headless 复核正常。`g1_task_suite_e2e.mjs` 改为 30s 轮询 live 正文；报销单任务重跑 181.9s PASS。
- Admin 实测本轮 G1：15 个 Run、**405,218 tokens**、**0.915148 CNY**、10 个带 usage 的 Run；门禁错误 Top 为空（无确定性错误）。
- 边界：人工接受率 PENDING、回滚率未触发、单轮无方差、未接 CI 回归。

## 2026-11-26 · 测试层与测试 Agent（test_agent）
- 新增 `ai_core/testing/`：`models`（TestRequest/Plan/Report）、`planner`（从契约确定性生成 L1/L2/L3 计划）、`runner`（HTTP 验收 + 沙盒内回退）、`agent`（执行、失败回流、报告回传）、`manifest.json`。注册进 AgentRegistry，`dispatchable=false`，Supervisor 不会自动抢占 UI/Architect 请求。
- 分级：L1 预览 shell（轮询 200 + `#root`，按 `text/html` 请求）；L2 登录 → 集合查询 → 创建 → 详情 → 更新 → 复核 → 删除；L3 生产仿真检查未接入时如实 `SKIPPED`，不伪造通过。L1/L2 报告带“仅供参考”提示。
- 容器部署回退：python-ai 无法直连宿主 127.0.0.1 沙盒端口时，自动在沙盒容器内用 `wget` / Node fetch 执行，保持与浏览器同源。
- 失败治理：`TEST_*` 错误码进入 `error_router`（最多 3 次，超限回 Architect），报告写入 A2A 日志与 Architect 收件箱；门禁统计重启后从 JSONL 恢复（实测 224 条历史）。
- API：`POST /api/v1/internal/testing/runs|plans`、`GET /runs/{id}|/reports`。实机 expense 沙盒：L1 PASS、L2 PASS（含 update/verify_update/delete）、L3 SKIPPED。
- 可观测/可评测/可迭代：`testing/metrics.py` 聚合 Run 数、分级通过率、检查耗时；报告写 `data/test-reports.jsonl` + RunStore 快照，重启后可按 runId 回源；`GET /testing/metrics|reports`，BFF `/api/v1/admin/testing/metrics|reports`，Admin 新增“测试验收”面板（通过率、分级、最近报告）。
- Fullstack 可选后置验收：`FULLSTACK_TEST_AGENT_ENABLED`（默认 false）、`TIER`（L1）、`TIMEOUT`；开启后发 `fullstack.test.started/completed/failed`，完成事件与快照携带 `testReport`；验收失败只追加 warning，不改判生成结果。
- 验证：Python **956** 项、BFF **47** 项、前端 **105** 项 + build 通过；实机 expense 沙盒 L1/L2 PASS、L3 SKIPPED；Admin 测试指标实测 `totalRuns=3 / checkPassRate=1.0 / L1·1 + L2·2`。边界：L2 是 HTTP 级业务闭环，尚未接 Playwright 浏览器交互；L3 需独立 Verify 沙盒。

## 2026-11-26 · 项目/契约持久化 + 就绪探针 + 沙盒空闲回收
- 项目持久化：BFF `/api/v1/projects` 支持列表/创建/详情/更新/软删；写入 MySQL `projects`；前端新建/导入/关闭同步到服务端，刷新时拉取并合并服务端项目（本地源码保留）。G1 mock 实测 `proj_677f9d23465e` 已落库。
- 契约持久化：`project_contracts` 表按需创建，`POST /api/v1/projects/{id}/contracts` 保存契约 JSON；前端契约 `CONFIRMED` 后自动落库（按 projectId+contractId 去重）。G1 mock 实测 `ctr_5893ffd55c674ee0b4b1 / CONFIRMED`。
- 就绪探针：React 沙盒创建/重启时轮询首页并要求 `id="root"`，完成后再返回 `fullstack.sandbox.ready`；导入 HTML 项目仍只查 HTTP 200。
- 沙盒空闲回收：Provider 记录 `last_used`（get/apply/read/restart），后台 GC 默认 **30 分钟** TTL、5 分钟巡检；重启后发现的受管容器给一个完整 TTL 宽限，避免误杀。配置 `SANDBOX_IDLE_GC_ENABLED / TTL / INTERVAL`。
- 测试报告可迭代：重启后 `GET /testing/metrics|reports` 从 JSONL 恢复；实测重启后指标仍为 `3 runs / 1.0`。
- 验证：Python **956**、BFF **50**、前端 **105** + build 通过；G1 mock 单任务 PASS；真实 DeepSeek todo 单任务 PASS（447.2s，V0 34 节点，成本 0.141568 CNY）；项目/契约实机落库（mock `proj_677f9d23465e`、真实 `ctr_5665e9d973f54a069d15` 均 CONFIRMED）。
- 边界：服务端项目只恢复元数据，源码仍依赖本地草稿/`project-sources`；`SUCCEEDED` 沙盒保留（预览需要），失败即时销毁仍待配置化；真实 5 任务未在本轮后全量复跑；当前沙盒 14 个，空闲 GC 30 分钟后回收。

## 2026-11-26 · 跨设备源码同步 + Playwright UI 闭环
- 源码上云：Fullstack 成功后从沙盒读取 27 个文本产物（src/server/config），PUT 到 BFF `project-sources`（MinIO），实测 `proj_b2ba0f834fe9` 27 文件 / 324,269 bytes；前端移除“仅 App.jsx 自动保存”避免覆盖完整快照，跨设备通过 GET `project-sources` 回灌。
- 项目/契约列表：MySQL 现有 12 个项目；G1 创建的项目与契约均落库。
- Playwright UI：`scripts/ui_test_runner.mjs` 独立 runner（登录→选创建表单→填值→提交→成功文案→回首页刷新→数据仍在）；TestAgent 新增 `ui_flow`，`UI_*` 错误码进入 error_router。
- CodeGen 修复：表单提交真实 FormData（input `name` 由标签推导）、POST 成功显示“提交成功”、按契约 GET 集合追加 DataList。真实 TODO 验收：UI PASS，刷新后 marker 仍在。
- 447s 诊断：节点耗时对比（DBACoder 8.6→43.8s、Backend 2.0→13.2s、Frontend 2.4→11.0s、Build 57.8→78.9s、SandboxRestart 6.7→14.2s），就绪探针仅 +~7s，不是冷启动；整体呈上游模型/宿主负载波动。
- 待办：失败 Run 立即销毁、切项目 stop/start 秒级唤醒（当前 30min 空闲 GC 是销毁而非休眠）。
- 正式 5 任务回归（2026-11-26T07-08-41）：**5/5 PASS**、自动验收 5/5；P50 / P95 **204.1s / 214.8s**；Architect 成本 **0.754138 CNY**（均 0.150828）；产物 `reports/g1/runs/2026-11-26T07-08-41-131-auto/`。
- Playwright UI 真实断言（修复后）：**5/5 PASS**——TODO / Blog / CRM / Inventory / Expense 均完成“打开页面 → 填写 → 提交 → 成功提示 → 回列表刷新后数据仍在”。修复项：DataList 监听提交成功事件自动 refetch；CodeGen 生成 `QuickCreate`（+ 新增弹窗，字段来自 DDL，与 DataList 同集合根）；表单提交真实 FormData；登录路径按 `/login` 优先匹配（修复 Blog 登录被注册到 `/posts`）；UI runner 支持弹窗表单与 60s 导航超时。
- 正式回归前 447s 异常：节点耗时 DBACoder 8.6→43.8s、Backend 2.0→13.2s、Frontend 2.4→11.0s、Build 57.8→78.9s、SandboxRestart 6.7→14.2s；就绪探针仅 +~7s，属模型/宿主负载波动，不是冷启动。
- 验证：Python **958**、前端 **105** + build、BFF **50**；源码 27 文件 / 324KB 跨设备回灌实测；正式 5 任务回归 **5/5、P50 204.1s / P95 214.8s、成本 0.754138 CNY**。

## 2026-12-01 · 业务 Eval 适配双轨制
- 重建环境后首轮真实 Eval 为 0/4：DeepSeek 余额 402 + Redis 超时叠加，且默认 SSE 300s 被逐条打满；API 恢复后单条 biz_001 169s PASS。
- Harness 修复：Architect 请求不带源码（避免被判 EXISTING_SOURCE → 全栈 422）；全栈前自动冻结契约内 V0 视觉稿（FROZEN + contentHash）；路由断言忽略 `/api/v1` 版本段。biz_002 全链路 PASS（290s，契约 11/11、产物 3/3）。
- 完整 4 条套件未跑完（停在第 3 条）；`docs/business_eval_report.md` 仍为旧 0/4 报告待重跑覆盖。
- 2026-12-01 重跑完整套件 **4/4 PASS**（契约 4/4、产物 3/3，1243.7s，128,418 tokens），报告已覆盖；修复两处 CodeGen 缺陷：
  - 上传契约：BackendCoder 的 `request.file.*` 字段映射改为 `if (request.file)` 包裹，普通 JSON POST 不再 500，集合路由同时兼容 JSON 与 multipart。
  - FULL 阶段视觉树：模型可能输出 `fixed` 模态框，FrontendCoder 门禁拒绝；装配阶段用统一禁用前缀表（`FORBIDDEN_LAYOUT_TAILWIND_PREFIXES`，含 tailwind 与 className）检测，命中则按组件清单确定性重建并在 assumptions 留痕。
  - 验证：相关 Python 164 项（fullstack / architect / v0 / visual codegen / visual document）全通过。
- 2026-12-01 评测升级：业务 Eval 改为真实两阶段链路（VISUAL_V0 → 冻结 → BACKEND_BINDING → 全栈），完整 4 条再次 **4/4 PASS**（1938.6s、302,796 tokens、**¥1.142610**；multipart 上传真实落盘回读通过）。评测历史落 `docs/eval_history/business_eval.jsonl`（`--no-history` 供冒烟）；`deepseek-flash` / `deepseek-v4-pro` 等网关别名回退 chat 目录价，成本不再为 0；G1 冻结后等待放宽到 180s；新增 `docs/design/23_评测飞轮与用户画像.md`。

## 2026-12-02 · 基线样本修复 + 飞轮落地
- platform_eval 基线从已丢失的 `samples/gis-baseline-iter6` 切到 **iter9**（config 与脚本默认值）；在 `samples/gis-baseline-iter9/source` 安装依赖 + `vite build`，生成 `dist/` 与 `public/vibe-source-map.json`，本地 dev server 冒烟 PASS（`reports/gis/smoke-20261202-084053.json`）。平台自评 **97.0 A**，delivery / traceability 均 100。
- 飞轮 M4.1 + M4.3 落地：`ai_core/flywheel/`（反馈脱敏与租户隔离、数据集版本、五项闸门、候选状态机、审计台账）、API `/api/v1/internal/flywheel/*`；模拟用户 4 persona 确定性生成 + 可选 `llm_generator`。新增 20 项测试通过。
- BFF / Admin 接入：`FlywheelProxyService` + `FlywheelFeedbackController`（`POST /api/v1/flywheel/feedback`）+ `AdminFlywheelController`（摘要 / 候选 / 台账 / 审批 / 灰度 / 回填 / 全量 / 回滚 / 拒绝）；AdminPage 新增「评测飞轮」面板。BFF **54** 项、前端 **105** 项 + build 通过。
- 真实 HTTP 冒烟（python-ai 容器，独立端口）：反馈脱敏、模拟数据集、注册→评测→审批→灰度→回填→全量，台账 6 条，summary `PROMOTED=1`，全部通过。
- 证据链修复：`inspect_plugin` 把 `data-node-id` 写入 source map `nodeId`（React JSX + Vue），iter9 重建后证据链 **pages 4/4、sourceTrace 60/60**，warning 6→2；新增回归测试。GIS baseline 刷新为 **100 A**。
- 上传闭环：`change` + 上传语义统一推断 POST；Visual CodeGen 生成 `src/UploadPanel.jsx`（路径参数 + 文件选择 + FormData）。反馈组件 `FlywheelFeedbackBar` 已挂到运行时详情抽屉。
- G1 复跑：首轮 **1/5**（V0 首页缺数据区块 ×3、契约等待超时 ×1）；修复 V0 确定性补 `summary` 并重建虚拟树、契约等待 180s→300s 后完整 **5/5**。严格口径（`contentLoaded` 排除“加载中…”）最终 **5/5**，P50/P95 **455.4s / 499.3s**，Architect 成本 **¥1.409238**。产物 `reports/g1/runs/2026-12-02T04-24-23-478-auto/`。中途 3/5 为“确认视觉后回到演示项目 / 面板未重开”的 UI 竞态，已加项目重开与顶部入口兜底，单跑 blog/expense 均通过。
- 真实灰度流量：`kind=model` 按租户 + Run ID 稳定分桶，命中即切换 Architect 模型；`kind=prompt` 的 `payload.appendix` 追加到 System Prompt。两者都发 `architect.canary.selected`、台账写 `candidate.routed`，回滚后立即停止。HTTP 实测：模型与 prompt 命中、非命中、回滚后均符合预期；全量 **994** 项通过。
- 基线升级（2026-12-02）：契约装配修复（table/summary 恢复、丢弃悬空交互、上传交互自动补、bindings 按契约路由优先 POST）后，生成真实 `UploadPanel.jsx` 与 `POST image-records`；后端把嵌套 `inspection-tasks/{id}/image-records` 改为真实 CRUD（上传写 `image_url`），`logout`、`password`（bcrypt）、`dashboard/summary`（真实计数）均真实化。视觉扩展支持自带组件文件，geoai 增加 `MapMarkers.jsx`（fetch 设施点 + divIcon Marker + leaflet.css），Playwright 实测地图渲染 **1 个 Marker**；鉴权表不再灌假用户，admin/admin123 可登录。**iter10** 跟踪基线：GIS **100 A**、证据链 **PASS critical 0 / warnings 0**、API **25/0/0**、交互 **2/2 真实**、源码映射 **207/207**；平台自评 **99.0 A**（production_readiness 90，仅云端部署未过）。`config/platform_eval` 已指向 iter10，iter9 保留为历史。脚本已加冻结失败即退出。
- 边界：人工接受率仍 `PENDING`、回滚率 `NOT_EXERCISED`；rules / generator 候选的灰度语义未定义；`.git` 已清理完整（reflog 清空、dangling 已 prune）。

## 2026-12-03 · 飞轮性能实验 + 契约门禁 A2A
- 飞轮评测开关：`FLYWHEEL_FORCE_CANDIDATE`（默认空，仅离线评测）；飞轮 16 项、canary key 2 项、契约 A2A 2 项测试通过。
- 性能实验：v1 三轮 2/3 通过，质量 0.667 被拒绝；v2 三轮 3/3，均值 504.3→414.8 秒（-17.8%）、成本 -19.1%；10% 灰度后再次契约失败，质量 0.5 自动回滚。
- 契约校验失败接入 `error_router` + A2A：发布 `gate.error.routed` 与 `a2a.feedback`（ConsistencyVerifier→Architect）并写入协作收件箱；`contract_repair_limit` 默认 1→3。
- 契约自动修一次仍失败时弹“基于目的”的澄清：功能目的、必须保留的操作、数据组织方式；用户回答后带着反馈修订契约，最多澄清 1 次。
- Agent 无法解决的 CODE/CONTRACT 失败统一打包 `technicalErrors` + `purposeQuestions`；非终态事件 `fullstack.clarification.required` 带 `needsClarification`，前端同时展示具体错误、目的问题与用户补充。环境/沙盒/内部错误不误触发澄清。
- 受控失败诊断（只读页提示词）未复现契约失败（620 秒 PASS），强制开关已关闭；该路径由后端 62+18 项与前端 ClarificationForm 渲染测试覆盖。
- 实测直接调用 fullstack 流（GhostButton 调用未声明路由）：`fullstack.failed` 实带 `needsClarification=true`、`technicalErrors`（undeclared_interaction_route）与 `purposeQuestions`；浏览器弹窗尚未实拍。
- 全栈失败澄清改为非终态 `AWAITING_CLARIFICATION`：发 `fullstack.clarification.required`，SSE 保持。`CODE` 失败回答后从 LangGraph checkpoint 断点恢复（`update_state` + `invoke(None)`），状态 `RUNNING`、发 `fullstack.resumed`，澄清注入 LLM BackendCoder 修复 Prompt；`CheckpointResumeTest` 验证 DBACoder 只跑 1 次、BackendCoder 失败后继续、只澄清 1 次。`CONTRACT` 失败回答后转 `HANDOFF_TO_ARCHITECT`，发 `fullstack.clarification.answered` + 终态 `fullstack.failed`（带 `revisionPrompt`），前端自动回 Architect 修订。live HTTP 恢复受 sandbox 启动超时阻塞，未完成。
- 仍缺：canary 分桶未覆盖 `base_run_id` 缺失的流程（同任务出现两个 key），后续改用 `projectId`。
- 今日固化：`docs/memory/2026-12-03_contract_clarification_fullstack_resume.md`。

## 2026-12-04 · 遗留问题复盘与修复
- 全栈澄清弹窗按 `failureKind` 分流：CODE 显示“同一 Run 内继续修复”，CONTRACT 才回到契约；新增组件渲染测试。
- canary 分桶改为无条件使用 `project_id`，V0 与 BACKEND_BINDING 不再因缺 `base_run_id` 落两个桶。
- live HTTP 断点恢复打通：`read_sse` 支持暂停事件；新增 `scripts/fullstack_clarification_live_check.py`；实测 CODE → 澄清 → 恢复 → SUCCEEDED，DBACoder 只跑 1 次（32.8s）。
- 修复沙盒重启失败被误判为 CODE：新增 `FullstackSandboxError`（ENVIRONMENT），不再触发无关澄清。
- backend 模式重启探活已修复：BackendCoder 落盘前调用 `ensure_dev_runner_files`，纯 `vite` 的根 `dev` 改为 `node scripts/dev.mjs`（自定义命令不动，幂等）；live 在 `restartSandbox=true` 下恢复后 SUCCEEDED，`/api/health` 正常。
- 全栈澄清弹窗已覆盖 Visual CodeGen 主路径（共享 `FullstackClarification`），错误卡片按 `failureKind` 分流。
- 旧全栈 E2E 修复：Architect 不带 `source.files`，契约 DRAFT 虚拟树先冻结；`fullstack_generation_e2e_test.py` 34s 全通过。
- 浏览器 E2E 实拍通过：`scripts/fullstack_clarification_ui_e2e.mjs`（V0→冻结→BACKEND_BINDING→CODE 弹窗→BFF 回答→恢复 SUCCEEDED）。
- BFF 新增 `GET /api/v1/runs/{id}/fullstack/events/stream`，重启后补 `fullstack.failed`；前端重连已切换。
- canary：真实 `FlywheelService` 集成测试验证同一 projectId 两阶段同候选、台账 key=projectId；真实百分比实验未跑（线上仅 ROLLED_BACK 候选）。
- 验证：Python 89 项、前端 112 项 + build、BFF 54 项、HTTP/浏览器 E2E 全过。详见 `docs/memory/2026-12-04_review_blockers_and_fixes.md`。

## 2026-12-04 · 全栈生成延迟优化
- 真实模型 G1 todo 从基线 **520s / ¥0.25** 优化到 **P50 306s / ¥0.05**（3 次：250.7 / 306.1 / 619.1s；最好 250.7s）。
- 绑定阶段改为**确定性装配 + LLM 兜底**：复用最近 VISUAL_V0 契约的 components/sample_data 生成 DDL、CRUD 路由与交互；中文组件名映射 ASCII 表名；校验/审计失败才回退 LLM。绑定稳定在 94–103s。
- 澄清回答后跳过重复 LLM 分析；BACKEND_BINDING 一轮澄清后直接起草；V0/绑定使用分阶段紧凑 JSON schema，禁止模型输出随后丢弃的 visual_document / 前端结构。
- `npm install --prefer-offline`，BuildVerifier 43s→33s。
- 继续优化：JSON 括号配对截取、目标实体/数据库预填、绑定跳过 RAG 与 analyze、跨沙盒 npm 缓存卷。绑定服务端降到 **17–25s**，CodeGen 热缓存 **36.6s**，最好一次 **218.1s**。
- 200s 仍未稳定达成：V0 起草 77–444s（DeepSeek 解码波动）与冻结后 UI 导航等待是剩余方差；需更快模型/网关。
- 验证：fullstack + architect + v0 + binding + latency helpers + canary **157 项通过**。详见 `docs/memory/2026-12-04_fullstack_latency_200s.md`。
- 2026-12-04 续：DeepSeek 余额恢复后真实样本 #1 通过 **323.3s**；#2 因冻结后绑定 Run 未启动而超时。mock 同代码也间歇失败，确认是**冻结→工作台→绑定启动的 UI 竞态**（约一半概率），不是模型问题；相关自动启动/开面板尝试未稳定，已回退。该竞态是当前速度测量头号阻塞。
- 今日工作汇总：`docs/memory/2026-12-04_day_summary.md`。

## 2026-12-05 · 冻结→绑定竞态根因修复
- 根因不是面板时序：工作区把服务端约 100 个历史项目的源码全部回灌进 state（5–25MB），localStorage 配额溢出后新建项目 / activeTabId 写入被静默吞掉；冻结回工作台从旧快照恢复，activeTabId 落回演示项目，审查包按新项目 id 存储 → 绑定 Run 永不启动。E2E 兜底重开同名历史项目，才出现“存量源码模式”截图。
- 修复：源码只回灌 openTabs；持久化剥离非打开项目 files，配额超限降级为仅结构重试；交接计时器不再依赖 projects，并在 openTabs 内兜底定位待消费审查包。
- 验证：前端 115 项 + build；探针 3/3；G1 mock 1/1（95s）；真实 todo 4/4（P50 134.3s / P95 143.6s，单次 ¥0.069518）；**完整真实 5 任务 5/5 PASS、自动验收 5/5，P50 130.4s / P95 200.8s，成本合计 ¥0.36533**。详见 `docs/memory/2026-12-05_freeze_handoff_race.md`。

## 2026-12-05 · 契约→UI 绑定 + 多实体 + UI 验收
- 修复 `apiRoute` 的 `METHOD /path` 拆解；表单 submit / 按钮 click 按契约绑定，`{id}` 路径参数不绑定；输入 camelCase 自动转 snake_case。真实 ToDo 自定义表单与库存入库/出库表单均提交成功。
- 新增 `architect/binding_entities.py`：多实体表、每表完整 CRUD、字段重合归属表单、无归属表单生成子表与关系；登录组件存在时补 users + auth 路由（已有 users 表则复用）。
- G1 每任务接入 Playwright UI runner（新增→提交→刷新后数据仍在），`uiFlow` 纳入自动验收。
- 完整真实 5 任务：5/5 PASS、自动验收 5/5、UI 5/5；P50 149.8s / P95 188.3s，成本 ¥0.3482；库存/报销均 2 张表。Python 定向 147 项通过。详见 `docs/memory/2026-12-05_contract_to_ui_binding.md`。
- 六目标复评（2026-12-05）：**76**（G1 78 / G2 68 / G3 70 / G4 72 / G5 80 / G6 88；上轮 68）。强项 G6/G5，短板正式 migration、真实 IdP/RLS、通用规划器、人工接受率/回滚。全量 Python 1035、BFF 54、前端 115 + build 通过。详见 `docs/memory/2026-12-05_six_goals_review.md`。

## 2026-12-05 · v1.3 飞轮迭代（RAG 召回 / 记忆衰减 / 接受率抽样）
- RAG 召回评测：`config/rag_eval/queries.json` 12 条固定 query（docId + section 真值）；`ai_core/evaluation/rag_recall.py` 输出 Recall@K / MRR 并对比基线。Markdown BM25 实测 **Recall@5 0.9167 / MRR 0.7917**（11/12，未命中 rag_007 订单表字段）；基线 `reports/rag/baseline.json`（reports 已 gitignore）。
- 记忆衰减：`context_memory.py` 有效票数按 **30 天半衰期**降权，稳定偏好按衰减后票数选择；**180 天且有效票 <0.1** 自动淘汰；冲突消解写 `preference_decisions.jsonl`（chosen / candidates / reason），可追溯。
- 接受率抽样：`ai_core/evaluation/acceptance.py` + `scripts/human_acceptance_sampling.py` 确定性抽 5 个产物；最新 G1 Run 自动复核 **5/5 ACCEPT**（reviewer=auto-eval），但 **humanAcceptance=PENDING**，未伪造人工接受率。
- 验证：Python **1064** 项通过；v1.3 三任务 DONE，迭代 **PROMOTED**；计划进度 9 DONE / 7 TODO。

## 2026-12-05 · v1.2 飞轮迭代（RLS / 计划成本质量 / 通用规划器）
- 平台容器补 `restart: unless-stopped`；VM 重启后 python-ai / BFF / web 自动恢复。
- 租户 RLS 等价实现：`V2__tenant_guard.sql` 12 个触发器（4 张租户表 × INSERT/UPDATE/DELETE）+ `TenantGuardJdbcTemplate` 每条语句前 `SET @vibe_tenant_id`。跨租户写入被 SQLSTATE 45000 拒绝，BFF 返回 403 `TENANT_ISOLATION_VIOLATION` 并写审计（tenant + reason）。`scripts/tenant_rls_check.py` 实测 `crossTenantBlocked=1 / readIsolated=1`。边界：MySQL 8 无原生 RLS，读取隔离仍由仓储强制 tenant 谓词保证。
- 计划级成本 / 质量协商：`ai_core/planning/negotiation.py`（economy/balanced/quality + 预算降级/拒绝）；Architect `costProfile/budgetCny` → `contract.executionPolicy` 与 `architect.started`；飞轮 `plan.created/iteration.started` 写同一策略；`POST /internal/planning/negotiate`。
- 通用任务规划器：`ai_core/planning/generic.py` 7 类模板，输出依赖 / 验收 / 回滚点并校验 DAG；`POST /internal/planning/generic` 实测 bugfix 4 步 2 回滚点。
- 验证：Python **1056**、BFF **55** 全通过；v1.2 三任务 DONE，迭代 **PROMOTED**（`plan_4147c6356741`）。

## 2026-12-05 · 飞轮接管任务拆分 / 循环 / 版本迭代
- 新增 `flywheel/planner.py` + `loop.py` + `/api/v1/internal/flywheel/loop/*`：目标信号→任务（优先级/依赖/验收/门禁）→迭代→门禁→PROMOTED/ROLLED_BACK，版本号 v1.x 自动递增；`scripts/flywheel_plan.py` 一键生成计划并启动迭代。
- 六目标信号生成计划 v1（16 任务）；v1.1 **PROMOTED**：鉴权 E2E、Flyway 正式 migration（BFF 54 项通过）、本地 OIDC issuer 验证 BFF JWT；v1.2 **RUNNING**：租户 RLS、计划级成本协商、通用任务规划器。
- 循环单测 + API 8 项通过。详见 `docs/memory/2026-12-05_flywheel_loop.md`。

## 2026-12-05 · 飞轮 v1.4（告警 / 多轮稳定性 / 回滚演练）
- 告警：BFF 新增 `alerting` 包，熔断打开与 Run 错误率超阈值统一告警，含 traceId / severity / 处理建议；写内存台账 + JSONL + 可选 Webhook，同 code 冷却去重；`/api/v1/admin/alerts` 提供查询、即时巡检与演练。真实暂停 python-ai 触发 `AI_CORE_CIRCUIT_OPEN`；BFF 61 项测试通过。
- 多轮稳定性：`scripts/g1_multi_round_stability.mjs` 串行 3 轮 × 5 真实任务，**15/15 PASS、successRate=1.0**，P50 190.5s / P95 335.0s，成本 ¥1.119436。
- 回滚演练：`scripts/flywheel_rollback_drill.py` 覆盖自动灰度回滚、人工回滚、迭代门禁回滚→任务回 TODO→重试 PROMOTED，**3/3、rollbackRecoveryRate=1.0**。
- v1.4 **PROMOTED**，计划 12 DONE / 4 TODO。详见 `docs/memory/2026-12-05_flywheel_v1_4.md`。

## 2026-12-05 · 飞轮 v1.5（回归对比 / 决策台账 / OTel）
- 自动回归对比：`ai_core/evaluation/regression.py` + API + CLI；成功率/验收率/P50/P95/成本/召回/MRR 统一规则，退化阻塞发布并生成飞轮任务；G1 稳定性脚本自动对比上一版。
- 统一决策台账：`ai_core/decisions` 哈希链 JSONL（按租户），API 查询/校验/汇总；飞轮晋级与回滚、回归阻塞自动落账，篡改可定位。
- OTel：BFF Micrometer Tracing + OTLP、Python FastAPI/httpx 自动埋点 + 沙盒方法 span；compose 新增 `otel-collector`（OTLP→JSONL）。实测 trace `cc2c7dff...` 同一 traceId 覆盖 java-bff、python-ai、sandbox.docker_version，共 10 span。
- 验证：Python **1077**、BFF **61** 项测试通过；v1.5 **PROMOTED**，计划 15 DONE / 1 TODO。详见 `docs/memory/2026-12-05_flywheel_v1_5.md`。

## 2026-12-05 · 飞轮 v1.6（A2A 运行时门禁）
- `A2AFeedbackLog.publish` 接入允许矩阵：越权边抛 `A2AViolation`、不写入运行日志；补齐 `contract_validation` 边；开关 `A2A_RUNTIME_GATE_ENABLED` 默认开。
- 拒绝写统一决策台账（`a2a_edge / DENY`）；新增 `/api/v1/internal/a2a/gate/check` 与 `/violations`。实测越权边 403、台账 `dec_995bed...` 校验通过。
- 验证：Python **1082** 项通过；v1.6 **PROMOTED**，飞轮计划 **16/16 DONE**。
- 下一步：需基于新的六目标复评信号重建计划，否则 `start_iteration` 返回 `LOOP_NO_READY_TASK`。详见 `docs/memory/2026-12-05_flywheel_v1_6.md`。

## 2026-12-05 · 六目标复评 v2 + 飞轮 v1.7
- 新信号 `six-goals-2026-12-05-v2`：综合 **76 → 84**（G1 82 / G2 78 / G3 81 / G4 82 / G5 88 / G6 91）；人工接受率、真实 IdP、云部署列为外部待办。计划 `plan_8752ea4a9345` 13 任务，v1.7 **PROMOTED**（3 DONE / 10 TODO）。
- Run/审批归档：Flyway `V3__run_archive.sql`（两表 + 触发器），终态 Run 汇总与 HITL 审批落库；Admin `/api/v1/admin/archive/*`；保留策略默认 Run 90 天 / 审批 180 天，每日 03:30 清理。真实同步 UI Run 已落库，过期行 purge 实测删除 1 条。
- 租户读取守卫：删除 `TenantGuardJdbcTemplate`（Spring 6 的 update 走私有 3 参 execute，旧实现漏设会话变量），改由 `TenantReadGuardDataSource` 在每次建语句前设置 `@vibe_tenant_id`，并用 `TenantSqlGuard` 拒绝无 tenant_id 谓词的租户表 SELECT。实测全新连接建项目成功、跨租户插入 45000。
- 反馈数据集：`create_feedback_dataset` 按 caseId 复用输入并叠加 outcome/rating，保留 feedbackId/runId；API `datasets/from-feedback` + BFF Admin 代理。
- 验证：Python flywheel 定向 34 项通过；BFF 67 项通过（`GlobalExceptionHandlerTest` 在宿主 Java 25 上为既有 Mockito 环境失败）。详见 `docs/memory/2026-12-05_flywheel_v1_7.md`。

## 2026-12-07 · 飞轮 v1.8（记忆决策台账 / 跨领域任务集 / 字段级 RAG）
- 记忆冲突决策接入统一台账：`ProjectMemory` 冲突 `SELECT` / 淘汰 `PRUNE` 以 kind `memory_preference` 写租户哈希链，metadata 带 `projectId`/`chosen`；项目级 JSONL 保留。真实探针选 `blue` 后可经 `/internal/decisions?kind=memory_preference` 回读，`verify=True`。
- 跨领域任务集：G1 从 5 扩到 **8**（新增 `appointment` 医疗 / `course` 教育 / `shipment` 物流）；mock **8/8**；真实新增 3 任务 **3/3 PASS**、自动验收 3/3，P50/P95 **131.3s / 135.8s**，成本 **¥0.224814**（`reports/g1/runs/2026-12-07T01-21-42-145-auto/`）。
- V0 稳健性：模型漏 `implementation_path` 时 `_ensure_v0_visual` 按前端路由确定性补齐（assumptions 留痕），修复 appointment 首轮 `VISUAL_V0_INVALID`；单任务复跑 PASS。
- RAG 字段级召回：DDL 表名/列名作为仅索引词项 + 章节标题 2 倍权重，正文不变；**12/12、Recall@5 1.0、MRR 0.9167**（基线 0.7917，IMPROVED），报告 `services/orchestrator/data/rag/rag-recall-20261207T012149Z.json`。
- 验证：定向 Python 28 + architect 30 项通过；`black` / `node --check` / python-ai 重建健康。v1.8 **PROMOTED**，计划 6 DONE / 7 TODO；后续 ready 以 G3/G5 为主。详见 `docs/memory/2026-12-07_flywheel_v1_8.md`。

## 2026-12-07 · 飞轮 v1.9（规划器评测 / 告警 Webhook / OTel 保留）
- 通用规划器真实评测：`config/planner_eval/tasks.json` 12 个跨类型任务 + `ai_core/planning/evaluation.py` + `scripts/generic_planner_eval.py`；修复关键词平票（migration 等具体类型优先），**12/12**、分类/校验/关键步骤均 1.0；基线 `reports/planner/baseline.json`。
- 告警 Webhook：BFF 异步投递、HMAC-SHA256 签名、3 次指数退避（5xx 重试/4xx 不重试）、`/api/v1/admin/alerts/deliveries` 投递台账；真实本地 sink 验证签名精确匹配与 DELIVERED；`AlertingServiceTest` 7 项通过。
- OTel：Collector 替身支持 traceId 确定性采样、按大小轮转、按天数/份数保留，`GET /` 输出统计；修复“超额误删最新文件”。真实演练 18 span/0.5 采样 → 保留 12、丢弃 6、轮转 3；链路 drill 10 span、ok=true。
- 验证：定向 Python 13 项、BFF 71 项（仅既有 Java 25 Mockito 环境失败）；python-ai 重建后容器内规划器 12/12。v1.9 **PROMOTED**，计划 9 DONE / 4 TODO。详见 `docs/memory/2026-12-07_flywheel_v1_9.md`。

## 2026-12-07 · 飞轮 v1.10（回归发布门禁 / HITL 统一台账）
- `scripts/eval_gate.py` 聚合 RAG / 规划器 / G1 稳定性最新报告与基线；退化退出码 2，写 `regression_block` 决策并生成飞轮任务；`ci_local.sh` 新增默认开启的 Eval gate（`RUN_EVAL_GATE=0` 关闭，`EVAL_GATE_PUSH=1` 推送）。
- 回归实测：真实报告 OK 退出 0；合成退化报告 blocked、生成 `plan_cde4e8ef8183` 2 任务、退出 2。
- HITL 统一台账：`record_human_decision` 接入 Architect（澄清/契约/冲突/取消）、Agent（澄清/安全路径/审批/取消）、Fullstack 澄清、Direct Ops 共 10 个入口；`/internal/decisions` 支持 `runId`/`projectId` 过滤。
- 真实 mock Architect 探针：澄清 ANSWER + 契约 CONFIRM 写入同一哈希链，按 Run 查 2 条、按项目 3 条、`verify=True`；相关测试 169 项通过。
- v1.10 **PROMOTED**，旧计划 11 DONE / 2 TODO（`a2a_runtime_gate`、`collaboration_bridge_gate` 已 ready）。详见 `docs/memory/2026-12-07_flywheel_v1_10.md`。

## 2026-12-07 · 飞轮 v1.11（A2A 跨副本归档 / bridge 门禁）
- A2A 越权事件新增 Redis 租户级归档（LPUSH/LTRIM/TTL，不可用回退内存）；`list_violations(tenant)` 合并本副本与归档，API 按 `X-Tenant-Id` 查询。真实跨进程：replica B 本地 0、merged 1；HTTP 403；租户间隔离。
- `CollaborationBridge.ingest_feedback` 先过 `A2AFeedbackLog.check`，越权抛 `A2AViolation` 并写决策台账；允许矩阵补充 `InfraCoder→Architect delivery_ready/PACKAGE`。
- 验证：A2A/协作 37 项、原型/错误路由 21 项通过；python-ai 重建。v1.11 **PROMOTED**，旧计划 **13/13 DONE**。
- 下一步必须先基于最新六目标信号重建计划（否则 `LOOP_NO_READY_TASK`）。详见 `docs/memory/2026-12-07_flywheel_v1_11.md`。

## 2026-12-07 · 全量测试与六目标复评 v3
- 全量 CI PASS：Python **1112**、前端 **115 + build**、BFF **71**、Eval gate OK。修复 BFF `GlobalExceptionHandlerTest` 在宿主 Java 25 的 Mockito 具体类 mock 失败（改用记录型 Repository + 手写 ObjectProvider）；A2A 允许矩阵补 `TestAgent→Architect test_report`。
- 平台自评 **99.0 A**（architecture/契约/溯源/门禁/确定性/交付/安全/可观测均 100；production_readiness 90 仅云部署未过），报告 `reports/platform/platform-eval-20261207-030213.json`。
- 六目标复评 v3：G1 85 / G2 85 / G3 88 / G4 88 / G5 91 / G6 94，综合 **84 → 89**；外部待办仍为人工接受率、真实 IdP、云部署。
- 新信号 `six-goals-2026-12-07-v3` 生成计划 `plan_7ea7f49f980b`（10 个真实剩余差距任务，未启动迭代）。详见 `docs/memory/2026-12-07_six_goals_review_v3.md`。

## 2026-12-07 · 真实产物生成
- 真实 DeepSeek 全栈生成 4 任务（todo / crm / inventory / expense）**4/4 PASS**、UI 自动验收 4/4，P50/P95 **246.1s / 250.5s**，Architect 成本 **¥0.313802**（全栈 CodeGen 成本未单独计量；账户余额实际减少约 ¥1.97）。
- 产物包 `reports/generated/2026-12-07T03-11-14-110-auto/`：每任务 V0 + 最终契约、30 个源码文件、live.png、record、真实 API 返回样本；4 个预览与集合接口实测 200。今日累计 7/8 任务有真实运行产物（blog 未跑）。
- 产物评估 **平均 73 / C**：UI 4/4、实体 CRUD 6/6、分页/404/注入防护通过；P1 缺陷为筛选查询参数未贯通、ToDo 状态 PATCH 未接线、审批/流水缺 `*_id` 关联、低库存为静态占位；P2 为空 POST 返回 201 并填样例默认值、技术名泄漏 UI、implementationPath 仅后端。详见 `docs/memory/2026-12-07_generated_artifacts_eval.md` 与产物包 `evaluation.md`。

## 2026-12-07 · 生成器硬化（过滤 / 关联 / 422）
- 前端 GET 自动拼 query；后端 `normalizeFilters` + `keyword LIKE` + SQLite/Sequelize WHERE，集合与多实体路由均传 `request.query`。
- `QuickCreate` 支持 `relations`：外键从父集合加载为 `<select>`；graph 从 `contract.relations` 推导 optionsEndpoint/labelField，并补进字段列表；外键可空不强制，避免阻塞 UI 验收。
- 创建接口缺必填列返回 **422 `VALIDATION_REQUIRED_FIELDS`**；`created_at/updated_at/tenant_id` 服务端自动补，仅种子数据允许样例默认值。
- 真实验证：expense 空 POST 422、`status`/`keyword` 过滤正确；inventory 关联选择 `product_id` 落库并返回关联对象；最终 inventory UI 验收 1/1。全量 Python **1116** 项通过。详见 `docs/memory/2026-12-07_generator_hardening.md`。
- 未修：低库存静态占位、UI 技术名文案、implementationPath 仅后端、无生成测试。

## 2026-12-07 · 契约质量确定性修正
- 修复 BACKEND_BINDING 畸形 DDL 根因：`_snake` acronym（SKU→sku/ID→id）、`_column_map` 优先 ASCII fields、中文字段别名、库存流水/出入库实体消歧、表单 `*Id` 合并进实体并生成关系。
- 真实 inventory 04-34：`products` 与 `movements` 列名正确、`products 1-N movements` 关系存在，UI 验收 1/1；422/过滤/关联选择复验通过。全量 Python **1118** 项通过。
- 交互式修改仍走契约 `REVISE` / “追加修改需求”，未新增直接编辑 JSON 的编辑器。

## 2026-12-07 · 生成工程自动测试 + 真实 API Agent
- 全栈工程新增 `tests/api.test.mjs`（node:test）：健康、422、核心 CRUD、分页、AI 无 Key 503；自动登录鉴权工程。`npm test` 统一为 `node --test`，BuildVerifier 在 build 后执行并记录 `fullstack.tests.passed`。真实 todo：自动测试 1292ms 通过，沙盒 `npm test` 4/4。
- AI 应用新增 `OPENAI_BASE_URL`（DeepSeek/兼容网关）；G1 任务集增加 `ai_agent`（9 个）。真实生成 AI 客服 Agent，以 DeepSeek Key + `https://api.deepseek.com` 调用 `/api/v1/ai/chat` 返回 200 与真实模型回答。边界：仅 OpenAI 兼容接口，未做通用 OpenAPI 第三方接入。
- 全量 Python **1120** 项通过。详见 `docs/memory/2026-12-07_generated_tests_and_ai_agent.md`。

## 2026-12-07 · AI Agent P0（聊天接线 + 后端稳态）
- AI 契约自动注入 `AiChatPanel`：真实调用 `/api/v1/ai/chat`，多轮消息、loading、错误、清空、Enter 发送；不再只是静态视觉节点。
- 后端新增 `OPENAI_TIMEOUT_MS`、3 次 429/5xx 退避重试、`OPENAI_MAX_TOKENS`、`AI_CONTEXT_MAX_CHARS` 上下文裁剪、默认 system prompt；响应带 `usage/latencyMs/contextMessages`。
- 验证：Playwright mock 上游问候/回显/回复/清空/错误全过（0 page error）；真实 DeepSeek 200、服务端 686ms、67 tokens；生成测试 AI 503 用例通过；全量 Python **1122**。仍未做流式、持久化、AI 质量金标与工具调用。详见 `docs/memory/2026-12-07_generated_tests_and_ai_agent.md`。

## 2026-12-07 · AI Agent P1（流式/持久化/工具/评测）
- 新增 `/api/v1/ai/chat/stream` SSE（首 token 810ms、done 带 usage/latency）、`/api/v1/ai/agent` 工具循环（search_conversations/get_current_time，返回 toolCalls）；AiChatPanel 默认流式，可勾选“使用工具”。
- 对话自动落库（核心表 question/answer）+ `GET /api/v1/ai/history` + 面板历史回灌；真实 Agent 能检索到上一轮退货问题。
- `scripts/ai_agent_eval.mjs`：6 条金标用例真实 **6/6 PASS**，P50 913ms / P95 1835ms / 1519 tokens；生成测试含 AI 503/history，BuildVerifier 1691ms 通过；全量 Python 1122。

## 2026-12-07 · 全链路可观测 + 多轮评测
- 生成应用 AI 路由新增 `X-Trace-Id`（响应头/body 回显）、结构化 `ai.request` 日志（latency/token/toolCalls）与 `GET /api/v1/ai/metrics`；面板每次请求带 traceId，失败显示。
- 真实：trace `trc_ai_e2e_1` 回显；metrics 0→57 tokens、p95 888ms；历史回灌修复；`ai_agent_eval` 增多轮记忆，**7/7 PASS**，P50 1013ms / P95 2101ms / 1169 tokens。
- 平台链路 OTel drill 10 span（BFF→Python→sandbox）通过；边界：生成应用是应用内 trace/日志/指标，未接平台 Collector/告警，模型/工具无独立 span。

## 2026-12-07 · 生成应用 OTel 语义 Span
- 生成应用 `server/otel.js`：手动 NodeTracerProvider + OTLP/proto，仅配置 endpoint 时启用；从 `traceparent` 提取父上下文，产出 `ai.chat` / `ai.chat.stream` / `ai.agent` / `ai.tool.*` span（tokens/latency/tool_calls）。
- Collector 修复 chunked OTLP body 读取；真实验证同一 trace `e1b2c3d4…` 收到 ai.chat(42 tokens)、ai.tool.get_current_time、ai.agent(430 tokens/1 tool)。
- 面板每个请求生成 traceId + traceparent 并显示；平台 BFF→Python→sandbox 仍为 10 span。未做平台 Admin 对应用 span 的租户路由/告警，也未统一 UI→BFF→应用单 trace。

## 2026-12-07 · 平台接管生成应用运行态指标
- Collector `/summary` 按 service 与 `tenant.id|app.id` 聚合 spans/errors/errorRate/lastTrace；生成应用上报 `VIBE_TENANT_ID/APP_ID/APP_NAME`。
- BFF `GET /api/v1/admin/otel/apps` 代理 summary；`OtelAppAlertService` 每 60s 对 `APP_ERROR_RATE_HIGH:<appId>` 告警（阈值/样本/间隔可配），复用告警台账/Webhook。真实出现 `tenant_demo|proj_demo` 分组。
- 验证：Python **1123**、BFF **73**。边界：Collector 聚合进程内、重启归零；UI 未展示；UI→BFF→应用仍两条 trace。

## 2026-12-07 · 预览 traceparent 统一链路
- BFF `GET /api/v1/otel/preview-trace` 生成 `preview.open` span 并返回 traceparent；ScaledPreview 把它追加到 iframe URL；AiChatPanel 从 URL 读取并沿用同一 traceId。
- 实测同一 trace `1db594fa…` 同时包含 BFF `preview.open` 与生成应用 `ai.chat`；结合已有 Collector tenant/app 聚合与按应用告警，形成平台→应用→模型/工具的完整可追踪链路。
- 验证：Python 1123、BFF 73、前端 115 + build。

## 2026-12-07 · 平台与产物评估 v4
- CI PASS：Python **1123**、前端 **115 + build**、BFF **73**、Eval gate OK；平台自评 **99.0 A**（production_readiness 90，仅云部署未过）。
- 六目标 v4：G1 86 / G2 85 / G3 88 / G4 89 / G5 95 / G6 94，综合 **90**（v3 89）；G5 关键为 BFF preview.open → 生成应用 ai.chat/ai.agent/ai.tool 同 trace + tenant/app 聚合告警。
- 产物：4 个旧业务应用平均 **73/C**（未重新生成，旧缺陷仍在）；最新 AI Agent **87**（优化 85/评测 78/交互 90/可观测 94），真实 AI 评测 **7/7**、P50 875ms / P95 2578ms / 1297 tokens。
- 外部/剩余：人工接受率、真实 IdP、云部署；完整 9 任务真实回归；企业语料 RAG；Collector 聚合重启归零；旧产物需重生成。详见 `docs/memory/2026-12-07_platform_and_artifact_eval_v4.md`。

## 2026-12-07 · 完整 9 任务真实回归 + 运行态看板
- 全量真实 G1 **9/9 PASS**、自动验收 9/9（含 ai_agent），P50 215.7s / P95 322.1s，Architect ¥0.75265（并行负载下延迟为上界）；产物 `reports/generated/2026-12-07T06-56-29-047-auto/`。
- 新业务产物复验：空 POST 全部 422、status 过滤生效、inventory 生成 products→movements 关联；业务产物重评均值约 **76**（旧 73）；库存空白指标卡/静态低库存与 UI 技术名仍在。
- Collector 启动回放 JSONL，/summary 重启不归零；AdminPage 新增生成应用运行态面板（span/错误率/延迟/最近 trace）。
- 六目标 G1 调整 86→**89**，综合仍 **90**。Python **1124**、前端 115 + build。

## 2026-12-07 · UI 文案确定性中文化
- Visual CodeGen 增加 CamelCase 组件名 humanization（状态筛选 / 任务新增表单 / 发送 / 会话列表），中英混排只替换 ASCII 标识符，未知英文保持原样；输入 placeholder 同步（请输入title→请输入标题）。
- 真实 todo 生成 UI 1/1，截图确认「任务状态统计 / 任务列表表格 / 状态筛选器 / 新建任务表单」；全量 Python **1125**。

## 2026-12-07 · 应用内 RAG / 低库存过滤 / Agent 流式
- 生成应用 `knowledge/**` + `search_knowledge` 工具（bigram 打分 Top-3）；真实回答退货期限 15 天，工具事件 running/done，763 tokens / 2.4s。
- 后端 `?lowStock=1`（stock<=threshold，SQLite/ORM）；低库存/预警页自动给 DataList 加 query；真实两商品仅低库存命中。
- `/api/v1/ai/agent/stream` SSE 工具循环 + token 流，面板“使用工具”切换；生成测试加 agent/stream 503。Python **1126**。

## 2026-12-07 · 日总结与最终评估
- 最终 CI PASS：Python **1126**、前端 **115 + build**、BFF **73**、Eval gate OK；平台自评 **99.0 A**（仅云部署未过）。
- 六目标最终：G1 89 / G2 85 / G3 89 / G4 90 / G5 95 / G6 94，综合 **90**；完整 9 任务真实 9/9，AI Agent 约 **90**（7/7 金标，P50 1217ms/P95 2063ms，1595 tokens）。
- 今日闭环：飞轮 v1.8–v1.11、生成器硬化（过滤/关联/422/契约列名/UI 文案/lowStock）、生成工程自动测试、AI Agent（流式/持久化/工具/RAG）、端到端 OTel + Admin 运行态面板。完整索引与边界见 `docs/memory/2026-12-07_day_summary.md`。

## 2026-12-08 · 飞轮 v1.12（归档回灌指标 / 企业长文档 RAG）
- Admin 看板重启回灌：`AdminMetricsService` 首次快照从 `vibe_run_archive` 回灌终态 Run（实时事件优先），BFF 重启后 `/admin/metrics` 实测 `totalRuns=91 / successRate=0.989`，不再清零；BFF **75** 项通过。
- 企业长文档语料：`knowledge/enterprise_docs` 扩到 5 篇（安全 / 数据治理 / IT 服务 / 财务采购 / 人事，约 48KB）；固定评测集 `config/rag_eval/enterprise_queries.json` 20 条；BM25 **Recall@5 1.0 / MRR 0.975**，基线 `reports/rag/enterprise-baseline.json`；`EnterpriseCorpusRAGTest` 守住 ≥0.9 / ≥0.85。
- 迭代 `iter_7aea1511776d` **PROMOTED**（3 任务）；G1 差距以 12-07 完整 9/9 真实回归入账。详见 `docs/memory/2026-12-08_flywheel_v1_12.md`。

## 2026-12-08 · 飞轮 v1.13（计划持久化 / 动态拆解 / 记忆台账）
- 普通计划持久化：`ai_core/planning/store.py` + `POST/GET /internal/planning/generic`、`POST /generic/{id}/status`；按租户 `data/plans` 原子写，真实跨进程读回 `RUNNING rev2`。
- 动态拆解：`planning/dynamic.py` 模型出步骤 + `validate_generic_plan` 校验；非法输出重试一次后回退模板并标注 `template_fallback`；真实 DeepSeek 订单拆分 **7 步依赖链**。
- 画像/摘要变更：`write_user_profile` / `write_global_summary` 写 `DECISION_MEMORY_DOCUMENT`（前后 hash/长度，不存正文）；真实 3 条记录 `verify=true`。
- 迭代 `iter_71530da13be0` **PROMOTED**；定向 40 + 8 项通过。详见 `docs/memory/2026-12-08_flywheel_v1_13.md`。

## 2026-12-08 · 全量验证与六目标复评 v5
- 全量 CI：Python **1136**、前端 **115 + build**、BFF **75**、Eval gate OK；平台自评 **99.0 A**（仅云部署未过）。规划器 **12/12**。
- 六目标 v5：G1 89 / G2 88 / G3 92 / G4 92 / G5 95 / G6 94，综合 **90 → 92**（等权 91.7）。
- 已提交 `6d5a242`（飞轮 v1.12/v1.13 全部改动）。剩余：云部署/真实 IdP/人工接受率、Collector 长期后端、长时接管与 HITL 时间线。详见 `docs/memory/2026-12-08_six_goals_review_v5.md`。

## 2026-12-08 · 契约修复提速 + 局域网冻结修复
- 契约修复改为局部补丁：只回传变化字段、省略 visualDocument、markdown 截断仅参考；缺失 implementation_path 按路由确定性补齐。真实 CRM 契约修复 **111.4s→28.3s**（输出 11,782→997 字符）。日志 `contract repair completed ... duration_ms`。
- contentHash 增加纯 JS SHA-256 回退：HTTP 局域网下 `crypto.subtle` 不可用时仍能冻结进入业务审查。前端 **117** 项 + build、Architect **66** 项通过；python-ai 已重建。详见 `docs/memory/2026-12-08_contract_repair_and_insecure_crypto.md`。

## 2026-12-08 · Agent Token 消耗看板
- `GET /admin/metrics` 新增 `agentUsage[]`：Run 级按 agentId 聚合（含归档回灌），节点级按事件 node 聚合（本次进程）；Admin 新增「Agent Token 消耗」面板（输入/输出/合计/成本/占比）。
- 修复 Fullstack 用量漏计：`fullstack.completed` 使用 `tokenUsage` camelCase，BFF 现兼容读取。BFF **77**、前端 **117 + build** 通过。详见 `docs/memory/2026-12-08_agent_token_usage.md`。

## 2026-12-08 · 重启后确认契约修复
- 现象：冻结视觉后点“确认契约”无反应；BFF/Python 对同一 Run 连续 404（AI Core 重建丢失活动 Run）。
- 后端：`decide_contract` 在无活动 Run 且 CONFIRM 时从 Redis 快照恢复并落定契约（补发 `architect.contract.confirmed`、回写快照、写 HITL 台账）；REVISE/CANCEL 仍按过期处理。旧 Run `arc_gyzqzsgfrc` 已确认成功。
- 前端：确认遇 404 收敛为 `FAILED/RUN_EXPIRED` 并提示重新发起，不再静默。
- Architect 回归 **68**、前端 **117 + build** 通过。详见 `docs/memory/2026-12-08_contract_confirm_after_restart.md`。

## 2026-12-08 · 默认 flash / 按需 v4
- `.env`、compose 默认统一 `deepseek-flash`（fast/strong 均 flash）；新增 `MODEL_V4_NAME=deepseek-v4-pro`。
- 新增运行期覆盖 `ai_core/adapters/model/override.py` + `/api/v1/internal/models/override`（GET/POST/DELETE，TTL 默认 2h）；`ModelRouter` 优先使用覆盖。
- 用户输入含“使用 v4 / 用 v4 / v4-pro”自动切 v4，“换回 flash”清除；Architect 启动、澄清回答、契约意见均检测。重启自动回到 flash。测试 3 项通过。详见 `docs/memory/2026-12-08_model_flash_default_v4_on_demand.md`。
