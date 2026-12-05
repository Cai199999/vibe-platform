package com.vibeplatform.bff.alerting;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.vibeplatform.bff.admin.AdminMetricsDtos.Overview;
import com.vibeplatform.bff.admin.AdminMetricsService;
import com.vibeplatform.bff.common.TraceContext;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.time.Instant;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicLong;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.MediaType;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Service;
import org.springframework.web.client.RestClient;

/**
 * 告警通道：熔断打开与 Run 错误率超阈值时触发通知。
 *
 * <p>通知同时写入三个地方，任一不可用都不影响主流程：</p>
 * <ol>
 *   <li>内存环形台账（管理端可查最近告警）；</li>
 *   <li>可选 JSONL 文件（默认 {@code data/alerts/bff-alerts.jsonl}）；</li>
 *   <li>可选 Webhook（{@code VIBE_ALERT_WEBHOOK_URL}），2s 超时。</li>
 * </ol>
 *
 * <p>同一 code 在冷却期内只发一次，避免熔断抖动或批量失败刷屏。
 * 告警统一携带 traceId 与处理建议，便于跨 BFF / Python 日志排查。</p>
 */
@Service
public class AlertingService {

    private static final Logger log = LoggerFactory.getLogger(AlertingService.class);
    private static final int MAX_RECENT = 200;

    public static final String CIRCUIT_OPEN = "AI_CORE_CIRCUIT_OPEN";
    public static final String ERROR_RATE_HIGH = "RUN_ERROR_RATE_HIGH";

    public record Alert(
            String id,
            String code,
            String severity,
            String message,
            String traceId,
            String suggestion,
            Map<String, Object> metrics,
            Instant at
    ) {
    }

    private final AlertingProperties properties;
    private final AdminMetricsService metricsService;
    private final ObjectMapper mapper = new ObjectMapper().findAndRegisterModules();
    private final Deque<Alert> recent = new ArrayDeque<>();
    private final Map<String, Long> lastSentAt = new LinkedHashMap<>();
    private final AtomicLong sequence = new AtomicLong();
    private final RestClient webhookClient;

    public AlertingService(
            AlertingProperties properties,
            AdminMetricsService metricsService
    ) {
        this.properties = properties;
        this.metricsService = metricsService;
        this.webhookClient = createWebhookClient(properties);
    }

    // ------------------------------------------------------------
    // 触发入口
    // ------------------------------------------------------------

    /** 熔断器打开：由 {@code AiCoreGuard} 的状态迁移回调触发。 */
    public Alert notifyCircuitOpen(String channel, String traceId) {
        return publishCircuitOpen(channel, traceId, false);
    }

    /** 演练入口：跳过冷却，强制发出一次熔断告警。 */
    public Alert drillCircuitOpen(String channel, String traceId) {
        return publishCircuitOpen(channel, traceId, true);
    }

    private Alert publishCircuitOpen(String channel, String traceId, boolean force) {
        Map<String, Object> metrics = new LinkedHashMap<>();
        metrics.put("channel", channel);
        return publish(new Alert(
                newAlertId(),
                CIRCUIT_OPEN,
                "CRITICAL",
                "AI Core 熔断器已打开（通道 " + channel + "），请求将快速失败",
                traceOrNew(traceId),
                "检查 python-ai 健康与最近错误日志；确认下游恢复后等待半开探测，"
                        + "必要时降低并发或回滚最近一次发布",
                metrics,
                Instant.now()
        ), force);
    }

    /** 周期检查 + 手动检查共用：错误率超过阈值时告警。 */
    public List<Alert> evaluate() {
        Overview overview = metricsService.snapshot().overview();
        return evaluate(overview, TraceContext.current());
    }

    public List<Alert> evaluate(Overview overview, String traceId) {
        return evaluate(overview, traceId, false);
    }

    /** 演练入口：跳过冷却，强制发出一次错误率告警。 */
    public List<Alert> drillEvaluate(Overview overview, String traceId) {
        return evaluate(overview, traceId, true);
    }

    private List<Alert> evaluate(Overview overview, String traceId, boolean force) {
        if (!Boolean.TRUE.equals(properties.enabled()) || overview == null) {
            return List.of();
        }
        long sampleSize = overview.successRateSampleSize();
        if (sampleSize < properties.minSamples()) {
            return List.of();
        }
        double errorRate = clamp(1.0 - overview.successRate());
        if (errorRate < properties.errorRateThreshold()) {
            return List.of();
        }
        Map<String, Object> metrics = new LinkedHashMap<>();
        metrics.put("successRate", overview.successRate());
        metrics.put("errorRate", errorRate);
        metrics.put("sampleSize", sampleSize);
        metrics.put("errorRateThreshold", properties.errorRateThreshold());
        metrics.put("minSamples", properties.minSamples());
        Alert alert = publish(new Alert(
                newAlertId(),
                ERROR_RATE_HIGH,
                "WARN",
                String.format(
                        "Run 错误率 %.2f%% 超过阈值 %.2f%%（样本 %d）",
                        errorRate * 100,
                        properties.errorRateThreshold() * 100,
                        sampleSize
                ),
                traceOrNew(traceId),
                "查看 /api/v1/admin/metrics 的最近失败 Run，按 traceId 检索 BFF 与 "
                        + "Python 日志；若集中在单一 agent，考虑暂停该 Run 或回滚灰度",
                metrics,
                Instant.now()
        ), force);
        return alert == null ? List.of() : List.of(alert);
    }

