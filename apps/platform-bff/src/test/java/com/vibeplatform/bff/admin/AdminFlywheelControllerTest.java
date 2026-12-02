package com.vibeplatform.bff.admin;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.vibeplatform.bff.flywheel.FlywheelProxyService;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.EnableAspectJAutoProxy;
import org.springframework.context.annotation.Import;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.web.client.RestClient;

/** 管理中台飞轮：权限、只读摘要与治理动作透传。 */
@WebMvcTest(controllers = AdminFlywheelController.class)
@Import({AdminAuthorizationAspect.class, AdminFlywheelControllerTest.TestBeans.class})
class AdminFlywheelControllerTest {

    @Autowired
    private MockMvc mockMvc;

    @Test
    void rejectsMissingRole() throws Exception {
        mockMvc.perform(get("/api/v1/admin/flywheel/summary"))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("ADMIN_ROLE_REQUIRED"));
    }

    @Test
    void adminReadsSummary() throws Exception {
        mockMvc.perform(get("/api/v1/admin/flywheel/summary")
                        .header("X-User-Role", "admin")
                        .header("X-Request-Id", "req-flywheel"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.requestId").value("req-flywheel"))
                .andExpect(jsonPath("$.data.candidates.total").value(2))
                .andExpect(jsonPath("$.data.training").value("not-performed"));
    }

    @Test
    void adminApprovesCandidate() throws Exception {
        mockMvc.perform(post("/api/v1/admin/flywheel/candidates/cand_1/approve")
                        .header("X-User-Role", "admin")
                        .header("X-Request-Id", "req-approve")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"approvedBy\":\"bob\",\"note\":\"ok\"}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.requestId").value("req-approve"))
                .andExpect(jsonPath("$.data.candidate.status").value("APPROVED"));
    }

    @TestConfiguration
    @EnableAspectJAutoProxy
    static class TestBeans {

        @Bean
        FlywheelProxyService flywheelProxyService() {
            return new FlywheelProxyService(RestClient.create()) {
                @Override
                public JsonNode summary() {
                    ObjectMapper mapper = new ObjectMapper();
                    ObjectNode node = mapper.createObjectNode();
                    node.putObject("candidates").put("total", 2);
                    node.put("training", "not-performed");
                    return node;
                }

                @Override
                public JsonNode approve(String candidateId, Map<String, Object> body) {
                    ObjectMapper mapper = new ObjectMapper();
                    ObjectNode node = mapper.createObjectNode();
                    node.putObject("candidate")
                            .put("id", candidateId)
                            .put("status", "APPROVED");
                    return node;
                }
            };
        }
    }
}
