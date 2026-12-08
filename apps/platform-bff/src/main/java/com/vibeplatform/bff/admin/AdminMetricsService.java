package com.vibeplatform.bff.admin;

import com.fasterxml.jackson.databind.JsonNode;
import com.vibeplatform.bff.archive.ArchiveDtos.ArchivedRun;
import com.vibeplatform.bff.archive.RunArchiveService;
import com.vibeplatform.bff.run.RunSandboxRegistry;
import java.time.Duration;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneId;
import java.time.format.DateTimeParseException;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import com.vibeplatform.bff.admin.AdminMetricsDtos.UsageSummary;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import com.vibeplatform.bff.admin.AdminMetricsDtos.AgentShare;
import com.vibeplatform.bff.admin.AdminMetricsDtos.AgentUsage;
import com.vibeplatform.bff.admin.AdminMetricsDtos.MetricsData;
import com.vibeplatform.bff.admin.AdminMetricsDtos.Overview;
import com.vibeplatform.bff.admin.AdminMetricsDtos.RecentRun;

/**
 * 管理中台指标聚合（进程内 + 归档回灌）。
 *
 * <p>实时数据仍由 SSE 透传层与 Supervisor 派发层写入内存表：容量固定，
 * 超出后优先淘汰已结束的旧记录，避免长跑实例内存无限增长。进程启动后
 * 首次读取快照时会从 Run 归档回灌历史记录，因此重启不会把看板清零；
 * 同一 Run 同时存在实时事件与归档时，以实时数据为准。</p>
 */
@Service
public class AdminMetricsService {

    private static final Logger log = LoggerFactory.getLogger(AdminMetricsService.class);

    /** 内置 Agent ID：与 ai_core 各模块的 manifest.json 保持一致。 */
    public static final String UI_AGENT_ID = "ui_graph";
    public static final String ARCHITECT_AGENT_ID = "architect_graph";
    public static final String FULLSTACK_AGENT_ID = "fullstack_graph";

    /** 内存中最多保留的 Run 数；看板只展示最近 10 条，其余用于聚合。 */
    private static final int MAX_RUNS = 5_000;

    private static final int RECENT_LIMIT = 10;

    private static final Map<String, String> BUILTIN_AGENT_NAMES = Map.of(
            UI_AGENT_ID, "局部 UI 工程师",
            ARCHITECT_AGENT_ID, "全局架构师",
            FULLSTACK_AGENT_ID, "全栈生成工程师",
            "backend_coder", "后端工程师（预留）",
            "script_agent", "脚本工程师（预留）"
    );

    private final RunSandboxRegistry sandboxRegistry;

    /** 数据库归档；单测可只传 1 个参数，写库被跳过。 */
    private final RunArchiveService archiveService;

    /** 插入顺序 = 首次观测顺序；淘汰时从最早记录开始。 */
    private final Map<String, MutableRun> runs = new LinkedHashMap<>();

    private final Map<String, String> agentNames =
            new HashMap<>(BUILTIN_AGENT_NAMES);

    /** 节点级 usage：Architect / Fullstack 事件带 node，进程内累计。 */
    private final Map<String, NodeUsage> nodeUsage = new LinkedHashMap<>();

    /** 已知节点的中文展示名；未知节点直接显示原始 node 名。 */
    private static final Map<String, String> NODE_NAMES = Map.ofEntries(
            Map.entry("DBACoder", "数据库工程师"),
            Map.entry("BackendCoder", "后端工程师"),
            Map.entry("FrontendCoder", "前端工程师"),
            Map.entry("BuildVerifier", "构建验证"),
            Map.entry("Applier", "代码应用器"),
            Map.entry("ConsistencyVerifier", "一致性校验"),
            Map.entry("draft_contract", "契约起草"),
            Map.entry("revise_contract", "契约修复"),
            Map.entry("architect_analyze", "架构分析"),
            Map.entry("summarize_history", "对话压缩"),
            Map.entry("retrieve_knowledge", "知识检索"),
            Map.entry("ingest_context", "源码读取"),
            Map.entry("contract_ready", "契约确认"),
            Map.entry("binding", "后端绑定")
    );

