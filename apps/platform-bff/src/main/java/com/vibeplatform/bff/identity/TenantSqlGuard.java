package com.vibeplatform.bff.identity;

import java.util.Set;
import java.util.regex.Pattern;

/**
 * 租户读取守卫。
 *
 * <p>MySQL 8 没有原生 RLS，V2 / V3 migration 只能用触发器拦住写操作。
 * 读取隔离如果只靠“仓储自觉写 tenant_id 谓词”，新增查询漏写时不会有
 * 任何提示。这里在 JDBC 边界做静态检查：凡是读取租户表的 SELECT，
 * 必须出现 {@code tenant_id = ?} / {@code tenant_id IN (...)} 谓词；
 * 仅用于取租户列表的 {@code SELECT DISTINCT tenant_id} 例外。</p>
 *
 * <p>这是“数据访问层强制”，不是数据库原生 RLS：它拦截的是 BFF 内
 * 通过统一 JdbcTemplate 发出的 SQL，直连数据库或绕过 DataSource 的
 * 路径仍需网络/权限策略兜底。</p>
 */
public final class TenantSqlGuard {

    static final Set<String> GUARDED_TABLES = Set.of(
            "projects",
            "project_contracts",
            "vibe_project_source",
            "vibe_project_source_file",
            "vibe_audit_event",
            "vibe_run_archive",
            "vibe_approval_archive"
    );

    private static final Pattern TENANT_PREDICATE = Pattern.compile(
            "\\btenant_id\\s*(=|<>|!=|in\\s*\\()",
            Pattern.CASE_INSENSITIVE
    );

    private static final Pattern TENANT_LIST_ONLY = Pattern.compile(
            "^\\s*select\\s+distinct\\s+tenant_id\\s+from\\s+[a-z0-9_]+\\s*;?\\s*$",
            Pattern.CASE_INSENSITIVE
    );

    private TenantSqlGuard() {
    }

    /**
     * 校验一条即将执行的 SQL；读取租户表但缺少租户谓词时抛异常。
     */
    public static void check(String sql) {
        if (sql == null || sql.isBlank()) {
            return;
        }
        String normalized = sql.trim().toLowerCase();
        if (!normalized.startsWith("select") && !normalized.startsWith("with")) {
            return;
        }
        String guardedTable = guardedTableIn(normalized);
        if (guardedTable == null) {
            return;
        }
        if (TENANT_LIST_ONLY.matcher(sql).matches()) {
            return;
        }
        if (TENANT_PREDICATE.matcher(sql).find()) {
            return;
        }
        throw new TenantReadViolationException(guardedTable);
    }

    static String guardedTableIn(String normalizedSql) {
        for (String table : GUARDED_TABLES) {
            if (normalizedSql.contains(table)) {
                return table;
            }
        }
        return null;
    }
}
