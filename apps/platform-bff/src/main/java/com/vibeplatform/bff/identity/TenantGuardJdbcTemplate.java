package com.vibeplatform.bff.identity;

import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.SQLException;
import javax.sql.DataSource;
import org.springframework.dao.DataAccessException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.PreparedStatementCallback;
import org.springframework.jdbc.core.PreparedStatementCreator;
import org.springframework.jdbc.core.StatementCallback;

/**
 * 租户会话守卫：每次执行语句前把当前租户写入 MySQL 会话变量。
 *
 * <p>MySQL 8 没有原生 RLS，V2 migration 用触发器校验
 * {@code @vibe_tenant_id}。所有仓储都通过本 JdbcTemplate 执行 SQL，
 * 因此写入语句在数据库层被强制约束，跨租户写入直接 SQLSTATE 45000。</p>
 */
public class TenantGuardJdbcTemplate extends JdbcTemplate {

    static final String TENANT_VARIABLE = "vibe_tenant_id";
    private static final String SET_TENANT = "SET @vibe_tenant_id = ?";

    public TenantGuardJdbcTemplate(DataSource dataSource) {
        super(dataSource);
    }

    @Override
    public <T> T execute(StatementCallback<T> action) throws DataAccessException {
        return super.execute((StatementCallback<T>) statement -> {
            applyTenant(statement.getConnection());
            return action.doInStatement(statement);
        });
    }

    @Override
    public <T> T execute(
            PreparedStatementCreator psc,
            PreparedStatementCallback<T> action
    ) throws DataAccessException {
        return super.execute(connection -> {
            applyTenant(connection);
            return psc.createPreparedStatement(connection);
        }, action);
    }

    private void applyTenant(Connection connection) throws SQLException {
        try (PreparedStatement statement = connection.prepareStatement(SET_TENANT)) {
            statement.setString(1, TenantContext.currentOrDefault());
            statement.execute();
        }
    }
}
