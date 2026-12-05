package com.vibeplatform.bff.identity;

import static org.junit.jupiter.api.Assertions.assertDoesNotThrow;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

import org.junit.jupiter.api.Test;

class TenantSqlGuardTest {

    @Test
    void allowsQueriesWithTenantPredicate() {
        assertDoesNotThrow(() -> TenantSqlGuard.check(
                "SELECT id FROM projects WHERE tenant_id = ? AND deleted_at IS NULL"));
        assertDoesNotThrow(() -> TenantSqlGuard.check(
                "SELECT p.id FROM projects p JOIN project_contracts c "
                        + "ON c.tenant_id = p.tenant_id WHERE p.tenant_id IN (?, ?)"));
        assertDoesNotThrow(() -> TenantSqlGuard.check(
                "SELECT run_id FROM vibe_run_archive WHERE tenant_id = ?"));
    }

    @Test
    void rejectsTenantTableReadWithoutPredicate() {
        TenantReadViolationException ex = assertThrows(
                TenantReadViolationException.class,
                () -> TenantSqlGuard.check("SELECT id, name FROM projects")
        );
        assertEquals("projects", ex.table());

        assertThrows(TenantReadViolationException.class,
                () -> TenantSqlGuard.check(
                        "SELECT COUNT(*) FROM vibe_run_archive"));
        assertThrows(TenantReadViolationException.class,
                () -> TenantSqlGuard.check(
                        "WITH x AS (SELECT * FROM vibe_audit_event) SELECT * FROM x"));
    }

    @Test
    void allowsTenantListAndNonReadStatements() {
        assertDoesNotThrow(() -> TenantSqlGuard.check(
                "SELECT DISTINCT tenant_id FROM vibe_run_archive"));
        assertDoesNotThrow(() -> TenantSqlGuard.check(
                "DELETE FROM vibe_run_archive WHERE tenant_id = ?"));
        assertDoesNotThrow(() -> TenantSqlGuard.check(
                "INSERT INTO projects (tenant_id, id) VALUES (?, ?)"));
        assertDoesNotThrow(() -> TenantSqlGuard.check(
                "SELECT 1 FROM flyway_schema_history"));
        assertDoesNotThrow(() -> TenantSqlGuard.check(null));
    }
}
