package com.vibeplatform.bff.admin;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.vibeplatform.bff.archive.ArchiveDtos.ArchivedRun;
import com.vibeplatform.bff.archive.RunArchiveService;
import com.vibeplatform.bff.run.RunSandboxRegistry;
import java.time.Instant;
import java.util.List;
import org.junit.jupiter.api.Test;

class AdminMetricsArchiveTest {

    @Test
    void terminalRunIsArchivedWithUsageAndEventCount() {
        CapturingArchive archive = new CapturingArchive();
        AdminMetricsService service = new AdminMetricsService(
                new RunSandboxRegistry(), archive);
        ObjectMapper mapper = new ObjectMapper();
        Instant start = Instant.parse("2026-12-05T00:00:00Z");

        service.observeEvent(
                "run_1", "run.started", start,
                mapper.createObjectNode(), AdminMetricsService.UI_AGENT_ID);
        ObjectNode done = mapper.createObjectNode();
        ObjectNode usage = done.putObject("usage");
        usage.put("inputTokens", 100);
        usage.put("outputTokens", 40);
        usage.put("calls", 2);
        usage.put("cost", 0.012);
        usage.put("currency", "CNY");
        service.observeEvent(
                "run_1", "run.succeeded", start.plusSeconds(30),
                done, AdminMetricsService.UI_AGENT_ID);

        assertNotNull(archive.snapshot);
        assertEquals("run_1", archive.snapshot.runId());
        assertEquals("SUCCEEDED", archive.snapshot.status());
        assertEquals(100, archive.snapshot.inputTokens());
        assertEquals(40, archive.snapshot.outputTokens());
        assertEquals(2, archive.snapshot.calls());
        assertEquals(0.012, archive.snapshot.cost());
        assertEquals(2, archive.snapshot.eventCount());
        assertEquals(30_000, archive.snapshot.durationMs());
    }

    @Test
    void archiveFailureDoesNotBreakMetrics() {
        AdminMetricsService service = new AdminMetricsService(
                new RunSandboxRegistry(),
                new RunArchiveService(null) {
                    @Override
                    public void archiveRun(RunSnapshot snapshot) {
                        throw new IllegalStateException("db down");
                    }

                    @Override
                    public List<ArchivedRun> listRuns(int limit) {
                        return List.of();
                    }
                }
        );
        service.observeEvent(
                "run_2", "run.failed", Instant.now(),
                new ObjectMapper().createObjectNode(),
                AdminMetricsService.UI_AGENT_ID);

        assertEquals(1, service.snapshot().overview().totalRuns());
    }

    @Test
    void restoresArchivedRunsWhenMemoryIsEmpty() {
        Instant now = Instant.now();
        RunArchiveService archive = new RunArchiveService(null) {
            @Override
            public List<ArchivedRun> listRuns(int limit) {
                return List.of(
                        new ArchivedRun(
                                "run_arch_ok", AdminMetricsService.UI_AGENT_ID,
                                "局部 UI 工程师", "SUCCEEDED", null,
                                now.minusSeconds(180).toString(),
                                now.minusSeconds(120).toString(),
                                60_000, 100, 20, 0, 1, 0.012, "CNY", 5,
                                now.toString()),
                        new ArchivedRun(
                                "run_arch_fail", AdminMetricsService.ARCHITECT_AGENT_ID,
                                "全局架构师", "FAILED", null,
                                now.minusSeconds(600).toString(),
                                now.minusSeconds(540).toString(),
                                60_000, 50, 10, 0, 1, 0.006, "CNY", 4,
                                now.toString()));
            }
        };
        AdminMetricsService service = new AdminMetricsService(
                new RunSandboxRegistry(), archive);

        AdminMetricsDtos.MetricsData data = service.snapshot();

        assertEquals(2, data.overview().totalRuns());
        assertEquals(2, data.overview().successRateSampleSize());
        assertEquals(0.5, data.overview().successRate());
        assertEquals(150, data.usage().inputTokens());
        assertEquals(30, data.usage().outputTokens());
        assertEquals(0.018, data.usage().cost());
        assertEquals(2, data.recentRuns().size());
        assertEquals(2, data.agentDistribution().size());
        assertEquals(
                "run_arch_ok",
                data.recentRuns().get(0).runId(),
                "最近 Run 应按时序展示");
    }

    @Test
    void liveRunWinsOverArchivedSnapshot() {
        Instant now = Instant.now();
        RunArchiveService archive = new RunArchiveService(null) {
            @Override
            public List<ArchivedRun> listRuns(int limit) {
                return List.of(new ArchivedRun(
                        "run_live", AdminMetricsService.UI_AGENT_ID,
                        "局部 UI 工程师", "SUCCEEDED", null,
                        now.minusSeconds(600).toString(),
                        now.minusSeconds(540).toString(),
                        60_000, 999, 999, 0, 9, 9.0, "CNY", 99,
                        now.toString()));
            }
        };
        AdminMetricsService service = new AdminMetricsService(
                new RunSandboxRegistry(), archive);
        ObjectMapper mapper = new ObjectMapper();
        service.observeEvent(
                "run_live", "run.started", now.minusSeconds(30),
                mapper.createObjectNode(), AdminMetricsService.UI_AGENT_ID);
        ObjectNode usageNode = mapper.createObjectNode();
        ObjectNode usage = usageNode.putObject("usage");
        usage.put("inputTokens", 10);
        usage.put("outputTokens", 5);
        usage.put("calls", 1);
        usage.put("cost", 0.001);
        service.observeEvent(
                "run_live", "run.succeeded", now,
                usageNode, AdminMetricsService.UI_AGENT_ID);

        AdminMetricsDtos.MetricsData data = service.snapshot();

        assertEquals(15, data.usage().inputTokens() + data.usage().outputTokens());
        assertEquals(1, data.overview().totalRuns());
        assertEquals("SUCCEEDED", data.recentRuns().get(0).status());
    }

    private static final class CapturingArchive extends RunArchiveService {

        private RunSnapshot snapshot;

        private CapturingArchive() {
            super(null);
        }

        @Override
        public void archiveRun(RunSnapshot snapshot) {
            this.snapshot = snapshot;
        }
    }
}
