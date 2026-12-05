package com.vibeplatform.bff.archive;

import java.util.List;

/** Run 归档 / 审批归档 / 保留策略的对外 DTO。 */
public final class ArchiveDtos {

    private ArchiveDtos() {
    }

    /** 一条已落库的 Run 汇总。 */
    public record ArchivedRun(
            String runId,
            String agentId,
            String agentName,
            String status,
            String sandboxId,
            String startedAt,
            String finishedAt,
            long durationMs,
            long inputTokens,
            long outputTokens,
            long cachedInputTokens,
            long calls,
            double cost,
            String currency,
            int eventCount,
            String updatedAt
    ) {
    }

    /** 一条已落库的 HITL Diff 审批决策。 */
    public record ArchivedApproval(
            String runId,
            String approvalId,
            String status,
            String decision,
            String comment,
            String decidedAt,
            String updatedAt
    ) {
    }

    /** 按库内数据重新聚合的指标，口径与 Admin 内存看板一致。 */
    public record ArchiveSummary(
            long totalRuns,
            long succeeded,
            long failed,
            long cancelled,
            long rejected,
            long sampleSize,
            double successRate,
            long averageDurationMs,
            long p50DurationMs,
            long p95DurationMs,
            long inputTokens,
            long outputTokens,
            long totalTokens,
            long calls,
            double cost,
            String currency,
            int sampledRuns
    ) {
    }

    /** 保留策略配置与最近一次清理结果。 */
    public record RetentionPolicy(
            boolean enabled,
            int runDays,
            int approvalDays,
            String cron
    ) {
    }

    public record RetentionResult(
            boolean enabled,
            int tenants,
            int runsDeleted,
            int approvalsDeleted,
            String runCutoff,
            String approvalCutoff,
            List<String> errors
    ) {
    }
}