    /** 周期巡检；关闭告警或样本不足时静默。 */
    @Scheduled(
            fixedDelayString = "${vibe.alerting.check-interval-ms:60000}",
            initialDelayString = "${vibe.alerting.check-interval-ms:60000}"
    )
    public void scheduledCheck() {
        try {
            evaluate();
        } catch (RuntimeException ex) {
            log.warn("alerting scheduled check failed: {}", ex.getMessage());
        }
    }

    // ------------------------------------------------------------
    // 发送与查询
    // ------------------------------------------------------------

    /**
     * 发布告警。冷却期内同 code 返回 null（调用方视为已抑制）。
     * 通知失败不影响返回：文件与 Webhook 都是尽力而为。
     */
    public synchronized Alert publish(Alert alert) {
        return publish(alert, false);
    }

    /** {@code force=true} 用于演练：跳过冷却，仍写台账与通知。 */
    public synchronized Alert publish(Alert alert, boolean force) {
        if (!Boolean.TRUE.equals(properties.enabled())) {
            return null;
        }
        long now = System.currentTimeMillis();
        Long last = lastSentAt.get(alert.code());
        if (!force && last != null && now - last < properties.cooldownMs()) {
            return null;
        }
        lastSentAt.put(alert.code(), now);
        recent.addFirst(alert);
        while (recent.size() > MAX_RECENT) {
            recent.removeLast();
        }
        writeLog(alert);
        sendWebhook(alert);
        log.warn(
                "alert {} severity={} traceId={} message={} suggestion={}",
                alert.code(),
                alert.severity(),
                alert.traceId(),
                alert.message(),
                alert.suggestion()
        );
        return alert;
    }

    public synchronized List<Alert> recent(int limit) {
        int size = Math.max(1, Math.min(MAX_RECENT, limit));
        List<Alert> items = new ArrayList<>(Math.min(size, recent.size()));
        for (Alert alert : recent) {
            if (items.size() >= size) {
                break;
            }
            items.add(alert);
        }
        return items;
    }

    public Map<String, Object> settings() {
        Map<String, Object> data = new LinkedHashMap<>();
        data.put("enabled", properties.enabled());
        data.put("webhookConfigured", !properties.webhookUrl().isBlank());
        data.put("errorRateThreshold", properties.errorRateThreshold());
        data.put("minSamples", properties.minSamples());
        data.put("cooldownMs", properties.cooldownMs());
        data.put("checkIntervalMs", properties.checkIntervalMs());
        data.put("logPath", properties.logPath());
        return data;
    }

    private void writeLog(Alert alert) {
        String path = properties.logPath();
        if (path == null || path.isBlank()) {
            return;
        }
        try {
            Path target = Path.of(path);
            Path parent = target.toAbsolutePath().getParent();
            if (parent != null) {
                Files.createDirectories(parent);
            }
            String line = mapper.writeValueAsString(alert) + System.lineSeparator();
            Files.writeString(
                    target,
                    line,
                    StandardCharsets.UTF_8,
                    StandardOpenOption.CREATE,
                    StandardOpenOption.APPEND
            );
        } catch (IOException | RuntimeException ex) {
            log.warn("failed to persist alert: {}", ex.getMessage());
        }
    }

    private void sendWebhook(Alert alert) {
        String url = properties.webhookUrl();
        if (url == null || url.isBlank() || webhookClient == null) {
            return;
        }
        try {
            webhookClient.post()
                    .uri(url)
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(alert)
                    .retrieve()
                    .toBodilessEntity();
        } catch (RuntimeException ex) {
            log.warn("failed to deliver alert webhook: {}", ex.getMessage());
        }
    }

    private static RestClient createWebhookClient(AlertingProperties properties) {
        if (properties.webhookUrl() == null || properties.webhookUrl().isBlank()) {
            return null;
        }
        SimpleClientHttpRequestFactory factory = new SimpleClientHttpRequestFactory();
        factory.setConnectTimeout(properties.webhookTimeoutMs());
        factory.setReadTimeout(properties.webhookTimeoutMs());
        return RestClient.builder().requestFactory(factory).build();
    }

    private static String traceOrNew(String traceId) {
        if (traceId != null && !traceId.isBlank()) {
            return traceId;
        }
        return "trc_alert_" + UUID.randomUUID().toString().replace("-", "").substring(0, 8);
    }

    private String newAlertId() {
        return "alert_" + sequence.incrementAndGet() + "_"
                + UUID.randomUUID().toString().replace("-", "").substring(0, 8);
    }

    private static double clamp(double value) {
        return Math.max(0.0, Math.min(1.0, value));
    }
}