    private Instant lastEventAt;

    private boolean demo;

    /** 归档回灌只尝试一次，避免每个快照都查询数据库。 */
    private boolean archiveRestored;

    public AdminMetricsService(RunSandboxRegistry sandboxRegistry) {
        this(sandboxRegistry, null);
    }

    @Autowired
    public AdminMetricsService(
            RunSandboxRegistry sandboxRegistry,
            RunArchiveService archiveService
    ) {
        this.sandboxRegistry = sandboxRegistry;
        this.archiveService = archiveService;
    }

    // --------------------------------------------------------
    // 写入入口
    // --------------------------------------------------------

    /**
     * 处理一条 SSE RunEvent。
     *
     * @param runId          Run ID（事件 envelope 中的 runId）
     * @param type           事件类型，例如 run.succeeded
     * @param ts             事件时间戳；为空时使用当前时间
     * @param payload        事件 payload，用于提取 sandboxId
     * @param defaultAgentId 当前事件流所属 Agent；Supervisor 派发信息缺失时的兜底
     */
    public synchronized void observeEvent(
            String runId,
            String type,
            Instant ts,
            JsonNode payload,
            String defaultAgentId
    ) {
        if (isBlank(runId) || isBlank(type)) {
            return;
        }
        Instant eventAt = ts == null ? Instant.now() : ts;
        MutableRun run = touch(runId, defaultAgentId, eventAt);
        run.eventCount++;

        if (payload != null) {
            JsonNode sandboxNode = payload.get("sandboxId");
            if (sandboxNode != null && sandboxNode.isTextual()
                    && !sandboxNode.asText().isBlank()) {
                run.sandboxId = sandboxNode.asText();
            }
            accumulateUsage(run, type, eventAt, payload);
        }

        lastEventAt = later(lastEventAt, eventAt);

        String status = statusFor(type);
        if (status == null || run.terminal) {
            // 未知事件忽略；终态之后的重放 / 重复事件不再改写结果。
            return;
        }
        run.status = status;
        if (isTerminal(status)) {
            run.terminal = true;
            run.finishedAt = eventAt;
            run.durationMs = durationMillis(run.startedAt, run.finishedAt);
            archiveRun(run);
        }
    }

    /**
     * Supervisor dispatch / gate release 返回后登记子 Run 的真实 Agent。
     *
     * <p>dispatch 先于子图 SSE 启动，因此这里写入的归属优先于事件流兜底值。</p>
     */
    public synchronized void registerDispatches(JsonNode dispatchBody) {
        if (dispatchBody == null) {
            return;
        }
        JsonNode dispatches = dispatchBody.path("dispatches");
        if (!dispatches.isArray()) {
            return;
        }
        for (JsonNode dispatch : dispatches) {
            String runId = text(dispatch, "runId");
            String agentId = text(dispatch, "agentId");
            if (isBlank(runId) || isBlank(agentId)) {
                continue;
            }
            attributeRun(runId, agentId, Instant.now());
        }
    }

    /**
     * 从 {@code /supervisor/agents} 响应缓存自定义 Agent 的展示名。
     */
    public synchronized void registerAgentNames(JsonNode agentsBody) {
        if (agentsBody == null) {
            return;
        }
        JsonNode agents = agentsBody.path("agents");
        if (!agents.isArray()) {
            return;
        }
        for (JsonNode agent : agents) {
            String agentId = text(agent, "agentId");
            String displayName = text(agent, "displayName");
            if (!isBlank(agentId) && !isBlank(displayName)) {
                agentNames.put(agentId, displayName);
            }
        }
    }

