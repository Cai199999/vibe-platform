package com.vibeplatform.bff.common;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.vibeplatform.bff.audit.AuditEventRepository;
import java.util.ArrayList;
import java.util.List;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

/** BFF 全局异常边界：只返回统一信封，不泄漏技术细节。 */
class GlobalExceptionHandlerTest {

    private MockMvc mockMvc;

    @BeforeEach
    void setUp() {
        ObjectMapper objectMapper = new ObjectMapper();
        mockMvc = MockMvcBuilders.standaloneSetup(new BoomController())
                .setControllerAdvice(new GlobalExceptionHandler(objectMapper))
                .build();
    }

    @Test
    void tenantGuardViolationReturnsForbiddenAndWritesAudit() throws Exception {
        ObjectMapper objectMapper = new ObjectMapper();
        // 宿主 Java 25 上 Mockito 无法 mock 具体类；用记录型子类替代。
        RecordingRepository repository = new RecordingRepository();
        ObjectProvider<AuditEventRepository> provider = new ObjectProvider<>() {
            @Override
            public AuditEventRepository getObject() {
                return repository;
            }

            @Override
            public AuditEventRepository getObject(Object... args) {
                return repository;
            }

            @Override
            public AuditEventRepository getIfAvailable() {
                return repository;
            }

            @Override
            public AuditEventRepository getIfUnique() {
                return repository;
            }
        };
        MockMvc guarded = MockMvcBuilders.standaloneSetup(new TenantGuardController())
                .setControllerAdvice(new GlobalExceptionHandler(objectMapper, provider))
                .build();

        guarded.perform(get("/test/tenant-guard")
                        .header("X-Trace-Id", "trc_tenant_guard")
                        .header("X-User-Id", "user_a"))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("TENANT_ISOLATION_VIOLATION"))
                .andExpect(jsonPath("$.traceId").value("trc_tenant_guard"));

        assertThat(repository.records).hasSize(1);
        assertThat(repository.records.get(0).subList(0, 6))
                .containsExactly(
                        "tenant_local",
                        "trc_tenant_guard",
                        "user_a",
                        "GET",
                        "/test/tenant-guard",
                        "403"
                );
        assertThat(repository.records.get(0).get(6)).contains("TENANT_GUARD");
    }

    private static final class RecordingRepository extends AuditEventRepository {
        private final List<List<String>> records = new ArrayList<>();

        private RecordingRepository() {
            super(new JdbcTemplate());
        }

        @Override
        public void record(
                String tenantId,
                String traceId,
                String actor,
                String method,
                String path,
                int status,
                String detail
        ) {
            records.add(List.of(
                    tenantId,
                    String.valueOf(traceId),
                    String.valueOf(actor),
                    method,
                    path,
                    String.valueOf(status),
                    String.valueOf(detail)
            ));
        }
    }

    @Test
    void unhandledExceptionReturnsEnvelope() throws Exception {
        mockMvc.perform(get("/test/boom")
                        .header("X-Trace-Id", "trc_bff_test"))
                .andExpect(status().isInternalServerError())
                .andExpect(header().string("X-Trace-Id", "trc_bff_test"))
                .andExpect(jsonPath("$.code").value("BFF_INTERNAL_ERROR"))
                .andExpect(jsonPath("$.userMessage").value(
                        "服务暂时不可用，已记录诊断编号，请稍后重试。"))
                .andExpect(jsonPath("$.traceId").value("trc_bff_test"))
                .andExpect(jsonPath("$.errorOptions").isArray())
                .andExpect(jsonPath("$.errorOptions").isEmpty())
                .andExpect(jsonPath("$.diagnostic").doesNotExist());
    }

    @RestController
    public static class BoomController {
        @GetMapping("/test/boom")
        String boom() {
            throw new IllegalStateException("jdbc:mysql://root:root@127.0.0.1");
        }
    }

    @RestController
    public static class TenantGuardController {
        @GetMapping("/test/tenant-guard")
        String blocked() {
            throw new DataIntegrityViolationException(
                    "TENANT_GUARD: projects update tenant mismatch"
            );
        }
    }
}
