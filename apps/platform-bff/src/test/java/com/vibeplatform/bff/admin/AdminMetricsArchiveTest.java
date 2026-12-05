package com.vibeplatform.bff.admin;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.vibeplatform.bff.archive.RunArchiveService;
import com.vibeplatform.bff.run.RunSandboxRegistry;
import java.time.Instant;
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
                }
        );
        service.observeEvent(
                "run_2", "run.failed", Instant.now(),
                new ObjectMapper().createObjectNode(),
                AdminMetricsService.UI_AGENT_ID);

        assertEquals(1, service.snapshot().overview().totalRuns());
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
