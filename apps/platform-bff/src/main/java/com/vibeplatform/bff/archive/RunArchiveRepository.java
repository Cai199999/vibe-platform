package com.vibeplatform.bff.archive;

import com.vibeplatform.bff.archive.ArchiveDtos.ArchivedApproval;
import com.vibeplatform.bff.archive.ArchiveDtos.ArchivedRun;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Timestamp;
import java.time.Instant;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

/**
 * Run / 审批归档仓储。
 *
 * <p>所有读写都带 tenant_id 谓词；写入还会被 V3 触发器按会话租户校验。
 * 表由 Flyway V3 管理，同时保留 IF NOT EXISTS 兜底，避免测试或旧库
 * 在迁移关闭时直接失败。</p>
 */
@Repository
public class RunArchiveRepository {

    private static final String CREATE_RUN_TABLE = """
            CREATE TABLE IF NOT EXISTS vibe_run_archive (
              tenant_id VARCHAR(64) NOT NULL,
              run_id VARCHAR(128) NOT NULL,
              agent_id VARCHAR(64) NOT NULL,
              agent_name VARCHAR(128) NULL,
              status VARCHAR(32) NOT NULL,
              sandbox_id VARCHAR(128) NULL,
              started_at DATETIME(6) NULL,
              finished_at DATETIME(6) NULL,
              duration_ms BIGINT NOT NULL DEFAULT -1,
              input_tokens BIGINT NOT NULL DEFAULT 0,
              output_tokens BIGINT NOT NULL DEFAULT 0,
              cached_input_tokens BIGINT NOT NULL DEFAULT 0,
              usage_calls INT NOT NULL DEFAULT 0,
              cost_amount DECIMAL(18,6) NOT NULL DEFAULT 0,
              cost_currency VARCHAR(8) NOT NULL DEFAULT 'CNY',
              event_count INT NOT NULL DEFAULT 0,
              created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
              updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
                ON UPDATE CURRENT_TIMESTAMP(6),
              PRIMARY KEY (tenant_id, run_id),
              KEY idx_run_archive_finished (tenant_id, finished_at),
              KEY idx_run_archive_created (tenant_id, created_at)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """;

    private static final String CREATE_APPROVAL_TABLE = """
            CREATE TABLE IF NOT EXISTS vibe_approval_archive (
              tenant_id VARCHAR(64) NOT NULL,
              run_id VARCHAR(128) NOT NULL,
              approval_id VARCHAR(128) NOT NULL,
              status VARCHAR(32) NOT NULL,
              decision VARCHAR(32) NULL,
              comment TEXT NULL,
              decided_at DATETIME(6) NULL,
              created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
              updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
                ON UPDATE CURRENT_TIMESTAMP(6),
              PRIMARY KEY (tenant_id, run_id, approval_id),
              KEY idx_approval_archive_decided (tenant_id, decided_at)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """;

    private final JdbcTemplate jdbcTemplate;
    private volatile boolean schemaReady = false;

    public RunArchiveRepository(JdbcTemplate jdbcTemplate) {
        this.jdbcTemplate = jdbcTemplate;
    }

    private void ensureSchema() {
        if (schemaReady) {
            return;
        }
        synchronized (this) {
            if (schemaReady) {
                return;
            }
            jdbcTemplate.execute(CREATE_RUN_TABLE);
            jdbcTemplate.execute(CREATE_APPROVAL_TABLE);
            schemaReady = true;
        }
    }

    public void upsertRun(
            String tenantId,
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
        ensureSchema();
        jdbcTemplate.update(
                "INSERT INTO vibe_run_archive "
                        + "(tenant_id, run_id, agent_id, agent_name, status, sandbox_id, "
                        + "started_at, finished_at, duration_ms, input_tokens, output_tokens, "
                        + "cached_input_tokens, usage_calls, cost_amount, cost_currency, "
                        + "event_count) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                        + "ON DUPLICATE KEY UPDATE agent_id = VALUES(agent_id), "
                        + "agent_name = VALUES(agent_name), status = VALUES(status), "
                        + "sandbox_id = VALUES(sandbox_id), started_at = VALUES(started_at), "
                        + "finished_at = VALUES(finished_at), duration_ms = VALUES(duration_ms), "
                        + "input_tokens = VALUES(input_tokens), "
                        + "output_tokens = VALUES(output_tokens), "
                        + "cached_input_tokens = VALUES(cached_input_tokens), "
                        + "usage_calls = VALUES(usage_calls), "
                        + "cost_amount = VALUES(cost_amount), "
                        + "cost_currency = VALUES(cost_currency), "
                        + "event_count = VALUES(event_count), "
                        + "updated_at = CURRENT_TIMESTAMP(6)",
                tenantId,
                runId,
                agentId,
                agentName,
                status,
                sandboxId,
                timestamp(startedAt),
                timestamp(finishedAt),
                durationMs,
                inputTokens,
                outputTokens,
                cachedInputTokens,
                calls,
                cost,
                currency,
                eventCount
        );
    }