    /**
     * 兼容 M1 同步 Run 路径：没有 SSE 时由 RunService 直接登记开始与终态。
     */
    public synchronized void recordSynchronousRun(
            String runId,
            String agentId,
            Instant startedAt,
            String status,
            String sandboxId
    ) {
        if (isBlank(runId) || isBlank(status)) {
            return;
        }
        Instant effectiveStart = startedAt == null ? Instant.now() : startedAt;
        attributeRun(runId, agentId, effectiveStart);
        MutableRun run = runs.get(runId);
        if (run == null) {
            return;
        }
        if (!isBlank(sandboxId)) {
            run.sandboxId = sandboxId;
        }
        Instant now = Instant.now();
        lastEventAt = later(lastEventAt, now);
        run.eventCount++;
        run.status = status.toUpperCase(Locale.ROOT);
        if (isTerminal(run.status)) {
            run.terminal = true;
            run.finishedAt = now;
            run.durationMs = durationMillis(run.startedAt, run.finishedAt);
            archiveRun(run);
        }
    }

    /**
     * 终态 Run 落库；失败只告警，不影响 SSE 与看板实时数据。
     */
    private void archiveRun(MutableRun run) {
        if (archiveService == null) {
            return;
        }
        try {
            archiveService.archiveRun(new RunArchiveService.RunSnapshot(
                    run.runId,
                    run.agentId,
                    run.agentName,
                    run.status,
                    run.sandboxId,
                    run.startedAt,
                    run.finishedAt,
                    run.durationMs,
                    run.inputTokens,
                    run.outputTokens,
                    run.cachedInputTokens,
                    run.calls,
                    run.cost,
                    run.currency,
                    run.eventCount
            ));
        } catch (RuntimeException ex) {
            log.warn("Run 归档失败 runId={} error={}", run.runId, ex.getMessage());
        }
    }

    /**
     * 从 Run 归档回灌历史指标。
     *
     * <p>重启后内存表为空，但归档里仍有终态 Run；回灌保证看板的
     * 成功率、耗时、token 与成本不会因进程重启而清零。内存中已存在的
     * Run 不覆盖，避免用归档的旧快照覆盖正在进行的实时事件。</p>
     */
    private void restoreArchiveIfNeeded() {
        if (archiveRestored || archiveService == null) {
            return;
        }
        archiveRestored = true;
        try {
            List<ArchivedRun> archived = archiveService.listRuns(MAX_RUNS);
            if (archived == null || archived.isEmpty()) {
                return;
            }
            List<ArchivedRun> ordered = new ArrayList<>(archived);
            // 仓储按结束时间倒序返回；正序插入可让淘汰顺序仍为“最旧优先”。
            Collections.reverse(ordered);
            int restored = 0;
            for (ArchivedRun item : ordered) {
                if (item == null || isBlank(item.runId())
                        || runs.containsKey(item.runId())) {
                    continue;
                }
                MutableRun run = new MutableRun(
                        item.runId(),
                        item.agentId(),
                        isBlank(item.agentName())
                                ? agentName(item.agentId())
                                : item.agentName(),
                        parseInstant(item.startedAt())
                );
                run.status = isBlank(item.status()) ? "RUNNING" : item.status();
                run.sandboxId = item.sandboxId();
                run.finishedAt = parseInstant(item.finishedAt());
                run.durationMs = item.durationMs();
                run.inputTokens = Math.max(0, item.inputTokens());
                run.outputTokens = Math.max(0, item.outputTokens());
                run.cachedInputTokens = Math.max(0, item.cachedInputTokens());
                run.calls = Math.max(0, item.calls());
                run.cost = Math.max(0.0, item.cost());
                if (!isBlank(item.currency())) {
                    run.currency = item.currency();
                }
                run.eventCount = Math.max(0, item.eventCount());
                run.terminal = isTerminal(run.status);
                runs.put(run.runId, run);
                restored++;
            }
            evictIfNeeded();
            if (restored > 0) {
                log.info("admin metrics restored {} runs from archive", restored);
            }
        } catch (RuntimeException ex) {
            log.warn("从归档回灌看板指标失败: {}", ex.getMessage());
        }
    }

