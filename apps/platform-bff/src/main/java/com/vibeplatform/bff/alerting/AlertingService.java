package com.vibeplatform.bff.alerting;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.vibeplatform.bff.admin.AdminMetricsDtos.Overview;
import com.vibeplatform.bff.admin.AdminMetricsService;
import com.vibeplatform.bff.common.TraceContext;
import jakarta.annotation.PreDestroy;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.security.GeneralSecurityException;
import java.time.Instant;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.HexFormat;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicLong;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Service;
import org.springframework.web.client.HttpClientErrorException;
import org.springframework.web.client.HttpServerErrorException;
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

    /** Webhook 投递结果；异步发送，管理端可查最近投递。 */
    public record DeliveryStatus(
            String alertId,
            String code,
            String traceId,
            String status,
            int attempts,
            Integer statusCode,
            String error,
            Instant at
    ) {
    }

    private static final int MAX_DELIVERIES = 200;
    private static final String SIGNATURE_HEADER = "X-Vibe-Signature";

    private final AlertingProperties properties;
    private final AdminMetricsService metricsService;
    private final ObjectMapper mapper = new ObjectMapper().findAndRegisterModules();
    private final Deque<Alert> recent = new ArrayDeque<>();
    private final Map<String, Long> lastSentAt = new LinkedHashMap<>();
    private final Map<String, DeliveryStatus> deliveries = new LinkedHashMap<>();
    private final AtomicLong sequence = new AtomicLong();
    private final RestClient webhookClient;
    private final ExecutorService webhookExecutor;

    public AlertingService(
            AlertingProperties properties,
            AdminMetricsService metricsService
    ) {
        this.properties = properties;
        this.metricsService = metricsService;
        this.webhookClient = createWebhookClient(properties);
        this.webhookExecutor = webhookClient == null
                ? null
                : Executors.newSingleThreadExecutor(runnable -> {
                    Thread thread = new Thread(runnable, "vibe-alert-webhook");
                    thread.setDaemon(true);
                    return thread;
                });
    }

    @PreDestroy
    public void shutdown() {
        if (webhookExecutor != null) {
            webhookExecutor.shutdownNow();
        }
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
        data.put("webhookSecretConfigured", !properties.webhookSecret().isBlank());
        data.put("webhookMaxAttempts", properties.webhookMaxAttempts());
        data.put("webhookBackoffMs", properties.webhookBackoffMs());
        data.put("errorRateThreshold", properties.errorRateThreshold());
        data.put("minSamples", properties.minSamples());
        data.put("cooldownMs", properties.cooldownMs());
        data.put("checkIntervalMs", properties.checkIntervalMs());
        data.put("logPath", properties.logPath());
        return data;
    }

    /** 最近的 Webhook 投递结果（新 → 旧）。 */
    public synchronized List<DeliveryStatus> deliveries(int limit) {
        int size = Math.max(1, Math.min(MAX_DELIVERIES, limit));
        List<DeliveryStatus> items = new ArrayList<>(Math.min(size, deliveries.size()));
        List<DeliveryStatus> newestFirst = new ArrayList<>(deliveries.values());
        java.util.Collections.reverse(newestFirst);
        for (DeliveryStatus status : newestFirst) {
            if (items.size() >= size) {
                break;
            }
            items.add(status);
        }
        return items;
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

    /**
     * 异步入队投递：告警主流程不等待外部通道，避免熔断回调被网络阻塞。
     * 投递结果单独记录，失败可经 {@code /deliveries} 查询。
     */
    private void sendWebhook(Alert alert) {
        String url = properties.webhookUrl();
        if (url == null
                || url.isBlank()
                || webhookClient == null
                || webhookExecutor == null) {
            return;
        }
        updateDelivery(new DeliveryStatus(
                alert.id(),
                alert.code(),
                alert.traceId(),
                "PENDING",
                0,
                null,
                "",
                Instant.now()
        ));
        webhookExecutor.submit(() -> deliver(alert, url));
    }

    private void deliver(Alert alert, String url) {
        String json;
        try {
            json = mapper.writeValueAsString(alert);
        } catch (IOException ex) {
            updateDelivery(new DeliveryStatus(
                    alert.id(), alert.code(), alert.traceId(), "FAILED", 0, null,
                    "serialize: " + ex.getMessage(), Instant.now()
            ));
            return;
        }
        String signature = sign(json);
        int maxAttempts = Math.max(1, properties.webhookMaxAttempts());
        long backoffMs = Math.max(0L, properties.webhookBackoffMs());
        String lastError = "";
        Integer lastStatus = null;
        for (int attempt = 1; attempt <= maxAttempts; attempt += 1) {
            int deliveryAttempt = attempt;
            try {
                ResponseEntity<Void> response = webhookClient.post()
                        .uri(url)
                        .contentType(MediaType.APPLICATION_JSON)
                        .headers(headers -> {
                            headers.set("X-Vibe-Alert-Id", alert.id());
                            headers.set("X-Vibe-Alert-Code", alert.code());
                            headers.set("X-Vibe-Trace-Id", alert.traceId());
                            headers.set(
                                    "X-Vibe-Delivery-Attempt",
                                    Integer.toString(deliveryAttempt)
                            );
                            if (signature != null) {
                                headers.set(SIGNATURE_HEADER, signature);
                            }
                        })
                        .body(json)
                        .retrieve()
                        .toBodilessEntity();
                int statusCode = response.getStatusCode().value();
                updateDelivery(new DeliveryStatus(
                        alert.id(), alert.code(), alert.traceId(), "DELIVERED",
                        attempt, statusCode, "", Instant.now()
                ));
                return;
            } catch (HttpClientErrorException ex) {
                // 4xx 是契约 / 鉴权问题，重试没有意义。
                updateDelivery(new DeliveryStatus(
                        alert.id(), alert.code(), alert.traceId(), "FAILED",
                        attempt, ex.getStatusCode().value(), truncate(ex.getMessage()),
                        Instant.now()
                ));
                return;
            } catch (HttpServerErrorException ex) {
                lastError = ex.getMessage();
                lastStatus = ex.getStatusCode().value();
                log.warn(
                        "alert webhook attempt {}/{} got {}, retrying",
                        attempt, maxAttempts, lastStatus
                );
                if (attempt >= maxAttempts) {
                    break;
                }
                try {
                    Thread.sleep(backoffMs * attempt);
                } catch (InterruptedException interrupted) {
                    Thread.currentThread().interrupt();
                    break;
                }
            } catch (RuntimeException ex) {
                lastError = ex.getMessage();
                lastStatus = null;
                log.warn(
                        "alert webhook attempt {}/{} failed: {}",
                        attempt, maxAttempts, truncate(lastError)
                );
                if (attempt >= maxAttempts) {
                    break;
                }
                try {
                    Thread.sleep(backoffMs * attempt);
                } catch (InterruptedException interrupted) {
                    Thread.currentThread().interrupt();
                    break;
                }
            }
        }
        updateDelivery(new DeliveryStatus(
                alert.id(), alert.code(), alert.traceId(), "FAILED",
                maxAttempts, lastStatus, truncate(lastError), Instant.now()
        ));
    }

    private synchronized void updateDelivery(DeliveryStatus status) {
        deliveries.remove(status.alertId());
        deliveries.put(status.alertId(), status);
        while (deliveries.size() > MAX_DELIVERIES) {
            var iterator = deliveries.keySet().iterator();
            if (!iterator.hasNext()) {
                break;
            }
            iterator.next();
            iterator.remove();
        }
    }

    private String sign(String json) {
        String secret = properties.webhookSecret();
        if (secret == null || secret.isBlank()) {
            return null;
        }
        try {
            Mac mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(secret.getBytes(StandardCharsets.UTF_8), "HmacSHA256"));
            byte[] digest = mac.doFinal(json.getBytes(StandardCharsets.UTF_8));
            return "sha256=" + HexFormat.of().formatHex(digest);
        } catch (GeneralSecurityException ex) {
            log.warn("failed to sign alert webhook: {}", ex.getMessage());
            return null;
        }
    }

    private static String truncate(String value) {
        if (value == null) {
            return "";
        }
        return value.length() <= 300 ? value : value.substring(0, 300);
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
