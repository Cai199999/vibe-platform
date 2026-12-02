package com.vibeplatform.bff.flywheel;

import com.fasterxml.jackson.databind.JsonNode;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.UUID;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

/**
 * 用户反馈入口：生成结果的接受 / 驳回 / 编辑与文字说明。
 *
 * <p>与 Admin 看板共用同一 Python 飞轮；租户由 TenantContext 注入，
 * 反馈文本在 Python 侧脱敏后落盘。</p>
 */
@RestController
@RequestMapping("/api/v1/flywheel")
public class FlywheelFeedbackController {

    private final FlywheelProxyService service;

    public FlywheelFeedbackController(FlywheelProxyService service) {
        this.service = service;
    }

    @PostMapping("/feedback")
    @ResponseStatus(HttpStatus.CREATED)
    public Map<String, Object> feedback(
            @RequestBody Map<String, Object> body,
            @RequestHeader(name = "X-Request-Id", required = false) String requestId
    ) {
        JsonNode data = service.submitFeedback(body);
        String effectiveRequestId =
                requestId == null || requestId.isBlank()
                        ? UUID.randomUUID().toString()
                        : requestId;
        Map<String, Object> response = new LinkedHashMap<>();
        response.put("data", data);
        response.put("requestId", effectiveRequestId);
        return response;
    }
}