    /**
     * 预置一套演示数据，仅在显式开启 {@code ADMIN_METRICS_DEMO_SEED=true}
     * 且内存中还没有真实 Run 时生效。响应中的 {@code demo=true} 会明确
     * 告知前端“这不是生产指标”，避免把样例数据误读为线上数据。
     */
    public synchronized boolean seedDemoData() {
        // 归档里已有真实历史时，演示数据会污染看板，先回灌再判断。
        restoreArchiveIfNeeded();
        if (!runs.isEmpty()) {
            log.info("skip admin demo seed: {} real runs already recorded", runs.size());
            return false;
        }
        Instant now = Instant.now();
        ZoneId zone = ZoneId.systemDefault();
        Instant startOfDay = now.atZone(zone).toLocalDate()
                .atStartOfDay(zone)
                .toInstant();
        // 演示数据必须落在“今天”，否则今日累计 Run 会受执行时间影响。
        long maxOffsetSeconds = Math.max(
                1,
                Duration.between(startOfDay, now).getSeconds() - 5
        );
        List<DemoSpec> specs = List.of(
                // 3 个进行中的 Run，对应 3 个活跃沙盒。
                new DemoSpec("run_demo_ui_01", UI_AGENT_ID, "RUNNING", 95, 0, "sandbox_demo_ui_01"),
                new DemoSpec("run_demo_ui_02", UI_AGENT_ID, "RUNNING", 45, 0, "sandbox_demo_ui_02"),
                new DemoSpec("run_demo_arch_01", ARCHITECT_AGENT_ID, "RUNNING", 240, 0, "sandbox_demo_arch_01"),

                // UI Graph 最近成功 / 失败记录。
                new DemoSpec("run_demo_ui_03", UI_AGENT_ID, "SUCCEEDED", 9 * 60, 18_200, null),
                new DemoSpec("run_demo_ui_04", UI_AGENT_ID, "SUCCEEDED", 14 * 60, 12_400, null),
                new DemoSpec("run_demo_ui_05", UI_AGENT_ID, "SUCCEEDED", 22 * 60, 27_800, null),
                new DemoSpec("run_demo_ui_06", UI_AGENT_ID, "SUCCEEDED", 31 * 60, 9_600, null),
                new DemoSpec("run_demo_ui_07", UI_AGENT_ID, "SUCCEEDED", 47 * 60, 21_300, null),
                new DemoSpec("run_demo_ui_08", UI_AGENT_ID, "SUCCEEDED", 63 * 60, 15_800, null),
                new DemoSpec("run_demo_ui_09", UI_AGENT_ID, "FAILED", 88 * 60, 33_400, null),
                new DemoSpec("run_demo_ui_10", UI_AGENT_ID, "SUCCEEDED", 120 * 60, 11_900, null),
                new DemoSpec("run_demo_ui_11", UI_AGENT_ID, "SUCCEEDED", 150 * 60, 24_600, null),
                new DemoSpec("run_demo_ui_12", UI_AGENT_ID, "SUCCEEDED", 190 * 60, 17_200, null),

                // Architect 全栈设计记录，耗时长于局部 UI 修改。
                new DemoSpec("run_demo_arch_02", ARCHITECT_AGENT_ID, "SUCCEEDED", 12 * 60, 41_200, null),
                new DemoSpec("run_demo_arch_03", ARCHITECT_AGENT_ID, "SUCCEEDED", 26 * 60, 36_800, null),
                new DemoSpec("run_demo_arch_04", ARCHITECT_AGENT_ID, "SUCCEEDED", 55 * 60, 28_900, null),
                new DemoSpec("run_demo_arch_05", ARCHITECT_AGENT_ID, "SUCCEEDED", 95 * 60, 44_100, null),
                new DemoSpec("run_demo_arch_06", ARCHITECT_AGENT_ID, "SUCCEEDED", 160 * 60, 31_700, null)
        );

        for (DemoSpec spec : specs) {
            long offsetSeconds = Math.min(spec.startedSecondsAgo(), maxOffsetSeconds);
            Instant startedAt = now.minusSeconds(offsetSeconds);
            MutableRun run = new MutableRun(spec.runId(), spec.agentId(),
                    agentName(spec.agentId()), startedAt);
            run.status = spec.status();
            run.sandboxId = spec.sandboxId();
            if (isTerminal(spec.status())) {
                run.terminal = true;
                Instant finishedAt = startedAt.plusMillis(spec.durationMs());
                // 刚过零点时所有样例会被压缩到最近几秒，结束时间不能晚于 now。
                run.finishedAt = finishedAt.isAfter(now) ? now : finishedAt;
                run.durationMs = durationMillis(startedAt, run.finishedAt);
                // 演示 token / 成本：架构师链路显著高于局部 UI 修改。
                boolean architect = ARCHITECT_AGENT_ID.equals(spec.agentId());
                run.inputTokens = architect ? 12_400 : 3_200;
                run.outputTokens = architect ? 4_100 : 1_100;
                run.calls = architect ? 9 : 3;
                run.cost = architect ? 0.135 : 0.032;
            } else if (!isBlank(spec.sandboxId())) {
                // 让“活跃沙盒”卡片与进行中的 Run 对得上。
                sandboxRegistry.record(spec.runId(), spec.sandboxId());
            }
            runs.put(spec.runId(), run);
        }
        demo = true;
        lastEventAt = now;
        log.info("admin demo metrics seeded: {} runs", specs.size());
        return true;
    }

