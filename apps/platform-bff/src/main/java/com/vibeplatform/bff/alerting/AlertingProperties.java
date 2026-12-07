package com.vibeplatform.bff.alerting;

import org.springframework.boot.context.properties.ConfigurationProperties;

/**
 * 告警通道与阈值配置。
 *
 * <p>默认值刻意保守：错误率样本不足时沉默，冷却期内同 code 不重复
 * 通知，避免故障期间刷屏。Webhook 留空时仅落结构化日志与内存台账。</p>
 */
@ConfigurationProperties(prefix = "vibe.alerting")
public record AlertingProperties(
        Boolean enabled,
        String webhookUrl,
        Double errorRateThreshold,
        Integer minSamples,
        Long cooldownMs,
        Long checkIntervalMs,
        String logPath,
        Integer webhookTimeoutMs,
        String webhookSecret,
        Integer webhookMaxAttempts,
        Long webhookBackoffMs
) {

    public AlertingProperties {
        if (enabled == null) {
            enabled = true;
        }
        if (webhookUrl == null) {
            webhookUrl = "";
        }
        if (webhookSecret == null) {
            webhookSecret = "";
        }
        if (webhookMaxAttempts == null || webhookMaxAttempts < 1) {
            webhookMaxAttempts = 3;
        }
        if (webhookBackoffMs == null || webhookBackoffMs < 0) {
            webhookBackoffMs = 200L;
        }
        if (errorRateThreshold == null
                || errorRateThreshold <= 0
                || errorRateThreshold > 1) {
            errorRateThreshold = 0.5;
        }
        if (minSamples == null || minSamples < 1) {
            minSamples = 5;
        }
        if (cooldownMs == null || cooldownMs <= 0) {
            cooldownMs = 600_000L;
        }
        if (checkIntervalMs == null || checkIntervalMs <= 0) {
            checkIntervalMs = 60_000L;
        }
        if (logPath == null || logPath.isBlank()) {
            logPath = "data/alerts/bff-alerts.jsonl";
        }
        if (webhookTimeoutMs == null || webhookTimeoutMs <= 0) {
            webhookTimeoutMs = 2_000;
        }
    }
}
