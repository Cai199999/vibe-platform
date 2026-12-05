package com.vibeplatform.bff.identity;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.lang.reflect.Proxy;
import java.sql.Connection;
import java.sql.PreparedStatement;
import java.util.ArrayList;
import java.util.List;
import javax.sql.DataSource;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.datasource.AbstractDataSource;

class TenantReadGuardDataSourceTest {

    private final List<String> preparedSql = new ArrayList<>();

    private final Connection connection = (Connection) Proxy.newProxyInstance(
            Connection.class.getClassLoader(),
            new Class<?>[]{Connection.class},
            (proxy, method, args) -> {
                if (method.getName().startsWith("prepareStatement")) {
                    preparedSql.add((String) args[0]);
                    return PreparedStatement.class.cast(Proxy.newProxyInstance(
                            PreparedStatement.class.getClassLoader(),
                            new Class<?>[]{PreparedStatement.class},
                            (p, m, a) -> defaultValue(m.getReturnType())
                    ));
                }
                return defaultValue(method.getReturnType());
            }
    );

    private final DataSource dataSource = new AbstractDataSource() {
        @Override
        public Connection getConnection() {
            return connection;
        }

        @Override
        public Connection getConnection(String username, String password) {
            return connection;
        }
    };

    @AfterEach
    void clearTenant() {
        TenantContext.clear();
    }

    @Test
    void rejectsUnguardedReadBeforeItReachesTheDriver() throws Exception {
        TenantContext.set("tenant_test");
        TenantReadGuardDataSource guarded = new TenantReadGuardDataSource(dataSource);
        assertThrows(
                TenantReadViolationException.class,
                () -> guarded.getConnection().prepareStatement("SELECT * FROM projects")
        );
        assertTrue(preparedSql.contains("SET @vibe_tenant_id = ?"));
    }

    @Test
    void passesGuardedReadAndWriteStatements() throws Exception {
        TenantContext.set("tenant_test");
        TenantReadGuardDataSource guarded = new TenantReadGuardDataSource(dataSource);
        assertNotNull(guarded.getConnection().prepareStatement(
                "SELECT id FROM projects WHERE tenant_id = ?"));
        assertNotNull(guarded.getConnection().prepareStatement(
                "INSERT INTO projects (tenant_id, id) VALUES (?, ?)"));
        assertEquals(2, preparedSql.stream()
                .filter("SET @vibe_tenant_id = ?"::equals)
                .count());
    }

    private static Object defaultValue(Class<?> type) {
        if (type == boolean.class) {
            return false;
        }
        if (type == int.class) {
            return 0;
        }
        if (type == long.class) {
            return 0L;
        }
        return null;
    }
}
