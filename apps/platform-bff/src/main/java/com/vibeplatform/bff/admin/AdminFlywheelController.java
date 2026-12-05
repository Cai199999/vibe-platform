package com.vibeplatform.bff.admin;

import com.fasterxml.jackson.databind.JsonNode;
import com.vibeplatform.bff.flywheel.FlywheelProxyService;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.UUID;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

/**
 * 管理中台：评测飞轮看板与候选动作。
 *
 * <p>只做审批 / 灰度 / 回滚等治理动作；候选注册与指标评测由 CI 脚本或
 * 服务端流程写入，避免管理台成为绕过闸门的入口。</p>
 */
@RestController
@RequestMapping("/api/v1/admin/flywheel")
@IsAdmin
public class AdminFlywheelController {

    private final FlywheelProxyService service;

    public AdminFlywheelController(FlywheelProxyService service) {
        this.service = service;
    }

    @GetMapping("/summary")
    public Map<String, Object> summary(
            @RequestHeader(name = "X-Request-Id", required = false) String requestId
    ) {
        return wrap(service.summary(), requestId);
    }

    @GetMapping("/candidates")
    public Map<String, Object> candidates(
            @RequestParam(defaultValue = "") String status,
            @RequestParam(defaultValue = "") String kind,
            @RequestParam(defaultValue = "20") int limit,
            @RequestHeader(name = "X-Request-Id", required = false) String requestId
    ) {
        return wrap(service.candidates(status, kind, limit), requestId);
    }

    @GetMapping("/candidates/{candidateId}/ledger")
    public Map<String, Object> ledger(
            @PathVariable String candidateId,
            @RequestParam(defaultValue = "50") int limit,
            @RequestHeader(name = "X-Request-Id", required = false) String requestId
    ) {
        return wrap(service.ledger(candidateId, limit), requestId);
    }

    /**
     * 用真实用户反馈生成数据集版本；数据集保留 feedbackId / runId 溯源。
     */
    @PostMapping("/datasets/from-feedback")
    public Map<String, Object> datasetFromFeedback(
            @RequestBody(required = false) Map<String, Object> body,
            @RequestHeader(name = "X-Request-Id", required = false) String requestId
    ) {
        return wrap(service.datasetFromFeedback(body == null ? Map.of() : body), requestId);
    }

    @PostMapping("/candidates/{candidateId}/approve")
    public Map<String, Object> approve(
            @PathVariable String candidateId,
            @RequestBody(required = false) Map<String, Object> body,
            @RequestHeader(name = "X-Request-Id", required = false) String requestId
    ) {
        return wrap(service.approve(candidateId, body), requestId);
    }

    @PostMapping("/candidates/{candidateId}/canary")
    public Map<String, Object> canary(
            @PathVariable String candidateId,
            @RequestBody(required = false) Map<String, Object> body,
            @RequestHeader(name = "X-Request-Id", required = false) String requestId
    ) {
        return wrap(service.startCanary(candidateId, body), requestId);
    }

    @PostMapping("/candidates/{candidateId}/canary-metrics")
    public Map<String, Object> canaryMetrics(
            @PathVariable String candidateId,
            @RequestBody(required = false) Map<String, Object> body,
            @RequestHeader(name = "X-Request-Id", required = false) String requestId
    ) {
        return wrap(service.canaryMetrics(candidateId, body), requestId);
    }

    @PostMapping("/candidates/{candidateId}/promote")
    public Map<String, Object> promote(
            @PathVariable String candidateId,
            @RequestBody(required = false) Map<String, Object> body,
            @RequestHeader(name = "X-Request-Id", required = false) String requestId
    ) {
        return wrap(service.promote(candidateId, body), requestId);
    }

    @PostMapping("/candidates/{candidateId}/rollback")
    public Map<String, Object> rollback(
            @PathVariable String candidateId,
            @RequestBody(required = false) Map<String, Object> body,
            @RequestHeader(name = "X-Request-Id", required = false) String requestId
    ) {
        return wrap(service.rollback(candidateId, body), requestId);
    }

    @PostMapping("/candidates/{candidateId}/reject")
    public Map<String, Object> reject(
            @PathVariable String candidateId,
            @RequestBody(required = false) Map<String, Object> body,
            @RequestHeader(name = "X-Request-Id", required = false) String requestId
    ) {
        return wrap(service.reject(candidateId, body), requestId);
    }

    private Map<String, Object> wrap(JsonNode data, String requestId) {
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