    /**
     * 从事件 payload 累计 token / 成本。
     *
     * <p>Architect 按节点下发增量 usage，UI Run 在终态下发汇总 usage。
     * 断线重放会重复投递同一事件，因此用
     * {@code type + node + ts + tokens + cost + calls} 指纹去重。</p>
     */
    private void accumulateUsage(
            MutableRun run,
            String type,
            Instant eventAt,
            JsonNode payload
    ) {
        JsonNode usage = payload.get("usage");
        if (usage == null || !usage.isObject()) {
            // Fullstack 的 fullstack.completed 使用 camelCase tokenUsage。
            usage = payload.get("tokenUsage");
        }
        if (usage == null || !usage.isObject()) {
            return;
        }
        long input = Math.max(0, usage.path("inputTokens").asLong(0));
        long output = Math.max(0, usage.path("outputTokens").asLong(0));
        long cached = Math.max(0, usage.path("cachedInputTokens").asLong(0));
        long calls = Math.max(0, usage.path("calls").asLong(0));
        double cost = Math.max(0.0, usage.path("cost").asDouble(0.0));
        if (input == 0 && output == 0 && calls == 0 && cost == 0.0) {
            return;
        }
        String node = payload.path("node").asText("");
        String fingerprint = type + "|" + node + "|" + eventAt
                + "|" + input + "|" + output + "|" + calls + "|" + cost;
        if (!run.usageKeys.add(fingerprint)) {
            return;
        }
        run.inputTokens += input;
        run.outputTokens += output;
        run.cachedInputTokens += cached;
        run.calls += calls;
        run.cost += cost;
        String currency = usage.path("currency").asText("");
        if (!currency.isBlank()) {
            run.currency = currency;
        }
        // 节点级归因：Architect 的 node.finished 与 Fullstack 的 Coder /
        // 校验事件都带 node；UI Run 的汇总 usage 没有 node，只计入 Run 级。
        if (!node.isBlank()) {
            String label = text(payload, "label");
            NodeUsage item = nodeUsage.computeIfAbsent(
                    node,
                    key -> new NodeUsage(nodeDisplayName(key))
            );
            if (!isBlank(label)) {
                item.displayName = label;
            }
            item.add(input, output, cached, calls, cost, currency);
        }
    }

    private String nodeDisplayName(String node) {
        return NODE_NAMES.getOrDefault(node, node);
    }

    // --------------------------------------------------------
    // 快照
    // --------------------------------------------------------

