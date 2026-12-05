package com.vibeplatform.bff.archive;

import com.vibeplatform.bff.archive.ArchiveDtos.ArchiveSummary;
import com.vibeplatform.bff.archive.ArchiveDtos.ArchivedApproval;
import com.vibeplatform.bff.archive.ArchiveDtos.ArchivedRun;
import com.vibeplatform.bff.identity.TenantContext;
import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.dao.DataAccessException;
import org.springframework.stereotype.Service;

/**
 * Run / 审批归档写入与指标回读。
 *
 * <p>写入失败只告警，不影响 Run 执行与 SSE 推送；看板仍可从内存读取
 * 实时数据，归档用于重启后恢复历史口径。</p>
 */
@Service
public class RunArchiveService {

    private static final Logger log = LoggerFactory.getLogger(RunArchiveService.class);
    private static final int SUMMARY_SAMPLE_LIMIT = 5000;

    private final RunArchiveRepository repository;

    public RunArchiveService(RunArchiveRepository repository) {
        this.repository = repository;
    }

    /** AdminMetricsService 在 Run 终态时提交的最小快照。 */
    public record RunSnapshot(
            String runId,
            String agentId,
            String agentName,
            String status,
            String sandboxId,
            Instant startedAt,
            Instant finishedAt,
            long durationMs,
            long inputTokens,
            long outputTokens,
            long cachedInputTokens,
            long calls,
            double cost,
            String currency,
            int eventCount
    ) {
    }

    public void archiveRun(RunSnapshot snapshot) {
        if (snapshot == null || snapshot.runId() == null || snapshot.runId().isBlank()) {
            return;
        }
        try {
            repository.upsertRun(
                    TenantContext.currentOrDefault(),
                    snapshot.runId(),
                    blankTo(snapshot.agentId(), "unknown"),
                    snapshot.agentName(),
                    blankTo(snapshot.status(), "UNKNOWN"),
                    snapshot.sandboxId(),
                    snapshot.startedAt(),
                    snapshot.finishedAt(),
                    snapshot.durationMs(),
                    snapshot.inputTokens(),
                    snapshot.outputTokens(),
                    snapshot.cachedInputTokens(),
                    snapshot.calls(),
                    snapshot.cost(),
                    blankTo(snapshot.currency(), "CNY"),
                    snapshot.eventCount()
            );
        } catch (DataAccessException ex) {
            log.warn("Run 归档写入失败 runId={} error={}",
                    snapshot.runId(), ex.getMessage());
        }
    }

    public void archiveApproval(
            String runId,
            String approvalId,
            String status,
            String decision,
            String comment,
            Instant decidedAt
    ) {
        if (isBlank(runId) || isBlank(approvalId)) {
            return;
        }
        try {
            repository.upsertApproval(
                    TenantContext.currentOrDefault(),
                    runId,
                    approvalId,
                    blankTo(status, "UNKNOWN"),
                    decision,
                    comment,
                    decidedAt
            );
        } catch (DataAccessException ex) {
            log.warn("审批归档写入失败 runId={} approvalId={} error={}",
                    runId, approvalId, ex.getMessage());
        }
    }

    public List<ArchivedRun> listRuns(int limit) {
        return repository.listRuns(TenantContext.currentOrDefault(), limit);
    }

    public List<ArchivedApproval> listApprovals(int limit) {
        return repository.listApprovals(TenantContext.currentOrDefault(), limit);
    }

    public ArchiveSummary summary() {
        String tenantId = TenantContext.currentOrDefault();
        List<ArchivedRun> runs = repository.listRuns(tenantId, SUMMARY_SAMPLE_LIMIT);
        long totalRuns = repository.countRuns(tenantId);
        return summarize(runs, totalRuns);
    }

    /**
     * 指标口径与内存看板保持一致：成功率只统计 SUCCEEDED / FAILED，
     * token / 成本只统计带 usage 的 Run。
     */
    public static ArchiveSummary summarize(List<ArchivedRun> runs, long totalRuns) {
        long succeeded = 0;
        long failed = 0;
        long cancelled = 0;
        long rejected = 0;
        long inputTokens = 0;
        long outputTokens = 0;
        long calls = 0;
        double cost = 0.0;
        String currency = "CNY";
        List<Long> durations = new ArrayList<>();

        for (ArchivedRun run : runs) {
            String status = run.status() == null ? "" : run.status();
            switch (status) {
                case "SUCCEEDED" -> succeeded++;
                case "FAILED" -> failed++;
                case "CANCELLED" -> cancelled++;
                case "REJECTED" -> rejected++;
                default -> {
                    // 非终态历史记录不参与成功率。
                }
            }
            if (("SUCCEEDED".equals(status) || "FAILED".equals(status))
                    && run.durationMs() >= 0) {
                durations.add(run.durationMs());
            }
            if (run.calls() > 0 || run.inputTokens() > 0 || run.outputTokens() > 0) {
                inputTokens += run.inputTokens();
                outputTokens += run.outputTokens();
                calls += run.calls();
                cost += run.cost();
                if (!isBlank(run.currency())) {
                    currency = run.currency();
                }
            }
        }

        durations.sort(Long::compareTo);
        long sampleSize = succeeded + failed;
        return new ArchiveSummary(
                totalRuns,
                succeeded,
                failed,
                cancelled,
                rejected,
                sampleSize,
                ratio(succeeded, sampleSize),
                durations.isEmpty() ? 0 : average(durations),
                percentile(durations, 50),
                percentile(durations, 95),
                inputTokens,
                outputTokens,
                inputTokens + outputTokens,
                calls,
                roundCost(cost),
                currency,
                runs.size()
        );
    }

    private static long average(List<Long> values) {
        long sum = 0;
        for (long value : values) {
            sum += value;
        }
        return sum / values.size();
    }

    private static long percentile(List<Long> sorted, int percent) {
        if (sorted.isEmpty()) {
            return 0;
        }
        int rank = (int) Math.ceil(percent / 100.0 * sorted.size());
        int index = Math.max(0, Math.min(sorted.size() - 1, rank - 1));
        return sorted.get(index);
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

    private static String blankTo(String value, String fallback) {
        return isBlank(value) ? fallback : value;
    }

    private static boolean isBlank(String value) {
        return value == null || value.isBlank();
    }
}
