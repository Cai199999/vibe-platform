package com.vibeplatform.bff.config;

import com.vibeplatform.bff.identity.TenantGuardJdbcTemplate;
import javax.sql.DataSource;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.jdbc.core.JdbcTemplate;

/**
 * 用租户守卫替换默认 JdbcTemplate。
 *
 * <p>Spring Boot 的 JdbcTemplateAutoConfiguration 在发现已有
 * {@code JdbcOperations} Bean 后会退让，因此所有默认注入点都会使用
 * {@link TenantGuardJdbcTemplate}，不会再出现绕过会话变量直接执行 SQL 的路径。</p>
 */
@Configuration
public class TenantJdbcConfig {

    @Bean
    public JdbcTemplate jdbcTemplate(DataSource dataSource) {
        return new TenantGuardJdbcTemplate(dataSource);
    }
}
