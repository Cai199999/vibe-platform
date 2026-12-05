package com.vibeplatform.bff.archive;

import static org.junit.jupiter.api.Assertions.assertEquals;

import com.vibeplatform.bff.archive.ArchiveDtos.ArchiveSummary;
import com.vibeplatform.bff.archive.ArchiveDtos.ArchivedRun;
import java.util.List;
import org.junit.jupiter.api.Test;

class RunArchiveServiceTest {

    @Test
    void summaryMatchesAdminMetricsSemantics() {
        List<ArchivedRun> runs = List.of(
                run("r1", "SUCCEEDED", 100, 10, 5, 2, 0.10),
                run("r2", "SUCCEEDED", 300, 20, 10, 3, 0.20),
                run("r3", "FAILED", 200, 0, 0, 0, 0.0),
                run("r4", "CANCELLED", 900, 0, 0, 0, 0.0)
        );
        ArchiveSummary summary = RunArchiveService.summarize(runs, 12);

        assertEquals(12, summary.totalRuns());
        assertEquals(2, summary.succeeded());
        assertEquals(1, summary.failed());
        assertEquals(1, summary.cancelled());
        assertEquals(3, summary.sampleSize());
        assertEquals(0.6667, summary.successRate());
        assertEquals(200, summary.averageDurationMs());
        assertEquals(200, summary.p50DurationMs());
        assertEquals(300, summary.p95DurationMs());
        assertEquals(30, summary.inputTokens());
        assertEquals(15, summary.outputTokens());
        assertEquals(45, summary.totalTokens());
        assertEquals(5, summary.calls());
        assertEquals(0.30, summary.cost());
        assertEquals(4, summary.sampledRuns());
    }

    private static ArchivedRun run(
            String runId,
            String status,
            long durationMs,
            long input,
            long output,
            long calls,
            double cost
    ) {
        return new ArchivedRun(
                runId, "agent", "Agent", status, null,
                "2026-12-05T00:00:00Z", "2026-12-05T00:01:00Z",
                durationMs, input, output, 0, calls, cost, "CNY", 3,
                "2026-12-05T00:01:00Z"
        );
    }
}
