package com.vibeplatform.bff.flywheel;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.vibeplatform.bff.identity.TenantContext;
import java.util.Map;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Service;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestClientResponseException;

/**
 * 飞轮 API 代理：BFF 只做透传与错误归一化，状态机与持久化都在 Python。
 *
 * <p>租户取 {@link TenantContext}，保证同一请求链路里 Admin 看板与
 * 用户反馈看到的数据隔离一致。</p>
 */
@Service
public class FlywheelProxyService {

    private static final Logger log =
            LoggerFactory.getLogger(FlywheelProxyService.class);

    private static final String BASE = "/api/v1/internal/flywheel";
    private static final ObjectMapper MAPPER = new ObjectMapper();

    private final RestClient aiCoreRestClient;

    public FlywheelProxyService(RestClient aiCoreRestClient) {
        this.aiCoreRestClient = aiCoreRestClient;
    }

    public JsonNode summary() {
        return get(BASE + "/summary");
    }

    public JsonNode candidates(String status, String kind, int limit) {
        int capped = Math.max(1, Math.min(200, limit));
        StringBuilder path = new StringBuilder(BASE)
                .append("/candidates?limit=")
                .append(capped);
        if (status != null && !status.isBlank()) {
            path.append("&status=").append(safeToken(status));
        }
        if (kind != null && !kind.isBlank()) {
            path.append("&kind=").append(safeToken(kind));
        }
        return get(path.toString());
    }

    public JsonNode ledger(String candidateId, int limit) {
        int capped = Math.max(1, Math.min(500, limit));
        return get(BASE + "/candidates/" + safeId(candidateId) + "/ledger?limit=" + capped);
    }

    public JsonNode evaluate(String candidateId, Map<String, Object> body) {
        return post(BASE + "/candidates/" + safeId(candidateId) + "/evaluate", body);
    }

    public JsonNode approve(String candidateId, Map<String, Object> body) {
        return post(BASE + "/candidates/" + safeId(candidateId) + "/approve", body);
    }

    public JsonNode startCanary(String candidateId, Map<String, Object> body) {
        return post(BASE + "/candidates/" + safeId(candidateId) + "/canary", body);
    }

    public JsonNode canaryMetrics(String candidateId, Map<String, Object> body) {
        return post(BASE + "/candidates/" + safeId(candidateId) + "/canary-metrics", body);
    }

    public JsonNode promote(String candidateId, Map<String, Object> body) {
        return post(BASE + "/candidates/" + safeId(candidateId) + "/promote", body);
    }

    public JsonNode rollback(String candidateId, Map<String, Object> body) {
        return post(BASE + "/candidates/" + safeId(candidateId) + "/rollback", body);
    }

    public JsonNode reject(String candidateId, Map<String, Object> body) {
        return post(BASE + "/candidates/" + safeId(candidateId) + "/reject", body);
    }

    public JsonNode submitFeedback(Map<String, Object> body) {
        return post(BASE + "/feedback", body);
    }

    public JsonNode datasetFromFeedback(Map<String, Object> body) {
        return post(BASE + "/datasets/from-feedback", body);
    }

    private JsonNode get(String path) {
        try {
            JsonNode body = aiCoreRestClient.get()
                    .uri(path)
                    .header(TenantContext.HEADER, TenantContext.currentOrDefault())
                    .retrieve()
                    .body(JsonNode.class);
            return requireObject(body, "飞轮数据");
        } catch (RestClientResponseException ex) {
            throw actionFailure(ex);
        } catch (RestClientException ex) {
            log.warn("读取飞轮数据失败: {}", ex.toString());
            throw new FlywheelUnavailableException("AI Core 飞轮接口暂不可用", ex);
        }
    }

    private JsonNode post(String path, Map<String, Object> body) {
        try {
            JsonNode response = aiCoreRestClient.post()
                    .uri(path)
                    .contentType(MediaType.APPLICATION_JSON)
                    .header(TenantContext.HEADER, TenantContext.currentOrDefault())
                    .body(body == null ? Map.of() : body)
                    .retrieve()
                    .body(JsonNode.class);
            return requireObject(response, "飞轮操作结果");
        } catch (RestClientResponseException ex) {
            throw actionFailure(ex);
        } catch (RestClientException ex) {
            log.warn("飞轮操作失败 path={}: {}", path, ex.toString());
            throw new FlywheelUnavailableException("AI Core 飞轮接口暂不可用", ex);
        }
    }

    private JsonNode requireObject(JsonNode body, String label) {
        if (body == null || !body.isObject()) {
            throw new FlywheelUnavailableException(
                    "AI Core 返回了空的" + label,
                    new IllegalStateException("empty body"));
        }
        return body;
    }

    private FlywheelActionException actionFailure(RestClientResponseException ex) {
        String code = "FLYWHEEL_ACTION_FAILED";
        String message = "飞轮操作被拒绝";
        try {
            JsonNode error = MAPPER.readTree(ex.getResponseBodyAsString());
            if (error.hasNonNull("code")) {
                code = error.path("code").asText(code);
            }
            if (error.hasNonNull("message")) {
                message = error.path("message").asText(message);
            }
        } catch (Exception ignored) {
            message = ex.getStatusText();
        }
        return new FlywheelActionException(
                ex.getStatusCode().value(), code, message);
    }

    private String safeId(String candidateId) {
        String value = candidateId == null ? "" : candidateId.trim();
        if (!value.matches("[A-Za-z0-9_-]{1,64}")) {
            throw new FlywheelActionException(400, "INVALID_CANDIDATE_ID", "候选 ID 非法");
        }
        return value;
    }

    private String safeToken(String value) {
        String token = value == null ? "" : value.trim();
        if (!token.matches("[A-Za-z0-9_-]{1,32}")) {
            throw new FlywheelActionException(400, "INVALID_FILTER", "筛选参数非法");
        }
        return token;
    }
}