    public void upsertApproval(
            String tenantId,
            String runId,
            String approvalId,
            String status,
            String decision,
            String comment,
            Instant decidedAt
    ) {
        ensureSchema();
        jdbcTemplate.update(
                "INSERT INTO vibe_approval_archive "
                        + "(tenant_id, run_id, approval_id, status, decision, comment, "
                        + "decided_at) VALUES (?, ?, ?, ?, ?, ?, ?) "
                        + "ON DUPLICATE KEY UPDATE status = VALUES(status), "
                        + "decision = VALUES(decision), comment = VALUES(comment), "
                        + "decided_at = VALUES(decided_at), "
                        + "updated_at = CURRENT_TIMESTAMP(6)",
                tenantId,
                runId,
                approvalId,
                status,
                decision,
                comment,
                timestamp(decidedAt)
        );
    }

    public List<ArchivedRun> listRuns(String tenantId, int limit) {
        ensureSchema();
        return jdbcTemplate.query(
                "SELECT run_id, agent_id, agent_name, status, sandbox_id, "
                        + "started_at, finished_at, duration_ms, input_tokens, "
                        + "output_tokens, cached_input_tokens, usage_calls, "
                        + "cost_amount, cost_currency, event_count, updated_at "
                        + "FROM vibe_run_archive WHERE tenant_id = ? "
                        + "ORDER BY COALESCE(finished_at, updated_at) DESC LIMIT ?",
                this::mapRun,
                tenantId,
                Math.max(1, Math.min(limit, 5000))
        );
    }

    public List<ArchivedApproval> listApprovals(String tenantId, int limit) {
        ensureSchema();
        return jdbcTemplate.query(
                "SELECT run_id, approval_id, status, decision, comment, "
                        + "decided_at, updated_at FROM vibe_approval_archive "
                        + "WHERE tenant_id = ? ORDER BY updated_at DESC LIMIT ?",
                (rs, rowNum) -> new ArchivedApproval(
                        rs.getString("run_id"),
                        rs.getString("approval_id"),
                        rs.getString("status"),
                        rs.getString("decision"),
                        rs.getString("comment"),
                        instant(rs, "decided_at"),
                        instant(rs, "updated_at")
                ),
                tenantId,
                Math.max(1, Math.min(limit, 5000))
        );
    }

    public int countRuns(String tenantId) {
        ensureSchema();
        Integer count = jdbcTemplate.queryForObject(
                "SELECT COUNT(*) FROM vibe_run_archive WHERE tenant_id = ?",
                Integer.class,
                tenantId
        );
        return count == null ? 0 : count;
    }

    /** 供保留任务跨租户遍历；只返回 tenant_id，不读取业务字段。 */
    public List<String> listTenantIds() {
        ensureSchema();
        Set<String> tenants = new LinkedHashSet<>();
        tenants.addAll(jdbcTemplate.queryForList(
                "SELECT DISTINCT tenant_id FROM vibe_run_archive",
                String.class
        ));
        tenants.addAll(jdbcTemplate.queryForList(
                "SELECT DISTINCT tenant_id FROM vibe_approval_archive",
                String.class
        ));
        return new ArrayList<>(tenants);
    }

    public int deleteRunsBefore(String tenantId, Instant cutoff) {
        ensureSchema();
        return jdbcTemplate.update(
                "DELETE FROM vibe_run_archive WHERE tenant_id = ? "
                        + "AND COALESCE(finished_at, updated_at) < ?",
                tenantId,
                timestamp(cutoff)
        );
    }

    public int deleteApprovalsBefore(String tenantId, Instant cutoff) {
        ensureSchema();
        return jdbcTemplate.update(
                "DELETE FROM vibe_approval_archive WHERE tenant_id = ? "
                        + "AND COALESCE(decided_at, updated_at) < ?",
                tenantId,
                timestamp(cutoff)
        );
    }

    private ArchivedRun mapRun(ResultSet rs, int rowNum) throws SQLException {
        return new ArchivedRun(
                rs.getString("run_id"),
                rs.getString("agent_id"),
                rs.getString("agent_name"),
                rs.getString("status"),
                rs.getString("sandbox_id"),
                instant(rs, "started_at"),
                instant(rs, "finished_at"),
                rs.getLong("duration_ms"),
                rs.getLong("input_tokens"),
                rs.getLong("output_tokens"),
                rs.getLong("cached_input_tokens"),
                rs.getLong("usage_calls"),
                rs.getDouble("cost_amount"),
                rs.getString("cost_currency"),
                rs.getInt("event_count"),
                instant(rs, "updated_at")
        );
    }

    private static Timestamp timestamp(Instant instant) {
        return instant == null ? null : Timestamp.from(instant);
    }

    private static String instant(ResultSet rs, String column) throws SQLException {
        Timestamp value = rs.getTimestamp(column);
        return value == null ? null : value.toInstant().toString();
    }
}
