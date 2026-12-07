package com.vibeplatform.bff.admin;

import com.vibeplatform.bff.alerting.AlertingService;
import com.vibeplatform.bff.alerting.AlertingService.Alert;
import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.UUID;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Service;

/**
 * 生成应用运行态告警：按 tenant+app 汇总 Collector span 错误率。
 *
 * <p>告警 code 带 appId，避免不同应用共用冷却窗口；复用 AlertingService
 * 的台账 / JSONL / Webhook 通道。</p>
 */
@Service
public class OtelAppAlertService {

    private static final Logger log =
            LoggerFactory.getLogger(OtelAppAlertService.class);

    private final OtelAppMetricsService metricsService;
    private final AlertingService alertingService;
    private final boolean enabled;
    private final double errorRateThreshold;
    private final long minSpans;

    public OtelAppAlertService(
            OtelAppMetricsService metricsService,
            AlertingService alertingService,
            @Value("${vibe.otel.app-alert-enabled:true}") boolean enabled,
            @Value("${vibe.otel.app-alert-error-rate-threshold:0.2}")
            double errorRateThreshold,
            @Value("${vibe.otel.app-alert-min-spans:5}") long minSpans
    ) {
        this.metricsService = metricsService;
        this.alertingService = alertingService;
        this.enabled = enabled;
        this.errorRateThreshold = errorRateThreshold;
        this.minSpans = Math.max(1, minSpans);
    }

    @Scheduled(
            fixedDelayString = "${vibe.otel.app-alert-interval-ms:60000}",
            initialDelayString = "${vibe.otel.app-alert-interval-ms:60000}"
    )
    public void scheduledCheck() {
        if (!enabled) {
            return;
        }
        try {
            evaluate();
        } catch (RuntimeException ex) {
            log.warn("otel app alert check failed: {}", ex.getMessage());
        }
    }

    public int evaluate() {
        Map<String, Object> summary = metricsService.summary();
        Object appsValue = summary.get("apps");
        if (!(appsValue instanceof Map<?, ?> apps)) {
            return 0;
        }
        int emitted = 0;
        for (Map.Entry<?, ?> entry : apps.entrySet()) {
            if (!(entry.getValue() instanceof Map<?, ?> app)) {
                continue;
            }
            long spans = asLong(app.get("spans"));
            long errors = asLong(app.get("errors"));
            if (spans < minSpans) {
                continue;
            }
            double errorRate = (double) errors / Math.max(1, spans);
            if (errorRate < errorRateThreshold) {
                continue;
            }
            Object rawAppId = app.get("appId");
            String appId = String.valueOf(
                    rawAppId != null ? rawAppId : entry.getKey()
            );
            Object rawTenant = app.get("tenantId");
            String tenantId = String.valueOf(
                    rawTenant != null ? rawTenant : "unknown"
            );
            Map<String, Object> metrics = new LinkedHashMap<>();
            metrics.put("appId", appId);
            metrics.put("tenantId", tenantId);
            metrics.put("spans", spans);
            metrics.put("errors", errors);
            metrics.put("errorRate", errorRate);
            metrics.put("threshold", errorRateThreshold);
            Alert alert = new Alert(
                    "alert_app_" + UUID.randomUUID().toString().replace("-", "")
                            .substring(0, 12),
                    "APP_ERROR_RATE_HIGH:" + appId,
                    "WARN",
                    String.format(
                            "生成应用 %s 的 span 错误率 %.1f%% 超过阈值 %.1f%%",
                            appId,
                            errorRate * 100,
                            errorRateThreshold * 100
                    ),
                    String.valueOf(
                            app.get("lastTraceId") != null
                                    ? app.get("lastTraceId")
                                    : "trc_app_" + appId
                    ),
                    "查看该应用最近失败请求的 traceId（Collector /summary → "
                            + app.get("lastSpanName") + "），按应用日志定位模型或工具调用",
                    metrics,
                    Instant.now()
            );
            if (alertingService.publish(alert) != null) {
                emitted += 1;
            }
        }
        return emitted;
    }

    private static long asLong(Object value) {
        if (value instanceof Number number) {
            return number.longValue();
        }
        try {
            return Long.parseLong(String.valueOf(value));
        } catch (NumberFormatException ex) {
            return 0L;
        }
    }
}
