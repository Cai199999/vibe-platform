package com.vibeplatform.bff.flywheel;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Import;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.web.client.RestClient;

/** 用户反馈入口：201 与请求体透传。 */
@WebMvcTest(controllers = FlywheelFeedbackController.class)
@Import(FlywheelFeedbackControllerTest.TestBeans.class)
class FlywheelFeedbackControllerTest {

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private CapturingService service;

    @Test
    void acceptsFeedback() throws Exception {
        mockMvc.perform(post("/api/v1/flywheel/feedback")
                        .header("X-Request-Id", "req-feedback")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"projectId\":\"p1\",\"outcome\":\"rejected\","
                                + "\"comment\":\"按钮位置不对\"}"))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.requestId").value("req-feedback"))
                .andExpect(jsonPath("$.data.created").value(true));

        assertThat(service.lastBody).containsEntry("projectId", "p1");
    }

    @TestConfiguration
    static class TestBeans {

        @Bean
        CapturingService flywheelProxyService() {
            return new CapturingService(RestClient.create());
        }
    }

    static class CapturingService extends FlywheelProxyService {

        private Map<String, Object> lastBody;

        CapturingService(RestClient client) {
            super(client);
        }

        @Override
        public JsonNode submitFeedback(Map<String, Object> body) {
            this.lastBody = body;
            ObjectMapper mapper = new ObjectMapper();
            ObjectNode node = mapper.createObjectNode();
            node.put("created", true);
            return node;
        }
    }
}