    public synchronized MetricsData snapshot() {
        restoreArchiveIfNeeded();
        Instant now = Instant.now();
        ZoneId zone = ZoneId.systemDefault();
        LocalDate today = now.atZone(zone).toLocalDate();

        long totalRunsToday = 0;
        long succeeded = 0;
        long failed = 0;
        long durationSum = 0;
        long durationCount = 0;
        for (MutableRun run : runs.values()) {
            if (run.startedAt != null
                    && run.startedAt.atZone(zone).toLocalDate().equals(today)) {
                totalRunsToday++;
            }
            if (!run.terminal) {
                continue;
            }
            if ("SUCCEEDED".equals(run.status)) {
                succeeded++;
            } else if ("FAILED".equals(run.status)) {
                failed++;
            }
            // p50/p95/平均耗时口径：只统计成功与失败，排除用户取消 / 拒绝。
            if (("SUCCEEDED".equals(run.status) || "FAILED".equals(run.status))
                    && run.durationMs >= 0) {
                durationSum += run.durationMs;
                durationCount++;
            }
        }

        long sampleSize = succeeded + failed;
        Overview overview = new Overview(
                sandboxRegistry.activeCount(),
                totalRunsToday,
                runs.size(),
                ratio(succeeded, sampleSize),
                sampleSize,
                durationCount == 0 ? 0 : durationSum / durationCount
        );

        long inputTokens = 0;
        long outputTokens = 0;
        long cachedInputTokens = 0;
        long calls = 0;
        double cost = 0.0;
        long runsWithUsage = 0;
        String currency = "CNY";
        for (MutableRun run : runs.values()) {
            if (run.calls <= 0 && run.inputTokens <= 0 && run.outputTokens <= 0) {
                continue;
            }
            runsWithUsage++;
            inputTokens += run.inputTokens;
            outputTokens += run.outputTokens;
            cachedInputTokens += run.cachedInputTokens;
            calls += run.calls;
            cost += run.cost;
            if (!isBlank(run.currency)) {
                currency = run.currency;
            }
        }
        UsageSummary usage = new UsageSummary(
                inputTokens,
                outputTokens,
                cachedInputTokens,
                inputTokens + outputTokens,
                calls,
                roundCost(cost),
                currency,
                runsWithUsage,
                runsWithUsage == 0 ? 0.0 : roundCost(cost / runsWithUsage)
        );

        return new MetricsData(
                now,
                freshnessSeconds(now),
                demo,
                zone.getId(),
                overview,
                agentDistribution(),
                recentRuns(now),
                usage,
                agentUsage()
        );
    }

    /**
     * Run 级 Agent 消耗包含归档回灌，重启后仍完整；节点级消耗来自当前
     * 进程观测到的事件，用于区分架构师、Coder 与构建验证等内部节点。
     */
    private List<AgentUsage> agentUsage() {
        List<AgentUsage> rows = new ArrayList<>();
        Map<String, RunUsage> runRows = new LinkedHashMap<>();
        for (MutableRun run : runs.values()) {
            String agentId = isBlank(run.agentId) ? "unknown" : run.agentId;
            RunUsage item = runRows.computeIfAbsent(
                    agentId,
                    key -> new RunUsage(agentName(key))
            );
            item.runs++;
            item.inputTokens += run.inputTokens;
            item.outputTokens += run.outputTokens;
            item.calls += run.calls;
            item.cost += run.cost;
            if (!isBlank(run.currency)) {
                item.currency = run.currency;
            }
        }
        runRows.forEach((agentId, item) -> rows.add(new AgentUsage(
                agentId,
                item.displayName,
                "run",
                item.inputTokens,
                item.outputTokens,
                item.inputTokens + item.outputTokens,
                item.calls,
                roundCost(item.cost),
                item.currency,
                item.runs
        )));
        nodeUsage.forEach((node, item) -> rows.add(new AgentUsage(
                node,
                item.displayName,
                "node",
                item.inputTokens,
                item.outputTokens,
                item.inputTokens + item.outputTokens,
                item.calls,
                roundCost(item.cost),
                item.currency,
                0
        )));
        rows.sort(Comparator.comparingLong(AgentUsage::totalTokens)
                .reversed()
                .thenComparing(AgentUsage::scope)
                .thenComparing(AgentUsage::agentId));
        return rows;
    }

    private List<AgentShare> agentDistribution() {
        Map<String, Long> counts = new HashMap<>();
        Map<String, String> names = new HashMap<>();
        for (MutableRun run : runs.values()) {
            String agentId = isBlank(run.agentId) ? "unknown" : run.agentId;
            counts.merge(agentId, 1L, Long::sum);
            names.putIfAbsent(agentId, isBlank(run.agentName) ? agentId : run.agentName);
        }
        long total = runs.size();
        List<AgentShare> result = new ArrayList<>(counts.size());
        counts.forEach((agentId, count) -> result.add(new AgentShare(
                agentId,
                names.getOrDefault(agentId, agentId),
                count,
                ratio(count, total)
        )));
        result.sort(Comparator.comparingLong(AgentShare::runs)
                .reversed()
                .thenComparing(AgentShare::agentId));
        return result;
    }

