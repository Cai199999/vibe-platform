package com.vibeplatform.bff.admin;

import java.time.Duration;
import java.util.LinkedHashMap;
import java.util.Map;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.stereotype.Service;
import org.springframework.web.client.RestClient;

/**
 * 生成应用运行态指标：读取本地 OTel Collector 的 /summary。
 *
 * <p>Collector 汇总 span 时按 service 与 tenant+app 聚合；这里只做只读转发，
 * Collector 不可用时返回空集与错误说明，不影响 Admin 其他面板。</p>
 */
@Service
public class OtelAppMetricsService {

    private static final Logger log =
            LoggerFactory.getLogger(OtelAppMetricsService.class);

    private final String collectorUrl;
    private final RestClient client;

    public OtelAppMetricsService(
            @Value("${vibe.otel.collector-url:http://otel-collector:4318}")
            String collectorUrl
    ) {
        this.collectorUrl = collectorUrl.replaceAll("/+$", "");
        SimpleClientHttpRequestFactory factory = new SimpleClientHttpRequestFactory();
        factory.setConnectTimeout(Duration.ofMillis(1500));
        factory.setReadTimeout(Duration.ofMillis(2000));
        this.client = RestClient.builder().requestFactory(factory).build();
    }

    /** 读取 Collector 聚合；失败时返回空集合，供 Admin 面板降级展示。 */
    public Map<String, Object> summary() {
        try {
            @SuppressWarnings("unchecked")
            Map<String, Object> body = client.get()
                    .uri(collectorUrl + "/summary")
                    .retrieve()
                    .body(Map.class);
            if (body == null) {
                return empty("collector returned empty body");
            }
            Map<String, Object> data = new LinkedHashMap<>(body);
            data.put("collectorUrl", collectorUrl);
            return data;
        } catch (RuntimeException ex) {
            log.warn("otel collector summary unavailable: {}", ex.getMessage());
            return empty(ex.getMessage());
        }
    }

    private Map<String, Object> empty(String error) {
        Map<String, Object> data = new LinkedHashMap<>();
        data.put("collectorUrl", collectorUrl);
        data.put("services", Map.of());
        data.put("apps", Map.of());
        data.put("error", error == null ? "" : error);
        return data;
    }
}
