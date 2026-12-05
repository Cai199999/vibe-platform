package com.vibeplatform.bff.config;

import com.vibeplatform.bff.identity.TenantReadGuardDataSource;
import javax.sql.DataSource;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.jdbc.core.JdbcTemplate;

/**
 * 用租户守卫替换默认 JdbcTemplate。
 *
 * <p>Spring Boot 的 JdbcTemplateAutoConfiguration 在发现已有
 * {@code JdbcOperations} Bean 后会退让，因此所有默认注入点都会使用这里
 * 的 JdbcTemplate，不会再出现绕过租户校验直接执行 SQL 的路径。</p>
 *
 * <p>写隔离由 {@link TenantReadGuardDataSource} 在每条语句前设置
 * {@code @vibe_tenant_id}，再由 V2 / V3 触发器校验；读隔离由同一个
 * DataSource 拒绝缺少 tenant_id 谓词的租户表 SELECT。</p>
 */
@Configuration
public class TenantJdbcConfig {

    @Bean
    public JdbcTemplate jdbcTemplate(DataSource dataSource) {
        return new JdbcTemplate(new TenantReadGuardDataSource(dataSource));
    }
}