    private List<RecentRun> recentRuns(Instant now) {
        List<MutableRun> ordered = new ArrayList<>(runs.values());
        ordered.sort(Comparator.comparing(
                (MutableRun run) -> run.startedAt == null ? Instant.EPOCH : run.startedAt
        ).reversed());

        List<RecentRun> result = new ArrayList<>(Math.min(RECENT_LIMIT, ordered.size()));
        for (MutableRun run : ordered) {
            if (result.size() >= RECENT_LIMIT) {
                break;
            }
            long duration = run.terminal
                    ? run.durationMs
                    : (run.startedAt == null
                            ? 0
                            : Math.max(0, Duration.between(run.startedAt, now).toMillis()));
            result.add(new RecentRun(
                    run.runId,
                    run.agentId,
                    run.agentName,
                    run.status,
                    duration,
                    run.startedAt,
                    run.finishedAt,
                    run.sandboxId
            ));
        }
        return result;
    }

    private long freshnessSeconds(Instant now) {
        if (lastEventAt == null) {
            return 0;
        }
        return Math.max(0, Duration.between(lastEventAt, now).getSeconds());
    }

    // --------------------------------------------------------
    // 内部工具
    // --------------------------------------------------------

    private void attributeRun(String runId, String agentId, Instant at) {
        Instant effectiveAt = at == null ? Instant.now() : at;
        MutableRun run = runs.get(runId);
        if (run == null) {
            runs.put(runId, new MutableRun(
                    runId,
                    agentId,
                    agentName(agentId),
                    effectiveAt
            ));
            evictIfNeeded();
            lastEventAt = later(lastEventAt, effectiveAt);
            return;
        }
        // dispatch 是权威归属，允许覆盖事件流按端点推断的兜底值。
        if (!isBlank(agentId)) {
            run.agentId = agentId;
            run.agentName = agentName(agentId);
        }
        if (run.startedAt == null || effectiveAt.isBefore(run.startedAt)) {
            run.startedAt = effectiveAt;
            if (run.terminal && run.finishedAt != null) {
                run.durationMs = durationMillis(run.startedAt, run.finishedAt);
            }
        }
    }

    private MutableRun touch(String runId, String defaultAgentId, Instant eventAt) {
        MutableRun run = runs.get(runId);
        if (run == null) {
            run = new MutableRun(
                    runId,
                    defaultAgentId,
                    agentName(defaultAgentId),
                    eventAt
            );
            runs.put(runId, run);
            evictIfNeeded();
            return run;
        }
        if (isBlank(run.agentId) && !isBlank(defaultAgentId)) {
            run.agentId = defaultAgentId;
            run.agentName = agentName(defaultAgentId);
        }
        if (run.startedAt == null || eventAt.isBefore(run.startedAt)) {
            run.startedAt = eventAt;
            if (run.terminal && run.finishedAt != null) {
                run.durationMs = durationMillis(run.startedAt, run.finishedAt);
            }
        }
        return run;
    }

    /**
     * 超出容量时优先淘汰最早的已结束 Run；全部为进行中则暂不淘汰，
     * 避免把看板正在统计的活跃任务删掉。
     */
    private void evictIfNeeded() {
        if (runs.size() <= MAX_RUNS) {
            return;
        }
        Iterator<Map.Entry<String, MutableRun>> iterator = runs.entrySet().iterator();
        while (runs.size() > MAX_RUNS && iterator.hasNext()) {
            Map.Entry<String, MutableRun> entry = iterator.next();
            if (entry.getValue().terminal) {
                iterator.remove();
            }
        }
    }

    private String agentName(String agentId) {
        if (isBlank(agentId)) {
            return "未知 Agent";
        }
        return agentNames.getOrDefault(agentId, agentId);
    }

