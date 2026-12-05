package com.vibeplatform.bff.identity;

import java.lang.reflect.InvocationHandler;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.lang.reflect.Proxy;
import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.SQLException;
import java.sql.Statement;
import javax.sql.DataSource;
import org.springframework.jdbc.datasource.DelegatingDataSource;

/**
 * 租户会话变量的唯一设置点，并在 {@link DataSource} 边界校验租户谓词。
 *
 * <p>Spring 6 的 {@code JdbcTemplate.update} 会走私有
 * {@code execute(psc, callback, boolean)}，子类只能覆写公开的两参版本，
 * 导致“先 SET 会话变量”在某些执行路径上被绕过。这里改为代理
 * Connection：任何 {@code prepareStatement} / {@code prepareCall} /
 * {@code createStatement} 之前都在同一物理连接上设置
 * {@code @vibe_tenant_id}，V2 / V3 触发器因此对所有 JdbcTemplate
 * 路径生效。</p>
 *
 * <p>同一入口顺便拒绝缺少 tenant_id 谓词的租户表 SELECT，形成“写由
 * 数据库触发器强制、读由 JDBC 网关强制”的双层隔离。</p>
 */
public class TenantReadGuardDataSource extends DelegatingDataSource {

    private static final String SET_TENANT = "SET @vibe_tenant_id = ?";

    public TenantReadGuardDataSource(DataSource delegate) {
        super(delegate);
    }

    @Override
    public Connection getConnection() throws SQLException {
        return wrapConnection(super.getConnection());
    }

    @Override
    public Connection getConnection(String username, String password)
            throws SQLException {
        return wrapConnection(super.getConnection(username, password));
    }

    private Connection wrapConnection(Connection connection) {
        InvocationHandler handler = (proxy, method, args) -> {
            String name = method.getName();
            if (name.startsWith("prepareStatement") || name.startsWith("prepareCall")) {
                applyTenant(connection);
                if (args != null && args.length > 0 && args[0] instanceof String sql) {
                    TenantSqlGuard.check(sql);
                }
            } else if (name.startsWith("createStatement")) {
                applyTenant(connection);
            }
            Object result = invoke(connection, method, args);
            if (result instanceof Statement statement
                    && name.startsWith("createStatement")) {
                return wrapStatement(statement);
            }
            return result;
        };
        return (Connection) Proxy.newProxyInstance(
                Connection.class.getClassLoader(),
                new Class<?>[]{Connection.class},
                handler
        );
    }

    private Statement wrapStatement(Statement statement) {
        InvocationHandler handler = (proxy, method, args) -> {
            if (args != null && args.length > 0 && args[0] instanceof String sql
                    && method.getName().startsWith("execute")) {
                TenantSqlGuard.check(sql);
            }
            return invoke(statement, method, args);
        };
        return (Statement) Proxy.newProxyInstance(
                Statement.class.getClassLoader(),
                new Class<?>[]{Statement.class},
                handler
        );
    }

    private static void applyTenant(Connection connection) throws SQLException {
        try (PreparedStatement statement = connection.prepareStatement(SET_TENANT)) {
            statement.setString(1, TenantContext.currentOrDefault());
            statement.execute();
        }
    }

    private static Object invoke(Object target, Method method, Object[] args) throws Throwable {
        try {
            return method.invoke(target, args);
        } catch (InvocationTargetException ex) {
            throw ex.getTargetException();
        }
    }
}