    private static String statusFor(String type) {
        return switch (type) {
            case "run.started", "architect.started", "fullstack.started" -> "RUNNING";
            case "run.succeeded", "architect.contract.confirmed", "fullstack.completed" ->
                    "SUCCEEDED";
            case "run.failed", "architect.failed", "fullstack.failed" -> "FAILED";
            case "run.cancelled", "architect.cancelled" -> "CANCELLED";
            case "run.rejected" -> "REJECTED";
            case "approval.required" -> "AWAITING_APPROVAL";
            case "clarification.required", "architect.clarification.required" ->
                    "AWAITING_CLARIFICATION";
            case "architect.contract.ready" -> "AWAITING_CONTRACT";
            default -> null;
        };
    }

    private static boolean isTerminal(String status) {
        return Objects.equals(status, "SUCCEEDED")
                || Objects.equals(status, "FAILED")
                || Objects.equals(status, "CANCELLED")
                || Objects.equals(status, "REJECTED");
    }

    private static long durationMillis(Instant startedAt, Instant finishedAt) {
        if (startedAt == null || finishedAt == null) {
            return 0;
        }
        return Math.max(0, Duration.between(startedAt, finishedAt).toMillis());
    }

    private static double ratio(long numerator, long denominator) {
        if (denominator <= 0) {
            return 0.0;
        }
        return Math.round((double) numerator / denominator * 10_000d) / 10_000d;
    }

    private static double roundCost(double value) {
        return Math.round(value * 1_000_000d) / 1_000_000d;
    }

    private static Instant parseInstant(String value) {
        if (isBlank(value)) {
            return null;
        }
        try {
            return Instant.parse(value);
        } catch (DateTimeParseException ex) {
            return null;
        }
    }

    private static Instant later(Instant current, Instant candidate) {
        if (candidate == null) {
            return current;
        }
        return current == null || candidate.isAfter(current) ? candidate : current;
    }

    private static String text(JsonNode node, String field) {
        JsonNode value = node.get(field);
        return value != null && value.isTextual() ? value.asText() : null;
    }

    private static boolean isBlank(String value) {
        return value == null || value.isBlank();
    }

    private record DemoSpec(
            String runId,
            String agentId,
            String status,
            long startedSecondsAgo,
            long durationMs,
            String sandboxId
    ) {
    }

    /** Run 级 Agent 聚合；计入归档回灌的历史 Run。 */
    private static final class RunUsage {

        private final String displayName;
        private long inputTokens;
        private long outputTokens;
        private long calls;
        private double cost;
        private String currency = "CNY";
        private long runs;

        private RunUsage(String displayName) {
            this.displayName = displayName;
        }
    }

    /** 节点级 usage；只统计当前进程收到的事件。 */
    private static final class NodeUsage {

        private String displayName;
        private long inputTokens;
        private long outputTokens;
        private long cachedInputTokens;
        private long calls;
        private double cost;
        private String currency = "CNY";

        private NodeUsage(String displayName) {
            this.displayName = displayName;
        }

        private void add(
                long input,
                long output,
                long cached,
                long callCount,
                double amount,
                String currencyCode
        ) {
            inputTokens += input;
            outputTokens += output;
            cachedInputTokens += cached;
            calls += callCount;
            cost += amount;
            if (!isBlank(currencyCode)) {
                currency = currencyCode;
            }
        }
    }

    /** 可变聚合记录；只在 {@link AdminMetricsService} 的同步块内访问。 */
    private static final class MutableRun {

        private final String runId;
        private String agentId;
        private String agentName;
        private String status = "RUNNING";
        private String sandboxId;
        private Instant startedAt;
        private Instant finishedAt;
        private long durationMs = -1;
        private boolean terminal;
        private long inputTokens;
        private long outputTokens;
        private long cachedInputTokens;
        private long calls;
        private double cost;
        private String currency = "CNY";
        private int eventCount;
        private final Set<String> usageKeys = new HashSet<>();

        private MutableRun(
                String runId,
                String agentId,
                String agentName,
                Instant startedAt
        ) {
            this.runId = runId;
            this.agentId = agentId;
            this.agentName = agentName;
            this.startedAt = startedAt;
        }
    }
}
